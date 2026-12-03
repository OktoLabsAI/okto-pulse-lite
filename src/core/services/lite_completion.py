"""Resolve Lite completion from current authored scope and result heads."""

from datetime import timezone

from core.application.lite_scope_progress import LiteCompletion as LiteCompletion
from core.application.lite_scope_progress import evaluate_completion as evaluate_completion
from core.domain.delivery_assessment import resolve_delivery_gate_policy
from core.domain.task_validation_policy import resolve_task_validation_config
from core.ports.relational_application import (
    RelationalApplicationAdapterMissing,
    require_relational_application_adapter,
)
from core.services.gate_contracts import GateContractError
from core.services.bug_regression_scenarios import BugRegressionScenarioEligibilityResolver


LITE_FINAL_REPORT_FIELDS = {
    "conclusion": "Summarize changes, affected files, decisions, verification and any follow-up.",
    "completeness": "Integer from 0 to 100. 0 means no planned work delivered, 100 means all planned work delivered.",
    "completeness_justification": "Explain the score using the delivered criteria and any unfinished work.",
    "drift": "Integer from 0 to 100. 0 means the work followed the plan, 100 means the approach or result changed completely.",
    "drift_justification": "Describe deviations from the plan or explain why there were none.",
}


def completion_store(session):
    try:
        adapter = require_relational_application_adapter()
    except RelationalApplicationAdapterMissing:
        return None
    factory = getattr(adapter, "lite_progress_completion", None)
    return factory(session) if factory else None


def task_handoff_score_issues(*, spec, board, completeness, drift) -> tuple[str, ...]:
    policy = resolve_task_validation_config(spec, getattr(board, "settings", None) or {})
    if not policy["required"]:
        return ()
    issues = []
    if type(completeness) is int and completeness < policy["min_completeness"]:
        issues.append(f"Completeness is {completeness}%, below the required {policy['min_completeness']}%.")
    if type(drift) is int and drift > policy["max_drift"]:
        issues.append(f"Drift is {drift}%, above the allowed {policy['max_drift']}%.")
    return tuple(issues)


async def require_lite_completion(store, *, spec, board, card=None, transition="done") -> None:
    scope = await store.authored_scope(board_id=spec.board_id, spec_id=spec.id)
    card_id = card.id if card is not None else None
    if scope is None or (card_id is not None and card_id not in scope.card_ids):
        raise _completion_error(spec, card, "scope_progress_unavailable", (), transition)
    progress = await store.project(scope, board_id=spec.board_id, spec_id=spec.id, card_id=card_id)
    blockers = evaluate_completion(progress, scope, spec=spec, board=board, card=card).blockers
    if blockers:
        raise _completion_error(spec, card, "scope_progress_incomplete", blockers, transition)


async def require_lite_pause_checkpoint(store, *, board, card) -> None:
    if (store is None or not card.spec_id
            or getattr(card.card_type, "value", card.card_type) not in {"normal", "bug"}
            or resolve_delivery_gate_policy(getattr(board, "settings", None)) != "blocking"):
        return
    scope = await store.authored_scope(board_id=card.board_id, spec_id=card.spec_id)
    if scope is not None and card.id not in scope.checkpoint_card_ids:
        raise GateContractError(
            code="card_checkpoint_required",
            message="Save a progress checkpoint before moving this Task to On Hold.",
            gate_type="scope_progress", entity_type="card", entity_id=card.id,
            blocked_transition="on_hold", required_tool="pulse_report_progress",
            next_action={"tool": "pulse_report_progress", "card_id": card.id},
            enforcement_mode="blocking", enforcement_active=True, would_block_done=True,
        )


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
    observations = await store.observations(scope, board_id=spec.board_id, spec_id=spec.id)
    for item in eligible:
        observation = observations.get(("scenario", item.scenario_id))
        if (observation and observation.digest == candidates[item.scenario_id].digest
            and observation.status == "passed" and observation.observed_at is not None
            and observation.observed_at >= created_at):
            return True
    return False


def _completion_error(spec, card, code, blockers, transition):
    subject = card if card is not None else spec
    destination = "Validation" if transition == "validation" else "Done"
    return GateContractError(
        code=code,
        message=(f"Complete the current scope before moving to {destination} ({len(blockers)} pending items)."
                 if blockers else "The current progress scope is unavailable."),
        gate_type="scope_progress", entity_type="card" if card is not None else "spec",
        entity_id=subject.id, blocked_transition=transition, required_tool="pulse_next",
        next_action={"tool": "pulse_next", "entity_id": subject.id},
        enforcement_mode="blocking", enforcement_active=True, would_block_done=True,
        extra_details={
            "pending_count": len(blockers),
            "pending": [{"id": item.id, "kind": item.kind, "source_type": item.source_type,
                         "source_id": item.source_id, "next_action": item.next_action, "reason": item.reason}
                        for item in blockers[:20]],
        },
    )
