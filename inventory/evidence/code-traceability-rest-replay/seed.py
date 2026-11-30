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
import time

root = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
baseline = sys.argv[1] == "baseline"
sys.path.insert(0, "D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5/scripts")
if baseline:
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

def exercise():
    board = call("fixture.board", "POST", "/boards", data={"name": "Paired traceability replay"}, status=201)
    fields = {"board_id": remember("board", board["id"])}
    peer = call("fixture.peer", "POST", "/boards", data={"name": "Independent traceability replay"}, status=201)
    peer_fields = {"board_id": remember("peer_board", peer["id"])}
    for attempt in range(30):
        call("fixture.activate", "POST", board_path + "/runtime/activate", fields=fields)
        result=observations["fixture.activate"]
        if result["status"]==200:
            break
        assert result["status"]==503
        del observations["fixture.activate"]
        time.sleep(2)
    else:
        raise RuntimeError("The disposable Board graph was not available")
    call("fixture.board.policy", "PATCH", board_path, fields=fields, status=200,
         data={"settings": {"require_full_context_for_critical_actions": False,
                            "skip_cognitive_consolidation": True,
                            "code_traceability": {"receipt_content": "metadata_only"}}})
    spec = call("fixture.spec", "POST", board_path + "/specs", fields=fields, status=201,
                data={"title": "Storage note", "delivery_context": "greenfield",
                      "functional_requirements": [{"id": "fr_note", "text": "Keep the note available."}]})
    fields["spec_id"] = remember("spec", spec["id"])
    agent = call("fixture.agent", "POST", "/agents", data={"name": "Traceability attestor"}, status=201, keep=False)
    agent_id = remember("agent", agent["agent"]["id"])
    token = agent["reveal_once_secret"]
    call("fixture.membership", "POST", "/agents/{agent_id}" + board_path,
         fields={**fields, "agent_id": agent_id}, status=201, keep=False)
    query = {"subject_type": "spec", "subject_id": fields["spec_id"], "subject_version": spec["version"]}
    receipt_filters = {"subject_type": "spec", "subject_id": fields["spec_id"]}
    call("receipts.empty", "GET", receipt_list_path, fields=fields, query=receipt_filters, status=200)
    call("projection.before", "GET", projection_path, fields=fields, query=query, status=200)
    receipt = capture(fields, token, "spec", fields["spec_id"], spec["version"], "spec-1")
    payload = {
        "contract_version": 2, "investigation_receipt_id": receipt["id"], "parent_type": "spec",
        "parent_id": spec["id"], "evidence_type": "structure",
        "claim": "The existing boundary constrains this delivery.",
        "selector": {"kind": "file", "relative_path": "src/module.py"},
        "declared_source_content_sha256": "b"*64, "idempotency_key": "traceability-evidence",
        "source_role": "existing_constraint", "relevance_summary": "This boundary is directly relevant.",
        "scope_relation": "It constrains the target adapter.", "source_origin": "Committed source baseline.",
        "baseline_provenance": {"presence": "committed_snapshot",
                                "workspace_state_id": receipt["workspace_state"]["workspace_state_id"]},
    }
    if baseline:
        evidence = tagged_tool(token, "submit_code_evidence", {
            "board_id": fields["board_id"], "selector_kind": "file", "relative_path": "src/module.py",
            **{key: value for key, value in payload.items() if key != "selector"},
        })["evidence"]
    else:
        evidence = call("fixture.evidence", "POST", board_path + "/code-evidence", fields=fields,
                        token=token, status=201, data=payload)["evidence"]
    fields["evidence_id"] = remember("evidence", evidence["id"])
    call("projection.evidence", "GET", projection_path, fields=fields, query=query, status=200)
    for label, fieldset, filters in (
        ("receipts.list", fields, receipt_filters),
        ("receipts.peer", peer_fields, {}),
        ("receipts.outcome", fields, {**receipt_filters, "outcome": "evidence_applicable", "limit": 1}),
    ):
        call(label, "GET", receipt_list_path, fields=fieldset, query=filters, status=200)
    disposition = call("fixture.disposition", "PUT", disposition_path, fields=fields, status=200,
                       data={"disposition": "not_relevant", "justification": "This note is out of scope.",
                             "expected_spec_version": spec["version"]})
    version = disposition["spec_version"]
    assert disposition["disposition"]["active"] and version == spec["version"] + 1
    remember("disposition", disposition["disposition"]["id"])
    stale = call("disposition.stale", "DELETE", disposition_path, fields=fields,
                 query={"expected_spec_version": spec["version"]}, status=409)
    assert stale["detail"]["details"]["reason"] == "spec_version_conflict"
    cleared = call("disposition.clear", "DELETE", disposition_path, fields=fields,
                   query={"expected_spec_version": version}, status=200)
    assert cleared["disposition"]["id"] == disposition["disposition"]["id"]
    assert not cleared["disposition"]["active"] and cleared["spec_version"] == version + 1
    query["subject_version"] = cleared["spec_version"]
    absent = call("disposition.repeat", "DELETE", disposition_path, fields=fields,
                  query={"expected_spec_version": cleared["spec_version"]}, status=409)
    assert absent["detail"]["details"]["reason"] == "active_disposition_not_found"
    call("projection.cleared", "GET", projection_path, fields=fields, query=query, status=200)

    card = call("fixture.card", "POST", board_path + "/cards", fields=fields, status=201,
                data={"title": "Maintain the note", "spec_id": spec["id"],
                      "functional_requirement_ids": ["fr_note"]})
    card = card.get("card", card)
    fields["card_id"] = remember("card", card["id"])

try:
    exercise()
finally:
    write("initial.json", {"cases": observations, "identities": identities, "checks": checks})
