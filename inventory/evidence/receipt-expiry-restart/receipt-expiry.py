"""Exercise receipt expiry and Code Evidence admission on restarted installed editions."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
tagged = edition == "tagged"
sys.path[:0] = [str(repo / "inventory/evidence/card-spec-historical-runners"), str(repo / "scripts")]
from stage_replay import opener, serve, write_json
from verify_lite_board_settings_runtime import mcp_session

directory.mkdir()
home = directory / "home"
assert home.resolve().is_relative_to(directory.resolve()) and not home.exists()
runtime = "baseline" if tagged else "lite"
FIELD = "preflight_freshness_seconds"
LONG, SHORT = 1800, 60

def api(method, path, body=None, *, credential=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if credential:
        headers["Authorization"] = f"Bearer {credential}"
    req = Request(origin + "/api/v1" + path, method=method, headers=headers,
                  data=None if body is None else json.dumps(body).encode())
    try:
        resp = opener.open(req, timeout=60)
    except HTTPError as error:
        resp = error
    with resp:
        raw = resp.read()
        data = json.loads(raw) if raw else None
        assert resp.status == expected, (method, path, resp.status, expected, data.get("detail") if isinstance(data, dict) else None)
        return data

def native(operation, board, path, body, *, req_id=None, failure=None):
    if not tagged:
        result = api("POST", path, body, credential=credential, expected=409 if failure else 201)
        if failure:
            assert result["detail"]["code"] == failure, result["detail"]
        return result
    endpoint = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)",
                         (directory / f"serve-{phase}.log").read_bytes())
    assert endpoint
    args = {"board_id": board, **body}
    if req_id:
        args["request_id"] = req_id
    if "selector" in args:
        selector = args.pop("selector")
        args.update(selector_kind=selector["kind"], relative_path=selector["relative_path"])
    with mcp_session(endpoint[1].decode(), credential) as session:
        result = session.rpc("tools/call", {"name": "okto_pulse_" + operation, "arguments": args})["structuredContent"]
    if failure:
        assert result["outcome"] == "error" and result["error_code"] == failure, (operation, result.get("error_code"))
        return {"detail": {"code": result["error_code"]}}
    assert result["outcome"] == "success", (operation, result.get("error_code"))
    return result["data"]

def board_settings(board):
    return api("GET", f"/boards/{board}")["settings"]

def save_window(board, seconds):
    before = board_settings(board)
    updated = {**before["code_traceability"], FIELD: seconds}
    saved = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": updated}})["settings"]
    assert saved == {**before, "code_traceability": updated}, (before["code_traceability"], saved["code_traceability"])
    assert board_settings(board) == saved
    return saved

def timestamp(value):
    return datetime.fromisoformat(value)

def state_of(board, receipt):
    result = api("GET", f"/boards/{board}/code-investigation-receipts/{receipt['id']}", credential=credential)
    assert result["receipt"] == receipt
    return result["currentness"]

def issue(label, board, spec, seconds, previous=None):
    investigation = f"/boards/{board}/code-investigations"
    start = {"subject_type": "spec", "subject_id": spec["id"], "expected_subject_version": spec["version"],
             "idempotency_key": "freshness-request-" + label, "source_ref": previous["source_ref"] if previous else None}
    opened = native("start_code_investigation", board, investigation, start)
    req = opened["request"]
    workspace = "freshness-workspace-" + label
    payload = {"contract_version": 2, "challenge_token": opened["challenge_token"], "outcome": "evidence_applicable",
               "capabilities": req["required_capabilities"], "declared_revision": label,
               "source_identity_digest": "a" * 64,
               "workspace_state": {"workspace_state_id": workspace, "declared_dirty": False,
                                   "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
                                   "manifest_digest": sha256(label.encode()).hexdigest(), "manifest_entry_count": 1},
               "tooling": {"tool_id": "freshness-fixture", "tool_version": "1", "method_id": "fixture"},
               "observed_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "freshness-receipt-" + label}
    route = investigation + f"/{req['id']}/receipts"
    submission = native("submit_code_investigation_receipt", board, route, payload, req_id=req["id"])
    receipt = submission["receipt"]
    assert submission["replayed"] is False and receipt["acceptance_status"] == "accepted"
    assert receipt["generation"] == (previous["generation"] + 1 if previous else 1)
    assert receipt["subject_id"] == spec["id"] and receipt["request_id"] == req["id"]
    assert (timestamp(receipt["expires_at"]) - timestamp(receipt["received_at"])).total_seconds() == seconds
    assert state_of(board, receipt) == "current"
    evidence = {"contract_version": 2, "investigation_receipt_id": receipt["id"], "parent_type": "spec", "parent_id": spec["id"],
                "evidence_type": "structure", "claim": "The retained source boundary constrains the fixture.",
                "selector": {"kind": "file", "relative_path": "src/module.py"}, "declared_source_content_sha256": "b" * 64,
                "idempotency_key": "freshness-evidence-" + label, "source_role": "existing_constraint",
                "relevance_summary": "This boundary is relevant.", "scope_relation": "It constrains the local adapter.",
                "source_origin": "Committed fixture evidence.",
                "baseline_provenance": {"presence": "committed_snapshot", "workspace_state_id": workspace}}
    return {"receipt": receipt, "request_id": req["id"], "route": route, "payload": payload, "evidence": evidence}

def evidence_ids(board, spec):
    query = urlencode({"parent_type": "spec", "parent_id": spec["id"]})
    result = api("GET", f"/boards/{board}/code-evidence?{query}", credential=credential)
    return sorted(item["id"] for item in result["items"])

def apply_evidence(board, record, *, failure=None):
    result = native("submit_code_evidence", board, f"/boards/{board}/code-evidence", record["evidence"], failure=failure)
    if failure:
        return {"code": result["detail"]["code"], "wire": "error" if tagged else 409}
    assert result["replayed"] is False and result["evidence"]["investigation_receipt_id"] == record["receipt"]["id"]
    return {"evidence": result["evidence"]["id"], "receipt": result["evidence"]["investigation_receipt_id"],
            "wire": "success" if tagged else 201}

observation = {"edition": edition, "original_stores_used": False}
phase = 1
with serve(runtime, directory, home, phase, []) as origin:
    identity = api("POST", "/agents", {"name": "Receipt lifetime fixture"}, expected=201)
    credential = identity["reveal_once_secret"]
    boards, specs = {}, {}
    for label in ("edited", "control"):
        board = api("POST", "/boards", {"name": f"Receipt lifetime {label}", "settings": {
            "require_full_context_for_critical_actions": False,
            "code_traceability": {"mode": "advisory", "receipt_content": "metadata_only", FIELD: LONG},
        }}, expected=201)["id"]
        api("POST", f"/agents/{identity['agent']['id']}/boards/{board}", expected=201)
        boards[label] = board
        specs[label] = api("POST", f"/boards/{board}/specs", {"title": f"Equivalent receipt subject {label}",
                           "delivery_context": "greenfield"}, expected=201)
    original = {label: board_settings(board) for label, board in boards.items()}
    assert all(setting["code_traceability"][FIELD] == LONG for setting in original.values())
    strict = {**original, "edited": save_window(boards["edited"], SHORT)}
    observation["fixtures"] = {"boards": boards, "specs": {label: spec["id"] for label, spec in specs.items()}}
    observation["settings"] = {"initial": original, "saved": strict}

phase = 2
with serve(runtime, directory, home, phase, []) as origin:
    readback = {label: board_settings(board) for label, board in boards.items()}
    assert readback == strict
    observation["settings"]["after_first_restart"] = readback
    issued = {label: issue(label, board, specs[label], strict[label]["code_traceability"][FIELD]) for label, board in boards.items()}
    restored = {"edited": save_window(boards["edited"], LONG), "control": board_settings(boards["control"])}
    assert restored == original
    observation["settings"]["restored"] = restored
    observation["original_receipts"] = {label: record["receipt"] for label, record in issued.items()}
    observations = {label: state_of(board, issued[label]["receipt"]) for label, board in boards.items()}
    assert observations == {"edited": "current", "control": "current"}
    observation["after_setting_restored"] = observations
    print(edition, "installed native receipts issued for", SHORT, "and", LONG, "seconds", flush=True)

phase = 3
with serve(runtime, directory, home, phase, []) as origin:
    readback = {label: board_settings(board) for label, board in boards.items()}
    assert readback == restored
    observation["settings"]["after_second_restart"] = readback
    expire_at = timestamp(issued["edited"]["receipt"]["expires_at"])
    while (remaining := (expire_at - datetime.now(timezone.utc)).total_seconds()) >= 0:
        sleep(min(remaining + 0.3, 15))
    checked = datetime.now(timezone.utc)
    states = {label: state_of(board, issued[label]["receipt"]) for label, board in boards.items()}
    assert states == {"edited": "expired", "control": "current"}
    observation["expiry_checked_at"] = checked.isoformat()
    observation["states_after_expiry"] = states
    short = issued["edited"]
    replay = native("submit_code_investigation_receipt", boards["edited"], short["route"], short["payload"], req_id=short["request_id"])
    assert replay["replayed"] is True and replay["receipt"] == short["receipt"]
    assert state_of(boards["edited"], short["receipt"]) == "expired"
    observation["exact_replay"] = {"replayed": True, "receipt": replay["receipt"], "currentness": "expired"}
    reason = "code_investigation_receipt_expired"
    before = evidence_ids(boards["edited"], specs["edited"])
    assert before == []
    denied = apply_evidence(boards["edited"], short, failure=reason)
    assert evidence_ids(boards["edited"], specs["edited"]) == before
    observation["short_evidence_denial"] = {**denied, "before": before, "after": evidence_ids(boards["edited"], specs["edited"])}
    control = apply_evidence(boards["control"], issued["control"])
    replacement = issue("replacement", boards["edited"], specs["edited"], LONG, previous=short["receipt"])
    assert replacement["receipt"]["source_ref"] == short["receipt"]["source_ref"]
    assert state_of(boards["edited"], short["receipt"]) == "expired"
    accepted = apply_evidence(boards["edited"], replacement)
    assert evidence_ids(boards["edited"], specs["edited"]) == [accepted["evidence"]]
    assert evidence_ids(boards["control"], specs["control"]) == [control["evidence"]]
    observation.update(replacement= replacement["receipt"], final_admissions={"edited": accepted, "control": control},
                       final_ledger={label: evidence_ids(board, specs[label]) for label, board in boards.items()})
    print(edition, "expired receipt refused after restoration; control and new receipt admitted", flush=True)
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
    observation["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert observation["sqlite_integrity"] == "ok"
    observation["sqlite_counts"] = {label: {table: conn.execute(
        f"SELECT count(*) FROM {table} WHERE board_id = ?", (board,)).fetchone()[0]
        for table in ("code_investigation_requests", "code_investigation_receipts", "code_evidence")}
        for label, board in boards.items()}
write_json(directory / "observed.json", observation)
