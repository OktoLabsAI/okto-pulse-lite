"""Start installed Guideline keyboard fixtures and reconcile browser writes."""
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

fixture = {"edition": edition, "original_stores_used": False, "cases": {}}
with serve("baseline" if edition == "tagged" else "lite", directory, home, 1, []) as origin:
    for device in ("desktop", "mobile"):
        name = f"Guideline keyboard {device}"
        title = f"Recovery procedure for {device}"
        board = api("POST", "/boards", {"name": name}, expected=201)
        guideline = api("POST", "/guidelines", {"title": title, "content": "Record the recovery point before retrying.",
                                               "tags": ["keyboard", device]}, expected=201)
        candidates = api("GET", "/guidelines/default-candidates")["candidates"]
        source, = (row for row in candidates if row["guideline_id"] == guideline["id"])
        assert not api("GET", f"/boards/{board['id']}/guidelines")
        fixture["cases"][device] = {"board": board["id"], "board_name": name, "title": title,
                                     "guideline": guideline["id"], "revision": source["head_revision"]["revision_id"]}
    write_json(directory / "ready.json", {**fixture, "origin": origin})
    print(edition, "ready", flush=True)
    done = directory / "browser.done"
    deadline = monotonic() + 540
    while not done.is_file():
        assert monotonic() < deadline, "Guideline browser did not finish"
        sleep(0.25)
    for case in fixture["cases"].values():
        active, = api("GET", f"/boards/{case['board']}/guidelines")
        assert active["id"] == case["guideline"] and active["guideline"]["revision_id"] == case["revision"]
        assert active["binding_revision"] == 1 and active["enforcement"] == "advisory"
        case["binding"] = {"revision": active["binding_revision"], "enforcement": active["enforcement"],
                           "content": active["guideline"]["content"]}
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    fixture["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
assert fixture["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", fixture)
