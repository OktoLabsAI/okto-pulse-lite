"""Check the installed endpoint on the same settled fixture after two native starts."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

source = json.loads((directory / "observations.json").read_bytes())
assert source["original_stores_used"] is False
home = directory / "home"
board, spec_id = source["board"], source["spec_id"]
expected = source["phases"]["after_restart"]["relational"]
graph_id = source["phases"]["after_restart"]["graph_id"]
assert expected["queue"] == []
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
def sql_state():
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=6) as conn:
        return {"integrity": conn.execute("pragma integrity_check").fetchone()[0],
                "spec": [list(row) for row in conn.execute("select id,title,status,version from specs where id=?", (spec_id,))],
                "queue": conn.execute("select artifact_type,artifact_id,status from consolidation_queue where board_id=?", (board,)).fetchall()}

def get(path, **params):
    query = "?" + urlencode(params) if params else ""
    start_time = monotonic()
    try:
        response = opener.open(Request(origin + "/api/v1" + path + query), timeout=20)
    except HTTPError as error:
        response = error
    with response:
        return {"http": response.status, "body": json.load(response),
                "elapsed_ms": round(1000 * (monotonic() - start_time), 1)}

runs = {}
for phase, role in ((6, "first_native_restart"), (7, "second_native_restart")):
    with serve(edition, directory, home, phase, []) as origin:
        assert sql_state() == expected
        graph = get(f"/kg/boards/{board}/graph", graph_layer="all")
        discovery = get("/kg/global/search", q="Settled inventory reference", limit=1)
        assert graph["http"] == discovery["http"] == 200
        assert any(node["id"] == graph_id for node in graph["body"]["nodes"])
        trials = []
        for _ in range(10):
            health = get("/kg/health", board_id=board)
            inventory = get("/kg/cognitive-effectiveness/inventory", board_id=board)
            assert health["http"] == 200 and health["body"]["materialization_state"] == "materialized"
            assert inventory["http"] in {200, 503}
            if inventory["http"] == 200:
                assert inventory["body"]["board_id"] == board and inventory["body"]["read_only"] is True
            else:
                assert inventory["body"]["detail"]["error"] == "kg_metric_unavailable"
            trials.append({"health": {key: health["body"][key] for key in ("materialization_state", "metric_status", "probe_diagnostics")},
                           "inventory": inventory})
            if [trial["inventory"]["http"] for trial in trials[-2:]] == [200, 200]:
                break
            sleep(0.5)
        assert sql_state() == expected
    runs[role] = {"graph_http": graph["http"], "global_search_http": discovery["http"], "trials": trials}
    print(edition, role, [trial["inventory"]["http"] for trial in trials], flush=True)
    write_json(directory / "ordered-native-restarts.json", {"original_stores_used": False, "board": board,
               "graph_id": graph_id, "relational": expected, "runs": runs})
