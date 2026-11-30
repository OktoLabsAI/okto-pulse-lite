import importlib
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

from server import opener, serve, write_json

edition = sys.argv[1]
assert edition in ("baseline", "lite")
lab = Path(__file__).resolve().parent
directory = lab / edition
directory.mkdir()
home = directory / "home"
sources = []
package = "okto_pulse.core" if edition == "baseline" else "core"
types = importlib.import_module(package + ".kg.schema_contract").NODE_TYPES


def call(method, path, query=None, body=None, *, expected=None):
    query_string = "?" + urlencode(query) if query else ""
    request = Request(origin + "/api/v1" + path + query_string,
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(request, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        data = json.load(response)
        if expected is not None:
            assert response.status == expected, (method, path, response.status, data)
        return {"status": response.status, "body": data}


def observe(board):
    health = call("GET", "/kg/health", {"board_id": board}, expected=200)["body"]
    result = call("GET", "/kg/cognitive-effectiveness/inventory", {"board_id": board})
    return {"health": {key: health.get(key) for key in
                       ("metric_status", "classification_reason", "probe_diagnostics")}, "inventory": result}


with serve(edition, directory, home, 1, sources) as origin:
    made = call("POST", "/boards", body={"name": "Materialized cognitive inventory probe"}, expected=201)
    board = made["body"]["id"]
    write_json(directory / "fixture.json", {"board": board})
    path = f"/boards/{board}"
    call("POST", path + "/runtime/activate", expected=200)
    spec = call("POST", path + "/specs", body={
        "title": "Inventory probe Spec", "delivery_context": "greenfield",
    }, expected=201)["body"]
    stats = call("GET", f"/kg/boards/{board}/stats", expected=200)["body"]
    observed = {"stats": {key: stats.get(key) for key in ("graph_schema_version", "node_counts_by_type")}}
    observed["before_probes"] = observe(board)
    queries = {}
    for node in types:
        statements = {
            "relevance": f"MATCH (n:{node}) RETURN n.relevance_score",
            "layer": f"MATCH (n:{node}) RETURN n.graph_layer, n.maturity_status",
        }
        for label, cypher in statements.items():
            result = call("POST", f"/kg/boards/{board}/cypher", {"cypher": cypher, "max_rows": 10})
            data = result["body"]
            queries[f"{node}.{label}"] = {
                "status": result["status"], "columns": data.get("columns"),
                "rows": data.get("rows"), "error": data.get("detail"),
                "query_state": data.get("query_state"),
            }
    observed["scalar_queries"] = queries
    observed["after_probes"] = observe(board)
    write_json(directory / "first.json", observed)
    print(edition, "scalar query status",
          {key: result["status"] for key, result in queries.items()}, flush=True)
    print(edition, "inventory:", observed["after_probes"]["inventory"]["status"], flush=True)
with serve(edition, directory, home, 2, sources) as origin:
    restored = call("GET", f"/specs/{spec['id']}", expected=200)["body"]
    assert restored["title"] == spec["title"]
    restarted = observe(board)
    write_json(directory / "second.json", restarted)
    print(edition, "restarted inventory:", restarted["inventory"]["status"], flush=True)
