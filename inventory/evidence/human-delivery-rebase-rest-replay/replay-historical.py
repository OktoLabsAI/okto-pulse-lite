"""Exercise rebase and human progress against installed HTTP services."""
from asyncio import run
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from fixture import activate_card, refinement, ref_id, root, workspace

edition, phase = sys.argv[1:3]
assert edition in {"baseline", "lite"} and phase in {"initial", "resume", "continue-rebase", "failed-read", "restart"}
stage = root / edition
home = (stage / "home").resolve(strict=True)
assert home.is_relative_to(root.resolve())
origin = json.loads((stage / f"ready-{2 if phase == 'restart' else 1}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
opener = build_opener(ProxyHandler({}))
cases = {}
state = {}
board_path = "/boards/{board_id}"
spec_path = "/specs/{spec_id}"
card_path = "/cards/{card_id}"
rebase = board_path + spec_path + "/code-evidence/rebase"
human = board_path + card_path + "/human-submissions"
investigate = board_path + "/code-investigations"
projection = board_path + "/code-traceability-projection"
missing = "00000000-0000-4000-a000-000000000173"

def save(name, value):
    (stage / (name + ".json")).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

def call(name, method, template, *, fields=None, query=None, data=None, token=None, status=200, keep=True):
    url = origin + "/api/v1" + template.format(**(fields or state))
    if query:
        url += "?" + urlencode(query)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, None if data is None else json.dumps(data).encode(), headers, method=method)
    try:
        response = opener.open(request, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        result = (json.loads(raw) if "json" in response.headers.get("Content-Type", "") else raw.decode("utf8")) if raw else None
        captured = {"method": method, "route": "/api/v1" + template, "status": response.status, "body": result}
    if keep:
        cases[name] = captured
    print(name, captured["status"], flush=True)
    assert status is None or status == captured["status"], (name, status, captured)
    return result

def tagged_tool(token, name, args):
    sys.path.insert(0, str(workspace / "scripts"))
    from verify_lite_board_settings_runtime import call_tool, mcp_session
    log = (stage / "serve-1.log").read_bytes()
    url = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)[1].decode()
    with mcp_session(url, token) as session:
        result = call_tool(session, "okto_pulse_" + name, {"board_id": state["board_id"], **args})
    assert result["outcome"] == "success", result
    return result["data"]

def capture():
    agent = call("fixture.agent", "POST", "/agents", data={"name": "Synthetic evidence attestor"}, status=201, keep=False)
    agent_id = agent["agent"]["id"]
    token = agent["reveal_once_secret"]
    call("fixture.assigned", "POST", "/agents/{agent_id}" + board_path,
         fields={**state, "agent_id": agent_id}, status=201, keep=False)
    start = {"subject_type": "refinement", "subject_id": ref_id, "expected_subject_version": 2,
             "idempotency_key": "r5-rebase-qualification"}
    native = edition == "baseline"
    started = tagged_tool(token, "start_code_investigation", start) if native else call(
        "fixture.start", "POST", investigate, token=token, data=start, status=201, keep=False,
    )
    request_id = started["request"]["id"]
    receipt_body = {
        "contract_version": 2, "challenge_token": started["challenge_token"],
        "outcome": "evidence_applicable", "capabilities": started["request"]["required_capabilities"],
        "declared_revision": "fixture-rebase-v2", "source_identity_digest": "a" * 64,
        "workspace_state": {
            "workspace_state_id": "workspace-fixture-rebase-v2", "declared_dirty": False,
            "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
            "manifest_digest": sha256(b"fixture-refs").hexdigest(), "manifest_entry_count": 1,
        },
        "tooling": {"tool_id": "fixture-attestor", "tool_version": "1", "method_id": "fixture"},
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": "fixture-record-rebase",
    }
    if native:
        receipt = tagged_tool(token, "submit_code_investigation_receipt", {
            "request_id": request_id, **receipt_body,
        })["receipt"]
    else:
        receipt = call("fixture.receipt", "POST", investigate + "/{request_id}/receipts",
                       fields={**state, "request_id": request_id}, data=receipt_body, token=token, status=201)["receipt"]
    evidence_body = {
        "contract_version": 2, "investigation_receipt_id": receipt["id"], "parent_type": "refinement",
        "parent_id": ref_id, "evidence_type": "structure", "claim": "The new format retains the documented boundary.",
        "declared_source_content_sha256": "b" * 64, "idempotency_key": "fixture-evidence-rebase",
        "source_role": "existing_constraint", "relevance_summary": "The boundary constrains the new format.",
        "scope_relation": "The fixture adapter depends on an unchanged note.",
        "source_origin": "Committed fixture source baseline.",
        "baseline_provenance": {"presence": "committed_snapshot",
                                "workspace_state_id": receipt["workspace_state"]["workspace_state_id"]},
    }
    if native:
        evidence = tagged_tool(token, "submit_code_evidence", {
            **evidence_body, "relative_path": "notes/fixture.txt", "selector_kind": "file",
        })["evidence"]
    else:
        evidence = call("fixture.evidence", "POST", board_path + "/code-evidence", data={
            **evidence_body, "selector": {"kind": "file", "relative_path": "notes/fixture.txt"},
        }, token=token, status=201)["evidence"]
    state.update(evidence_id=evidence["id"], receipt_id=receipt["id"], source_ref=receipt["source_ref"],
                 request_id=request_id, agent_id=agent_id)

def board():
    boards = call("fixture.boards", "GET", "/boards")
    state["peer_board_id"] = boards[0]["id"]
    state["board_id"] = call("fixture.board", "POST", "/boards", data={"name": "Delivery and rebase replay"}, status=201)["id"]
    call("fixture.activate", "POST", board_path + "/runtime/activate")
    call("fixture.board_policy", "PATCH", board_path, data={"settings": {
        "require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
        "code_traceability": {"receipt_content": "metadata_only"},
    }})
    save("state", state)

def human_workflow():
    human_spec = call("fixture.human_spec", "POST", board_path + "/specs", status=201,
                      data={"title": "Human submission fixture", "delivery_context": "greenfield"})
    state["human_spec_id"] = human_spec["id"]
    task = call("fixture.card", "POST", board_path + "/cards", status=201,
                data={"spec_id": human_spec["id"], "title": "Record effort on the fixture"})
    state["card_id"] = task.get("card", task)["id"]
    card = call("fixture.human_card_before", "GET", card_path)
    state["human_intent"] = intent = {
        "contract_version": "human-task-submission/v1", "action": "progress", "content": "  Revise the note.\r\nKeep its boundary.  ",
        "remaining": " Review the second format. ", "expected_card_version": card["subject_version"],
        "expected_spec_edition": human_spec["edition"], "idempotency_key": "human-review-notes-1",
    }
    call("human.inactive", "POST", human, data=intent, status=409)
    run(activate_card(edition, state["board_id"], state["card_id"]))
    card = call("fixture.human_card_active", "GET", card_path)
    intent["expected_card_version"] = card["subject_version"]
    call("human.stale", "POST", human, data={**intent, "expected_card_version": card["subject_version"] + 1}, status=409)
    call("human.forged", "POST", human, data={**intent, "actor_id": "another-person"}, status=422)
    first = call("human.progress", "POST", human, data=intent, status=201)
    assert first["status"] == "in_progress"
    state.update(human_submission=first["submission_id"], human_receipt=first["receipt_id"])
    assert call("human.replay", "POST", human, data=intent) == {**first, "replayed": True}
    call("human.conflict", "POST", human, data={**intent, "content": "Inconsistent repeat."}, status=409)
    correction = call("human.correction", "POST", human, status=201, data={
        **intent, "content": "Use both note formats.", "supersedes_submission_id": state["human_submission"],
        "idempotency_key": "human-review-notes-2",
    })
    state.update(human_correction=correction["submission_id"], correction_receipt=correction["receipt_id"])
    call("human.missing_proof", "POST", human, data={
        **intent, "action": "delivery_report", "requested_status": "done",
        "content": "The technical proof is still absent.", "idempotency_key": "human-fixture-report",
    }, status=409)
    call("human.peer", "POST", human, fields={**state, "board_id": state["peer_board_id"]}, data=intent, status=None)
    call("final.card", "GET", card_path)
    save("state", state)
    storage_probe("ledger_initial")

def storage_probe(name):
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home)
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        drafts = conn.execute("SELECT id, kind, actor_id, actor_kind, payload FROM card_delivery_evidence_records "
                              "WHERE board_id=? AND card_id=? ORDER BY created_at, id",
                              (state["board_id"], state["card_id"])).fetchall()
        events = conn.execute("SELECT payload_json FROM domain_events WHERE board_id=? "
                              "AND event_type='task.human_submission_accepted' ORDER BY rowid",
                              (state["board_id"],)).fetchall()
    save(name, {"rows": [[*row[:4], json.loads(row[4])] for row in drafts], "events": [json.loads(row[0]) for row in events]})

def rebase_workflow():
    state["first"] = run(refinement(edition, "first", state["board_id"]))
    spec = call("fixture.derived_spec", "POST", board_path + "/specs", data={
        "title": "Retain the note boundary", "refinement_id": ref_id,
        "functional_requirements": [{"id": "fr_note", "text": "Keep the note readable."}],
    }, status=201)
    state["spec_id"] = spec["id"]
    assert spec["source_refinement_snapshot_id"] == state["first"]["snapshot_id"]
    run(refinement(edition, "advance", state["board_id"]))
    capture()
    state["target"] = run(refinement(edition, "seal", state["board_id"]))
    exercise_rebase(spec)

def exercise_rebase(spec):
    data = {"target_refinement_version": state["target"]["version"], "expected_spec_version": spec["version"]}
    call("rebase.missing_snapshot", "POST", rebase + "/preview", data={**data, "target_refinement_version": 99}, status=409)
    call("rebase.stale_spec", "POST", rebase + "/preview", data={**data, "expected_spec_version": spec["version"] + 1}, status=409)
    preview = call("rebase.preview", "POST", rebase + "/preview", data=data, status=None)
    if "preview_sha256" not in preview:
        save("state", state)
        return
    assert call("rebase.preview_repeat", "POST", rebase + "/preview", data=data) == preview
    assert preview["added_evidence_ids"] == [state["evidence_id"]] and preview["removed_evidence_ids"] == []
    attempt = {**data, "preview_sha256": preview["preview_sha256"]}
    call("rebase.wrong_digest", "POST", rebase, data={**attempt, "preview_sha256": "0" * 64}, status=409)
    still_before = call("rebase.before_apply", "GET", spec_path)
    assert still_before["source_refinement_snapshot_id"] == state["first"]["snapshot_id"]
    applied = call("rebase.apply", "POST", rebase, data=attempt, status=None)
    if "spec_version" not in applied:
        save("state", state)
        return
    assert applied == {**preview, "spec_version": preview["resulting_spec_version"]}
    call("rebase.stale_apply", "POST", rebase, data=attempt, status=409)
    spec = call("final.spec", "GET", spec_path)
    assert spec["source_refinement_snapshot_id"] == state["target"]["snapshot_id"]
    state["projection_query"] = {"subject_type": "spec", "subject_id": spec["id"], "subject_version": spec["version"]}
    call("final.projection", "GET", projection, query=state["projection_query"])
    save("state", state)

def failed_readback():
    current = call("final.spec", "GET", spec_path)
    state["projection_query"] = {"subject_type": "spec", "subject_id": current["id"], "subject_version": current["version"]}
    call("final.projection", "GET", projection, query=state["projection_query"])
    call("rebase.after_failed_preview", "POST", rebase + "/preview",
         data={"target_refinement_version": state["target"]["version"], "expected_spec_version": current["version"]})
    save("state", state)

try:
    if phase == "initial":
        board()
        human_workflow()
        rebase_workflow()
    elif phase == "failed-read":
        previous = json.loads((stage / "initial.json").read_bytes())
        cases.update(previous["cases"])
        state.update(previous["state"])
        failed_readback()
    elif phase == "continue-rebase":
        previous = json.loads((stage / "initial.json").read_bytes())
        cases.update({name: value for name, value in previous["cases"].items() if not name.startswith("rebase.")})
        state.update(previous["state"])
        exercise_rebase(cases["fixture.derived_spec"]["body"])
    elif phase == "resume":
        previous = json.loads((stage / "initial.json").read_bytes())
        cases.update(previous["cases"])
        state.update(previous["state"])
        storage_probe("ledger_initial")
        rebase_workflow()
    else:
        state.update(json.loads((stage / "state.json").read_bytes()))
        call("final.card", "GET", card_path)
        if "human_intent" in state:
            call("human.restart_replay", "POST", human, data=state["human_intent"])
            storage_probe("ledger_restart")
        if "projection_query" in state:
            failed_readback()
finally:
    save("initial" if phase in {"resume", "continue-rebase", "failed-read"} else phase, {"cases": cases, "state": state})

