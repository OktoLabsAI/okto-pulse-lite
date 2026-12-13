"""Project native execution admission and its repairs into the Lite guide."""

from typing import NamedTuple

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
_REPAIR_GUIDANCE = {
    "configure_test_scenario": (
        "Complete the test scenario",
        "Set a verification method and link the acceptance criteria this scenario actually verifies.",
        "pulse_scenario_save", ("patch.verification_method", "patch.linked_criteria"),
    ),
    "link_criterion_to_scenario": (
        "Verify the criterion in a scenario",
        "Find or create a Spec scenario that exercises this criterion. Add the criterion ID to the scenario's linked criteria and set its verification method and expected result.",
        "pulse_scenario_save", ("patch.linked_criteria", "patch.verification_method"),
    ),
    "configure_criterion_verification": (
        "Define what the criterion verifies",
        "Set the criterion’s verification profile and link each active requirement or rule that it verifies. Set the condition being verified when the criterion has no text.",
        "pulse_criterion_save", ("patch.verification_profile", "patch.requirement_links", "patch.text"),
    ),
    "link_criterion_to_task": (
        "Assign an implementing Task to the criterion",
        "Choose one active Task in this Spec that implements the full observable outcome. Save its ID alone in patch.linked_task_ids. "
        "The owner is the Task that delivers the outcome.",
        "pulse_criterion_save", ("patch.linked_task_ids",),
    ),
    "resolve_criterion_task_ownership": (
        "Resolve the criterion’s Task ownership",
        "Save exactly one responsible Task ID in patch.linked_task_ids. If the work has independent observable outcomes, "
        "split them into distinct criteria, give each an owner and preserve the requirement and scenario links.",
        "pulse_criterion_save", ("patch.linked_task_ids",),
    ),
    "configure_requirement_verification": (
        "Define the requirement’s verification profiles",
        "Set the requirement’s verification mode and required profiles. Use explicit verification for a requirement verified by its own criteria. Use inherited verification only when a real source requirement supplies the evidence.",
        "pulse_requirement_save", ("patch.verification.mode", "patch.verification.required_profiles", "patch.verification.inheritance"),
    ),
    "link_requirement_verification_path": (
        "Link a criterion for the required verification profile",
        "Find or create an acceptance criterion for each listed profile. Set that profile on the criterion and add this requirement or rule to its requirement links. Link a scenario that verifies the criterion.",
        "pulse_criterion_save", ("patch.verification_profile", "patch.requirement_links"),
    ),
    "configure_implementation_responsibility": (
        "Assign the requirement’s implementation",
        "Save one contribution for each linked Task in patch.implementation_plan.contributions. Use card_id, scope: selected_criteria, "
        "criterion_ids from this requirement, and a summary of that Task’s work. Cover all criteria across the contributions. "
        "For one Task that owns the whole requirement, set patch.implementation_plan to null to derive ownership from its saved link.",
        "pulse_requirement_save", ("patch.implementation_plan",),
    ),
    "sync_requirement_contributions": (
        "Align the implementation plan with the requirement’s Task links",
        "Update patch.implementation_plan so its contribution card_ids match the saved Task IDs exactly. "
        "Keep the valid contributions and define the scope of each added Task. "
        "If one Task now implements the entire requirement, set patch.implementation_plan to null to derive ownership from its link.",
        "pulse_requirement_save", ("patch.implementation_plan",),
    ),
    "configure_decision_verification": (
        "Set the decision’s verification path",
        "Link the decision to the requirement or criterion obligations that verify it, or define its inspection criteria when verification requires an inspection.",
        "pulse_decision_save", ("patch.verification",),
    ),
    "link_task_to_requirement": (
        "Link an implementing Task",
        "Call pulse_relation_save with relation_type=link_task and operation=add. Use the Task as "
        "source and the requirement as target. Read the Task with pulse_read target_type=card profile=detail. Map "
        "result.spec_links.spec_revision to expected_revision, spec_edition to expected_edition, "
        "and card_revision to expected_card_revision.",
        "pulse_relation_save", ("board_id", "spec_id", "source", "target", "relation_type", "operation",
                                "expected_revision", "expected_edition", "expected_card_revision", "request_id"),
    ),
    "define_execution_scope": (
        "Define the implementation and verification scope",
        "Add the missing requirements, acceptance criteria and Tasks that represent the Spec’s intended behavior.",
        "pulse_spec_save", (),
    ),
    "inspect_execution_plan": (
        "Repair the affected execution-plan item",
        "Open the affected item and use its check codes to inspect the incomplete or invalid part of the plan.",
        None, (),
    ),
}

_SPEC_PLAN_FIELDS = {
    "functional_requirement": "functional_requirements", "technical_requirement": "technical_requirements",
    "business_rule": "business_rules", "api_contract": "api_contracts", "integration_requirement": "integration_requirements",
    "observability_requirement": "observability_requirements", "acceptance_criterion": "acceptance_criteria",
    "decision": "decisions", "scenario": "test_scenarios",
}

_REVIEW_SCOPE_LIMIT = 100


class ExecutionPlanning(NamedTuple):
    complete: bool
    gaps: list[dict]
    basis: str
    review_scope: dict


def _review_scope(plan, scenarios):
    obligations = []
    for row in plan.inventory.rows:
        kind, identity = row.binding.obligation_ref.split(":", 1)
        if kind not in _OBLIGATION_TYPES or row.not_required:
            continue
        contributions = row.required_contributions
        obligations.append({
            "source_ref": {"type": _OBLIGATION_TYPES[kind], "id": identity},
            "task_ids": sorted({fact.card_id for fact in contributions})[:_REVIEW_SCOPE_LIMIT],
            "criterion_ids": sorted({cid for fact in contributions for cid in fact.criterion_ids})[:_REVIEW_SCOPE_LIMIT],
        })
    scenario_rows = [{
        "id": scenario["scenario_id"], "method": scenario["method"],
        "criterion_ids": scenario["criterion_ids"][:_REVIEW_SCOPE_LIMIT],
        "task_ids": scenario["task_ids"][:_REVIEW_SCOPE_LIMIT],
    } for scenario in scenarios[:_REVIEW_SCOPE_LIMIT]]
    return {
        "obligations": obligations[:_REVIEW_SCOPE_LIMIT], "scenarios": scenario_rows,
        "truncated": (not plan.inventory.population_complete
                      or not plan.qualification.get("planning_population_complete")
                      or len(obligations) > _REVIEW_SCOPE_LIMIT or len(scenarios) > _REVIEW_SCOPE_LIMIT
                      or any(len(row[key]) >= _REVIEW_SCOPE_LIMIT for row in (*obligations, *scenario_rows)
                             for key in ("task_ids", "criterion_ids"))),
    }


def _source_labels(spec):
    return {
        (kind, row["id"]): label[:180]
        for kind, field in _SPEC_PLAN_FIELDS.items()
        for row in (getattr(spec, field, None) or ()) if isinstance(row, dict) and isinstance(row.get("id"), str)
        if isinstance(label := (row.get("title") or row.get("text") or row.get("path")), str) and label.strip()
    }


def _allocation_instruction(action, row):
    links = row.get("linked_task_ids") or []
    if not isinstance(links, list) or any(not isinstance(identity, str) for identity in links):
        return ""
    if action == "resolve_criterion_task_ownership":
        if len(links) > 1:
            return f" This criterion already has {len(links)} Task links ({', '.join(links[:10])}) and needs one owner."
        if links:
            return f" The saved Task ({links[0]}) cannot own work in the current plan. Check its status and Spec before choosing an active Task."
        return " The linked requirements point to several possible owners. Choose one for this criterion."
    if action == "sync_requirement_contributions":
        plan = row["implementation_plan"]
        saved = ", ".join(links[:10]) or "none"
        planned = ", ".join(entry["card_id"] for entry in plan["contributions"][:10]) or "none"
        return f" Saved Task links ({len(links)}) — {saved}. Tasks in the current implementation plan — {planned}."
    if action == "configure_implementation_responsibility" and links:
        return f" Saved Task links ({len(links)}) — {', '.join(links[:10])}."
    return ""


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
    profiles: dict[tuple[str, str, str], set[str]] = {}
    labels = _source_labels(spec)
    rows = {
        (kind, row["id"]): row
        for kind, field in _SPEC_PLAN_FIELDS.items()
        for row in (getattr(spec, field, None) or ()) if isinstance(row, dict) and isinstance(row.get("id"), str)
    }

    def add(kind, identity, action, code, *, profile=None):
        key = kind, identity, action
        gaps.setdefault(key, set()).add(code)
        if profile:
            profiles.setdefault(key, set()).add(profile)

    for issue in qualification["planning_issues"]:
        code = issue["code"]
        if issue.get("card_id"):
            add("spec", spec.id, "inspect_execution_plan", code)
        elif scenario_id := issue.get("scenario_id"):
            add("scenario", scenario_id, "configure_test_scenario", code)
        else:
            add("spec", spec.id, "inspect_execution_plan", code)

    scenarios = qualification["scenario_plans"]
    for scenario in scenarios:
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
            code = entry["code"]
            action = ("link_requirement_verification_path" if code == "verification_path_missing"
                      else "configure_requirement_verification")
            add(kind, identity, action, code, profile=entry.get("profile"))
            unresolved.add((kind, identity))
        for path in requirement["criteria_paths"]:
            for code in path["planning_blockers"]:
                add("acceptance_criterion", path["criterion_id"], "link_criterion_to_scenario", code)

    declared_owners = {}
    for obligation in plan.inventory.rows:
        family, identity = obligation.binding.obligation_ref.split(":", 1)
        if kind := _OBLIGATION_TYPES.get(family):
            declared_owners[(kind, identity)] = obligation.declared_card_ids

    for obligation in plan.inventory.rows:
        if not obligation.blockers:
            continue
        family, identity = obligation.binding.obligation_ref.split(":", 1)
        kind = _OBLIGATION_TYPES.get(family)
        if kind is None:
            add("spec", spec.id, "inspect_execution_plan", "execution_obligation_type_unrecognized")
            continue
        reasons = obligation.blockers
        if (kind, identity) in unresolved:
            # These are consequences of missing verification paths. Independently
            # repairable contribution errors belong in the same report.
            reasons = set(reasons) - {
                "implementation_qualification_unresolved", "delivery_inventory_work_unassigned",
            }
        if family == "ac" and set(reasons) == {"delivery_inventory_work_unassigned"}:
            criterion = rows.get((kind, identity), {})
            links = [(link.get("requirement_type"), link.get("requirement_id"))
                     for link in criterion.get("requirement_links") or () if isinstance(link, dict)]
            owners = [declared_owners.get(link, ()) for link in links]
            if (not criterion.get("linked_task_ids") and unresolved.intersection(links)
                    and owners and len(owners[0]) == 1 and all(owner == owners[0] for owner in owners)):
                # Resolve the existing verification work first. With one shared Task
                # the qualified requirements can derive the criterion owner.
                continue
        action = {
            "ac": "link_criterion_to_task",
            "decision": "configure_decision_verification",
            "api": "link_task_to_requirement",
            "card": "inspect_execution_plan",
            "spec": "inspect_execution_plan",
        }.get(family, "configure_implementation_responsibility")
        if family == "ac" and "delivery_inventory_allocation_unresolved" in reasons:
            action = "resolve_criterion_task_ownership"
        elif action == "configure_implementation_responsibility" and "implementation_contribution_links_changed" in reasons:
            action = "sync_requirement_contributions"
        for code in reasons:
            add(kind, identity, action, code)

    if not plan.complete and not gaps:
        for code in plan.inventory.issues or ("spec_execution_plan_incomplete",):
            add("spec", spec.id, "inspect_execution_plan", code)
    pending = []
    for (kind, identity, action), reasons in sorted(gaps.items()):
        title, instruction, tool, fields = _REPAIR_GUIDANCE[action]
        instruction += _allocation_instruction(action, rows.get((kind, identity), {}))
        if action in {"configure_implementation_responsibility", "sync_requirement_contributions"} and not rows.get((kind, identity), {}).get("linked_task_ids"):
            instruction = "First link an active implementing Task in this Spec. " + instruction
            fields = ("patch.linked_task_ids", *fields)
        missing_profiles = sorted(profiles.get((kind, identity, action), ()))
        if missing_profiles:
            instruction += f" Required profiles: {', '.join(missing_profiles)}."
        entry = planning_item(kind, identity, action, instruction, kind="execution_plan_gap")
        entry["repair"] = {
            "title": title, "source_label": labels.get((kind, identity), identity),
            "reason_codes": sorted(reasons), "required_profiles": missing_profiles,
            "tool": tool, "fields": list(fields),
        }
        pending.append(entry)
    basis = delivery_digest([plan.inventory.snapshot_sha256, qualification])
    return ExecutionPlanning(plan.complete, pending, basis, _review_scope(plan, scenarios))


_CHECK_NAMES = {
    "acceptance_coverage": "Acceptance criteria and scenario coverage",
    "test_card_coverage": "Test Card coverage",
    "business_coverage": "Business rule coverage",
    "technical_coverage": "Technical requirement coverage",
    "contract_coverage": "API contract coverage",
    "integration_coverage": "Integration requirement coverage",
    "observability_coverage": "Observability requirement coverage",
    "task_requirement_links": "Task and requirement links",
    "decision_verification": "Decision verification",
    "code_evidence": "Code evidence",
    "architecture": "Architecture",
    "resource_coverage": "Resource coverage",
    "execution_plan": "Execution plan",
    "planning_snapshot": "Planning revision",
    "requirement_lint": "Requirement Lint",
    "curated_checklist": "Board checklist",
    "spec_review": "Review the Spec",
    "qualitative_assessment": "Qualitative Spec assessment",
    "spec_validation": "Spec assessment",
    "decomposition": "Decomposition",
}
_EVIDENCE_FIELDS = {
    "spec_review": ("validation.findings", (
        "Submit current findings with detail, remediation, severity (blocking or advisory) and the Spec item reference when available. "
        "Use [] only after checking that no issues remain."
    )),
    "qualitative_assessment": ("validation.qualitative_assessment", (
        "Score inspection reliability (confidence), understandable intent (clarity), objective pass/fail (assertiveness), "
        "direction for material choices (decidability), Task and scenario coverage (completeness), and competing readings (ambiguity). "
        "Use an integer 0 to 100 and cite evidence for each score. Compare each with validation_report.qualitative_review.thresholds, "
        "using ambiguity as a maximum. Apply the rubric in pulse-lite://guides/specification. "
        "Read qualitative_review.dimension_results for the outcome and remediation per dimension. "
        "Correct the cited evidence and refresh the report before reassessing."
    )),
    "spec_validation": ("validation.assessment", "Score the five dimensions from the Spec and justify each score. Set the recommendation to reflect the evidence."),
    "decomposition": ("validation.decomposition", "Assess the quality of the Task and Test breakdown and justify your recommendation."),
    "curated_checklist": (
        "validation.checklist",
        "Answer every item in this report’s checklist_items. Copy each item_id and record pass, fail, or not_applicable "
        "when allowed. Cite a Spec section or item ID in anchor. Give a rationale for not_applicable. "
        "Submit the answers together in validation.checklist.",
    ),
}


def validation_work(spec, unresolved, gaps, *, inputs, coverage_gaps=(), review_findings=(),
                    can_link_code_evidence=False, can_read_code_evidence_matrix=False):
    """Use the same repair instructions and scope for the dashboard and MCP."""
    def item(*, identity, kind, check, action, title, instruction, reasons, source=None, label=None,
             tool=None, fields=(), required_profiles=()):
        return {
            "id": identity, "kind": kind, "check": check, "action": action,
            "title": title, "instruction": instruction, "reason_codes": list(reasons),
            "source_ref": source or {"type": "spec", "id": spec.id}, "source_label": label,
            "tool": tool, "fields": list(fields), "required_profiles": list(required_profiles),
        }

    work = []
    for gap in gaps:
        repair = gap["repair"]
        work.append(item(
            identity=gap["id"], kind="repair", check="execution_plan", action=gap["next_action"],
            title=repair["title"], instruction=gap["reason"], reasons=repair["reason_codes"],
            source=gap["source_ref"], label=repair["source_label"], tool=repair["tool"],
            fields=repair["fields"], required_profiles=repair["required_profiles"],
        ))
    detailed = {"spec_review"} if review_findings else set()
    for index, finding in enumerate(review_findings):
        source = finding.get("source_ref")
        work.append(item(
            identity=f"spec_review:{index}", kind="repair", check="spec_review", action="resolve_finding",
            title=finding["detail"], instruction=finding["remediation"], reasons=("spec_review_finding_open",),
            source=source, label=_source_labels(spec).get((source["type"], source["id"])) if source else None,
        ))
    labels = _source_labels(spec) if coverage_gaps else {}
    queued = {(item["action"], item["source_ref"]["type"], item["source_ref"]["id"]) for item in work}
    for check_key, gap in coverage_gaps:
        if gap.source_ids:
            detailed.add(check_key)
        for source_id in sorted(set(gap.source_ids)):
            business_rule_link = gap.source_type == "functional_requirement"
            action = {
                "acceptance_coverage": "link_criterion_to_scenario",
                "decision_verification": "configure_decision_verification",
            }.get(check_key, "link_business_rule_to_requirement" if business_rule_link else "link_task_to_requirement")
            if (action, gap.source_type, source_id) in queued:
                continue
            title, instruction, tool, fields = (
                (_CHECK_NAMES[check_key], "Add this functional requirement ID to the applicable business "
                 "rule using pulse_requirement_save with kind=business_rule.",
                 "pulse_requirement_save", ("kind", "patch.linked_requirements"))
                if business_rule_link else _REPAIR_GUIDANCE[action]
            )
            work.append(item(
                identity=f"{check_key}:{source_id}", kind="repair", check=check_key, action=action,
                title=title, instruction=instruction, reasons=(check_key + "_required",),
                source={"type": gap.source_type, "id": source_id},
                label=labels.get((gap.source_type, source_id), source_id), tool=tool, fields=fields,
            ))
    for check in unresolved:
        key, reasons = check["key"], check["reason_codes"]
        if (key == "execution_plan" and gaps) or key in detailed:
            continue
        if key == "code_evidence" and "code_evidence_disposition_required" in reasons and check["result_ids"]:
            for evidence_id in check["result_ids"]:
                link = item(
                    identity=f"code_evidence:{evidence_id}", kind="repair" if can_link_code_evidence else "access",
                    check=key, action="link_code_evidence" if can_link_code_evidence else "review_code_evidence",
                    title="Review inherited Code Evidence", reasons=reasons,
                    source={"type": "code_evidence", "id": evidence_id},
                    instruction=(
                        "Read the Spec's code_evidence_matrix profile. Link this evidence to the Spec item it supports, "
                        "with the relation and rationale. If it does not apply, identify the evidence ID and "
                        "use pulse_spec_save code_evidence_disposition with evidence_id, disposition and justification when authorized. Recheck the matrix."
                        if can_link_code_evidence else
                        "Report the specific evidence ID and missing link permission. Recheck the matrix after review."
                    ),
                    tool=("pulse_spec_save" if can_link_code_evidence else
                          "pulse_read" if can_read_code_evidence_matrix else None),
                    fields=("code_evidence_link.entity_type", "code_evidence_link.entity_id",
                            "code_evidence_link.relation_type", "code_evidence_link.rationale")
                    if can_link_code_evidence else (),
                    required_profiles=("code_evidence_matrix",) if can_read_code_evidence_matrix else (),
                )
                if can_link_code_evidence:
                    link["arguments"] = {
                        "board_id": spec.board_id, "spec_id": spec.id, "expected_revision": spec.version,
                        "code_evidence_link": {"evidence_id": evidence_id},
                    }
                elif can_read_code_evidence_matrix:
                    link["arguments"] = {
                        "board_id": spec.board_id, "target_type": "spec", "target_id": spec.id,
                        "profile": "code_evidence_matrix",
                    }
                work.append(link)
            continue
        fields = ()
        tool = None
        if "checklist_validation_binding_snapshot_missing" in reasons:
            kind, action = "configuration", "configure_board_checklist"
            instruction = "Report the missing Spec checklist configuration to the board administrator. Recheck pulse_next after the configuration is resolved."
        elif "decomposition_rejected" in reasons:
            kind, action = "decision", "resolve_rejected_decomposition"
            instruction = (
                "Review the rejected decomposition in Validation history and correct the plan. "
                "Ask the responsible reviewer or Board administrator to confirm reopening a new edition before submitting validation again."
            )
        elif key in inputs:
            kind, action, tool = "evidence", "provide_validation_evidence", "pulse_transition"
            field, instruction = _EVIDENCE_FIELDS[key]
            if check["message"]:
                instruction = check["message"] + " " + instruction
            fields = (field,)
        elif any(code.endswith("access_required") for code in reasons) or key in _EVIDENCE_FIELDS and check["state"] == "blocked":
            kind, action = "access", "request_access"
            instruction = "Ask the Board administrator for the permission needed to review or resolve this check."
        elif check["state"] == "unavailable":
            kind, action = "unavailable", "inspect_check"
            instruction = check["message"] or "The validation service could not determine this check’s result. Inspect the reported reason and rerun validation."
        else:
            kind, action = "repair", "repair_" + key
            instruction = check["message"] or "Open this section of the Spec and resolve the failed check."
        work.append(item(identity=key, kind=kind, check=key, action=action, title=_CHECK_NAMES[key],
                         instruction=instruction, reasons=reasons, tool=tool, fields=fields))
    return work


_REQUIREMENT_KINDS = {
    "functional_requirement": "functional", "technical_requirement": "technical",
    "business_rule": "business_rule", "api_contract": "api_contract",
    "integration_requirement": "integration", "observability_requirement": "observability",
}


def repair_arguments(spec, item):
    """Provide only selectors and fences we know. The agent supplies the edit."""
    tool, source = item["tool"], item["source_ref"]
    base = {"board_id": spec.board_id, "spec_id": spec.id, "expected_revision": spec.version}
    match tool, source["type"]:
        case "pulse_relation_save", kind if kind in _REQUIREMENT_KINDS:
            # Both revisions must come from the same Task's spec_links snapshot.
            return {"board_id": spec.board_id, "spec_id": spec.id, "target": source,
                    "relation_type": "link_task", "operation": "add"}
        case "pulse_relation_save", "task":
            return {"board_id": spec.board_id, "spec_id": spec.id, "source": source,
                    "relation_type": "link_task", "operation": "add"}
        case "pulse_requirement_save", kind if kind in _REQUIREMENT_KINDS:
            if item["action"] != "link_business_rule_to_requirement":
                return {**base, "kind": _REQUIREMENT_KINDS[kind], "requirement_id": source["id"]}
            return {**base, "kind": "business_rule"}
        case "pulse_criterion_save", "acceptance_criterion":
            return {**base, "criterion_id": source["id"]}
        case "pulse_scenario_save", "scenario":
            return {**base, "scenario_id": source["id"]}
        case "pulse_scenario_save", "acceptance_criterion":
            return base
        case "pulse_decision_save", "decision":
            return {"board_id": spec.board_id, "scope_ref": {"type": "spec", "id": spec.id},
                    "expected_revision": spec.version, "decision_id": source["id"]}
        case "pulse_spec_save", "spec":
            return base
    return None


VALIDATION_ACTIONS = frozenset({
    "complete_curated_checklist", "record_requirement_lint", "submit_spec_evaluation",
    "submit_spec_validation", "resolve_checklist_configuration",
})


def project_unified_validation_actions(cycle: dict) -> None:
    """Keep the native validation facts and publish one Lite action."""
    def replace_action(row):
        if row and row.get("next_action") in VALIDATION_ACTIONS:
            row["next_action"] = "validate_spec"

    planning = cycle.get("planning_readiness") or {}
    for component in planning.get("components", ()):
        replace_action(component)
    replace_action(cycle.get("validation_summary"))
    cycle["remaining_actions"] = list(dict.fromkeys(
        "validate_spec" if action in VALIDATION_ACTIONS else action
        for action in cycle.get("remaining_actions", ())
    ))
