"""Resolve Lite completion from current authored scope and result heads."""

from dataclasses import dataclass
from datetime import timezone

from core.application.lite_scope_progress import AuthoredProgressScope
from core.domain.delivery_assessment import resolve_delivery_gate_policy
from core.domain.enums import CardType
from core.domain.scope_progress import ScopePending, ScopeProgress
from core.domain.task_validation_policy import resolve_task_validation_config
from core.ports.relational_application import (
    RelationalApplicationAdapterMissing,
    require_relational_application_adapter,
)
from core.services.gate_contracts import GateContractError
from core.services.bug_regression_scenarios import BugRegressionScenarioEligibilityResolver


_STRUCTURAL_PENDING = frozenset({
    "criterion_unassigned", "criterion_ownership_ambiguous", "card_without_criteria",
})


@dataclass(frozen=True, slots=True)
class LiteCompletion:
    pending: tuple[ScopePending, ...]
    blockers: tuple[ScopePending, ...]
    enforced: bool


def completion_store(session):
    try:
        adapter = require_relational_application_adapter()
    except RelationalApplicationAdapterMissing:
        return None
    factory = getattr(adapter, "lite_progress_completion", None)
    return factory(session) if factory else None


def evaluate_completion(
    progress: ScopeProgress, scope: AuthoredProgressScope, *, spec, board, card=None,
) -> LiteCompletion:
    settings = getattr(board, "settings", None) or {}
    delivery = resolve_delivery_gate_policy(settings) == "blocking" and (
        card is not None or not getattr(spec, "skip_delivery_evidence", False)
    )
    structure = delivery or settings.get("missing_link_gate") == "blocking"
    test_card = card is not None and card.card_type == CardType.TEST
    task_validation = card is not None and not test_card and resolve_task_validation_config(spec, settings)["required"]
    test_links = test_card and (delivery or not settings.get("skip_test_coverage_global", False))
    validation = delivery or task_validation or test_links

    pending = list(progress.pending)
    blockers = [
        item for item in pending
        if (
            validation if item.source_type == "scenario" else
            structure if item.kind in _STRUCTURAL_PENDING else delivery
        )
    ]
    if card is None and delivery and not progress.implementation.total and not any(
        item.kind == "card_without_criteria" for item in blockers
    ):
        blockers.append(ScopePending(
            f"spec:{spec.id}:no_criteria", "spec_without_criteria", "spec", spec.id, "author_criterion",
        ))
    if (task_validation or test_links) and progress.validation.total == 0:
        blockers.append(ScopePending(
            f"card:{card.id}:no_scenarios", "card_without_scenarios", "card", card.id, "link_scenario",
        ))
    if test_links:
        for identity in sorted(set(card.test_scenario_ids or ()) - scope.scenarios.keys()):
            blockers.append(ScopePending(
                f"scenario:{identity}:missing", "scenario_link_missing", "scenario", identity, "link_scenario",
            ))
    return LiteCompletion(tuple(dict.fromkeys([*pending, *blockers])), tuple(blockers), structure or validation)


async def require_lite_completion(store, *, spec, board, card=None) -> None:
    scope = await store.authored_scope(board_id=spec.board_id, spec_id=spec.id)
    card_id = card.id if card is not None else None
    if scope is None or (card_id is not None and card_id not in scope.card_ids):
        raise _completion_error(spec, card, "scope_progress_unavailable", ())
    progress = await store.project(scope, board_id=spec.board_id, spec_id=spec.id, card_id=card_id)
    blockers = evaluate_completion(progress, scope, spec=spec, board=board, card=card).blockers
    if blockers:
        raise _completion_error(spec, card, "scope_progress_incomplete", blockers)


async def lite_bug_regression_ready(store, *, bug, spec, origin, require_passed: bool) -> bool:
    if spec is None or origin is None:
        return False
    scope = await store.authored_scope(board_id=spec.board_id, spec_id=spec.id)
    if scope is None or not {bug.id, origin.id} <= scope.card_ids:
        return False
    candidates = {identity: item for identity, item in scope.scenarios.items()
                  if bug.id in item.card_ids and item.digest is not None}
    if not candidates:
        return False
    eligible = BugRegressionScenarioEligibilityResolver().resolve(
        bug_card=bug, spec=spec, origin_task=origin, candidate_scenario_ids=sorted(candidates),
    ).eligible_scenarios
    if not require_passed:
        return bool(eligible)
    created_at = bug.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    heads = await store.results(board_id=spec.board_id, spec_id=spec.id)
    for item in eligible:
        row = heads.get(("scenario", item.scenario_id))
        if (row and row.subject_digest == candidates[item.scenario_id].digest
            and row.result["status"] == "passed" and row.reported_at >= created_at):
            return True
    return False


def _completion_error(spec, card, code, blockers):
    subject = card if card is not None else spec
    return GateContractError(
        code=code,
        message=(f"Complete the current scope before moving to Done ({len(blockers)} pending items)."
                 if blockers else "The current progress scope is unavailable."),
        gate_type="scope_progress", entity_type="card" if card is not None else "spec",
        entity_id=subject.id, blocked_transition="done", required_tool="pulse_next",
        next_action={"tool": "pulse_next", "entity_id": subject.id},
        enforcement_mode="blocking", enforcement_active=True, would_block_done=True,
        extra_details={
            "pending_count": len(blockers),
            "pending": [{"id": item.id, "kind": item.kind, "source_type": item.source_type,
                         "source_id": item.source_id, "next_action": item.next_action} for item in blockers[:20]],
        },
    )
