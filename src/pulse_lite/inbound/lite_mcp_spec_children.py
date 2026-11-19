"""Scope-aware Lite authoring over the native criterion and scenario writers."""

from uuid import uuid4

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.mutation_permissions import entity_state
from core.domain.criterion_verification import CriterionVerification
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.models.schemas import SpecUpdate, TestScenario, scenario_collection_snapshot
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.services.analytics_service import resolve_linked_criteria_to_ids
from core.services.main import SpecLockedError, validate_execution_scope_links
from core.services.spec_structured_entities import StructuredSpecEntityCommand, StructuredSpecEntityErrorCode
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError


class LiteCriterion(CriterionVerification):
    id: str
    text: str
    title: str | None = None
    locale: str | None = None
    status: str | None = None
    notes: str | None = None
    linked_task_ids: list[str] | None = None


_CRITERION_ERRORS = {
    StructuredSpecEntityErrorCode.AUTHORIZATION_DENIED: "POLICY_BLOCKED",
    StructuredSpecEntityErrorCode.SPEC_LOCKED: "POLICY_BLOCKED",
    StructuredSpecEntityErrorCode.ENTITY_NOT_FOUND: "NOT_FOUND",
    StructuredSpecEntityErrorCode.SPEC_NOT_FOUND: "NOT_FOUND",
    StructuredSpecEntityErrorCode.VERSION_CONFLICT: "CONFLICT",
}


async def _criterion(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, spec) -> dict:
    criterion_id = arguments.get("criterion_id")
    patch = arguments["patch"]
    spec_service = uow.services.specs
    await validate_execution_scope_links(spec_service.db, spec, [patch])
    result = await uow.services.structured_specs.apply(StructuredSpecEntityCommand(
        board_id=spec.board_id, spec_id=spec.id, actor_id=actor.actor_id,
        entity_type="acceptance_criterion", entity_id=criterion_id,
        operation="update" if criterion_id else "create",
        payload=patch, expected_spec_version=spec.version, expected_spec_edition=spec.edition,
    ))
    if not result.success:
        code = _CRITERION_ERRORS.get(result.error_code, "VALIDATION_ERROR")
        raise LiteToolError(code, result.error_code or "invalid_criterion",
                            "The Spec did not accept this criterion change.", retryable=code == "CONFLICT")
    saved_spec = await spec_service.get_spec(spec.id)
    item = next(row for row in saved_spec.acceptance_criteria if row["id"] == result.entity_id)
    criterion = LiteCriterion.model_validate({key: item[key] for key in LiteCriterion.model_fields if key in item})
    return {
        "criterion": criterion.model_dump(mode="json", exclude_unset=True),
        "revision": result.spec_version,
        "ownership": [{"type": "card", "id": card_id} for card_id in criterion.linked_task_ids or ()],
    }


async def _scenario(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, spec) -> dict:
    scenario_id = arguments.get("scenario_id")
    patch = arguments["patch"]
    service = uow.services.specs
    if scenario_id:
        if entity_state(spec) != "draft":
            raise SubjectEditRequiresDraftError("spec", spec.id, entity_state(spec))
        edited = await service.update_test_scenario(
            spec.id, actor.actor_id, scenario_id, **patch,
            expected_spec_version=spec.version, commit_changes=False,
        )
        scenario = edited["scenario"]
        revision = (await service.get_spec(spec.id)).version
    else:
        await validate_execution_scope_links(service.db, spec, [patch])
        fields = {**patch, "id": f"ts_{uuid4().hex}", "status": "draft"}
        if links := patch.get("linked_criteria"):
            resolved, unresolved = resolve_linked_criteria_to_ids(links, spec.acceptance_criteria or [])
            if unresolved:
                raise LiteToolError("VALIDATION_ERROR", "unresolved_criteria", "Use criteria from the current Spec.")
            fields["linked_criteria"] = resolved
        scenario = TestScenario.model_validate(fields).model_dump(mode="json")
        existing = spec.test_scenarios or []
        update = SpecUpdate(
            test_scenarios=[*existing, scenario], expected_spec_version=spec.version,
            expected_scenario_snapshot=scenario_collection_snapshot(
                board_id=spec.board_id, spec_id=spec.id, version=spec.version,
                edition=spec.edition, scenarios=existing,
            ),
        )
        saved_spec = await service.update_spec(spec.id, actor.actor_id, update)
        revision = saved_spec.version
        scenario = saved_spec.test_scenarios[-1]
    projected = TestScenario.model_validate(scenario)
    linked_cards = await uow.lite_progress.scenario_card_links(
        board_id=spec.board_id, spec_id=spec.id, scenario_id=projected.id,
        declared_card_ids=frozenset(projected.linked_task_ids or ()),
    )
    return {"scenario": projected.model_dump(mode="json"), "revision": revision, "linked_cards": linked_cards}


async def _save(
    arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, *, child_type: str,
) -> dict:
    board_id, spec_id = arguments["board_id"], arguments["spec_id"]
    await uow.begin_write()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    spec = await uow.services.specs.get_spec(spec_id)
    if spec is None or spec.board_id != board_id or spec.archived:
        raise EntityNotFoundError("spec", spec_id)

    updating = f"{child_type}_id" in arguments
    if child_type == "criterion":
        action = "update" if updating else "create"
        permission = f"spec.structured_entity.acceptance_criterion.{action}"
    else:
        permission = "spec.tests.edit" if updating else "spec.tests.create"
    state = {"entity": "spec", "state": entity_state(spec)}
    await require_all(
        actor, PermissionRequirement("spec.entity.read", **state),
        PermissionRequirement(permission, **state), uow=uow, board_id=board_id,
    )

    expected = int(arguments["expected_revision"])
    key = {
        "actor": actor, "board_id": board_id, "operation": f"pulse_{child_type}_save",
        "request_id": arguments["request_id"],
        "request_digest": delivery_digest({**arguments, "expected_revision": expected}),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay
    if spec.version != expected:
        raise LiteMutationConflict("spec_revision_changed")
    try:
        apply = _criterion if child_type == "criterion" else _scenario
        response = await apply(arguments, actor, uow, spec)
    except LiteToolError:
        raise
    except (SubjectEditRequiresDraftError, SpecLockedError) as exc:
        raise LiteToolError("POLICY_BLOCKED", "draft_required", "This edit requires an editable Draft Spec.") from exc
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("spec_revision_changed") from exc
    except ValueError as exc:
        if str(exc) in {"spec_version_conflict", "scenario_snapshot_conflict"}:
            raise LiteMutationConflict("spec_revision_changed") from exc
        if str(exc).startswith("scenario_not_found:"):
            raise EntityNotFoundError("scenario", arguments.get("scenario_id")) from exc
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_child", "The Spec did not accept this change.") from exc

    uow.lite_progress.remember(**key, response=response)
    return response


async def save_criterion(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    return await _save(arguments, actor, uow, child_type="criterion")


async def save_scenario(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    return await _save(arguments, actor, uow, child_type="scenario")
