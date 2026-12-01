"""Compare the installed cognitive inventory on a populated board with an empty queue."""
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
import json
import sqlite3
import sys

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

home = directory / "home"
assert home.is_relative_to(directory) and not home.exists()
fixture_title = "Settled inventory reference"
graph_path = None
board = None

def call(method, path, expected, payload=None, **query):
    relative = "/api/v1" + path + ("?" + urlencode(query) if query else "")
    data = None if payload is None else json.dumps(payload).encode()
    start = monotonic()
    try:
        response = opener.open(Request(origin + relative, data=data,
                               headers={"Content-Type": "application/json"}, method=method), timeout=22)
    except HTTPError as error:
        response = error
    with response:
        body = json.load(response)
        allowed = expected if isinstance(expected, tuple) else (expected,)
        assert response.status in allowed, (method, relative, response.status, body)
        return {"status": response.status, "elapsed_ms": round(1000 * (monotonic() - start), 1), "body": body}

def sql_read():
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=8) as conn:
        return {
            "integrity": conn.execute("pragma integrity_check").fetchone()[0],
            "spec": conn.execute("select id,title,status,version from specs where id=?", (spec_id,)).fetchall(),
            "queue": conn.execute("select artifact_type,artifact_id,status from consolidation_queue where board_id=?", (board,)).fetchall(),
        }

def wait_for_projection():
    deadline = monotonic() + 100
    while True:
        state = sql_read()
        if not state["queue"]:
            graph = call("GET", graph_path + "/graph", 200, graph_layer="all")["body"]
            rows = [node for node in graph["nodes"] if node["title"] == fixture_title]
            if len(rows) == 1:
                assert graph["metadata"]["edge_read_status"] == "ok"
                assert state["integrity"] == "ok" and state["spec"] == [(spec_id, fixture_title, "draft", 1)]
                return rows[0]["id"], state
        assert monotonic() < deadline, state
        sleep(1.5)

def snapshot(phase):
    graph_id, before = wait_for_projection()
    attempts = []
    for number in range(4):
        graph = call("GET", graph_path + "/graph", 200, graph_layer="all")["body"]
        stats = call("GET", graph_path + "/stats", 200)["body"]
        health = call("GET", "/kg/health", 200, board_id=board)
        inventory = call("GET", "/kg/cognitive-effectiveness/inventory", (200, 503), board_id=board)
        payload = inventory["body"]
        if inventory["status"] == 200:
            assert payload["board_id"] == board and type(payload["artifacts"]) is list and payload["read_only"] is True
        else:
            assert payload["detail"]["error"] == "kg_metric_unavailable"
        hydrated = health["body"]
        assert hydrated["materialization_state"] == "materialized"
        assert any(row["id"] == graph_id and row["title"] == fixture_title for row in graph["nodes"])
        attempts.append({"graph": {"node_count": len(graph["nodes"]), "node": graph_id,
                         "edge_read_status": graph["metadata"]["edge_read_status"]},
                         "stats": {"entity_count": stats["node_counts_by_type"]["Entity"]},
                         "health": {key: hydrated[key] for key in (
                            "metric_status", "classification_reason", "materialization_state", "probe_diagnostics")},
                         "inventory": inventory})
        if number < 3:
            sleep(1.0)
    after = sql_read()
    assert before == after
    phases[phase] = {"relational": before, "graph_id": graph_id, "attempts": attempts}
    write_json(directory / "observations.json", {"original_stores_used": False, "board": board,
                   "spec_id": spec_id, "settings": settings, "phases": phases})
    print(edition, phase, [item["inventory"]["status"] for item in attempts],
          [item["health"]["metric_status"] for item in attempts], flush=True)

settings = {"graph_embedding_mode": "stub", "cleanup_enabled": False, "injected_probe_changes": False}
phases = {}
with serve(edition, directory, home, 1, []) as origin:
    boards = call("GET", "/boards", 200)["body"]
    board, = (item["id"] for item in boards if item["name"] == "My Board")
    graph_path = f"/kg/boards/{board}"
    activated = call("POST", f"/boards/{board}/runtime/activate", 200)["body"]
    assert activated["state"] == "ready"
    data = {"title": fixture_title, "delivery_context": "greenfield"}
    spec_id = call("POST", f"/boards/{board}/specs", 201, data)["body"]["id"]
    snapshot("before_restart")

with serve(edition, directory, home, 2, []) as origin:
    snapshot("after_restart")
    assert phases["before_restart"]["graph_id"] == phases["after_restart"]["graph_id"]
    assert phases["before_restart"]["relational"] == phases["after_restart"]["relational"]
