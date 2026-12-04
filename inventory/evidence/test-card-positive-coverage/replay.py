"""Verify that a recorded scenario releases the required Test Card coverage gate."""
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

repo, work, python = (Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0, str(repo / "scripts"))

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_checklist_board_modes import binding_path, change_mode
from verify_lite_spec_dependency_gate import POLICY as START_POLICY, REVIEW
from verify_lite_test_card_coverage_policy import POLICY, card_read, complete, configure, observation

os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(key, None)

def write(name, data):
    (work / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def author(api):
    fixtures = {}
    agent = api("POST", "/agents", {"name": "Test Card outcome verifier"}, expect=201)
    for label, count in (("edited", 2), ("control", 1)):
        board = api("POST", "/boards", {"name": f"Required coverage {label}"}, expect=201)["id"]
        prefix = f"/boards/{board}"
        api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
        scenario_ids = [f"{label}_scenario_{index}" for index in range(count)]
        spec = api("POST", prefix + "/specs", {
            "title": "Retrieve a saved item", "delivery_context": "greenfield",
            "acceptance_criteria": [{"id": "ac_item", "text": "A saved item is visible"}],
            "test_scenarios": [
                {"id": identity, "title": f"Check item {index}", "status": "ready", "scenario_type": "integration",
                 "verification_method": "automated_test", "linked_criteria": ["ac_item"],
                 "given": "A saved item", "when": "The operator opens it", "then": "The saved item appears"}
                for index, identity in enumerate(scenario_ids)
            ],
        }, expect=201)
        assert spec["status"] == "draft"
        cards = []
        for identity in scenario_ids:
            card = api("POST", prefix + "/cards", {
                "title": "Verify the saved item", "card_type": "test",
                "spec_id": spec["id"], "test_scenario_ids": [identity],
            }, expect=201)["card"]
            for kind in ("architecture", "mockup"):
                api("POST", f"/resource-gate/card/{card['id']}/not-applicable?board_id={board}", {
                    "resource_type": kind, "source_channel": "ui",
                    "justification": "The fixture checks visibility of an existing item.",
                })
            cards.append({"id": card["id"], "scenario_id": identity})
        fixtures[label] = {"board_id": board, "spec_id": spec["id"], "cards": cards}
    return fixtures, agent["reveal_once_secret"]


def check_recorded_link(api, fixture, card):
    spec = api("GET", f"/specs/{fixture['spec_id']}")
    scenario, = [row for row in spec["test_scenarios"] if row["id"] == card["scenario_id"]]
    assert scenario["status"] == "ready" and card["id"] in scenario["linked_task_ids"]
    linked = card_read(api, card["id"])
    assert linked["status"] == "in_progress"
    assert linked["test_scenario_ids"] == [scenario["id"]]
    return scenario


def passed_scope(api, mcp, fixture, card, *, state="in_progress"):
    board, spec, card_id = fixture["board_id"], fixture["spec_id"], card["id"]
    guide = mcp.rpc("tools/call", {"name": "pulse_next", "arguments": {
        "board_id": board, "target_type": "test", "target_id": card_id,
    }})
    assert not guide.get("isError"), guide
    guide = guide["structuredContent"]
    gate, = [row for row in guide["gates"] if row["id"] == "card.done.scope_progress"]
    scope = api("GET", f"/boards/{board}/specs/{spec}/scope-progress?card_id={card_id}")
    assert scope["completion_gate"] == gate and gate["enabled"] is True and gate["result"] == "pass", scope
    assert gate["configuration"]["scenario_results_required"] is True
    assert scope["validation"] == guide["metrics"]["validation"] == {"completed": 1, "total": 1, "percent": 100}
    row, = [row for row in scope["items"] if row["kind"] == "scenario"]
    assert row["id"] == card["scenario_id"] and row["status"] == "passed" and row["blocking"] is False
    assert card_read(api, card_id)["status"] == state
    if state == "in_progress":
        native = api("GET", f"/boards/{board}/allowed-transitions?entity_type=card&entity_id={card_id}")
        edge, = [row for row in native["allowed_transitions"] if row["to_status"] == "done"]
        assert edge["blocked_reason"] is None and "transition:done" in guide["next_actions"]
    return {"gate": gate, "validation": scope["validation"], "scenario": row,
            "transition_revision": guide["transition_revision"], "policy_revision": guide["policy_revision"],
            "status": state}


with serve(python, work, 1) as (api, url):
    fixtures, key = author(api)
    authored, initial = {}, {}
    for label, fixture in fixtures.items():
        board, spec = fixture["board_id"], fixture["spec_id"]
        path = f"/specs/{spec}"
        configure(api, board, START_POLICY)
        binding = api("GET", binding_path(board), expect=(200, 422))
        revision = binding.get("expected_revision", 0)
        if not revision:
            assert binding["details"] == {"reason_code": "checklist_board_binding_missing"}
        change_mode(api, board, "off", revision)
        implementation = api("POST", f"/boards/{board}/cards", {
            "title": "Show the saved item", "card_type": "normal", "spec_id": spec,
        }, expect=201)["card"]["id"]
        for kind in ("architecture", "mockup"):
            api("POST", f"/resource-gate/card/{implementation}/not-applicable?board_id={board}", {
                "resource_type": kind, "source_channel": "ui",
                "justification": "The fixture checks visibility of an existing item.",
            })
        api("PATCH", path, {
            "functional_requirements": [{
                "id": "fr_item", "text": "Show a saved item", "linked_task_ids": [implementation],
                "verification": {"mode": "explicit", "required_profiles": ["functional"]},
                "implementation_plan": {"contributions": [{"card_id": implementation, "scope": "whole_requirement"}]},
            }],
            "acceptance_criteria": [{
                "id": "ac_item", "text": "A saved item is visible", "linked_task_ids": [implementation],
                "verification_profile": "functional",
                "requirement_links": [{"requirement_type": "functional_requirement", "requirement_id": "fr_item"}],
            }],
        })
        assert api("POST", path + "/move", {"status": "review"})["status"] == "review"
        assert api("POST", path + "/evaluations", REVIEW, expect=201)["success"]
        gate = api("GET", f"/boards/{board}/allowed-transitions?entity_type=spec&entity_id={spec}")
        edge, = [edge for edge in gate["allowed_transitions"] if edge["to_status"] == "in_progress"]
        print(label, edge, flush=True)
        assert edge["blocked_reason"] is None, edge
        authored[label] = api("POST", path + "/move", {"status": "in_progress"})["status"]
        assert authored[label] == "in_progress"
        initial[label] = configure(api, board, {**POLICY, "skip_test_evidence_global": False})
        for card in fixture["cards"]:
            assert api("POST", f"/cards/{card['id']}/move", {"status": "in_progress"})["status"] == "in_progress"
    with mcp_session(url, key) as mcp:
        before = {label: [observation(api, mcp, fixture, card, policy="advisory_with_coverage")
                          for card in fixture["cards"]] for label, fixture in fixtures.items()}
        control = fixtures["control"]
        denied = complete(api, mcp, control, control["cards"][0], before["control"][0],
                          transport="rest", allowed=False)
        released = fixtures["edited"]
        publications, passing = [], []
        for card in released["cards"]:
            scenario = check_recorded_link(api, released, card)
            scenario_path = f"/specs/{released['spec_id']}/scenarios/{scenario['id']}/status"
            rejected = api("PATCH", scenario_path, {"status": "passed"}, expect=422)
            assert rejected["detail"] == "verification_evidence_authenticated_result_required"
            assert check_recorded_link(api, released, card) == scenario
            guide = call_tool(mcp, "pulse_next", {
                "board_id": released["board_id"], "target_type": "test", "target_id": card["id"],
            })
            report = {"scenario_id": scenario["id"], "status": "passed", "validated_revision": guide["spec_revision"]}
            recorded = call_tool(mcp, "pulse_report_progress", {
                "board_id": released["board_id"], "card_id": card["id"], "request_id": f"report-{uuid4()}",
                "expected_revision": guide["revision"], "expected_spec_revision": guide["spec_revision"],
                "scenario_results": [report],
            })
            assert recorded["committed_results"] == {"criteria": [], "scenarios": [report]}, recorded
            passed = passed_scope(api, mcp, released, card)
            assert recorded["next"]["metrics"]["validation"] == passed["validation"]
            assert passed["policy_revision"] == guide["policy_revision"]
            publications.append({"refused_missing_evidence": rejected["detail"], "accepted": report})
            passing.append(passed)
    write("initial.json", {"original_stores_used": False, "native_spec_start": authored, "settings": initial,
                           "before": before, "control_refusal": denied, "fixtures": fixtures,
                           "publications": publications, "passing": passing})
    print("Test Cards refused completion and passed required coverage after MCP declared results.", flush=True)

with serve(python, work, 2) as (api, url), mcp_session(url, key) as mcp:
    for label, fixture in fixtures.items():
        assert api("GET", f"/boards/{fixture['board_id']}")["settings"] == initial[label]
    readback = [passed_scope(api, mcp, released, card) for card in released["cards"]]
    assert readback == passing
    control_after = observation(api, mcp, control, control["cards"][0], policy="advisory_with_coverage")
    assert control_after == before["control"][0]
    refusal = complete(api, mcp, control, control["cards"][0], control_after, transport="mcp", allowed=False)
    outcomes = {}
    for transport, card, current in zip(("rest", "mcp"), released["cards"], readback, strict=True):
        result = complete(api, mcp, released, card, current, transport=transport, allowed=True)
        after = passed_scope(api, mcp, released, card, state="done")
        assert after["validation"] == current["validation"] and after["gate"] == current["gate"]
        outcomes[transport] = {"transition": result, "after": after}

database, = (work / "lite-home").rglob("pulse.db")
assert database.resolve().is_relative_to(work)
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    integrity, = conn.execute("PRAGMA integrity_check").fetchone()
    assert integrity == "ok"
    persisted = {}
    for label, fixture in fixtures.items():
        state, scenarios = conn.execute("SELECT status, test_scenarios FROM specs WHERE id = ?", (fixture["spec_id"],)).fetchone()
        assert state == "in_progress"
        result_rows = json.loads(scenarios)
        persisted[label] = {row["id"]: {"status": row["status"], "evidence": row.get("evidence")}
                            for row in result_rows}
    for rows in persisted.values():
        assert all(row == {"status": "ready", "evidence": None} for row in rows.values())
    results = {item: json.loads(result)["status"] for item, result in conn.execute(
        "SELECT item_id, result FROM lite_progress_results WHERE spec_id = ? AND kind = 'scenario'", (released["spec_id"],)
    )}
    assert results == {item["accepted"]["scenario_id"]: "passed" for item in publications}
    result_count, = conn.execute("SELECT count(*) FROM lite_progress_results WHERE spec_id = ?", (control["spec_id"],)).fetchone()
    assert result_count == 0
write("restarted.json", {"restored": readback, "control": control_after, "refusal": refusal, "outcomes": outcomes,
                          "sqlite_integrity": integrity, "authored_scenarios": persisted, "declared_scenario_results": results})
print("Restart preserved both results. REST and MCP completed both gated Test Cards.", flush=True)


