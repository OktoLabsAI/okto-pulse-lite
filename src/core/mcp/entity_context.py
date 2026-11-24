"""Native MCP context reads over the Core unit-of-work and projection contracts."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Mapping
from contextlib import AsyncExitStack, nullcontext
from types import SimpleNamespace
from typing import Any

from core.application.use_cases.base import ActorContext
from core.domain.permissions import check_permission
from core.mcp.cancellation_projection import project_cancellation
from core.mcp.entity_projection import (
    _card_subject_version,
    _project_api_contracts,
    _require_boolean,
)
from core.ports.application_persistence import ApplicationFilter, ApplicationQuery
from core.repositories.interfaces.unit_of_work import PulseUnitOfWork, UnitOfWorkFactory
from core.runtime_registry import resolve_unit_of_work_factory
from core.services.analytics_service import (
    decisions_stats as _decisions_stats,
    filter_decisions_by_status as _filter_decisions_by_status,
    render_decisions_markdown as _render_decisions_markdown,
    spec_coverage_summary as _spec_coverage,
)
from core.services.code_traceability_gate import resolve_code_evidence_coverage_skip
from core.services.gate_contracts import (
    operational_flow_for_test_card,
    spec_gate_readiness,
    task_gate_readiness,
)
from core.services.knowledge_governance_projection import serialize_knowledge_base as _serialize_knowledge_base
from core.services.reference_resolution import (
    resolve_entity_context_references,
    resolve_spec_references,
    resolve_task_context_references,
    serialize_parent_ideation_context,
)
from core.services.test_scenario_lifecycle import scenario_has_authenticated_required_evidence


def _mcp_check_permission(
    permissions: Any,
    granular_permission: str,
) -> str | None:
    """Check the exact canonical operation supplied by the tool."""
    if isinstance(permissions, (list, tuple, set)) and "*" in permissions:
        permissions = None
    return check_permission(permissions, granular_permission)


def _mcp_check_architecture_permission(
    permissions: Any,
    parent_type: str,
    action: str,
) -> str | None:
    return _mcp_check_permission(
        permissions,
        f"{parent_type}.architecture.{action}",
    )


_GATE_CONTENT_VALUE_MISSING = object()


_TASK_GATE_CARD_SELECT_FIELDS = (
    "id",
    "board_id",
    "title",
    "status",
    "policy_version",
    "cancellation_reason",
    "cancelled_by",
    "cancelled_at",
    "priority",
    "assignee_id",
    "labels",
    "card_type",
    "test_scenario_ids",
    "due_date",
    "created_by",
    "created_at",
    "severity",
    "origin_task_id",
    "linked_test_task_ids",
    "spec_id",
    "current_rejection_kind",
    "current_rejection_id",
    "current_rejection_code",
    "current_rejection_summary",
    # Gate history is projected as five scalar JSON objects plus an exact
    # count.  The persistence adapter must not return the complete JSON body.
    "validations_count",
    "recent_validation_1",
    "recent_validation_2",
    "recent_validation_3",
    "recent_validation_4",
    "recent_validation_5",
)


_TASK_GATE_SPEC_SELECT_FIELDS = (
    "id",
    "board_id",
    "title",
    "status",
    "edition",
    "version",
    "require_task_validation",
    "validation_min_confidence",
    "validation_min_completeness",
    "validation_max_drift",
)


_TASK_GATE_BOARD_SELECT_FIELDS = ("id", "settings")


def _gate_record_value(record: object, field_name: str) -> Any:
    """Read one already-loaded base-record value without lazy relationship IO."""

    values = getattr(record, "values", None)
    if isinstance(values, Mapping):
        return values.get(field_name, _GATE_CONTENT_VALUE_MISSING)
    if isinstance(record, Mapping):
        return record.get(field_name, _GATE_CONTENT_VALUE_MISSING)
    # The bounded gate path is intentionally defined over the application
    # persistence record contract.  Unknown record implementations fail closed
    # as "not loaded" instead of probing attributes that could be lazy relations.
    return _GATE_CONTENT_VALUE_MISSING


def _gate_content_section_metadata(
    value: Any = _GATE_CONTENT_VALUE_MISSING,
    *,
    materialization: str = "available_not_copied",
    reason: str = "omitted_from_gate_scope",
) -> dict[str, Any]:
    """Return bounded presence/count metadata without serializing ``value``."""

    if value is _GATE_CONTENT_VALUE_MISSING:
        return {
            "presence": "unknown",
            "materialization": "not_loaded",
            "reason": reason,
        }

    metadata: dict[str, Any] = {
        "presence": "present",
        "materialization": materialization,
        "reason": reason,
    }
    if value is None:
        metadata["presence"] = "empty"
    elif isinstance(value, str):
        metadata["character_count"] = len(value)
        if not value:
            metadata["presence"] = "empty"
    elif isinstance(value, Mapping):
        metadata["field_count"] = len(value)
        if not value:
            metadata["presence"] = "empty"
    elif isinstance(value, (list, tuple, set, frozenset)):
        metadata["item_count"] = len(value)
        if not value:
            metadata["presence"] = "empty"
    return metadata


async def _gate_select_application_record(
    services: Any,
    *,
    entity: str,
    record_id: str,
    select_fields: tuple[str, ...],
) -> Any | None:
    """Read one bounded application record through the hexagonal query port."""

    records = await services.list_application_records(
        ApplicationQuery(
            entity=entity,
            filters=(ApplicationFilter("id", "eq", record_id),),
            limit=1,
            select_fields=select_fields,
        )
    )
    return records[0] if records else None


async def _gate_select_dependencies(services: Any, card_id: str, board_id: str) -> list[Any]:
    """Resolve dependency identity/state without loading dependent card bodies."""

    links = await services.list_application_records(
        ApplicationQuery(
            entity="card_dependency",
            filters=(ApplicationFilter("card_id", "eq", card_id),),
            select_fields=("depends_on_id",),
        )
    )
    dependency_ids = tuple(
        str(link.depends_on_id)
        for link in links
        if getattr(link, "depends_on_id", None)
    )
    if not dependency_ids:
        return []
    return list(
        await services.list_application_records(
            ApplicationQuery(
                entity="card",
                filters=(ApplicationFilter("id", "in", dependency_ids), ApplicationFilter("board_id", "eq", board_id)),
                select_fields=("id", "title", "status"),
            )
        )
    )


def _gate_recent_validations(record: object) -> tuple[list[dict[str, Any]], int]:
    """Decode the bounded validation window returned by persistence.

    Slots are selected newest-first by persistence. Core reverses them to keep
    the historical oldest-to-newest order within the latest window. Malformed
    scalar projections fail closed; this path never falls back to the complete
    ``validations`` JSON field.
    """

    try:
        total_count = max(0, int(_gate_record_value(record, "validations_count")))
    except (TypeError, ValueError):
        total_count = 0
    newest_first: list[dict[str, Any]] = []
    for index in range(1, 6):
        value = _gate_record_value(record, f"recent_validation_{index}")
        if value in (_GATE_CONTENT_VALUE_MISSING, None, ""):
            continue
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValueError("gate_validation_projection_invalid") from exc
        if not isinstance(value, Mapping):
            raise ValueError("gate_validation_projection_invalid")
        newest_first.append(dict(value))
    return list(reversed(newest_first)), total_count


async def _gate_reviewer_executed_card(
    services: Any,
    *,
    card_id: str,
    reviewer_id: str,
) -> bool:
    """Check conclusion authorship server-side without loading conclusions."""

    records = await services.list_application_records(
        ApplicationQuery(
            entity="card",
            filters=(
                ApplicationFilter("id", "eq", card_id),
                ApplicationFilter("conclusion_actor_id", "eq", reviewer_id),
            ),
            limit=1,
            select_fields=("id",),
        )
    )
    return bool(records)


async def _mcp_code_traceability_projection(
    *,
    uow: Any,
    actor: Any,
    board_id: str,
    subject_type: str,
    subject_id: str,
    subject_version: int,
    profile: str,
    context_scope: str = "all",
) -> dict[str, Any]:
    """Return the Core projection, never an external source observation."""

    from core.application.use_cases.code_traceability import (
        GetCodeTraceabilityProjectionUseCase,
    )
    from core.domain.code_traceability import (
        CodeTraceabilityContextScope,
        CodeTraceabilityProjectionProfile,
        CodeTraceabilitySubjectType,
    )
    from core.ports.code_traceability import (
        CodeTraceabilityProjectionQuery,
    )
    from core.services.code_traceability_gate import (
        resolve_code_traceability_settings,
    )

    resolved_profile = {
        "summary": CodeTraceabilityProjectionProfile.SUMMARY,
        "detail": CodeTraceabilityProjectionProfile.DETAIL,
        "full": CodeTraceabilityProjectionProfile.FULL,
    }.get(profile, CodeTraceabilityProjectionProfile.SUMMARY)
    resolved_scope = (
        CodeTraceabilityContextScope.GATE
        if context_scope == "gate"
        else CodeTraceabilityContextScope.DEFAULT
    )
    try:
        projection = await GetCodeTraceabilityProjectionUseCase().execute(
            CodeTraceabilityProjectionQuery(
                board_id=board_id,
                subject_type=CodeTraceabilitySubjectType(subject_type),
                subject_id=subject_id,
                subject_version=subject_version,
                profile=resolved_profile,
                context_scope=resolved_scope,
            ),
            actor=actor,
            uow=uow,
        )
        return projection.as_dict()
    except (AttributeError, RuntimeError, ValueError) as exc:
        board = await uow.services.boards.get_board(board_id)
        settings = resolve_code_traceability_settings(
            getattr(board, "settings", None) if board else None
        )
        blocking = settings.mode.value == "blocking"
        return {
            "subject_type": subject_type,
            "subject_id": subject_id,
            "subject_version": subject_version,
            "gate_readiness": {
                "mode": settings.mode.value,
                "allowed": not blocking,
                "passed": False,
                "blockers": [
                    {
                        "code": "code_investigation_currentness_unknown",
                        "message": (
                            "Structured Code Traceability projection is unavailable."
                        ),
                        "blocking": blocking,
                        "details": {"reason": type(exc).__name__},
                        "remediation": [],
                    }
                ],
            },
        }


def _dump_model(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _mcp_spec_coverage_summary(spec: Any) -> dict[str, Any]:
    """Return canonical coverage plus the legacy get_spec_context aliases."""
    cards = list(getattr(spec, "cards", None) or [])
    coverage = _spec_coverage(spec, cards=cards)
    return {
        **coverage,
        "acceptance_criteria_total": coverage.get("ac_total", 0),
        "acceptance_criteria_covered": coverage.get("ac_covered", 0),
        "uncovered_indices": coverage.get("ac_uncovered_indices", []),
        "test_scenarios_total": coverage.get("scenarios_total", 0),
        "business_rules_total": coverage.get("brs_total", 0),
        "api_contracts_total": coverage.get("contracts_total", 0),
        "integration_requirements_total": coverage.get("irs_total", 0),
        "observability_requirements_total": coverage.get("ors_total", 0),
        "cards_total": coverage.get("cards_total", len(cards)),
        "cards_done": coverage.get("cards_done", 0),
    }


def _entity_context_uow(
    actor: ActorContext, existing: PulseUnitOfWork | None,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory] | None,
):
    if existing is not None:
        return nullcontext(existing)
    return (unit_of_work_factory or resolve_unit_of_work_factory)()(actor=actor)


async def _mcp_architecture_for_parent(
    services,
    parent_type: str,
    parent_id: str,
    *,
    include_payloads: bool = False,
    permissions: Any = None,
) -> list[dict[str, Any]]:
    if permissions is not None:
        action = "render" if include_payloads else "read"
        if _mcp_check_architecture_permission(permissions, parent_type, action):
            return []

    repo = services.architecture_designs
    designs = await repo.list(parent_type, parent_id, include_payloads=include_payloads)
    if include_payloads:
        return [_dump_model(repo.to_response(design)) for design in designs]
    return [_dump_model(repo.to_response(design)) for design in designs]


def _knowledge_propagation_error(error: Exception) -> str:
    from core.application.knowledge_propagation_projection import (
        project_knowledge_propagation_error,
    )

    return json.dumps(project_knowledge_propagation_error(error), default=str)


async def read_native_card_context(
    board_id: str,
    card_id: str,
    *,
    actor: ActorContext,
    uow: PulseUnitOfWork | None = None,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory] | None = None,
    include_knowledge: bool = True,
    include_mockups: bool = True,
    include_qa: bool = True,
    include_comments: bool = True,
    include_architecture: bool = True,
    include_superseded: bool = False,
    profile: str = "summary",
    context_scope: str = "all",
) -> str:
    """Project Card details and readiness from one read snapshot."""
    can_read_task_validations = (
        check_permission(actor.permissions, "card.validation.read") is None
    )

    from core.mcp.projection_envelope import (
        resolve_profile as _resolve_profile,
    )
    from core.mcp.projection_envelope import (
        unsupported_projection_error as _unsupported_projection_error,
    )

    _resolved_profile = _resolve_profile(profile)
    if _resolved_profile is None:
        return json.dumps(_unsupported_projection_error(profile))
    from core.mcp.context_projection import (
        resolve_task_context_scope,
        unsupported_task_context_scope_error,
    )

    _resolved_context_scope = resolve_task_context_scope(context_scope)
    if _resolved_context_scope is None or (
        _resolved_context_scope == "gate" and _resolved_profile != "full"
    ):
        return json.dumps(
            unsupported_task_context_scope_error(
                context_scope,
                profile=profile,
            )
        )

    _inc_kb = _require_boolean(include_knowledge)
    _inc_mockups = _require_boolean(include_mockups)
    _inc_qa = _require_boolean(include_qa)
    _inc_comments = _require_boolean(include_comments)
    _inc_architecture = _require_boolean(include_architecture)
    _inc_superseded = _require_boolean(include_superseded)
    _gate_scope = _resolved_context_scope == "gate"
    _gate_manifest_inventory: dict[str, dict[str, Any]] = {}

    if actor.board_id != board_id:
        return json.dumps({"error": "Card not found"})
    async with _entity_context_uow(actor, uow, unit_of_work_factory) as uow:
        await uow.begin_consistent_read()
        card_service = uow.services.cards
        card = (
            await _gate_select_application_record(
                uow.services,
                entity="card",
                record_id=card_id,
                select_fields=_TASK_GATE_CARD_SELECT_FIELDS,
            )
            if _gate_scope
            else await card_service.get_card(card_id)
        )

        if not card or card.board_id != board_id:
            return json.dumps({"error": "Card not found"})
        spec = None
        if card.spec_id:
            spec_service = uow.services.specs
            _gate_spec_select_fields = _TASK_GATE_SPEC_SELECT_FIELDS
            if _gate_scope and card.test_scenario_ids:
                _gate_spec_select_fields += ("test_scenarios",)
            if _gate_scope and card.card_type and card.card_type.value == "test":
                _gate_spec_select_fields += ("acceptance_criteria",)
            spec = (
                await _gate_select_application_record(
                    uow.services,
                    entity="spec",
                    record_id=card.spec_id,
                    select_fields=_gate_spec_select_fields,
                )
                if _gate_scope
                else await spec_service.get_spec(card.spec_id)
            )
            if spec is None or spec.board_id != board_id:
                return json.dumps({"error": "Card not found"})

        _gate_validations: list[dict[str, Any]] = []
        _gate_validation_count = 0
        if _gate_scope and can_read_task_validations:
            _gate_validations, _gate_validation_count = _gate_recent_validations(card)
        if _inc_kb and not _gate_scope:
            from core.application.effective_knowledge_read import (
                project_effective_knowledge,
            )
            from core.ports.knowledge_propagation import (
                KnowledgePropagationPortError,
            )
            from core.services.knowledge_propagation import (
                KnowledgePropagationServiceError,
            )

            try:
                card = await project_effective_knowledge(
                    uow.services,
                    card,
                    target_type="card",
                )
            except (
                KnowledgePropagationPortError,
                KnowledgePropagationServiceError,
            ) as exc:
                return _knowledge_propagation_error(exc)

        result: dict = {
            "card": {
                "id": card.id,
                "title": card.title,
                **(
                    {}
                    if _gate_scope
                    else {
                        "description": card.description,
                        "details": card.details,
                    }
                ),
                "status": card.status.value,
                "subject_version": _card_subject_version(card),
                **project_cancellation(card),
                "priority": card.priority.value,
                "assignee_id": card.assignee_id,
                "labels": card.labels or [],
                "card_type": card.card_type.value if card.card_type else "normal",
                "test_scenario_ids": card.test_scenario_ids or [],
                "due_date": card.due_date.isoformat() if card.due_date else None,
                "created_by": card.created_by,
                "created_at": card.created_at.isoformat(),
                **(
                    {
                        "current_rejection_kind": getattr(
                            card, "current_rejection_kind", None
                        ),
                        "current_rejection_id": getattr(
                            card, "current_rejection_id", None
                        ),
                        "current_rejection_code": getattr(
                            card, "current_rejection_code", None
                        ),
                        "current_rejection_summary": getattr(
                            card, "current_rejection_summary", None
                        ),
                    }
                    if can_read_task_validations
                    else {}
                ),
            },
        }

        if _gate_scope:
            for _path, _field in (
                ("card.description", "description"),
                ("card.details", "details"),
            ):
                _gate_manifest_inventory[_path] = _gate_content_section_metadata(
                    _gate_record_value(card, _field)
                )
            if _inc_mockups:
                _gate_manifest_inventory["card.screen_mockups"] = (
                    _gate_content_section_metadata(
                        _gate_record_value(card, "screen_mockups")
                    )
                )
            if (
                _inc_architecture
                and _mcp_check_architecture_permission(
                    actor.permissions,
                    "card",
                    "read",
                )
                is None
            ):
                _gate_manifest_inventory["card.architecture_designs"] = (
                    _gate_content_section_metadata()
                )
            if _inc_qa:
                _gate_manifest_inventory["card.qa_items"] = (
                    _gate_content_section_metadata()
                )
            if _inc_comments:
                _gate_manifest_inventory["card.comments"] = (
                    _gate_content_section_metadata()
                )
            if _inc_kb:
                _gate_manifest_inventory["card_knowledge_bases"] = (
                    _gate_content_section_metadata(
                        _gate_record_value(card, "knowledge_bases")
                    )
                )

        # Bug card fields
        if card.card_type and card.card_type.value == "bug":
            result["card"]["severity"] = card.severity.value if card.severity else None
            result["card"]["origin_task_id"] = card.origin_task_id
            result["card"]["linked_test_task_ids"] = card.linked_test_task_ids or []
            if not _gate_scope:
                result["card"]["expected_behavior"] = card.expected_behavior
                result["card"]["observed_behavior"] = card.observed_behavior
                result["card"]["steps_to_reproduce"] = card.steps_to_reproduce
                result["card"]["action_plan"] = card.action_plan

        if not _gate_scope and _inc_mockups and card.screen_mockups:
            result["card"]["screen_mockups"] = card.screen_mockups

        card_architecture_designs: list[dict[str, Any]] = []
        if _inc_architecture and not _gate_scope:
            card_architecture_designs = await _mcp_architecture_for_parent(
                uow.services, "card", card_id, permissions=actor.permissions
            )
            result["card"]["architecture_designs"] = card_architecture_designs

        if _inc_qa and not _gate_scope:
            result["card"]["qa_items"] = [
                {
                    "id": q.id,
                    "question": q.question,
                    "answer": q.answer,
                    "asked_by": q.asked_by,
                    "answered_by": q.answered_by,
                }
                for q in card.qa_items
            ]

        if _inc_comments and not _gate_scope:
            result["card"]["comments"] = [
                {
                    "id": c.id,
                    "content": c.content,
                    "author_id": c.author_id,
                    "created_at": c.created_at.isoformat(),
                }
                for c in card.comments
            ]

        # Dependencies
        deps = (
            await _gate_select_dependencies(uow.services, card_id, board_id)
            if _gate_scope
            else [dep for dep in await card_service.get_dependencies(card_id) if dep.board_id == board_id]
        )
        if deps:
            result["card"]["depends_on"] = [
                {"id": d.id, "title": d.title, "status": d.status.value} for d in deps
            ]

        spec_architecture_designs: list[dict[str, Any]] = []
        linked_scenarios: list[Any] = []
        if spec:
            if _inc_kb and not _gate_scope:
                try:
                    spec = await project_effective_knowledge(
                        uow.services,
                        spec,
                        target_type="spec",
                    )
                except (
                    KnowledgePropagationPortError,
                    KnowledgePropagationServiceError,
                ) as exc:
                    return _knowledge_propagation_error(exc)
            if _gate_scope:
                spec_data = {
                    "id": spec.id,
                    "title": spec.title,
                    "status": spec.status.value,
                    "edition": int(getattr(spec, "edition", 1) or 1),
                    "version": spec.version,
                }
                for _path, _field in (
                    ("spec.description", "description"),
                    ("spec.context", "context"),
                    ("spec.functional_requirements", "functional_requirements"),
                    ("spec.technical_requirements", "technical_requirements"),
                    ("spec.acceptance_criteria", "acceptance_criteria"),
                    ("spec.test_scenarios", "test_scenarios"),
                    ("spec.business_rules", "business_rules"),
                    ("spec.api_contracts", "api_contracts"),
                ):
                    _gate_manifest_inventory[_path] = (
                        _gate_content_section_metadata(
                            _gate_record_value(spec, _field)
                        )
                    )

                _decisions = _gate_record_value(spec, "decisions")
                _decision_metadata = _gate_content_section_metadata(_decisions)
                if isinstance(_decisions, list) and not _inc_superseded:
                    _decision_metadata["item_count"] = sum(
                        1
                        for _decision in _decisions
                        if isinstance(_decision, dict)
                        and _decision.get("status") in (None, "active")
                    )
                    if _decision_metadata["item_count"] == 0:
                        _decision_metadata["presence"] = "empty"
                _gate_manifest_inventory["spec.decisions"] = _decision_metadata
                _decision_presence = _decision_metadata.get("presence")
                _decisions_markdown_metadata: dict[str, Any] = {
                    "presence": {
                        "present": "derivable",
                        "empty": "empty",
                    }.get(str(_decision_presence), "unknown"),
                    "materialization": "not_materialized",
                    "reason": "derived_render_omitted_from_gate_scope",
                }
                if "item_count" in _decision_metadata:
                    _decisions_markdown_metadata["item_count"] = int(
                        _decision_metadata["item_count"]
                    )
                _gate_manifest_inventory["spec.decisions_markdown"] = (
                    _decisions_markdown_metadata
                )

                _ir_allowed = (
                    _mcp_check_permission(
                        actor.permissions,
                        "spec.integration_requirements.read",
                    )
                    is None
                )
                if _ir_allowed:
                    _gate_manifest_inventory["spec.integration_requirements"] = (
                        _gate_content_section_metadata(
                            _gate_record_value(spec, "integration_requirements")
                        )
                    )
                _or_allowed = (
                    _mcp_check_permission(
                        actor.permissions,
                        "spec.observability_requirements.read",
                    )
                    is None
                )
                if _or_allowed:
                    _gate_manifest_inventory["spec.observability_requirements"] = (
                        _gate_content_section_metadata(
                            _gate_record_value(spec, "observability_requirements")
                        )
                    )
                if _inc_mockups:
                    _gate_manifest_inventory["spec.screen_mockups"] = (
                        _gate_content_section_metadata(
                            _gate_record_value(spec, "screen_mockups")
                        )
                    )
                if (
                    _inc_architecture
                    and _mcp_check_architecture_permission(
                        actor.permissions,
                        "spec",
                        "read",
                    )
                    is None
                ):
                    _gate_manifest_inventory["spec.architecture_designs"] = (
                        _gate_content_section_metadata()
                    )
                if _inc_qa:
                    _gate_manifest_inventory["spec.qa_items"] = (
                        _gate_content_section_metadata()
                    )
                if _inc_kb:
                    _gate_manifest_inventory["spec.knowledge_bases"] = (
                        _gate_content_section_metadata()
                    )
            else:
                spec_data = {
                    "id": spec.id,
                    "title": spec.title,
                    "description": spec.description,
                    "context": spec.context,
                    "status": spec.status.value,
                    "edition": int(getattr(spec, "edition", 1) or 1),
                    "version": spec.version,
                    "functional_requirements": spec.functional_requirements or [],
                    "technical_requirements": spec.technical_requirements or [],
                    "acceptance_criteria": spec.acceptance_criteria or [],
                    "test_scenarios": spec.test_scenarios or [],
                    "business_rules": spec.business_rules or [],
                    "api_contracts": _project_api_contracts(spec.api_contracts),
                    "decisions": _filter_decisions_by_status(
                        getattr(spec, "decisions", None) or [],
                        include_superseded=_inc_superseded,
                    ),
                    "decisions_stats": _decisions_stats(
                        getattr(spec, "decisions", None) or []
                    ),
                    "decisions_markdown": _render_decisions_markdown(
                        getattr(spec, "decisions", None) or [],
                        include_superseded=_inc_superseded,
                    ),
                }
                if (
                    _mcp_check_permission(
                        actor.permissions,
                        "spec.integration_requirements.read",
                    )
                    is None
                ):
                    spec_data["integration_requirements"] = (
                        getattr(spec, "integration_requirements", None) or []
                    )
                if (
                    _mcp_check_permission(
                        actor.permissions,
                        "spec.observability_requirements.read",
                    )
                    is None
                ):
                    spec_data["observability_requirements"] = (
                        getattr(spec, "observability_requirements", None) or []
                    )

                if _inc_mockups and spec.screen_mockups:
                    spec_data["screen_mockups"] = spec.screen_mockups

                if _inc_architecture:
                    spec_architecture_designs = await _mcp_architecture_for_parent(
                        uow.services, "spec", spec.id, permissions=actor.permissions
                    )
                    spec_data["architecture_designs"] = spec_architecture_designs

                if _inc_qa:
                    spec_data["qa_items"] = [
                        {
                            "id": q.id,
                            "question": q.question,
                            "answer": q.answer,
                            "asked_by": q.asked_by,
                            "answered_by": q.answered_by,
                        }
                        for q in (spec.qa_items or [])
                    ]

                if _inc_kb:
                    spec_data["knowledge_bases"] = [
                        _serialize_knowledge_base(kb)
                        for kb in (spec.knowledge_bases or [])
                    ]

            result["spec"] = spec_data

            # Card-own knowledge bases (JSON field)
            if not _gate_scope and _inc_kb and card.knowledge_bases:
                result["card_knowledge_bases"] = [
                    _serialize_knowledge_base(kb) for kb in card.knowledge_bases
                ]

            # Filter test scenarios relevant to this card
            if card.test_scenario_ids and spec.test_scenarios:
                linked_scenarios = [
                    ts
                    for ts in spec.test_scenarios
                    if ts.get("id") in card.test_scenario_ids
                ]
                result["my_test_scenarios"] = (
                    [
                        {
                            key: scenario[key]
                            for key in ("id", "title", "status", "evidence_present")
                            if key in scenario
                        }
                        if isinstance(scenario, Mapping)
                        else scenario
                        for scenario in linked_scenarios
                    ]
                    if _gate_scope
                    else linked_scenarios
                )
                if _gate_scope:
                    _gate_manifest_inventory["my_test_scenarios"] = (
                        _gate_content_section_metadata(linked_scenarios)
                    )

        if _gate_scope:
            _gate_manifest_inventory["resolved_references"] = {
                "presence": "derivable",
                "materialization": "not_materialized",
                "reason": "derived_references_omitted_from_gate_scope",
            }
        else:
            resolved_references = await asyncio.to_thread(
                resolve_task_context_references,
                card,
                spec,
                include_superseded=_inc_superseded,
                include_content=_inc_kb,
                card_architecture_designs=(
                    card_architecture_designs if _inc_architecture else []
                ),
                spec_architecture_designs=(
                    spec_architecture_designs if _inc_architecture else []
                ),
            )
            if not _inc_kb:
                resolved_references["knowledge_bases"] = []
            if not _inc_mockups:
                resolved_references["screen_mockups"] = []
            if not _inc_architecture:
                resolved_references["architecture_designs"] = []
            result["resolved_references"] = resolved_references
        _card_resource_gate_summary = await uow.services.resource_gate.get_summary(
            board_id,
            "card",
            card_id,
            **({"metadata_only": True} if _gate_scope else {}),
        )
        if _gate_scope:
            from core.mcp.context_projection import (
                build_bounded_gate_resource_summary,
            )

            result["resource_gate_summary"] = build_bounded_gate_resource_summary(
                _card_resource_gate_summary
            )
        else:
            result["resource_gate_summary"] = _card_resource_gate_summary
        if spec:
            _spec_resource_gate_summary = await uow.services.resource_gate.get_summary(
                board_id,
                "spec",
                spec.id,
                **({"metadata_only": True} if _gate_scope else {}),
            )
            result["spec"]["resource_gate_summary"] = (
                build_bounded_gate_resource_summary(_spec_resource_gate_summary)
                if _gate_scope
                else _spec_resource_gate_summary
            )

        # Task validations — critical for agents picking up cards that failed validation.
        # Gate keeps only the latest window in the assembly and carries the real
        # total separately; the projector then applies its established field denylist.
        if can_read_task_validations:
            _task_validations = (
                _gate_validations if _gate_scope else (card.validations or [])
            )
            if _gate_scope:
                result["validations"] = _gate_validations
                result["validation_history"] = {
                    "total_count": _gate_validation_count,
                }
                _gate_manifest_inventory["validations"] = {
                    "presence": "present" if _gate_validation_count else "empty",
                    "materialization": "bounded_window",
                    "reason": "latest_gate_window_only",
                    "item_count": _gate_validation_count,
                }
            else:
                result["validations"] = list(_task_validations)

        # Live policy uses migration-only Card preservation, then Spec/Board.
        board_obj = await _gate_select_application_record(
            uow.services,
            entity="board",
            record_id=card.board_id,
            select_fields=_TASK_GATE_BOARD_SELECT_FIELDS,
        )
        board_settings = board_obj.settings or {} if board_obj else {}
        if not card.spec_id:
            spec_for_gate = None
        elif _gate_scope:
            # The bounded spec lookup already established either the lean
            # record or its absence; never fall back to a full read here.
            spec_for_gate = spec
        else:
            spec_for_gate = await uow.services.get_application_record(
                entity="spec", record_id=card.spec_id, includes=()
            )
        result["validation_config"] = card_service._resolve_validation_config(
            card, spec_for_gate, board_settings
        )
        from core.services.reviewer_separation import (
            evaluate_task_reviewer_separation,
        )

        reviewer_card = card
        if _gate_scope:
            reviewer_was_executor = await _gate_reviewer_executed_card(
                uow.services,
                card_id=card.id,
                reviewer_id=actor.actor_id,
            )
            reviewer_card = SimpleNamespace(
                id=card.id,
                assignee_id=card.assignee_id,
                created_by=card.created_by,
                conclusions=(
                    ({"author_id": actor.actor_id},) if reviewer_was_executor else ()
                ),
            )
        separation = evaluate_task_reviewer_separation(
            board=board_obj,
            reviewer_id=actor.actor_id,
            card=reviewer_card,
        )
        result["reviewer_separation"] = {
            "applies_to_task_validation": not (
                card.card_type and card.card_type.value == "test"
            ),
            **separation.to_dict(),
        }

        # R4-IMP3: proactive read-only operational-flow block for test cards (reuses
        # the R4-IMP1 test_card_completion contract). Assemble it BEFORE response
        # projection so profile payload_bytes/truncation describe the response the
        # client actually receives. No state-machine change.
        operational_flow = None
        if card.card_type and card.card_type.value == "test":
            operational_flow = operational_flow_for_test_card(
                card_id=card.id,
                board_id=board_id,
                spec_id=card.spec_id,
                current_status=card.status.value,
                linked_scenarios=linked_scenarios,
                expected_scenario_ids=[
                    str(value) for value in (card.test_scenario_ids or [])
                ],
                evidence_validator=(
                    (
                        lambda scenario: scenario_has_authenticated_required_evidence(
                            board_id=board_id,
                            spec_id=card.spec_id,
                            scenario=scenario,
                            acceptance_criteria=list(spec.acceptance_criteria or []),
                        )
                    )
                    if spec is not None and card.spec_id is not None
                    else None
                ),
            )
            result["test_card_operational_flow"] = operational_flow
            if not _gate_scope:
                from core.domain.test_card_verification_context import (
                    build_test_card_verification_context,
                )
                from core.ports.test_evidence import supported_test_verification_methods

                # Derive from the same authorized source as my_test_scenarios;
                # never persist another copy or infer verification from status.
                result["test_verification_context"] = {
                    "board_id": board_id, "card_id": card.id,
                    "spec_id": card.spec_id,
                    "spec_version": spec.version if spec is not None else None,
                    "spec_edition": getattr(spec, "edition", None),
                    **build_test_card_verification_context(
                        scenario_ids=card.test_scenario_ids,
                        scenarios=spec.test_scenarios if spec is not None else None,
                        criteria=spec.acceptance_criteria if spec is not None else None,
                        admitted_methods=supported_test_verification_methods(),
                    ),
                }

        # R4-IMP4: read-only gate/readiness block — surfaces the SAME enforcement /
        # cognitive verdict / gate fields the done-gate enforces (parity by
        # construction), so an agent sees would_block_done (enforcement-aware), the
        # active gate and its required tool BEFORE acting. It is part of the assembled
        # payload before projection and is preserved by the budget-aware essential
        # projection. No state-machine change; mutation_allowed=False.
        cognitive_enforcement_active = await _cognitive_enforcement_active(
            uow.services.kg,
            board_id,
        )
        cognitive_verdict = await _evaluate_card_cognitive_verdict(
            uow.services.kg,
            board_id,
            card,
            cognitive_enforcement_active,
        )
        result["gate_readiness"] = task_gate_readiness(
            card_status=card.status.value,
            cognitive_enforcement_active=cognitive_enforcement_active,
            cognitive_verdict=cognitive_verdict,
            operational_flow=operational_flow,
        )
        from core.application.use_cases.card_reference_context import GetCardScenarioReferenceContextUseCase
        result["scenario_reference_context"] = (await GetCardScenarioReferenceContextUseCase().execute(
            board_id=board_id, card_id=card.id, actor=actor, uow=uow)).model_dump(mode='json')
        from core.application.use_cases.missing_link_context import GetMissingLinkContextUseCase
        result["missing_link_context"] = (await GetMissingLinkContextUseCase().execute(
            board_id=board_id, entity_type="card", entity_id=card.id, actor=actor, uow=uow)).model_dump(mode='json')
        result["code_traceability"] = await _mcp_code_traceability_projection(
            uow=uow,
            actor=actor,
            board_id=board_id,
            subject_type="card",
            subject_id=card.id,
            subject_version=_card_subject_version(card),
            profile=_resolved_profile,
            context_scope=_resolved_context_scope,
        )

        if not can_read_task_validations:
            result.pop("validations", None)
            result.pop("validation_history", None)
            for field_name in (
                "current_rejection_kind",
                "current_rejection_id",
                "current_rejection_code",
                "current_rejection_summary",
                "rejection_records",
            ):
                result["card"].pop(field_name, None)

        from core.mcp.context_projection import (
            build_bounded_task_content_manifest,
            project_task_context,
        )

        if _gate_scope:
            projected = project_task_context(
                result,
                card_id=card_id,
                profile=profile,
                context_scope=_resolved_context_scope,
                content_manifest=build_bounded_task_content_manifest(
                    _gate_manifest_inventory
                ),
            )
        else:
            # Full/all, detail and summary may still carry large authorized
            # bodies.  Keep their byte-compatible projection work off the
            # shared MCP event loop.
            projected = await asyncio.to_thread(
                project_task_context,
                result,
                card_id=card_id,
                profile=profile,
                context_scope=_resolved_context_scope,
            )
        # The projector intentionally normalizes validation containers for
        # ordinary authorized contexts.  Re-apply the permission boundary
        # after projection so that this normalization cannot manufacture an
        # empty validation/history signal for actors denied the dedicated leaf.
        if not can_read_task_validations:
            projected.pop("validations", None)
            projected.pop("validation_history", None)
            projected_card = projected.get("card")
            if isinstance(projected_card, dict):
                for field_name in (
                    "current_rejection_kind",
                    "current_rejection_id",
                    "current_rejection_code",
                    "current_rejection_summary",
                    "rejection_records",
                ):
                    projected_card.pop(field_name, None)
        # Compact separators make the advertised profile byte budget a wire-level
        # bound too (the projection counter uses the same compact JSON contract).
        if _gate_scope:
            return json.dumps(
                projected,
                default=str,
                separators=(",", ":"),
                ensure_ascii=False,
            )
        return await asyncio.to_thread(
            json.dumps,
            projected,
            default=str,
            separators=(",", ":"),
            ensure_ascii=False,
        )


async def read_native_ideation_context(
    board_id: str,
    ideation_id: str,
    *,
    actor: ActorContext,
    uow: PulseUnitOfWork | None = None,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory] | None = None,
    include_knowledge: bool = True,
    include_mockups: bool = True,
    include_qa: bool = True,
    include_architecture: bool = True,
    profile: str = "full",
) -> str:
    """Build the native ideation projection with an authenticated scoped actor."""
    _inc_kb = _require_boolean(include_knowledge)
    _inc_mockups = _require_boolean(include_mockups)
    _inc_qa = _require_boolean(include_qa)
    _inc_architecture = _require_boolean(include_architecture)

    from core.application.use_cases import (
        McpGetIdeationCommand,
        McpGetIdeationUseCase,
    )
    from core.application.use_cases.base import EntityNotFoundError

    # MCP-FU6 strangler (ideation get_context, VARIANT): reuses McpGetIdeationUseCase
    # (board-scope + get); the heavy aggregation below stays in the adapter over
    # The presentation projection still uses the F12 legacy adapter context.
    async with AsyncExitStack() as stack:
        uow = await stack.enter_async_context(
            _entity_context_uow(actor, uow, unit_of_work_factory)
        )
        try:
            ideation = (
                await McpGetIdeationUseCase().execute(
                    McpGetIdeationCommand(ideation_id, board_id), actor=actor, uow=uow
                )
            ).ideation
        except EntityNotFoundError:
            return json.dumps({"error": "Ideation not found"})

        result: dict = {
            "id": ideation.id,
            "board_id": ideation.board_id,
            "title": ideation.title,
            "description": ideation.description,
            "problem_statement": ideation.problem_statement,
            "proposed_approach": ideation.proposed_approach,
            "scope_assessment": ideation.scope_assessment,
            "complexity": ideation.complexity.value if ideation.complexity else None,
            "status": ideation.status.value,
            **project_cancellation(ideation),
            "edition": int(getattr(ideation, "edition", 1) or 1),
            "version": ideation.version,
            "assignee_id": ideation.assignee_id,
            "created_by": ideation.created_by,
            "created_at": ideation.created_at.isoformat()
            if ideation.created_at
            else None,
            "updated_at": ideation.updated_at.isoformat()
            if ideation.updated_at
            else None,
            "labels": ideation.labels or [],
            # R5-IMP2: read-only skip-override read-model (ambiguity gate skip).
            "skip_overrides": await uow.services.ideation_skip_overrides(
                ideation,
                board_id,
            ),
            "refinements": [
                {
                    "id": r.id,
                    "title": r.title,
                    "status": r.status.value,
                    "edition": int(getattr(r, "edition", 1) or 1),
                    "version": r.version,
                }
                for r in ideation.refinements
            ],
            "specs": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": s.status.value,
                    "edition": int(getattr(s, "edition", 1) or 1),
                    "version": s.version,
                }
                for s in (ideation.specs if hasattr(ideation, "specs") else [])
            ],
        }

        if _inc_qa:
            result["qa_items"] = [
                {
                    "id": q.id,
                    "question": q.question,
                    "question_type": q.question_type,
                    "choices": q.choices,
                    "answer": q.answer,
                    "selected": q.selected,
                    "asked_by": q.asked_by,
                    "answered_by": q.answered_by,
                    "answered_at": q.answered_at,
                }
                for q in ideation.qa_items
            ]
            result["qa_readiness"] = getattr(ideation, "qa_readiness", None)

        if (
            _inc_mockups
            and hasattr(ideation, "screen_mockups")
            and ideation.screen_mockups
        ):
            result["screen_mockups"] = ideation.screen_mockups

        architecture_designs: list[dict[str, Any]] = []
        if _inc_architecture:
            architecture_designs = await _mcp_architecture_for_parent(
                uow.services, "ideation", ideation_id, permissions=actor.permissions
            )
            result["architecture_designs"] = architecture_designs

        if _inc_kb and hasattr(ideation, "knowledge_bases"):
            result["knowledge_bases"] = [
                _serialize_knowledge_base(kb) for kb in (ideation.knowledge_bases or [])
            ]

        resolved_references = resolve_entity_context_references(
            ideation,
            source_type="ideation",
            include_content=_inc_kb,
            architecture_designs=architecture_designs if _inc_architecture else [],
        )
        if not _inc_kb:
            resolved_references["knowledge_bases"] = []
        if not _inc_mockups:
            resolved_references["screen_mockups"] = []
        if not _inc_architecture:
            resolved_references["architecture_designs"] = []
        result["resolved_references"] = resolved_references

        from core.mcp.context_projection import project_entity_context

        return json.dumps(
            project_entity_context(
                result,
                profile=profile,
                tool_name="okto_pulse_get_ideation_context",
            ),
            default=str,
        )


async def read_native_refinement_context(
    board_id: str,
    refinement_id: str,
    *,
    actor: ActorContext,
    uow: PulseUnitOfWork | None = None,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory] | None = None,
    include_knowledge: bool = True,
    include_mockups: bool = True,
    include_qa: bool = True,
    include_architecture: bool = True,
    profile: str = "full",
) -> str:
    """Build the native refinement projection with an authenticated scoped actor."""
    _inc_kb = _require_boolean(include_knowledge)
    _inc_mockups = _require_boolean(include_mockups)
    _inc_qa = _require_boolean(include_qa)
    _inc_architecture = _require_boolean(include_architecture)

    from core.application.use_cases import (
        McpGetRefinementCommand,
        McpGetRefinementUseCase,
    )
    from core.application.use_cases.base import EntityNotFoundError

    # MCP-FU6 strangler (refinement get_context, VARIANT): reuses McpGetRefinementUseCase
    # (board-scope + get); the heavy aggregation below stays in the adapter over
    # The presentation projection still uses the F12 legacy adapter context.
    async with AsyncExitStack() as stack:
        uow = await stack.enter_async_context(
            _entity_context_uow(actor, uow, unit_of_work_factory)
        )
        try:
            refinement = (
                await McpGetRefinementUseCase().execute(
                    McpGetRefinementCommand(refinement_id, board_id),
                    actor=actor,
                    uow=uow,
                )
            ).refinement
        except EntityNotFoundError:
            return json.dumps({"error": "Refinement not found"})

        result: dict = {
            "id": refinement.id,
            "ideation_id": refinement.ideation_id,
            "board_id": refinement.board_id,
            "title": refinement.title,
            "description": refinement.description,
            "in_scope": refinement.in_scope,
            "out_of_scope": refinement.out_of_scope,
            "analysis": refinement.analysis,
            "decisions": refinement.decisions,
            "status": refinement.status.value,
            **project_cancellation(refinement),
            "edition": int(getattr(refinement, "edition", 1) or 1),
            "version": refinement.version,
            "assignee_id": refinement.assignee_id,
            "created_by": refinement.created_by,
            "created_at": refinement.created_at.isoformat()
            if refinement.created_at
            else None,
            "updated_at": refinement.updated_at.isoformat()
            if refinement.updated_at
            else None,
            "labels": refinement.labels or [],
            "specs": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": s.status.value,
                    "edition": int(getattr(s, "edition", 1) or 1),
                    "version": s.version,
                }
                for s in (refinement.specs if hasattr(refinement, "specs") else [])
            ],
        }
        parent_ideation = serialize_parent_ideation_context(
            getattr(refinement, "ideation", None),
            include_qa=_inc_qa,
        )
        if parent_ideation:
            result["parent_ideation"] = parent_ideation

        if _inc_qa:
            result["qa_items"] = [
                {
                    "id": q.id,
                    "question": q.question,
                    "question_type": q.question_type,
                    "choices": q.choices,
                    "answer": q.answer,
                    "selected": q.selected,
                    "asked_by": q.asked_by,
                    "answered_by": q.answered_by,
                    "answered_at": q.answered_at,
                }
                for q in refinement.qa_items
            ]
            result["qa_readiness"] = getattr(refinement, "qa_readiness", None)

        if (
            _inc_mockups
            and hasattr(refinement, "screen_mockups")
            and refinement.screen_mockups
        ):
            result["screen_mockups"] = refinement.screen_mockups

        architecture_designs: list[dict[str, Any]] = []
        if _inc_architecture:
            architecture_designs = await _mcp_architecture_for_parent(
                uow.services, "refinement", refinement_id, permissions=actor.permissions
            )
            result["architecture_designs"] = architecture_designs

        if _inc_kb and hasattr(refinement, "knowledge_bases"):
            result["knowledge_bases"] = [
                _serialize_knowledge_base(kb)
                for kb in (refinement.knowledge_bases or [])
            ]

        resolved_references = resolve_entity_context_references(
            refinement,
            source_type="refinement",
            include_content=_inc_kb,
            architecture_designs=architecture_designs if _inc_architecture else [],
            include_parent_qa=_inc_qa,
        )
        if not _inc_kb:
            resolved_references["knowledge_bases"] = []
        if not _inc_mockups:
            resolved_references["screen_mockups"] = []
        if not _inc_architecture:
            resolved_references["architecture_designs"] = []
        result["resolved_references"] = resolved_references
        result["code_traceability"] = await _mcp_code_traceability_projection(
            uow=uow,
            actor=actor,
            board_id=board_id,
            subject_type="refinement",
            subject_id=refinement.id,
            subject_version=refinement.version,
            profile=profile,
        )

        from core.mcp.context_projection import project_entity_context

        return json.dumps(
            project_entity_context(
                result,
                profile=profile,
                tool_name="okto_pulse_get_refinement_context",
            ),
            default=str,
        )


async def read_native_spec_context(
    board_id: str,
    spec_id: str,
    *,
    actor: ActorContext,
    uow: PulseUnitOfWork | None = None,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory] | None = None,
    include_knowledge: bool = True,
    include_mockups: bool = True,
    include_qa: bool = True,
    include_architecture: bool = True,
    include_superseded: bool = False,
    profile: str = "summary",
) -> str:
    """Build the native spec projection with an authenticated scoped actor."""
    from core.mcp.projection_envelope import (
        resolve_profile as _resolve_profile,
    )
    from core.mcp.projection_envelope import (
        unsupported_projection_error as _unsupported_projection_error,
    )

    _resolved_profile = _resolve_profile(profile)
    if _resolved_profile is None:
        return json.dumps(_unsupported_projection_error(profile))

    _inc_kb = _require_boolean(include_knowledge)
    _inc_mockups = _require_boolean(include_mockups)
    _inc_qa = _require_boolean(include_qa)
    _inc_architecture = _require_boolean(include_architecture)
    _inc_superseded = _require_boolean(include_superseded)

    from core.application.use_cases import (
        McpGetSpecContextCommand,
        McpGetSpecContextUseCase,
    )
    from core.application.use_cases.base import EntityNotFoundError

    # MCP-FU6 strangler (spec VARIANT): board-scope + get_spec move into the pure
    # McpGetSpecContextUseCase; the heavy presentation aggregation below stays in the
    # adapter through the F12 legacy presentation context (server helpers /
    # gate_readiness stay here, NOT pushed into the core).
    async with AsyncExitStack() as stack:
        uow = await stack.enter_async_context(
            _entity_context_uow(actor, uow, unit_of_work_factory)
        )
        try:
            spec = (
                await McpGetSpecContextUseCase().execute(
                    McpGetSpecContextCommand(spec_id, board_id), actor=actor, uow=uow
                )
            ).spec
        except EntityNotFoundError:
            return json.dumps({"error": "Spec not found"})
        board = await uow.services.boards.get_board(board_id)
        board_settings = getattr(board, "settings", None) if board is not None else None
        board_code_evidence_skip = bool(
            board_settings.get("skip_code_evidence_coverage_global", False)
            if isinstance(board_settings, Mapping)
            else getattr(
                board_settings,
                "skip_code_evidence_coverage_global",
                False,
            )
        )
        if _inc_kb:
            from core.application.effective_knowledge_read import (
                project_effective_knowledge,
            )
            from core.ports.knowledge_propagation import (
                KnowledgePropagationPortError,
            )
            from core.services.knowledge_propagation import (
                KnowledgePropagationServiceError,
            )

            try:
                spec = await project_effective_knowledge(
                    uow.services,
                    spec,
                    target_type="spec",
                )
            except (
                KnowledgePropagationPortError,
                KnowledgePropagationServiceError,
            ) as exc:
                return _knowledge_propagation_error(exc)

        result: dict = {
            "id": spec.id,
            "board_id": spec.board_id,
            "title": spec.title,
            "description": spec.description,
            "context": spec.context,
            "status": spec.status.value,
            **project_cancellation(spec),
            "edition": int(getattr(spec, "edition", 1) or 1),
            "version": spec.version,
            "assignee_id": spec.assignee_id,
            "created_by": spec.created_by,
            "created_at": spec.created_at.isoformat() if spec.created_at else None,
            "updated_at": spec.updated_at.isoformat() if spec.updated_at else None,
            "labels": spec.labels or [],
            # R5-IMP2: read-only skip-override read-model (cognitive skips on this
            # spec/its cards). Parent ideation ambiguity skip is lineage, not an
            # effective override of the spec, so it is excluded here.
            "skip_overrides": await uow.services.spec_skip_overrides(spec, board_id),
            "ideation_id": spec.ideation_id,
            "refinement_id": spec.refinement_id,
            # Requirements
            "functional_requirements": spec.functional_requirements or [],
            "technical_requirements": spec.technical_requirements or [],
            "acceptance_criteria": spec.acceptance_criteria or [],
            # Optional aggregate: preserve not-authored (null) versus authored-empty ([]).
            "project_structure": getattr(spec, "project_structure", None),
            "project_structure_revision": int(
                spec.project_structure_revision
            ),
            "project_structure_digest": getattr(spec, "project_structure_digest", None),
            # Structured sections — gated by their own granular read flags when available.
            "test_scenarios": spec.test_scenarios or [],
            "business_rules": spec.business_rules or [],
            "api_contracts": _project_api_contracts(spec.api_contracts),
            "decisions": _filter_decisions_by_status(
                getattr(spec, "decisions", None) or [],
                include_superseded=_inc_superseded,
            ),
            "decisions_stats": _decisions_stats(getattr(spec, "decisions", None) or []),
            # Evaluations
            "evaluations": spec.evaluations or [],
            # Skip flags
            "skip_test_coverage": spec.skip_test_coverage,
            "skip_rules_coverage": getattr(spec, "skip_rules_coverage", False),
            "skip_ir_coverage": getattr(spec, "skip_ir_coverage", False),
            "skip_or_coverage": getattr(spec, "skip_or_coverage", False),
            "skip_decisions_coverage": getattr(spec, "skip_decisions_coverage", True),
            "skip_code_evidence_coverage": getattr(
                spec, "skip_code_evidence_coverage", False
            ),
            "skip_code_evidence_coverage_global": board_code_evidence_skip,
            "skip_code_evidence_coverage_effective": (
                resolve_code_evidence_coverage_skip(
                    board_settings=board_settings,
                    spec=spec,
                )
            ),
            "skip_qualitative_validation": getattr(
                spec, "skip_qualitative_validation", False
            ),
            "validation_threshold": getattr(spec, "validation_threshold", None),
            # Cards
            "cards": [
                {
                    "id": c.id,
                    "title": c.title,
                    "status": c.status.value,
                    "priority": c.priority.value,
                    "assignee_id": c.assignee_id,
                    "card_type": c.card_type.value if c.card_type else "normal",
                    "test_scenario_ids": c.test_scenario_ids or [],
                }
                for c in spec.cards
            ],
        }
        if (
            _mcp_check_permission(
                actor.permissions,
                "spec.integration_requirements.read",
            )
            is None
        ):
            result["integration_requirements"] = (
                getattr(spec, "integration_requirements", None) or []
            )
        if (
            _mcp_check_permission(
                actor.permissions,
                "spec.observability_requirements.read",
            )
            is None
        ):
            result["observability_requirements"] = (
                getattr(spec, "observability_requirements", None) or []
            )

        if _inc_mockups and spec.screen_mockups:
            result["screen_mockups"] = spec.screen_mockups

        architecture_designs: list[dict[str, Any]] = []
        if _inc_architecture:
            architecture_designs = await _mcp_architecture_for_parent(
                uow.services, "spec", spec_id, permissions=actor.permissions
            )
            result["architecture_designs"] = architecture_designs

        if _inc_qa:
            result["qa_items"] = [
                {
                    "id": q.id,
                    "question": q.question,
                    "question_type": getattr(q, "question_type", "text"),
                    "choices": getattr(q, "choices", None),
                    "answer": q.answer,
                    "selected": getattr(q, "selected", None),
                    "asked_by": q.asked_by,
                    "answered_by": q.answered_by,
                }
                for q in (spec.qa_items or [])
            ]

        if _inc_kb:
            result["knowledge_bases"] = [
                _serialize_knowledge_base(kb) for kb in (spec.knowledge_bases or [])
            ]

        resolved_references = resolve_spec_references(
            spec,
            include_superseded=_inc_superseded,
            include_content=_inc_kb,
            architecture_designs=architecture_designs if _inc_architecture else [],
        )
        if not _inc_kb:
            resolved_references["knowledge_bases"] = []
        if not _inc_mockups:
            resolved_references["screen_mockups"] = []
        if not _inc_architecture:
            resolved_references["architecture_designs"] = []
        result["resolved_references"] = resolved_references
        result["resource_gate_summary"] = await uow.services.resource_gate.get_summary(
            board_id,
            "spec",
            spec_id,
        )

        result["coverage_summary"] = _mcp_spec_coverage_summary(spec)

        # R4-IMP4: read-only gate/readiness block. Spec context does NOT aggregate
        # per-card cognitive verdicts (codex Q1) — cognitive readiness is per-card and
        # lives in get_task_context. Here: the board's cognitive enforcement posture +
        # the spec's OWN canonical validation/checklist decisions. Assemble this
        # semantic block before projection so summary/detail payload accounting
        # includes it; context_projection preserves gate_readiness without compacting
        # away meaningful empty/currentness values.
        board_obj = await uow.services.get_application_record(
            entity="board",
            record_id=spec.board_id,
        )
        board_settings = (board_obj.settings or {}) if board_obj else {}
        cognitive_enforcement_active = await _cognitive_enforcement_active(
            uow.services.kg,
            spec.board_id,
        )
        checklist_readiness: dict[str, Any] = {}
        missing_checklist_binding = None
        if (
            _mcp_check_permission(
                actor.permissions,
                "spec.checklist.read",
            )
            is None
        ):
            from core.services.checklist import ChecklistPortContractError, ChecklistService
            from core.services.gate_contracts import spec_checklist_snapshot_missing_error

            try:
                checklist_gate = await ChecklistService().evaluate_spec_gate(
                    board_id=spec.board_id, spec_id=spec.id, persistence=uow.services.checklists,
                )
            except ChecklistPortContractError as exc:
                if exc.code != "checklist_validation_binding_snapshot_missing":
                    raise
                missing_checklist_binding = spec_checklist_snapshot_missing_error(
                    board_id=spec.board_id, spec_id=spec.id, current_status=spec.status.value,
                ).to_dict()
            else:
                currentness = checklist_gate.currentness
                checklist_readiness = {
                    "checklist_mode": checklist_gate.mode.value,
                    "checklist_allowed": checklist_gate.allowed,
                    "checklist_reason": checklist_gate.reason,
                    "checklist_current": currentness.current if currentness is not None else None,
                    "checklist_stale_reasons": (
                        tuple(reason.value for reason in currentness.stale_reasons) if currentness is not None else ()
                    ),
                }
        dependency_state = await uow.services.spec_dependencies.get_readiness(
            board_id=spec.board_id,
            spec_id=spec.id,
            blocker_limit=25,
        )
        dependency_readiness = {
            "ready": dependency_state.ready,
            "current_edition": dependency_state.current_edition,
            "last_started_edition": dependency_state.last_started_edition,
            "current_edition_started": dependency_state.current_edition_started,
            "active_dependency_count": dependency_state.active_dependency_count,
            "blocking_count": dependency_state.blocking_count,
            "archived_blocking_count": (dependency_state.archived_blocking_count),
            "unfinished_blocking_count": (dependency_state.unfinished_blocking_count),
            "blockers_truncated": dependency_state.blockers_truncated,
            "blockers": [
                {
                    "dependency_id": blocker.dependency_id,
                    "target_spec_id": blocker.target_spec_id,
                    "target_title": blocker.target_title,
                    "target_status": blocker.target_status.value,
                    "target_archived": blocker.target_archived,
                }
                for blocker in dependency_state.blockers
            ],
        }
        result["gate_readiness"] = spec_gate_readiness(
            spec_id=spec.id,
            spec_status=spec.status.value,
            require_spec_validation=bool(
                board_settings.get("require_spec_validation", True)
            ),
            cognitive_enforcement_active=cognitive_enforcement_active,
            dependency_readiness=dependency_readiness,
            **checklist_readiness,
        )
        if missing_checklist_binding is not None:
            result["gate_readiness"]["spec_checklist"] = {
                "mode": None, "allowed": False, "reason": missing_checklist_binding["code"],
                "current": None, "stale_reasons": [], "enforcement_active": None,
                "configuration_error": missing_checklist_binding,
            }
        result["code_traceability"] = await _mcp_code_traceability_projection(
            uow=uow,
            actor=actor,
            board_id=board_id,
            subject_type="spec",
            subject_id=spec.id,
            subject_version=spec.version,
            profile=_resolved_profile,
        )

        from core.mcp.context_projection import project_spec_context

        from core.application.use_cases.missing_link_context import GetMissingLinkContextUseCase
        result["missing_link_context"] = (await GetMissingLinkContextUseCase().execute(
            board_id=board_id, entity_type="spec", entity_id=spec.id, actor=actor, uow=uow)).model_dump(mode='json')

        projected = project_spec_context(result, profile=profile)
        return json.dumps(projected, default=str)


def _build_cognitive_readiness_service():
    """Central readiness service over the shared item store (no own store)."""
    from core.kg.cognitive_readiness import CognitiveReadinessService
    from core.kg.rebuild_audit import (
        CognitiveConsolidationItemStore,
        require_rebuild_audit_artifact_store,
    )

    return CognitiveReadinessService(
        CognitiveConsolidationItemStore(
            artifact_store=require_rebuild_audit_artifact_store(),
        )
    )


async def _cognitive_enforcement_active(kg_operations, board_id: str) -> bool:
    """Whether the board's done-gate is ACTUALLY enforcing cognitive readiness
    (two-key rollout). Delegates to the transport-free service reader
    (spec R01A MCP-FU3) — never recomputed; the 4 in-server callers are unchanged."""
    return await kg_operations.cognitive_enforcement_active(board_id)


def _would_block_done(item_or_tier, enforcement_active: bool) -> bool:
    """Supplementary completion enforcement, independent of projection tiers."""
    from core.kg.cognitive_readiness import completion_would_block_done

    return completion_would_block_done(item_or_tier, enforcement_active)


async def _evaluate_card_cognitive_verdict(
    kg_operations,
    board_id: str,
    card,
    enforcement_active: bool,
):
    """R4-IMP4 — the card's OWN per-artifact cognitive readiness verdict, mirroring
    the done-gate's evaluation (``resolve_cognitive_source_refs`` + the central
    ``CognitiveReadinessService`` on the card's own ref) — NEVER a duplicate store.

    Read-only and best-effort: returns ``None`` on any failure, so the context tool
    can never break because readiness is momentarily unavailable. ``would_block_done``
    is enforcement-aware via the shared ``_would_block_done`` (``blocking`` alone is
    advisory)."""
    try:
        from core.kg.cognitive_closeout_gate import (
            resolve_cognitive_source_refs,
        )
        from core.services.main import _card_cognitive_entity_type

        refs = resolve_cognitive_source_refs(
            entity_type=_card_cognitive_entity_type(card),
            entity=card,
            entity_id=card.id,
        ).source_refs
        if not refs:
            return None
        ref = refs[0]
        # Carve-out identical to the done-gate: task/test carry no reusable
        # cognition -> advisory (never blocks on cognitive tiers).
        has_reusable = ref.split(":", 1)[0] not in ("task", "test")
        verdict = await kg_operations.evaluate_cognitive_readiness(
            _build_cognitive_readiness_service(),
            board_id=board_id,
            source_ref=ref,
            has_reusable_cognition=has_reusable,
        )
    except Exception:
        return None
    return {
        "source_ref": ref,
        "readiness_effect": getattr(verdict, "readiness_effect", None),
        "readiness_signal": getattr(verdict, "readiness_signal", None),
        "tier": getattr(verdict, "tier", None),
        "reason_code": getattr(verdict, "reason_code", None),
        "blocking": bool(getattr(verdict, "blocking", False)),
        "revisit_at": getattr(verdict, "revisit_at", None),
        "would_block_done": _would_block_done(
            verdict, enforcement_active
        ),
    }
