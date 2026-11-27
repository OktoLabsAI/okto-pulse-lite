"""Verify the installed Test Card coverage policy through REST and MCP."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


POLICY = {
    "require_full_context_for_critical_actions": False,
    "skip_cognitive_consolidation": True,
    "missing_link_gate": "advisory",
    "delivery_evidence_gate": "advisory",
    "skip_test_coverage_global": False,
}
STATUSES = {
    "advisory_with_coverage": (False, "advisory", "fail"),
    "advisory_with_coverage_skipped": (True, "advisory", "skipped"),
    "blocking_with_coverage_skipped": (True, "blocking", "fail"),
}


def configure(api, board_id, policy):
    before = api("GET", f"/boards/{board_id}")["settings"]
    after = api("PATCH", f"/boards/{board_id}", {"settings": policy})["settings"]
    assert after == {**before, **policy}
    return after


def author(api):
    starter, = (board for board in api("GET", "/boards") if board["name"] == "My Board")
    second = api("POST", "/boards", {"name": "Test coverage control"}, expect=201)
    fixtures = {}
    for label, board_id in (("edited", starter["id"]), ("control", second["id"])):
        configure(api, board_id, POLICY)
        prefix = f"/boards/{board_id}"
        scenario_ids = [f"{label}-scenario-{index}-{uuid4().hex}" for index in range(2 if label == "edited" else 1)]
        scenarios = [{"id": identity, "title": f"Verify output {index + 1}",
                      "given": "A stored task", "when": "The operator opens its result",
                      "then": "The recorded result is visible", "status": "ready"}
                     for index, identity in enumerate(scenario_ids)]
        spec = api("POST", prefix + "/specs", {
            "title": "Test Card coverage policy",
            "delivery_context": "greenfield",
            "test_scenarios": scenarios,
        }, expect=201)
        assert spec["status"] == "draft"
        cards = []
        for index, identity in enumerate(scenario_ids):
            created = api("POST", prefix + "/cards", {
                "title": f"Verify result {index + 1}",
                "card_type": "test",
                "spec_id": spec["id"],
                "test_scenario_ids": [identity],
            }, expect=201)["card"]
            card_id = created["id"]
            assert card_read(api, card_id)["test_scenario_ids"] == [identity]
            for kind in ("architecture", "mockup"):
                api("POST", f"/resource-gate/card/{card_id}/not-applicable?board_id={board_id}", {
                    "resource_type": kind, "source_channel": "ui",
                    "justification": "The Test Card checks a stored result and needs no design resources.",
                })
            cards.append(dict(id=card_id, scenario_id=identity))
        fixtures[label] = dict(board_id=board_id, spec_id=spec["id"], cards=cards)
    agent = api("POST", "/agents", {"name": f"Test coverage verifier {uuid4().hex[:8]}"}, expect=201)
    for fixture in fixtures.values():
        api("POST", f"/agents/{agent['agent']['id']}/boards/{fixture['board_id']}", expect=201)
    return fixtures, agent["reveal_once_secret"]


def stage_specs(home, fixtures):
    # The installed contract under test starts at Test Card execution. Prepare
    # its unrelated planning prerequisite while the disposable server is down.
    database = home / "data" / "pulse.db"
    assert database.is_file() and database.parent.parent == home
    with sqlite3.connect(database) as conn:
        for fixture in fixtures.values():
            cursor = conn.execute(
                "UPDATE specs SET status = 'in_progress' WHERE id = ? AND board_id = ? AND status = 'draft'",
                (fixture["spec_id"], fixture["board_id"]),
            )
            assert cursor.rowcount == 1


def card_read(api, card_id):
    return api("GET", f"/cards/{card_id}")


def observation(api, mcp, fixture, card, *, policy, state="in_progress"):
    board, spec, card_id = fixture["board_id"], fixture["spec_id"], card["id"]
    skip, delivery, expected = STATUSES[policy]
    settings = api("GET", f"/boards/{board}")["settings"]
    assert (settings["skip_test_coverage_global"], settings["delivery_evidence_gate"]) == (skip, delivery)
    before = card_read(api, card_id)
    assert before["status"] == state
    rest = api("GET", f"/boards/{board}/specs/{spec}/scope-progress?card_id={card_id}")
    guide = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "test", "target_id": card_id})
    gate, = [item for item in guide["gates"] if item["id"] == "card.done.scope_progress"]
    assert rest["completion_gate"] == gate
    assert gate["result"] == expected
    assert gate["enabled"] == (expected != "skipped")
    assert gate["configuration"] == {
        "implementation_results_required": delivery == "blocking",
        "criterion_links_required": delivery == "blocking",
        "scenario_results_required": delivery == "blocking" or not skip,
    }
    validation = {"completed": 0, "total": 1, "percent": 0}
    assert rest["validation"] == guide["metrics"]["validation"] == validation
    items = [item for item in rest["items"] if item["kind"] == "scenario"]
    assert len(items) == 1 and items[0]["id"] == card["scenario_id"]
    assert items[0]["status"] == "not_run"
    assert items[0]["blocking"] == (expected == "fail")
    native_edge = None
    if state == "in_progress":
        transitions = api("GET", f"/boards/{board}/allowed-transitions?entity_type=card&entity_id={card_id}")
        native_edge, = [item for item in transitions["allowed_transitions"] if item["to_status"] == "done"]
        if expected == "fail":
            assert native_edge["blocked_reason"].startswith("scope_progress_incomplete:"), native_edge
        else:
            assert native_edge["blocked_reason"] is None, native_edge
        done_gate, = [
            item for item in guide["gates"]
            if item["id"] == f"card.done.{native_edge['gate']}" and item["origin"] != "lite_scope_progress"
        ]
        assert done_gate["result"] == ("fail" if expected == "fail" else "pass"), done_gate
        actions = guide["next_actions"]
        assert len(actions) == len(set(actions)) <= 3, actions
        if expected == "fail":
            assert "transition:done" not in actions and "report_scenario_result" in actions, actions
        else:
            assert actions[0] == "transition:done" and "report_scenario_result" in actions, actions
    assert card_read(api, card_id) == before
    native_transition = (
        {key: native_edge[key] for key in ("to_status", "gate", "blocked_reason")} if native_edge is not None else None
    )
    return {"status": before["status"], "gate": gate, "native_transition": native_transition,
            "scenario": items[0], "validation": validation, "transition_revision": guide["transition_revision"],
            "policy_revision": guide["policy_revision"], "recommended_actions": guide["next_actions"]}


def assert_same_completion(before, after):
    # The general guide recommends at most three actions across all edges.
    # Compare the Done gate, its scope and policy rather than unrelated advice.
    keys = ("status", "gate", "native_transition", "scenario", "validation", "transition_revision", "policy_revision")
    assert {key: before[key] for key in keys} == {key: after[key] for key in keys}


def complete(api, mcp, fixture, card, before, *, transport, allowed):
    identity = card["id"]
    path = f"/cards/{identity}"
    previous = card_read(api, identity)
    if transport == "rest":
        status = 200 if allowed else 409
        result = api("POST", path + "/move", {"status": "done"}, expect=status)
        if allowed:
            assert result["status"] == "done", result
        else:
            detail = result["detail"]
            assert detail["code"] == "scope_progress_incomplete", detail
            assert [item["kind"] for item in detail["details"]["pending"]] == ["scenario_not_run"], detail
        outcome = {"status": status, "decision": "done" if allowed else result["detail"]["code"]}
    else:
        result = mcp.rpc("tools/call", {
            "name": "pulse_transition",
            "arguments": {"board_id": fixture["board_id"], "entity_ref": {"type": "test", "id": identity},
                          "request_id": f"complete-{uuid4()}", "expected_revision": before["transition_revision"],
                          "action": "complete"},
        })
        payload = result["structuredContent"]
        if allowed:
            assert not result.get("isError") and payload["state"] == "done", payload
            outcome = {"decision": "done"}
        else:
            assert result.get("isError") and payload["error"]["code"] == "POLICY_BLOCKED", payload
            assert payload["error"]["details"]["reason"] == "scope_progress_incomplete", payload
            outcome = {"decision": payload["error"]["code"], "reason": payload["error"]["details"]["reason"]}
    current = card_read(api, identity)
    assert current["status"] == ("done" if allowed else "in_progress")
    if not allowed:
        assert previous == current
    outcome["status_after"] = current["status"]
    return outcome


def exercise(python, work):
    observations = {}
    with serve(python, work, 1) as (api, _):
        fixtures, key = author(api)
    print("Authored three Test Cards.", flush=True)
    stage_specs(work / "lite-home", fixtures)
    edited, control = fixtures["edited"], fixtures["control"]
    selected = (edited, edited["cards"][0])
    unchanged = (control, control["cards"][0])
    with serve(python, work, 2) as (api, mcp_url):
        for fixture in fixtures.values():
            for card in fixture["cards"]:
                state = api("POST", f"/cards/{card['id']}/move", {"status": "in_progress"})
                assert state["status"] == "in_progress", state
        print("Started three Test Cards.", flush=True)
        control_settings = api("GET", f"/boards/{control['board_id']}")["settings"]
        board_id = edited["board_id"]
        with mcp_session(mcp_url, key) as mcp:
            observations["initial"] = observation(api, mcp, *selected, policy="advisory_with_coverage")
            observations["initial_refusals"] = {
                mode: complete(api, mcp, *selected, observations["initial"], transport=mode, allowed=False)
                for mode in ("rest", "mcp")
            }
            observations["control"] = observation(api, mcp, *unchanged, policy="advisory_with_coverage")
            configure(api, board_id, {"skip_test_coverage_global": True})
            observations["coverage_skipped"] = observation(api, mcp, *selected, policy="advisory_with_coverage_skipped")
            configure(api, board_id, {"delivery_evidence_gate": "blocking"})
            observations["delivery_precedence"] = observation(api, mcp, *selected, policy="blocking_with_coverage_skipped")
            observations["blocking_refusals"] = {
                mode: complete(api, mcp, *selected, observations["delivery_precedence"], transport=mode, allowed=False)
                for mode in ("rest", "mcp")
            }
            final_settings = configure(api, board_id, {"delivery_evidence_gate": "advisory"})
            observations["before_restart"] = observation(api, mcp, *selected, policy="advisory_with_coverage_skipped")
            observations["control_after_edit"] = observation(api, mcp, *unchanged, policy="advisory_with_coverage")
            assert_same_completion(observations["control"], observations["control_after_edit"])
        assert api("GET", f"/boards/{control['board_id']}")["settings"] == control_settings
    print("Compared Advisory and Blocking before restart.", flush=True)
    with serve(python, work, 3) as (api, mcp_url), mcp_session(mcp_url, key) as mcp:
        assert api("GET", f"/boards/{edited['board_id']}")["settings"] == final_settings
        assert api("GET", f"/boards/{control['board_id']}")["settings"] == control_settings
        observations["after_restart"] = observation(api, mcp, *selected, policy="advisory_with_coverage_skipped")
        assert_same_completion(observations["before_restart"], observations["after_restart"])
        control_replayed = observation(api, mcp, *unchanged, policy="advisory_with_coverage")
        observations["control_after_restart"] = control_replayed
        assert_same_completion(observations["control"], control_replayed)
        observations["after_restart_control_refusal"] = complete(
            api, mcp, *unchanged, control_replayed, transport="mcp", allowed=False)
        completions = {}
        for mode, card in zip(("rest", "mcp"), edited["cards"], strict=True):
            before = observation(api, mcp, edited, card, policy="advisory_with_coverage_skipped")
            outcome = complete(api, mcp, edited, card, before, transport=mode, allowed=True)
            after = observation(api, mcp, edited, card, policy="advisory_with_coverage_skipped", state="done")
            assert after["validation"] == before["validation"] and after["scenario"] == before["scenario"]
            completions[mode] = {"transition": outcome, "after": after}
        observations["completions"] = completions
    return observations


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True, help="Python in the installed Lite environment")
    parser.add_argument("--wheel", type=Path, required=True, help="The wheel installed in that environment")
    parser.add_argument("--workdir", type=Path, required=True, help="A new directory for the disposable store")
    parser.add_argument("--report", type=Path, required=True, help="Path for the JSON verification report")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir()
    os.environ.update(
        OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
    )
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
        os.environ.pop(key, None)
    package = verify_installed_wheel(args.wheel.resolve(), ROOT, args.python.resolve())
    print("Installed package verified.", flush=True)
    observations = exercise(args.python.resolve(), work)
    proof = {"source_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
             "package": package, "scope": "Temporary Boards and Specs. Authoring and policy/transition edits use installed REST and MCP.",
             "fixture_preparation": "Only the two new Specs' statuses were prepared offline, to isolate Test Card admission.",
             "observations": observations,
             "server_log_sha256": [sha256((work / f"serve-{attempt}.log").read_bytes()).hexdigest()
                                  for attempt in (1, 2, 3)]}
    args.report.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print("Verified installed Test Card coverage, policy precedence, no false passes and restart.")

if __name__ == "__main__":
    main()
