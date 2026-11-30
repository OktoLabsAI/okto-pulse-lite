from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

edition = sys.argv[1]
directory = Path(__file__).resolve().parent / edition
home = (directory / "home").resolve(strict=True)
assert home.is_relative_to(Path(__file__).resolve().parent)
origin = json.loads((directory / "ready-1.json").read_bytes())["origin"]
opener = build_opener(ProxyHandler({}))
target = json.loads((directory / "fixture.json").read_bytes())["board"]

def call(method, path, query=None):
    request = Request(origin + "/api/v1" + path + ("?" + urlencode(query) if query else ""), method=method)
    try:
        response = opener.open(request, timeout=45)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        return {"status": response.status, "body": json.loads(raw) if raw else None}

def observation(board):
    params = {"board_id": board}
    h = call("GET", "/kg/health", params)
    i = call("GET", "/kg/cognitive-effectiveness/inventory", params)
    return {"board": board, "health": h, "inventory": i}

legacy = str(uuid4())
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)
with sqlite3.connect(db, timeout=30) as conn:
    conn.execute("""INSERT INTO boards(id, name, owner_id, realm_id, created_at, updated_at)
                    SELECT ?, 'Isolated legacy Board with no graph or sources', owner_id, realm_id, created_at, updated_at
                    FROM boards WHERE id = ?""", (legacy, target))
    assert conn.execute("SELECT changes()").fetchone() == (1,)

prefix = "okto_pulse.core" if edition == "baseline" else "core"
types = __import__(prefix + ".kg.schema_contract", fromlist=["NODE_TYPES"]).NODE_TYPES
result = {}
result["legacy_empty"] = observation(legacy)
print("legacy empty", result["legacy_empty"]["health"]["body"].get("classification_reason"),
      result["legacy_empty"]["inventory"]["status"], flush=True)
if result["legacy_empty"]["inventory"]["status"] == 200:
    result["filter_absent"] = call("GET", "/kg/cognitive-effectiveness/inventory",
                                  {"board_id": legacy, "artifact_id": "spec:" + str(uuid4())})
    result["working"] = call("GET", "/kg/cognitive-effectiveness/inventory",
                             {"board_id": legacy, "graph_layer": "working", "include_candidate_logs": "true"})
result["graph_stats"] = call("GET", f"/kg/boards/{target}/stats")
result["query"] = call("POST", f"/kg/boards/{target}/cypher",
                       {"cypher": "MATCH (n:Decision) RETURN n.relevance_score", "max_rows": 1})
for name in ("graph_stats", "query"):
    row = result[name]
    print(name, row["status"], row["body"].get("detail"), flush=True)
result["second_materialized_check"] = observation(target)
(directory / "legacy-probe.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

