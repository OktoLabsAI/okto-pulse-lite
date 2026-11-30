"""Reopen disposable installed Spec records after the browser saves both editors."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from urllib.request import Request

repo, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

def get(origin, path):
    with opener.open(Request(origin + "/api/v1" + path), timeout=30) as response:
        return json.load(response)

assert edition in {"baseline", "lite"}
home = work / "home"
assert not home.exists() and home.is_relative_to(work)
with serve(edition, work, home, 1, []) as origin:
    write_json(work / "ready.json", {"origin": origin, "original_stores_used": False})
    signal = work / "browser-records.json"
    end = monotonic() + 360
    while not signal.exists():
        if monotonic() > end:
            raise RuntimeError("Browser fixture timed out")
        sleep(0.25)
    saved = json.loads(signal.read_bytes())

def state(spec):
    decision, = spec["decisions"]
    scenario, = spec["test_scenarios"]
    return {"status": spec["status"], "version": spec["version"],
            "decision": {key: decision[key] for key in ("title", "status", "verification")},
            "scenario": {key: scenario[key] for key in ("id", "verification_method", "status")}}

results = {}
with serve(edition, work, home, 2, []) as origin:
    for viewport, record in saved.items():
        current = state(get(origin, "/specs/" + record["spec_id"]))
        assert current == record["state"], (viewport, current, record)
        results[viewport] = current
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
    integrity = connection.execute("PRAGMA integrity_check").fetchall()
    assert integrity == [("ok",)]
write_json(work / "restart.json", {"original_stores_used": False, "integrity": "ok", "cases": results})
