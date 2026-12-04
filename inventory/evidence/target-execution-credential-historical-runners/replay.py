"""Replay traceability commands against the tagged and Lite installed services."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
import json
import re
import sys

root = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
baseline = sys.argv[1] == "baseline"
sys.path.insert(0, "D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5/scripts")
from verify_lite_board_settings_runtime import call_tool, mcp_session

def tagged_tool(token, operation, body):
    log = (root / "serve-1.log").read_bytes()
    url = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)[1].decode()
    with mcp_session(url, token) as session:
        result = call_tool(session, "okto_pulse_" + operation, body)
    assert result["outcome"] == "success", result
    print("mcp." + operation, "success", flush=True)
    return result["data"]
origin = json.loads((root / f"ready-{2 if phase == 'restart' else 1}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
opener = build_opener(ProxyHandler({}))
observations = {}
identities = {}
checks = {}
missing = "00000000-0000-4000-a000-000000000094"

def write(name, content):
    (root / name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def call(name, method, template, *, fields=None, data=None, query=None, token=None, status=None, keep=True):
    url = origin + "/api/v1" + template.format(**(fields or {}))
    if query:
        url += "?" + urlencode(query)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(url, None if data is None else json.dumps(data).encode(), headers, method=method)
    try:
        response = opener.open(req, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        body = json.loads(raw) if raw and "json" in response.headers.get("Content-Type", "") else None
        meta = {"method": method, "route": "/api/v1" + template, "status": response.status}
    if keep:
        observations[name] = {**meta, "body": body}
    print(name, meta["status"], flush=True)
    if status is not None:
        assert meta["status"] == status, (name, meta["status"], body)
    return body

board_path = "/boards/{board_id}"
spec_path = "/specs/{spec_id}"
start_path = board_path + "/code-investigations"
submit_path = start_path + "/{request_id}/receipts"
receipt_list_path = board_path + "/code-investigation-receipts"
projection_path = board_path + "/code-traceability-projection"
evidence_path = board_path + "/code-evidence/{evidence_id}"
disposition_path = board_path + spec_path + "/code-evidence/{evidence_id}/disposition"
receipt_path = receipt_list_path + "/{receipt_id}"
target_path = board_path + "/implementation-targets/{target_id}"
target_execution_path = board_path + "/cards/{card_id}/implementation-targets/{target_id}/execution-receipts"
submission_path = board_path + "/cards/{card_id}/human-submissions"

def remember(label, value):
    assert isinstance(value, str) and value
    identities[value] = label
    return value

def capture(fields, token, kind, subject, version, label, source=None):
    intent = {"subject_type": kind, "subject_id": subject, "expected_subject_version": version,
              "idempotency_key": f"start-{label}", "source_ref": source}
    if baseline:
        denied = call(f"{label}.request.agent_denied", "POST", start_path, fields=fields, token=token,
                      data=intent, status=403)
        assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
        started = tagged_tool(token, "start_code_investigation", {"board_id": fields["board_id"], **intent})
    else:
        started = call(f"fixture.{label}.request", "POST", start_path, fields=fields, token=token,
                       data=intent, status=201, keep=False)
    request = started["request"]
    request_id = remember(f"{label}.request", request["id"])
    assert "safe_excerpt" not in request["required_capabilities"]
    payload = {
        "contract_version": 2,
        "challenge_token": started["challenge_token"],
        "outcome": "evidence_applicable",
        "capabilities": request["required_capabilities"],
        "declared_revision": label,
        "source_identity_digest": "a"*64,
        "workspace_state": {
            "workspace_state_id": f"workspace-{label}", "declared_dirty": False,
            "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
            "manifest_digest": sha256(label.encode()).hexdigest(), "manifest_entry_count": 1,
        },
        "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": f"capture-{label}",
    }
    on_request = {**fields, "request_id": request_id}
    if baseline:
        denied = call(f"{label}.capture.agent_denied", "POST", submit_path, fields=on_request,
                      token=token, data=payload, status=403)
        assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
        tool_body = {"board_id": fields["board_id"], "request_id": request_id, **payload}
        result = tagged_tool(token, "submit_code_investigation_receipt", tool_body)
        repeated = tagged_tool(token, "submit_code_investigation_receipt", tool_body)
        observations[f"{label}.mcp_capture"] = {"tool": "okto_pulse_submit_code_investigation_receipt", "body": result}
        observations[f"{label}.mcp_replay"] = {"tool": "okto_pulse_submit_code_investigation_receipt", "body": repeated}
    else:
        denied = call(f"{label}.capture.human_denied", "POST", submit_path, fields=on_request,
                      data=payload, status=403)
        assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
        invalid = call(f"{label}.invalid_challenge", "POST", submit_path, fields=on_request, token=token,
                       data={**payload, "challenge_token": "invalid" + payload["challenge_token"][7:]}, status=409)
        assert invalid["detail"]["code"] == "code_investigation_challenge_invalid"
        result = call(f"{label}.capture", "POST", submit_path, fields=on_request, token=token, data=payload, status=201)
        repeated = call(f"{label}.replay", "POST", submit_path, fields=on_request, token=token, data=payload, status=201)
    receipt = result["receipt"]
    remember(f"{label}.receipt", receipt["id"])
    remember(f"{label}.source", receipt["source_ref"])
    assert repeated["receipt"] == receipt
    return receipt


import sqlite3

POLICY = {
    "mode": "advisory", "evidence_attestation": "preferred", "target_resolution": "advisory",
    "accepted_attestor_policy": "granular_permission", "minimum_trust": "single_attestation",
    "preflight_freshness_seconds": 1800, "overlap_policy": "warn",
    "observed_state_policy": "allow_dirty_attestation", "receipt_content": "metadata_only",
}
TOOL = "okto_pulse_submit_implementation_target_execution_receipt"
EXPECTED_DENIAL = "code_investigation_actor_kind_required"
home = (root / "home").resolve(strict=True)
assert home.is_relative_to(root.resolve())
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)

def mcp_url(which):
    log = (root / f"serve-{which}.log").read_bytes()
    return re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)[1].decode()

def keys():
    created = call("fixture.agent", "POST", "/agents", data={"name": "Execution credential fixture"},
                   status=201, keep=False)
    return created["agent"]["id"], created["reveal_once_secret"]

def assignment(fields, agent):
    call("fixture.assignment", "POST", "/agents/{agent_id}" + board_path,
         fields={**fields, "agent_id": agent}, status=201, keep=False)

def ledger(fields):
    with sqlite3.connect(db, timeout=25) as conn:
        records = conn.execute(
            """SELECT id, board_id, card_id, target_id, target_revision, result_investigation_receipt_id,
                      disposition, source_ref, result_declared_revision, result_workspace_state_id,
                      actual_relative_path, submitted_by, payload_sha256, idempotency_key
                 FROM implementation_target_execution_records WHERE board_id = ? ORDER BY id""",
            (fields["board_id"],)).fetchall()
        table, = conn.execute("SELECT name FROM sqlite_master WHERE name = 'domain_events'").fetchone()
        assert table == "domain_events"
        events = conn.execute(
            """SELECT payload_json FROM domain_events
                WHERE board_id = ? AND event_type = 'implementation_target.execution_receipt_submitted'""",
            (fields["board_id"],)).fetchall()
    return {"rows": [list(row) for row in records], "events": [json.loads(event[0]) for event in events]}

def deny(label, fields, intent, token):
    for kind, credential in (("no_key", None), ("unrecognized_key", "synthetic-invalid-key"),
                             ("assigned_key", token)):
        result = call(f"{label}.rest.{kind}", "POST", target_execution_path, fields=fields,
                      data=intent, token=credential, status=403)
        assert result["detail"]["code"] == EXPECTED_DENIAL, result

def exercise():
    board = call("fixture.board", "POST", "/boards", data={"name": "Execution receipt credential replay"},
                 status=201)
    fields = {"board_id": remember("board", board["id"])}
    call("fixture.activate", "POST", board_path + "/runtime/activate", fields=fields, status=200)
    configured = call("fixture.policy", "PATCH", board_path, fields=fields,
                      data={"settings": {"code_traceability": POLICY}}, status=200)
    assert configured["settings"]["code_traceability"] == POLICY
    spec = call("fixture.spec", "POST", board_path + "/specs", fields=fields,
                data={"title": "Disposable execution receipt Spec", "delivery_context": "brownfield"},
                status=201)
    card = call("fixture.card", "POST", board_path + "/cards", fields=fields,
                data={"title": "Disposable target execution", "spec_id": spec["id"]}, status=201)["card"]
    fields.update(spec_id=remember("spec", spec["id"]), card_id=remember("card", card["id"]))
    agent, token = keys()
    remember("agent", agent)
    assignment(fields, agent)
    current = call("fixture.card.before_target", "GET", "/cards/{card_id}", fields=fields, status=200)
    initial = capture(fields, token, "card", fields["card_id"], current["subject_version"], "binding")
    target = call("fixture.target", "POST", board_path + "/cards/{card_id}/implementation-targets",
                  fields=fields, status=200, data={
                      "source_ref": initial["source_ref"], "selector_kind": "file", "role": "modify",
                      "relative_path_hint": "src/module.py", "intent": "Record a fixture-only change.",
                      "expected_spec_version": spec["version"],
                  })["target"]
    fields["target_id"] = remember("target", target["id"])
    state = call("fixture.card.current", "GET", "/cards/{card_id}", fields=fields, status=200)
    fresh = capture(fields, token, "card", fields["card_id"], state["subject_version"],
                    "execution", source=target["source_ref"])
    intent = {"result_investigation_receipt_id": fresh["id"], "disposition": "touched",
              "actual_relative_path": "src/module.py", "idempotency_key": "execution-credential-replay",
              "justification": "Recorded the fixture-only target result."}
    before = ledger(fields)
    assert before == {"rows": [], "events": []}, before
    deny("initial", fields, intent, token)
    denied = ledger(fields)
    assert before == denied
    with mcp_session(mcp_url(1), token) as session:
        names = {item["name"] for item in session.rpc("tools/list", {})["tools"]}
        checks["mcp_exposure"] = {"tool_registered": TOOL in names, "tool_count": len(names)}
        assert (TOOL in names) is baseline, checks["mcp_exposure"]
        if not baseline:
            assert len(names) == 19
        if baseline:
            command = {key: fields[key] for key in ("board_id", "card_id", "target_id")} | intent
            first = call_tool(session, TOOL, command)
            replay = call_tool(session, TOOL, command)
            assert first["outcome"] == replay["outcome"] == "success", (first, replay)
            result = first["data"]
            record = result["record"]
            assert result["replayed"] is False and replay["data"] == {**result, "replayed": True}
            assert record["submitted_by"] == agent and record["target_id"] == fields["target_id"]
            assert record["card_id"] == fields["card_id"] and record["result_investigation_receipt_id"] == fresh["id"]
            checks["tagged_tool"] = {"initial": result, "replay": replay["data"]}
    after = ledger(fields)
    if baseline:
        assert len(after["rows"]) == len(after["events"]) == 1, after
        assert after["rows"][0][0] == checks["tagged_tool"]["initial"]["record"]["id"]
        assert after["events"][0]["execution_record_id"] == after["rows"][0][0]
    else:
        assert after == denied
    write("state.json", {"fields": fields, "intent": intent, "after": after})

def restart():
    saved = json.loads((root / "state.json").read_bytes())
    fields, intent = (saved[key] for key in ("fields", "intent"))
    agent, token = keys()
    assignment(fields, agent)
    deny("restart", fields, intent, token)
    after = ledger(fields)
    assert after == saved["after"]
    checks["persisted"] = after
    checks["card"] = {key: value for key, value in call(
        "restart.card", "GET", "/cards/{card_id}", fields=fields, status=200).items()
        if key in ("id", "status", "subject_version", "conclusions")}

try:
    (exercise if phase == "initial" else restart)()
finally:
    write(f"execution-{phase}.json", {"cases": observations, "checks": checks, "identities": identities})


