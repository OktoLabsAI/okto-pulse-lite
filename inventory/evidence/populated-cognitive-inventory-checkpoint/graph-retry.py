"""Read a topology authored through REST from the shipped graph and inventory endpoints."""
from pathlib import Path
import json
import sqlite3
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

repo, root = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

home = root / "home"
assert home.exists() and home.is_relative_to(root)
titles = ("R5 proof source", "R5 proof middle", "R5 proof destination")
directed_titles = sorted([(titles[0], titles[1]), (titles[0], titles[2]), (titles[1], titles[2])])
records = {"original_stores_used": False, "fixture": {"specs": {}, "writes": []}, "phases": {}}

def request(method, path, status, payload=None, **query):
    headers = {"Content-Type": "application/json"}
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(origin + "/api/v1" + path + ("?" + urlencode(query) if query else ""),
                  method=method, data=data, headers=headers)
    try:
        response = opener.open(req, timeout=45)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw.decode(errors="replace")
        assert response.status in ((status,) if isinstance(status, int) else status), (method, path, response.status, body)
        return {"status": response.status, "body": body}

def make_fixture():
    board = request("POST", "/boards", 201, {"name": "R5 graph projection proof"})["body"]["id"]
    path = f"/boards/{board}/specs"
    for title in titles:
        spec_id = request("POST", path, 201, {"title": title, "delivery_context": "greenfield"})["body"]["id"]
        records["fixture"]["specs"][title] = spec_id
    specs = records["fixture"]["specs"]
    for earlier, later in directed_titles:
        source, target = specs[earlier], specs[later]
        detail = request("GET", f"/specs/{target}", 200)["body"]
        response = request("POST", f"{path}/{target}/dependencies", 201, {
            "prerequisite_spec_id": source, "expected_spec_version": detail["version"],
            "expected_spec_edition": detail["edition"], "idempotency_key": f"graph-proof-{len(records['fixture']['writes'])}",
        })
        records["fixture"]["writes"].append({"earlier": earlier, "later": later, "status": response["status"]})
    activation = request("POST", f"/boards/{board}/runtime/activate", 200)
    assert activation["body"]["state"] == "ready"
    records["fixture"]["board"] = board
    return board

def read_topology(board, checkpoint):
    activation_deadline = monotonic() + 60
    activations = []
    while True:
        activation = request("POST", f"/boards/{board}/runtime/activate", (200, 503))
        activations.append(activation)
        if activation["status"] == 200:
            assert activation["body"] == {"board_id": board, "state": "ready"}
            break
        assert activation["body"]["detail"]["code"] == "board_runtime_busy"
        assert activation["body"]["detail"]["retryable"] is True
        if monotonic() >= activation_deadline:
            raise RuntimeError((checkpoint, activations[-1]))
        sleep(2)
    path = f"/kg/boards/{board}"
    end = monotonic() + 150
    while True:
        graph = request("GET", path + "/graph", 200, graph_layer="all")["body"]
        snapshot = root / f"{checkpoint}-first-graph.json"
        if not snapshot.exists():
            write_json(snapshot, graph)
        nodes = {row["id"]: (row["title"], row["node_type"]) for row in graph["nodes"]}
        projected_titles = set(titles) & {title for title, kind in nodes.values() if kind == "Entity"}
        edges = [edge for edge in graph["edges"] if edge["edge_type"] == "precedes"]
        pairs = sorted((nodes[edge["source"]][0], nodes[edge["target"]][0]) for edge in edges
                       if edge["source"] in nodes and edge["target"] in nodes)
        if projected_titles == set(titles) and len(edges) == len(pairs) and pairs == directed_titles:
            break
        if monotonic() >= end:
            raise RuntimeError((checkpoint, projected_titles, pairs, graph["metadata"]))
        sleep(2)
    assert graph["metadata"]["edge_read_status"] == "ok" and graph["next_cursor"] is None
    stats = request("GET", path + "/stats", 200)["body"]
    assert stats["node_counts_by_type"]["Entity"] >= 3
    health = request("GET", "/kg/health", 200, board_id=board)["body"]
    inventory = request("GET", "/kg/cognitive-effectiveness/inventory", (200, 503), board_id=board)
    if inventory["status"] == 200:
        assert inventory["body"]["board_id"] == board and inventory["body"]["read_only"] is True
    else:
        assert inventory["body"]["detail"]["error"] == "kg_metric_unavailable"
    records["phases"][checkpoint] = {
        "activations": activations,
        "graph": graph, "stats": stats,
        "health": {key: health[key] for key in ("metric_status", "materialization_state", "classification_reason")},
        "cognitive_inventory": inventory,
        "directed_titles": pairs,
    }
    write_json(root / "readbacks.json", records)
    print(edition, checkpoint, len(nodes), len(pairs), inventory["status"], flush=True)

with serve(edition, root, home, 9, []) as origin:
    board, = (row["id"] for row in request("GET", "/boards", 200)["body"]
              if row["name"] == "R5 graph projection proof")
    records["fixture"]["board"] = board
    specs = request("GET", f"/boards/{board}/specs", 200)["body"]
    if isinstance(specs, dict):
        specs = specs["items"]
    records["fixture"]["specs"] = {row["title"]: row["id"] for row in specs}
    assert set(records["fixture"]["specs"]) == set(titles)
    log = (root / "serve-1.log").read_text(encoding="utf-8", errors="replace")
    writes = [line for line in log.splitlines()
              if f"POST /api/v1/boards/{board}/specs/" in line and "/dependencies HTTP/1.1" in line]
    assert len(writes) == 3 and all("201 Created" in line for line in writes)
    records["fixture"]["dependency_access_log"] = writes
    relational = request("GET", f"/boards/{board}/lineage-graph", 200, entity_type="spec",
                         entity_id=records["fixture"]["specs"][titles[-1]],
                         view="dependency", dependency_scope="lineage")["body"]
    by_ref = {f"spec:{spec_id}": title for title, spec_id in records["fixture"]["specs"].items()}
    pairs = sorted((by_ref[edge["source"]], by_ref[edge["target"]])
                   for edge in relational["edges"] if edge["relationship"] == "precedes")
    assert pairs == directed_titles
    records["fixture"]["relational_precedes"] = pairs
    read_topology(board, "first_read")
with serve(edition, root, home, 10, []) as origin:
    read_topology(board, "restart")

database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
    assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
records["integrity"] = "ok"
write_json(root / "readbacks.json", records)
