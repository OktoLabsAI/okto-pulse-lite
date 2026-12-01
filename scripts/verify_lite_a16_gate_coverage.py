"""Reconcile Board settings and installed planning decisions with the gate matrix."""

import ast
from collections import Counter
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from lite_baseline_inventory import BASELINES, git, tree_files
from lite_baseline_matrix import (
    CHECKLIST_BOARD_EVIDENCE,
    TEST_CARD_COVERAGE_POLICY_EVIDENCE,
    QUALITY_REST_ROUTES, REQUIREMENT_LINT_ADMISSION_AUTHORITY, REQUIREMENT_LINT_CONTROLS, REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS,
    REQUIREMENT_LINT_RESTART, REQUIREMENT_LINT_WRITE_ROUTE_IDS, REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY,
    SPEC_VALIDATION_CYCLE_ROUTE, read_csv,
)
from lite_operational_gate_inventory import (
    ATTESTOR_POLICY, CARD_EXECUTION_RECEIPT_POLICY, CARD_MISSING_LINK_POLICY, CARD_OVERLAP_POLICY, CARD_TARGET_RECEIPT_POLICY,
    CARD_OBSERVED_STATE_POLICY,
    REFINEMENT_RECEIPT_FIELDS, REFINEMENT_RECEIPT_MODES, REFINEMENT_RECEIPT_POLICY,
    SCENARIO_BOARD_POLICIES, SPEC_DISPOSITION_POLICY, SPEC_MISSING_LINK_POLICY, SourceDeclarations,
)
from lite_sdlc_transition_census import (
    CARD_COGNITIVE_POLICY, REFINEMENT_COGNITIVE_POLICY, SPEC_COGNITIVE_POLICY, SPEC_COMPLETION_COVERAGE,
    SPEC_COMPLETION_METHOD, SPEC_COMPLETION_SOURCE, SPEC_COVERAGE_BOARD_FIELD, SPEC_COVERAGE_OVERRIDE,
    TASK_VALIDATION_SWITCH, spec_completion_diagnostics,
)
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_current_release_delta import PROGRESS_PAGINATION
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-a16-gate-policy-coverage.json"
SPEC_DELIVERY_RESTART = "inventory/r5-spec-delivery-policy-restart.json"
REQUIREMENT_LINT_ADMISSION = "inventory/r5-requirement-lint-rest-admission.json"
REFINEMENT_RECEIPT_ROUTES = {
    "api_routes:community:GET:/api/v1/boards/{board_id}/allowed-transitions",
    "api_routes:community:PATCH:/api/v1/boards/{board_id}",
    "api_routes:community:PATCH:/api/v1/refinements/{refinement_id}",
    "api_routes:community:POST:/api/v1/boards/{board_id}/code-evidence",
    "api_routes:community:POST:/api/v1/boards/{board_id}/code-investigations",
    "api_routes:community:POST:/api/v1/boards/{board_id}/code-investigations/{request_id}/receipts",
    "api_routes:community:POST:/api/v1/refinements/{refinement_id}/move",
}
SPEC_CYCLE_REVIEW = "inventory/r5-spec-validation-cycle-review-projection.json"
COGNITIVE = "inventory/r5-cognitive-readiness-rollout-verification.json"
IMPACT_RESTART = "inventory/r5-impact-evidence-paired-restart.json"
AMBIGUITY = "inventory/r5-public-ambiguity-gate-verification.json"
TASK_VALIDATION = "inventory/r5-task-validation-thresholds-verification.json"
GATE_PREFIX = "gate_contract:"
SETTING_PREFIX = "board_setting:"
BUG_TEST_THRESHOLD = "bug_test_gate_min_severity"
BUG_TEST_REQUIRED = "require_test_task_for_bug"
BUG_REGRESSION_BLOCKER = "missing_regression_test_task"
SCENARIO_SETTING_FIELDS = {"max_scenarios_per_card", "skip_test_evidence_global"}
SCENARIO_POLICY_GATES = {"test_scenario_evidence", "test_card_scenario_limit", "sdlc_test_scenario_progression"}
SCENARIO_POLICY_ROUTES = {
    "api_routes:community:PATCH:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/status",
    "api_routes:community:POST:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/link-task/{card_id}",
}
SPEC_COMPLETION_ROUTES = {
    "api_routes:community:GET:/api/v1/boards/{board_id}/allowed-transitions",
    "api_routes:community:POST:/api/v1/specs/{spec_id}/move",
}
SPEC_DISPOSITION_ROUTES = SPEC_COMPLETION_ROUTES | {
    "api_routes:community:GET:/api/v1/boards/{board_id}/code-traceability-projection",
    "api_routes:community:GET:/api/v1/specs/{subject_id}/validation-cycle",
    "api_routes:community:PATCH:/api/v1/boards/{board_id}",
}
REQUIREMENT_LINT_ROUTES = {
    "api_routes:community:GET:/api/v1/specs/{subject_id}/validation-cycle",
    "api_routes:community:GET:/api/v1/specs/{spec_id}/requirement-lint/preflight",
    "api_routes:community:POST:/api/v1/specs/{spec_id}/requirement-lint",
    "api_routes:community:GET:/api/v1/quality-assessment-receipts/{receipt_id}",
    "api_routes:community:POST:/api/v1/specs/{spec_id}/move",
}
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
    "spec_architecture_classification": "current_spec_edition_architecture_classifications",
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


def verify_policy_lite_install(root, commit, proof):
    source = tree_files(commit)
    prefixes = {
        "src/core/": "core/", "src/pulse_lite/": "pulse_lite/",
        "contracts/migration/": "pulse_lite/resources/mcp-contracts/",
    }
    members = {
        target + path.removeprefix(prefix): record[1]
        for prefix, target in prefixes.items() for path, record in source.items() if path.startswith(prefix)
    }
    blobs = read_blobs(set(members.values()))
    with ZipFile(verify_file(root, proof["wheel"])) as wheel:
        paths = [item.filename for item in wheel.infolist() if not item.is_dir()]
        payload = sorted(path for path in paths if ".dist-info/" not in path)
        require(payload == sorted(members) and len(paths) == len(set(paths)),
                "Board policy Lite wheel membership differs from the pinned source tree")
        aggregate = sha256()
        for path in payload:
            actual = wheel.read(path)
            pinned = blobs[members[path]]
            if not path.startswith("pulse_lite/frontend_dist/") and path != "core/services/mermaid_parser.js":
                actual_lf = actual.replace(b"\r\n", b"\n")
                pinned = pinned.replace(b"\r\n", b"\n")
            else:
                actual_lf = actual
            require(actual_lf == pinned, f"Board policy Lite package differs from pinned source at {path}")
            aggregate.update(f"{path}\0{sha256(actual).hexdigest()}\n".encode())
    installed = read_json(verify_file(root, proof["installed"]))
    require(installed == {
        "name": "okto-pulse-lite", "version": "0.4.3", "wheel_sha256": proof["wheel"]["sha256"],
        "source_member_count": len(payload), "payload_sha256": aggregate.hexdigest(),
        "installed_member_count": len(paths) - 1,
    }, "Board policy Lite installed contents disagree with the package and source evidence")


def verify_policy_packages(root, recorded, fresh):
    verify_policy_lite_install(root, recorded["lite_source_commit"], fresh["lite"])
    tagged_wheels = recorded["tagged_wheels"]
    require(fresh["tagged_wheel_paths"].keys() == tagged_wheels.keys(), "The policy replay needs both tagged packages")
    for label, wheel in tagged_wheels.items():
        verify_file(root, {**wheel, "path": fresh["tagged_wheel_paths"][label]})


def verify_paired_package_archives(root, report, *, lite_key="lite_wheel"):
    packages = {**report["tagged_wheels"], "lite": report[lite_key]}
    paths = report.get("archive_paths")
    if paths is not None:
        require(paths.keys() == packages.keys(), "The replay needs all three installed packages")
    for label, package in packages.items():
        verify_file(root, {**package, "path": package["path"] if paths is None else paths[label]})


def verify_single_package_archive(root, report):
    wheel = report["wheel"]
    verify_file(root, {**wheel, "path": report.get("archive_path", wheel["path"])})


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
        fresh = report.get("qualified_replay")
        if fresh:
            verify_policy_packages(root, report, fresh)
            require(fresh["runs"].keys() == captures.keys(), "Incomplete fresh Bug threshold replay")
            for label, run in fresh["runs"].items():
                verify_file(root, run["log"])
                require(verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"The Bug threshold replay failed for {label}")
            verify_file(root, fresh["runner"])
        else:
            for wheel in (report["lite_wheel"], *report["tagged_wheels"].values()):
                verify_file(root, wheel)
        for item in report["runners"]:
            verify_file(root, item)
        enum_witness = json.loads(verify_file(root, report["tagged_enum_witness"]).read_bytes())
        require(enum_witness == {
            severity: {"value": severity, "stringified": f"BugSeverity.{severity.upper()}",
                       "value_applies": True, "stringified_applies": severity == "minor", "native_enum_applies": True}
            for severity in ("minor", "major", "critical")
        }, "Tagged enum-witness does not explain the native preview and move divergence")
        for edition, proof in captures.items():
            lite_wheel = fresh["lite"]["wheel"] if fresh else report["lite_wheel"]
            artifacts = {"lite": lite_wheel} if edition == "lite" else report["tagged_wheels"]
            if fresh:
                proof = fresh["runs"][edition]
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


def verify_board_settings_runtime(root, report, fields, *, verify_artifacts):
    proof = report["current_installed_runtime"]
    release = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    replay = json.loads(gzip.decompress(verify_file(root, proof["capture"]).read_bytes()))
    runner = "scripts/verify_lite_board_settings_runtime.py"
    require(proof["runner"] == runner
            and proof["runner_blob"] == git("rev-parse", f"HEAD:{runner}").decode().strip()
            and proof["wheel"] == release["lite_wheel"]
            and replay["source_commit"] == release["lite_source_commit"]
            and replay["installed_wheel"]["wheel_sha256"] == proof["wheel"]["sha256"]
            and replay["installed_wheel"]["source_member_count"] > 0
            and replay["installed_wheel"]["installed_member_count"] > replay["installed_wheel"]["source_member_count"],
            "The current Board Settings proof has stale installation or runner provenance")
    require(replay["paths_verified_after_restart"] == fields
            and all(replay[key] is True for key in (
                "pulse_next_matches_rest", "task_link_remediation_accepted", "control_board_unchanged",
                "partial_edit_preserved_other_fields", "board_settings_patch_and_readback",
            ))
            and replay["rejected_flow_health_revision"] == "flow_health_settings_version_conflict"
            and replay["rejected_invalid_values"] == ["impact_evidence_mode", "code_traceability.preflight_freshness_seconds"],
            "The installed Board Settings replay did not exercise persisted values and rejection controls")
    require(planning_summary(replay) == report["changed_planning_components"],
            "Current installed planning decisions differ from the qualified Board policy witness")
    if verify_artifacts:
        verify_file(root, proof["wheel"])


def verify_board_settings_frontend(root, frontend):
    release = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    junit = ElementTree.parse(verify_file(root, frontend["junit"])).findall(".//testcase")
    sources = {f"frontend/{case.attrib['classname']}" for case in junit}
    commit = release["lite_source_commit"]
    require(len(junit) == frontend["passed"] and frontend["source_commit"] == commit
            and sources == frontend["sources"].keys()
            and all(git("rev-parse", f"{commit}:{path}").decode().strip() == blob
                    for path, blob in frontend["sources"].items())
            and verify_file(root, frontend["exit"]).read_text(encoding="utf-8").strip() == "0"
            and all(child.tag not in {"failure", "error", "skipped"} for case in junit for child in case),
            "A16 Board settings frontend evidence is incomplete")
    verify_file(root, frontend["log"])


def checklist_receipt_summary(before, after):
    frozen = before["frozen"]
    modes = {"blocking": (False, "checklist_receipt_required"),
             "advisory": (True, "checklist_advisory"), "off": (True, "checklist_off")}
    require(before["original_stores_used"] is False and frozen.keys() == modes.keys()
            and before["board"] != before["control"], "The Checklist replay used an unexpected Board or store")
    for revision, (mode, (allowed, reason)) in enumerate(modes.items(), start=2):
        state = frozen[mode]
        gate = state["gate"]
        require(state["binding"]["mode"] == mode and state["binding"]["expected_revision"] == revision
                and state["subject"]["board_id"] == before["board"]
                and (gate["mode"], gate["allowed"], gate["reason"]) == (mode, allowed, reason)
                and state["current_receipt"] is None and state["currentness"] is None,
                f"The frozen {mode} Checklist gate differs from its saved policy")
    for label in ("initial", "untouched"):
        binding = before[label]
        require((binding["mode"], binding["expected_revision"]) == ("advisory", 1),
                f"Unexpected {label} Checklist default")
    require(before["persisted"] == frozen["off"]["binding"]
            and before["stale"]["code"] == before["wrong_binding"]["code"] == "checklist_binding_conflict",
            "The archived Checklist replay accepted a stale policy or mutable Board binding")
    receipt = before["receipt"]
    blocking = frozen["blocking"]
    readback = before["readback"]
    gate = readback["gate"]
    spec_id = blocking["subject"]["spec_id"]
    item_ids = before["template_item_ids"]
    require(len(item_ids) == len(set(item_ids)) == len(receipt["results"]) == 10
            and {item["item_id"]: (item["outcome"], item["anchor"]) for item in receipt["results"]} ==
                {key: ("pass", f"spec://{spec_id}/{key}") for key in item_ids}
            and (gate["mode"], gate["allowed"], gate["reason"]) == ("blocking", True, "checklist_satisfied")
            and readback["binding"] == blocking["binding"] and readback["subject"] == blocking["subject"]
            and readback["current_receipt"] == receipt and readback["currentness"] == {"current": True, "stale_reasons": []}
            and receipt["binding_id"] == blocking["binding"]["digest"] and receipt["spec_id"] == spec_id
            and receipt["head_revision"] == 1 and receipt["outcome"] == "pass" and receipt["blocking_satisfied"] is True
            and before["submission"]["result_id"] == receipt["id"] and before["submission"]["status"] == "passed",
            "The native Checklist receipt did not satisfy its frozen Blocking gate")
    fresh = after["fresh"]
    require(after["restored"] == {**frozen, "blocking": readback} and after["receipt"] == receipt
            and fresh["binding"] == before["persisted"] and fresh["gate"] == frozen["off"]["gate"]
            and fresh["current_receipt"] is None and after["sqlite_integrity"] == "ok"
            and after["counts"] == {"checklist_validation_binding_snapshots": 4, "checklist_executions": 1,
                                     "checklist_receipts": 1, "checklist_item_results": 10},
            "Checklist bindings, receipt or item counts changed after restart")
    return {"modes": {mode: {"allowed_without_receipt": allowed, "reason": reason}
                      for mode, (allowed, reason) in modes.items()},
            "receipt_items": item_ids, "reason_with_receipt": gate["reason"],
            "persisted_snapshots": after["counts"]["checklist_validation_binding_snapshots"]}


def verify_paired_checklist_receipt(root, replay):
    installs = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    admission = {"baseline": "approved", "lite": "review"}
    require(replay["source_commit"] == installs["source_commit"]
            and replay["editions"].keys() == replay["runners"].keys() == admission.keys()
            and replay["entry_status_by_edition"] == admission
            and replay["installations"] == {role: edition["artifacts"]["installed.json"]
                                             for role, edition in installs["editions"].items()},
            "The Checklist receipt replay used unexpected installed editions")
    for proof in (*replay["runners"].values(), *replay["installations"].values()):
        verify_file(root, proof)
    for role, files in replay["editions"].items():
        require(verify_file(root, files["terminal"]).read_text().strip() == "0",
                f"The {role} Checklist receipt replay did not finish")
        before, after = (read_json(verify_file(root, files[label])) for label in ("before", "after"))
        require(all(state["subject"]["status"] == admission[role]
                    for state in (*before["frozen"].values(), after["fresh"])),
                f"The {role} Checklist receipt skipped the native admission stage")
        require(checklist_receipt_summary(before, after) == replay["paired_outcome"],
                f"The {role} Checklist receipt observations changed")
    return replay["paired_outcome"]


def verify_required_test_card_coverage(root, gates, entries):
    identity = "gate_contract:test_card_completion"
    evidence = TEST_CARD_COVERAGE_POLICY_EVIDENCE
    require(evidence in gates[identity]["test_evidence"].split("; ") and evidence in entries[identity]["evidence"],
            "The installed positive Test Card replay is missing from the gate inventory")
    replay = read_json(root / evidence)["current_required_coverage"]
    install = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == install["source_commit"], "Unexpected Test Card replay revision")
    artifacts = replay["artifacts"]
    require(verify_file(root, artifacts["exit"]).read_text().strip() == "0", "Test Card replay failed")
    verify_file(root, artifacts["runner"])
    observed_package = read_json(verify_file(root, artifacts["installed"]))
    qualified_package = read_json(verify_file(root, install["editions"]["lite"]["artifacts"]["installed.json"]))
    require(observed_package == qualified_package, "Test Card replay used an unqualified package")
    initial = read_json(verify_file(root, artifacts["initial"]))
    restarted = read_json(verify_file(root, artifacts["restarted"]))
    require(initial["original_stores_used"] is False
            and initial["native_spec_start"] == {"edited": "in_progress", "control": "in_progress"}
            and initial["fixtures"]["edited"]["board_id"] != initial["fixtures"]["control"]["board_id"],
            "The Test Card replay did not start the Specs natively on two disposable Boards")
    for settings in initial["settings"].values():
        require(settings["skip_test_coverage_global"] is settings["skip_test_evidence_global"] is False
                and settings["delivery_evidence_gate"] == "advisory", "The Test Card replay bypassed coverage")
    pending = [*initial["before"]["edited"], *initial["before"]["control"]]
    require(len(pending) == 3 and all(observation["gate"]["enabled"] is True
                                     and observation["gate"]["result"] == "fail"
                                     and observation["scenario"]["status"] == "not_run"
                                     and observation["scenario"]["blocking"] is True
                                     and observation["validation"] == {"completed": 0, "total": 1, "percent": 0}
                                     for observation in pending), "Unrun Test Cards lost their blockers")
    require(initial["control_refusal"] == {"status": 409, "decision": "scope_progress_incomplete",
                                          "status_after": "in_progress"}
            and restarted["control"] == initial["before"]["control"][0]
            and restarted["refusal"] == {"decision": "POLICY_BLOCKED", "reason": "scope_progress_incomplete",
                                         "status_after": "in_progress"},
            "The untouched Test Card lost its completion blocker")
    require(len(initial["passing"]) == 2 and restarted["restored"] == initial["passing"]
            and restarted["sqlite_integrity"] == "ok", "A passing Test Card decision changed after restart")
    results = {}
    for transport, published, observed, card in zip(("rest", "mcp"), initial["publications"], restarted["restored"],
                                                   initial["fixtures"]["edited"]["cards"], strict=True):
        scenario_id = card["scenario_id"]
        require(published["refused_missing_evidence"] == "verification_evidence_authenticated_result_required"
                and published["accepted"]["scenario_id"] == scenario_id
                and published["accepted"]["status"] == "passed"
                and observed["gate"]["result"] == "pass" and observed["gate"]["enabled"] is True
                and observed["gate"]["configuration"]["scenario_results_required"] is True
                and observed["validation"] == {"completed": 1, "total": 1, "percent": 100}
                and observed["scenario"]["id"] == scenario_id and observed["scenario"]["status"] == "passed"
                and observed["scenario"]["blocking"] is False, "A declared result failed to satisfy required coverage")
        outcome = restarted["outcomes"][transport]
        require(outcome["transition"]["decision"] == outcome["transition"]["status_after"] == "done"
                and outcome["after"]["status"] == "done" and outcome["after"]["gate"] == observed["gate"]
                and outcome["after"]["validation"] == observed["validation"], "A covered Test Card failed completion")
        results[scenario_id] = "passed"
    require(len(results) == 2 and restarted["declared_scenario_results"] == results
            and all(row == {"status": "ready", "evidence": None}
                    for scenarios in restarted["authored_scenarios"].values() for row in scenarios.values()),
            "Test Card result storage diverged from the declared result contract")
    return {"passing_cards_after_restart": len(results), "completion_transports": ["rest", "mcp"],
            "untouched_card_remained_blocked": True, "native_spec_start": True}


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
            and report["a16_status"] == "PASS",
            "A16 scope or installed decision witness is missing")
    acceptance, = (row for row in read_csv(root / "inventory/acceptance-cases.csv") if row["id"] == "A16")
    require(acceptance["status"] == report["a16_status"] and REPORT in acceptance["evidence"].split("; "),
            "The A16 acceptance row does not match the qualified evidence")
    verify_board_settings_runtime(root, report, fields, verify_artifacts=verify_artifacts)
    if verify_artifacts:
        verify_board_settings_frontend(root, report["frontend"])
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
    cognitive_closeout = verify_refinement_cognitive_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    spec_closeout = verify_spec_cognitive_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    spec_coverage_closeout = verify_spec_completion_coverage(root, gates, entries, verify_artifacts=verify_artifacts)
    requirement_lint = verify_requirement_lint_restart(root, gates, entries, verify_artifacts=verify_artifacts)
    lint_controls = verify_requirement_lint_controls(root, gates, entries, verify_artifacts=verify_artifacts)
    spec_references = verify_missing_link_policy(
        root, gates, entries, SPEC_MISSING_LINK_POLICY, verify_artifacts=verify_artifacts,
    )
    card_references = verify_missing_link_policy(
        root, gates, entries, CARD_MISSING_LINK_POLICY, verify_artifacts=verify_artifacts,
    )
    attestor_policy = verify_attestor_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    card_receipts = verify_card_target_receipt_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    receipt_expiry = verify_receipt_expiry_after_restart(root, gates, entries)
    observed_state = verify_card_observed_state_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    refinement_receipts = verify_refinement_receipt_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    refinement_attestation = verify_installed_refinement_attestation(root, gates, entries)
    refinement_modes = verify_refinement_receipt_modes(root, gates, entries, verify_artifacts=verify_artifacts)
    spec_disposition = verify_spec_disposition_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    card_overlap = verify_card_overlap_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    execution_receipts = verify_card_execution_receipt_policy(root, gates, entries, verify_artifacts=verify_artifacts)
    card_readiness = verify_card_cognitive_readiness(root, gates, entries, verify_artifacts=verify_artifacts)
    ambiguity = verify_independent_ambiguity(root, gates, entries, verify_artifacts=verify_artifacts)
    templates = verify_task_validation_templates(root, gates, entries, verify_artifacts=verify_artifacts)
    validation_switch = verify_task_validation_switch(root, gates, entries, verify_artifacts=verify_artifacts)
    spec_validation_switch = verify_installed_spec_validation_switch(root, gates, entries)
    numeric_thresholds = verify_independent_task_thresholds(root, gates, entries)
    spec_thresholds = verify_independent_spec_thresholds(root, gates, entries)
    spec_resources = verify_installed_spec_resource_policy(root, gates, entries)
    structural_admission = verify_structural_spec_admission(root, gates, entries)
    scenario_policies = verify_scenario_board_policies(root, gates, entries, verify_artifacts=verify_artifacts)
    impact_evidence = verify_impact_evidence_restart(root, gates, entries)
    checklist_receipt = verify_paired_checklist_receipt(
        root, read_json(root / CHECKLIST_BOARD_EVIDENCE)["paired_receipt_replay"],
    )
    test_card_coverage = verify_required_test_card_coverage(root, gates, entries)
    require(report["spec_delivery_policy"] == SPEC_DELIVERY_RESTART, "Missing the installed Spec delivery replay")
    spec_delivery = verify_spec_delivery_restart(root, gates, verify_artifacts=verify_artifacts)
    gate_fields = {field for gate in contracts.values() for field in gate["typed_board_paths"]}
    effect_index = verify_typed_field_effect_index(root, report, gate_fields)
    architecture_start = verify_architecture_start_after_restart(root, gates, entries)
    without_literal_reference = sorted(
        field for field in gate_fields
        if all("/models/schemas.py:" in reference for reference in
               json.loads(gates[SETTING_PREFIX + field]["service_reference_candidates"]))
    )
    return {"typed_paths_after_restart": len(fields), "gate_contracts": len(contracts),
            "acceptance_status": report["a16_status"],
            "typed_gate_fields": len(gate_fields),
            "gate_effect_index": effect_index,
            "architecture_start_after_restart": architecture_start,
            "gate_fields_without_literal_service_mentions": without_literal_reference,
            "components_with_paired_policy_effects": len(NATIVE_PLANNING),
            "independent_ambiguity_controls": ambiguity,
            "spec_checklist_receipt_restart": checklist_receipt,
            "test_card_required_coverage_restart": test_card_coverage,
            "task_validation_default_templates": templates,
            "task_validation_switch": validation_switch,
            "spec_validation_switch": spec_validation_switch,
            "independent_task_validation_thresholds": numeric_thresholds,
            "independent_spec_validation_thresholds": spec_thresholds,
            "installed_spec_resource_policies": spec_resources,
            "structural_spec_admission": structural_admission,
            "scenario_board_policies": scenario_policies,
            "impact_evidence_restart": impact_evidence,
            "bug_regression_threshold": bug_threshold,
            "refinement_cognitive_closeout": cognitive_closeout,
            "spec_cognitive_closeout": spec_closeout,
            "spec_coverage_closeout": spec_coverage_closeout,
            "spec_delivery_policy_restart": spec_delivery,
            "spec_requirement_lint_editions": requirement_lint,
            "spec_requirement_lint_board_controls": lint_controls,
            "spec_missing_link_closeout": spec_references,
            "card_missing_link_closeout": card_references,
            "code_attestor_admission": attestor_policy,
            "card_target_receipt_policy": card_receipts,
            "receipt_expiry_after_restart": receipt_expiry,
            "card_observed_state_policy": observed_state,
            "refinement_receipt_policy": refinement_receipts,
            "refinement_attestation_after_restart": refinement_attestation,
            "refinement_receipt_modes": refinement_modes,
            "spec_disposition_policy": spec_disposition,
            "card_overlap_policy": card_overlap,
            "card_execution_receipt_policy": execution_receipts,
            "card_cognitive_readiness": card_readiness,
            "board_settings_frontend_tests": report["frontend"]["passed"]}


def verify_spec_delivery_restart(root, gates, *, verify_artifacts):
    report = read_json(root / SPEC_DELIVERY_RESTART)
    release = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    identities = {SETTING_PREFIX + "delivery_evidence_gate", GATE_PREFIX + "delivery_evidence"}
    require(set(report["gate_ids"]) == identities <= gates.keys()
            and report["source_commit"] == release["lite_source_commit"] and report["wheel"] == release["lite_wheel"],
            "Spec delivery replay differs from the Board gate or qualified installation")
    proof = report["capture"]
    capture = read_json(verify_file(root, proof) if verify_artifacts else root / proof["path"])
    package = capture["installed_wheel"]
    require(capture["original_stores_used"] is False and package["wheel_sha256"] == report["wheel"]["sha256"]
            and package["installed_member_count"] > package["source_member_count"] > 0,
            "Spec delivery replay did not verify the installed wheel or used original stores")
    observed = capture["observations"]
    after_restart = observed["after_restart"]
    strict, advisory = after_restart["strict"], after_restart["advisory"]
    edited = observed["after_edit_restart"]
    require(observed["before_restart"] == after_restart and observed["after_policy_edit"] == edited
            and strict["state"] == edited["state"] and strict["policy_revision"] != edited["policy_revision"],
            "Spec delivery policy or policy revision did not survive restart")
    metrics = dict.fromkeys(("implementation", "validation"), {"completed": 0, "total": 1, "percent": 0})
    flags = ("implementation_results_required", "criterion_links_required", "scenario_results_required")
    for row, blocking in ((strict, True), (advisory, False), (edited, False)):
        gate = row["gate"]
        reason = row["edge"]["blocked_reason"]
        require(row["state"]["status"] == "in_progress" and row["metrics"] == metrics
                and gate["id"] == "spec.done.scope_progress" and gate["configuration"] == dict.fromkeys(flags, blocking)
                and gate["enabled"] is blocking and gate["result"] == ("fail" if blocking else "skipped")
                and ((reason or "").startswith("scope_progress_incomplete:") if blocking else reason is None),
                "Spec delivery policy changed the progression facts or returned the wrong decision")
    refusals = observed["refusals"]
    require(refusals["rest"]["status"] == 409 and refusals["rest"]["code"] == "scope_progress_incomplete"
            and {"criterion_unassigned", "scenario_not_run"} <= set(refusals["rest"]["pending"])
            and refusals["mcp"] == {"code": "POLICY_BLOCKED", "reason": "scope_progress_incomplete"}
            and observed["advisory_completion"] == {"state": "done"}
            and observed["edited_completion"] == {"status": 200, "state": "done"},
            "Spec delivery mutations do not agree with the installed previews")
    if verify_artifacts:
        for artifact in (report["runner"], report["wheel"], report["process_logs"][0]):
            verify_file(root, artifact)
        verify_two_restarts(root, report["process_logs"][1:], "Lite Spec delivery")
    return {"board_modes": 2, "native_refusals": 2, "native_completions": 2, "restart_comparisons": 2}


def verify_impact_evidence_restart(root, gates, entries):
    report = read_json(root / IMPACT_RESTART)
    release = read_json(root / CARD_OBSERVED_STATE_POLICY)
    related = {SETTING_PREFIX + "impact_evidence_mode", GATE_PREFIX + "impact_evidence"}
    routes = {
        "api_routes:community:PATCH:/api/v1/boards/{board_id}",
        "api_routes:community:POST:/api/v1/cards/{card_id}/move",
    }
    require(report["tags"] == release["tags"] and report["lite_source_commit"] == release["lite_source_commit"]
            and report["original_stores_used"] is False and set(report["editions"]) == {"baseline", "lite"}
            and related | routes == set(report["coverage_bindings"])
            and all(IMPACT_RESTART in entries[identity]["evidence"] for identity in related | routes)
            and all(IMPACT_RESTART in gates[identity]["test_evidence"].split("; ") for identity in related),
            "Impact evidence replay differs from the release or inventory bindings")
    expected = {"required.missing": 409, "required.invalid": 422, "required.admitted": 200,
                "off.admitted": 200, "advisory.admitted": 200, "restored.missing": 409}
    for edition, observed in report["editions"].items():
        packages = release["tagged_wheels"] if edition == "baseline" else {"lite": release["lite_wheel"]}
        require({name: {key: proof[key] for key in ("path", "sha256")}
                 for name, proof in observed["packages"].items()} == packages, f"Unexpected impact replay wheels in {edition}")
        modes = observed["observed_board_modes"]
        require(observed["restarts"] == 2 and modes["restart.required.read"] == modes["restore.required.read"] == "require"
                and modes["restart.advisory.read"] == "advisory" and modes["restart.control_again.read"] == "off"
                and observed["advisory_audit"] == {"required": 0, "advisory": 1, "restored": 0, "off": 0},
                f"Impact evidence policy persistence differs in {edition}")
        cases = observed["cases"]
        require({name: case["http"] for name, case in cases.items()} == expected
                and all(case["before"] == "in_progress" and (
                    case["after"] == "validation" and case["conclusions"] == 1 if case["http"] == 200
                    else case["after"] == "in_progress" and case["conclusions"] == 0
                    and case["before_sha256"] == case["after_sha256"]) for case in cases.values())
                and cases["required.admitted"]["stored_impact"]["files"][0]["path"] == "src/notes.py"
                and cases["off.admitted"]["stored_impact"] is cases["advisory.admitted"]["stored_impact"] is None,
                f"Native impact evidence decisions or report storage differ in {edition}")
    return {"editions": len(report["editions"]), "cases_per_edition": len(expected)}


def verify_scenario_board_policies(root, gates, entries, *, verify_artifacts):
    report = read_json(root / SCENARIO_BOARD_POLICIES)
    related = {SETTING_PREFIX + field for field in SCENARIO_SETTING_FIELDS} | {
        GATE_PREFIX + name for name in SCENARIO_POLICY_GATES
    }
    require({identity for identity, row in gates.items() if SCENARIO_BOARD_POLICIES in row["test_evidence"].split("; ")}
            == related and {identity for identity, row in entries.items() if SCENARIO_BOARD_POLICIES in row["evidence"]}
            == related | SCENARIO_POLICY_ROUTES, "Scenario replay is missing a gate, Board setting or REST route")
    release = read_json(root / "inventory/r5-task-threshold-labels-verification.json")
    tagged = read_json(root / "inventory/r5-bug-learning-board-restart-verification.json")
    require(report["lite_wheel"] == release["wheel"] and report["lite_source_commit"] == release["source_commit"]
            and report["tagged_wheels"] == tagged["tagged_wheels"] and report["tagged_commits"] == tagged["tagged_commits"]
            and report["original_stores_used"] is False, "Scenario gates used unexpected packages or stores")
    require(not git("diff", "--name-only", report["lite_source_commit"], report["checked_out_commit"], "--",
                    "src", "frontend", "contracts", "pyproject.toml", "uv.lock"),
            "Scenario Board policy replay predates a product change")

    outcomes = report["outcomes"]
    before = outcomes["before_edit"]
    edited = outcomes["after_edit_restart"]
    restored = outcomes["after_restore_restart"]
    strict = {"max_scenarios_per_card": 3, "skip_test_evidence_global": False}
    require(all(phase[board + "_settings"] == strict for phase, board in
                ((edited, "control"), (restored, "control"), (restored, "edited")))
            and edited["edited_settings"] == {"max_scenarios_per_card": 1, "skip_test_evidence_global": True},
            "Scenario settings did not persist and restore independently for each Board")
    ids = ["ts_first", "ts_second"]
    linked = {"http": 200, "card_scenarios": ids, "reciprocal_link": True}
    rejected_link = edited["edited_link"]
    require(edited["existing_links"] == ids and edited["control_link"] == restored["edited_link"] == linked
            and rejected_link["http"] == 409 and rejected_link["spec_and_card_unchanged"] is True
            and rejected_link["detail"]["code"] == "max_scenarios_per_card_exceeded"
            and rejected_link["detail"]["facts"] == {"provided_count": 2, "max_scenarios_per_card": 1},
            "Test Card link limits no longer agree with stored Board policies")
    declared = edited["declared_without_authentication"]
    require(before == edited["control_status"] == restored["edited_status"]
            and before["http"] == 422 and before["detail"].startswith("evidence_required:")
            and before["spec_unchanged"] is True and declared == {
                "http": 422, "detail": "verification_evidence_authenticated_result_required", "spec_unchanged": True,
            }, "The scenario evidence bypass disabled an independent validation or strict control")
    bypass = {"scenario_id": "ts_first", "evidence_provided": False, "evidence_gate_skipped": True,
              "evidence_verification_status": "bypassed"}
    require(edited["edited_status"] == {**bypass, "http": 200, "old_status": "ready", "new_status": "passed"}
            and outcomes["durable_audit"] == {
                "sqlite_quick_check": "ok", "verification_acceptances": 0,
                "activity": {**bypass, "from_status": "ready", "to_status": "passed", "actor_kind": "human"},
            } and restored["statuses_before_new_attempt"] == {
                "ts_first": "passed", "ts_second": "ready", "ts_declared": "ready", "ts_after_restore": "ready",
            }, "Scenario bypass status, persisted audit or verification acceptance changed")
    captures = report["editions"]
    require(captures.keys() == {"tagged", "lite"}, "Scenario Board policy replay is missing an installed edition")
    if verify_artifacts:
        verify_paired_package_archives(root, report)
        for proof in report["runners"]:
            verify_file(root, proof)
        if local_runner := report.get("local_runner"):
            verify_file(root, local_runner)
        archived = report.get("qualified_editions", captures)
        require(archived.keys() == captures.keys(), "Archived scenario replay is missing an installed edition")
        for edition, capture in archived.items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed scenario Board replay did not exit successfully in {edition}")
                verify_file(root, capture["log"])
            require(read_json(verify_file(root, capture["observed"])) == outcomes,
                    f"Scenario Board policy observations differ in the installed {edition} run")
            provenance = read_json(verify_file(root, capture["provenance"]))
            wheels = report["tagged_wheels"].values() if edition == "tagged" else [report["lite_wheel"]]
            require(provenance["installed_members"].keys() == {Path(wheel["path"]).name for wheel in wheels}
                    and all(count > 0 for count in provenance["installed_members"].values())
                    and provenance["original_stores_used"] is False,
                    f"Scenario Board policy provenance differs in the installed {edition} run")
            verify_two_restarts(root, capture["logs"], edition)
    return {"saved_fields": len(SCENARIO_SETTING_FIELDS), "paired_decisions": 8, "restarts_per_edition": 2}


def verify_two_restarts(root, logs, edition):
    processes = set()
    for log in logs:
        content = verify_file(root, log).read_bytes()
        started = set(re.findall(rb"Started server process \[(\d+)\]", content))
        stopped = set(re.findall(rb"Finished server process \[(\d+)\]", content))
        require(len(started) == 1 and started == stopped, f"Missing clean shutdown in the installed {edition} run")
        processes.update(started)
    require(len(logs) == len(processes) == 3, f"Expected three installed {edition} processes")


def installed_lint_evidence(root, report):
    evidence = report.get("qualified_replay", report)
    require(evidence["editions"].keys() == report["editions"].keys(), "An installed Requirement Lint edition is missing")
    for proof in evidence["runners"]:
        verify_file(root, proof)
    wheels = {"lite": [report["lite_wheel"]], "tagged": list(report["tagged_wheels"].values())}
    binaries = {edition: [verify_file(root, proof) for proof in packages] for edition, packages in wheels.items()}
    for edition, artifacts in evidence["editions"].items():
        observed = read_json(verify_file(root, artifacts["observed"]))
        require(observed["original_stores_used"] is False
                and [record["proof"] for record in observed["packages"]] == wheels[edition]
                and all(record["package_members"] > 0 for record in observed["packages"]),
                f"Requirement Lint package verification differs for {edition}")
        if evidence is not report:
            require(observed["edition"] == edition and observed["sqlite_integrity"] == "ok",
                    f"The disposable Requirement Lint store did not pass integrity verification for {edition}")
            prefixes = ("okto_pulse/",) if edition == "tagged" else ("core/", "pulse_lite/")
            for record, wheel in zip(observed["packages"], binaries[edition], strict=True):
                with ZipFile(wheel) as package:
                    require(record["package_members"] == sum(
                        member.filename.startswith(prefixes) and not member.is_dir() for member in package.infolist()
                    ), f"The installed Requirement Lint package members differ for {edition}")
        yield edition, artifacts, observed


def verify_requirement_lint_restart(root, gates, entries, *, verify_artifacts):
    report = read_json(root / REQUIREMENT_LINT_RESTART)
    gate = GATE_PREFIX + "spec_planning_requirement_lint"
    field = "require_spec_validation"
    related = {gate, SETTING_PREFIX + field}
    require(set(report["gate_ids"]) == related
            and {key for key, row in gates.items() if REQUIREMENT_LINT_RESTART in row["test_evidence"].split("; ")} == related
            and {key for key, row in entries.items() if REQUIREMENT_LINT_RESTART in row["evidence"]}
            == related | REQUIREMENT_LINT_ROUTES, "Requirement Lint evidence differs from its Board and route scope")
    contract = json.loads(gates[gate]["baseline_contract"])
    require(contract["board_settings"][field] is True, "Requirement Lint lost the pinned Spec Validation switch")
    product = read_json(root / PROGRESS_PAGINATION)
    tagged = read_json(root / SCENARIO_BOARD_POLICIES)
    require(report["lite_wheel"] == product["wheel"] and report["lite_source_commit"] == product["source_commit"]
            and report["tagged_wheels"] == tagged["tagged_wheels"] and report["tagged_commits"] == tagged["tagged_commits"]
            and report["original_stores_used"] is False, "Requirement Lint replay provenance differs")
    baseline = git("show", f"{tagged['tagged_commits']['core']}:src/okto_pulse/core/services/main.py")
    installed = git("show", f"{product['source_commit']}:src/core/services/main.py")
    original_source = SourceDeclarations(lambda _: baseline.replace(b"from okto_pulse.core.", b"from core."), "core")
    installed_source = SourceDeclarations(lambda _: installed, "core")
    predicate = "SpecService._enforce_spec_requirement_lint_gate"
    require(ast.dump(original_source.declaration("services/main.py", predicate)[1])
            == ast.dump(installed_source.declaration("services/main.py", predicate)[1]),
            "The installed Requirement Lint edition predicate has a source delta")

    missing = ["blocked", "blocking", "failed", ["requirement_lint_required"]]
    accepted = ["ready", "blocking", "accepted", []]
    disabled = ["ready", "off", "off", ["spec_validation_disabled_by_board_policy"]]
    off_reasons = {"tagged": [], "lite": disabled[3]}
    submission_states = {"tagged": "approved", "lite": "review"}
    expected = {
        "missing": (missing, 1), "disabled": (disabled, 1), "findings_accepted": (accepted, 1),
        "current_after_restart": (accepted, 1), "old_edition_missing": (missing, 2), "override_off": (disabled, 2),
        "off_after_restart": (disabled, 2), "restored_requires_current": (missing, 2),
        "new_edition_accepted": (accepted, 2), "control_still_off": (disabled, 1),
    }
    require(report["outcomes"] == {
        name: {"decision": decision, "edition": edition, "receipt_selected": decision == accepted}
        for name, (decision, edition) in expected.items()
    } and report["off_reason_codes"] == off_reasons and report["submission_states"] == submission_states
            and report["editions"].keys() == off_reasons.keys(), "Requirement Lint state or current edition differs")
    if verify_artifacts:
        for edition, evidence, replay in installed_lint_evidence(root, report):
            edition_off = disabled[:3] + [off_reasons[edition]]
            edition_outcomes = {
                name: {**outcome, "decision": edition_off} if outcome["decision"] == disabled else outcome
                for name, outcome in report["outcomes"].items()
            }
            require(replay["outcomes"] == edition_outcomes,
                    f"Installed Requirement Lint replay differs for {edition}")
            raw = read_json(verify_file(root, evidence["http"]))
            first, second = (raw[f"{label}.submit"]["body"]["result_id"] for label in ("first", "second"))
            require(all(raw[f"{label}.before"]["body"]["status"] == submission_states[edition]
                        for label in ("findings_accepted", "new_edition_accepted")),
                    f"Unexpected admission stage for Requirement Lint in {edition}")
            if edition == "tagged":
                review_attempt = raw["review_lint_admission"]
                require(review_attempt["status"] == 409
                        and review_attempt["body"]["detail"]["details"]["reason_code"] == "requirement_lint_subject_not_approved",
                        "Expected the tagged package to require Approved for Requirement Lint")
            for name, (decision, subject_edition) in expected.items():
                before, cycle, after = (raw[f"{name}.{step}"] for step in ("before", "cycle", "after"))
                result, = [row for row in cycle["body"]["planning_readiness"]["components"]
                           if row["key"] == "requirement_lint"]
                ids = [first if subject_edition == 1 else second] if decision == accepted else []
                require(cycle["status"] == 200 and before["body"] == after["body"]
                        and before["body"]["edition"] == subject_edition and result["result_ids"] == ids
                        and [result[key] for key in ("state", "mode", "native_result", "reason_codes")]
                        == edition_outcomes[name]["decision"],
                        f"Requirement Lint read changed subject or selected the wrong receipt: {edition} {name}")
            prior = raw["prior_receipt"]["body"]
            conflict = raw["old_fence"]
            original = raw["edited.initial"]["body"]["settings"]
            require(first != second and prior["receipt"]["id"] == first and prior["receipt"]["score"] == 1
                    and prior["currentness"] == "previous" and prior["stale_reasons"] == ["subject_edition_changed"]
                    and conflict["status"] == 409
                    and conflict["body"]["detail"]["details"]["reason_code"] == "requirement_lint_submission_fence_conflict"
                    and original[field] is True and raw["edited.reloaded"]["body"]["settings"] == {**original, field: False}
                    and raw["restore"]["body"]["settings"] == original
                    and raw["control.reloaded"]["body"]["settings"] == raw["control.initial"]["body"]["settings"],
                    f"Requirement Lint history or Board persistence differs for {edition}")
            verify_two_restarts(root, evidence["process_logs"], edition)
    return {"paired_decisions": len(expected), "restarts_per_edition": 2, "historical_edition_refused": True}


def verify_requirement_lint_rest_admission(root, routes, matrix, entries, *, verify_artifacts):
    report = read_json(root / REQUIREMENT_LINT_ADMISSION)
    authority = dict.fromkeys(REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS, REQUIREMENT_LINT_ADMISSION_AUTHORITY)
    authority.update(dict.fromkeys(REQUIREMENT_LINT_WRITE_ROUTE_IDS,
                                   f"{REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY}/{REQUIREMENT_LINT_ADMISSION_AUTHORITY}"))
    require(report["routes"] == authority
            and {key for key, row in entries.items() if REQUIREMENT_LINT_ADMISSION in row["evidence"]} == authority.keys()
            and all(routes[key]["disposition"] == matrix[key]["disposition"] == "MODIFY"
                    and matrix[key]["authority"] == value for key, value in authority.items()),
            "Requirement Lint admission does not cover all four authorized REST routes")
    wire = read_json(root / "inventory/r5-current-rest-wire-contracts.json")["changed_operations"]
    route_prefix = "api_routes:community:"
    lint_writes = [wire[key.removeprefix(route_prefix)] for key in REQUIREMENT_LINT_WRITE_ROUTE_IDS]
    require(all(key.removeprefix(route_prefix) not in wire for key in REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS)
            and all(row["authority"] == REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY
                    and [item["path"] for item in row["wire"]]
                    == ["/request/requestBody/content/application~1json/schema/properties/assessment/properties/evaluated_rule_count"]
                    for row in lint_writes),
            "Requirement Lint admission was incorrectly reported as a schema change")

    baseline = read_json(root / REQUIREMENT_LINT_RESTART)
    require(report["original_stores_used"] is False and report["editions"].keys() == {"tagged", "lite"}
            and report["lite_wheel"] == baseline["lite_wheel"]
            and report["tagged_wheels"] == baseline["tagged_wheels"],
            "Requirement Lint REST admission used unexpected packages or stores")
    if verify_artifacts:
        for edition, evidence, _ in installed_lint_evidence(root, report):
            http = read_json(verify_file(root, evidence["http"]))
            log = verify_file(root, evidence["server_log"]).read_text(encoding="utf-8", errors="replace")
            subject = http["spec"]["body"]["id"]
            endpoint_prefix = f"/api/v1/specs/{subject}/"
            accesses = re.findall(r'"(GET|POST) ' + re.escape(endpoint_prefix)
                                  + r'(requirement-lint(?:/preflight)?|quality-assessments(?:/preflight\?assessment_kind=requirement_lint)?)'
                                  + r' HTTP/1\.1" (\d+)', log)
            expected_accesses = []
            scenarios = {"draft_preflight": 409, "eligible_preflight": 200, "eligible_submit": 201, "draft_submit": 409}
            if edition == "tagged":
                scenarios.update(review_preflight=409, review_submit=409)
            else:
                scenarios["approved_preflight"] = 200
            for scenario, status in scenarios.items():
                getter = scenario.endswith("_preflight")
                routes_for_case = QUALITY_REST_ROUTES["get_requirement_lint_preflight" if getter else "record_requirement_lint"]
                pair = [http[f"{scenario}.{side}"] for side in ("canonical", "alias")]
                for operation, response in zip(routes_for_case, pair, strict=True):
                    method, template = operation.split(":", 1)
                    suffix = template.split("{spec_id}/", 1)[1]
                    if suffix == "quality-assessments/preflight":
                        suffix += "?assessment_kind=requirement_lint"
                    expected_accesses.append((method, suffix, str(status)))
                    require(response["status"] == status and response["method"] == method,
                            f"Unexpected Requirement Lint response for {edition} {scenario}")
                    if status == 409:
                        require(response["body"]["detail"]["details"]["reason_code"] == "requirement_lint_subject_not_approved",
                                f"Unexpected Requirement Lint lifecycle refusal for {edition} {scenario}")
                first, second = (response["body"] for response in pair)
                if status == 200:
                    require(first == second, f"Requirement Lint aliases changed the preflight in {edition}")
                if status == 201:
                    require(first["idempotent_replay"] is False and second == {**first, "idempotent_replay": True},
                            f"Requirement Lint aliases did not replay the same receipt in {edition}")
            require(sorted(accesses) == sorted(expected_accesses), f"Missing installed HTTP access in {edition}")
            cases = list(http)
            created_at = cases.index("eligible_submit.canonical")
            approved_at = cases.index("approve")
            require(http["review"]["body"]["status"] == "review" and http["approve"]["body"]["status"] == "approved"
                    and http["reopen_draft"]["body"]["status"] == "draft"
                    and cases.index("review") < created_at < cases.index("reopen_draft")
                    and (approved_at < created_at) == (edition == "tagged"),
                    f"Requirement Lint fixtures used unexpected lifecycle states in {edition}")
            if "qualified_replay" in report:
                receipt = http["receipt"]
                require(receipt["status"] == 200 and receipt["body"]["currentness"] == "current"
                        and receipt["body"]["receipt"]["id"] == http["eligible_submit.canonical"]["body"]["result_id"],
                        f"The installed Requirement Lint submission did not return a current receipt for {edition}")
    return {"routes": len(authority), "editions": len(report["editions"]),
            "review_admission_authority": REQUIREMENT_LINT_ADMISSION_AUTHORITY}


def verify_requirement_lint_controls(root, gates, entries, *, verify_artifacts):
    gate_id = GATE_PREFIX + "spec_planning_requirement_lint"
    switch, preference = "require_spec_validation", "lint_languages"
    related = {gate_id, SETTING_PREFIX + switch, SETTING_PREFIX + preference}
    routes = REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS | {SPEC_VALIDATION_CYCLE_ROUTE,
                                                     "api_routes:community:PATCH:/api/v1/boards/{board_id}"}
    report = read_json(root / REQUIREMENT_LINT_CONTROLS)
    parent = read_json(root / REQUIREMENT_LINT_RESTART)
    contract = json.loads(gates[gate_id]["baseline_contract"])
    require(contract["board_settings"] == {switch: True} and report["gate_setting"] == switch
            and report["preference"] == preference,
            "Requirement Lint lists an unrelated policy input")
    require({key for key, row in gates.items() if REQUIREMENT_LINT_CONTROLS in row["test_evidence"].split("; ")} == related
            and {key for key, row in entries.items() if REQUIREMENT_LINT_CONTROLS in row["evidence"]} == related | routes,
            "Requirement Lint control evidence differs from its source and route scope")
    require(report["lite_wheel"] == parent["lite_wheel"] and report["tagged_wheels"] == parent["tagged_wheels"]
            and report["original_stores_used"] is False and report["editions"].keys() == {"tagged", "lite"},
            "Requirement Lint controls used unexpected installed packages or stores")
    if verify_artifacts:
        verify_paired_package_archives(root, report)
        for proof in (*report["runners"], *report.get("local_runners", ())):
            verify_file(root, proof)
        for edition, evidence in report["editions"].items():
            if "terminal" in evidence:
                require(verify_file(root, evidence["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Requirement Lint control process failed in {edition}")
            installed = read_json(verify_file(root, evidence["observed"]))
            expected = report["tagged_wheels"].values() if edition == "tagged" else [report["lite_wheel"]]
            require(installed["original_stores_used"] is False
                    and [item["proof"] for item in installed["packages"]] == list(expected)
                    and all(item["package_members"] > 0 for item in installed["packages"]),
                    f"Requirement Lint control packages differ in {edition}")
            raw = read_json(verify_file(root, evidence["http"]))
            original = raw["initial.settings"]["body"]["settings"]
            configured = {**original, preference: ["pt-BR", "de-DE"]}
            require(original[preference] == [] and original[switch] is True
                    and all(raw[key]["body"]["settings"] == configured for key in (
                        "languages_edit", "after_invalid.settings", "reopened.settings", "restore"))
                    and raw["invalid_language"]["status"] == 422
                    and raw["disable"]["body"]["settings"] == {**configured, switch: False}
                    and raw["initial.spec"]["body"] == raw["restored.spec"]["body"]
                    and raw["control.initial"]["body"]["settings"] == raw["control.reopened"]["body"]["settings"],
                    f"Board preferences or the Spec changed unexpectedly in {edition}")
            initial_preflight = raw["initial.preflight"]["body"]
            gates_by_case = {}
            for phase in ("initial", "edited", "reopened", "disabled", "restored"):
                for alias in ("preflight", "alias"):
                    require(raw[f"{phase}.{alias}"]["status"] == 200
                            and raw[f"{phase}.{alias}"]["body"] == initial_preflight,
                            f"Requirement Lint preflight differences in {edition} {phase}")
                cycle = raw[f"{phase}.cycle"]
                require(cycle["status"] == 200, f"Missing installed planning gate in {edition} {phase}")
                gates_by_case[phase], = [row for row in cycle["body"]["planning_readiness"]["components"]
                                         if row["key"] == "requirement_lint"]
            initial = gates_by_case["initial"]
            off = gates_by_case["disabled"]
            require(initial["state"] == "blocked" and initial["reason_codes"] == ["requirement_lint_required"]
                    and all(gates_by_case[key] == initial for key in ("edited", "reopened", "restored"))
                    and [off[key] for key in ("state", "mode", "native_result")] == ["ready", "off", "off"],
                    f"Requirement Lint responded to a preference instead of the policy in {edition}")
            processes = set()
            for proof in evidence["server_logs"]:
                log = verify_file(root, proof).read_bytes()
                started = set(re.findall(rb"Started server process \[(\d+)\]", log))
                stopped = set(re.findall(rb"Finished server process \[(\d+)\]", log))
                require(len(started) == 1 and started == stopped, f"Missing clean shutdown in {edition}")
                processes.update(started)
            require(len(evidence["server_logs"]) == len(processes) == 2,
                    f"Missing distinct Board policy restart in {edition}")
    return {"paired_editions": 2, "gate_setting": switch, "stored_preference": preference}


def verify_spec_cycle_review(root, routes, matrix, entries, *, verify_artifacts):
    report = read_json(root / SPEC_CYCLE_REVIEW)
    identity = SPEC_VALIDATION_CYCLE_ROUTE
    require(report["route"] == identity and report["authority"] == REQUIREMENT_LINT_ADMISSION_AUTHORITY
            and routes[identity]["disposition"] == matrix[identity]["disposition"] == "MODIFY"
            and matrix[identity]["authority"] == report["authority"]
            and {key for key, row in entries.items() if SPEC_CYCLE_REVIEW in row["evidence"]} == {identity},
            "Spec validation cycle Review projection is missing its M04 route authority")
    wire = read_json(root / "inventory/r5-current-rest-wire-contracts.json")
    operation = identity.removeprefix("api_routes:community:")
    require(wire["retained_operations"][operation] == identity and operation not in wire["changed_operations"],
            "Spec validation cycle Review projection changed the registered OpenAPI contract")

    source = read_json(root / REQUIREMENT_LINT_RESTART)
    captures = {name: edition["http"] for name, edition in source["editions"].items()}
    require(report["evidence"] == REQUIREMENT_LINT_RESTART and report["captures"] == captures
            and report["original_stores_used"] is source["original_stores_used"] is False,
            "Spec validation cycle Review projection does not use the paired installed evidence")
    review_only = {"missing", "disabled", "old_edition_missing", "control_still_off"}
    started = {"findings_accepted", "current_after_restart", "new_edition_accepted"}
    require(set(report["review_cases"]) == review_only
            and set(report["eligible_cases"]) == source["outcomes"].keys() - review_only,
            "Unexpected validation cycle comparison cases")
    planning_actions = ["record_requirement_lint", "complete_curated_checklist"]
    expected = {"tagged": {}, "lite": {}}
    for name, result in source["outcomes"].items():
        state = "in_progress" if name in started else "pending"
        actions = planning_actions[1:] if name in started else planning_actions
        fields = {"subject_status": "review", "edition": result["edition"],
                  "cycle_state": state, "remaining_actions": actions}
        expected["lite"][name] = fields
        expected["tagged"][name] = ({**fields, "cycle_state": "not_started", "remaining_actions": []}
                                    if name in review_only else {**fields, "subject_status": "approved"})
    if verify_artifacts:
        replay = source.get("qualified_replay", source)
        require(replay["editions"].keys() == captures.keys(), "The installed projection is missing an edition")
        for edition, evidence in replay["editions"].items():
            artifact = evidence["http"]
            raw = read_json(verify_file(root, artifact))
            for name, projected in expected[edition].items():
                before, cycle, after = (raw[f"{name}.{step}"] for step in ("before", "cycle", "after"))
                body = cycle["body"]
                require(cycle["status"] == 200 and cycle["method"] == "GET" and body["subject_type"] == "spec"
                        and {field: body[field] for field in projected} == projected
                        and before["body"] == after["body"] and body["subject_id"] == before["body"]["id"]
                        and body["edition"] == before["body"]["edition"]
                        and body["subject_status"] == before["body"]["status"],
                        f"Spec validation cycle read disagrees with the fixture state for {edition} {name}")
    return {"paired_projections": len(source["outcomes"]), "review_cases": len(review_only),
            "authority": REQUIREMENT_LINT_ADMISSION_AUTHORITY}


def verify_spec_completion_coverage(root, gates, entries, *, verify_artifacts):
    report = read_json(root / SPEC_COMPLETION_COVERAGE)
    field = SPEC_COVERAGE_BOARD_FIELD
    gate = GATE_PREFIX + "sdlc_coverage_and_tasks"
    related = {gate, SETTING_PREFIX + field}
    require(set(report["gate_ids"]) == related
            and {key for key, row in gates.items() if SPEC_COMPLETION_COVERAGE in row["test_evidence"].split("; ")} == related
            and {key for key, row in entries.items() if SPEC_COMPLETION_COVERAGE in row["evidence"]}
            == related | SPEC_COMPLETION_ROUTES, "Spec completion coverage lacks its Board, transition or REST links")
    contract = json.loads(gates[gate]["baseline_contract"])
    require(contract["board_controls"][field] is False and contract["spec_overrides"] == [SPEC_COVERAGE_OVERRIDE],
            "Spec completion coverage lost a tagged configuration source")
    schemas = read_json(root / "inventory/baseline-openapi.json")["components"]["schemas"]
    require(all(SPEC_COVERAGE_OVERRIDE in schemas[name]["properties"] for name in ("SpecUpdate", "SpecResponse")),
            "The tagged Spec API does not expose the coverage override")

    release = read_json(root / "inventory/r5-task-threshold-labels-verification.json")
    paired = read_json(root / SCENARIO_BOARD_POLICIES)
    require(report["lite_wheel"] == release["wheel"] and report["lite_source_commit"] == release["source_commit"]
            and report["tagged_wheels"] == paired["tagged_wheels"] and report["tagged_commits"] == paired["tagged_commits"]
            and report["original_stores_used"] is False, "Spec completion coverage used different packages or stores")
    baseline = git("show", f"{report['tagged_commits']['core']}:{SPEC_COMPLETION_SOURCE}")
    current = git("show", f"{release['source_commit']}:src/core/services/main.py")
    tagged_method = SourceDeclarations(lambda _: baseline.replace(b"from okto_pulse.core.", b"from core."), "core")
    installed_method = SourceDeclarations(lambda _: current, "core")
    require(ast.dump(tagged_method.declaration("services/main.py", SPEC_COMPLETION_METHOD)[1])
            == ast.dump(installed_method.declaration("services/main.py", SPEC_COMPLETION_METHOD)[1])
            and report["installed_diagnostics"] == spec_completion_diagnostics(current)[1],
            "The installed native Spec coverage and pending-Task predicates have a source delta")

    outcomes = report["outcomes"]
    reasons = {"edited_before": "coverage_incomplete", "control_override": None, "edited_after_restart": None,
               "edited_pending": "cards_incomplete", "control_after_restart": "coverage_incomplete",
               "edited_restored": "coverage_incomplete"}
    require(outcomes == {case: {"reason": reason, "http": 409 if reason else 200,
                                "status": "in_progress" if reason else "done", "status_history": int(reason is None),
                                "spec_override": case == "control_override", "coverage_facts_preserved": True}
                         for case, reason in reasons.items()}, "Spec coverage or pending-Task outcomes differ")
    require(report["editions"].keys() == {"tagged", "lite"}, "Missing installed Spec coverage edition")
    if verify_artifacts:
        verify_paired_package_archives(root, report)
        for proof in (*report["runners"], *report.get("local_runners", ())):
            verify_file(root, proof)
        for edition, capture in report["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Spec completion coverage process failed in {edition}")
            runtime = read_json(verify_file(root, capture["observed"]))
            packages = report["tagged_wheels"].values() if edition == "tagged" else [report["lite_wheel"]]
            require(runtime["decisions"] == outcomes and runtime["original_stores_used"] is False
                    and [item["proof"] for item in runtime["packages"]] == list(packages)
                    and all(item["package_members"] > 0 for item in runtime["packages"]),
                    f"Spec coverage installation differs for {edition}")
            raw = read_json(verify_file(root, capture["http"]))
            for name, reason in reasons.items():
                before, preview, move, after = (raw[f"{name}.{step}"] for step in ("before", "preview", "move", "after"))
                edge, = [item for item in preview["body"]["allowed_transitions"] if item["to_status"] == "done"]
                require(move["status"] == outcomes[name]["http"] and after["body"]["status"] == outcomes[name]["status"]
                        and before["body"][SPEC_COVERAGE_OVERRIDE] == outcomes[name]["spec_override"],
                        f"Spec completion details differ for {edition} {name}")
                if reason:
                    detail = move["body"]["detail"]
                    require(edge["blocked_reason"].startswith(reason + ":") and before["body"] == after["body"]
                            and detail["code"] == reason and detail["details"]["gate_type"] == "spec_completion"
                            and detail["details"]["blocked_transition"] == "done"
                            and detail["details"]["entity_id"] == before["body"]["id"],
                            f"Spec typed refusal or stored state differs for {edition} {name}")
                else:
                    require(edge["blocked_reason"] is None, f"Spec preview remained blocked for {edition} {name}")
            initial = raw["edited.settings"]["body"]["settings"]
            require(initial[field] is False and raw["edited.reloaded"]["body"]["settings"] == {**initial, field: True}
                    and raw["edited.restored"]["body"]["settings"] == initial
                    and raw["control.reloaded"]["body"]["settings"] == raw["control.settings"]["body"]["settings"]
                    and raw["previous_success"]["body"]["status"] == "done",
                    f"Spec completion coverage settings or prior success did not survive restart for {edition}")
            verify_two_restarts(root, capture["process_logs"], edition)
    return {"paired_decisions": len(reasons), "typed_diagnostics": len(contract["native_diagnostics"]),
            "completed_per_edition": sum(reason is None for reason in reasons.values())}


def verify_card_observed_state_policy(root, gates, entries, *, verify_artifacts):
    report = read_json(root / CARD_OBSERVED_STATE_POLICY)
    tagged = read_json(root / CARD_TARGET_RECEIPT_POLICY)
    release = read_json(root / PROGRESS_PAGINATION)
    require(report["tags"] == tagged["tagged_commits"] and report["tagged_wheels"] == tagged["tagged_wheels"]
            and report["lite_source_commit"] == release["source_commit"] and report["lite_wheel"] == release["wheel"]
            and report["original_stores_used"] is False
            and not git("diff", "--name-only", release["source_commit"], "--",
                        "src", "frontend", "contracts", "pyproject.toml", "uv.lock"),
            "Observed-workspace policy used unexpected packages or stores")
    related = {SETTING_PREFIX + "code_traceability.observed_state_policy", GATE_PREFIX + "code_traceability_card_target"}
    routes = {
        "api_routes:community:GET:/api/v1/boards/{board_id}/allowed-transitions",
        "api_routes:community:PATCH:/api/v1/boards/{board_id}",
        "api_routes:community:POST:/api/v1/cards/{card_id}/move",
    }
    require(set(report["coverage_bindings"]) == related | routes
            and {identity for identity, row in gates.items() if CARD_OBSERVED_STATE_POLICY in row["test_evidence"].split("; ")}
            == related and {identity for identity, row in entries.items() if CARD_OBSERVED_STATE_POLICY in row["evidence"]}
            == related | routes, "Observed-workspace policy evidence links differ")

    def move(policy, refused=False):
        return {"policy": policy, "reason": "code_investigation_unavailable" if refused else None,
                "move_http": 409 if refused else 200, "status": "not_started" if refused else "in_progress",
                "history": 0 if refused else 1}

    permissive = "allow_dirty_attestation"
    strict = "require_committed_attestation"
    require(set(report["editions"]) == {"baseline", "lite"}, "An observed-workspace edition is missing")
    for edition, record in report["editions"].items():
        dirty = {"declared_dirty": True, "reproducibility_claim": "worktree_snapshot"}
        committed = {"declared_dirty": False, "reproducibility_claim": "committed"}
        denial = move(strict, refused=True)
        if edition == "lite":
            denial["mcp_preview_matches"] = True
        outcomes = record["outcomes"]
        require(record["receipt_workspace"] == {"edited": dirty, "control": dirty, "committed": committed}
                and outcomes["strict_after_restart"] == {"edited": denial, "control": move(permissive), "committed": move(strict)}
                and outcomes["after_restoration_and_restart"] == move(permissive)
                and outcomes["final"] == dict.fromkeys(("edited", "control", "committed"),
                                                       {"moves": 1, "resolutions": 1, "receipts": 1})
                and outcomes["receipt_storage_unchanged"] is True and len(record["process_logs"]) == 3,
                f"Observed-workspace restart or restoration differs in {edition}")
        if verify_artifacts:
            raw = read_json(verify_file(root, record["observations"]))
            expected_wheels = report["tagged_wheels"] if edition == "baseline" else {"lite": report["lite_wheel"]}
            wheels = {name: {field: item[field] for field in ("path", "sha256")} for name, item in raw["wheels"].items()}
            require(all(raw[key] == value for key, value in outcomes.items())
                    and raw["original_stores_used"] is False and wheels == expected_wheels
                    and {name: item["members"] for name, item in raw["wheels"].items()} == record["installed_members"]
                    and verify_file(root, record["runner_exit"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"Observed-workspace replay changed for {edition}")
            wire = read_json(verify_file(root, record["wire"]))
            require([wire[f"{phase}.move"]["status"] for phase in
                     ("edited.reopened", "control.reopened", "committed.reopened", "edited.recovered")] == [409, 200, 200, 200],
                    f"Observed-workspace moves changed for {edition}")
            verify_file(root, record["runner_log"])
            verify_two_restarts(root, record["process_logs"], edition)
    if verify_artifacts:
        verify_paired_package_archives(root, report)
        for runner in (*report["runners"], *report.get("local_runners", ())):
            verify_file(root, runner)
    return {"editions": len(report["editions"]), "restarts_per_edition": 2, "starts_per_edition": 3}


def verify_card_overlap_policy(root, gates, entries, *, verify_artifacts):
    report = read_json(root / CARD_OVERLAP_POLICY)
    related = {"gate_contract:code_traceability_card_target", "board_setting:code_traceability.overlap_policy"}
    require({identity for identity, row in gates.items() if CARD_OVERLAP_POLICY in row["test_evidence"].split("; ")}
            == related and all(CARD_OVERLAP_POLICY in entries[identity]["evidence"] for identity in related),
            "Installed overlap policy evidence is missing from its gate or Board setting")
    release = read_json(root / "inventory/r5-task-threshold-labels-verification.json")
    require(report["wheel"] == release["wheel"] and report["wheel_source_commit"] == release["source_commit"],
            "The overlap replay used a different wheel")
    require(not git("diff", "--name-only", report["wheel_source_commit"], report["checked_out_commit"], "--",
                    "src", "frontend", "contracts", "pyproject.toml", "uv.lock"),
            "The installed overlap replay differs from the product source")
    outcome = report["outcome"]
    require(outcome["wheel"]["wheel_sha256"] == report["wheel"]["sha256"]
            and outcome["control_unchanged"] is True and report["original_stores_used"] is False,
            "Overlap replay differs from the wheel or the isolated Board fixture")
    require(outcome["overlap"] == {"target_ids": ["target-1", "target-2"], "severity": "high", "acknowledged": False},
            "The fixture did not preserve the same high unacknowledged overlap")
    require([Path(item["path"]).name for item in report["process_logs"]] == [f"serve-{n}.log" for n in range(1, 6)],
            "The overlap replay is missing a server process")
    decisions = outcome["decisions"]
    require(set(decisions) == {"off", "warn", "peer_active", "peer_paused"}, "Incomplete overlap policy trials")
    base = decisions["off"]["policy"]
    require(base["target_resolution"] == "required_current_receipt", "Overlap test bypassed receipt admission")
    for label, mode, peer in (("off", "off", "in_progress"), ("warn", "warn", "in_progress"),
                              ("peer_active", "block_parallel", "in_progress"), ("peer_paused", "block_parallel", "on_hold")):
        decision = decisions[label]
        blocking = label == "peer_active"
        started = label == "peer_paused"
        reason = decision["rest_blocked_reason"]
        require((isinstance(reason, str) and reason.startswith("implementation_overlap_blocking:"))
                if blocking else reason is None,
                f"Unexpected REST explanation for {label}")
        require(decision == {
            "policy": {**base, "overlap_policy": mode}, "rest_blocked_reason": reason,
            "mcp_gate": "fail" if blocking else "pass",
            "mcp_transition": "refused" if blocking else ("started" if started else None),
            "rest_transition_http": 409 if blocking else None,
            "stored_status": "in_progress" if started else "not_started", "card_unchanged": not started,
            "peer_status": peer,
        }, f"The overlap outcome differed for {label}")
    if verify_artifacts:
        require(read_json(verify_file(root, report["runtime"])) == outcome,
                "Raw installed overlap results differ from the report")
        verify_single_package_archive(root, report)
        for proof in (report["runner"], *report["process_logs"]):
            verify_file(root, proof)
        if "terminal" in report:
            require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    "The installed overlap replay did not exit successfully")
            verify_file(root, report["log"])
    return {"decisions_after_restart": len(decisions), "blocked_writes": 2, "starts_after_peer_pause": 1}


def verify_independent_ambiguity(root, gates, entries, *, verify_artifacts):
    report = read_json(root / AMBIGUITY)["independent_controls_after_restart"]
    release = read_json(root / "inventory/r5-lineage-board-runtime-replay.json")
    require(report["wheel"] == release["wheel"] and report["wheel_source_commit"] == release["source_commit"],
            "Ambiguity replay differs from the qualified release")
    stages = {"ideation": "evaluating", "refinement": "review"}
    switches = {kind: f"require_{kind}_ambiguity_gate" for kind in stages}
    limits = {kind: f"max_{kind}_ambiguity" for kind in stages}
    relative = "services/ambiguity_assessment.py"
    path = f"src/okto_pulse/core/{relative}"
    original = SourceDeclarations(lambda _: git("show", f"{BASELINES['core'][1]}:{path}"), "core")
    product = read_json(root / PROGRESS_PAGINATION)["source_commit"]
    current = SourceDeclarations(lambda _: git("show", f"{product}:src/core/{relative}"), "core")
    symbol = "resolve_ambiguity_gate_configuration"
    resolver = original.declaration(relative, symbol)[1]
    expected_keys = {
        ast.dump(ast.parse(key, mode="eval").body)
        for key in ('f"require_{prefix}_ambiguity_gate"', 'f"max_{prefix}_ambiguity"')
    }
    lookups = {ast.dump(call.args[0]) for call in ast.walk(resolver)
               if isinstance(call, ast.Call) and call.args and ast.unparse(call.func) == "settings.get"}
    require(ast.dump(resolver) == ast.dump(current.declaration(relative, symbol)[1]) and lookups == expected_keys,
            "The tagged dynamic ambiguity controls differ from the current resolver")
    related = {GATE_PREFIX + f"{kind}_ambiguity" for kind in stages}
    related.update(SETTING_PREFIX + field for field in (*switches.values(), *limits.values()))
    require(all(AMBIGUITY in gates[key]["test_evidence"].split("; ")
                and AMBIGUITY in entries[key]["evidence"] for key in related),
            "Ambiguity replay is missing from the Board settings and gate inventory")
    summary = {"boards": 2, "refused_moves": 6, "completed_moves": 4, "restarts": 2}
    require(report["summary"] == summary, "Ambiguity replay summary changed")
    if not verify_artifacts:
        return summary

    capture = read_json(verify_file(root, report["capture"]))
    require(capture["wheel"]["wheel_sha256"] == report["wheel"]["sha256"]
            and capture["wheel"]["installed_member_count"] == report["installed_members_verified"],
            "Ambiguity replay wheel attribution changed")
    verify_single_package_archive(root, report)
    for artifact in (report["runner"], report["log"], *report["server_logs"]):
        verify_file(root, artifact)
    require(len(report["server_logs"]) == 3
            and verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
            "Ambiguity replay did not finish both restarts")
    runs = capture["independent_controls"]
    require(runs.keys() == stages.keys() and len({run["board"] for run in runs.values()}) == 2,
            "Ambiguity policies were not checked on two different Boards")
    for disabled, run in runs.items():
        active, = stages.keys() - {disabled}
        configuration = {switches[disabled]: False, switches[active]: True,
                         limits[disabled]: 3, limits[active]: 3}
        require(run["policy_after_first_restart"] == configuration
                and run["policy_after_second_restart"] == configuration | {limits[active]: 4},
                f"Unexpected persisted Board policies with {disabled} disabled")
        for field, kind, expected, enabled, limit in (
            ("bypassed", disabled, "skipped", False, 3),
            ("blocked", active, "fail", True, 3),
            ("ready", active, "pass", True, 4),
        ):
            gate = run[field][kind]["gate"]
            require(gate["id"] == f"{kind}.done.ambiguity" and gate["result"] == expected
                    and gate["enabled"] is enabled and gate["configuration"]["maximum_score"] == limit,
                    f"Unexpected {kind} gate projection after restart")
        for field, expected_moves in (
            ("initially_refused", stages),
            ("still_refused", {active: stages[active]}),
            ("bypassed_move", {disabled: "done"}),
            ("threshold_move", {active: "done"}),
        ):
            require({kind: move["after"] for kind, move in run[field].items()} == expected_moves
                    and all(move["before"] == stages[kind] for kind, move in run[field].items()),
                    f"Unexpected REST moves with {disabled} disabled: {field}")
    return summary


def verify_task_validation_templates(root, gates, entries, *, verify_artifacts):
    replay = read_json(root / TASK_VALIDATION)["global_default_template_replay"]
    release = read_json(root / "inventory/r5-lineage-board-runtime-replay.json")
    require(replay["wheel"] == release["wheel"] and replay["wheel_source_commit"] == release["source_commit"],
            "Task Validation template replay differs from the qualified release")
    thresholds = ("min_confidence", "min_completeness", "max_drift")
    fields = ("require_task_validation", *thresholds)
    related = {GATE_PREFIX + "task_validation_thresholds", *(SETTING_PREFIX + field for field in fields)}
    require(all(TASK_VALIDATION in gates[key]["test_evidence"].split("; ")
                and TASK_VALIDATION in entries[key]["evidence"] for key in related),
            "Task Validation template replay is missing from the gate or settings inventory")
    summary = {"template_versions": 2, "board_snapshots": 2, "task_policies": 3,
               "completed": 2, "blocked": 1, "restarts": 1}
    require(replay["summary"] == summary, "Unexpected Task Validation template summary")
    if not verify_artifacts:
        return summary

    capture = read_json(verify_file(root, replay["capture"]))
    require(capture["wheel"]["wheel_sha256"] == replay["wheel"]["sha256"]
            and capture["wheel"]["installed_member_count"] == replay["installed_members_verified"],
            "Unexpected installed wheel for the Task Validation template replay")
    verify_single_package_archive(root, replay)
    for artifact in (replay["runner"], replay["log"], *replay["server_logs"]):
        verify_file(root, artifact)
    require(len(replay["server_logs"]) == 2
            and verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
            "Task Validation template replay did not finish after restart")

    first, second = capture["templates"]
    require(first["version"] < second["version"] and capture["history"] == {first["id"]: False, second["id"]: True},
            "The previous and active Global Default versions were not retained")
    first_board, second_board = capture["boards_after_restart"]
    second_override = {"min_completeness": 96}
    for board, template, changed, creation_override in (
        (first_board, first, {"min_confidence": 92}, {}),
        (second_board, second, second_override, second_override),
    ):
        snapshot = board["snapshot"]
        require(board["settings"] == template["settings"] | changed
                and snapshot["template_id"] == template["id"] and snapshot["template_version"] == template["version"]
                and snapshot["override_summary"] == creation_override,
                "Task Validation settings or the immutable template snapshot changed")
    require(first_board["id"] != second_board["id"], "Both template snapshots point to the same Board")

    cards = capture["cards_after_restart"]
    by_origin = {
        "spec_override": (cards["first"]["override"], first_board["settings"], {
            "required": False, "min_confidence": 0, "max_drift": 0,
        }),
        "first_board": (cards["first"]["control"], first_board["settings"], {}),
        "second_board": (cards["second"]["control"], second_board["settings"], {}),
    }
    require(capture["completion"].keys() == by_origin.keys()
            and len({card["card_id"] for card, _, _ in by_origin.values()}) == 3,
            "Task Validation needs three distinct completion observations")
    for origin, (card, board, override) in by_origin.items():
        values = {"required": board["require_task_validation"], **{field: board[field] for field in thresholds}}
        sources = dict.fromkeys(values, "board") | dict.fromkeys(override, "spec")
        values.update(override)
        require(card["policy"] == {**values, "resolved_sources": sources, "resolved_from": sources["required"]},
                f"Unexpected effective Task Validation policy from {origin}")
        completed = capture["completion"][origin]
        expected = {"id": card["card_id"], "status": "done", "blocker": None}
        if origin == "first_board":
            expected.update(status="in_progress", blocker="scope_progress_incomplete", pending=["card_without_scenarios"])
        require(completed == expected, f"Unexpected native Task completion under {origin}")
    return summary


def verify_typed_field_effect_index(root, report, gate_fields):
    index = report["typed_field_effect_index"]
    by_field = [field for group in index["groups"].values() for field in group["fields"]]
    require(set(by_field) == gate_fields and len(by_field) == len(gate_fields)
            and all(group["fields"] for group in index["groups"].values())
            and index["other_configuration"].keys() == NON_TYPED_CONFIGURATION.keys(),
            "The A16 effect index omitted or duplicated a supported field or stored configuration")
    partitions = list(index["groups"].values()) + list(index["other_configuration"].values())
    documents = {}
    for partition in partitions:
        require(partition["proofs"], "An A16 gate setting has no behavioral evidence reference")
        for proof in partition["proofs"]:
            name = proof["report"]
            path = (root / name).resolve()
            require(path.parent == root.resolve() / "inventory" and path.suffix == ".json" and proof["section"],
                    f"Invalid A16 effect evidence path: {name}")
            if name not in documents:
                documents[name] = read_json(path)
            record = documents[name]
            for key in proof["section"]:
                require(isinstance(record, dict) and key in record, f"Missing A16 evidence section {key} in {name}")
                record = record[key]
            require(record, f"Empty A16 behavioral evidence section in {name}")
    pending = sorted(key for key, scope in index["other_configuration"].items() if scope.get("pending"))
    require(bool(pending) == (report["a16_status"] == "PARTIAL"),
            "A16 status does not match the unresolved stored configuration evidence")
    return {"typed_fields_indexed": len(by_field), "stored_configurations_indexed": len(index["other_configuration"]),
            "remaining_stored_configurations": pending}


def verify_architecture_start_after_restart(root, gates, entries):
    path = "inventory/r5-architecture-first-start-gate-verification.json"
    key = GATE_PREFIX + "spec_architecture_classification"
    require(path in gates[key]["test_evidence"].split("; ") and path in entries[key]["evidence"],
            "The first-start restart evidence is missing its native architecture gate link")
    evidence = read_json(root / path)
    replay = evidence["restarted_architecture_classifications"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == evidence["source_commit"] == writer["source_commit"]
            and replay["editions"].keys() == {"tagged", "lite"}, "Unexpected architecture classification installation")
    verify_file(root, replay["runner"])
    for edition, proof in replay["editions"].items():
        installation = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, installation).read_bytes(),
                f"The {edition} architecture classification replay did not finish on the qualified wheel")
        result = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        cases, starts = result["cases"], result["starts"]
        require(result["edition"] == edition and result["original_stores_used"] is False and result["sqlite_integrity"] == "ok"
                and cases.keys() == starts.keys() == {"classified", "pending"}
                and len({case["board"] for case in cases.values()}) == len({case["spec"] for case in cases.values()}) == 2,
                f"The {edition} architecture start cases have unexpected fixtures")
        for label, case in cases.items():
            allowed = label == "classified"
            current = 3 if allowed else 2
            start = starts[label]
            before, after = start["before"], start["after"]
            require(len(set(case["designs"])) == len(set(case["candidates"])) == 3
                    and case["unreviewed"]["state_counts"]["pending"] == 3
                    and case["saved"] == start["classification"]
                    and case["saved"]["state_counts"]["current"] == current
                    and case["saved"]["state_counts"]["pending"] == 3 - current
                    and set(case["pending"]) <= set(case["candidates"]) and len(case["pending"]) == 3 - current
                    and start["cards_unchanged"] is True
                    and before == case["spec_before"] and before["id"] == case["spec"] and before["status"] == "validated"
                    and len(before["functional_requirements"]) == len(before["test_scenarios"]) == 1,
                    f"The {edition} {label} architecture decisions or Spec state changed after restart")
            if allowed:
                require(start["http"] == 200 and start["outcome"] == "started"
                        and after == {**before, "status": "in_progress", "version": before["version"] + 1}
                        and result["stored_starts"][label] == [before["version"]],
                        f"The {edition} classification did not admit the same Spec through native start")
            else:
                refusal = start["outcome"]
                require(start["http"] == 409 and before == after and result["stored_starts"][label] == []
                        and refusal["code"] == "spec_architecture_classification_incomplete"
                        and refusal["details"]["blocking_candidate_count"] == 1
                        and refusal["details"]["blocking_candidate_ids"] == case["pending"],
                        f"The {edition} refused first start did not identify the persisted pending candidate")
    return {"editions": len(replay["editions"]), "starts_per_edition": 1, "refusals_per_edition": 1}


def verify_structural_spec_admission(root, gates, entries):
    evidence = "inventory/r5-board-gate-effect-verification.json"
    policies = {
        "business_coverage": "skip_rules_coverage_global",
        "technical_coverage": "skip_trs_coverage_global",
        "contract_coverage": "skip_contract_coverage_global",
        "integration_coverage": "skip_ir_coverage_global",
        "observability_coverage": "skip_or_coverage_global",
        "task_requirement_links": "skip_task_requirement_link_gate_global",
    }
    linked = {*(SETTING_PREFIX + field for field in policies.values()),
              *(GATE_PREFIX + "spec_planning_" + gate for gate in policies)}
    require(all(evidence in gates[key]["test_evidence"].split("; ") and evidence in entries[key]["evidence"]
                for key in linked), "Native Spec structural admission is missing the Board and gate links")
    replay = read_json(root / evidence)["paired_structural_admission_after_restart"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"},
            "Unexpected Spec structural coverage installation")
    verify_file(root, replay["runner"])
    labels = {*policies, "control"}
    scores = {"confidence": 95, "clarity": 95, "assertiveness": 95, "decidability": 95, "ambiguity": 5}
    for edition, proof in replay["editions"].items():
        install = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, install).read_bytes(),
                f"The {edition} Spec coverage replay did not finish on its qualified wheel")
        result = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        specs, boards = (result["fixtures"][key] for key in ("specs", "boards"))
        settings = result["settings"]
        require(result["edition"] == edition and result["original_stores_used"] is False and result["sqlite_integrity"] == "ok"
                and result["scores"] == scores
                and specs.keys() == boards.keys() == result["initial"].keys() == labels
                and len(set(boards.values())) == len(labels)
                and all(len({case[key] for case in specs.values()}) == len(labels) for key in ("id", "card"))
                and result["restored"].keys() == policies.keys()
                and settings["strict"] == settings["after_first_restart"] and settings["baseline"] == settings["after_second_restart"],
                f"The {edition} coverage fixtures or restart settings do not match")
        tagged = edition == "tagged"
        for label, initial in result["initial"].items():
            spec = specs[label]
            original, strict = (settings[key][label] for key in ("baseline", "strict"))
            require(all(original[field] is True for field in policies.values()) and original["require_spec_validation"] is True
                    and strict == ({**original, policies[label]: False} if label in policies else original)
                    and spec["draft"] == "draft" and spec["review"] == "review" and spec["lint_id"] and spec["decomposition"] is True
                    and spec["approval"] == ("approved" if tagged else None)
                    and spec["status"] == ("approved" if tagged else "review") == initial["before"]["status"]
                    and initial["before"]["id"] == spec["id"],
                    f"The {edition} {label} fixture changed more than its coverage control")
            accepted = result["restored"][label] if label in policies else initial
            if label in policies:
                component = initial["preview"][label]
                detail = initial["reply"]["detail"]
                require(initial["status"] == 409 and initial["task_unchanged"] is True and initial["ledger"] == []
                        and initial["before"] == initial["after"] == accepted["before"]
                        and initial["preview"].keys() == policies.keys()
                        and {key for key, item in initial["preview"].items() if item["state"] == "blocked"} == {label}
                        and component["reason_codes"] == [label + "_required"]
                        and detail["code"] == "spec_validation_gate_not_ready" and detail["message"] == component["message"],
                        f"The {edition} {label} preview and native refusal differ")
            for key, component in accepted["preview"].items():
                expected = ("ready", "blocking", "passed", []) if tagged and key == "task_requirement_links" else (
                    "ready", "off", "off", [] if tagged else ["disabled_by_board_policy"],
                )
                require(tuple(component[key] for key in ("state", "mode", "native_result", "reason_codes")) == expected,
                        f"The {edition} {label} restored coverage preview has an unexpected effect")
            item, = accepted["ledger"]
            response = accepted["reply"]
            require(accepted["preview"].keys() == policies.keys() and accepted["status"] == 201 and accepted["task_unchanged"] is True
                    and accepted["after"]["status"] == response["spec_status"] == "validated"
                    and accepted["after"]["id"] == item["spec_id"] == spec["id"] and item["board_id"] == boards[label]
                    and accepted["after"]["edition"] == item["validation_edition"] == spec["edition"]
                    and item["head_revision"] == 1 and item["validation_id"] == response["validation_id"]
                    and item["outcome"] == response["outcome"] == "success" and response["planning_blockers"] == []
                    and item["threshold_violations"] == [] and {key: item[key] for key in scores} == scores,
                    f"The {edition} {label} configured coverage did not admit the native Spec assessment")
    return {"isolated_fields": len(policies), "refusals_per_edition": len(policies),
            "validations_per_edition": len(labels), "restarts_per_edition": 2}


def verify_installed_resource_policy_result(capture, specimen, board, scores, *, blocked, tagged):
    affected, reason = blocked or (None, None)
    off = {"architecture": "architecture_not_required_by_board_policy",
           "resource_coverage": "resource_task_coverage_disabled_by_board_policy"}
    require(capture["components"].keys() == off.keys(), "Incomplete Spec resource planning result")
    for key, component in capture["components"].items():
        observed = tuple(component[field] for field in ("state", "mode", "native_result", "reason_codes"))
        expected = ("blocked", "blocking", "failed", [reason]) if key == affected else (
            "ready", "off", "off", [] if tagged else [off[key]],
        )
        require(observed == expected, f"Unexpected Spec resource readiness for {key}")
    coverage = capture["coverage"]
    mockup = specimen["mockup_id"]
    allocation_blocked = affected == "resource_coverage"
    require(coverage["enabled"] is allocation_blocked and coverage["allowed"] is not allocation_blocked
            and [(row["resource_type"], row["id"]) for row in coverage["required_resources"]] == [("mockup", mockup)]
            and [(row["resource_id"], row["reason"]) for row in coverage["uncovered_resources"]]
            == ([(mockup, "uncovered")] if allocation_blocked else []),
            "The saved allocation setting changed the mockup obligation")
    before, after, response = (capture[key] for key in ("before", "after", "post"))
    require(before["status"] == specimen["status"] and before["edition"] == specimen["edition"]
            and [mockup] == [row["id"] for row in before["screen_mockups"]], "Unexpected native Spec fixture")
    if blocked:
        detail = response["detail"]
        require(capture["http"] == 409 and detail["error"] == reason
                and detail["details"]["board_id"] == board and detail["details"]["spec_id"] == specimen["id"]
                and before == after and capture["history"] == [],
                "The native Spec resource denial changed a record or returned the wrong gate")
        return
    assessment, = capture["history"]
    require(capture["http"] == 201 and (response["outcome"], response["planning_result"]) == ("success", "ready")
            and response["spec_status"] == after["status"] == "validated"
            and assessment["validation_id"] == response["validation_id"]
            and assessment["spec_id"] == specimen["id"] and assessment["board_id"] == board
            and assessment["head_revision"] == 1 and assessment["validation_edition"] == before["edition"] == after["edition"]
            and not assessment["threshold_violations"] and {key: assessment[key] for key in scores} == scores
            and before["screen_mockups"] == after["screen_mockups"], "The restored Spec resource policy did not admit the same fixture")


def verify_installed_spec_resource_policy(root, gates, entries):
    evidence = "inventory/r5-resource-coverage-board-verification.json"
    architecture = "inventory/r5-spec-planning-resource-status-verification.json"
    fields = ("auto_derive_spec_resources_enabled", "auto_derive_spec_resource_types", "require_spec_resource_task_coverage")
    settings = {SETTING_PREFIX + name for name in fields}
    linked = {key: evidence for key in settings | {GATE_PREFIX + "resource_gate", GATE_PREFIX + "spec_planning_resource_coverage"}}
    linked[GATE_PREFIX + "spec_planning_architecture"] = architecture
    require(all(path in gates[key]["test_evidence"].split("; ") and path in entries[key]["evidence"]
                for key, path in linked.items()), "The installed Spec resource policy lacks its inventory links")
    replay = read_json(root / evidence)["paired_native_resource_policies"]
    require(read_json(root / architecture)["paired_native_resource_policies"] == evidence,
            "The Architecture planning inventory does not link the paired restart evidence")
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"},
            "Unexpected Spec resource policy installation")
    verify_file(root, replay["runner"])
    enabled, types, allocation = fields
    base = {enabled: True, types: ["mockup"], allocation: False}
    changed = {
        "automation": (enabled, True, {**base, enabled: False, types: ["architecture"]},
                       ("architecture", "resource_gate_spec_missing_architecture")),
        "type": (types, ["architecture"], base, ("architecture", "resource_gate_spec_missing_architecture")),
        "allocation": (allocation, True, base, ("resource_coverage", "resource_gate_spec_task_coverage")),
    }
    labels = {*changed, "control"}
    scores = {"confidence": 95, "clarity": 95, "assertiveness": 95, "decidability": 95, "ambiguity": 5}
    for edition, proof in replay["editions"].items():
        archived_install = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, archived_install).read_bytes(),
                f"The {edition} resource replay did not finish on the qualified wheel")
        record = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        boards, specs = (record["fixtures"][name] for name in ("boards", "specs"))
        tagged = edition == "tagged"
        require(record["edition"] == edition and record["original_stores_used"] is False and record["sqlite_integrity"] == "ok"
                and record["scores"] == scores and boards.keys() == specs.keys() == record["initial"].keys() == labels
                and len(set(boards.values())) == len({spec["id"] for spec in specs.values()}) == len(labels)
                and record["after_restoration"].keys() == changed.keys()
                and record["saved"] == record["after_first_restart"] and record["restored"] == record["after_second_restart"]
                and record["control_restored"] == record["initial"]["control"]["history"],
                f"The {edition} resource fixtures or restarted controls changed")
        for label, spec in specs.items():
            require(spec["draft"] == "draft" and spec["review"] == "review" and spec["decomposition"] is True
                    and spec["approval"] == ("approved" if tagged else None)
                    and spec["status"] == ("approved" if tagged else "review") and spec["lint_id"],
                    f"The {edition} {label} resource fixture bypassed native lifecycle admission")
            strict = record["saved"][label]
            original = record["restored"][label]
            change = changed.get(label)
            expected = change[2] if change else base
            require({field: original[field] for field in fields} == expected
                    and original["require_spec_validation"] is True
                    and strict == ({**original, change[0]: change[1]} if change else original),
                    f"The {edition} {label} control changed more than one resource policy")
            initial = record["initial"][label]
            verify_installed_resource_policy_result(initial, spec, boards[label], scores,
                                                    blocked=change[3] if change else None, tagged=tagged)
            if change:
                restored = record["after_restoration"][label]
                require(restored["before"] == initial["after"], "Restoring the resource policy changed the denied fixture")
                verify_installed_resource_policy_result(restored, spec, boards[label], scores, blocked=None, tagged=tagged)
    return {"isolated_board_settings": len(changed), "denied_writes_per_edition": len(changed),
            "validated_specs_per_edition": len(labels), "restarts_per_edition": 2}


def verify_installed_spec_validation_switch(root, gates, entries):
    path = "inventory/r5-native-spec-validation-policy-verification.json"
    field = "require_spec_validation"
    linked = {SETTING_PREFIX + field, GATE_PREFIX + "spec_validation"}
    transition = json.loads(gates[GATE_PREFIX + "sdlc_spec_validation"]["baseline_contract"])
    require(transition["board_controls"] == {field: True}
            and all(path in gates[key]["test_evidence"].split("; ") and path in entries[key]["evidence"] for key in linked),
            "The installed Spec Validation switch lacks the native gate and Board policy inventory")
    replay = read_json(root / path)["paired_native_switch_after_restart"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"},
            "Unexpected Spec Validation switch installation")
    verify_file(root, replay["runner"])
    for edition, proof in replay["editions"].items():
        installed = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, installed).read_bytes(),
                f"The {edition} native Spec switch did not finish on the qualified wheel")
        trial = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        boards, specs = (trial["fixtures"][name] for name in ("boards", "specs"))
        labels = {"direct", "restored", "control"}
        require(trial["edition"] == edition and trial["original_stores_used"] is False and trial["sqlite_integrity"] == "ok"
                and boards.keys() == {"edited", "control"} and specs.keys() == trial["decisions"].keys() == labels
                and len({board["id"] for board in boards.values()}) == len(boards)
                and len({spec["id"] for spec in specs.values()}) == len(specs)
                and trial["old_direct_after_restore"] == [],
                f"The {edition} native Spec switch fixture or preserved history changed")
        restored = {label: item["initial"] for label, item in boards.items()}
        require(trial["saved"] == trial["after_first_restart"] == {
                    **restored, "edited": {**restored["edited"], field: False},
                } and trial["restored"] == trial["after_second_restart"] == restored
                and all(policy[field] is True for policy in restored.values()),
                f"The {edition} Spec switch did not persist only its configured policy")
        tagged = edition == "tagged"
        scores = {"confidence": 95, "clarity": 95, "assertiveness": 95, "decidability": 95, "ambiguity": 5}
        require(trial["scores"] == scores, f"The {edition} assessment scores differ")
        for label, case in trial["decisions"].items():
            spec = specs[label]
            before, after, refusal = (case[key] for key in ("before", "after", "refused"))
            required = label != "direct"
            require(spec["draft"] == "draft" and spec["review"] == "review" and spec["decomposition"] is True
                    and spec["approval"] == ("approved" if tagged else None) and spec["lint_id"]
                    and spec["status"] == ("approved" if tagged else "review") == before["status"]
                    and case["required"] is required and before == case["denied_state"]
                    and before["id"] == after["id"] == spec["id"] and before["edition"] == after["edition"] == spec["edition"]
                    and after["status"] == "validated" and refusal["status"] == 409,
                    f"The {edition} {label} Spec did not preserve native admission and refusal")
            if required:
                assessment, = case["history"]
                board = boards["control" if label == "control" else "edited"]["id"]
                require(refusal["route"] == "direct" and refusal["detail"]["code"] == "spec_validation_gate_required"
                        and case["accepted"] == {"route": "validation", "status": 201}
                        and assessment["board_id"] == board and assessment["spec_id"] == spec["id"]
                        and assessment["head_revision"] == 1 and assessment["validation_edition"] == spec["edition"]
                        and assessment["outcome"] == "success" and assessment["threshold_violations"] == []
                        and {field: assessment[field] for field in scores} == scores,
                        f"The {edition} {label} Spec bypassed the configured native validation")
            else:
                require(refusal["route"] == "validation" and refusal["detail"]["code"] == "spec_validation_gate_not_ready"
                        and refusal["detail"]["details"]["reason"] == "gate_disabled"
                        and case["accepted"] == {"route": "direct", "status": 200} and case["history"] == [],
                        f"The {edition} disabled gate created a synthetic validation")
    return {"editions": len(replay["editions"]), "restarts_per_edition": 2,
            "decisions_per_edition": 3, "direct_promotions_without_assessment_per_edition": 1}


def verify_one_spec_threshold_result(capture, spec, board, scores, bounds, violation, *, head):
    response = capture["response"]
    validation = capture["history"][-1]
    expected_status = spec["status"] if violation else "validated"
    require(len(capture["history"]) == head and validation["head_revision"] == head
            and validation["validation_id"] == response["validation_id"]
            and validation["spec_id"] == spec["id"] and validation["board_id"] == board
            and validation["validation_edition"] == response["validation_edition"] == spec["edition"]
            and validation["is_current"] is True and response["is_current"] is True
            and {field: validation[field] for field in scores} == scores
            and validation["resolved_thresholds"] == bounds
            and validation["threshold_violations"] == ([violation] if violation else [])
            and validation["outcome"] == response["outcome"] == ("failed" if violation else "success")
            and response["planning_result"] == ("blocked" if violation else "ready")
            and response["spec_status"] == expected_status
            and response["planning_blockers"] == (["spec_validation_failed"] if violation else []),
            "The native Spec result did not apply only the saved numeric limit")


def verify_independent_spec_thresholds(root, gates, entries):
    evidence = "inventory/r5-spec-validation-thresholds-verification.json"
    equal = {"min_spec_confidence": 88, "min_spec_clarity": 83, "min_spec_assertiveness": 84,
             "min_spec_decidability": 82, "max_spec_ambiguity": 21}
    stricter = {"min_spec_confidence": (89, "confidence 88 < min 89"),
                "min_spec_clarity": (84, "clarity 83 < min 84"),
                "min_spec_assertiveness": (85, "assertiveness 84 < min 85"),
                "min_spec_decidability": (83, "decidability 82 < min 83"),
                "max_spec_ambiguity": (20, "ambiguity 21 > max 20")}
    scores = {"confidence": 88, "clarity": 83, "assertiveness": 84, "decidability": 82, "ambiguity": 21}
    scope = {GATE_PREFIX + "spec_validation", *(SETTING_PREFIX + field for field in equal)}
    require(all(evidence in gates[key]["test_evidence"].split("; ") and evidence in entries[key]["evidence"]
                for key in scope), "Independent Spec limits are missing the Board and gate inventory links")
    replay = read_json(root / evidence)["independent_numeric_limits_replay"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"},
            "Unexpected Spec threshold installation")
    verify_file(root, replay["runner"])
    labels = {*stricter, "control"}
    for edition, trial in replay["editions"].items():
        installation = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, trial["terminal"]).read_text().strip() == "0"
                and verify_file(root, trial["installed"]).read_bytes() == verify_file(root, installation).read_bytes(),
                f"The {edition} numeric Spec replay did not finish on its qualified wheel")
        record = json.loads(gzip.decompress(verify_file(root, trial["observed"]).read_bytes()))
        boards, specs = (record["fixtures"][name] for name in ("boards", "specs"))
        require(record["edition"] == edition and record["original_stores_used"] is False
                and record["sqlite_integrity"] == "ok" and record["scores"] == scores
                and boards.keys() == specs.keys() == labels
                and len(set(boards.values())) == len({spec["id"] for spec in specs.values()}) == len(labels)
                and record["initial"].keys() == labels and record["after_restoration"].keys() == stricter.keys()
                and record["before_restart"] == record["after_first_restart"]
                and record["restored_policy"] == record["after_second_restart"],
                f"The {edition} numeric Spec replay used unexpected fixtures or restart settings")
        for label in labels:
            spec = specs[label]
            tagged = edition == "tagged"
            require(spec["draft"] == "draft" and spec["review"] == "review" and spec["decomposition"] is True
                    and spec["approval"] == ("approved" if tagged else None)
                    and spec["status"] == ("approved" if tagged else "review") and spec["lint_id"],
                    f"The {edition} {label} Spec skipped native lifecycle admission")
            before = record["after_first_restart"][label]
            bounds = {**equal, label: stricter[label][0]} if label in stricter else equal
            require({key: before[key] for key in equal} == bounds
                    and before["require_spec_validation"] is True
                    and record["after_second_restart"][label] == {**before, **equal},
                    f"The {edition} {label} policy changed more than its numeric threshold")
            initial = record["initial"][label]
            violation = stricter[label][1] if label in stricter else None
            verify_one_spec_threshold_result(initial, spec, boards[label], scores, bounds, violation, head=1)
            require(record["history_after_restart"][label] == initial["history"],
                    f"The {edition} {label} assessment changed after policy restore and restart")
            if label in stricter:
                final = record["after_restoration"][label]
                verify_one_spec_threshold_result(final, spec, boards[label], scores, equal, None, head=2)
                previous, current = final["history"]
                initial_record, = initial["history"]
                expected_previous = {**initial_record, "active": False, "is_current": False,
                                     "lifecycle_state": "previous"}
                require(previous == expected_previous and previous["validation_id"] != current["validation_id"],
                        f"The {edition} {label} validation rewrote the original rejection")
    return {"isolated_limits": len(stricter), "failed_assessments_per_edition": len(stricter),
            "validated_specs_per_edition": len(labels), "restarts_per_edition": 2}


def verify_numeric_task_result(result, card, board, scores, bounds, violation):
    validation = result["validation"]
    expected_card = "rejected" if violation else "done"
    require(validation["card_id"] == card and validation["board_id"] == board
            and {field: validation[field] for field in scores} == scores
            and validation["expected_subject_version"] == result["before_subject_version"]
            and validation["resolved_thresholds"] == {
                **bounds, "required": True, "resolved_from": "board",
                "resolved_sources": dict.fromkeys(("required", *bounds), "board"),
            }
            and validation["threshold_violations"] == ([violation] if violation else [])
            and validation["validation_outcome"] == ("failed" if violation else "success")
            and validation["completion_outcome"] == ("rejected" if violation else "completed")
            and validation["card_status"] == result["persisted_status"] == expected_card
            and validation["completion_gate_failures"] == [] and validation["replayed"] is False,
            "The native Task result did not apply only the saved numeric limits")


def verify_independent_task_thresholds(root, gates, entries):
    equal = {"min_confidence": 88, "min_completeness": 90, "max_drift": 20}
    stricter = {"min_confidence": (89, "confidence 88 < min 89"),
                "min_completeness": (91, "completeness 90 < min 91"),
                "max_drift": (19, "drift 20 > max 19")}
    scores = {"confidence": 88, "estimated_completeness": 90, "estimated_drift": 20}
    scope = {GATE_PREFIX + "task_validation_thresholds", *(SETTING_PREFIX + field for field in equal)}
    require(all(TASK_VALIDATION in gates[key]["test_evidence"].split("; ") and TASK_VALIDATION in entries[key]["evidence"]
                for key in scope), "Independent Task limits are missing their Board and gate inventory links")
    replay = read_json(root / TASK_VALIDATION)["independent_numeric_limits_replay"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"}
            and replay["runners"].keys() == {"board_setup", "replay"}, "Unexpected Task threshold installation")
    for proof in replay["runners"].values():
        verify_file(root, proof)
    labels = {*stricter, "control"}
    for edition, trial in replay["editions"].items():
        installation = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, trial["terminal"]).read_text().strip() == "0"
                and verify_file(root, trial["installed"]).read_bytes() == verify_file(root, installation).read_bytes(),
                f"The {edition} numeric Task replay did not finish on its qualified wheel")
        record = json.loads(gzip.decompress(verify_file(root, trial["observed"]).read_bytes()))
        boards, cards = (record["fixtures"][name] for name in ("boards", "cards"))
        require(record["edition"] == edition and record["original_stores_used"] is False
                and record["fixture_seeded_offline"] and record["sqlite_integrity"] == "ok"
                and record["scores"] == scores and boards.keys() == cards.keys() == labels
                and len(set(boards.values())) == 4 and len({card for cases in cards.values() for card in cases.values()}) == 7
                and record["restored"].keys() == stricter.keys(),
                f"The {edition} numeric Task replay used unexpected sources or fixtures")
        for label in labels:
            before = record["after_first_restart"][label]
            saved = record["saved_options"][label]
            bounds = {**equal, label: stricter[label][0]} if label in stricter else equal
            require({key: before[key] for key in saved} == saved and before["require_task_validation"] is True
                    and {key: before[key] for key in equal} == bounds
                    and record["restored_policy"][label] == record["after_second_restart"][label] == {**before, **equal},
                    f"The {edition} {label} limits changed on restart or modified an unrelated setting")
            initial = record["initial"][label]
            initial_card = cards[label]["initial"]
            violation = stricter[label][1] if label in stricter else None
            verify_numeric_task_result(initial, initial_card, boards[label], scores, bounds, violation)
            require(record["old_history"][label] == {
                "card_id": initial_card, "total": 1, "validations": [initial["validation"]],
            }, f"The {edition} {label} assessment history changed when restoring the threshold")
            if label in stricter:
                verify_numeric_task_result(record["restored"][label], cards[label]["restored"],
                                           boards[label], scores, equal, None)
    return {"isolated_limits": len(stricter), "failing_assessments_per_edition": 3,
            "completed_tasks_per_edition": 4, "restarts_per_edition": 2}


def verify_task_validation_switch(root, gates, entries, *, verify_artifacts):
    report = read_json(root / TASK_VALIDATION_SWITCH)
    related = {SETTING_PREFIX + "require_task_validation", GATE_PREFIX + "sdlc_completion",
               GATE_PREFIX + "task_validation_thresholds"}
    require(set(report["gate_ids"]) == related
            and {identity for identity, row in gates.items() if TASK_VALIDATION_SWITCH in row["test_evidence"].split("; ")}
            == related and all(TASK_VALIDATION_SWITCH in entries[identity]["evidence"] for identity in related),
            "The Task Validation switch replay is missing from its setting or completion gate")
    release = read_json(root / "inventory/r5-task-threshold-labels-verification.json")
    outcome = report["outcome"]
    require(report["wheel"] == release["wheel"] and report["wheel_source_commit"] == release["source_commit"]
            and outcome["wheel"]["wheel_sha256"] == report["wheel"]["sha256"]
            and outcome["original_stores_used"] is False and outcome["server_starts"] == 4
            and report["sqlite_quick_check"] == "ok",
            "The validation switch replay differs from the qualified release or used a different store")
    require(not git("diff", "--name-only", report["wheel_source_commit"], report["checked_out_commit"], "--",
                    "src", "frontend", "contracts", "pyproject.toml", "uv.lock"),
            "The validation switch replay uses different product source")
    fixture = outcome["fixture"]
    subjects = fixture["edited"]["cards"]
    control = fixture["control"]["cards"]["control"]
    require(fixture["edited"]["board"] != fixture["control"]["board"]
            and set(subjects) == {"mcp", "rest", "restore"} and len(set(subjects.values()) | {control}) == 4,
            "The two Board fixtures share a Task identity")
    blocker = "scope_progress_incomplete"
    unknown = {"completed": 0, "total": 0, "percent": "unknown"}
    for phase, card in (("initial", subjects["mcp"]), ("control", control), ("restored", subjects["restore"])):
        decision = outcome[phase]
        reason = decision["rest_blocked_reason"]
        require(isinstance(reason, str) and reason.startswith(f"{blocker}:") and decision == {
            "card": card, "validation_required": True, "status_after": "in_progress", "validation_metrics": unknown,
            "rest_blocked_reason": reason, "rest_mcp_progress_gate_match": True, "gate_result": "fail",
            "missing_scenarios_pending": [True], "rest_move": blocker, "mcp_move": blocker,
            "rejection_preserved_card": True,
        }, f"The same Task Validation gate must refuse both transports under {phase}")
    for transport in ("rest", "mcp"):
        require(outcome["relaxed"][transport] == {
            "card": subjects[transport], "validation_required": False, "status_after": "done",
            "validation_metrics": unknown, "rest_blocked_reason": None, "rest_mcp_progress_gate_match": True,
            "gate_result": "skipped", "missing_scenarios_pending": [],
            "rest_move": "done" if transport == "rest" else None, "mcp_move": "done" if transport == "mcp" else None,
            "rejection_preserved_card": None,
        }, f"The saved disabled policy did not allow {transport} completion")
    require(outcome["persisted_completions"] == {"rest": "done", "mcp": "done"},
            "Reenabling the gate changed a completed Task")
    process_logs = report["process_logs"]
    require(len(process_logs) == len({entry["pid"] for entry in process_logs}) == outcome["server_starts"],
            "The completion replay is missing a distinct server process")
    if verify_artifacts:
        require(read_json(verify_file(root, report["runtime"])) == outcome,
                "Raw installed Task Validation results differ from the report")
        verify_single_package_archive(root, report)
        verify_file(root, report["runner"])
        if "terminal" in report:
            require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    "The installed Task Validation switch replay did not exit successfully")
            for proof in (report["log"], report["local_runner"]):
                verify_file(root, proof)
        for proof in process_logs:
            log = verify_file(root, proof).read_text(encoding="utf-8", errors="replace")
            require(f"Started server process [{proof['pid']}]" in log and "Application shutdown complete." in log,
                    "A Task Validation server process has no recorded start or shutdown")
    return {"server_starts": outcome["server_starts"], "blocked_writes": 6, "completed_tasks": 2}


def verify_card_cognitive_readiness(root, gates, entries, *, verify_artifacts):
    evidence = CARD_COGNITIVE_POLICY
    setting = "skip_cognitive_consolidation"
    readiness = "gate_contract:cognitive_readiness"
    related = {readiness, "gate_contract:sdlc_completion", SETTING_PREFIX + setting}
    replay = read_json(root / evidence)
    require(set(replay["gate_ids"]) == related
            and {identity for identity, row in gates.items() if evidence in row["test_evidence"].split("; ")} == related
            and all(evidence in entries[identity]["evidence"] for identity in related),
            "Card readiness evidence is missing from the completion, readiness or Board setting inventory")
    contract = json.loads(gates[readiness]["baseline_contract"])
    start = read_json(root / CARD_TARGET_RECEIPT_POLICY)
    require(contract["global_defaults"] == {"cognitive_readiness_blocking_enabled": False}
            and contract["stored_board_defaults"] == {"cognitive_readiness_policy": "advisory"}
            and all(replay[key] == start[key] for key in ("wheel", "source_commit", "tagged_wheels", "tagged_commits"))
            and replay["original_stores_used"] is False and set(replay["editions"]) == {"tagged", "lite"},
            "Unexpected Card readiness rollout, release or store")
    passes = ("pending_with_skip", "valid", "ready", "advisory_expired", "rollout_disabled")
    outcomes = {name: {"reason": None, "http": 200, "status": "done", "moves": 2} for name in passes}
    for name, code in (("pending", "cognitive_consolidation_pending"), ("expired", "skip_expired")):
        outcomes[name] = {"reason": code, "http": 409, "status": "in_progress", "moves": 1}
    saved = {"raw_legacy_policy": "blocking", "skip_consolidation": True}
    require(replay["decisions"] == outcomes and replay["before_toggle"] == {**saved, "skip_consolidation": False}
            and replay["after_toggle"] == replay["after_restart"] == saved,
            "Card readiness evidence changed a completion or stored control")
    if verify_artifacts:
        verify_paired_package_archives(root, replay, lite_key="wheel")
        for proof in (*replay["runners"], *replay.get("local_runners", ())):
            verify_file(root, proof)
        for edition, capture in replay["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed replay did not exit successfully in {edition}")
                verify_file(root, capture["log"])
            result = read_json(verify_file(root, capture["result"]))
            packages = list(replay["tagged_wheels"].values()) if edition == "tagged" else [replay["wheel"]]
            require([package["proof"] for package in result["packages"]] == packages
                    and all(package["package_members"] > 0 for package in result["packages"])
                    and result["original_stores_used"] is False and result["ledger_unchanged"] is True
                    and result["decisions"] == outcomes and result["completion_count"] == len(passes)
                    and all(result[key] == replay[key] for key in ("before_toggle", "after_toggle", "after_restart")),
                    f"Card readiness results changed in {edition}")
            raw = read_json(verify_file(root, capture["http"]))
            for label, skip in (("strict.typed_settings", False), ("advisory.typed_settings", True), ("strict.toggle_skip", True)):
                settings = raw[label]["body"]["settings"]
                require(raw[label]["status"] == 200 and settings[setting] is skip and "cognitive_readiness_policy" not in settings,
                        f"Card readiness replay misstates the public policy contract in {edition} {label}")
            for label, decision in outcomes.items():
                before, preview, move, after = (raw[f"{label}.{step}"] for step in ("before", "preview", "move", "after"))
                edge, = [row for row in preview["body"]["allowed_transitions"] if row["to_status"] == "done"]
                code, reason = decision["reason"], edge["blocked_reason"]
                require(before["body"]["status"] == "in_progress" and move["status"] == decision["http"]
                        and after["body"]["status"] == decision["status"], f"Card readiness write changed in {edition} {label}")
                if code:
                    require(reason.startswith(code + ":") and move["body"]["detail"].startswith(code + ":") and after == before,
                            f"Card readiness refusal changed in {edition} {label}")
                else:
                    require(reason is None and move["body"]["status"] == "done", f"Unexpected Card readiness blocker in {edition} {label}")
                if edition == "lite":
                    mcp = raw[f"{label}.mcp"]
                    require(mcp["gate"]["result"] == ("fail" if code else "pass")
                            and (not code or (not mcp["has_completion_action"] and mcp["gate"]["evaluation_reason"] == reason)),
                            f"Card readiness MCP and REST previews disagree in {label}")
    return {"blocked_moves_per_edition": 2, "completed_moves_per_edition": len(passes), "mcp_previews_matched": len(outcomes)}


def verify_card_execution_receipt_policy(root, gates, entries, *, verify_artifacts):
    evidence = CARD_EXECUTION_RECEIPT_POLICY
    denial_text = "Every active target needs a current agent execution receipt."
    related = {"gate_contract:code_traceability_card_execution",
               SETTING_PREFIX + "code_traceability.mode", SETTING_PREFIX + "code_traceability.minimum_trust"}
    replay = read_json(root / evidence)
    require(set(replay["gate_ids"]) == related
            and {identity for identity, row in gates.items() if evidence in row["test_evidence"].split("; ")} == related
            and all(evidence in entries[identity]["evidence"] for identity in related),
            "Card execution evidence must bind the completion gate and both saved policy settings")
    start = read_json(root / CARD_TARGET_RECEIPT_POLICY)
    require(all(replay[key] == start[key] for key in ("wheel", "source_commit", "tagged_wheels", "tagged_commits"))
            and replay["original_stores_used"] is False and set(replay["editions"]) == {"tagged", "lite"},
            "Card execution replay used a different release or store")
    waiting = {"reason": None, "status": "in_progress", "write_status": None}
    completed = {"reason": None, "status": "done", "write_status": 200}
    outcomes = {
        "initial": {"edited": waiting, "control": waiting},
        "missing": {**waiting, "reason": "target_execution_disposition_required", "write_status": 409},
        "control": completed,
        "trust": {**waiting, "reason": "code_investigation_trust_insufficient", "write_status": 409},
        "completion": completed,
    }
    require(replay["native_decisions"] == outcomes, "Unexpected Card execution gate decisions")
    if verify_artifacts:
        verify_paired_package_archives(root, replay, lite_key="wheel")
        for proof in (*replay["runners"], *replay.get("local_runners", ())):
            verify_file(root, proof)
        for edition, capture in replay["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed replay did not exit successfully in {edition}")
                verify_file(root, capture["log"])
            result = read_json(verify_file(root, capture["result"]))
            packages = list(replay["tagged_wheels"].values()) if edition == "tagged" else [replay["wheel"]]
            require([package["proof"] for package in result["packages"]] == packages
                    and all(package["package_members"] > 0 for package in result["packages"])
                    and result["original_stores_used"] is False and all(result[key] == value for key, value in outcomes.items()),
                    f"Card execution result or package provenance changed in {edition}")
            edited, control = (result["ledger"][name] for name in ("edited", "control"))
            execution, = edited["records"]
            require(edited["moves"] == control["moves"] == [["not_started", "in_progress"], ["in_progress", "done"]]
                    and control["records"] == [] and control["execution_events"] == 0
                    and edited["execution_events"] == 1 and len(execution) == 6 and execution[2] == 1
                    and execution[4] == "touched" and all(execution),
                    f"Card execution artifacts and move history changed in {edition}")
            http = read_json(verify_file(root, capture["http"]))
            if edition == "tagged":
                receipt_write = http["edited.execution_tagged_rest"]
                require(receipt_write["status"] == 403
                        and receipt_write["body"]["detail"]["code"] == "code_investigation_actor_kind_required",
                        "Tagged execution receipt transport did not exercise the inherited REST refusal")
            else:
                receipt_write = http["edited.execution_lite_rest"]
                stored = receipt_write["body"]["record"]
                require(receipt_write["status"] == 200 and [stored[field] for field in (
                    "id", "target_id", "target_revision", "result_investigation_receipt_id", "disposition", "submitted_by",
                )] == execution, "The Lite execution receipt differs from the stored record")
            advisory, blocking, restarted, peer, strict, restored = (
                http[name + ".read"]["body"]["settings"]["code_traceability"] for name in (
                    "control.before_restart", "edited.blocking", "edited.restarted", "control.restarted",
                    "edited.corroborated", "edited.restored",
                )
            )
            require(advisory == peer and advisory["mode"] == "advisory" and advisory["minimum_trust"] == "single_attestation"
                    and blocking == restarted == restored == {**advisory, "mode": "blocking"}
                    and strict == {**blocking, "minimum_trust": "corroborated"},
                    f"Card execution policy readback changed in {edition}")
            cases = {f"{name}.initial": outcome for name, outcome in outcomes["initial"].items()}
            cases.update({label: outcomes[name] for label, name in (
                ("edited.missing", "missing"), ("control.advisory", "control"),
                ("edited.untrusted", "trust"), ("edited.qualified", "completion"),
            )})
            for label, decision in cases.items():
                before = http[label + ".before"]
                edge, = [row for row in http[label + ".preview"]["body"]["allowed_transitions"] if row["to_status"] == "done"]
                code = decision["reason"]
                expected_reason = f"{code}: {denial_text}" if code else None
                require(before["body"]["status"] == "in_progress" and edge["blocked_reason"] == expected_reason,
                        f"Card completion preview changed in {edition} {label}")
                if edition == "lite":
                    mcp = http[label + ".mcp"]
                    require(mcp["gate"]["result"] == ("fail" if code else "pass")
                            and (not mcp["has_completion_action"] and mcp["gate"]["evaluation_reason"] == edge["blocked_reason"]
                                 if code else True), f"MCP and REST disagree in {label}")
                if decision["write_status"]:
                    move, after = http[label + ".move"], http[label + ".after"]
                    require(move["status"] == decision["write_status"] and after["body"]["status"] == decision["status"]
                            and (before == after if code else move["body"]["status"] == "done"),
                            f"Card completion write changed in {edition} {label}")
                    if code:
                        detail = move["body"]["detail"]
                        require(detail == denial_text if edition == "tagged" else detail["code"] == code,
                                f"Card completion refusal changed in {edition} {label}")
    return {"previews_per_edition": 6, "blocked_completions_per_edition": 2, "completed_tasks_per_edition": 2,
            "mcp_previews_matched": 6, "execution_records_per_edited_board": 1}


def verify_native_card_target_replay(root, replay, outcomes):
    current = read_json(root / "inventory/r5-current-generated-frontend-review.json")
    require(replay["source_commit"] == current["source_commit"], "Unexpected native Card target revision")
    files = {name: verify_file(root, proof) for name, proof in replay["artifacts"].items()}
    require(files["terminal"].read_text().strip() == "0", "The native Card target replay did not finish")
    result = read_json(files["result"])
    http_bytes = gzip.decompress(files["http"].read_bytes())
    require(sha256(http_bytes).hexdigest() == replay["http_body_sha256"], "The native Card HTTP transcript changed")
    http = json.loads(http_bytes)
    install = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    installed = read_json(verify_file(root, install["editions"]["lite"]["artifacts"]["installed.json"]))
    package, = installed["packages"]
    require(install["source_commit"] == replay["source_commit"] and package["sha256"] == current["wheel"]["sha256"]
            and result["original_stores_used"] is False and result["sqlite_integrity"] == "ok"
            and result["packages"] == [{"proof": current["wheel"], "package_members": package["members"]}]
            and 60 <= result["edited_receipt_age_seconds"] < 1800,
            "The native Card target replay used a different package, store or time window")
    for label, fixture in result["fixtures"].items():
        spec = http[f"{label}.spec"]["body"]
        review = http[f"{label}.review"]
        evaluation = http[f"{label}.evaluation"]
        started = http[f"{label}.spec_start"]
        resolution = http[f"{label}.resolved"]["body"]["resolution"]
        require(spec["status"] == "draft" and review["status"] == started["status"] == 200
                and review["body"]["status"] == "review" and started["body"]["status"] == "in_progress"
                and spec["id"] == review["body"]["id"] == started["body"]["id"]
                and spec["edition"] == review["body"]["edition"] == started["body"]["edition"]
                and evaluation["status"] == 201 and evaluation["body"]["success"]
                and http[f"{label}.card"]["body"]["card"]["spec_id"] == spec["id"]
                and resolution["id"] == fixture["resolution"]
                and resolution["investigation_receipt_id"] == fixture["receipt"],
                f"The {label} subject was not admitted through the native Spec and receipt operations")
    require(set(result["fixtures"]) == {"edited", "control"}
            and result["fixtures"]["edited"]["board"] != result["fixtures"]["control"]["board"],
            "The native Card target replay omitted the unchanged Board")
    settings = "code_traceability"
    before, short, short_restart, strict, strict_restart, restored = (
        http[f"edited.{phase}.read"]["body"]["settings"][settings] for phase in (
            "initial", "short", "restarted", "trust", "strict_restarted", "restored",
        )
    )
    require(before["mode"] == "blocking" and before["target_resolution"] == "required_current_receipt"
            and before["preflight_freshness_seconds"] == 1800 and before["minimum_trust"] == "single_attestation"
            and short_restart == short == {**before, "preflight_freshness_seconds": 60}
            and strict_restart == strict == {**before, "minimum_trust": "corroborated"} and restored == before
            and all(http[f"control.{phase}.read"]["body"]["settings"][settings] == before
                    for phase in ("initial", "restarted", "strict_restarted")),
            "A saved Card target policy changed across restart or affected the control Board")
    observed = {phase: result[phase] for phase in outcomes}
    for blocked in (observed["freshness"]["edited"], observed["trust"]):
        require(blocked.pop("mcp_preview_matches", False), "Public MCP disagrees with the native Card target gate")
    require(observed == outcomes, "Current native Card target policies did not reproduce the paired outcomes")
    for phase, decision in (("edited.expired", outcomes["freshness"]["edited"]),
                            ("edited.corroborated", outcomes["trust"])):
        require(http[f"{phase}.move"]["status"] == 409
                and http[f"{phase}.move"]["body"]["detail"]["code"] == decision["reason"]
                and http[f"{phase}.before"] == http[f"{phase}.after"],
                f"The {phase} refusal changed the Card or its native blocker")
    return {"native_spec_starts": 2, "policy_restarts": 2, "denied_card_starts": 2, "allowed_card_starts": 2}


def verify_receipt_expiry_after_restart(root, gates, entries):
    report_path = "inventory/r5-board-traceability-mode-verification.json"
    field = "preflight_freshness_seconds"
    setting = SETTING_PREFIX + "code_traceability." + field
    schema = json.loads(gates[setting]["baseline_contract"])
    short, long = schema["minimum"], schema["default"]
    require((short, long) == (60, 1800) and report_path in entries[setting]["evidence"]
            and report_path in gates[setting]["test_evidence"].split("; "),
            "Receipt lifetime evidence must use the pinned Board field and limits")
    replay = read_json(root / report_path)["paired_receipt_expiry"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"] and replay["editions"].keys() == {"tagged", "lite"},
            "Unexpected receipt lifetime installation")
    verify_file(root, replay["runner"])
    for edition, proof in replay["editions"].items():
        installed = writer["editions"][edition]["artifacts"]["installed.json"]
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, installed).read_bytes(),
                f"The {edition} native receipt lifetime replay did not finish on the qualified wheel")
        result = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        labels = {"edited", "control"}
        settings = result["settings"]
        initial = settings["initial"]
        edited = initial["edited"]
        required = {**initial, "edited": {**edited, "code_traceability": {**edited["code_traceability"], field: short}}}
        require(settings["saved"] == settings["after_first_restart"] == required
                and initial == settings["restored"] == settings["after_second_restart"]
                and all(board["code_traceability"][field] == long for board in initial.values()),
                f"The {edition} receipt window changed other settings or failed to persist")
        boards, specs = (result["fixtures"][name] for name in ("boards", "specs"))
        originals = result["original_receipts"]
        replacement = result["replacement"]
        require(result["edition"] == edition and result["original_stores_used"] is False
                and result["sqlite_integrity"] == "ok" and boards.keys() == specs.keys() == originals.keys() == labels
                and len(set(boards.values())) == len(set(specs.values())) == len(labels)
                and len({record["id"] for record in (*originals.values(), replacement)}) == 3,
                f"The {edition} receipt lifetime fixtures are inconsistent")
        for label, record in originals.items():
            duration = (datetime.fromisoformat(record["expires_at"]) - datetime.fromisoformat(record["received_at"])).total_seconds()
            require(duration == (short if label == "edited" else long)
                    and record["board_id"] == boards[label] and record["subject_id"] == specs[label]
                    and record["generation"] == 1 and record["acceptance_status"] == "accepted",
                    f"The {edition} {label} receipt did not retain the native expiry and subject")
        predecessor = originals["edited"]
        checked = datetime.fromisoformat(result["expiry_checked_at"])
        require(datetime.fromisoformat(predecessor["expires_at"]) <= checked
                < datetime.fromisoformat(originals["control"]["expires_at"])
                and result["after_setting_restored"] == {"edited": "current", "control": "current"}
                and result["states_after_expiry"] == {"edited": "expired", "control": "current"}
                and result["exact_replay"] == {"replayed": True, "receipt": predecessor, "currentness": "expired"},
                f"The {edition} elapsed window or exact replay did not preserve the expired receipt")
        denied = result["short_evidence_denial"]
        require(denied == {"code": "code_investigation_receipt_expired", "wire": "error" if edition == "tagged" else 409,
                           "before": [], "after": []},
                f"The {edition} restored lifetime allowed expired evidence or changed the ledger")
        received = datetime.fromisoformat(replacement["received_at"])
        expires = datetime.fromisoformat(replacement["expires_at"])
        require(checked <= received and (expires - received).total_seconds() == long
                and replacement["generation"] == 2 and replacement["request_id"] != predecessor["request_id"]
                and replacement["acceptance_status"] == "accepted"
                and all(replacement[key] == predecessor[key] for key in ("board_id", "subject_id", "source_ref")),
                f"The {edition} replacement changed the source or inherited the expired lifetime")
        decisions = result["final_admissions"]
        for label, item in decisions.items():
            receipt = replacement if label == "edited" else originals["control"]
            require(item["receipt"] == receipt["id"] and item["wire"] == ("success" if edition == "tagged" else 201)
                    and result["final_ledger"][label] == [item["evidence"]],
                    f"The {edition} {label} did not admit exactly one submission with a current receipt")
        require(decisions.keys() == result["final_ledger"].keys() == labels
                and result["sqlite_counts"] == {
                    label: {"code_investigation_requests": count, "code_investigation_receipts": count, "code_evidence": 1}
                    for label, count in (("edited", 2), ("control", 1))
                }, f"The {edition} durable ledger contains an unexpected receipt or evidence write")
    return {"editions": len(replay["editions"]), "persisted_lifetimes_seconds": [short, long],
            "expired_writes_refused_per_edition": 1, "current_writes_admitted_per_edition": 2}


def verify_card_target_receipt_policy(root, gates, entries, *, verify_artifacts):
    policy = "code_traceability"
    freshness, trust, resolution = "preflight_freshness_seconds", "minimum_trust", "target_resolution"
    settings = {f"{SETTING_PREFIX}{policy}.{name}" for name in (freshness, trust, resolution)}
    gate_id = "gate_contract:code_traceability_card_target"
    related = settings | {gate_id}
    replay = read_json(root / CARD_TARGET_RECEIPT_POLICY)
    require(set(replay["gate_ids"]) == related
            and {identity for identity, row in gates.items() if CARD_TARGET_RECEIPT_POLICY in row["test_evidence"].split("; ")} == related
            and all(CARD_TARGET_RECEIPT_POLICY in entries[identity]["evidence"] for identity in related),
            "The receipt replay must qualify all three settings and the native Card-start gate")
    contract = json.loads(gates[gate_id]["baseline_contract"])
    require(contract["board_settings"]["code_traceability.preflight_freshness_seconds"] == 1800
            and json.loads(gates[SETTING_PREFIX + policy + "." + freshness]["baseline_contract"])["minimum"] == 60,
            "The witnessed Card receipt limits differ from the pinned Board contract")
    release = read_json(root / "inventory/r5-lineage-wheel-release-qualification.json")
    pinned = read_json(root / SPEC_MISSING_LINK_POLICY)
    require(replay["wheel"] == release["wheel"] and replay["source_commit"] == release["source_commit"]
            and replay["tagged_wheels"] == pinned["tagged_wheels"] and replay["tagged_commits"] == pinned["tagged_commits"]
            and replay["original_stores_used"] is False and set(replay["editions"]) == {"tagged", "lite"},
            "Unexpected Card receipt replay installation or store")
    expired = "code_investigation_receipt_expired"
    insufficient = "code_investigation_trust_insufficient"
    preview = {"reason": None, "move_http": None, "status": "not_started", "history": 0}
    moved = {"reason": None, "move_http": 200, "status": "in_progress", "history": 1}
    expired_move = {**preview, "reason": expired, "move_http": 409}
    insufficient_move = {**preview, "reason": insufficient, "move_http": 409}
    outcomes = {"initial": {"edited": preview, "control": preview},
                "freshness": {"edited": expired_move, "control": moved},
                "trust": insufficient_move, "resolution": moved,
                "state": {name: {"moves": 1, "resolutions": 1, "receipts": 1} for name in ("edited", "control")}}
    require(replay["native_decisions"] == outcomes, "Missing the stored freshness, trust or resolution decisions")
    if verify_artifacts:
        verify_paired_package_archives(root, replay, lite_key="wheel")
        for proof in (*replay["runners"], *replay.get("local_runners", ())):
            verify_file(root, proof)
        for edition, capture in replay["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed Card receipt policy process failed in {edition}")
                verify_file(root, capture["log"])
            result = read_json(verify_file(root, capture["result"]))
            packages = list(replay["tagged_wheels"].values()) if edition == "tagged" else [replay["wheel"]]
            require([item["proof"] for item in result["packages"]] == packages
                    and all(item["package_members"] > 0 for item in result["packages"])
                    and result["original_stores_used"] is False and 60 <= result["edited_receipt_age_seconds"] < 1800,
                    f"The receipt replay used a different package, time window or store in {edition}")
            current = {phase: result[phase] for phase in outcomes}
            if edition == "lite":
                for case in (current["freshness"]["edited"], current["trust"]):
                    require(case.pop("mcp_preview_matches", False), "The public MCP gate did not match native REST")
            require(current == outcomes, f"The recorded Card start decisions differ in {edition}")
            http = read_json(verify_file(root, capture["http"]))
            edited, control, short, restarted, control_restarted, strict, invalid, required = (
                http[f"{name}.read"]["body"]["settings"][policy] for name in (
                    "edited.initial", "control.initial", "edited.short", "edited.restarted", "control.restarted",
                    "edited.trust", "edited.invalid", "edited.required",
                )
            )
            require(edited == control == control_restarted
                    and edited[freshness] == 1800 and edited[resolution] == "required_current_receipt"
                    and edited[trust] == "single_attestation"
                    and short == restarted == {**edited, freshness: 60}
                    and strict == invalid == {**edited, trust: "corroborated"}
                    and required == {**edited, resolution: "required", freshness: 60}
                    and http["edited.invalid.patch"]["status"] == 422,
                    f"The persisted Board controls or invalid rollback differ in {edition}")
            for board in ("edited", "control"):
                initial = http[f"{board}.initial.preview"]["body"]["allowed_transitions"]
                edge, = [row for row in initial if row["to_status"] == "in_progress"]
                require(edge["blocked_reason"] is None
                        and http[f"{board}.initial.before"]["body"]["status"] == "not_started",
                        f"The initial policy did not permit Card start in {edition} {board}")
            for name, decision in (("edited.expired", expired_move), ("control.current", moved),
                                   ("edited.corroborated", insufficient_move), ("edited.required_move", moved)):
                before, preview_http, write, after = (http[f"{name}.{phase}"] for phase in ("before", "preview", "move", "after"))
                edge, = [row for row in preview_http["body"]["allowed_transitions"] if row["to_status"] == "in_progress"]
                require(write["status"] == decision["move_http"] and before["body"]["status"] == "not_started"
                        and after["body"]["status"] == decision["status"], f"Unexpected Card status in {edition} {name}")
                if code := decision["reason"]:
                    detail = write["body"]["detail"]
                    correct = (detail == "The target resolution receipt is not current and compatible." if edition == "tagged"
                               else detail["code"] == code)
                    require(edge["blocked_reason"].startswith(code + ":") and before == after and correct,
                            f"The recorded receipt refusal differs in {edition} {name}")
                else:
                    require(edge["blocked_reason"] is None and write["body"]["status"] == "in_progress",
                            f"The eligible Card did not advance in {edition} {name}")
    native = verify_native_card_target_replay(root, replay["current_native_spec_start_replay"], outcomes)
    return {"paired_previews_per_edition": 6, "denied_starts_per_edition": 2, "allowed_starts_per_edition": 2,
            "mcp_preview_matches": 2, "invalid_board_edit_status": 422, "native_spec_and_policy_restarts": native}


def verify_installed_refinement_attestation(root, gates, entries):
    report_path = "inventory/r5-board-traceability-mode-verification.json"
    field = "evidence_attestation"
    setting_id = SETTING_PREFIX + "code_traceability." + field
    gate_id = GATE_PREFIX + "code_traceability_refinement_evidence"
    schema = json.loads(gates[setting_id]["baseline_contract"])
    modes = {"none", "preferred", "required"}
    require(set(schema["enum"]) == modes and schema["default"] == "preferred"
            and all(report_path in gates[key]["test_evidence"].split("; ") and report_path in entries[key]["evidence"]
                    for key in (setting_id, gate_id)),
            "Refinement attestation restart evidence must use the original gate and modes")
    replay = read_json(root / report_path)["paired_refinement_attestation_after_restart"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["source_commit"] == writer["source_commit"]
            and replay["editions"].keys() == {"tagged", "lite"}, "Unexpected Refinement attestation installation")
    for edition, proof in replay["editions"].items():
        installation = writer["editions"][edition]["artifacts"]["installed.json"]
        verify_file(root, proof["runner"])
        require(verify_file(root, proof["terminal"]).read_text().strip() == "0"
                and verify_file(root, proof["installed"]).read_bytes() == verify_file(root, installation).read_bytes(),
                f"The {edition} Refinement attestation replay did not finish on the qualified wheel")
        run = json.loads(gzip.decompress(verify_file(root, proof["observed"]).read_bytes()))
        labels = {*modes, "cited"}
        fixtures, results = run["fixtures"], run["results"]
        require(run["edition"] == edition and run["original_stores_used"] is False
                and run["sqlite_integrity"] == "ok" and fixtures.keys() == results.keys() == labels
                and len({case["refinement"] for case in fixtures.values()}) == len(fixtures)
                and len({fixtures[mode]["board"] for mode in modes}) == len(modes)
                and fixtures["required"]["board"] == fixtures["cited"]["board"]
                and fixtures["required"]["idea"] == fixtures["cited"]["idea"],
                f"The {edition} Refinement attestation fixtures do not isolate the saved policy")
        settings = run["settings"]
        initial = settings["pre_edit"]
        expected = {
            label: {**values, "code_traceability": {**values["code_traceability"], field: label}}
            for label, values in initial.items()
        }
        require(initial.keys() == modes
                and all(values["code_traceability"]["mode"] == "blocking"
                        and values["code_traceability"][field] == "preferred" for values in initial.values())
                and settings["saved"] == settings["after_first_restart"] == expected
                and settings["restored"] == settings["after_second_restart"] == {**expected, "required": initial["required"]},
                f"The {edition} Board settings changed beyond the attestation field")
        tagged = edition == "tagged"
        blocked = results["required"]
        restored = run["restored_result"]
        require(blocked["status"] == (400 if tagged else 409) and blocked["state_preserved"]
                and blocked["snapshots"] == [] and blocked["before"] == restored["before"]
                and blocked["preview"].startswith("code_evidence_attestation_required:"),
                f"The {edition} required policy did not refuse the uncited Refinement")
        refusal = blocked["refusal"]
        if tagged:
            require(refusal == "A current, materially compatible Code Evidence mapping is required.",
                    "Unexpected tagged attestation refusal")
        else:
            require(refusal["code"] == "code_evidence_attestation_required"
                    and refusal["details"]["refinement_id"] == fixtures["required"]["refinement"],
                    "The Lite attestation refusal lacks the native subject or reason")
        completions = {**results, "required": restored}
        require(len({observed["snapshot"]["id"] for observed in completions.values()}) == len(completions),
                f"The {edition} attestation replay did not create distinct snapshots")
        for label, observed in completions.items():
            fixture = fixtures[label]
            before, snapshot = (observed[key] for key in ("before", "snapshot"))
            require(before["id"] == fixture["refinement"] and before["status"] == "review"
                    and before["version"] == fixture["review_version"]
                    and observed["target"] == ("approved" if tagged else "done")
                    and observed["preview"] is None and observed["status"] == 200 and observed["final_status"] == "done",
                    f"The {edition} {label} Refinement did not complete on its native path")
            citation = fixture["cited"]
            if label == "cited":
                require("evidence:" + citation["id"] in before["analysis"]
                        and snapshot["evidence"] == [citation["id"]] and snapshot["receipts"] == [citation["receipt"]],
                        f"The {edition} required attestation snapshot lost the cited source receipt")
            else:
                require(citation is None and snapshot["evidence"] == snapshot["receipts"] == [],
                        f"The {edition} {label} Refinement fabricated an attestation")
    return {"editions": len(replay["editions"]), "modes": len(modes), "completions_per_edition": 4,
            "refusals_per_edition": 1, "restarts_per_edition": 2}


def verify_refinement_receipt_policy(root, gates, entries, *, verify_artifacts):
    report = read_json(root / REFINEMENT_RECEIPT_POLICY)
    gate_id = GATE_PREFIX + "code_traceability_refinement_evidence"
    related = {gate_id, *(SETTING_PREFIX + "code_traceability." + field for field in REFINEMENT_RECEIPT_FIELDS)}
    require({key for key, row in gates.items() if REFINEMENT_RECEIPT_POLICY in row["test_evidence"].split("; ")} == related
            and {key for key, row in entries.items() if REFINEMENT_RECEIPT_POLICY in row["evidence"]}
            == related | REFINEMENT_RECEIPT_ROUTES,
            "Refinement receipt replay is missing its Board policy or native route links")
    release = read_json(root / PROGRESS_PAGINATION)
    require(report["wheel"] == release["wheel"] and report["source_commit"] == release["source_commit"]
            and report["original_stores_used"] is False,
            "Refinement receipt replay used a different wheel or store")
    path = "services/code_traceability_gate.py"
    tagged = git("show", f"{BASELINES['core'][1]}:src/okto_pulse/core/{path}")
    installed = git("show", f"{release['source_commit']}:src/core/{path}")
    original_source = SourceDeclarations(lambda _: tagged.replace(b"okto_pulse.core.", b"core."), "core")
    installed_source = SourceDeclarations(lambda _: installed, "core")
    for method in ("_receipt_policy_status", "_refinement_evidence_blockers"):
        symbol = f"CodeTraceabilityGateEvaluator.{method}"
        require(ast.dump(original_source.declaration(path, symbol)[1])
                == ast.dump(installed_source.declaration(path, symbol)[1]),
                f"Refinement receipt predicate differs from the tagged Core: {symbol}")
    expected = {
        "freshness": ("preflight_freshness_seconds", 60, "code_investigation_receipt_expired"),
        "trust": ("minimum_trust", "corroborated", "code_investigation_trust_insufficient"),
        "workspace": ("observed_state_policy", "require_committed_attestation", "code_investigation_unavailable"),
    }
    require(report["blockers"] == {name: result[2] for name, result in expected.items()},
            "Refinement receipt replay omits an independent policy effect")
    if verify_artifacts:
        verify_single_package_archive(root, report)
        verify_file(root, report["runner"])
        if "local_runner" in report:
            verify_file(root, report["local_runner"])
        verify_file(root, report["log"])
        require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "Refinement receipt replay did not finish")
        verify_two_restarts(root, report["server_logs"], "Refinement receipt")
        capture = read_json(verify_file(root, report["observed"]))
        require(capture["original_stores_used"] is False and capture["wheel"] == report["wheel"]
                and capture["control_board_unchanged"] and capture["trials"].keys() == expected.keys(),
                "Refinement receipt replay omitted an installed Board case")
        for name, (field, strict_value, blocker) in expected.items():
            case = capture["trials"][name]
            relaxed = case["relaxed"]
            receipt, evidence = case["receipt"], case["evidence"]
            require(case["strict"] == {**relaxed, field: strict_value}
                    and relaxed["mode"] == "blocking" and relaxed["evidence_attestation"] == "required"
                    and evidence["investigation_receipt_id"] == receipt["id"]
                    and receipt["trust_level"] == "single_attestation"
                    and receipt["workspace_state"]["declared_dirty"] is True
                    and receipt["workspace_state"]["reproducibility_claim"] == "worktree_snapshot",
                    f"Refinement fixture or isolated Board policy differs for {name}")
            minimum_age = strict_value if name == "freshness" else 0
            require(minimum_age < case["receipt_age_seconds"] < relaxed["preflight_freshness_seconds"],
                    f"Refinement receipt age falls outside the tested policy window for {name}")
            state = case["initial"]["before"]
            require(state["status"] == "review" and f"evidence:{evidence['id']}" in state["analysis"],
                    f"Refinement receipt was not cited at the tested stage for {name}")
            for phase, policy, result in (("initial", relaxed, "pass"),
                                          ("blocked", case["strict"], "fail"), ("restored", relaxed, "pass")):
                observation = case[phase]
                require(observation["policy"] == policy and observation["before"] == observation["after"] == state
                        and observation["mcp_gate"]["result"] == result,
                        f"Refinement receipt decisions differ for {name} {phase}")
                if result == "pass":
                    require(observation["rest_preview"]["blocked_reason"] is None,
                            f"REST still blocked the relaxed Refinement policy for {name}")
            denied = case["blocked"]
            reason = denied["rest_preview"]["blocked_reason"]
            require(reason.startswith(blocker + ":") and denied["mcp_gate"]["evaluation_reason"] == reason
                    and denied["rest_http"] == 409 and denied["rest_error"]["code"] == blocker
                    and denied["mcp_error"]["details"]["reason"] == blocker
                    and case["completed"]["status"] == "done" and case["completed"]["analysis"] == state["analysis"],
                    f"Refinement receipt refusal or completion differs for {name}")
    return {"independent_controls": len(expected), "restarts": 2, "recovered_completions": len(expected)}


def verify_refinement_receipt_modes(root, gates, entries, *, verify_artifacts):
    report = read_json(root / REFINEMENT_RECEIPT_MODES)
    gate_id = GATE_PREFIX + "code_traceability_refinement_evidence"
    controls = {"mode", "receipt_content"}
    related = {gate_id, *(SETTING_PREFIX + "code_traceability." + field for field in controls)}
    require({key for key, row in gates.items() if REFINEMENT_RECEIPT_MODES in row["test_evidence"].split("; ")} == {gate_id}
            and {key for key, row in entries.items() if REFINEMENT_RECEIPT_MODES in row["evidence"]}
            == related | REFINEMENT_RECEIPT_ROUTES,
            "Refinement receipt mode evidence is missing its gate, settings or route links")
    parent = read_json(root / REFINEMENT_RECEIPT_POLICY)
    require(report["wheel"] == parent["wheel"] and report["source_commit"] == parent["source_commit"]
            and report["original_stores_used"] is False,
            "Refinement receipt modes used a different wheel or store")
    schemas = read_json(root / "inventory/baseline-openapi.json")["components"]["schemas"]
    require(schemas["CodeTraceabilityEnforcement"]["enum"] == ["advisory", "blocking"],
            "The tagged Board schema differs from the tested Code Traceability modes")
    legacy_path = "inventory/r5-board-traceability-mode-verification.json"
    legacy = read_json(root / legacy_path)["refinement_evidence_attestation_after_restart"]
    verified = controls | set(REFINEMENT_RECEIPT_FIELDS) | {"evidence_attestation"}
    contract = json.loads(gates[gate_id]["baseline_contract"])
    require(set(contract["board_settings"]) == {f"code_traceability.{key}" for key in verified}
            and legacy_path in gates[gate_id]["test_evidence"].split("; ")
            and legacy["observed"]["required"]["rest_move_status"] == 409
            and legacy["observed"]["preferred"]["rest_move_status"] == 200,
            "Refinement gate fields differ from the receipt and attestation policy evidence")
    current = report["source_commit"]
    for path, symbol in (
        ("services/code_investigation.py", "effective_required_capabilities_for_subject"),
        ("services/code_traceability_gate.py", "CodeTraceabilityGateEvaluator._blocker"),
    ):
        tagged = git("show", f"{BASELINES['core'][1]}:src/okto_pulse/core/{path}")
        installed = git("show", f"{current}:src/core/{path}")
        original = SourceDeclarations(lambda _: tagged.replace(b"okto_pulse.core.", b"core."), "core")
        active = SourceDeclarations(lambda _: installed, "core")
        require(ast.dump(original.declaration(path, symbol)[1]) == ast.dump(active.declaration(path, symbol)[1]),
                f"Refinement receipt control differs from the tagged predicate: {symbol}")
    path = "services/code_traceability_gate.py"
    before = SourceDeclarations(lambda _: git("show", f"{legacy['runtime_wheel_source_commit']}:src/core/{path}"), "core")
    after = SourceDeclarations(lambda _: git("show", f"{current}:src/core/{path}"), "core")
    symbol = "CodeTraceabilityGateEvaluator._refinement_evidence_blockers"
    require(ast.dump(before.declaration(path, symbol)[1]) == ast.dump(after.declaration(path, symbol)[1]),
            "The prior Refinement attestation replay used a different predicate")
    if verify_artifacts:
        verify_single_package_archive(root, report)
        for proof in (*report["runners"], *report.get("local_runners", ()), report["log"]):
            verify_file(root, proof)
        require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "Refinement receipt mode replay did not finish")
        verify_two_restarts(root, report["server_logs"], "Refinement receipt modes")
        observed = read_json(verify_file(root, report["observed"]))
        cases = observed["cases"]
        require(observed["wheel"] == report["wheel"] and observed["original_stores_used"] is False
                and observed["control_board_unchanged"] and cases.keys() == {"restore_content", "advisory"},
                "Refinement receipt modes omitted an installed Board case")
        invalid = observed["invalid_mode"]
        require(invalid["status"] == 422 and invalid["policy"] == cases["advisory"]["saved"]
                and any(error["loc"][-2:] == ["code_traceability", "mode"] and error["input"] == "off"
                        for error in invalid["response"]["detail"]),
                "An invalid authored Code Traceability mode changed the Board policy")
        for name, case in cases.items():
            advisory = name == "advisory"
            mode = "advisory" if advisory else "blocking"
            base, receipt, evidence = case["base"], case["receipt"], case["evidence"]
            strict = {**base, "receipt_content": "safe_excerpt"}
            require(base["receipt_content"] == "metadata_only" and base["mode"] == "blocking"
                    and base["evidence_attestation"] == "required" and case["saved"] == {**strict, "mode": mode}
                    and evidence["investigation_receipt_id"] == receipt["id"]
                    and "safe_excerpt" not in receipt["capabilities"],
                    f"Refinement receipt does not isolate the expected policy change for {name}")
            before = case["initial"]["before"]
            require(before["status"] == "review" and f"evidence:{evidence['id']}" in before["analysis"],
                    f"Refinement receipt was not cited in Review for {name}")
            phases = [("initial", base, True), ("blocked", strict, False), ("reopened", case["saved"], advisory)]
            if not advisory:
                phases.append(("restored", base, True))
            for phase, policy, allowed in phases:
                item = case[phase]
                verdict = "pass" if allowed else "fail"
                require(item["policy"] == policy and item["before"] == item["after"] == before
                        and item["mcp_gate"]["result"] == verdict, f"Policy or gate state differs for {name} {phase}")
                reason = item["rest_preview"]["blocked_reason"]
                if allowed:
                    require(reason is None, f"REST unexpectedly blocked {name} {phase}")
                else:
                    blocker = "code_investigation_capability_missing"
                    require(reason.startswith(blocker + ":") and item["mcp_gate"]["evaluation_reason"] == reason
                            and item["rest_error"]["code"] == item["mcp_error"]["details"]["reason"] == blocker
                            and item["rest_http"] == 409,
                            f"Capability refusal differs across transports for {name} {phase}")
            completed = case["completion"]
            if advisory:
                require(completed["transport"] == "mcp" and completed["decision"]["state"] == "done",
                        "The advisory Board did not complete through public MCP")
            else:
                require(completed["transport"] == "rest" and completed["http"] == 200
                        and completed["decision"]["status"] == "done",
                        "Restoring metadata-only receipts did not allow the native REST move")
            require(case["completed"]["status"] == "done" and case["completed"]["analysis"] == before["analysis"],
                    f"Refinement completion lost the evidence citation for {name}")
    return {"receipt_content_and_mode": 2, "refinement_gate_fields": len(verified), "restarts": 2}


def verify_spec_disposition_policy(root, gates, entries, *, verify_artifacts):
    report = read_json(root / SPEC_DISPOSITION_POLICY)
    gate_id = GATE_PREFIX + "code_traceability_spec_evidence_disposition"
    fields = {"code_traceability.mode", "skip_code_evidence_coverage_global"}
    contract = json.loads(gates[gate_id]["baseline_contract"])
    require(set(contract["board_settings"]) == fields
            and SPEC_DISPOSITION_POLICY in gates[gate_id]["test_evidence"].split("; "),
            "Spec disposition policy evidence differs from the gate matrix")
    related = {gate_id, *(SETTING_PREFIX + field for field in fields)} | SPEC_DISPOSITION_ROUTES
    require({key for key, row in entries.items() if SPEC_DISPOSITION_POLICY in row["evidence"]} == related,
            "Spec disposition policy is missing the exact settings and route links")
    release = read_json(root / REFINEMENT_RECEIPT_MODES)
    require(report["wheel"] == release["wheel"] and report["source_commit"] == release["source_commit"]
            and report["fixture_runner"] == release["runners"][1] and report["original_stores_used"] is False,
            "Spec disposition replay used a different release or fixture authority")
    path = "services/code_traceability_gate.py"
    tagged = SourceDeclarations(
        lambda _: git("show", f"{BASELINES['core'][1]}:src/okto_pulse/core/{path}"), "core",
    )
    installed = SourceDeclarations(lambda _: git("show", f"{report['source_commit']}:src/core/{path}"), "core")
    for name in ("_spec_disposition_blockers", "_blocker"):
        symbol = "CodeTraceabilityGateEvaluator." + name
        require(ast.dump(tagged.declaration(path, symbol)[1]) == ast.dump(installed.declaration(path, symbol)[1]),
                f"Spec disposition policy changes the pinned evaluator: {symbol}")
    trials = {"blocking": ("blocking", False), "advisory": ("advisory", False), "bypass": ("blocking", True)}
    if verify_artifacts:
        verify_single_package_archive(root, report)
        for proof in (report["runner"], report["fixture_runner"], *report.get("local_runners", ()), report["log"]):
            verify_file(root, proof)
        require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "The Spec disposition replay did not exit successfully")
        verify_two_restarts(root, report["server_logs"], "Spec disposition policy")
        if checks := report.get("source_tests"):
            expected = {"test_spec_planning_code_evidence_parity": 39,
                        "test_code_evidence_coverage_gate_persistence": 5,
                        "test_board_coverage_override_parity": 3, "test_lite_code_evidence_remediation": 1}
            require(checks["files"].keys() == expected.keys(), "Spec disposition source test scope changed")
            for name, blob in checks["files"].items():
                require(git("rev-parse", f"{checks['commit']}:tests/{name}.py").decode().strip() == blob,
                        f"Spec disposition did not use the recorded test source {name}")
            cases = ElementTree.parse(verify_file(root, checks["junit"])).findall(".//testcase")
            require(Counter(node.attrib["classname"] for node in cases)
                    == {f"tests.{name}": count for name, count in expected.items()}
                    and all(all(node.find(tag) is None for tag in ("failure", "error", "skipped")) for node in cases)
                    and verify_file(root, checks["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    "The Spec disposition source tests did not all pass")
            verify_file(root, checks["log"])
        observed = read_json(verify_file(root, report["observed"]))
        require(observed["wheel"] == report["wheel"] and observed["original_stores_used"] is False
                and observed["server_starts"] == 3 and observed["control_board_unchanged"]
                and observed["cases"].keys() == trials.keys(),
                "The Spec disposition replay lacks versioned installed or control evidence")
        for name, (mode, bypass) in trials.items():
            case = observed["cases"][name]
            original = case["original"]
            saved = {**original, "code_traceability": {**original["code_traceability"], "mode": mode},
                     "skip_code_evidence_coverage_global": bypass}
            require(case["saved"] == saved == case["reopened"]["settings"] and case["before"]["settings"] == original
                    and case["before"]["snapshot"] == case["reopened"]["snapshot"]
                    and case["before"]["snapshot"]["status"] == "draft",
                    f"The saved {name} policy or draft Spec changed across restart")
            pending = [case["evidence_id"]]
            reason = "code_evidence_disposition_required"
            for phase, value, skipped in (("before", "blocking", False), ("reopened", mode, bypass)):
                item = case[phase]
                allowed = value == "advisory" or skipped
                gate = item["gate"]
                preview = item["preview"]["blocked_reason"]
                public_preview = item["public_preview"]["blocked_reason"]
                require((gate["mode"], gate["evidence_coverage_skipped"], gate["allowed"], gate["passed"])
                        == (value, skipped, allowed, skipped) and gate["phases"] == ["spec_evidence_disposition"]
                        and item["coverage"]["pending_ids"] == pending and item["coverage"]["coverage_pct"] == 0
                        and ((allowed and preview is None) or (not allowed and preview.startswith(reason + ":"))),
                        f"The {name} {phase} preview or projected Code Evidence state differs")
                require(item["public_preview"] == {**item["preview"], "blocked_reason": public_preview}
                        and ((allowed and public_preview is None)
                             or (not allowed and public_preview.startswith(preview + " ")
                                 and "Code Evidence Matrix" in public_preview[len(preview):])),
                        f"The {name} {phase} MCP preview disagrees with the native REST edge")
                require([(row["code"], row["blocking"], row["details"]["evidence_pending_ids"])
                         for row in gate["blockers"]] == ([] if skipped else [(reason, not allowed, pending)]),
                        f"The {name} {phase} projection misstates the unresolved evidence")
                planning = item["planning"]
                expected_planning = ("ready", "off", "off", ["disabled_by_board_policy"]) if skipped else (
                    "blocked", "blocking", "failed", [reason],
                )
                require(tuple(planning[field] for field in ("state", "mode", "native_result", "reason_codes"))
                        == expected_planning, f"The {name} {phase} changed the separate planning coverage gate")
            decision = case["decision"]
            after = case["after"]
            require(after["coverage"]["pending_ids"] == pending and after["coverage"]["coverage_pct"] == 0,
                    f"The {name} decision changed pending evidence coverage")
            if name == "blocking":
                require(decision["rest_status"] == 409 and decision["rest_error"]["code"] == reason
                        and decision["mcp_error"]["details"]["reason"] == reason
                        and after == case["reopened"], "Blocking lookups and writes must preserve Draft")
            elif name == "advisory":
                require(decision["mcp"]["state"] == after["status"] == "review",
                        "Advisory mode must allow the MCP move to Review")
            else:
                require(decision["rest_status"] == 200 and decision["state"] == after["status"] == "review",
                        "The saved Board bypass must allow the REST move to Review")
    return {"board_controls": len(fields), "decisions_after_restart": len(trials), "restarts": 2}


def verify_attestor_policy(root, gates, entries, *, verify_artifacts):
    field = "accepted_attestor_policy"
    path = f"code_traceability.{field}"
    related = {SETTING_PREFIX + path, GATE_PREFIX + "code_attestor_admission"}
    replay = read_json(root / ATTESTOR_POLICY)
    granular = "granular_permission"
    allowlist = "granular_permission_and_board_allowlist"
    require(set(replay["gate_ids"]) == related
            and {identity for identity, row in gates.items() if ATTESTOR_POLICY in row["test_evidence"].split("; ")} == related
            and all(ATTESTOR_POLICY in entries[identity]["evidence"] for identity in related),
            "Attestor replay must qualify its Board leaf and operational gate")
    setting = json.loads(gates[SETTING_PREFIX + path]["baseline_contract"])
    require(setting["enum"] == [granular, allowlist] and setting["default"] == granular,
            "The witnessed attestor modes differ from the pinned contract")
    release = read_json(root / "inventory/r5-lineage-wheel-release-qualification.json")
    pinned = read_json(root / SPEC_MISSING_LINK_POLICY)
    require(replay["wheel"] == release["wheel"] and replay["source_commit"] == release["source_commit"]
            and replay["tagged_wheels"] == pinned["tagged_wheels"] and replay["tagged_commits"] == pinned["tagged_commits"]
            and replay["original_stores_used"] is False and set(replay["editions"]) == {"tagged", "lite"},
            "Unexpected attestor replay installation or store")
    blocked = {"code": "code_investigation_attestor_mismatch", "reason": "actor_not_in_board_allowlist"}
    reused = {"original_id": True}
    native = {"after_restart": {"edited": {"request": blocked, "receipt": blocked},
                               "control": {"request": reused, "receipt": reused}},
              "after_restoring": {"edited": {"request": reused, "receipt": reused}}}
    settings = {"initial": granular, "edited_after_restart": allowlist,
                "control_after_restart": granular, "edited_after_restoring": granular}
    require(replay["native_replays"] == native and replay["settings"] == settings,
            "Missing the persisted allowlist decisions or the positive replays")
    if verify_artifacts:
        verify_paired_package_archives(root, replay, lite_key="wheel")
        for proof in (*replay["runners"], *replay.get("local_runners", ())):
            verify_file(root, proof)
        for edition, capture in replay["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed attestor policy process failed in {edition}")
                verify_file(root, capture["log"])
            result = read_json(verify_file(root, capture["result"]))
            packages = list(replay["tagged_wheels"].values()) if edition == "tagged" else [replay["wheel"]]
            require([item["proof"] for item in result["packages"]] == packages
                    and all(item["package_members"] > 0 for item in result["packages"])
                    and result["original_stores_used"] is False and result["settings"] == settings
                    and {phase: result[phase] for phase in native} == native,
                    f"Attestor outcomes differ from the recorded decisions in {edition}")
            rows = result["rows"]
            require(set(rows["seeded"]) == {"edited", "control"}
                    and all(row["membership_count"] == row["requests"] == row["receipts"] == 1
                            for row in rows["seeded"].values())
                    and rows["before_restart"] == rows["after_restart"] == rows["final"]
                    and rows["final"] == {group: {**row, "membership_count": 0} for group, row in rows["seeded"].items()},
                    f"A replay changed stored request or receipt rows in {edition}")
            http = read_json(verify_file(root, capture["http"]))
            edited, control, strict, restarted, control_restarted, restored = (
                http[f"{label}.read"]["body"]["settings"] for label in (
                    "edited.initial", "control.initial", "edited.strict", "edited.restarted",
                    "control.restarted", "edited.restored",
                )
            )
            require(edited["code_traceability"][field] == control["code_traceability"][field] == granular
                    and strict == restarted == {**edited, "code_traceability": {**edited["code_traceability"], field: allowlist}}
                    and control_restarted == control and restored == edited,
                    f"The Board edit or rollback changed unrelated policy in {edition}")
            expected = (403, "code_investigation_actor_kind_required") if edition == "tagged" else (404, "not_found")
            for group in ("edited", "control"):
                refusal = http[f"{group}.rest_after_removal"]
                require(http[f"{group}.remove_membership"]["status"] == 204
                        and (refusal["status"], refusal["body"]["detail"]["code"]) == expected,
                        f"The recorded REST admission changed in {edition} {group}")
    return {"native_replays_per_edition": 6, "denied_by_allowlist_per_edition": 2,
            "successful_reuses_per_edition": 4, "stored_requests_per_board": 1, "stored_receipts_per_board": 1}


def verify_missing_link_policy(root, gates, entries, report_path, *, verify_artifacts):
    is_spec = report_path == SPEC_MISSING_LINK_POLICY
    case_label = "decision" if is_spec else "card"
    initial_status = "in_progress" if is_spec else "validation"
    reference_field = "decisions" if is_spec else "linked_test_task_ids"
    revision_field = "version" if is_spec else "subject_version"
    field = "missing_link_gate"
    gate = GATE_PREFIX + field
    setting = SETTING_PREFIX + field
    related = {gate, setting}
    replay = read_json(root / report_path)
    require(set(replay["gate_ids"]) == related and {identity for identity, row in gates.items()
             if report_path in row["test_evidence"].split("; ")} == related
            and all(report_path in entries[identity]["evidence"] for identity in related),
            "The missing-link replay must qualify its Board control and operational gate")
    require(json.loads(gates[setting]["baseline_contract"])["enum"] == ["advisory", "blocking"]
            and json.loads(gates[gate]["baseline_contract"])["board_settings"] == {field: "advisory"},
            "The missing-link replay changed the tagged policy contract")
    current = read_json(root / "inventory/r5-guide-clipboard-verification.json")
    tagged = read_json(root / "inventory/r5-bug-learning-board-restart-verification.json")
    require(replay["lite_wheel"] == current["wheel"] and replay["lite_source_commit"] == current["product_commit"]
            and replay["tagged_wheels"] == tagged["tagged_wheels"] and replay["tagged_commits"] == tagged["tagged_commits"]
            and replay["original_stores_used"] is False, "Unexpected missing-link replay installation or store")
    outcomes = replay["outcomes"]
    require(outcomes["settings"] == {"initial": "blocking", "edited_after_restart": "advisory",
                                     "control_after_restart": "blocking", "restored": "blocking",
                                     "unrelated_preserved": True}, "The missing-link Board edit did not persist")
    cases = {"edited.restored": (outcomes["restored"], False)}
    board_keys = {f"{board}.decision" if is_spec else board: board for board in ("edited", "control")}
    for phase, label in (("before", "initial"), ("after_restart", "restarted")):
        require(set(outcomes[phase]) == board_keys.keys(), f"Missing Board comparison in {phase}")
        for key, board in board_keys.items():
            cases[f"{board}.{case_label}.{label}"] = outcomes[phase][key], phase == "after_restart" and board == "edited"
    blocker = "missing_links_open"
    for case, (result, allowed) in cases.items():
        require(result == {"preview_blocked": not allowed, "reason": None if allowed else blocker,
                           "move_http": 200 if allowed else 409, "status": "done" if allowed else initial_status,
                           "status_history": int(allowed), "mode": "advisory" if allowed else "blocking",
                           "authority": "relational_source", "findings": 1, "source_ref_preserved": True},
                f"Unexpected missing-link completion decision in {case}")
    if verify_artifacts:
        verify_paired_package_archives(root, replay)
        for proof in (*replay["runners"], *replay.get("local_runners", ())):
            verify_file(root, proof)
        require(set(replay["editions"]) == {"tagged", "lite"}, "A pinned or Lite capture is missing")
        for edition, capture in replay["editions"].items():
            if "terminal" in capture:
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed missing-link process failed in {edition}")
                verify_file(root, capture["log"])
            actual = read_json(verify_file(root, capture["result"]))
            packages = replay["tagged_wheels"].values() if edition == "tagged" else [replay["lite_wheel"]]
            require(actual == {**outcomes, "packages": actual["packages"], "original_stores_used": False}
                    and [item["proof"] for item in actual["packages"]] == list(packages)
                    and all(item["package_members"] > 0 for item in actual["packages"]),
                    f"The missing-link runtime results or package identities differ in {edition}")
            raw = read_json(verify_file(root, capture["http"]))
            for board in ("edited", "control"):
                initial = raw[f"{board}.{case_label}.initial.before"]["body"]
                restarted = raw[f"{board}.{case_label}.restarted.before"]["body"]
                require(all(initial[key] == restarted[key] for key in ("id", "board_id", revision_field, reference_field)),
                        f"The identity or declared reference changed after restart in {edition} {board}")
            for case, (result, allowed) in cases.items():
                preview, move, before, after = (raw[f"{case}.{step}"]["body"] for step in ("preview", "move", "before", "after"))
                edge, = [item for item in preview["allowed_transitions"] if item["to_status"] == "done"]
                if is_spec:
                    decision, = before[reference_field]
                    refs = decision["linked_requirements"]
                    finding = {"source_ref": f"spec:{before['id']}:decisions:{decision['id']}",
                               "field": "linked_requirements", "target_ref": "fr_absent",
                               "correction_operation": "update_spec_entity"}
                else:
                    refs = before[reference_field]
                    finding = {"source_ref": f"card:{before['id']}", "field": reference_field,
                               "target_ref": "00000000-0000-4000-a000-000000000002", "correction_operation": "update_card"}
                context = before["missing_link_context"]
                require((edge["blocked_reason"] is None) == allowed and before["status"] == initial_status
                        and raw[f"{case}.move"]["status"] == result["move_http"] and after["status"] == result["status"]
                        and before[reference_field] == after[reference_field] and refs == [finding["target_ref"]]
                        and context == after["missing_link_context"] and context["would_block_done"] == (not allowed)
                        and context["mode"] == result["mode"] and context["authority"] == "relational_source"
                        and context["findings"] == [{**finding, "reason": "target_absent"}],
                        f"The raw missing-link transport differs in {edition} {case}")
                if not allowed:
                    require(blocker in edge["blocked_reason"] and blocker in str(move["detail"]) and before == after,
                            f"The blocked entity changed in {edition} {case}")
                elif not is_spec:
                    earlier = before["conclusions"] or []
                    later = after["conclusions"]
                    require(len(later) == len(earlier) + 1 and later[:-1] == earlier
                            and later[-1]["source"] == "move_to_done" and later[-1]["completeness"] == 100
                            and later[-1]["drift"] == 0,
                            f"The completed Card did not retain one execution report in {edition} {case}")
            edited, control, edited_restart, control_restart, rollback = (
                raw[f"{name}.read"]["body"]["settings"] for name in (
                    "edited.initial", "control.initial", "edited.restarted", "control.restarted", "edited.disable",
                )
            )
            require(edited[field] == control[field] == "blocking" and edited_restart == {**edited, field: "advisory"}
                    and control_restart == control and rollback == edited, f"Missing-link settings differ in {edition}")
    return {"paired_cases": len(cases), "blocked_writes_per_edition": 4, "completed_writes_per_edition": 1}


def verify_spec_cognitive_policy(root, gates, entries, *, verify_artifacts):
    field = "skip_cognitive_consolidation"
    gate = "gate_contract:sdlc_coverage_and_tasks"
    related = {gate, SETTING_PREFIX + field}
    replay = read_json(root / SPEC_COGNITIVE_POLICY)
    require(set(replay["gate_ids"]) == related and {identity for identity, row in gates.items()
             if SPEC_COGNITIVE_POLICY in row["test_evidence"].split("; ")} == related
            and all(SPEC_COGNITIVE_POLICY in entries[identity]["evidence"] for identity in related),
            "The Spec cognitive replay must qualify its Board control and native gate")
    contract = json.loads(gates[gate]["baseline_contract"])
    require(contract["board_controls"][field] is False and "spec:in_progress->done" in contract["retained_edges"],
            "The Spec cognitive replay changed the tagged gate identity")

    current = read_json(root / "inventory/r5-target-receipt-rest-admission.json")
    tagged = read_json(root / "inventory/r5-bug-learning-board-restart-verification.json")
    require(replay["lite_wheel"] == current["wheel"] and replay["lite_source_commit"] == current["source_commit"]
            and replay["tagged_wheels"] == tagged["tagged_wheels"] and replay["tagged_commits"] == tagged["tagged_commits"]
            and replay["original_stores_used"] is False, "Unexpected Spec replay installation or store")
    outcomes = replay["outcomes"]
    require(outcomes["settings"] == {
        "initial": False, "edited_after_restart": True, "control_after_restart": False,
        "restored": False, "unrelated_preserved": True,
    }, "The Spec Board setting did not persist and restore")
    results = {}
    blocker = "cognitive_consolidation_pending"
    for phase, label in (("before", "initial"), ("after_restart", "restarted")):
        require(set(outcomes[phase]) == {"edited.direct", "edited.decision", "control.direct", "control.decision"},
                f"The Spec replay omitted a pending source or Board in {phase}")
        for name, result in outcomes[phase].items():
            results[f"{name}.{label}"] = result, phase == "after_restart" and name.startswith("edited.")
    results["edited.restored"] = outcomes["restored"], False
    for name, (result, allowed) in results.items():
        require(result == {"preview_blocked": not allowed, "reason": None if allowed else blocker,
                           "move_http": 200 if allowed else 400, "status": "done" if allowed else "in_progress",
                           "status_history": int(allowed), "pending_source_preserved": True},
                f"Unexpected Spec cognitive gate decision for {name}")

    if verify_artifacts:
        verify_paired_package_archives(root, replay)
        for proof in replay["runners"]:
            verify_file(root, proof)
        if reruns := replay.get("process_evidence"):
            verify_file(root, reruns["runner"])
            require(reruns["editions"].keys() == replay["editions"].keys(), "Missing Spec replay process evidence")
            for edition, stages in reruns["editions"].items():
                require(stages.keys() == {"initial", "complete", "reconcile"}, f"Incomplete Spec replay for {edition}")
                for stage, process in stages.items():
                    log = verify_file(root, process["log"]).read_text(encoding="utf-8-sig")
                    exit_code = verify_file(root, process["terminal"]).read_text(encoding="utf-8-sig").strip()
                    if stage == "reconcile":
                        require(exit_code == "0" and "Reconciled nine native outcomes" in log,
                                f"Spec replay {edition} failed to reconcile the observed transitions")
                    else:
                        require(exit_code == "1" and "assert pending_preserved" in log and "AssertionError" in log,
                                f"Spec replay {edition} stopped unexpectedly during {stage}")
        require(replay["editions"].keys() == {"tagged", "lite"}, "Missing installed Spec comparison")
        for edition, capture in replay["editions"].items():
            actual = read_json(verify_file(root, capture["result"]))
            packages = replay["tagged_wheels"].values() if edition == "tagged" else [replay["lite_wheel"]]
            require(actual == {**outcomes, "packages": actual["packages"], "original_stores_used": False}
                    and [row["proof"] for row in actual["packages"]] == list(packages)
                    and all(row["package_members"] > 0 for row in actual["packages"]),
                    f"Unexpected installed Spec results for {edition}")
            raw = read_json(verify_file(root, capture["http"]))
            initial = read_json(verify_file(root, capture["initial_http"]))
            require(initial == {name: raw[name] for name in initial}, f"The original Spec requests changed for {edition}")
            for name, (result, allowed) in results.items():
                preview, move, before, after = (raw[f"{name}.{step}"] for step in ("preview", "move", "before", "after"))
                edge, = [item for item in preview["body"]["allowed_transitions"] if item["to_status"] == "done"]
                require(preview["method"] == "GET" and preview["status"] == 200 and move["method"] == "POST"
                        and move["status"] == result["move_http"] and before["body"]["status"] == "in_progress"
                        and after["body"]["status"] == result["status"] and (edge["blocked_reason"] is None) == allowed
                        and bool(before["body"]["decisions"]) == (".decision." in name),
                        f"The raw Spec evidence changed for {edition} {name}")
                if not allowed:
                    require(blocker in edge["blocked_reason"] and blocker in str(move["body"]["detail"])
                            and before["body"] == after["body"], f"The blocked Spec changed in {edition} {name}")
            edited, control, edited_restart, control_restart, restored = (
                raw[f"{name}.read"]["body"]["settings"] for name in (
                    "edited.initial", "control.initial", "edited.restarted", "control.restarted", "edited.disable",
                )
            )
            require(edited[field] is False and control[field] is False and edited_restart == {**edited, field: True}
                    and control_restart == control and restored == edited
                    and raw["edited.third_start.read"]["body"]["settings"] == edited_restart
                    and raw["control.third_start.read"]["body"]["settings"] == control_restart
                    and edited["delivery_evidence_gate"] == control["delivery_evidence_gate"] == "advisory",
                    f"The raw Spec policy readbacks changed in {edition}")
    return {"paired_cases": len(results), "blocked_writes_per_edition": 7, "completed_writes_per_edition": 2}


def verify_refinement_cognitive_policy(root, gates, entries, *, verify_artifacts):
    replay = read_json(root / REFINEMENT_COGNITIVE_POLICY)
    field = "skip_cognitive_consolidation"
    gate = "gate_contract:sdlc_refinement_done"
    related = {gate, f"board_setting:{field}"}
    require(set(replay["gate_ids"]) == related and {identity for identity, row in gates.items()
             if REFINEMENT_COGNITIVE_POLICY in row["test_evidence"].split("; ")} == related
            and all(REFINEMENT_COGNITIVE_POLICY in entries[identity]["evidence"] for identity in related),
            "The Refinement replay must qualify its Board control and native gate contract")
    contract = json.loads(gates[gate]["baseline_contract"])
    require(contract["board_controls"][field] is False and "refinement:approved->done" in contract["retained_edges"],
            "The paired Refinement policy replay changed the tagged gate identity")

    current = read_json(root / "inventory/r5-excalidraw-import-keyboard.json")
    tagged = read_json(root / "inventory/r5-bug-learning-board-restart-verification.json")
    require(replay["lite_wheel"] == current["wheel"] and replay["lite_source_commit"] == current["source_commit"]
            and replay["tagged_wheels"] == tagged["tagged_wheels"] and replay["tagged_commits"] == tagged["tagged_commits"]
            and replay["original_stores_used"] is False, "The paired Refinement replay used unexpected packages")
    outcomes = replay["outcomes"]
    policy = {"initial": False, "edited_after_restart": True, "control_after_restart": False,
              "restored": False, "unrelated_preserved": True}
    require(outcomes["settings"] == policy, "The Refinement Board setting did not persist and restore")

    def decisions():
        for phase, action in (("before", "initial"), ("after_restart", "restarted")):
            for board in ("edited", "control"):
                yield f"{board}.{action}", outcomes[phase][board], phase == "after_restart" and board == "edited"
        yield "edited.restored", outcomes["restored"], False

    blocker = "cognitive_consolidation_pending"
    for name, result, allowed in decisions():
        require(result == {"preview_blocked": not allowed, "reason": None if allowed else blocker,
                           "move_http": 200 if allowed else 400, "status": "done" if allowed else "approved",
                           "snapshots": int(allowed), "pending_ledger_preserved": True},
                f"Unexpected Refinement gate decision for {name}")
    if verify_artifacts:
        fresh = replay.get("qualified_replay")
        captures = replay["editions"]
        if fresh:
            verify_policy_packages(root, replay, fresh)
            verify_file(root, fresh["runner"])
            captures = fresh["editions"]
            for edition, capture in captures.items():
                verify_file(root, capture["log"])
                require(verify_file(root, capture["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Refinement policy replay failed for {edition}")
        else:
            for wheel in (replay["lite_wheel"], *replay["tagged_wheels"].values()):
                verify_file(root, wheel)
        for proof in replay["runners"]:
            verify_file(root, proof)
        require(captures.keys() == {"tagged", "lite"}, "Missing installed Refinement comparison")
        for kind, capture in captures.items():
            actual = read_json(verify_file(root, capture["result"]))
            lite_wheel = fresh["lite"]["wheel"] if fresh else replay["lite_wheel"]
            packages = replay["tagged_wheels"].values() if kind == "tagged" else [lite_wheel]
            require({**outcomes, "packages": actual["packages"], "original_stores_used": False} == actual
                    and [row["proof"] for row in actual["packages"]] == list(packages)
                    and all(row["package_members"] > 0 for row in actual["packages"]),
                    f"Unexpected installed Refinement results for {kind}")
            raw = read_json(verify_file(root, capture["http"]))
            for name, result, allowed in decisions():
                preview, move, before, after = (raw[f"{name}.{step}"] for step in ("preview", "move", "before", "after"))
                edge, = [item for item in preview["body"]["allowed_transitions"] if item["to_status"] == "done"]
                require(preview["method"] == "GET" and preview["status"] == 200 and move["method"] == "POST"
                        and move["status"] == result["move_http"] and before["body"]["status"] == "approved"
                        and after["body"]["status"] == result["status"] and (edge["blocked_reason"] is None) == allowed,
                        f"The raw Refinement transport evidence changed for {kind} {name}")
                if not allowed:
                    require(blocker in edge["blocked_reason"] and blocker in str(move["body"]["detail"])
                            and before["body"] == after["body"], f"The blocked Refinement changed in {kind} {name}")
            settings = {name: raw[f"{name}.read"]["body"]["settings"]
                        for name in ("edited.initial", "control.initial", "edited.restarted",
                                     "control.restarted", "edited.disable")}
            require(settings["edited.initial"][field] is False and settings["control.initial"][field] is False
                    and settings["edited.restarted"] == {**settings["edited.initial"], field: True}
                    and settings["control.restarted"] == settings["control.initial"]
                    and settings["edited.disable"] == settings["edited.initial"],
                    f"The raw Refinement policy readbacks changed in {kind}")
    return {"paired_cases": 5, "decisions_after_restart_per_edition": 3, "blocked_writes_per_edition": 4,
            "completed_writes_per_edition": 1}
