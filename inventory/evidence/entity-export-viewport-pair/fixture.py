"""Seed a disposable Board in the installed package for Entity Export."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

repo, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in ("baseline", "lite")
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work / "home"
assert home.resolve().is_relative_to(work.resolve()) and not home.exists()
label = "Entity export audit Board"
descriptions = {
    "story": "The operator can retrieve a stable fixture report.",
    "spec": "The preview report must preserve this exact Spec description.",
}
replay = Replay(work)

def subjects(phase):
    fields = ("id", "title", "description", "status", "version", "edition", "topic_id", "updated_at")
    values = {}
    for entity, route in (("story", "stories"), ("spec", "specs")):
        row = replay.call(f"read-{phase}-{entity}", "GET", f"/{route}/{ids[entity]}", 200)
        values[entity] = {key: row.get(key) for key in fields}
    database, = home.rglob("pulse.db")
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return values

with serve(edition, work, home, 1, []) as origin:
    replay.origin = origin
    board = replay.call("create-board", "POST", "/boards", 201, {"name": label})["id"]
    replay.call("activate", "POST", f"/boards/{board}/runtime/activate", 200, {})
    topic = replay.call("create-topic", "POST", f"/boards/{board}/topics", 201, {"name": "Export audit topic"})["id"]
    ids = {
        "story": replay.call("create-story", "POST", f"/boards/{board}/stories", 201, {
            "title": "Export audit Story", "description": descriptions["story"], "topic_id": topic,
            "actor": "operator", "goal": "Retrieve the report", "benefit": "Review the current edition",
        })["id"],
        "spec": replay.call("create-spec", "POST", f"/boards/{board}/specs", 201, {
            "title": "Export audit Spec", "description": descriptions["spec"], "delivery_context": "greenfield",
        })["id"],
    }
    initial = subjects("before")
    write_json(work / "before.json", initial)
    for entity, identity in ids.items():
        preflight = replay.call(f"preflight-{entity}", "POST", f"/boards/{board}/entity-exports/{entity}/{identity}/preflight",
                                200, {"scope": "current"})
        assert preflight["complete_for_actor"] and set(preflight["formats"]) == {"markdown", "html"}
    write_json(work / "ready.json", {"origin": origin, "edition": edition, "original_stores_used": False})
    deadline = monotonic() + 480
    while not (work / "browser.done").is_file():
        assert monotonic() < deadline, "Browser did not complete"
        sleep(0.25)
    after = subjects("after")
with serve(edition, work, home, 2, []) as origin:
    replay.origin = origin
    restarted = subjects("restart")
assert initial == after == restarted
write_json(work / "observed.json", {"edition": edition, "before": initial, "after": after, "restart": restarted,
                                    "sqlite_integrity": "ok", "original_stores_used": False})


