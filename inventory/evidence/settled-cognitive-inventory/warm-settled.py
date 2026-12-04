"""Warm the real read endpoints once and check the same settled fixture again."""
import json
from pathlib import Path
import sqlite3
import sys
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

original = json.loads((directory / "observations.json").read_bytes())
assert original["original_stores_used"] is False
home = directory / "home"
board, spec_id = original["board"], original["spec_id"]
graph_id = original["phases"]["after_restart"]["graph_id"]
assert home.is_dir() and home.is_relative_to(directory)
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())

def sql_state():
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=6) as conn:
        return {"integrity": conn.execute("pragma integrity_check").fetchone()[0],
                "spec": [list(row) for row in conn.execute("select id,title,status,version from specs where id=?", (spec_id,))],
                "queue": conn.execute("select artifact_type,artifact_id,status from consolidation_queue where board_id=?", (board,)).fetchall()}

def get(path, **params):
    path = "/api/v1" + path + ("?" + urlencode(params) if params else "")
    try:
        response = opener.open(Request(origin + path), timeout=25)
    except HTTPError as error:
        response = error
    with response:
        return {"status": response.status, "body": json.load(response)}

def read_inventory():
    health = get("/kg/health", board_id=board)
    inventory = get("/kg/cognitive-effectiveness/inventory", board_id=board)
    assert health["status"] == 200 and health["body"]["materialization_state"] == "materialized"
    assert inventory["status"] in {200, 503}
    if inventory["status"] == 200:
        assert inventory["body"]["board_id"] == board and inventory["body"]["read_only"] is True
    else:
        assert inventory["body"]["detail"]["error"] == "kg_metric_unavailable"
    return {"health": {key: health["body"][key] for key in ("metric_status", "probe_diagnostics")},
            "inventory": inventory}

with serve(edition, directory, home, 3, []) as origin:
    before = sql_state()
    assert before == original["phases"]["after_restart"]["relational"]
    cold = read_inventory()
    global_search = get("/kg/global/search", q="Settled inventory reference", limit=1)
    stats = get(f"/kg/boards/{board}/stats")
    graph = get(f"/kg/boards/{board}/graph", graph_layer="all")
    assert global_search["status"] == stats["status"] == graph["status"] == 200
    assert graph["body"]["metadata"]["edge_read_status"] == "ok"
    assert any(node["id"] == graph_id for node in graph["body"]["nodes"])
    attempts = []
    for _ in range(10):
        attempts.append(read_inventory())
        if len(attempts) >= 2 and [row["inventory"]["status"] for row in attempts[-2:]] == [200, 200]:
            break
        sleep(1.25)
    assert sql_state() == before
    write_json(directory / "warm-readback.json", {"original_stores_used": False, "board": board, "graph_id": graph_id,
               "relational": before, "cold": cold, "warmups": {
                   "global_search": global_search["status"], "stats": stats["status"], "graph": graph["status"]},
               "attempts": attempts})
    print(edition, cold["inventory"]["status"], [row["inventory"]["status"] for row in attempts], flush=True)
