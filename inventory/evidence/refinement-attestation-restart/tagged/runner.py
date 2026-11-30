"""Verify native Refinement completion under saved evidence attestation controls."""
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
FIELD = "evidence_attestation"
PY_POLICY = {"require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
             "require_ideation_ambiguity_gate": False, "require_refinement_ambiguity_gate": False}
ANALYSIS = "The existing module shapes the Refinement."
MISSING = "code_evidence_attestation_required"
MISSING_MESSAGE = "A current, materially compatible Code Evidence mapping is required."
MODES = ("none", "preferred", "required")
FIRST_TARGET = "approved" if tagged else "done"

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
        data = json.loads(raw) if raw and "application/json" in resp.headers.get("Content-Type", "") else raw.decode()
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

def save_attestation(board, setting):
    before = board_settings(board)
    changed = {**before["code_traceability"], FIELD: setting}
    stored = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": changed}})["settings"]
    assert stored == {**before, "code_traceability": changed}
    assert board_settings(board) == stored
    return stored

def resource_na(kind, subject, board):
    for category in ("architecture", "mockup", "knowledge_base"):
        api("POST", f"/resource-gate/{kind}/{subject}/not-applicable?board_id={board}", {
            "resource_type": category, "source_channel": "ui",
            "justification": "This small fixture has no applicable visual or knowledge resource.",
        })

def create_idea(board, label):
    idea = api("POST", f"/boards/{board}/ideations", {
        "title": f"Refinement attestation idea {label}",
        "description": "Preserve access to the existing module.",
        "problem_statement": "The local module needs a durable update.",
        "proposed_approach": "Review the retained module behavior.",
    }, expected=201)
    path = f"/ideations/{idea['id']}"
    resource_na("ideation", idea["id"], board)
    if tagged:
        for state in ("review", "approved"):
            assert api("POST", path + "/move", {"status": state})["status"] == state
    assert api("POST", path + "/move", {"status": "evaluating"})["status"] == "evaluating"
    api("POST", path + "/evaluate", {"domains": "2", "domains_justification": "One local feature",
                                    "ambiguity": "2", "ambiguity_justification": "Review existing behavior",
                                    "dependencies": "3", "dependencies_justification": "The local module has three paths"})
    done = api("POST", path + "/move", {"status": "done"})
    assert done["status"] == "done"
    return done["id"]

def cite(board, refinement):
    subject = refinement["id"]
    investigation = f"/boards/{board}/code-investigations"
    opened = native("start_code_investigation", board, investigation, {
        "subject_type": "refinement", "subject_id": subject, "expected_subject_version": refinement["version"],
        "idempotency_key": "attestation-refinement-investigation",
    })
    request = opened["request"]
    workspace = "attestation-refinement-workspace"
    observed = datetime.now(timezone.utc).isoformat()
    receipt = native("submit_code_investigation_receipt", board, investigation + f"/{request['id']}/receipts", {
        "contract_version": 2, "challenge_token": opened["challenge_token"], "outcome": "evidence_applicable",
        "capabilities": request["required_capabilities"], "declared_revision": "fixture-revision",
        "source_identity_digest": "a" * 64, "workspace_state": {
            "workspace_state_id": workspace, "declared_dirty": False, "reproducibility_claim": "committed",
            "fingerprint_algorithm": "sha256", "manifest_digest": sha256(workspace.encode()).hexdigest(), "manifest_entry_count": 1,
        }, "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
        "observed_at": observed, "idempotency_key": "attestation-refinement-receipt",
    }, req_id=request["id"])["receipt"]
    assert receipt["acceptance_status"] == "accepted" and receipt["subject_id"] == subject
    evidence = native("submit_code_evidence", board, f"/boards/{board}/code-evidence", {
        "contract_version": 2, "investigation_receipt_id": receipt["id"], "parent_type": "refinement", "parent_id": subject,
        "evidence_type": "structure", "claim": "The current module implements the retained behavior.",
        "source_role": "current_implementation", "relevance_summary": "This module is inside the Refinement scope.",
        "scope_relation": "The module is the current implementation.", "source_origin": "Committed fixture source.",
        "selector": {"kind": "file", "relative_path": "src/module.py"}, "declared_source_content_sha256": "b" * 64,
        "idempotency_key": "attestation-refinement-evidence",
        "baseline_provenance": {"presence": "committed_snapshot", "workspace_state_id": workspace},
    })["evidence"]
    assert evidence["investigation_receipt_id"] == receipt["id"]
    amended = api("PATCH", f"/refinements/{subject}", {"analysis": f"{ANALYSIS} evidence:{evidence['id']}"})
    assert amended["version"] == refinement["version"]
    return {"id": evidence["id"], "receipt": receipt["id"]}

def author(board, idea, label):
    draft = api("POST", f"/ideations/{idea}/refinements", {
        "ideation_id": idea, "title": f"Attestation Refinement {label}", "description": "Local source fixture.",
        "in_scope": ["Extend the installed module"], "delivery_context": "brownfield",
    }, expected=201)
    assert draft["status"] == "draft" and draft["delivery_context"] == "brownfield"
    resource_na("refinement", draft["id"], board)
    path = f"/refinements/{draft['id']}"
    authored = api("PATCH", path, {"analysis": ANALYSIS})
    cited = cite(board, authored) if label == "cited" else None
    review = api("POST", path + "/move", {"status": "review"})
    assert review["status"] == "review" and api("GET", path + "/snapshots") == []
    return {"board": board, "idea": idea, "refinement": draft["id"], "review_version": review["version"], "cited": cited}

def inspect(case, *, blocked=False):
    board, subject = case["board"], case["refinement"]
    path = f"/refinements/{subject}"
    before = api("GET", path)
    assert before["status"] == "review" and before["version"] == case["review_version"]
    assert api("GET", path + "/snapshots") == []
    transitions = api("GET", f"/boards/{board}/allowed-transitions?entity_type=refinement&entity_id={subject}")
    edge, = [item for item in transitions["allowed_transitions"] if item["to_status"] == FIRST_TARGET]
    preview = edge.get("blocked_reason")
    capture = {"before": {key: before[key] for key in ("id", "status", "version", "edition", "analysis")},
               "preview": preview, "target": FIRST_TARGET}
    if blocked:
        expected = 400 if tagged else 409
        refusal = api("POST", path + "/move", {"status": FIRST_TARGET}, expected=expected)["detail"]
        if tagged:
            assert refusal == MISSING_MESSAGE, refusal
        else:
            assert refusal["code"] == MISSING and refusal["details"]["refinement_id"] == subject, refusal
        assert preview.startswith(MISSING + ":") or (tagged and preview == MISSING_MESSAGE), preview
        assert api("GET", path) == before and api("GET", path + "/snapshots") == []
        capture.update(status=expected, refusal=refusal, state_preserved=True, snapshots=[])
    else:
        assert preview is None, edge
        moved = api("POST", path + "/move", {"status": FIRST_TARGET})
        assert moved["status"] == FIRST_TARGET
        if tagged:
            moved = api("POST", path + "/move", {"status": "done"})
        after = api("GET", path)
        assert after["status"] == moved["status"] == "done"
        summary, = api("GET", path + "/snapshots")
        snap = api("GET", path + f"/snapshots/{summary['version']}")
        assert snap["refinement_id"] == subject and snap["version"] == after["version"]
        evidence = [item["evidence_id"] for item in (snap["code_evidence_manifest"] or [])]
        receipts = [item["receipt_id"] for item in ((snap["source_context_manifest"] or {}).get("current_receipts", []))]
        expected_evidence, expected_receipts = ([case["cited"]["id"]], [case["cited"]["receipt"]]) if case["cited"] else ([], [])
        assert evidence == expected_evidence and receipts == expected_receipts
        capture.update(status=200, final_status=after["status"],
                       snapshot={"id": snap["id"], "version": snap["version"], "evidence": evidence, "receipts": receipts})
    print(edition, subject, "blocked" if blocked else "completed", flush=True)
    return capture

record = {"edition": edition, "original_stores_used": False}
phase = 1
with serve(runtime, directory, home, phase, []) as origin:
    identity = api("POST", "/agents", {"name": "Refinement evidence attestation fixture"}, expected=201)
    credential = identity["reveal_once_secret"]
    boards, fixtures, base = {}, {}, {}
    for mode in MODES:
        board = api("POST", "/boards", {"name": f"Refinement attestation {mode}", "settings": PY_POLICY}, expected=201)["id"]
        boards[mode] = board
        api("POST", f"/agents/{identity['agent']['id']}/boards/{board}", expected=201)
        base[mode] = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": {
            "mode": "blocking", FIELD: "preferred", "receipt_content": "metadata_only",
        }}})["settings"]
        idea = create_idea(board, mode)
        fixtures[mode] = author(board, idea, mode)
        if mode == "required":
            fixtures["cited"] = author(board, idea, "cited")
    record["fixtures"] = fixtures
    record["settings"] = {"pre_edit": base, "saved": {mode: save_attestation(board, mode)
                                                       for mode, board in boards.items()}}

def readbacks():
    return {mode: board_settings(board) for mode, board in boards.items()}

phase = 2
with serve(runtime, directory, home, phase, []) as origin:
    settings = record["settings"]
    assert readbacks() == settings["saved"]
    settings["after_first_restart"] = readbacks()
    record["results"] = {label: inspect(case, blocked=label == "required") for label, case in fixtures.items()}
    restored = save_attestation(boards["required"], "preferred")
    assert restored == base["required"]
    settings["restored"] = readbacks()

phase = 3
with serve(runtime, directory, home, phase, []) as origin:
    assert readbacks() == settings["restored"]
    settings["after_second_restart"] = readbacks()
    record["restored_result"] = inspect(fixtures["required"])
    assert record["restored_result"]["before"] == record["results"]["required"]["before"]
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
    record["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert record["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", record)
