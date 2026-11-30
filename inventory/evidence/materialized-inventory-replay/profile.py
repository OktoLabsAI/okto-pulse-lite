import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stack_server import opener, serve, write_json

edition = sys.argv[1]
assert edition in ("baseline", "lite")
directory = Path(__file__).resolve().parent / edition
home = directory / "home"
sources = []


def get(path, params=None):
    query = "?" + urlencode(params) if params else ""
    try:
        response = opener.open(Request(origin + "/api/v1" + path + query), timeout=35)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


with serve(edition, directory, home, 5, sources) as origin:
    status, rows = get("/boards")
    assert status == 200
    board, = [row["id"] for row in rows if row["name"] == "Materialized cognitive inventory probe"]
    results = {}
    for attempt in range(8):
        status, body = get("/kg/health", {"board_id": board})
        assert status == 200
        diagnostics = body.get("probe_diagnostics", {})
        results["health"] = {
            "classification_reason": body.get("classification_reason"),
            "metric_status": body.get("metric_status"),
            "graph_metrics": diagnostics.get("graph_metrics"),
            "digest_layer_parity": diagnostics.get("digest_layer_parity"),
        }
        if results["health"]["digest_layer_parity"].get("reason") == "global_discovery_read_failed":
            break
    status, body = get("/kg/cognitive-effectiveness/inventory", {"board_id": board})
    results["inventory"] = {"status": status, "body": body}
    write_json(directory/"profiled.json", results)

with (directory / "serve-5.log").open(encoding="utf-8",errors="replace") as stream:
    captured = [line.strip() for line in stream if line.startswith(("digest_parity_stack", "digest_parity_timings"))]
assert captured, edition
write_json(directory/"profile-errors.json", sorted(set(captured)))
print(edition, sorted(set(captured)), flush=True)
