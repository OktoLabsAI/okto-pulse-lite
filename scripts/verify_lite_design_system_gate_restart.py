"""Check the installed mockup gate replay against the retained policy contract."""

import json
from pathlib import Path
import re

from verify_lite_standard_followups import require, verify_file


EVIDENCE = "inventory/r5-design-system-gate-restart-parity.json"
GATE_IDS = {"board_setting:design_system_gate_mode", "gate_contract:mockup_design_system"}
CASES = {
    "before": {
        "off accepts an unbound mockup": ("POST", 201, "off", "not_applicable", None, None),
        "advisory stores an unbound mockup": ("POST", 201, "advisory", "warning", "design_system_required", 1),
        "blocking accepts pinned revision": ("POST", 201, "blocking", "pass", None, 1),
    },
    "restart": {
        "blocking rejects absent binding": ("POST", 422, "blocking", "blocked", "design_system_required", 1),
        "blocking rejects latest unpinned revision": (
            "POST", 422, "blocking", "blocked", "design_system_version_mismatch", 1,
        ),
        "blocking rejects another identity": (
            "POST", 422, "blocking", "blocked", "design_system_not_found", 1,
        ),
        "blocking rejects an edit without evidence": (
            "PATCH", 422, "blocking", "blocked", "design_system_evidence_missing", 1,
        ),
        "blocking accepts an evidence-backed edit": ("PATCH", 200, "blocking", "pass", None, 1),
        "control still accepts an unbound mockup": ("POST", 201, "off", "not_applicable", None, None),
    },
}
PIN = {
    "source": "board_link", "version": 1, "pinned_version": 1,
    "catalog_version": 2, "version_is_current": False,
}
AUDIT = {
    "entity_type": "spec", "mode": "advisory", "outcome": "warning",
    "reason": "design_system_required", "expected_version": 1,
}


def verify_design_system_gate_restart(root, gates, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    linked = {identity for identity, row in gates.items() if EVIDENCE in row["test_evidence"].split("; ")}
    require(linked == set(report["gate_ids"]) == GATE_IDS, "Mockup gate replay lacks its Board setting binding")
    for identity in GATE_IDS:
        require(gates[identity]["disposition"] == "KEEP" and EVIDENCE in entries[identity]["evidence"],
                f"Mockup gate replay is missing from preservation coverage for {identity}")

    observations = report["observations"]
    require(set(observations) == set(CASES), "Mockup gate replay is missing a lifecycle phase")
    for phase, cases in CASES.items():
        phase_observations = dict(observations[phase])
        pin = phase_observations.pop("pinned before restart" if phase == "before" else "pinned after restart")
        require(pin == PIN, f"Board Design System pin drifted in {phase}")
        if phase == "restart":
            require(phase_observations.pop("audit after restart") == [AUDIT],
                    "Advisory audit changed after restart or a blocked write was audited as admitted")
        require(set(phase_observations) == set(cases), f"Mockup gate cases changed in {phase}")
        for name, (method, status, mode, outcome, reason, version) in cases.items():
            observed = phase_observations[name]
            require(observed["gate"].get("reason") == reason
                    and observed["gate"].get("expected_design_system_version") == version,
                    f"Mockup gate lost its typed reason or pinned version in {name}")
            require(observed["gate"]["mode"] == mode and observed["gate"]["outcome"] == outcome
                    and observed["method"] == method and observed["status"] == status
                    and observed["version_delta"] == int(status != 422)
                    and observed["mockups_delta"] == int(status == 201),
                    f"Unexpected installed Mockup gate outcome or persistence change in {name}")

    require(set(report["captures"]) == {"tagged", "lite"}, "Both installed editions must witness the mockup gate")
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        runners = fresh["runners"] if fresh else report["runners"]
        for proof in (*runners, *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, proof)
        captures = report["captures"]
        if fresh:
            require([proof["sha256"] for proof in runners] == [proof["sha256"] for proof in report["runners"]],
                    "Mockup gate replay runner provenance changed")
            verify_file(root, fresh["local_runner"])
            require(fresh["editions"].keys() == captures.keys(), "Mockup gate replay must cover both editions")
            for edition, run in fresh["editions"].items():
                require(verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Mockup gate replay exited unsuccessfully in {edition}")
                verify_file(root, run["log"])
                pids = set()
                for proof in run["process_logs"]:
                    content = verify_file(root, proof).read_bytes()
                    started = set(re.findall(rb"Started server process \[(\d+)\]", content))
                    stopped = set(re.findall(rb"Finished server process \[(\d+)\]", content))
                    require(len(started) == 1 and started == stopped, f"Mockup gate server did not shut down in {edition}")
                    pids.update(started)
                require(len(run["process_logs"]) == len(pids) == 2, f"Mockup gate replay missed a restart in {edition}")
                require({phase: proof["sha256"] for phase, proof in run["captures"].items()}
                        == {phase: proof["sha256"] for phase, proof in captures[edition].items()},
                        f"Mockup gate captures differ from the recorded digests in {edition}")
            captures = {edition: run["captures"] for edition, run in fresh["editions"].items()}
        for edition, phases in captures.items():
            require(set(phases) == set(CASES), f"Missing {edition} mockup gate captures")
            for phase, proof in phases.items():
                require(json.loads(verify_file(root, proof).read_bytes()) == observations[phase],
                        f"Installed {edition} mockup gate capture differs in {phase}")

    return {"paired_cases": sum(map(len, CASES.values())), "restart_cases_per_edition": len(CASES["restart"]),
            "blocked_writes_per_edition": 4, "advisory_audit_rows_per_edition": 1}
