"""Bind each Lite task link to the native Spec and Card rules."""

from core.application.errors import CardOperationError
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.card_traceability import LinkCardTraceabilityCommand, LinkCardTraceabilityUseCase
from core.application.use_cases.spec_crud import LinkCardToSpecCommand, LinkCardToSpecUseCase
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.domain.spec_content_lock import SpecLockedError
from core.models.schemas import SpecUpdate
from core.ports.guideline_policy import GuidelinePolicySubjectConflict, GuidelinePolicyVersionConflict
from core.services.analytics_service import spec_coverage_summary, spec_saturation_envelope
from core.services.card_operational_freeze import require_card_operational_mutation_allowed
from core.services.card_traceability import TRACEABILITY_TARGET_FIELDS, TraceabilityTargetNotFoundError
from pulse_lite.adapters.sqlalchemy_lite_progress import RELATION_RECEIPT, LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target


TASK_LINK_TARGETS = {
    "spec": "card.entity.link_spec",
    "test_scenario": "card.link_to.scenario",
    "functional_requirement": "spec.structured_entity.functional_requirement.link_task",
    "business_rule": "card.link_to.rule",
    "decision": "spec.structured_entity.decision.link_task",
    "technical_requirement": "card.link_to.tr",
    "api_contract": "card.link_to.contract",
    "integration_requirement": "card.link_to.ir",
    "observability_requirement": "card.link_to.or",
}
_AUTHORING_FIELDS = {
    "decision": "decisions",
    "technical_requirement": "technical_requirements",
    "api_contract": "api_contracts",
    "integration_requirement": "integration_requirements",
    "observability_requirement": "observability_requirements",
}
_LOCKED_TRACEABILITY = {"decision", "technical_requirement"}


async def _link_spec_child(spec, card, target: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> tuple[bool, bool]:
    kind, target_id = target["type"], target["id"]
    if kind in TRACEABILITY_TARGET_FIELDS:
        result = await LinkCardTraceabilityUseCase().execute(
            LinkCardTraceabilityCommand(spec.id, card.id, [(kind, target_id)]),
            actor=actor, uow=uow, commit_changes=False,
        )
        return bool(result.link.changed), kind == "functional_requirement"

    require_card_operational_mutation_allowed(card, operation="link_card_traceability")
    field = _AUTHORING_FIELDS[kind]
    items = [dict(item) if isinstance(item, dict) else item for item in getattr(spec, field) or ()]
    item = next((item for item in items if isinstance(item, dict) and item.get("id") == target_id), None)
    if item is None:
        raise EntityNotFoundError(kind, target_id)
    links = list(item.get("linked_task_ids") or ())
    changed = card.id not in links
    if changed:
        item["linked_task_ids"] = links + [card.id]
    service = uow.services.specs
    traceability_only = False
    try:
        updated = await service.update_spec(spec.id, actor.actor_id, SpecUpdate(**{field: items}))
    except (SpecLockedError, SubjectEditRequiresDraftError):
        if kind not in _LOCKED_TRACEABILITY:
            raise
        updated, changed, _ = await service.append_locked_traceability_task_link(
            spec.id, actor.actor_id, target_field=field, target_id=target_id, card_id=card.id,
        )
        traceability_only = True
    if updated is None:
        raise EntityNotFoundError("spec", spec.id)
    return changed, traceability_only


async def link_task(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id, source, target = (arguments[key] for key in ("board_id", "source", "target"))
    board = await _accessible_board(board_id, actor, uow)
    kind = target["type"]
    await require_all(actor, PermissionRequirement(TASK_LINK_TARGETS[kind]), uow=uow, board_id=board_id)
    key = {
        "actor": actor, "board_id": board_id, "operation": RELATION_RECEIPT,
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    spec_id = target["id"] if kind == "spec" else arguments["spec_id"]
    if replay is not None:
        await _target(board_id, source["type"], source["id"], actor, uow, board=board, include_archived=True)
        for impact in replay["graph_impacts"]:
            if impact["type"] == "spec":
                await _target(board_id, "spec", impact["id"], actor, uow, board=board, include_archived=True)
        return replay

    spec = (await _target(board_id, "spec", spec_id, actor, uow, board=board, include_archived=True)).entity
    card_target = await _target(board_id, source["type"], source["id"], actor, uow, board=board, include_archived=True)
    if (spec.version, spec.edition) != (arguments["expected_revision"], arguments["expected_edition"]):
        raise LiteMutationConflict("spec_revision_changed")
    if card_target.revision != arguments["expected_card_revision"]:
        raise LiteMutationConflict("card_revision_changed")

    card = card_target.entity
    impacts = [source, target]
    try:
        if kind == "spec":
            previous = card.spec_id
            await LinkCardToSpecUseCase().execute(
                LinkCardToSpecCommand(spec.id, card.id), actor=actor, uow=uow, commit_changes=False,
            )
            changed = previous != spec.id
            traceability_only = False
            if previous is not None and changed:
                impacts.append({"type": "spec", "id": previous})
        else:
            changed, traceability_only = await _link_spec_child(spec, card, target, actor, uow)
            impacts.append({"type": "spec", "id": spec.id})
        await uow.prepare_mutation_result()
    except TraceabilityTargetNotFoundError as exc:
        raise EntityNotFoundError(kind, target["id"]) from exc
    except (GuidelinePolicySubjectConflict, GuidelinePolicyVersionConflict) as exc:
        raise LiteMutationConflict("task_link_revision_changed") from exc
    except CardOperationError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, exc.message) from exc
    except (SpecLockedError, SubjectEditRequiresDraftError) as exc:
        raise LiteToolError("POLICY_BLOCKED", "spec_content_locked", "This task link requires editable Spec content.") from exc
    except ValueError as exc:
        raise LiteToolError("POLICY_BLOCKED", "task_link_rejected", "The native service rejected this task link.") from exc

    # The Community persistence layer can advance the technical revision at flush.
    spec = await uow.services.specs.get_spec(spec_id)
    if spec is None:
        raise EntityNotFoundError("spec", spec_id)
    linked_task_ids = [card.id]
    if kind != "spec":
        field = TRACEABILITY_TARGET_FIELDS.get(kind) or _AUTHORING_FIELDS[kind]
        item = next(entry for entry in getattr(spec, field)
                    if isinstance(entry, dict) and entry.get("id") == target["id"])
        linked_task_ids = list(item["linked_task_ids"])
    details = {
        "card_revision": await uow.lite_progress.card_revision(board_id=board_id, card_id=card.id),
        "link_changed": changed,
        "traceability_only": traceability_only,
        "linked_task_ids": linked_task_ids,
    }
    if kind != "spec":
        details["saturation"] = spec_saturation_envelope(spec_coverage_summary(spec))
    if kind == "functional_requirement":
        details["coverage_note"] = "Functional Requirement coverage is computed from Business Rules linked to the requirement."
    response = {
        "relation": {"source": source, "target": target, "type": "link_task", "operation": "add"},
        "revision": spec.version, "graph_impacts": impacts, "task_link": details,
    }
    uow.lite_progress.remember(**key, response=response)
    return response
