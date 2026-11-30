"""Compare the Bug Learning closeout policy in two installed local editions."""
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parent
edition, phase = sys.argv[1:]
directory = root / edition
home = (directory / "home").resolve(strict=True)
assert home.is_relative_to(root)
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)
origin = json.loads((directory / f"ready-{phase}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
opener = build_opener(ProxyHandler({}))
if edition == "lite":
    sys.path.insert(0, "D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5/scripts")
    from verify_lite_board_settings_runtime import call_tool, mcp_session
record = {}
precondition = "valid_durable_learning_capture"
initial_settings = {
    "bug_learning_closeout": "blocking", "require_task_validation": False,
    "require_test_task_for_bug": False, "require_full_context_for_critical_actions": False,
    "impact_evidence_mode": "off", "missing_link_gate": "advisory",
}
completion = {
    "status": "done", "conclusion": "Verified the correction on the disposable Bug.",
    "completeness": 100, "completeness_justification": "Completed the synthetic correction.",
    "drift": 0, "drift_justification": "The correction stayed within the fixture scope.",
}

def call(method, path, payload=None, query=None):
    url = origin + "/api/v1" + path + ("?" + urlencode(query) if query else "")
    request = Request(url, None if payload is None else json.dumps(payload).encode(),
                      {"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(request, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw and "json" in response.headers.get("Content-Type", "") else None

def required(method, path, status, payload=None, query=None):
    code, data = call(method, path, payload, query)
    assert code == status, (method, path, code, data)
    return data

def policy(board):
    return required("GET", f"/boards/{board}", 200)["settings"]["bug_learning_closeout"]

def prepare(label):
    board = required("POST", "/boards", 201, {"name": "Bug Learning fixture " + label})["id"]
    required("POST", f"/boards/{board}/runtime/activate", 200)
    config = required("PATCH", f"/boards/{board}", 200, {"settings": initial_settings})
    assert config["settings"]["bug_learning_closeout"] == policy(board) == "blocking"
    spec = required("POST", f"/boards/{board}/specs", 201,
                    {"title": "Synthetic source Spec", "delivery_context": "greenfield"})["id"]
    origin_task = required("POST", f"/boards/{board}/cards", 201, {
        "title": "Synthetic origin Task", "spec_id": spec,
    })["card"]["id"]
    with sqlite3.connect(db, timeout=25) as conn:
        assert conn.execute("UPDATE specs SET status = 'in_progress' WHERE id = ?", (spec,)).rowcount == 1
        assert conn.execute("UPDATE cards SET status = 'done' WHERE id = ?", (origin_task,)).rowcount == 1
    bug = required("POST", f"/boards/{board}/cards", 201, {
        "title": "Synthetic Bug", "card_type": "bug", "origin_task_id": origin_task,
        "spec_id": spec, "severity": "minor", "expected_behavior": "Keep the note intact.",
        "observed_behavior": "Synthetic note changed.",
    })["card"]["id"]

    # Recreate an existing source shape from before Spec links were required
    # on creation, so independent Spec delivery does not mask this Board gate.
    with sqlite3.connect(db, timeout=25) as conn:
        assert conn.execute("UPDATE cards SET spec_id = NULL, status = 'validation' WHERE id = ?", (bug,)).rowcount == 1
        assert conn.execute("UPDATE cards SET spec_id = NULL, status = 'done' WHERE id = ?", (origin_task,)).rowcount == 1
    for kind in ("architecture", "mockup"):
        status, detail = call("POST", f"/resource-gate/card/{bug}/not-applicable", {
            "resource_type": kind, "source_channel": "api", "justification": "The synthetic text correction uses no such resource.",
        }, {"board_id": board})
        print(label, "resource", kind, status, detail.get("detail") if isinstance(detail, dict) else detail, flush=True)
        assert status == 200, (kind, status, detail)
    return {"board": board, "bug": bug}

def guide(board, bug, gate_name, prereqs):
    new = required("POST", "/agents", 201, {"name": "Bug Learning policy replay agent"})
    secret = new["reveal_once_secret"]
    agent_id = new["agent"]["id"]
    required("POST", f"/agents/{agent_id}/boards/{board}", 201)
    data = (directory / f"serve-{phase}.log").read_bytes()
    mcp_url = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", data)[1].decode()
    with mcp_session(mcp_url, secret) as session:
        result = call_tool(session, "pulse_next", {"board_id": board, "target_type": "bug", "target_id": bug})
    assert "gates" in result, result
    gate, = [gate for gate in result["gates"] if gate["id"] == f"card.done.{gate_name}"]
    assert gate["configuration"]["preconditions"] == prereqs
    return {"id": gate["id"], "preconditions": prereqs, "result": gate["result"]}

def evidence(label, ids, expected_policy):
    board, bug = (ids[key] for key in ("board", "bug"))
    assert policy(board) == expected_policy
    path = f"/cards/{bug}"
    before = required("GET", path, 200)
    preview = required("GET", f"/boards/{board}/allowed-transitions", 200,
                       query={"entity_type": "card", "entity_id": bug})
    print(label, "targets", [edge["to_status"] for edge in preview["allowed_transitions"]], flush=True)
    done, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "done"]
    assert (precondition in done["preconditions"]) == (expected_policy == "blocking"), done
    mcp = guide(board, bug, done["gate"], done["preconditions"]) if edition == "lite" else None
    status, response = call("POST", path + "/move", completion)
    detail = response.get("detail") if isinstance(response, dict) else response
    print(label, "outcome", expected_policy, done["blocked_reason"], status, detail, flush=True)
    after = required("GET", path, 200)
    if expected_policy == "blocking":
        assert status == 409 and detail["code"] == "bug_learning_capture_required", (status, detail)
        assert {key: after[key] for key in ("status", "conclusions", "subject_version")} == {
            key: before[key] for key in ("status", "conclusions", "subject_version")
        }
    else:
        assert status == 200 and after["status"] == "done", (status, detail)
        assert len(after["conclusions"] or []) == 1
        assert after["conclusions"][0]["text"] == completion["conclusion"]
    expected_state = (after["status"], len(after["conclusions"] or []))
    record[label] = {"policy": expected_policy, "has_learning_precondition": precondition in done["preconditions"],
                     "rest_http": status, "rest_code": detail["code"] if detail else None,
                     "preview_reason": done["blocked_reason"], "guide": mcp,
                     "after": {"status": expected_state[0], "conclusions": expected_state[1]}}

def save(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

fixtures_path = directory / "fixtures.json"
try:
    if phase == "1":
        fixtures = (json.loads(fixtures_path.read_bytes()) if fixtures_path.exists()
                    else {label: prepare(label) for label in ("edited", "control")})
        save(fixtures_path, fixtures)
        for label, ids in fixtures.items():
            evidence(label, ids, "blocking")
        edited = fixtures["edited"]["board"]
        patch = f"/boards/{edited}"
        status, _ = call("PATCH", patch, {"settings": {"bug_learning_closeout": "unrecognized"}})
        assert status == 422 and policy(edited) == "blocking"
        changed = required("PATCH", patch, 200, {"settings": {"bug_learning_closeout": "advisory"}})
        assert changed["settings"]["bug_learning_closeout"] == policy(edited) == "advisory"
        assert policy(fixtures["control"]["board"]) == "blocking"
        record["edit"] = {"invalid_http": 422, "edited": "advisory", "control": "blocking"}
    else:
        fixtures = json.loads(fixtures_path.read_bytes())
        evidence("edited", fixtures["edited"], "advisory")
        evidence("control", fixtures["control"], "blocking")
        board = fixtures["control"]["board"]
        edited = required("PATCH", f"/boards/{board}", 200,
                          {"settings": {"skip_cognitive_consolidation": True}})
        assert edited["settings"]["skip_cognitive_consolidation"] is True
        evidence("control_with_cognitive_skip", fixtures["control"], "blocking")
finally:
    save(directory / f"observed-{phase}.json", record)

