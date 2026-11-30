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
from time import monotonic, sleep
from uuid import uuid4

RUN_ID=uuid4().hex[:8]

POLICY = {
    "mode": "advisory", "evidence_attestation": "preferred", "target_resolution": "advisory",
    "accepted_attestor_policy": "granular_permission", "minimum_trust": "single_attestation",
    "preflight_freshness_seconds": 1800, "overlap_policy": "warn",
    "observed_state_policy": "allow_dirty_attestation", "receipt_content": "metadata_only",
}
TARGET = board_path + "/cards/{card_id}/implementation-targets/{target_id}"
ROUTES = {kind: TARGET + f"/{kind}-receipts" for kind in ("resolution", "execution")}
TOOL_NAMES = {
    "okto_pulse_submit_implementation_target_execution_receipt",
    "okto_pulse_submit_implementation_target_resolution",
}
home = (root / "home").resolve(strict=True)
assert home.is_relative_to(root.resolve())
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)


def ready(port_file):
    deadline = monotonic() + 240
    while not port_file.exists() and monotonic() < deadline:
        sleep(.3)
    return json.loads(port_file.read_bytes())["origin"]


def agent(name):
    result = call(f"fixture.{name}", "POST", "/agents", data={"name": f"{name} {RUN_ID}"}, status=201, keep=False)
    return result["agent"]["id"], result["reveal_once_secret"]


def state(board):
    queries = {
        "resolution": (
            "SELECT id, board_id, target_id, target_revision, submitted_by "
            "FROM implementation_target_resolutions WHERE board_id = ? ORDER BY id",
            "implementation_target.resolution_submitted",
        ),
        "execution": (
            "SELECT id, board_id, card_id, target_id, target_revision, submitted_by "
            "FROM implementation_target_execution_records WHERE board_id = ? ORDER BY id",
            "implementation_target.execution_receipt_submitted",
        ),
    }
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=25) as reader:
        return {kind: {
            "rows": [list(row) for row in reader.execute(statement, (board,))],
            "events": [json.loads(row[0]) for row in reader.execute(
                "SELECT payload_json FROM domain_events WHERE board_id = ? AND event_type = ?",
                (board, event_type),
            )],
        } for kind, (statement, event_type) in queries.items()}


def observations_for(kind, fields, payload, key, outsider, *, restart=False):
    route = ROUTES[kind]
    stage = f"{kind}.{'restart' if restart else 'initial'}"
    for label, token, expected in (("no_key", None, 403), ("invalid_key", "synthetic-invalid-key", 401),
                                   ("unassigned_key", outsider, 404)):
        response = call(f"{stage}.{label}", "POST", route, fields=fields, data=payload, token=token, status=expected)
        if label == "no_key":
            assert response["detail"]["code"] == "code_investigation_actor_kind_required"
        elif label == "unassigned_key":
            assert response["detail"]["code"] == "not_found"
    before = state(fields["board_id"])
    assert len(before[kind]["rows"]) == int(restart), before
    assert len(before[kind]["events"]) == int(restart), before
    first = call(f"{stage}.assigned", "POST", route, fields=fields, data=payload, token=key, status=200)
    repeat = call(f"{stage}.repeat", "POST", route, fields=fields, data=payload, token=key, status=200)
    assert first["replayed"] is restart and repeat == {**first, "replayed": True}, (first, repeat)
    namespace = "resolution" if kind == "resolution" else "record"
    record = first[namespace]
    assert record["id"] and record["target_id"] == fields["target_id"]
    assert record["board_id"] == fields["board_id"]
    if kind == "execution":
        assert record["card_id"] == fields["card_id"]
    after = state(fields["board_id"])
    assert len(after[kind]["rows"]) == len(after[kind]["events"]) == 1, after
    assert after[kind]["rows"][0][0] == record["id"]
    event = after[kind]["events"][0]
    record_key = "resolution_id" if kind == "resolution" else "execution_record_id"
    assert event[record_key] == record["id"] and event["target_id"] == fields["target_id"]
    if restart:
        assert after == before
    return first


def run():
    global origin
    board = call("fixture.board", "POST", "/boards", data={"name": f"Optional target receipts audit {RUN_ID}"}, status=201)
    fields = {"board_id": remember("board", board["id"])}
    call("fixture.activate", "POST", board_path + "/runtime/activate", fields=fields, status=200)
    settings = call("fixture.policy", "PATCH", board_path, fields=fields,
                    data={"settings": {"code_traceability": POLICY}}, status=200)
    assert settings["settings"]["code_traceability"] == POLICY
    spec = call("fixture.spec", "POST", board_path + "/specs", fields=fields, status=201,
                data={"title": "Optional receipt fixture Spec", "delivery_context": "brownfield"})
    card = call("fixture.card", "POST", board_path + "/cards", fields=fields, status=201,
                data={"title": "Optional receipt fixture Task", "spec_id": spec["id"]})["card"]
    fields.update(spec_id=remember("spec", spec["id"]), card_id=remember("card", card["id"]))
    member_id, key = agent("Assigned receipt agent")
    _, outsider = agent("Unassigned receipt agent")
    call("fixture.assignment", "POST", "/agents/{agent_id}" + board_path,
         fields={**fields, "agent_id": member_id}, status=201, keep=False)
    card = call("fixture.card.before_target", "GET", "/cards/{card_id}", fields=fields, status=200)
    bound = capture(fields, key, "card", fields["card_id"], card["subject_version"], "binding")
    target = call("fixture.target", "POST", board_path + "/cards/{card_id}/implementation-targets",
                  fields=fields, status=200, data={
                      "source_ref": bound["source_ref"], "selector_kind": "file", "role": "modify",
                      "relative_path_hint": "src/module.py", "intent": "Record a fixture-only change.",
                      "expected_spec_version": spec["version"],
                  })["target"]
    fields["target_id"] = remember("target", target["id"])
    current = call("fixture.card.current", "GET", "/cards/{card_id}", fields=fields, status=200)
    resolution = capture(fields, key, "card", fields["card_id"], current["subject_version"],
                         "resolution", source=target["source_ref"])
    resolution_command = {
        "investigation_receipt_id": resolution["id"], "state": "resolved",
        "resolved_relative_path": "src/module.py", "resolved_language": "python", "confidence": 0.99,
        "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "target-resolution"},
        "agent_observed_at": resolution["observed_at"], "idempotency_key": "target-qa-resolution",
    }
    resolved = observations_for("resolution", fields, resolution_command, key, outsider)["resolution"]
    assert resolved["submitted_by"] == member_id
    current = call("fixture.card.resolved", "GET", "/cards/{card_id}", fields=fields, status=200)
    fresh = capture(fields, key, "card", fields["card_id"], current["subject_version"],
                    "execution", source=target["source_ref"])
    execution_command = {"result_investigation_receipt_id": fresh["id"], "disposition": "touched",
        "actual_relative_path": "src/module.py", "idempotency_key": "target-qa-execution",
        "justification": "Recorded the fixture-only target result."}
    written = observations_for("execution", fields, execution_command, key, outsider)["record"]
    assert written["submitted_by"] == member_id
    changed = call("execution.idempotency_conflict", "POST", ROUTES["execution"], fields=fields,
                   data={**execution_command, "justification": "Different fixture payload."},
                   token=key, status=409)
    checks["conflict_code"] = changed["detail"]["code"]
    with opener.open(origin + "/openapi.json", timeout=30) as connection:
        openapi = json.load(connection)
    checks["openapi_sha256"] = sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest()
    log = (root / "serve-1.log").read_bytes()
    mcp_url = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)[1].decode()
    with mcp_session(mcp_url, key) as session:
        tool_names = {item["name"] for item in session.rpc("tools/list", {})["tools"]}
    assert len(tool_names) == 19 and not tool_names & TOOL_NAMES
    checks["mcp"] = {"public_tools": len(tool_names), "receipt_tools_exposed": sorted(tool_names & TOOL_NAMES)}
    before_restart = state(fields["board_id"])
    (root / "restart").touch()
    origin = ready(root / "ready-2.json")
    for kind, command in (("resolution", resolution_command), ("execution", execution_command)):
        observations_for(kind, fields, command, key, outsider, restart=True)
    persisted = state(fields["board_id"])
    assert persisted == before_restart
    checks["persisted"] = persisted
    final_card = call("final.card", "GET", "/cards/{card_id}", fields=fields, status=200)
    assert final_card["subject_version"] == card["subject_version"] and final_card["status"] == card["status"]
    checks["card_status"] = final_card["status"]


try:
    run()
finally:
    write("target-receipts.json", {"cases": observations, "checks": checks, "identities": identities})

