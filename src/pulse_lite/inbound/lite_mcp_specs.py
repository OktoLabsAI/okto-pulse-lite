"""Write Specs through the native authoring commands in a single Lite transaction."""

from pydantic import ValidationError

from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.mcp_spec_crud import (
    McpCreateSpecCommand, McpCreateSpecUseCase, McpUpdateSpecCommand, McpUpdateSpecUseCase,
)
from core.application.use_cases.spec_crud import spec_update_permission_requirements
from core.domain.code_traceability import CodeTraceabilityContractError
from core.domain.delivery_inventory import COLLECTIONS, delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.domain.pending_qa import PendingQuestionsError
from core.domain.spec_content_lock import SpecLockedError
from core.models.schemas import SpecCreate, SpecUpdate
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.services.effective_resource_propagation import ResourceLineageResolutionError, ResourcePropagationError
from core.services.knowledge_propagation import KnowledgePropagationServiceError
from core.application.errors import SpecLineagePreflightError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target
from pulse_lite.inbound.lite_mcp_read import read_entity


_COLLECTION_FENCES = {"test_scenarios", "screen_mockups"}
_FENCE_FIELDS = {"expected_spec_version", "expected_scenario_snapshot", "expected_mockup_snapshot"}
_COVERAGE_FIELDS = {
    "require_task_validation", "validation_min_confidence", "validation_min_completeness", "validation_max_drift",
}
_FIELD_PERMISSIONS = {"labels": "label", "assignee_id": "assign"}
_STALE_NATIVE_REASONS = {"spec_version_conflict", "scenario_snapshot_conflict", "mockup_snapshot_conflict"}
_CARD_LINK_COLLECTIONS = {field for _, field in COLLECTIONS} | {"test_scenarios"}


def _update_permissions(spec, data: SpecUpdate) -> set[str]:
    permissions = spec_update_permission_requirements(spec, data)
    for field in data.model_fields_set - _FENCE_FIELDS:
        operation = (
            "edit_coverage_flags" if field in _COVERAGE_FIELDS or field.startswith("skip_")
            else _FIELD_PERMISSIONS.get(field, "edit_fields")
        )
        permissions.add(f"spec.entity.{operation}")
    return permissions


def _requirement(flag: str, state: str) -> PermissionRequirement:
    return PermissionRequirement(flag, entity="spec", state=state) if flag.startswith("spec.") else PermissionRequirement(flag)


async def _validate_new_card_links(uow: CommunityUnitOfWork, existing, data: SpecCreate | SpecUpdate) -> None:
    additions = set()
    for field in _CARD_LINK_COLLECTIONS.intersection(data.model_fields_set):
        previous = {
            item["id"]: item for item in (getattr(existing, field, None) or ())
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        for item in getattr(data, field) or ():
            item = item if isinstance(item, dict) else item.model_dump()
            ids = item.get("linked_task_ids")
            if ids is None:
                continue
            if not isinstance(ids, list) or not all(isinstance(card_id, str) and card_id.strip() for card_id in ids):
                raise LiteToolError("VALIDATION_ERROR", "invalid_spec_card_links", "Supply a list of Card IDs.")
            child_id = item.get("id")
            prior_ids = (previous.get(child_id, {}).get("linked_task_ids") or ()) if isinstance(child_id, str) else ()
            additions.update(card_id for card_id in ids if card_id not in prior_ids)
    if not additions:
        return
    if existing is None:
        raise LiteToolError("VALIDATION_ERROR", "spec_card_links_require_saved_spec", "Save the Spec before linking its Cards.")
    await uow.services.specs.validate_scope_links(existing, [{"linked_task_ids": sorted(additions)}])


async def save_spec(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id = arguments["board_id"]
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_spec_save",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay

    identity = arguments.get("spec_id")
    patch = dict(arguments["patch"])
    if identity is not None and _COLLECTION_FENCES.intersection(patch):
        patch["expected_spec_version"] = int(arguments["expected_revision"])
    try:
        data = (SpecCreate if identity is None else SpecUpdate).model_validate(patch)
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_patch", "The Spec patch is invalid.") from exc

    existing = None
    if identity is None:
        await require_all(
            actor, PermissionRequirement("spec.entity.create"), _requirement("spec.entity.read", "draft"),
            uow=uow, board_id=board_id,
        )
    else:
        target = await _target(board_id, "spec", identity, actor, uow, board=board)
        existing = target.entity
        await require_all(
            actor, *(_requirement(flag, target.status) for flag in sorted(_update_permissions(target.entity, data))),
            uow=uow, board_id=board_id,
        )
        if target.entity.version != arguments["expected_revision"]:
            raise LiteMutationConflict("spec_revision_changed")
    for kind, parent_id in (("ideation", data.ideation_id), ("refinement", data.refinement_id)):
        if parent_id is not None:
            await _target(board_id, kind, parent_id, actor, uow, board=board)

    resource_propagation = None
    try:
        await _validate_new_card_links(uow, existing, data)
        if identity is None:
            created = await McpCreateSpecUseCase().execute(
                McpCreateSpecCommand(board_id, data, data.refinement_id), actor=actor, uow=uow, commit_changes=False,
                native_knowledge=True,
            )
            failure = created.lineage_error or created.propagation_error
            if failure is not None:
                raise failure
            if created.spec is None:
                raise EntityNotFoundError("board", board_id)
            identity = created.spec.id
            resource_propagation = created.resource_propagation
        else:
            await McpUpdateSpecUseCase().execute(
                McpUpdateSpecCommand(identity, data), actor=actor, uow=uow, commit_changes=False,
            )
        await uow.prepare_mutation_result()
    except LiteToolError:
        raise
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("spec_revision_changed") from exc
    except (SubjectEditRequiresDraftError, SpecLockedError) as exc:
        raise LiteToolError("POLICY_BLOCKED", "draft_required", "This edit requires an editable Draft Spec.") from exc
    except ResourcePropagationError as exc:
        cause = exc.__cause__
        reason = cause.code if isinstance(cause, KnowledgePropagationServiceError) else "resource_propagation_failed"
        raise LiteToolError("POLICY_BLOCKED", reason, "Native resource propagation failed.",
                            retryable=exc.retryable) from exc
    except (ResourceLineageResolutionError, PendingQuestionsError, SpecLineagePreflightError, CodeTraceabilityContractError) as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, "A native Spec prerequisite blocked this write.") from exc
    except ValueError as exc:
        reason = str(exc).split(":", 1)[0]
        if reason in _STALE_NATIVE_REASONS:
            raise LiteMutationConflict(reason) from exc
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_content", "The native Spec writer rejected this content.") from exc

    projection = await read_entity(
        board_id=board_id, target_type="spec", target_id=identity, actor=actor, uow=uow, profile="full",
    )
    spec = projection["result"]

    def can(permission: str) -> bool:
        return decide_authorization(actor, _requirement(permission, spec["status"])).allowed

    response = {
        "spec": spec,
        "revision": projection["revision"],
        "validation_summary": await uow.spec_validation_summary(board_id=board_id, spec_id=identity, can=can),
    }
    if resource_propagation is not None:
        response["resource_propagation"] = resource_propagation
    uow.lite_progress.remember(**key, response=response)
    return response
