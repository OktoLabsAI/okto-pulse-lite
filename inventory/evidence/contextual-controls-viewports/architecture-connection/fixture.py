"""Seed diagrams and verify the browser's edits on isolated installed runtimes."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

repo, work = (Path(value).resolve() for value in sys.argv[1:3])
edition = sys.argv[3]
assert edition in ("baseline", "lite")
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work / "home"
assert not home.exists() and home.is_relative_to(work)
client = Replay(work)
interface_id = "11111111-2222-4333-8444-555555555555"
title = "Connection audit Board"
payload = {
    "type": "excalidraw", "version": 2, "appState": {}, "files": {},
    "elements": [
        {"id": "adapter", "type": "rectangle", "x": -20, "y": -140, "width": 215,
         "height": 88, "text": "Application adapter", "displayType": "Service"},
        {"id": "store", "type": "rectangle", "x": -40, "y": 65, "width": 215,
         "height": 88, "text": "Project store", "displayType": "Database"},
        {"id": "edge", "type": "arrow", "sourceElementId": "adapter", "targetElementId": "store",
         "text": "Local persistence"},
    ],
}
fixture = {}

def observe(phase):
    result = {}
    for name, identity in fixture.items():
        design = client.call(f"{phase}-{name}", "GET", f"/architecture/{identity['design']}?include_payloads=true", 200)
        diagram, = design["diagrams"]
        content = diagram["adapter_payload"]
        if isinstance(content, str):
            content = json.loads(content)
        connection, = [row for row in content["elements"] if row["id"] == "edge"]
        result[name] = {
            "version": design["version"], "diagram": diagram["id"], "connection": connection,
            "interfaces": [item["id"] for item in design["interfaces"]],
            "other_elements": [item for item in content["elements"] if item["id"] != "edge"],
        }
    databases = list(home.rglob("pulse.db"))
    assert len(databases) == 1, databases
    with sqlite3.connect(databases[0].resolve().as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return result

with serve(edition, work, home, 1, []) as origin:
    client.origin = origin
    board = client.call("create-board", "POST", "/boards", 201, {"name": title})["id"]
    client.call("activate", "POST", f"/boards/{board}/runtime/activate", 200, {})
    for viewport in ("Desktop", "Mobile"):
        spec = client.call(f"create-{viewport}-spec", "POST", f"/boards/{board}/specs", 201, {
            "title": f"Connection audit {viewport}", "delivery_context": "greenfield",
        })
        design = client.call(f"create-{viewport}-architecture", "POST", f"/specs/{spec['id']}/architecture", 201, {
            "title": "Imported connection layout", "global_description": "The application and its local store.",
            "interfaces": [{
                "id": interface_id, "name": "Storage API", "endpoint": "/records", "protocol": "HTTP",
                "direction": "source_to_target",
            }],
        })
        client.call(f"import-{viewport}", "POST", f"/architecture/{design['id']}/diagrams/import-excalidraw", 200, {
            "title": "Connection diagram", "expected_version": design["version"], "diagram_type": "container",
            "payload": payload,
        })
        fixture[viewport] = {"design": design["id"], "spec": spec["id"]}
    before = observe("before")
    write_json(work / "before.json", before)
    write_json(work / "ready.json", {"origin": origin, "edition": edition, "original_stores_used": False})
    deadline = monotonic() + 540
    while not (work / "browser.done").is_file():
        assert monotonic() < deadline, "Browser fixture expired"
        sleep(0.25)
    after = observe("after")
with serve(edition, work, home, 2, []) as origin:
    client.origin = origin
    restarted = observe("restart")
assert after == restarted
write_json(work / "observed.json", {
    "edition": edition, "before": before, "after": after, "restart": restarted,
    "original_stores_used": False, "sqlite_integrity": "ok", "interface_id": interface_id,
})
