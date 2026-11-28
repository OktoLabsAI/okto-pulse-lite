"""Reconcile Board settings and installed planning decisions with the gate matrix."""

import json
from pathlib import Path
from xml.etree import ElementTree

from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-a16-gate-policy-coverage.json"
COGNITIVE = "inventory/r5-cognitive-readiness-rollout-verification.json"
GATE_PREFIX = "gate_contract:"
SETTING_PREFIX = "board_setting:"
NATIVE_PLANNING = {
    "spec_validation": "spec_validation",
    "spec_planning_acceptance_coverage": "acceptance_coverage",
    "spec_planning_test_card_coverage": "test_card_coverage",
    "spec_planning_business_coverage": "business_coverage",
    "spec_planning_technical_coverage": "technical_coverage",
    "spec_planning_contract_coverage": "contract_coverage",
    "spec_planning_integration_coverage": "integration_coverage",
    "spec_planning_observability_coverage": "observability_coverage",
    "spec_planning_task_requirement_links": "task_requirement_links",
    "spec_planning_code_evidence": "code_evidence",
    "spec_planning_requirement_lint": "requirement_lint",
    "spec_planning_architecture": "architecture",
    "spec_planning_resource_coverage": "resource_coverage",
}
NON_TYPED_CONFIGURATION = {
    "spec_checklist": "versioned_checklist_binding",
    "spec_dependencies": "spec_prerequisite_relationships",
    "spec_planning_decision_verification": "decision_verification_plan",
    "spec_planning_policy_compliance": "versioned_guideline_binding",
    "guideline_semantic_transition": "versioned_guideline_binding",
}


def gate_coverage(gates):
    typed = {key.removeprefix(SETTING_PREFIX) for key in gates if key.startswith(SETTING_PREFIX)}
    records = {}
    for identity, row in gates.items():
        if not identity.startswith(GATE_PREFIX):
            continue
        gate = identity.removeprefix(GATE_PREFIX)
        contract = json.loads(row["baseline_contract"])
        fields = set(contract.get("board_settings", {})) | set(contract.get("board_controls", {}))
        if override := contract.get("board_override"):
            fields.add(override)
        require(fields <= typed, f"Gate cites an unknown typed Board setting: {identity}")
        records[identity] = {
            "typed_board_paths": sorted(fields),
            "stored_board_defaults": contract.get("stored_board_defaults", {}),
            "global_defaults": contract.get("global_defaults", {}),
            "entity_override": contract.get("entity_override", contract.get("spec_overrides")),
            "configuration_source": NON_TYPED_CONFIGURATION.get(gate),
            "planning_component": NATIVE_PLANNING.get(gate),
            "existing_evidence": list(dict.fromkeys(row["test_evidence"].split("; "))),
        }
    return sorted(typed), records


def planning_summary(replay):
    standard = replay["planning_policy_decisions"]
    extended = replay["extended_planning_policy_decisions"]
    extended_stages = {
        "initial": extended["initial"],
        **extended["updates"],
        "after_restart": extended["after_restart"],
        "after_restoring_policies": extended["after_restoring_policies"],
        "after_architecture_not_applicable": extended["after_architecture_not_applicable"],
    }
    require(standard["after_restart"] == list(standard["updates"].values())[-1]
            and extended["after_restart"] == list(extended["updates"].values())[-1],
            "Planning decisions changed upon reopening the same Board")
    lookup = {key for key in standard["initial"]["edited"]}
    witnesses = {}
    for component in NATIVE_PLANNING.values():
        if component in lookup:
            stages = {
                "initial": standard["initial"],
                **standard["updates"],
                "after_restart": standard["after_restart"],
                "after_clearing_task_link_override": standard["after_clearing_task_link_override"],
                "after_adding_task_link": standard["after_adding_task_link"],
            }
        else:
            stages = {phase: {edition: record["decisions"] for edition, record in boards.items()}
                      for phase, boards in extended_stages.items()}
        timeline = {}
        for phase, boards in stages.items():
            require(set(boards) == {"edited", "control"}, f"Planning case omitted a Board for {component}")
            decisions = {edition: row[component] for edition, row in boards.items()}
            if phase in ("initial", "after_restart") or not timeline or decisions != next(reversed(timeline.values())):
                timeline[phase] = decisions
        require(any(row["edited"] != row["control"] for row in timeline.values()),
                f"No decision difference observed for {component}")
        witnesses[component] = timeline
    return witnesses


def verify_a16_gate_coverage(root, gates, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    fields, contracts = gate_coverage(gates)
    require(fields == report["typed_paths_after_restart"] and contracts == report["contracts"],
            "A16 coverage differs from the typed Board fields or gate inventory")
    readiness = contracts["gate_contract:cognitive_readiness"]
    require(COGNITIVE in readiness["existing_evidence"]
            and COGNITIVE in entries["gate_contract:cognitive_readiness"]["evidence"],
            "Supplementary readiness rollout is missing from the cognitive gate")
    rollout = json.loads((root / COGNITIVE).read_bytes())
    require(rollout["rest"]["public_board_policy_observed"] == report["legacy_cognitive_policy_write"]
            and not report["legacy_cognitive_policy_write"]["field_in_response"],
            "A16 evidence invents a typed write for the legacy cognitive policy")
    require(set(report["changed_planning_components"]) == set(NATIVE_PLANNING.values())
            and report["public_settings_write_and_restart"] and report["pulse_next_matches_rest"]
            and report["a16_status"] == "PARTIAL",
            "A16 scope or installed decision witness is missing")
    if verify_artifacts:
        verify_file(root, report["wheel"])
        for proof in report["runners"]:
            verify_file(root, proof)
        replay = json.loads(verify_file(root, report["runtime_capture"]).read_bytes())
        require(replay["wheel"] == report["wheel"] and replay["wheel_source_commit"] == report["source_commit"]
                and replay["paths_verified_after_restart"] == fields and replay["pulse_next_matches_rest"]
                and replay["control_board_unchanged"] and replay["partial_edit_preserved_other_fields"]
                and replay["board_settings_patch_and_readback"],
                "A16 installed settings proof did not exercise the declared artifact and isolation")
        require(planning_summary(replay) == report["changed_planning_components"],
                "A16 planning evidence disagrees with the live Board replay")
        junit = ElementTree.parse(verify_file(root, report["frontend"]["junit"])).findall(".//testcase")
        require(len(junit) == report["frontend"]["passed"]
                and all(child.tag not in {"failure", "error", "skipped"} for case in junit for child in case),
                "A16 Board settings frontend evidence is incomplete")
    return {"typed_paths_after_restart": len(fields), "gate_contracts": len(contracts),
            "components_with_paired_policy_effects": len(NATIVE_PLANNING),
            "board_settings_frontend_tests": report["frontend"]["passed"]}
