"""Project Spec and Task obligations from the scoped report used for completion."""

from collections import defaultdict

from core.domain.effective_delivery_coverage import contribution_verification_criteria
from core.models.lite_scope_progress import LiteRequirementProgress, LiteRequirementProgressItem
from pulse_lite.inbound.lite_mcp_planning import _OBLIGATION_TYPES, _source_labels


def project_requirement_progress(spec, card_id, plan, progress, *, limit=None):
    if not plan.inventory.population_complete:
        return None

    observations = {(item.kind, item.id): item for item in progress.items}
    scenarios_by_criterion = defaultdict(set)
    for scenario in spec.test_scenarios or ():
        if ("scenario", scenario["id"]) in observations:
            for criterion_id in scenario.get("linked_criteria") or ():
                scenarios_by_criterion[criterion_id].add(scenario["id"])

    labels = _source_labels(spec)
    rows = (plan.inventory.card_obligations(card_id) if card_id is not None
            else tuple(row for row in plan.inventory.rows if row.family != "decision"))
    items = []
    for row in rows if limit is None else rows[:limit]:
        ref = row.binding.obligation_ref
        family, identity = ref.split(":", 1)
        label = labels.get((_OBLIGATION_TYPES[family], identity), identity)
        contributions = [item for item in row.required_contributions if card_id is None or item.card_id == card_id]
        if row.not_required or (
            not contributions and not row.blockers and any(item.card_id == card_id for item in row.contributions)
        ):
            items.append(LiteRequirementProgressItem(ref=ref, label=label, criterion_ids=[], scenario_ids=[],
                implementation="not_required", verification="not_required", next_step=None))
            continue
        criteria_by_contribution = [contribution_verification_criteria(row, item) for item in contributions]
        criteria = sorted({value for selected in criteria_by_contribution for value in selected})
        scenarios = sorted({identity for criterion in criteria for identity in scenarios_by_criterion[criterion]})
        criterion_states = [observations.get(("criterion", item)) for item in criteria]
        if (not criteria or (card_id is None and (row.blockers or not all(criteria_by_contribution)))
                or any(state is None or state.status in {"ambiguous", "unassigned"} for state in criterion_states)):
            implementation, verification = "blocked", "waiting"
            next_step = "Resolve the acceptance criteria and their Task ownership in the Spec."
        elif any(state.status == "blocked" for state in criterion_states):
            implementation, verification = "blocked", "waiting"
            next_step = "Resolve the blocked criterion and update its result in pulse_report_progress."
        elif not all(state.status == "done" for state in criterion_states):
            implementation = "partial" if any(state.status == "done" for state in criterion_states) else "pending"
            verification = "waiting"
            next_step = "Report the remaining criterion results with pulse_report_progress."
        else:
            implementation = "reported"
            verification, next_step = _verification_state(criteria, scenarios, scenarios_by_criterion, observations)
        items.append(LiteRequirementProgressItem(ref=ref, label=label, criterion_ids=criteria, scenario_ids=scenarios,
            implementation=implementation, verification=verification, next_step=next_step))

    return LiteRequirementProgress(items=items, truncated=limit is not None and len(rows) > limit)


def _verification_state(criteria, scenarios, scenarios_by_criterion, observations):
    if any(not scenarios_by_criterion[criterion] for criterion in criteria):
        return "blocked", "Link a verification scenario to each criterion in the Spec."
    states = [observations[("scenario", identity)] for identity in scenarios]
    if all(item.status == "passed" and item.verification_status == "passed" for item in states):
        return "verified", None
    if any(item.status == "failed" or item.verification_status == "failed" for item in states):
        return "failed", "Review the failed scenario and report a new result after correcting the behavior."
    if any(item.status == "stale" or item.verification_status == "stale" for item in states):
        issue = next((item.verification_issue for item in states if item.verification_issue), None)
        guidance = "Run the affected scenarios on the latest work and report the actual observation time."
        return "stale", f"{issue} {guidance}" if issue else guidance
    return "pending", "Run the linked scenarios and attach their proof in pulse_report_progress."
