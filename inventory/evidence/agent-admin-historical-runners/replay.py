"""Replay native operator administration using disposable local installations."""
from pathlib import Path
from time import monotonic, sleep
import json
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

edition = sys.argv[1]
root = Path(__file__).resolve().parent / edition
attempt = sys.argv[2] if len(sys.argv) > 2 else "complete"
missing = "00000000-0000-4000-a000-000000000002"
agent_route = "/api/v1/agents/{agent_id}"
board_route = "/api/v1/boards/{board_id}"
grant_route = agent_route + "/boards/{board_id}"
share_route = board_route + "/shares"
role_route = share_route + "/{share_id}"
replay = Replay(root)
readbacks = {}
issued = set()
auth_observations = {}

def safe(value):
    if isinstance(value, dict):
        return {key: "<issued credential>" if key == "reveal_once_secret" else safe(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [safe(item) for item in value]
    if isinstance(value, str):
        for token in issued:
            value = value.replace(token, "<issued credential>")
        return re.sub(r"dash_[A-Za-z0-9_-]{12,}", "<issued credential>", value)
    return value

def ready(phase):
    path = root / f"ready-{phase}.json"
    deadline = monotonic() + 180
    while monotonic() < deadline:
        if path.exists():
            try:
                origin = json.loads(path.read_bytes())["origin"]
            except json.JSONDecodeError:
                pass
            else:
                assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", origin)
                return origin
        sleep(.25)
    raise TimeoutError(path)

def request(name, method, uri, route=None, status=200, payload=None, preserve=False, token=None):
    req = Request(replay.origin + "/api/v1" + uri, method=method)
    if payload is not None:
        req.data = json.dumps(payload).encode()
        req.add_header("Content-Type", "application/json")
    if token is not None:
        req.add_header("Authorization", "Bearer " + token)
    try:
        reply = opener.open(req, timeout=75)
    except HTTPError as exc:
        reply = exc
    with reply:
        raw = reply.read()
        body = (json.loads(raw) if reply.headers.get_content_type() == "application/json" else raw.decode()) if raw else None
        if isinstance(body, dict) and "reveal_once_secret" in body:
            secret = body["reveal_once_secret"]
            assert isinstance(secret, str) and len(secret) >= 24 and secret not in issued
            issued.add(secret)
        record = {"method": method, "route": route, "status": reply.status, "body": safe(body)}
    assert name not in replay.cases
    replay.cases[name] = record
    assert record["status"] == status, (name, status, record["status"], str(record["body"])[:650])
    if preserve:
        readbacks[name] = (uri, route, status)
    return body

def no_credentials(body):
    if isinstance(body, dict):
        assert not {"reveal_once_secret", "api_key", "api_key_hash", "credential"} & body.keys()
        for value in body.values():
            no_credentials(value)
    if isinstance(body, list):
        for value in body:
            no_credentials(value)
    if isinstance(body, str):
        assert not any(token in body for token in issued)

def board(label):
    result = request(f"board.create.{label}", "POST", "/boards", "/api/v1/boards", 201, {
        "name": f"R5 {attempt} {label}", "description": "Temporary native governance fixture",
    })
    assert result["name"] == f"R5 {attempt} {label}" and result["owner_id"] == "local-user"
    return replay.remember(label + "-board", result["id"])

def agent(label, preset):
    result = request(f"agent.create.{label}", "POST", "/agents", "/api/v1/agents", 201, {
        "name": "Agent " + label, "description": "Disposable operator fixture",
        "preset_id": preset, "permission_flags": {"board": {"analytics_read": False}},
    })
    item = result["agent"]
    assert item["is_active"] and item["preset_id"] == preset
    no_credentials(item)
    return replay.remember(label + "-agent", item["id"]), result["reveal_once_secret"]

def list_agents(name, identity=None, *, preserve=False):
    route = "/api/v1/agents" if identity is None else "/api/v1/agents/board/{board_id}"
    uri = "/agents" if identity is None else f"/agents/board/{identity}"
    result = request(name, "GET", uri, route, preserve=preserve)
    no_credentials(result)
    return {row["id"]: row for row in result}

def grant(name, agent_id, board_id, status=201):
    return request(name, "POST", f"/agents/{agent_id}/boards/{board_id}", grant_route, status)

def lite_auth(name, token, status, agent_id):
    if edition != "candidate":
        return
    result = request(name, "GET", "/me/agent-profile", status=status, token=token)
    if status == 200:
        assert result["id"] == agent_id
        no_credentials(result)
    auth_observations[name] = status

def exercise():
    work = board("work")
    control = board("control")
    presets = request("presets.fixture", "GET", "/presets")
    preset, = (item for item in presets if item["name"] == "Full Control")
    preset_id = replay.remember("builtin-full-control", preset["id"])
    assert list_agents("agent.list.work.initial", work) == {}
    request("agent.list.board_missing", "GET", f"/agents/board/{missing}", "/api/v1/agents/board/{board_id}", 404)
    primary, key = agent("primary", preset_id)
    disposable, _ = agent("disposable", preset_id)
    first = list_agents("agent.list.catalog")
    assert {primary, disposable} <= first.keys()
    uri = f"/agents/{primary}"
    assert request("agent.get.created", "GET", uri, agent_route) == first[primary]
    request("agent.get.missing", "GET", f"/agents/{missing}", agent_route, 404)
    invalid = {"permission_flags": {"board": {"read": "true"}}}
    request("agent.update.nonboolean", "PATCH", uri, agent_route, 422, invalid)
    changed = request("agent.update.profile", "PATCH", uri, agent_route, payload={
        "name": "Agent primary edited", "description": "Updated locally", "objective": "Validate isolated changes",
    })
    assert changed["objective"] == "Validate isolated changes" and changed["id"] == primary
    request("agent.update.missing", "PATCH", f"/agents/{missing}", agent_route, 404, {"name": "Missing"})

    for name, agent_id, board_id in (("primary_work", primary, work), ("primary_control", primary, control),
                                     ("disposable_work", disposable, work)):
        result = grant("grant." + name, agent_id, board_id)
        replay.remember(name + "-grant", result["id"])
        assert result["board_id"] == board_id and result["agent_id"] == agent_id
    grant("grant.duplicate", primary, work, 409)
    grant("grant.missing_board", primary, missing, 404)
    grant("grant.missing_agent", missing, work, 404)
    rule = {"permission_overrides": {"board": {"analytics_read": False}}}
    grant_uri = f"/agents/{primary}/boards/{work}"
    updated = request("grant.patch", "PATCH", grant_uri, grant_route, payload=rule)
    assert updated["permission_overrides"] == rule["permission_overrides"]
    request("grant.patch.invalid", "PATCH", grant_uri, grant_route, 422, {
        "permission_overrides": {"board": {"read": "false"}},
    })
    assert list_agents("agent.list.work.overridden", work)[primary]["permission_overrides"] == rule["permission_overrides"]
    assert list_agents("agent.list.control.unmodified", control)[primary]["permission_overrides"] is None

    lite_auth("credential.initial", key, 200, primary)
    rotated = request("agent.rotate", "POST", uri + "/regenerate-key", agent_route + "/regenerate-key")
    assert rotated["agent"]["id"] == primary and rotated["reveal_once_secret"] != key
    no_credentials(rotated["agent"])
    new_key = rotated["reveal_once_secret"]
    lite_auth("credential.old_refused", key, 401, primary)
    lite_auth("credential.new_accepted", new_key, 200, primary)
    request("agent.rotate.missing", "POST", f"/agents/{missing}/regenerate-key", agent_route + "/regenerate-key", 404)

    # Delete only the disposable agent created in this fixture.
    request("agent.delete.disposable", "DELETE", f"/agents/{disposable}", agent_route, 204)
    request("agent.delete.already_missing", "DELETE", f"/agents/{disposable}", agent_route, 404)
    assert disposable not in list_agents("agent.list.work.after_delete", work)
    assert disposable not in list_agents("agent.list.catalog.final", preserve=True)
    control_grant = f"/agents/{primary}/boards/{control}"
    request("grant.revoke.control", "DELETE", control_grant, grant_route, 204)
    request("grant.revoke.already_missing", "DELETE", control_grant, grant_route, 404)
    request("grant.patch.revoked", "PATCH", control_grant, grant_route, 404, rule)
    assert list_agents("agent.list.control.final", control, preserve=True) == {}
    assert set(list_agents("agent.list.work.final", work, preserve=True)) == {primary}
    final = request("agent.get.final", "GET", uri, agent_route, preserve=True)
    assert final["description"] == "Updated locally"
    no_credentials(final)

    share_uri = f"/boards/{work}/shares"
    assert request("shares.list.empty", "GET", share_uri, share_route) == []
    shared = request("shares.create", "POST", share_uri, share_route, 201,
                     {"user_id": "fixture-reviewer", "permission": "viewer"})
    share = replay.remember("primary-share", shared["id"])
    peer = request("shares.create.peer", "POST", share_uri, share_route, 201,
                   {"user_id": "fixture-reader", "permission": "viewer"})
    peer_id = replay.remember("peer-share", peer["id"])
    updated = request("shares.update", "PATCH", f"{share_uri}/{share}", role_route, payload={"permission": "editor"})
    assert updated["permission"] == "editor" and updated["user_id"] == shared["user_id"]
    foreign_share = f"/boards/{control}/shares/{share}"
    request("shares.update.foreign", "PATCH", foreign_share, role_route, 404, {"permission": "editor"})
    request("shares.revoke.foreign", "DELETE", foreign_share, role_route, 404)
    request("shares.update.invalid", "PATCH", f"{share_uri}/{share}", role_route, 422, {"permission": "unknown"})
    request("shares.revoke.peer", "DELETE", f"{share_uri}/{peer_id}", role_route, 204)
    request("shares.revoke.missing", "DELETE", f"{share_uri}/{peer_id}", role_route, 404)
    final_share, = request("shares.list.final", "GET", share_uri, share_route, preserve=True)
    assert final_share == updated
    assert request("shares.list.control", "GET", f"/boards/{control}/shares", share_route) == []

    # Separate disposable board deletion leaves the surviving workspace and shares readable.
    request("board.delete.control", "DELETE", f"/boards/{control}", board_route, 204)
    request("board.delete.missing", "DELETE", f"/boards/{control}", board_route, 404)
    listed = request("board.list.final", "GET", "/boards", "/api/v1/boards", preserve=True)
    assert work in {item["id"] for item in listed} and control not in {item["id"] for item in listed}
    return new_key, primary

try:
    replay.origin = ready(1)
    survivor_key, survivor = exercise()
    (root / "restart").touch()
    replay.origin = ready(2)
    for case, (uri, route, status) in readbacks.items():
        # Revoked Board grants on a deleted Board are not included in the unchanged readback set.
        if case == "agent.list.control.final":
            continue
        request(case + ".restart", "GET", uri, route, status)
        assert replay.cases[case] == replay.cases[case + ".restart"], case
    lite_auth("credential.after_restart", survivor_key, 200, survivor)
    (root / "stop").touch()
    print(edition, "paired REST cases", sum(case["route"] is not None for case in replay.cases.values()))
finally:
    write_json(root / f"raw-{attempt}.json", replay.cases)
    write_json(root / f"ids-{attempt}.json", replay.ids)
    write_json(root / f"auth-{attempt}.json", auth_observations)

