"""Replay graph and Discovery consumers against installed editions."""
import json
from datetime import datetime, timedelta
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urlencode
from urllib.request import Request
from uuid import UUID, uuid5, NAMESPACE_URL

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

root = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
replay = Replay(root)
replay.origin = json.loads((root / ("ready-1.json" if phase in {"before","resume"} else "ready-2.json")).read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", replay.origin)
state = {}

def call(label, path, template, *, method="GET", status=200, payload=None, query=None):
    if query:
        path += "?" + urlencode(query, doseq=True)
    return replay.call(label, method, path, status, payload, "/api/v1" + template)

def fixture(label, path, template, payload):
    body = call("fixture." + label, path, template, method="POST", payload=payload, status=201)
    state[label] = replay.remember(label, body["id"])
    return body

def discovery_data():
    database, = list((root / "home").rglob("pulse.db"))
    assert database.resolve(strict=True).is_relative_to((root / "home").resolve(strict=True))
    target, peer = state["board"], state["peer"]
    def fixture_id(key):
        return str(uuid5(NAMESPACE_URL, "urn:okto-r5-exploration:" + key))
    saved_rows = [
        (fixture_id("target-saved"), target, "Pinned fixture lookup", "cedar", json.dumps({"status": "active"}), "local-user", "2026-10-02T00:00:00"),
        (fixture_id("peer-saved"), peer, "Peer-only lookup", "tulip", json.dumps({"status": "active"}), "peer-user", "2026-10-01T00:00:00"),
    ]
    times = datetime(2026, 10, 1)
    history_rows = [
        (fixture_id(f"history-{index}"), target, "local-user", f"fixture query {index:02}", index, (times + timedelta(minutes=index)).isoformat())
        for index in range(52)
    ] + [
        (fixture_id("history-other-user"), target, "peer-user", "hidden user history", 7, "2026-10-03T00:00:00"),
        (fixture_id("history-other-board"), peer, "local-user", "peer board history", 8, "2026-10-04T00:00:00"),
    ]
    with sqlite3.connect(database, timeout=15) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executemany("INSERT INTO discovery_saved_searches(id,board_id,name,query,filters_json,created_by,created_at) VALUES (?,?,?,?,?,?,?)", saved_rows)
        conn.executemany("INSERT INTO discovery_search_history(id,board_id,user_id,query,result_count,searched_at) VALUES (?,?,?,?,?,?)", history_rows)

def fixtures():
    board = fixture("board", "/boards", "/boards", {"name": "Explorer fixture"})["id"]
    peer = fixture("peer", "/boards", "/boards", {"name": "Peer explorer fixture"})["id"]
    path, template = f"/boards/{board}/specs", "/boards/{board_id}/specs"
    specs = {}
    for label, title in (("A", "Cedar source"), ("B", "Cedar intermediate"), ("C", "Cedar destination")):
        specs[label] = fixture(label, path, template, {"title": title, "delivery_context": "greenfield", "description": "Canonical lineage export fixture."})
    fixture("peer_spec", f"/boards/{peer}/specs", template, {"title": "Cedar peer-only", "delivery_context": "greenfield"})
    for dependent, prerequisite in (("B", "A"), ("C", "A"), ("C", "B")):
        spec = specs[dependent]
        latest = call(f"fixture.spec.{prerequisite}.{dependent}", "/specs/" + spec["id"], "/specs/{spec_id}")
        data = {"prerequisite_spec_id": specs[prerequisite]["id"], "expected_spec_version": latest["version"],
                "expected_spec_edition": latest["edition"], "idempotency_key": f"r5-{dependent}-{prerequisite}"}
        response = call(f"fixture.dep.{prerequisite}.{dependent}", f"{path}/{spec['id']}/dependencies",
            template + "/{spec_id}/dependencies", method="POST", status=201, payload=data)
        dependency = response.get("dependency_id") or (response.get("dependency") or {}).get("id")
        if dependency:
            try:
                replay.remember(f"dependency_{prerequisite}_{dependent}", dependency)
            except ValueError:
                replay.ids[dependency] = f"dependency_{prerequisite}_{dependent}"
        state[f"dep.{prerequisite}.{dependent}"] = response
    ready = call("fixture.board.activate", f"/boards/{board}/runtime/activate", "/boards/{board_id}/runtime/activate", method="POST")
    assert ready == {"board_id": board, "state": "ready"}
    discovery_data()

def run_lineage(suffix=""):
    board, peer, subject = state["board"], state["peer"], state["C"]
    target = f"/boards/{board}/lineage"
    route = "/boards/{board_id}/lineage"
    ref = f"spec:{subject}"
    body = call("lineage.read" + suffix, target, route, query={"subject_ref": ref})
    assert body["subject_ref"] == ref and body["data_source"] == "relational"
    assert {row["subject_ref"] for row in body["items"]} >= {f"spec:{state['A']}", f"spec:{state['B']}"}
    first = call("lineage.first" + suffix, target, route, query={"subject_ref": ref, "limit": 1})
    assert first["next_cursor"] and len(first["items"]) == 1
    rest = call("lineage.next" + suffix, target, route, query={"subject_ref": ref, "limit": 1, "cursor": first["next_cursor"]})
    assert rest["items"] and rest["items"][0]["subject_ref"] != first["items"][0]["subject_ref"]
    call("lineage.invalid_cursor" + suffix, target, route, status=400, query={"subject_ref": ref, "cursor": "invalid-cursor"})
    call("lineage.foreign" + suffix, f"/boards/{peer}/lineage", route, status=404, query={"subject_ref": ref})
    graph_target, graph_route = f"/boards/{board}/lineage-graph", "/boards/{board_id}/lineage-graph"
    args = {"entity_type": "spec", "entity_id": subject}
    call("lineage.graph.lineage" + suffix, graph_target, graph_route, query=args)
    graph = call("lineage.graph.dependencies" + suffix, graph_target, graph_route,
                 query={**args, "view": "dependency", "dependency_scope": "lineage"})
    links = {(edge["source"], edge["target"]) for edge in graph["edges"] if edge["relationship"] == "precedes"}
    assert links == {(f"spec:{state[a]}", f"spec:{state[b]}") for a,b in (("A","B"),("A","C"),("B","C"))}, links
    call("lineage.graph.foreign" + suffix, f"/boards/{peer}/lineage-graph", graph_route, status=404, query=args)

def discovery(suffix=""):
    board, peer = state["board"], state["peer"]
    path, route = f"/discovery/boards/{board}", "/discovery/boards/{board_id}"
    catalog = call("discovery.intents" + suffix, "/discovery/intents", "/discovery/intents")
    assert len(catalog) > 5 and len({item["name"] for item in catalog}) == len(catalog)
    for item in catalog:
        UUID(item["id"])
        replay.ids[item["id"]] = "intent:" + item["name"]
    items = call("discovery.saved" + suffix, path + "/saved-searches", route + "/saved-searches")
    item, = items
    assert item["name"] == "Pinned fixture lookup" and item["filters_json"] == {"status": "active"}
    history = call("discovery.history" + suffix, path + "/search-history", route + "/search-history")
    assert [(item["query"],item["result_count"]) for item in history] == [(f"fixture query {i:02}",i) for i in range(51,1,-1)]
    peer_items = call("discovery.saved.peer" + suffix, f"/discovery/boards/{peer}/saved-searches", route + "/saved-searches")
    assert [item["name"] for item in peer_items] == ["Peer-only lookup"]
    peer_history = call("discovery.history.peer" + suffix, f"/discovery/boards/{peer}/search-history", route + "/search-history")
    assert [item["query"] for item in peer_history] == ["peer board history"]
    bad_board = "87b58954-9174-4f77-9c8e-c8cd311ccbe7"
    for tag, endpoint in (("saved","saved-searches"),("history","search-history")):
        call(f"discovery.{tag}.missing" + suffix, f"/discovery/boards/{bad_board}/{endpoint}", route + "/" + endpoint, status=404)
    sroute = route + "/selector-options"
    first = call("discovery.select.first" + suffix, path+"/selector-options", sroute, query={"q":"Cedar","limit":1})
    second = call("discovery.select.second" + suffix, path+"/selector-options", sroute, query={"q":"Cedar","limit":2,"offset":1})
    assert {item["id"] for item in first["options"] + second["options"]} == {state["A"],state["B"],state["C"]}
    assert all(row["source"] == "board_db_spec_json" and not row["global_refs_used"] for row in (first, second))
    call("discovery.select.unsupported" + suffix, path+"/selector-options", sroute, status=400, query={"selector_kind":"unsupported"})
    call("discovery.select.missing" + suffix, f"/discovery/boards/{bad_board}/selector-options", sroute, status=403)

def explorer_base(suffix=""):
    board = state["board"]
    path, route = f"/kg/boards/{board}/exploration", "/kg/boards/{board_id}/exploration"
    ans = call("exploration.ready" + suffix, path+"/search/readiness/Decision", route+"/search/readiness/{node_type}")
    assert not ans["ready"] and ans["supported"]
    call("exploration.invalid_type" + suffix, path+"/search/readiness/Invalid", route+"/search/readiness/{node_type}", status=500)
    call("exploration.search.missing_index" + suffix, path +"/search", route+"/search", method="POST", status=503,
        payload={"node_type":"Decision","query":"cedar"})
    history = call("exploration.history.initial" + suffix, path+"/history/commits", route+"/history/commits")
    assert history["entries"] == [] and history["next_after"] is None

def save():
    write_json(root / f"raw-{phase}.json", replay.cases)
    write_json(root / f"ids-{phase}.json", replay.ids)
    write_json(root / f"state-{phase}.json", state)

if __name__ == "__main__":
    errors = {}
    if phase != "before":
        state = json.loads((root/"state-before.json").read_bytes())
        replay.ids = json.loads((root/"ids-before.json").read_bytes())
    calls = [fixtures, run_lineage, discovery, explorer_base] if phase == "before" else [run_lineage, explorer_base] if phase == "resume" else [
        lambda: run_lineage(".restart"), lambda: discovery(".restart"),
    ]
    import traceback
    for test in calls:
        try:
            test()
        except Exception:
            errors[test.__name__] = traceback.format_exc()
            print(errors[test.__name__],flush=True)
    save()
    write_json(root / f"errors-{phase}.json", errors)
    print(root.name,phase,len(replay.cases), "requests",len(errors),"group errors",flush=True)
