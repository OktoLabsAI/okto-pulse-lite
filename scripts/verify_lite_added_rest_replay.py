"""Verify the installed replay of Lite-only agent and resource REST routes."""

import json
from pathlib import Path
import re

from lite_baseline_inventory import git
from verify_lite_a16_gate_coverage import verify_policy_lite_install
from verify_lite_rest_regressions import CONTRACT_REPORTS
from verify_lite_standard_followups import require, require_pass, verify_file


EVIDENCE = "inventory/r5-lite-added-rest-replay.json"
LITE_PREFIX = "api_routes:lite:"
BOARD = "/api/v1/boards/{board_id}"
OPERATIONS = {
    f"GET:{BOARD}/activity",
    f"GET:{BOARD}/architecture/schema",
    f"GET:{BOARD}/me/mentions",
    f"GET:{BOARD}/me/mentions/summary",
    f"POST:{BOARD}/me/mentions/seen",
    f"POST:{BOARD}/specs/{{spec_id}}/cards/{{card_id}}/copy-answered-qa",
    f"POST:{BOARD}/specs/{{spec_id}}/cards/{{card_id}}/copy-mockups",
    f"POST:{BOARD}/{{entity_type}}/{{entity_id}}/screen-mockups/{{screen_id}}/annotations",
}
INTEGRATIONS = {
    "progress": {
        "operations": {f"GET:{BOARD}/scope-progress", f"GET:{BOARD}/specs/{{spec_id}}/scope-progress"},
        "node": "tests/test_lite_mcp_progress.py::test_report_commits_the_same_guide_as_next_and_preserves_scope",
        "modules": {"pulse_lite.api.scope_progress", "core.application.lite_scope_progress"},
        "historical": "inventory/r5-board-scope-progress-verification.json",
    },
    "amendment": {
        "operations": {f"POST:{BOARD}/amendment-revisions/{{amendment_id}}/coverage-confirmation"},
        "node": "upstream/core/tests/test_bug_regression_locked_spec.py::test_rest_confirms_bound_amendment_coverage_and_preserves_gate",
        "modules": {"pulse_lite.api.amendment_revisions", "core.services.main"},
        "historical": "inventory/r5-amendment-coverage-verification.json",
    },
}
READS = {"history", "summary", "activity", "schema", "source_annotation", "card_mockup", "copied_comment"}
SUMMARY_BEFORE = {"total_mentions": 2, "unseen_mentions": 2, "seen_count": 0}
SUMMARY_AFTER = {"total_mentions": 2, "unseen_mentions": 1, "seen_count": 1}
CASES = {
    "annotation.create": 201, "annotation.read_only_snapshot": 409,
    "mockups.copy": 200, "mockups.replay": 200, "mockups.invalid_selection": 422,
    "qa.copy": 200,
    "mentions.list": 200, "mentions.summary": 200, "mentions.mark_seen": 200,
    "mentions.repeat_seen": 200, "mentions.missing_key": 401, "mentions.unassigned": 404,
    "activity.first_page": 200, "activity.next_page": 200, "activity.cursor_scope": 400,
    "activity.unassigned": 404, "architecture.missing_board": 404, "restart.mentions.repeat_seen": 200,
    **{f"{phase}.{read}": 200 for phase in ("before", "restart") for read in (
        "mention_history", "mention_summary", "activity", "architecture_schema",
    )},
}


def contract_only_lite(entries):
    return {identity for identity, row in entries.items()
            if identity.startswith(LITE_PREFIX) and set(row["evidence"]) == CONTRACT_REPORTS}


def verify_replay_exit(root, evidence):
    require(verify_file(root, evidence["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
            "Installed REST replay exited unsuccessfully")
    verify_file(root, evidence["log"])


def verify_installed_integrations(root, records, installed, *, verify_artifacts):
    identities = set()
    require(set(records) <= INTEGRATIONS.keys(), "Unknown Lite REST integration case")
    for name, evidence in records.items():
        expected = INTEGRATIONS[name]
        operations = {LITE_PREFIX + operation for operation in expected["operations"]}
        require(set(evidence["operations"]) == operations and evidence["node_id"] == expected["node"]
                and evidence["previous_live_replay"]["path"] == expected["historical"],
                f"Lite {name} integration is linked to the wrong native route or test")
        historical = json.loads((root / expected["historical"]).read_bytes())
        if name == "progress":
            require(historical["restart"]["rest_board_spec_and_bug_match"]
                    and historical["board_after_bug_report"]["implementation"] == {
                        "completed": 2, "total": 4, "percent": 50,
                    }, "The earlier live scope replay did not exercise positive Board and Spec progress")
        else:
            installed_sqlite = historical["installed_sqlite"]
            require(historical["route"] == next(iter(expected["operations"])).replace("POST:", "POST ")
                    and installed_sqlite["bound_confirmation_status"] == 200
                    and installed_sqlite["preview_before"] == "coverage_pending"
                    and installed_sqlite["preview_after"] == "path_b_ready"
                    and installed_sqlite["confirmation_verified_in_sqlite"],
                    "The earlier live amendment replay did not persist bound evidence")
        if verify_artifacts:
            for proof in (evidence["previous_live_replay"], evidence["runner"]):
                verify_file(root, proof)
            if "terminal" in evidence:
                verify_replay_exit(root, evidence)
                verify_file(root, evidence["local_runner"])
            provenance = json.loads(verify_file(root, evidence["package"]).read_bytes())
            require(provenance["wheel"] == installed["wheel"]
                    and provenance["source_commit"] == installed["source_commit"]
                    and provenance["node_id"] == expected["node"] and provenance["exit"] == 0
                    and provenance["original_stores_used"] is False
                    and expected["modules"] <= provenance["loaded_modules"].keys()
                    and all(path == f"{module.replace('.', '/')}.py"
                            for module, path in provenance["loaded_modules"].items()
                            if module in expected["modules"]),
                    f"The {name} integration did not run against the current installed package")
            require_pass(root, evidence["junit"], expected["node"])
        identities.update(operations)
    return identities


def verify_lite_added_rest_replay(root, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    original = json.loads(git("show", f"{report['input_commit']}:inventory/feature-preservation-coverage.json"))["surfaces"]
    original_contract_only = contract_only_lite(original)
    identities = {LITE_PREFIX + operation for operation in OPERATIONS}
    installed = json.loads((root / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
    fresh = report.get("qualified_replay")
    replay_package = fresh["lite"]["wheel"] if fresh else installed["wheel"]
    integrations = verify_installed_integrations(root, report["installed_integrations"],
                                                {**installed, "wheel": replay_package},
                                                verify_artifacts=verify_artifacts)
    qualified = identities | integrations
    require(set(report["operations"]) == identities
            and {identity for identity, row in entries.items() if EVIDENCE in row["evidence"]} == qualified
            and qualified <= original_contract_only
            and all(matrix[identity]["disposition"] == "MODIFY" for identity in qualified),
            "Lite replay must qualify only the authorized added REST routes")
    remaining = contract_only_lite(entries)
    require(set(report["remaining_contract_only_at_replay"]) == original_contract_only - qualified
            and remaining <= original_contract_only - qualified,
            "Lite contract-only REST coverage does not match the observed replay")
    runtime = report["runtime"]
    expected_outcomes = {
        "annotation_author": "local-user", "mockup_copies": [1, 0], "answered_qa_copied": 1,
        "marked_seen": [1, 0, 0], "initial_summary": SUMMARY_BEFORE, "activity_pages": [1, 1],
    }
    require(runtime["wheel"] == installed["wheel"] and runtime["source_commit"] == installed["source_commit"]
            and runtime["installed_package_members"] > 0 and runtime["original_stores_used"] is False
            and runtime["phases"] == CASES and runtime["outcomes"] == expected_outcomes
            and set(runtime["stable_readbacks"]) == READS,
            "Installed Lite replay used the wrong package, stores or outcomes")
    if verify_artifacts:
        if fresh:
            verify_policy_lite_install(root, installed["source_commit"], fresh["lite"])
            verify_replay_exit(root, fresh)
            verify_file(root, fresh["local_runner"])
            pids = set()
            for proof in fresh["server_logs"]:
                log = verify_file(root, proof).read_bytes()
                started = set(re.findall(rb"Started server process \[(\d+)\]", log))
                stopped = set(re.findall(rb"Finished server process \[(\d+)\]", log))
                require(len(started) == 1 and started == stopped, "Installed REST server did not shut down cleanly")
                pids.update(started)
            require(len(fresh["server_logs"]) == len(pids) == 2, "Installed REST replay must cover a restart")
        else:
            verify_file(root, runtime["wheel"])
        for proof in report["runners"]:
            verify_file(root, proof)
        capture = report["captures"]
        observed = json.loads(verify_file(root, capture["results"]).read_bytes())
        initial = json.loads(verify_file(root, capture["before"]).read_bytes())
        restarted = json.loads(verify_file(root, capture["restart"]).read_bytes())
        require(observed == {**runtime, "wheel": replay_package} and initial == restarted and set(initial) == READS
                and initial["summary"] == SUMMARY_AFTER,
                "Lite installed REST state did not survive restart")
        require({(row["type"], row["seen"]) for row in initial["history"]["mentions"]}
                == {("comment", True), ("spec_qa", False)}
                and len({row["card_id"] for row in initial["activity"] if row["action"] == "card_created"}) == 2
                and initial["schema"]["success"] is True
                and {"mermaid", "excalidraw_json"} <= set(initial["schema"]["schema"]["allowed_values"]["diagram.format"]),
                "Mention state, activity pagination or the native authoring schema was not exercised")
        require(initial["source_annotation"]["text"] == "Keep the preview summary visible."
                and initial["source_annotation"]["author_id"] == expected_outcomes["annotation_author"]
                and "Import preview" in initial["card_mockup"]["html_content"]
                and "Where is the preview rendered?" in initial["copied_comment"]["content"]
                and "In the disposable Board preview." in initial["copied_comment"]["content"],
                "The annotation, copied mockup or answered Q&A did not survive restart")
    return {"qualified_lite_operations": len(qualified), "live_cli_operations": len(identities),
            "current_wheel_integration_operations": len(integrations), "http_cases": len(CASES),
            "stable_readbacks": len(READS), "remaining_contract_only_lite_operations": len(remaining)}
