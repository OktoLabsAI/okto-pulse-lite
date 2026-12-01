"""Prepare Specs and verify browser-authored planning changes after restart."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request

repository, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
runtime = "baseline" if edition == "tagged" else "lite"
sys.path.insert(0, str(repository / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

work.mkdir()
home = work / "home"
assert not home.exists() and home.resolve().is_relative_to(work.resolve())
board_name = "Spec planning authoring audit"
requirement_id = "fr_note_lookup"
criterion_id = "ac_note_match"
requirement = "Retrieve the saved note"
criterion = "The exact saved note is shown"
aspect = "Exact content after reopening"
node_name = "notes.py"
node_note = "Retrieve the note without changing its text."
cases = {}


def api(method, route, payload=None, expected=200):
    request = Request(origin + "/api/v1" + route, method=method,
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Content-Type": "application/json"})
    try:
        response = opener.open(request, timeout=65)
    except HTTPError as error:
        response = error
    with response:
        body = json.load(response)
        assert response.status == expected, (method, route, response.status, body)
        return body


def read_state(identifier, structure_path):
    spec = api("GET", f"/specs/{identifier}")
    structure = api("GET", structure_path)
    requirement_record, = spec["functional_requirements"]
    criterion_record, = spec["acceptance_criteria"]
    if not structure["nodes"]:
        nodes = []
    else:
        nodes = [{key: node.get(key) for key in (
            "id", "name", "kind", "classification", "state", "note", "parent_id",
        )} for node in structure["nodes"]]
    return {
        "spec_version": spec["version"], "spec_status": spec["status"], "spec_edition": spec["edition"],
        "verification": requirement_record.get("verification"),
        "profile": criterion_record.get("verification_profile"),
        "links": criterion_record.get("requirement_links"),
        "structure_revision": structure["structure_revision"], "authored": structure["authored"], "nodes": nodes,
    }


with serve(runtime, work, home, 1, []) as origin:
    board = api("POST", "/boards", {"name": board_name}, expected=201)["id"]
    for device in ("desktop", "mobile"):
        title = "Spec planning editors " + device
        spec = api("POST", f"/boards/{board}/specs",
                   {"title": title, "delivery_context": "greenfield",
                    "functional_requirements": [{"id": requirement_id, "title": requirement, "text": requirement + "."}],
                    "acceptance_criteria": [{"id": criterion_id, "title": criterion, "text": criterion + "."}]},
                   expected=201)["id"]
        path = f"/boards/{board}/specs/{spec}/project-structure"
        state = read_state(spec, path)
        assert not state["verification"] and not state["profile"] and not state["links"]
        assert not state["nodes"] and not state["authored"]
        cases[device] = {"title": title, "spec": spec, "structure_path": path, "initial": state}
    fixture = {"edition": edition, "origin": origin, "board_name": board_name, "board": board, "cases": cases,
               "requirement_id": requirement_id, "criterion_id": criterion_id, "criterion": criterion,
               "aspect": aspect, "node_name": node_name, "node_note": node_note, "original_stores_used": False}
    write_json(work / "ready.json", fixture)
    end = monotonic() + 540
    signal = work / "browser.done"
    while not signal.is_file():
        assert monotonic() < end, "Browser authoring timed out"
        sleep(0.25)
    before = {device: read_state(case["spec"], case["structure_path"]) for device, case in cases.items()}
    for device, result in before.items():
        initial = cases[device]["initial"]
        assert result["spec_edition"] == initial["spec_edition"] and result["spec_status"] == "draft"
        assert result["spec_version"] == initial["spec_version"] + 3
        assert result["structure_revision"] == initial["structure_revision"] + 1 and result["authored"]
        assert result["verification"]["mode"] == "explicit" and result["verification"]["required_profiles"] == ["functional"]
        assert result["profile"] == "functional"
        assert result["links"] == [{"requirement_type": "functional_requirement", "requirement_id": requirement_id, "aspect": aspect}]
        node, = result["nodes"]
        assert node["name"] == node_name and node["note"] == node_note and node["parent_id"] is None
        assert node["kind"] == "file" and node["classification"] == "as_is" and node["state"] == "existing"

with serve(runtime, work, home, 2, []) as origin:
    reopened = {device: read_state(case["spec"], case["structure_path"]) for device, case in cases.items()}
assert reopened == before
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as database:
    assert database.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
write_json(work / "observed.json", {"edition": edition, "cases": cases, "saved": before, "reopened": reopened,
                                   "integrity": "ok", "original_stores_used": False})
