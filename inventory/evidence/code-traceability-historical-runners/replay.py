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
    earlier = json.loads((root / "initial.json").read_bytes())
    prior = earlier["cases"]
    fixture_names = ("fixture.board", "fixture.peer", "fixture.activate", "fixture.board.policy", "fixture.spec")
    observations.update({name: prior[name] for name in fixture_names})
    fields = {"board_id": remember("board", prior["fixture.board"]["body"]["id"])}
    peer_fields = {"board_id": remember("peer_board", prior["fixture.peer"]["body"]["id"])}
    spec = prior["fixture.spec"]["body"]
    fields["spec_id"] = remember("spec", spec["id"])
    observations.update({name: value for name, value in prior.items()
                         if not name.startswith(("fixture.target", "fixture.spec.pre_target"))})
    identities.update(earlier["identities"])
    capture_key = "spec-1.mcp_capture" if baseline else "spec-1.capture"
    receipt = prior[capture_key]["body"]["receipt"]
    card = prior["fixture.card"]["body"]
    card = card.get("card", card)
    fields.update({"card_id": card["id"],
                   "evidence_id": prior["disposition.clear"]["body"]["disposition"]["evidence_id"]})
    agent = call("fixture.target_agent", "POST", "/agents", data={"name": "Target fixture attestor"},
                 status=201, keep=False)
    agent_id = remember("target_agent", agent["agent"]["id"])
    token = agent["reveal_once_secret"]
    call("fixture.target_membership", "POST", "/agents/{agent_id}" + board_path,
         fields={**fields, "agent_id": agent_id}, status=201, keep=False)
    card_read = call("fixture.card.current", "GET", "/cards/{card_id}", fields=fields, status=200)
    card_version = card_read["subject_version"]
    target_receipt = capture(fields, token, "card", fields["card_id"], card_version, "card-1")
    receipt_filters = {"subject_type": "spec", "subject_id": fields["spec_id"]}
    current = call("fixture.spec.pre_target", "GET", spec_path, fields=fields, status=200)
    query = {**receipt_filters, "subject_version": current["version"]}
    target = call("fixture.target", "POST", board_path + "/cards/{card_id}/implementation-targets",
                  fields=fields, status=200,
                  data={"source_ref": target_receipt["source_ref"], "selector_kind": "file", "role": "modify",
                        "relative_path_hint": "src/module.py", "intent": "Maintain the smoke fixture note.",
                        "expected_spec_version": current["version"]})
    fields["target_id"] = remember("target", target["target"]["id"])
    found = call("target.get", "GET", target_path, fields=fields, status=200)
    assert found["id"] == fields["target_id"] and found["relative_path_hint"] == "src/module.py"
    call("target.peer", "GET", target_path, fields={**fields, **peer_fields}, status=404)
    query["subject_version"] = call("fixture.spec.current", "GET", spec_path, fields=fields, status=200)["version"]
    fields["receipt_id"] = receipt["id"]
    removed = call("evidence.revoke", "POST", evidence_path + "/revoke", fields=fields, status=200,
                   data={"reason": "The note no longer supports this claim."})
    assert removed["evidence"]["lifecycle_status"] == "revoked"
    repeated = call("evidence.revoke.replay", "POST", evidence_path + "/revoke", fields=fields, status=200,
                    data={"reason": "The note no longer supports this claim."})
    assert repeated["replayed"] and repeated["evidence"] == removed["evidence"]
    call("evidence.peer", "POST", evidence_path + "/revoke", fields={**fields, **peer_fields},
         data={"reason": "Isolated board must not revoke the claim."})
    revocation = {"reason_code": "fixture_revision_withdrawn", "justification": "The fixture decision was withdrawn."}
    first = call("receipt.revoke", "POST", receipt_path + "/revoke", fields=fields, data=revocation, status=200)
    remember("revocation", first["id"])
    assert first["receipt_id"] == receipt["id"] and first["reason_code"] == revocation["reason_code"]
    assert call("receipt.revoke.replay", "POST", receipt_path + "/revoke", fields=fields,
                data=revocation, status=200) == first
    call("receipt.peer", "POST", receipt_path + "/revoke", fields={**fields, **peer_fields}, data=revocation)
    call("projection.final", "GET", projection_path, fields=fields, query=query, status=200)
    call("receipts.final", "GET", receipt_list_path, fields=fields, query=receipt_filters, status=200)
    call("fixture.evidence.final", "GET", evidence_path, fields=fields, status=200)
    call("fixture.receipt.final", "GET", receipt_path, fields=fields, status=200)
    write("state.json", {"fields": fields, "identities": identities, "query": query, "receipt_filters": receipt_filters})

def restart():
    state = json.loads((root / "state.json").read_bytes())
    identities.update(state["identities"])
    for name, route, query in (
        ("projection.final", projection_path, state["query"]),
        ("receipts.final", receipt_list_path, state["receipt_filters"]),
        ("fixture.evidence.final", evidence_path, {}),
        ("fixture.receipt.final", receipt_path, {}),
        ("target.get", target_path, {}),
    ):
        call(name + ".restart", "GET", route, fields=state["fields"], query=query, status=200)
    before = json.loads((root / "initial.json").read_bytes())["cases"]
    for name, observation in observations.items():
        original = before[name.removesuffix(".restart")]
        if observation != original:
            print("restart difference", name, flush=True)
        checks[name] = observation == original


    fields = state["fields"]
    agent = call("fixture.read_agent", "POST", "/agents", data={"name": "Traceability reader verifier"},
                 status=201, keep=False)
    agent_id = agent["agent"]["id"]
    token = agent["reveal_once_secret"]
    call("fixture.read_membership", "POST", "/agents/{agent_id}" + board_path,
         fields={**fields, "agent_id": agent_id}, status=201, keep=False)
    peer = next(identity for identity, label in identities.items() if label == "peer_board")
    for label, route, query in (
        ("projection", projection_path, state["query"]),
        ("receipts", receipt_list_path, state["receipt_filters"]),
    ):
        route_query = {**query}
        keyed = call(label + ".key.assigned", "GET", route, fields=fields, query=route_query, token=token, status=200)
        assert keyed == observations[label + ".final.restart"]["body"]
        call(label + ".key.unassigned", "GET", route, fields={"board_id": peer}, query=route_query, token=token)
    execution_intent = {
        "result_investigation_receipt_id": next(identity for identity, label in identities.items()
                                               if label == "card-1.receipt"),
        "disposition": "touched", "actual_relative_path": "src/module.py",
        "justification": "Recorded work on the fixture target.", "idempotency_key": "qualification-execution",
    }
    call("execution.rest.agent", "POST", target_execution_path, fields=fields, token=token, data=execution_intent)

try:
    (restart if phase == "restart" else exercise)()
finally:
    write(f"{"initial" if phase == "initial" else phase}.json", {"cases": observations, "identities": identities, "checks": checks})

