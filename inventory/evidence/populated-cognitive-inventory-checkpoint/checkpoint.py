"""Capture simultaneous logical and physical graph observations using only read routes."""
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

directory = Path(sys.argv[1])
original = (directory / "serve-1.log").read_text(encoding="utf-8", errors="replace")
server = (directory / "serve-9.log").read_text(encoding="utf-8", errors="replace")
origins = re.findall(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", server)
opener = build_opener(ProxyHandler({}))

def get(origin, path, **query):
    url = origin + "/api/v1" + path + ("?" + urlencode(query) if query else "")
    try:
        response = opener.open(Request(url, method="GET"), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw.decode(errors="replace")
        return {"status": response.status, "body": body}

for origin in reversed(origins):
    try:
        boards = get(origin, "/boards")
    except (URLError, TimeoutError):
        continue
    if boards["status"] == 200:
        break
else:
    raise RuntimeError("The disposable runtime is no longer available")

board, = (row["id"] for row in boards["body"] if row["name"] == "R5 graph projection proof")
database, = (directory / "home").rglob("pulse.db")
assert database.resolve().is_relative_to(directory.resolve())
def roles():
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=5) as conn:
        specs = conn.execute("select id, title, status, version from specs where board_id=? order by title", (board,)).fetchall()
        return specs

before = roles()
specs = {title: id for id, title, _, _ in before}
assert set(specs) == {"R5 proof source", "R5 proof middle", "R5 proof destination"}
assert all(row[2] == "draft" for row in before)
calls = {
    "relational": get(origin, f"/boards/{board}/lineage-graph", entity_type="spec",
                      entity_id=specs["R5 proof destination"], view="dependency", dependency_scope="lineage"),
    "physical": get(origin, f"/kg/boards/{board}/graph", graph_layer="all"),
    "stats": get(origin, f"/kg/boards/{board}/stats"),
    "health": get(origin, "/kg/health", board_id=board),
    "inventory": get(origin, "/kg/cognitive-effectiveness/inventory", board_id=board),
}
assert all(calls[key]["status"] == 200 for key in ("relational", "physical", "stats", "health"))
assert before == roles()
with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=6) as conn:
    assert conn.execute("pragma integrity_check").fetchall() == [("ok",)]
    queue = conn.execute("select artifact_id,status,attempts,last_error from consolidation_queue where board_id=? order by artifact_id",
                         (board,)).fetchall()
writes = [line for line in original.splitlines()
          if f"POST /api/v1/boards/{board}/specs/" in line and "/dependencies HTTP/1.1" in line]
assert len(writes) == 3 and all("201 Created" in line for line in writes)
record = {"original_stores_used": False, "board": board, "specs": specs, "writes": writes,
          "spec_rows_preserved": True, "integrity": "ok", "queue": queue, "native": calls}
(directory / "materialized-checkpoint.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                                                       encoding="utf-8", newline="\n")
print(directory.name, {key: result["status"] for key, result in calls.items()},
      len(calls["physical"]["body"]["nodes"]), "physical nodes",
      [row[1] for row in queue])
