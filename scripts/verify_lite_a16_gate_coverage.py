"""Reconcile Board settings and installed planning decisions with the gate matrix."""

import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-a16-gate-policy-coverage.json"
COGNITIVE = "inventory/r5-cognitive-readiness-rollout-verification.json"
GATE_PREFIX = "gate_contract:"
SETTING_PREFIX = "board_setting:"
BUG_TEST_THRESHOLD = "bug_test_gate_min_severity"
BUG_TEST_REQUIRED = "require_test_task_for_bug"
BUG_REGRESSION_BLOCKER = "missing_regression_test_task"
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


def verify_bug_threshold(root, report, contracts, *, verify_artifacts):
    contract = contracts["gate_contract:bug_regression"]
    require(set(contract["typed_board_paths"]) == {BUG_TEST_THRESHOLD, BUG_TEST_REQUIRED}
            and report["gate_id"] == "gate_contract:bug_regression",
            "Regression replay must exercise the existing Board gate")
    installed = json.loads((root / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
    tagged = json.loads((root / "inventory/r5-bug-learning-board-restart-verification.json").read_bytes())
    require(report["lite_wheel"] == installed["wheel"]
            and report["lite_source_commit"] == installed["source_commit"]
            and report["tagged_wheels"] == tagged["tagged_wheels"]
            and report["tagged_commits"] == tagged["tagged_commits"]
            and report["original_stores_used"] is False,
            "Regression replay used an unexpected installation or store")

    def decision(severity, threshold, *, blocked):
        return {
            "severity": severity, "threshold": threshold, "gate_enabled": True,
            "preview_code": BUG_REGRESSION_BLOCKER if blocked else None,
            "move_http": 409 if blocked else 200,
            "move_code": BUG_REGRESSION_BLOCKER if blocked else None,
            "stored_status": "not_started" if blocked else "in_progress",
            "rejection_preserved_card": blocked,
        }

    lite_before = {
        "cases": {
            "edited_major": decision("major", "major", blocked=True),
            "edited_critical": decision("critical", "major", blocked=True),
            "control_major": decision("major", "major", blocked=True),
        },
        "patch_fields": [BUG_TEST_THRESHOLD], "unrelated_settings_unchanged": True,
        "enabled_after_patch": True,
    }
    lite_restart = {
        "cases": {
            "edited_major": decision("major", "critical", blocked=False),
            "edited_critical": decision("critical", "critical", blocked=True),
            "control_major": decision("major", "major", blocked=True),
        },
        "rollback_on_fresh_major_bug": decision("major", "major", blocked=True),
        "unrelated_settings_unchanged": True, "enabled_after_restart": True,
    }
    def tagged_execution(row):
        return {**row, "move_http": 200, "move_code": None, "stored_status": "in_progress",
                "rejection_preserved_card": False}

    tagged_before = {**lite_before, "cases": {name: tagged_execution(row) for name, row in lite_before["cases"].items()}}
    tagged_restart = {
        **lite_restart,
        "cases": {name: tagged_execution(row) for name, row in lite_restart["cases"].items()},
        "rollback_on_fresh_major_bug": tagged_execution(lite_restart["rollback_on_fresh_major_bug"]),
        "minor_threshold_control": decision("major", "minor", blocked=True),
    }
    expected = {
        "tagged": {"before": tagged_before, "restart": tagged_restart},
        "lite": {"before": lite_before, "restart": lite_restart},
    }
    captures = report["captures"]
    require(set(captures) == expected.keys() and report["observed"] == expected,
            "Regression policy observations or tagged divergence changed")
    pinned_edition = report["tagged_commits"]["core"]
    service_path = "src/okto_pulse/core/services/main.py"
    baseline_mutation = git("show", f"{pinned_edition}:{service_path}").decode()
    baseline_gate = git("show", f"{pinned_edition}:src/okto_pulse/core/domain/card_transition.py").decode()
    baseline_enum = git("show", f"{pinned_edition}:src/okto_pulse/core/domain/enums.py").decode()
    preview_path = "src/okto_pulse/core/application/use_cases/allowed_transitions.py"
    baseline_preview = git("show", f"{pinned_edition}:{preview_path}").decode()
    lite_mutation = git("show", f"{report['lite_source_commit']}:src/core/services/main.py").decode()
    require(baseline_mutation.count("severity=str(_card_severity)") == 2
            and 'getattr(getattr(card, "severity", None), "value", None)' in baseline_preview
            and "_SEVERITY_ORDER.get(facts.severity, 1)" in baseline_gate
            and "class BugSeverity(str, PyEnum):" in baseline_enum
            and lite_mutation.count('severity=getattr(card, "severity", None) or "minor"') >= 2,
            "The tagged divergence must trace to enum stringification in the mutation")
    if verify_artifacts:
        for item in (*report["runners"], report["lite_wheel"], *report["tagged_wheels"].values()):
            verify_file(root, item)
        enum_witness = json.loads(verify_file(root, report["tagged_enum_witness"]).read_bytes())
        require(enum_witness == {
            severity: {"value": severity, "stringified": f"BugSeverity.{severity.upper()}",
                       "value_applies": True, "stringified_applies": severity == "minor", "native_enum_applies": True}
            for severity in ("minor", "major", "critical")
        }, "Tagged enum-witness does not explain the native preview and move divergence")
        for edition, proof in captures.items():
            artifacts = {"lite": report["lite_wheel"]} if edition == "lite" else report["tagged_wheels"]
            observed = {key: json.loads(verify_file(root, proof[key]).read_bytes())
                        for key in ("before", "restart", "provenance")}
            provenance = observed["provenance"]
            require(all(observed[phase] == capture for phase, capture in expected[edition].items())
                    and provenance["artifacts"] == artifacts
                    and provenance["edition"] == ("lite" if edition == "lite" else "baseline")
                    and provenance["original_stores_used"] is False
                    and provenance["installed_package_members"] > 0,
                    f"Regression capture differs from the installed paired replay in {edition}")
    return {
        "lite_cases": len(lite_before["cases"]) + len(lite_restart["cases"]) + 1,
        "tagged_cases": len(tagged_before["cases"]) + len(tagged_restart["cases"]) + 2,
        "tagged_preview_move_disagreements": sum(row["preview_code"] != row["move_code"]
                                                for row in (*tagged_before["cases"].values(),
                                                            *tagged_restart["cases"].values(),
                                                            tagged_restart["rollback_on_fresh_major_bug"])),
    }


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
    regression_gate_ids = {
        "gate_contract:bug_regression",
        SETTING_PREFIX + BUG_TEST_THRESHOLD,
        SETTING_PREFIX + BUG_TEST_REQUIRED,
    }
    require({identity for identity, row in gates.items() if REPORT in row["test_evidence"].split("; ")}
            == regression_gate_ids
            and all(REPORT in entries[identity]["evidence"] for identity in regression_gate_ids),
            "A16 regression replay is missing from the gate and Board Settings inventory")
    bug_threshold = verify_bug_threshold(root, report["bug_regression_threshold"], contracts,
                                         verify_artifacts=verify_artifacts)
    return {"typed_paths_after_restart": len(fields), "gate_contracts": len(contracts),
            "components_with_paired_policy_effects": len(NATIVE_PLANNING),
            "bug_regression_threshold": bug_threshold,
            "board_settings_frontend_tests": report["frontend"]["passed"]}
