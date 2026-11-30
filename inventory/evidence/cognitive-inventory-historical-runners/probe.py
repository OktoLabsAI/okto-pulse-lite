import json
from pathlib import Path
import sys
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
origin = json.loads((root / ("ready-" + phase + ".json")).read_text())["origin"]
opener = build_opener(ProxyHandler({}))

def call(method, path, payload=None, query=None):
    request = Request(origin + "/api/v1" + path + ("?" + urlencode(query) if query else ""), method=method)
    if payload is not None:
        request.add_header("Content-Type", "application/json")
        request.data = json.dumps(payload).encode()
    try:
        response = opener.open(request, timeout=35)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        return {"status": response.status, "body": json.loads(raw) if raw else None}

def obs(board, label):
    health = call("GET", "/kg/health", query={"board_id": board})
    inventory = call("GET", "/kg/cognitive-effectiveness/inventory", query={"board_id": board})
    result[label] = {"health": health, "inventory": inventory}
    keys = ["metric_status", "classification_reason", "materialization_state", "source_count", "total_nodes"]
    print(label, {k: health["body"].get(k) for k in keys}, "inventory", inventory["status"], flush=True)

case = root / "fixture.json"
result = {}
if phase == "1":
    made = call("POST", "/boards", {"name": "Disposable native cognitive inventory"})
    assert made["status"] == 201
    board = made["body"]["id"]
    result["board"] = board
    obs(board, "cold_empty")
    activate = call("POST", f"/boards/{board}/runtime/activate")
    result["activate"] = activate
    print("activate", activate["status"], flush=True)
    obs(board, "activated_empty")
    spec = call("POST", f"/boards/{board}/specs", {"title": "Cognitive inventory fixture Spec",
             "delivery_context": "greenfield", "description": "A local synthetic validation record."})
    result["spec"] = spec
    print("spec", spec["status"], flush=True)
    obs(board, "after_spec")
    case.write_text(json.dumps(result, indent=2), encoding="utf-8")
else:
    fixture = json.loads(case.read_text(encoding="utf-8"))
    obs(fixture["board"], "restart")
    (root / "restart-probe.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

