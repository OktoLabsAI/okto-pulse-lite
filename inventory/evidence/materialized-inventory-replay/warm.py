import json
from pathlib import Path
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import opener, serve, write_json

edition = sys.argv[1]
assert edition in ("baseline", "lite")
directory = Path(__file__).resolve().parent / edition
home = directory / "home"
sources = []


def get(path, params=None):
    started = monotonic()
    query = "?" + urlencode(params) if params else ""
    try:
        response = opener.open(Request(origin + "/api/v1" + path + query), timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        return {"status": response.status, "latency_ms": round((monotonic() - started) * 1000),
                "body": json.load(response)}


def state(board):
    check = get("/kg/health", {"board_id": board})
    assert check["status"] == 200
    health = check["body"]
    diagnostics = health["probe_diagnostics"]
    return {"latency_ms": check["latency_ms"],
            "metric_status": health["metric_status"],
            "classification_reason": health["classification_reason"],
            "graph_metrics": diagnostics["graph_metrics"],
            "digest_layer_parity": diagnostics["digest_layer_parity"],
            "stale_canonical_parity": diagnostics["stale_canonical_parity"]}


def inventory(board):
    return get("/kg/cognitive-effectiveness/inventory", {"board_id": board})


with serve(edition, directory, home, 6, sources) as origin:
    boards = get("/boards")
    assert boards["status"] == 200
    board, = [row["id"] for row in boards["body"] if row["name"] == "Materialized cognitive inventory probe"]
    phases = {"before": {"inventory": inventory(board), "health": state(board)}}
    search = get("/kg/global/search", {"q": "Inventory probe", "limit": 1})
    phases["global_search"] = search
    stats = get(f"/kg/boards/{board}/stats")
    assert stats["status"] == 200
    phases["graph_stats"] = stats
    for cycle in range(1, 5):
        phases[f"warmed_{cycle}"] = {"inventory": inventory(board), "health": state(board)}
        if phases[f"warmed_{cycle}"]["inventory"]["status"] == 200:
            break
        sleep(0.4)
    write_json(directory / "warm-endpoints.json", phases)
    print(edition, "global search status:", search["status"],
          "inventory statuses:", [value["inventory"]["status"] for value in phases.values() if "inventory" in value],
          flush=True)
