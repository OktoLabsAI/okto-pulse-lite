"""Scope-aware Lite authoring over the native Spec child writers."""

from uuid import uuid4

from pydantic import ConfigDict, ValidationError

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.mcp_spec_crud import McpAddDecisionCommand, McpAddDecisionUseCase
from core.application.use_cases.mutation_permissions import entity_state
from core.domain.criterion_verification import CriterionVerification
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.domain.requirement_verification import VerificationQualifiedModel
from core.models.schemas import Decision, SpecUpdate, TestScenario, scenario_collection_snapshot
from core.ports.application_persistence import ApplicationRecord
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.services.analytics_service import resolve_linked_criteria_to_ids, spec_coverage_summary, spec_saturation_envelope
from core.domain.spec_content_lock import SpecLockedError
from core.services.spec_structured_entities import (
    STRUCTURED_SPEC_ENTITY_FIELDS,
    StructuredSpecEntityCommand,
    StructuredSpecEntityErrorCode,
    StructuredSpecEntityResult,
)
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError, stale_revision


class LiteCriterion(CriterionVerification):
    id: str
    text: str
    title: str | None = None
    locale: str | None = None
    status: str | None = None
    notes: str | None = None
    linked_task_ids: list[str] | None = None


class LiteTextRequirement(VerificationQualifiedModel):
    model_config = ConfigDict(json_schema_extra={"additionalProperties": False})

    id: str
    text: str
    title: str | None = None
    locale: str | None = None
    status: str | None = None
    notes: str | None = None
    linked_task_ids: list[str] | None = None


_REQUIREMENT_TYPES = {
    "functional": "functional_requirement",
    "technical": "technical_requirement",
    "business_rule": "business_rule",
    "api_contract": "api_contract",
    "integration": "integration_requirement",
    "observability": "observability_requirement",
}

_STRUCTURED_ERRORS = {
    StructuredSpecEntityErrorCode.AUTHORIZATION_DENIED: "POLICY_BLOCKED",
    StructuredSpecEntityErrorCode.SPEC_LOCKED: "POLICY_BLOCKED",
    StructuredSpecEntityErrorCode.ENTITY_NOT_FOUND: "NOT_FOUND",
    StructuredSpecEntityErrorCode.SPEC_NOT_FOUND: "NOT_FOUND",
    StructuredSpecEntityErrorCode.VERSION_CONFLICT: "CONFLICT",
}


async def _apply_structured(
    actor: ActorContext, uow: CommunityUnitOfWork, spec, *,
    entity_type: str, entity_id: str | None, patch: dict,
) -> tuple[dict, ApplicationRecord, StructuredSpecEntityResult]:
    spec_service = uow.services.specs
    await spec_service.validate_scope_links(spec, [patch])
    result = await uow.services.structured_specs.apply(StructuredSpecEntityCommand(
        board_id=spec.board_id, spec_id=spec.id, actor_id=actor.actor_id,
        entity_type=entity_type, entity_id=entity_id,
        operation="update" if entity_id else "create",
        payload=patch, expected_spec_version=spec.version, expected_spec_edition=spec.edition,
    ))
    if not result.success:
        code = _STRUCTURED_ERRORS.get(result.error_code, "VALIDATION_ERROR")
        detail = result.error_message if code == "VALIDATION_ERROR" else None
        raise LiteToolError(code, result.error_code or "invalid_spec_child",
                            detail[:1800] if detail else "The Spec did not accept this change.",
                            retryable=code == "CONFLICT", details={
                                "entity_type": entity_type, "fields": sorted(f"patch.{field}" for field in patch),
                            })
    saved_spec = await spec_service.get_spec(spec.id)
    collection = getattr(saved_spec, STRUCTURED_SPEC_ENTITY_FIELDS[entity_type])
    item = next(row for row in collection if isinstance(row, dict) and row.get("id") == result.entity_id)
    return item, saved_spec, result


async def _criterion(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, spec) -> dict:
    item, _, change = await _apply_structured(
        actor, uow, spec, entity_type="acceptance_criterion",
        entity_id=arguments.get("criterion_id"), patch=arguments["patch"],
    )
    criterion = LiteCriterion.model_validate({key: item[key] for key in LiteCriterion.model_fields if key in item})
    return {
        "criterion": criterion.model_dump(mode="json", exclude_unset=True),
        "revision": change.spec_version,
        "ownership": [{"type": "card", "id": card_id} for card_id in criterion.linked_task_ids or ()],
    }


async def _requirement(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, spec) -> dict:
    kind = arguments["kind"]
    item, saved_spec, change = await _apply_structured(
        actor, uow, spec, entity_type=_REQUIREMENT_TYPES[kind],
        entity_id=arguments.get("requirement_id"), patch=arguments["patch"],
    )
    if kind in {"functional", "technical"}:
        item = LiteTextRequirement.model_validate(item).model_dump(mode="json", exclude_unset=True)
    response = {"requirement": item, "revision": change.spec_version}
    if kind in {"business_rule", "api_contract", "integration", "observability"}:
        response["saturation"] = spec_saturation_envelope(spec_coverage_summary(saved_spec))
    if kind == "api_contract" and arguments.get("requirement_id"):
        response["changed_fields"] = change.changed_fields
    return response


async def _decision(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, spec) -> dict:
    patch = arguments["patch"]
    supersedes = patch.get("supersedes_decision_id")
    if supersedes is None:
        item, saved_spec, change = await _apply_structured(
            actor, uow, spec, entity_type="decision",
            entity_id=arguments.get("decision_id"), patch=patch,
        )
        revision = change.spec_version
    else:
        previous = next((row for row in spec.decisions or () if row.get("id") == supersedes), None)
        if previous is None:
            raise EntityNotFoundError("decision", supersedes)
        if previous.get("status", "active") != "active":
            raise LiteToolError("POLICY_BLOCKED", "decision_not_active", "Only an active decision can be superseded.")
        service = uow.services.specs
        await service.validate_scope_links(spec, [patch])
        decision_id = f"dec_{uuid4().hex}"
        result = await McpAddDecisionUseCase().execute(
            McpAddDecisionCommand(
                spec.id, decision_id, patch["title"], patch["rationale"],
                context=patch.get("context"), alternatives=patch.get("alternatives_considered"),
                supersedes_decision_id=supersedes, linked_requirement_tokens=patch.get("linked_requirements"),
                notes=patch.get("notes"), verification=patch.get("verification"),
                linked_task_ids=patch.get("linked_task_ids"),
            ),
            actor=actor, uow=uow, commit_changes=False,
        )
        if result.unresolved_tokens:
            raise LiteToolError("VALIDATION_ERROR", "unresolved_requirements", "Use requirements from the current Spec.")
        if result.supersede_not_found:
            raise EntityNotFoundError("decision", supersedes)
        saved_spec = await service.get_spec(spec.id)
        item = next(row for row in saved_spec.decisions if row["id"] == decision_id)
        revision = saved_spec.version
    decision = Decision.model_validate(item)
    return {
        "decision": decision.model_dump(mode="json"),
        "revision": revision,
        "supersedes": decision.supersedes_decision_id,
        "decisions_total": len(saved_spec.decisions),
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
        diagnostics = {
            "updated_fields": edited["updated_fields"],
            "evidence_invalidated": edited["evidence_invalidated"],
        }
        revision = (await service.get_spec(spec.id)).version
    else:
        await service.validate_scope_links(spec, [patch])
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
        diagnostics = {"saturation": spec_saturation_envelope(spec_coverage_summary(saved_spec))}
    projected = TestScenario.model_validate(scenario)
    linked_cards = await uow.lite_progress.scenario_card_links(
        board_id=spec.board_id, spec_id=spec.id, scenario_id=projected.id,
        declared_card_ids=frozenset(projected.linked_task_ids or ()),
    )
    return {
        "scenario": projected.model_dump(mode="json"), "revision": revision,
        "linked_cards": linked_cards, **diagnostics,
    }


_WRITERS = {
    "criterion": _criterion, "requirement": _requirement, "scenario": _scenario, "decision": _decision,
}


async def _save(
    arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, *, child_type: str,
) -> dict:
    board_id = arguments["board_id"]
    spec_id = arguments["scope_ref"]["id"] if child_type == "decision" else arguments["spec_id"]
    await uow.begin_write()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    spec = await uow.services.specs.get_spec(spec_id)
    if spec is None or spec.board_id != board_id:
        raise EntityNotFoundError("spec", spec_id)

    updating = f"{child_type}_id" in arguments
    if child_type == "scenario":
        permissions = ["spec.tests.edit" if updating else "spec.tests.create"]
    else:
        entity_type = {"criterion": "acceptance_criterion", "decision": "decision"}.get(child_type)
        if child_type == "requirement":
            entity_type = _REQUIREMENT_TYPES[arguments["kind"]]
        action = "update" if updating else "create"
        permissions = [f"spec.structured_entity.{entity_type}.{action}"]
        if child_type == "decision" and arguments["patch"].get("supersedes_decision_id"):
            permissions.append("spec.structured_entity.decision.supersede")
    state = {"entity": "spec", "state": entity_state(spec)}
    await require_all(
        actor, PermissionRequirement("spec.entity.read", **state),
        *(PermissionRequirement(permission, **state) for permission in permissions),
        uow=uow, board_id=board_id,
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
    if spec.archived:
        raise EntityNotFoundError("spec", spec_id)
    if spec.version != expected:
        raise stale_revision("spec", expected, spec.version)
    try:
        response = await _WRITERS[child_type](arguments, actor, uow, spec)
    except LiteToolError:
        raise
    except (SubjectEditRequiresDraftError, SpecLockedError) as exc:
        raise LiteToolError("POLICY_BLOCKED", "draft_required", "This edit requires an editable Draft Spec.") from exc
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("spec_revision_changed") from exc
    except ValidationError as exc:
        issues = exc.errors(include_input=False, include_context=False, include_url=False)
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_child", "Correct the reported Spec fields.", details={
            "issues": [{"field": ".".join(map(str, issue["loc"])), "message": issue["msg"]} for issue in issues[:12]],
        }) from exc
    except ValueError as exc:
        if str(exc) in {"spec_version_conflict", "scenario_snapshot_conflict"}:
            raise LiteMutationConflict("spec_revision_changed") from exc
        if str(exc).startswith("scenario_not_found:"):
            raise EntityNotFoundError("scenario", arguments.get("scenario_id")) from exc
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_child", str(exc)[:1800] or "The Spec did not accept this change.") from exc

    uow.lite_progress.remember(**key, response=response)
    return response


async def save_criterion(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    return await _save(arguments, actor, uow, child_type="criterion")


async def save_scenario(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    return await _save(arguments, actor, uow, child_type="scenario")


async def save_requirement(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    return await _save(arguments, actor, uow, child_type="requirement")


async def save_decision(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    if arguments["scope_ref"]["type"] == "refinement":
        from pulse_lite.inbound.lite_mcp_research_decisions import save_research_decision

        return await save_research_decision(arguments, actor, uow)
    return await _save(arguments, actor, uow, child_type="decision")
