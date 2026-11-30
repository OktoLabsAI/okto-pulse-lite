"""Read all explicit SDLC states from the installed REST transition registry."""
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
server_kind = "baseline" if edition == "tagged" else "lite"
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

census = json.loads((repo / "inventory/r5-sdlc-transition-census.json").read_bytes())
directory.mkdir()
home = directory / "home"
assert home.is_relative_to(directory) and not home.exists()

def read(path, expectation=200):
    request = Request(origin + "/api/v1" + path, method="GET")
    try:
        response = opener.open(request, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        body = json.load(response)
        assert response.status == expectation, (path, response.status, body)
        return {"status": response.status, "body": body}

subjects = ("stories", "ideations", "refinements", "specs", "cards")
def roster(home, board):
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=30) as conn:
        return {table: conn.execute(f"SELECT count(*) FROM {table} WHERE board_id = ?", (board,)).fetchone()[0]
                for table in subjects}

with serve(server_kind, directory, home, 1, []) as origin:
    boards = read("/boards")["body"]
    board, = [row["id"] for row in boards if row["name"] == "My Board"]
    route = f"/boards/{board}/allowed-transitions"
    before = roster(home, board)
    cases = {}
    for kind, states in census["states"].items():
        for state in states:
            params = urlencode({"entity_type": kind, "current_status": state})
            key = f"{kind}:{state}"
            assert key not in cases
            cases[key] = read(f"{route}?{params}", 400 if key == "card:started" else 200)
    errors = {
        "unknown_type": read(route + "?entity_type=unknown&current_status=draft", 400),
        "unknown_status": read(route + "?entity_type=spec&current_status=unknown", 400),
        "missing_status": read(route + "?entity_type=spec", 400),
    }
    assert roster(home, board) == before
db, = home.rglob("pulse.db")
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
    integrity, = conn.execute("PRAGMA integrity_check").fetchone()
assert integrity == "ok"
write_json(directory / "observed.json", {"edition": edition, "route": "GET:/api/v1/boards/{board_id}/allowed-transitions",
                                         "board": board, "fixtures": before, "cases": cases, "errors": errors,
                                         "sqlite_integrity": integrity, "original_stores_used": False})
print(edition, sum(case["status"] == 200 for case in cases.values()),
      "native status reads and four refusals including the legacy enum, SQLite integrity OK", flush=True)

