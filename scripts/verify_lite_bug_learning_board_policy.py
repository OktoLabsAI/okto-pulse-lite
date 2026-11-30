"""Verify the installed Bug Learning policy and its independent skip."""

import json
from pathlib import Path
import re

from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-bug-learning-board-restart-verification.json")
GATE_IDS = {"board_setting:bug_learning_closeout", "gate_contract:bug_learning_closeout"}
PRECONDITION = "valid_durable_learning_capture"
EXPECTED_CASES = {
    "before": {"edited": "blocking", "control": "blocking"},
    "restart": {"edited": "advisory", "control": "blocking", "control_with_cognitive_skip": "blocking"},
}
PATCH = {"invalid_http": 422, "edited": "advisory", "control": "blocking"}


def verify_bug_learning_board_policy(root, gates, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    linked = {identity for identity, row in gates.items() if EVIDENCE.as_posix() in row["test_evidence"].split("; ")}
    require(set(report["gate_ids"]) == linked == GATE_IDS
            and all(gates[identity]["disposition"] == "KEEP" and EVIDENCE.as_posix() in entries[identity]["evidence"]
                    for identity in GATE_IDS)
            and report["a16_status"] == "PARTIAL",
            "Bug Learning replay must retain the Board setting and its native gate")
    native, guide = report["native_rest"], report["lite_pulse_next"]
    require(set(native) == set(guide) == set(EXPECTED_CASES) and native["before"]["edit"] == PATCH
            and set(report["captures"]) == {"tagged", "lite"}, "Bug Learning restart or isolated policy edit is missing")
    for phase, cases in EXPECTED_CASES.items():
        require(set(guide[phase]) == set(cases)
                and set(native[phase]) == set(cases) | ({"edit"} if phase == "before" else set()),
                f"Bug Learning scenario membership changed for {phase}")
        for name, policy in cases.items():
            blocked = policy == "blocking"
            outcome = native[phase][name]
            require(outcome == {
                "policy": policy,
                "has_learning_precondition": blocked,
                "rest_http": 409 if blocked else 200,
                "rest_code": "bug_learning_capture_required" if blocked else None,
                "preview_reason": None,
                "guide": None,
                "after": {"status": "validation" if blocked else "done", "conclusions": 0 if blocked else 1},
            }, f"Bug Learning REST outcome differs in {phase} {name}")
            prerequisites = ["task_validation_approved_or_disabled", "completion_ready", "cognitive_gate_ready"]
            if blocked:
                prerequisites.append(PRECONDITION)
            require(guide[phase][name] == {
                "id": "card.done.task_validation", "preconditions": prerequisites, "result": "pass",
            }, f"Lite guide lost the request-local Learning input in {phase} {name}")
    case_count = sum(len(cases) for cases in EXPECTED_CASES.values())
    require(report["cases_per_edition"] == case_count, "Bug Learning replay has the wrong case count")
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        runners = fresh["runners"] if fresh else report["runners"]
        for proof in (*runners, *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, proof)
        captures = report["captures"]
        if fresh:
            require([proof["sha256"] for proof in runners[:2]] == [proof["sha256"] for proof in report["runners"]],
                    "Bug Learning replay historical runner checksums differ")
            require(fresh["editions"].keys() == captures.keys(), "Bug Learning replay must cover both editions")
            captures = {edition: run["captures"] for edition, run in fresh["editions"].items()}
            for edition, run in fresh["editions"].items():
                require(verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Installed Bug Learning replay exited unsuccessfully in {edition}")
                verify_file(root, run["log"])
                pids = set()
                for artifact in run["process_logs"]:
                    log = verify_file(root, artifact).read_bytes()
                    started = set(re.findall(rb"Started server process \[(\d+)\]", log))
                    stopped = set(re.findall(rb"Finished server process \[(\d+)\]", log))
                    require(len(started) == 1 and started == stopped, f"Bug Learning server did not shut down in {edition}")
                    pids.update(started)
                require(len(run["process_logs"]) == len(pids) == 2, f"Bug Learning replay missed a restart in {edition}")
        for edition, phases in captures.items():
            require(set(phases) == set(EXPECTED_CASES), f"Bug Learning capture phases changed for {edition}")
            for phase, proof in phases.items():
                raw = json.loads(verify_file(root, proof).read_bytes())
                expected = {
                    name: {**row, "guide": guide[phase][name]} if edition == "lite" and name != "edit" else row
                    for name, row in native[phase].items()
                }
                require(raw == expected, f"Bug Learning live capture differs in {edition} {phase}")
    return {"paired_cases": case_count, "lite_guide_matches": case_count,
            "restart_cases_per_edition": len(EXPECTED_CASES["restart"]),
            "a16_status": report["a16_status"]}
