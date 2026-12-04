"""Exercise three frozen Checklist modes and a native receipt in both installed editions."""
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path[:0] = [str(repo / "inventory/evidence/card-spec-historical-runners"), str(repo / "scripts")]
from stage_replay import opener, serve, write_json
from verify_lite_checklist_board_modes import MODES, admit_spec, binding_path, change_mode, create_spec, read_gate

home = directory / "home"
assert home.is_relative_to(directory) and not home.exists()

def api(method, path, payload=None, *, expect=200):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(origin + "/api/v1" + path, data=data,
                      headers={"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(request, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        assert response.status == expect, (method, path, expect, response.status, raw[:600])
        return json.loads(raw)

def admit(board, title):
    reviewed = admit_spec(api, create_spec(api, board, title))
    approved = api("POST", f"/specs/{reviewed['id']}/move", {"status": "approved"})
    assert approved["status"] == "approved" and approved["edition"] == reviewed["edition"]
    return approved

def spec_path(board, spec):
    return f"/boards/{board}/specs/{spec}"

def get_state(board, spec):
    return api("GET", spec_path(board, spec) + "/checklist-state")

def catalog_items():
    template = api("GET", "/checklist-templates/specify/v1")
    identifiers = [item["item_id"] for item in template["items"]]
    assert len(identifiers) == len(set(identifiers)) == 10
    return identifiers

def check_receipt(state, receipt, blocking_binding, expected_items):
    assert (state["gate"]["mode"], state["gate"]["allowed"], state["gate"]["reason"]) == (
        "blocking", True, "checklist_satisfied"
    ), state
    assert state["currentness"] == {"current": True, "stale_reasons": []}
    assert state["binding"] == blocking_binding and state["current_receipt"] == receipt
    assert receipt["binding_id"] == blocking_binding["digest"] and receipt["head_revision"] == 1
    assert receipt["outcome"] == "pass" and receipt["blocking_satisfied"] is True
    assert {row["item_id"]: row["outcome"] for row in receipt["results"]} == dict.fromkeys(expected_items, "pass")

with serve(edition, directory, home, 1, []) as origin:
    board = api("POST", "/boards", {"name": "Checklist paired edits"}, expect=201)["id"]
    control = api("POST", "/boards", {"name": "Checklist paired control"}, expect=201)["id"]
    initial = api("GET", binding_path(board))
    untouched = api("GET", binding_path(control))
    assert (initial["mode"], initial["expected_revision"]) == ("advisory", 1)
    assert (untouched["mode"], untouched["expected_revision"]) == ("advisory", 1)
    frozen = {}
    binding = initial
    for mode in MODES:
        revision = binding["expected_revision"]
        binding = change_mode(api, board, mode, revision)["effective"]
        assert binding["mode"] == mode and binding["expected_revision"] == revision + 1
        spec = admit(board, f"Checklist mode {mode}")
        frozen[mode] = read_gate(api, board, spec["id"], binding)
    stale = change_mode(api, board, "blocking", 1, expect=409)
    assert stale["code"] == "checklist_binding_conflict" and api("GET", binding_path(board)) == binding
    assert api("GET", binding_path(control)) == untouched
    blocking = frozen["blocking"]
    blocking_binding = blocking["binding"]
    spec_id = blocking["subject"]["spec_id"]
    start_path = spec_path(board, spec_id) + "/checklist-executions"
    fence = {"spec_edition": blocking["subject"]["spec_edition"],
             "expected_spec_version": blocking["subject"]["spec_version"]}
    wrong = api("POST", start_path, {**fence, "binding_version": binding["version"]}, expect=409)
    assert wrong["code"] == "checklist_binding_conflict" and get_state(board, spec_id) == blocking
    execution = api("POST", start_path, {**fence, "binding_version": blocking_binding["version"]}, expect=201)
    assert execution["status"] == "started"
    execution_id = execution["execution_id"]
    expected_items = catalog_items()
    submission = {**fence, "execution_id": execution_id,
                  "item_results": [{"item_id": key, "outcome": "pass", "anchor": f"spec://{spec_id}/{key}"}
                                   for key in expected_items]}
    submitted = api("POST", f"{start_path}/{execution_id}/submit", submission)
    assert submitted["status"] == "passed" and submitted["spec_edition"] == fence["spec_edition"]
    receipt_path = f"/boards/{board}/checklist-receipts/{submitted['result_id']}"
    receipt = api("GET", receipt_path)
    current = get_state(board, spec_id)
    check_receipt(current, receipt, blocking_binding, expected_items)
    write_json(directory / "before-restart.json", {
        "original_stores_used": False, "board": board, "control": control,
        "initial": initial, "untouched": untouched, "persisted": binding, "stale": stale,
        "frozen": frozen, "wrong_binding": wrong, "submission": submitted,
        "receipt": receipt, "readback": current, "template_item_ids": expected_items,
    })
    print(edition, "passed native Blocking Checklist and wrote ten receipt items", flush=True)

with serve(edition, directory, home, 2, []) as origin:
    assert api("GET", binding_path(board)) == binding and api("GET", binding_path(control)) == untouched
    restored = {mode: get_state(board, state["subject"]["spec_id"]) for mode, state in frozen.items()}
    assert restored == {**frozen, "blocking": current}
    assert api("GET", receipt_path) == receipt
    check_receipt(restored["blocking"], receipt, blocking_binding, expected_items)
    fresh = admit(board, "Checklist fresh Off spec")
    fresh_state = read_gate(api, board, fresh["id"], binding)

database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as conn:
    assert conn.execute("pragma integrity_check").fetchall() == [("ok",)]
    counts = {name: conn.execute(f"select count(*) from {name}").fetchone()[0]
              for name in ("checklist_validation_binding_snapshots", "checklist_executions",
                           "checklist_receipts", "checklist_item_results")}
assert counts == {"checklist_validation_binding_snapshots": 4, "checklist_executions": 1,
                  "checklist_receipts": 1, "checklist_item_results": 10}, counts
write_json(directory / "after-restart.json", {"restored": restored, "fresh": fresh_state,
                                            "receipt": receipt, "sqlite_integrity": "ok", "counts": counts})
print(edition, "retained three frozen policies and one native receipt across restart", flush=True)
