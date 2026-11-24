"""Shared list and detail projections for the native and Lite MCP transports."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.domain.test_scenarios import ScenarioType, VALID_SCENARIO_TYPES
from core.mcp.cancellation_projection import project_cancellation
from core.services.analytics_service import (
    _structured_ref_id,
    resolve_linked_criteria_to_indices as _resolve_linked_criteria_to_indices,
    resolve_linked_requirements_to_ids,
)
from core.services.code_traceability_gate import resolve_code_evidence_coverage_skip


def _project_api_contract(contract: dict[str, Any]) -> dict[str, Any]:
    """Validate current stored contracts without inferring an interaction type."""
    from core.models.schemas import ApiContract

    return ApiContract.model_validate(contract).model_dump(mode="json")


def _project_api_contracts(contracts: Any) -> list[dict[str, Any]]:
    if contracts is None:
        return []
    if not isinstance(contracts, list):
        raise ValueError("invalid_api_contract_collection")
    return [_project_api_contract(contract) for contract in contracts]


def _require_boolean(value: bool) -> bool:
    """Require a native boolean, including on untyped filter boundaries."""
    if not isinstance(value, bool):
        raise ValueError("expected a native boolean")
    return value


def _card_subject_version(card: object) -> int:
    """Project the card's internal policy fence under its public name."""

    return int(getattr(card, "policy_version"))


def project_native_board_overview(
    board: Any, counts: dict[str, int], effective_design_system: dict[str, Any] | None,
    collections: Mapping[str, Any],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": board.id,
        "name": board.name,
        "description": board.description,
        "owner_id": board.owner_id,
        "settings": board.settings or {},
        "created_at": board.created_at.isoformat(),
        "updated_at": board.updated_at.isoformat(),
        "counts": counts,
    }

    # Surface the board's effective Design System + canonical gate mode so an agent
    # sees the mockup mandate in the board overview (spec 24f2e786, FR1-FR4) instead of
    # only discovering it by being rejected at the MockupDesignSystemGate. The resolver
    # dict shape differs by source (board_link carries title/status/scope/exists;
    # default_snapshot carries gate_mode but NOT title), so normalize to a stable
    # {design_system_id, title|None, version, source}. gate_mode is read ONLY from
    # BoardSettings (canonical) — never the snapshot mirror. Read-only: the gate itself
    # is untouched.
    from core.services.design_system import (
        project_effective_design_system,
    )

    _ds_gate_mode = (board.settings or {}).get(
        "design_system_gate_mode", "off"
    ) or "off"
    payload["design_system"] = project_effective_design_system(
        effective_design_system,
        gate_mode=_ds_gate_mode,
    )
    if "ideations" in collections:
        payload["ideations"] = [
            {
                "id": i.id,
                "title": i.title,
                "status": i.status.value,
                "complexity": i.complexity.value if i.complexity else None,
                "edition": int(getattr(i, "edition", 1) or 1),
                "version": i.version,
                "labels": i.labels,
            }
            for i in collections["ideations"]
        ]
    if "specs" in collections:
        payload["specs"] = [
            {
                "id": s.id,
                "title": s.title,
                "status": s.status.value,
                "edition": int(getattr(s, "edition", 1) or 1),
                "version": s.version,
                "labels": s.labels,
            }
            for s in collections["specs"]
        ]
    if "cards" in collections:
        payload["cards"] = [
            {
                "id": c.id,
                "title": c.title,
                "description": c.description,
                "status": c.status.value,
                "position": c.position,
                "assignee_id": c.assignee_id,
                "spec_id": c.spec_id,
                "due_date": (c.due_date.isoformat() if c.due_date else None),
                "labels": c.labels,
            }
            for c in collections["cards"]
        ]
    if "agents" in collections:
        payload["agents"] = [
            {
                "id": a.id,
                "name": a.name,
                "description": a.description,
                "is_active": a.is_active,
            }
            for a in collections["agents"]
        ]
    return payload


def project_native_card_detail(card: Any) -> dict[str, Any]:
    from core.mcp.payload_compaction import compact_and_emit

    return compact_and_emit(
        {
            "id": card.id,
            "board_id": card.board_id,
            "spec_id": card.spec_id,
            "title": card.title,
            "description": card.description,
            "details": card.details,
            "status": card.status.value,
            "subject_version": _card_subject_version(card),
            **project_cancellation(card),
            "priority": card.priority.value,
            "position": card.position,
            "assignee_id": card.assignee_id,
            "created_by": card.created_by,
            "created_at": card.created_at.isoformat(),
            "updated_at": card.updated_at.isoformat(),
            "due_date": (card.due_date.isoformat() if card.due_date else None),
            "labels": card.labels or [],
            "archived": bool(getattr(card, "archived", False)),
            "pre_archive_status": getattr(
                getattr(card, "pre_archive_status", None),
                "value",
                getattr(card, "pre_archive_status", None),
            ),
            "attachments": [
                {
                    "id": a.id,
                    "filename": a.original_filename,
                    "mime_type": a.mime_type,
                    "size": a.size,
                    "uploaded_by": a.uploaded_by,
                }
                for a in card.attachments
            ],
            "qa_items": [
                {
                    "id": q.id,
                    "question": q.question,
                    "answer": q.answer,
                    "asked_by": q.asked_by,
                    "answered_by": q.answered_by,
                }
                for q in card.qa_items
            ],
            "comments": [
                {
                    "id": c.id,
                    "content": c.content,
                    "author_id": c.author_id,
                    "created_at": c.created_at.isoformat(),
                }
                for c in card.comments
            ],
        },
        tool_name="okto_pulse_get_card",
    )


def project_native_card_list(
    page: Any, *, offset: int, limit: int, include_archived: bool,
) -> dict[str, Any]:
    paginated = page.items
    total_all = page.total_overall
    total_filtered = page.total_filtered

    from core.mcp.payload_compaction import compact_and_emit

    compacted = compact_and_emit(
        {
            "total_all": total_all,
            "filtered_count": total_filtered,
            "offset": offset,
            "limit": limit,
            "include_archived": include_archived,
            "cards": [
                {
                    "id": c.id,
                    "title": c.title,
                    "description": c.description,
                    "status": getattr(c.status, "value", c.status),
                    "priority": getattr(c.priority, "value", c.priority),
                    "position": c.position,
                    "assignee_id": c.assignee_id,
                    "spec_id": c.spec_id,
                    "test_scenario_ids": c.test_scenario_ids,
                    "due_date": c.due_date.isoformat() if c.due_date else None,
                    "labels": c.labels or [],
                    "archived": bool(c.archived),
                }
                for c in paginated
            ],
        },
        tool_name="okto_pulse_list_cards_by_status",
        truncated=total_filtered > offset + len(paginated),
    )
    # An empty collection is semantic on a list surface; compaction must not
    # erase the collection key and force clients to infer its shape.
    compacted.setdefault("cards", [])
    compacted["include_archived"] = include_archived
    return compacted


def _story_list_payload(story) -> dict:
    """Bounded story summary; full mockup HTML belongs to item/context reads."""

    return {
        "id": story.id,
        "board_id": story.board_id,
        "topic_id": story.topic_id,
        "title": story.title,
        "description": story.description,
        "actor": story.actor,
        "goal": story.goal,
        "benefit": story.benefit,
        "labels": story.labels,
        "status": story.status.value,
        "assignee_id": story.assignee_id,
        "screen_mockups_count": int(getattr(story, "screen_mockups_count", 0) or 0),
        "archived": bool(story.archived),
        "ideation_links_count": int(getattr(story, "ideation_links_count", 0) or 0),
        "created_at": story.created_at.isoformat(),
        "updated_at": story.updated_at.isoformat(),
    }


def _topic_payload(topic) -> dict:
    return {
        "id": topic.id,
        "board_id": topic.board_id,
        "name": topic.name,
        "description": topic.description,
        "archived": bool(topic.archived),
        "story_count": getattr(topic, "story_count", 0),
        "active_count": getattr(
            topic, "active_count", getattr(topic, "story_count", 0)
        ),
        "archived_count": getattr(topic, "archived_count", 0),
        "total_associated_count": getattr(
            topic, "total_associated_count", getattr(topic, "story_count", 0)
        ),
        "created_by": topic.created_by,
        "created_at": topic.created_at.isoformat(),
        "updated_at": topic.updated_at.isoformat(),
    }


def project_native_spec_detail(
    spec: Any, board_settings: Any, *, include_integration: bool, include_observability: bool,
) -> dict[str, Any]:
    """Project the original Spec detail from a board-scoped native read."""
    board_code_evidence_skip = bool(
        board_settings.get("skip_code_evidence_coverage_global", False)
        if isinstance(board_settings, Mapping)
        else getattr(
            board_settings,
            "skip_code_evidence_coverage_global",
            False,
        )
    )

    payload = {
        "id": spec.id,
        "board_id": spec.board_id,
        "title": spec.title,
        "description": spec.description,
        "context": spec.context,
        "functional_requirements": spec.functional_requirements,
        "technical_requirements": spec.technical_requirements,
        "acceptance_criteria": spec.acceptance_criteria,
        "project_structure": getattr(spec, "project_structure", None),
        "project_structure_revision": int(
            spec.project_structure_revision
        ),
        "project_structure_digest": getattr(spec, "project_structure_digest", None),
        "test_scenarios": spec.test_scenarios or [],
        "business_rules": spec.business_rules or [],
        "api_contracts": _project_api_contracts(spec.api_contracts),
        "decisions": getattr(spec, "decisions", None) or [],
        "skip_test_coverage": bool(spec.skip_test_coverage),
        "skip_rules_coverage": bool(getattr(spec, "skip_rules_coverage", False)),
        "skip_trs_coverage": bool(getattr(spec, "skip_trs_coverage", False)),
        "skip_contract_coverage": bool(
            getattr(spec, "skip_contract_coverage", False)
        ),
        "skip_decisions_coverage": bool(
            getattr(spec, "skip_decisions_coverage", False)
        ),
        "skip_ir_coverage": bool(getattr(spec, "skip_ir_coverage", False)),
        "skip_or_coverage": bool(getattr(spec, "skip_or_coverage", False)),
        "skip_code_evidence_coverage": bool(
            getattr(spec, "skip_code_evidence_coverage", False)
        ),
        "skip_code_evidence_coverage_global": board_code_evidence_skip,
        "skip_code_evidence_coverage_effective": (
            resolve_code_evidence_coverage_skip(
                board_settings=board_settings,
                spec=spec,
            )
        ),
        "status": spec.status.value,
        **project_cancellation(spec),
        "edition": int(getattr(spec, "edition", 1) or 1),
        "version": spec.version,
        "assignee_id": spec.assignee_id,
        "created_by": spec.created_by,
        "created_at": spec.created_at.isoformat(),
        "updated_at": spec.updated_at.isoformat(),
        "labels": spec.labels,
        "ideation_id": spec.ideation_id,
        "refinement_id": spec.refinement_id,
        "archived": bool(getattr(spec, "archived", False)),
        "pre_archive_status": getattr(spec, "pre_archive_status", None),
        "cards": [
            {
                "id": c.id,
                "title": c.title,
                "status": c.status.value,
                "priority": c.priority.value,
                "assignee_id": c.assignee_id,
            }
            for c in spec.cards
        ],
    }
    if include_integration:
        payload["integration_requirements"] = (
            getattr(spec, "integration_requirements", None) or []
        )
    if include_observability:
        payload["observability_requirements"] = (
            getattr(spec, "observability_requirements", None) or []
        )
    return payload


def project_native_test_scenarios(
    spec_id: str, all_scenarios: list, criteria: list, *, status: str = "",
    scenario_type: ScenarioType | None = None, linked: str = "", offset: int = 0, limit: int | None = 50,
) -> dict[str, Any]:
    # Apply filters
    filtered = all_scenarios
    if status:
        filtered = [s for s in filtered if s.get("status") == status]
    if scenario_type:
        filtered = [s for s in filtered if s.get("scenario_type") == scenario_type]
    if linked == "linked":
        filtered = [s for s in filtered if s.get("linked_task_ids")]
    elif linked == "unlinked":
        filtered = [s for s in filtered if not s.get("linked_task_ids")]

    total_filtered = len(filtered)
    paginated = filtered[offset:] if limit is None else filtered[offset : offset + limit]

    # Build coverage map (always from full set)
    coverage: dict[int, list[str]] = {i: [] for i, _ in enumerate(criteria)}
    for scenario in all_scenarios:
        for index in _resolve_linked_criteria_to_indices(
            scenario.get("linked_criteria"),
            criteria,
        ):
            coverage.setdefault(index, []).append(scenario["id"])

    indexed_criteria = [{"index": i, "text": c} for i, c in enumerate(criteria)]
    return {
        "spec_id": spec_id,
        "total_scenarios": len(all_scenarios),
        "filtered_count": total_filtered,
        "offset": offset,
        "limit": limit,
        "scenarios": paginated,
        "acceptance_criteria": indexed_criteria,
        "coverage": {
            "total_criteria": len(criteria),
            "covered": sum(1 for v in coverage.values() if v),
            "uncovered_indices": [
                i for i, _ in enumerate(criteria) if not coverage.get(i)
            ],
            "uncovered": [
                c for i, c in enumerate(criteria) if not coverage.get(i)
            ],
            "details": {
                str(i): coverage.get(i, []) for i, _ in enumerate(criteria)
            },
        },
        "summary": {
            "by_status": {
                st: sum(1 for s in all_scenarios if s.get("status") == st)
                for st in ("draft", "ready", "automated", "passed", "failed")
                if any(s.get("status") == st for s in all_scenarios)
            },
            "by_type": {
                t: sum(1 for s in all_scenarios if s.get("scenario_type") == t)
                for t in VALID_SCENARIO_TYPES
                if any(s.get("scenario_type") == t for s in all_scenarios)
            },
            "linked": sum(1 for s in all_scenarios if s.get("linked_task_ids")),
            "unlinked": sum(
                1 for s in all_scenarios if not s.get("linked_task_ids")
            ),
        },
    }


def project_native_business_rules(
    spec_id: str, rules: list, frs: list,
) -> dict[str, Any]:
    from core.mcp.payload_compaction import emit_compaction_metric
    from core.services.analytics_service import (
        _structured_ref_text,
        resolve_linked_fr_indices,
    )

    result = []
    deduped_count = 0
    for r in rules:
        entry = dict(r)
        linked = r.get("linked_requirements") or []
        # FR7 dedup: previously the full FR text was emitted twice — under
        # the raw ``linked_requirements`` AND under ``resolved_requirements``.
        # Resolve once (structured-FR aware): emit canonical fr_id under
        # ``linked_requirements`` (IMPL-2: projection now emits fr_id, not
        # re-derived index); carry the human ``[FR-n] <text>`` only under
        # ``resolved_requirements``. Legacy FRs without an id fall back to
        # str(index) so output is never empty.
        idxs = sorted(resolve_linked_fr_indices(linked, frs))
        entry["linked_requirements"] = [
            _structured_ref_id(frs[i]) or str(i) for i in idxs if 0 <= i < len(frs)
        ]
        entry["resolved_requirements"] = [
            f"[FR-{i}] {_structured_ref_text(frs[i])}"
            for i in idxs
            if 0 <= i < len(frs)
        ]
        # Robustness: preserve legacy refs that don't resolve to any FR so
        # old data does not silently lose context.
        unresolved = [
            ref for ref in linked if not resolve_linked_fr_indices([ref], frs)
        ]
        if unresolved:
            entry["unresolved_requirements"] = unresolved
        deduped_count += len(entry["resolved_requirements"])
        result.append(entry)

    # FR8 / or_f4159e58: this list dedups full FR text — emit the safe
    # metric (counts only, no FR text / body).
    emit_compaction_metric(
        tool_name="okto_pulse_list_business_rules",
        deduped_count=deduped_count,
    )
    return {
        "spec_id": spec_id,
        "total": len(result),
        "business_rules": result,
    }


def project_native_api_contracts(
    spec_id: str, contracts: list, existing_rules: dict, frs: list, trs: list,
) -> dict[str, Any]:
    from core.mcp.payload_compaction import emit_compaction_metric
    from core.services.analytics_service import (
        _structured_ref_text,
        resolve_linked_fr_indices,
    )

    result = []
    deduped_count = 0
    for c in contracts:
        entry = _project_api_contract(c)

        # Resolve linked rules
        linked_rule_ids = c.get("linked_rules") or []
        resolved_rules = []
        for rid in linked_rule_ids:
            br = existing_rules.get(rid)
            if br:
                resolved_rules.append(f"[{rid}] {br.get('title', '')}")
            else:
                resolved_rules.append(rid)
        entry["resolved_rules"] = resolved_rules

        # FR7 dedup: same as list_business_rules — emit canonical ids
        # under ``linked_requirements`` (IMPL-2: projection now emits fr_id,
        # not re-derived index; legacy FRs without id fall back to str(idx))
        # and carry the human ``[FR-n] <text>`` / ``[TR-id] <text>`` only
        # under ``resolved_requirements`` so full requirement text is not
        # serialized twice.
        linked_reqs = c.get("linked_requirements") or []
        idxs = sorted(resolve_linked_fr_indices(linked_reqs, frs))
        tr_ids: list[str] = []
        unresolved = []
        for ref in linked_reqs:
            if resolve_linked_fr_indices([ref], frs):
                continue
            resolved_tr_ids, unresolved_trs = resolve_linked_requirements_to_ids(
                [ref], trs
            )
            if resolved_tr_ids:
                for tr_id in resolved_tr_ids:
                    if tr_id not in tr_ids:
                        tr_ids.append(tr_id)
            else:
                unresolved.extend(unresolved_trs)
        tr_text_by_id = {
            _structured_ref_id(tr)
            or _structured_ref_text(tr): _structured_ref_text(tr)
            for tr in trs
        }
        entry["linked_requirements"] = [
            _structured_ref_id(frs[i]) or str(i) for i in idxs if 0 <= i < len(frs)
        ] + tr_ids
        entry["resolved_requirements"] = [
            f"[FR-{i}] {_structured_ref_text(frs[i])}"
            for i in idxs
            if 0 <= i < len(frs)
        ] + [f"[TR-{tr_id}] {tr_text_by_id.get(tr_id, '')}" for tr_id in tr_ids]
        # Robustness: preserve legacy refs that don't resolve to any FR/TR.
        if unresolved:
            entry["unresolved_requirements"] = unresolved
        deduped_count += len(entry["resolved_requirements"])

        result.append(entry)

    # FR8 / or_f4159e58: this list dedups full FR text — emit the safe
    # metric (counts only, no FR text / body).
    emit_compaction_metric(
        tool_name="okto_pulse_list_api_contracts",
        deduped_count=deduped_count,
    )
    return {
        "spec_id": spec_id,
        "total": len(result),
        "api_contracts": result,
    }


def native_board_page_command(
    board_id: str, entity_type: str, filters: dict, *, offset: int, limit: int,
):
    story_args = None
    topic_args = None
    if entity_type == "story":

        def _optional_bool_filter(value: Any) -> bool | None:
            if value is None:
                return None
            return _require_boolean(value)

        story_args = {
            "status_filter": filters.get("status") or None,
            "topic_id": filters.get("topic_id") or None,
            "linked": _optional_bool_filter(filters.get("linked")),
            "converted": _optional_bool_filter(filters.get("converted")),
            "include_archived": bool(filters.get("include_archived", False)),
        }
    elif entity_type == "topic":
        topic_args = {
            "include_archived": bool(filters.get("include_archived", False)),
        }

    from core.application.use_cases.mcp_board_crud import McpListByBoardCommand

    return McpListByBoardCommand(
        board_id, entity_type, filters, story_args=story_args, topic_args=topic_args,
        offset=offset, limit=limit,
    )


def project_native_board_page(command, page) -> dict[str, Any]:
    from core.application.use_cases.mcp_board_crud import (
        is_derivation_pending_ideation,
        is_derivation_pending_refinement,
    )

    entity_type = command.entity_type
    filters = command.filters
    if entity_type == "spec":
        items = [
            {
                "id": s.id,
                "title": s.title,
                "description": s.description,
                "status": s.status.value,
                "edition": int(getattr(s, "edition", 1) or 1),
                "version": s.version,
                "assignee_id": s.assignee_id,
                "labels": s.labels,
                "archived": bool(getattr(s, "archived", False)),
                "pre_archive_status": getattr(
                    getattr(s, "pre_archive_status", None),
                    "value",
                    getattr(s, "pre_archive_status", None),
                ),
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat(),
            }
            for s in page.items
        ]
    elif entity_type == "ideation":
        items = [
            {
                "id": i.id,
                "title": i.title,
                "description": i.description,
                "problem_statement": i.problem_statement,
                "complexity": i.complexity.value if i.complexity else None,
                "status": i.status.value,
                "active_refinement_count": getattr(
                    i, "active_refinement_count", 0
                ),
                "active_spec_count": getattr(i, "active_spec_count", 0),
                "derivation_pending": is_derivation_pending_ideation(i),
                "edition": int(getattr(i, "edition", 1) or 1),
                "version": i.version,
                "assignee_id": i.assignee_id,
                "labels": i.labels,
                "archived": bool(getattr(i, "archived", False)),
                "pre_archive_status": getattr(
                    getattr(i, "pre_archive_status", None),
                    "value",
                    getattr(i, "pre_archive_status", None),
                ),
                "created_at": i.created_at.isoformat(),
                "updated_at": i.updated_at.isoformat(),
            }
            for i in page.items
        ]
    elif entity_type == "refinement":
        items = [
            {
                "id": r.id,
                "title": r.title,
                "description": r.description,
                "in_scope": r.in_scope,
                "out_of_scope": r.out_of_scope,
                "status": r.status.value,
                "active_spec_count": getattr(r, "active_spec_count", 0),
                "derivation_pending": is_derivation_pending_refinement(r),
                "edition": int(getattr(r, "edition", 1) or 1),
                "version": r.version,
                "assignee_id": r.assignee_id,
                "labels": r.labels,
                "archived": bool(getattr(r, "archived", False)),
                "pre_archive_status": getattr(
                    getattr(r, "pre_archive_status", None),
                    "value",
                    getattr(r, "pre_archive_status", None),
                ),
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in page.items
        ]
    elif entity_type == "story":
        items = [_story_list_payload(story) for story in page.items]
    else:
        items = [_topic_payload(topic) for topic in page.items]
    result = {
        "board_id": command.board_id, "entity_type": entity_type, "total": page.total_filtered,
        "total_overall": page.total_overall, "offset": command.offset, "limit": command.limit,
        "include_archived": bool(filters.get("include_archived", False)), "items": items,
    }
    if entity_type == "refinement":
        result["ideation_id"] = filters.get("ideation_id", "")
    return result
