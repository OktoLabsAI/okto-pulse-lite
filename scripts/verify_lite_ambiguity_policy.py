"""Verify native ambiguity decisions and their public projection on an installed wheel."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


KINDS = {"ideation": "evaluating", "refinement": "review"}
COMMON = {"require_full_context_for_critical_actions": False,
          "skip_cognitive_consolidation": True, "design_system_gate_mode": "off"}


def settings(maximum: int, *, enabled: bool) -> dict:
    return {**{f"max_{kind}_ambiguity": maximum for kind in KINDS},
            **{f"require_{kind}_ambiguity_gate": enabled for kind in KINDS}}


def configure(api, board: str, policy: dict) -> None:
    observed = api("PATCH", f"/boards/{board}", {"settings": policy})["settings"]
    assert {key: observed[key] for key in policy} == policy, observed


def fixture(api, board: str) -> dict:
    configure(api, board, {**COMMON, **settings(3, enabled=False)})

    def idea(title: str) -> str:
        return api("POST", f"/boards/{board}/ideations", {
            "title": title, "description": "Update a visible status label.",
        }, expect=201)["id"]

    def mark_resources(kind: str, identity: str) -> None:
        for resource in ("architecture", "mockup"):
            api("POST", f"/resource-gate/{kind}/{identity}/not-applicable?board_id={board}", {
                "resource_type": resource, "source_channel": "ui",
                "justification": "The fixture changes only a status label.",
            })

    parent = idea("Ambiguity assessment parent")
    mark_resources("ideation", parent)
    parent_path = f"/ideations/{parent}/move"
    api("POST", parent_path, {"status": "evaluating"})
    api("POST", parent_path, {"status": "done"})
    children = {
        "ideation": idea("Status label change"),
        "refinement": api("POST", f"/ideations/{parent}/refinements", {
            "title": "Status label change",
            "in_scope": ["Update the label."],
            "delivery_context": "greenfield",
            "ideation_id": parent,
        }, expect=201)["id"],
    }
    for kind, identity in children.items():
        mark_resources(kind, identity)
        api("POST", f"/{kind}s/{identity}/move", {"status": KINDS[kind]})
    return children


def assess(api, subject: str) -> str:
    state = api("GET", subject)
    return api("POST", subject + "/quality-assessments", {
        "assessment_kind": "ambiguity",
        "idempotency_key": f"status-label-assessment-{state['id']}",
        "expected_head_revision": 0,
        "expected_subject_version": state["version"],
        "expected_subject_edition": state["edition"],
        "assessment": {
            "score": 4,
            "summary": "The new status label is unspecified.",
            "findings": [{
                "finding_key": "name-label", "category_code": "interaction_ux_flow",
                "severity": "medium", "confidence": 0.95, "deterministic": False,
                "title": "The exact replacement label is unspecified",
                "detail": "The title does not specify the replacement text.",
                "anchor": {"anchor_type": "field", "anchor_ref": "title"},
            }],
        },
    }, expect=201)["result_id"]


def pair(api, mcp, board: str, subjects: dict, policy: dict, reason: str, result: str, *,
         receipts: dict | None = None) -> dict:
    stored = api("GET", f"/boards/{board}")["settings"]
    assert {key: stored[key] for key in policy} == policy
    observations = {}
    for kind, identity in subjects.items():
        subject = f"/{kind}s/{identity}"
        state = api("GET", subject)
        guide = call_tool(mcp, "pulse_next", {
            "board_id": board, "target_type": kind, "target_id": identity,
        })
        gate, = [item for item in guide["gates"] if item["id"] == f"{kind}.done.ambiguity"]
        enabled = policy[f"require_{kind}_ambiguity_gate"]
        maximum = policy[f"max_{kind}_ambiguity"]
        assert gate == {
            "id": f"{kind}.done.ambiguity", "origin": "core_ambiguity_gate_v1",
            "enabled": enabled, "severity": "blocking" if enabled else "advisory",
            "scope": {"id": identity, "type": kind}, "revision": state["version"],
            "evaluation_reason": gate["evaluation_reason"], "result": result,
            "configuration": {"maximum_score": maximum, "reason_code": reason},
        }, gate
        assert gate["evaluation_reason"]
        assert ("transition:done" in guide["next_actions"]) == (result != "fail"), guide["next_actions"]
        if receipts:
            current = api("GET", subject + "/quality-assessments/current?assessment_kind=ambiguity")
            assert current["receipt"]["id"] == receipts[kind]
            assert current["gate_preview"]["reason_code"] == reason, current["gate_preview"]
        observations[kind] = {"gate": gate, "status": state["status"], "edition": state["edition"]}
    return observations


def finish(api, subjects: dict, *, allowed: bool) -> dict:
    results = {}
    for kind, identity in subjects.items():
        path = f"/{kind}s/{identity}"
        before = api("GET", path)
        assert before["status"] == KINDS[kind]
        movement = api("POST", path + "/move", {"status": "done"}, expect=200 if allowed else 400)
        after = api("GET", path)
        assert after["edition"] == before["edition"]
        if allowed:
            assert after["status"] == "done", movement
        else:
            assert after["status"] == before["status"] and after["version"] == before["version"]
            assert "score 4 exceeds configured max 3" in json.dumps(movement), movement
        results[kind] = {"before": before["status"], "after": after["status"], "response": movement.get("detail")}
    return results


def exercise(python: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=False)
    strict_policy, tolerant_policy = (settings(maximum, enabled=True) for maximum in (3, 4))
    with serve(python, work, 1) as (api, url):
        strict, = api("GET", "/boards")
        tolerant = api("POST", "/boards", {"name": "Ambiguity tolerance control"}, expect=201)
        strict_id, tolerant_id = strict["id"], tolerant["id"]
        strict_subjects, tolerant_subjects = (fixture(api, identity) for identity in (strict_id, tolerant_id))
        agent = api("POST", "/agents", {"name": "Ambiguity policy verifier"}, expect=201)
        for identity in (strict_id, tolerant_id):
            api("POST", f"/agents/{agent['agent']['id']}/boards/{identity}", expect=201)
        credential = agent["reveal_once_secret"]
        configure(api, strict_id, strict_policy)
        configure(api, tolerant_id, tolerant_policy)
        with mcp_session(url, credential) as mcp:
            tool_catalog = mcp.rpc("tools/list", {})["tools"]
            resource_catalog = mcp.rpc("resources/list", {})["resources"]
            assert len(tool_catalog) == 19 and len(resource_catalog) == 8
            missing = pair(api, mcp, strict_id, strict_subjects, strict_policy, "ambiguity_assessment_missing", "fail")
            strict_receipts = {kind: assess(api, f"/{kind}s/{identity}") for kind, identity in strict_subjects.items()}
            tolerant_receipts = {kind: assess(api, f"/{kind}s/{identity}") for kind, identity in tolerant_subjects.items()}
            blocked = pair(api, mcp, strict_id, strict_subjects, strict_policy,
                           "ambiguity_score_exceeds_threshold", "fail", receipts=strict_receipts)
            ready = pair(api, mcp, tolerant_id, tolerant_subjects, tolerant_policy,
                         "ambiguity_gate_ready", "pass", receipts=tolerant_receipts)
        refused = finish(api, strict_subjects, allowed=False)
        disabled_policy = settings(3, enabled=False)
        configure(api, strict_id, disabled_policy)

    with serve(python, work, 2) as (api, url):
        with mcp_session(url, credential) as mcp:
            disabled = pair(api, mcp, strict_id, strict_subjects, disabled_policy,
                            "ambiguity_gate_disabled", "skipped", receipts=strict_receipts)
            control = pair(api, mcp, tolerant_id, tolerant_subjects, tolerant_policy,
                           "ambiguity_gate_ready", "pass", receipts=tolerant_receipts)
            assert control == ready
        completed = {
            "disabled": finish(api, strict_subjects, allowed=True),
            "control": finish(api, tolerant_subjects, allowed=True),
        }
    return {"public_catalog": {"tools": len(tool_catalog), "resources": len(resource_catalog)},
            "missing": missing, "blocked": blocked, "ready": ready, "refused": refused,
            "disabled_after_restart": disabled, "control_after_restart": control, "completed": completed}


def exercise_independent_controls(python: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=False)
    strict = settings(3, enabled=True)
    with serve(python, work, 1) as (api, _):
        first, = api("GET", "/boards")
        second = api("POST", "/boards", {"name": "Refinement ambiguity control"}, expect=201)
        agent = api("POST", "/agents", {"name": "Independent ambiguity policy verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        fixtures = {}
        for disabled, board in zip(KINDS, (first["id"], second["id"]), strict=True):
            subjects = fixture(api, board)
            receipts = {kind: assess(api, f"/{kind}s/{identity}") for kind, identity in subjects.items()}
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            configure(api, board, strict)
            initially_refused = finish(api, subjects, allowed=False)
            switch = {f"require_{disabled}_ambiguity_gate": False}
            configure(api, board, switch)
            fixtures[disabled] = board, subjects, receipts, initially_refused, strict | switch

    observations = {}
    with serve(python, work, 2) as (api, url):
        with mcp_session(url, credential) as mcp:
            for disabled, (board, subjects, receipts, initially_refused, policy) in fixtures.items():
                active, = KINDS.keys() - {disabled}
                bypassed_subject = {disabled: subjects[disabled]}
                active_subject = {active: subjects[active]}
                bypassed = pair(api, mcp, board, bypassed_subject, policy,
                                "ambiguity_gate_disabled", "skipped", receipts=receipts)
                blocked = pair(api, mcp, board, active_subject, policy,
                               "ambiguity_score_exceeds_threshold", "fail", receipts=receipts)
                still_refused = finish(api, active_subject, allowed=False)
                bypassed_move = finish(api, bypassed_subject, allowed=True)
                threshold = {f"max_{active}_ambiguity": 4}
                configure(api, board, threshold)
                observations[disabled] = {
                    "board": board, "initially_refused": initially_refused, "policy_after_first_restart": policy,
                    "bypassed": bypassed, "blocked": blocked,
                    "still_refused": still_refused, "bypassed_move": bypassed_move,
                    "policy_after_second_restart": policy | threshold,
                }

    with serve(python, work, 3) as (api, url):
        with mcp_session(url, credential) as mcp:
            for disabled, (board, subjects, receipts, _, _) in fixtures.items():
                active, = KINDS.keys() - {disabled}
                active_subject = {active: subjects[active]}
                observation = observations[disabled]
                observation["ready"] = pair(
                    api, mcp, board, active_subject, observation["policy_after_second_restart"],
                    "ambiguity_gate_ready", "pass", receipts=receipts,
                )
                observation["threshold_move"] = finish(api, active_subject, allowed=True)
    return {"independent_controls": observations}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--independent-controls", action="store_true")
    args = parser.parse_args()
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    python = Path(sys.executable)
    wheel = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    run = exercise_independent_controls if args.independent_controls else exercise
    report = run(python, args.workdir.resolve())
    report["wheel"] = wheel
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Verified native ambiguity thresholds and public gate states before and after restart")


if __name__ == "__main__":
    main()
