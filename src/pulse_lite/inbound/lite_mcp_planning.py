"""Project native execution admission and its repairs into the Lite guide."""

from core.domain.delivery_inventory import delivery_digest

_PLAN_READ_PERMISSIONS = (
    "spec.tests.read", "spec.rules.read", "spec.contracts.read",
    "spec.integration_requirements.read", "spec.observability_requirements.read",
)
_OBLIGATION_TYPES = {
    "fr": "functional_requirement", "tr": "technical_requirement", "br": "business_rule",
    "ac": "acceptance_criterion", "api": "api_contract", "ir": "integration_requirement",
    "or": "observability_requirement", "decision": "decision", "card": "task", "spec": "spec",
}
_ACTION_HELP = {
    "link_test_card_to_scenario": "Use pulse_card_save to add the scenario ID to the same-Spec Test Card's test_scenario_ids.",
    "configure_test_scenario": "Use pulse_scenario_save to correct the scenario's criteria or verification method.",
    "configure_criterion_verification": "Use pulse_criterion_save to set verification_profile and requirement_links for what the criterion verifies.",
    "link_criterion_to_task": "Use pulse_criterion_save to assign the implementing Task in linked_task_ids.",
    "configure_requirement_verification": "Use pulse_requirement_save to define how this requirement is verified and connect its criterion paths.",
    "configure_implementation_responsibility": "Use pulse_requirement_save to define the implementing Card's contribution in implementation_plan.",
    "configure_decision_verification": "Use pulse_requirement_save to connect the decision to how it will be verified.",
    "define_execution_scope": "Author the required scope, criteria and implementing Cards before requesting validation.",
    "inspect_execution_plan": "Inspect the Spec's authored coverage and repair the reported planning issue.",
}


def planning_item(source_type: str, identity: str, action: str, reason: str, *, kind: str) -> dict:
    return {
        "id": f"planning:{delivery_digest([source_type, identity, action])}",
        "kind": kind,
        "source_ref": {"type": source_type, "id": identity},
        "blocking": True,
        "reason": reason,
        "next_action": action,
    }


async def read_execution_planning(spec, specs, *, can_read):
    if not all(can_read(permission) for permission in _PLAN_READ_PERMISSIONS):
        return None
    plan = await specs.read_execution_plan(spec)
    qualification = plan.qualification
    gaps: dict[tuple[str, str, str], set[str]] = {}

    def add(kind, identity, action, code):
        gaps.setdefault((kind, identity, action), set()).add(code)

    for issue in qualification["planning_issues"]:
        code = issue["code"]
        if card_id := issue.get("card_id"):
            action = "link_test_card_to_scenario" if code.startswith("verification_card_scenario") else "inspect_execution_plan"
            add("test", card_id, action, code)
        elif scenario_id := issue.get("scenario_id"):
            add("scenario", scenario_id, "configure_test_scenario", code)
        else:
            add("spec", spec.id, "inspect_execution_plan", code)

    scenarios = qualification["scenario_plans"]
    for scenario in scenarios:
        for code in scenario["work_blockers"]:
            add("scenario", scenario["scenario_id"], "link_test_card_to_scenario", code)
        for code in scenario["blockers"]:
            add("scenario", scenario["scenario_id"], "configure_test_scenario", code)

    for issue in qualification["issues"]:
        code = issue["code"]
        if criterion_id := issue.get("criterion_id"):
            add("acceptance_criterion", criterion_id, "configure_criterion_verification", code)
        else:
            action = "define_execution_scope" if code == "spec_scope_verification_required" else "inspect_execution_plan"
            add("spec", spec.id, action, code)

    unresolved = set()
    for requirement in qualification["requirements"]:
        kind = requirement["requirement_type"]
        identity = requirement["requirement_id"]
        for entry in requirement["blockers"]:
            add(kind, identity, "configure_requirement_verification", entry["code"])
            unresolved.add((kind, identity))
        for path in requirement["criteria_paths"]:
            for code in path["planning_blockers"]:
                add("acceptance_criterion", path["criterion_id"], "configure_test_scenario", code)

    for obligation in plan.inventory.rows:
        if not obligation.blockers:
            continue
        family, identity = obligation.binding.obligation_ref.split(":", 1)
        kind = _OBLIGATION_TYPES.get(family)
        if kind is None:
            add("spec", spec.id, "inspect_execution_plan", "execution_obligation_type_unrecognized")
            continue
        if (kind, identity) in unresolved:
            continue
        action = {
            "ac": "link_criterion_to_task",
            "decision": "configure_decision_verification",
            "api": "link_task_to_requirement",
            "card": "inspect_execution_plan",
            "spec": "inspect_execution_plan",
        }.get(family, "configure_implementation_responsibility")
        for code in obligation.blockers:
            add(kind, identity, action, code)

    if not plan.complete and not gaps:
        for code in plan.inventory.issues or ("spec_execution_plan_incomplete",):
            add("spec", spec.id, "inspect_execution_plan", code)
    pending = [
        planning_item(
            kind, identity, action,
            f"{_ACTION_HELP.get(action, 'Use pulse_relation_save with relation_type=link_task.')} "
            f"Planning checks: {', '.join(sorted(reasons))}.",
            kind="execution_plan_gap",
        )
        for (kind, identity, action), reasons in gaps.items()
    ]
    allocated = sum(bool(scenario["test_card_ids"]) for scenario in scenarios)
    return plan.complete, allocated, len(scenarios), pending


_QUALITY_ACTIONS = (
    ("curated_checklist", "complete_curated_checklist",
     "Use the Checklist section in the Spec or the board-scoped checklist-executions API."),
    ("requirement_lint", "record_requirement_lint",
     "Read GET /api/v1/specs/{spec_id}/requirement-lint/preflight and submit actual lint findings with POST /api/v1/specs/{spec_id}/requirement-lint."),
    ("decomposition", "submit_spec_evaluation",
     "Use pulse_read with profile=evaluations for the revision and pulse_transition with action=submit_evaluation for the assessment."),
    ("spec_validation", "submit_spec_validation",
     "Use pulse_next with validation_cycle.include_planning=true for the submission fence, then pulse_transition with action=validate and spec_validation."),
)


def quality_pending(spec_id: str, readiness: dict) -> list[dict]:
    components = {component["key"]: component for component in readiness["components"]}
    pending = []
    for key, expected_action, help_text in _QUALITY_ACTIONS:
        component = components[key]
        if component["state"] == "ready":
            continue
        action = component["next_action"]
        if action is None or action == "resolve_checklist_configuration":
            if component.get("message") and key == "curated_checklist":
                pending.append(planning_item(
                    "spec", spec_id, "resolve_checklist_configuration", component["message"], kind=key,
                ))
            continue
        if action == expected_action:
            pending.append(planning_item(
                "spec", spec_id, action,
                f"{', '.join(component['reason_codes'])}. {help_text.replace('{spec_id}', spec_id)}",
                kind=key,
            ))
    return pending
