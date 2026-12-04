"""Verify browser-authored Spec dependency links and tombstones across installed restarts."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

directory.mkdir()
home = directory / "home"
assert home.resolve().is_relative_to(directory.resolve())

def api(method, path, payload=None, *, expected=200):
    request = Request(origin + "/api/v1" + path, method=method,
                      headers={"Content-Type": "application/json"},
                      data=None if payload is None else json.dumps(payload).encode())
    try:
        response = opener.open(request, timeout=60)
    except HTTPError as error:
        response = error
    with response:
        body = json.load(response)
        assert response.status == expected, (method, path, response.status, expected, body)
        return body

REASON = "The first draft no longer depends on this prerequisite."

def wait_for_browser(phase):
    signal = directory / f"browser-{phase}.done"
    deadline = monotonic() + 480
    while not signal.is_file():
        assert monotonic() < deadline, f"Browser phase {phase} did not finish"
        sleep(0.25)

def state(subject):
    spec = api("GET", f"/specs/{subject}")
    return {key: spec[key] for key in ("id", "title", "status", "version", "edition")}

def read_links(board, case, active):
    route = f"/boards/{board}/specs/{{}}/dependencies"
    outgoing = api("GET", route.format(case["spec"]) + "?direction=depends_on&active_state=all")
    incoming = api("GET", route.format(case["target"]) + "?direction=required_by&active_state=all")
    out, = outgoing["items"]
    inc, = incoming["items"]
    assert out["id"] == inc["id"]
    assert out["active"] is active and inc["active"] is active
    assert out["dependent_spec_id"] == case["spec"] and out["prerequisite_spec_id"] == case["target"]
    current = state(case["spec"])
    assert current["edition"] == case["initial"]["edition"] and current["status"] == "draft"
    assert state(case["target"]) == case["target_initial"]
    assert current["version"] == case["initial"]["version"] + (1 if active else 2)
    if active:
        assert not out.get("removed_at")
    else:
        assert out["removal_reason"] == inc["removal_reason"] == REASON and out["removed_at"]
        assert out["removed_at_spec_version"] == current["version"]
        assert api("GET", route.format(case["spec"]))["items"] == []
    return {"outgoing": out, "incoming": inc, "spec": current}

fixture = {"edition": edition, "original_stores_used": False, "board_name": "Dependency audit Board", "cases": {}}
runtime = "baseline" if edition == "tagged" else "lite"
with serve(runtime, directory, home, 1, []) as origin:
    board = api("POST", "/boards", {"name": fixture["board_name"]}, expected=201)["id"]
    fixture["board"] = board
    root = f"/boards/{board}/specs"
    for device in ("desktop", "mobile"):
        title = f"Dependency audit source {device}"
        target_title = f"Dependency audit prerequisite {device}"
        spec = api("POST", root, {"title": title, "delivery_context": "greenfield"}, expected=201)["id"]
        target = api("POST", root, {"title": target_title, "delivery_context": "greenfield"}, expected=201)["id"]
        assert api("GET", f"/boards/{board}/specs/{spec}/dependencies")["items"] == []
        fixture["cases"][device] = {"title": title, "spec": spec, "target_title": target_title, "target": target,
                                    "initial": state(spec), "target_initial": state(target)}
    write_json(directory / "ready-1.json", {**fixture, "origin": origin})
    print(edition, "ready for keyboard addition", flush=True)
    wait_for_browser(1)
    fixture["after_add"] = {device: read_links(board, case, True) for device, case in fixture["cases"].items()}

with serve(runtime, directory, home, 2, []) as origin:
    fixture["after_restart"] = {device: read_links(board, case, True) for device, case in fixture["cases"].items()}
    assert fixture["after_restart"] == fixture["after_add"]
    write_json(directory / "ready-2.json", {**fixture, "origin": origin, "reason": REASON})
    print(edition, "restarted with both persisted dependences", flush=True)
    wait_for_browser(2)
    fixture["after_remove"] = {device: read_links(board, case, False) for device, case in fixture["cases"].items()}
    assert all(s["outgoing"]["id"] == fixture["after_add"][device]["outgoing"]["id"]
               for device, s in fixture["after_remove"].items())
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    fixture["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
assert fixture["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", fixture)
