"""Exercise only the persisted Bug regression severity threshold on two Boards."""

from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
from zipfile import ZipFile

repo = Path(sys.argv.pop()).resolve()
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

lab = Path(__file__).resolve().parent
edition = sys.argv[1]
assert edition in {"baseline", "lite"}
directory = lab / (sys.argv[2] if len(sys.argv) == 3 else edition)
assert directory.resolve().is_relative_to(lab)
directory.mkdir()
home = directory / "home"
reports = repo / "inventory"
current = json.loads((reports / "r5-excalidraw-import-keyboard.json").read_bytes())
tagged = json.loads((reports / "r5-bug-learning-board-restart-verification.json").read_bytes())
sources = []
wheel_site = Path(sys.prefix) / "Lib/site-packages"
artifacts = {"lite": current["wheel"]} if edition == "lite" else tagged["tagged_wheels"]
if edition == "lite" and (lab / "lite-wheel.json").is_file():
    artifacts = {"lite": json.loads((lab / "lite-wheel.json").read_bytes())}
    local_wheel = artifacts["lite"]
else:
    local_wheel = None
package_members = 0
for wheel in artifacts.values():
    location = repo / "dist" / ("historical/" + wheel["sha256"] if edition == "lite" else "baseline")
    path = repo / local_wheel["path"] if local_wheel else location / Path(wheel["path"]).name
    assert sha256(path.read_bytes()).hexdigest() == wheel["sha256"]
    with ZipFile(path) as source:
        files = [name for name in source.namelist()
                 if name.startswith(("pulse_lite/", "core/", "okto_pulse/")) and not name.endswith("/")]
        assert files
        assert all(source.read(name) == (wheel_site / name).read_bytes() for name in files)
        package_members += len(files)

threshold_key = "bug_test_gate_min_severity"
enabled_key = "require_test_task_for_bug"
reason = "missing_regression_test_task"
settings = {
    enabled_key: True, threshold_key: "major",
    "require_task_validation": False, "require_full_context_for_critical_actions": False,
    "impact_evidence_mode": "off", "missing_link_gate": "advisory",
}


def call(method, path, payload=None, query=None):
    url = origin + "/api/v1" + path + ("?" + urlencode(query) if query else "")
    req = Request(url, None if payload is None else json.dumps(payload).encode(),
                  {"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(req, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


def expect(method, path, status, payload=None, query=None):
    observed, body = call(method, path, payload, query)
    assert observed == status, (method, path, observed, body)
    return body


def policy(board):
    return expect("GET", f"/boards/{board}", 200)["settings"]


def prepare(label, severities):
    board = expect("POST", "/boards", 201, {"name": f"Regression threshold {label}"})["id"]
    expect("POST", f"/boards/{board}/runtime/activate", 200)
    expect("PATCH", f"/boards/{board}", 200, {"settings": settings})
    spec = expect("POST", f"/boards/{board}/specs", 201,
                  {"title": "Disposable note import", "delivery_context": "greenfield"})["id"]
    task = expect("POST", f"/boards/{board}/cards", 201,
                  {"title": "Origin Task", "spec_id": spec})["card"]["id"]
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database, timeout=30) as sql:
        assert sql.execute("UPDATE specs SET status = 'in_progress' WHERE id = ?", (spec,)).rowcount == 1
        assert sql.execute("UPDATE cards SET status = 'done' WHERE id = ?", (task,)).rowcount == 1
    bugs = {}
    for name, severity in severities.items():
        bug_id = expect("POST", f"/boards/{board}/cards", 201, {
            "title": f"Missing note {name}", "card_type": "bug", "origin_task_id": task,
            "spec_id": spec, "severity": severity, "expected_behavior": "The note is returned.",
            "observed_behavior": "The note was missing.",
        })["card"]["id"]
        bug = expect("GET", f"/cards/{bug_id}", 200)
        assert bug["status"] == "not_started" and bug["severity"] == severity, (name, bug)
        bugs[name] = bug["id"]
    return {"board": board, "bugs": bugs}


def evaluate(board, bug, blocked):
    path = f"/cards/{bug}"
    saved = policy(board)
    before = expect("GET", path, 200)
    assert before["status"] == "not_started" and saved[enabled_key] is True
    preview = expect("GET", f"/boards/{board}/allowed-transitions", 200,
                     query={"entity_type": "card", "entity_id": bug})
    edge, = [item for item in preview["allowed_transitions"] if item["to_status"] == "in_progress"]
    status, body = call("POST", path + "/move", {"status": "in_progress"})
    after = expect("GET", path, 200)
    if blocked:
        assert (edge["blocked_reason"] or "").startswith(reason + ":"), edge
    else:
        assert edge["blocked_reason"] is None, edge
    mutation_blocked = blocked and (edition == "lite" or saved[threshold_key] == "minor")
    if mutation_blocked:
        assert status == 409 and body["detail"]["code"] == reason, (status, body)
        assert after["status"] == before["status"]
        assert all(after.get(key) == before.get(key) for key in ("subject_version", "conclusions"))
    else:
        assert status == 200 and after["status"] == "in_progress", (status, body, edge)
    return {"severity": before["severity"], "threshold": saved[threshold_key], "gate_enabled": True,
            "preview_code": reason if edge["blocked_reason"] else None,
            "move_http": status, "move_code": body["detail"]["code"] if mutation_blocked else None,
            "stored_status": after["status"], "rejection_preserved_card": mutation_blocked}


cases = {"edited_major": ("edited", "major"), "edited_critical": ("edited", "critical"),
         "control_major": ("control", "major")}


def observe(exempt=(), *, fresh=False):
    return {label: evaluate(fixtures[board]["board"],
                            fixtures[board]["bugs"][severity + ("_restart" if fresh else "")], label not in exempt)
            for label, (board, severity) in cases.items()}


with serve(edition, directory, home, 1, sources) as origin:
    edited_bugs = {"major": "major", "critical": "critical", "rollback": "major"}
    control_bugs = {"major": "major"}
    if edition == "baseline":
        edited_bugs.update(major_restart="major", critical_restart="critical", minor_control="major")
        control_bugs.update(major_restart="major")
    fixtures = {"edited": prepare("edited", edited_bugs), "control": prepare("control", control_bugs)}
    baseline = {label: policy(row["board"]) for label, row in fixtures.items()}
    assert all(row[threshold_key] == "major" and row[enabled_key] is True for row in baseline.values())
    before = observe()
    board = fixtures["edited"]["board"]
    expect("PATCH", f"/boards/{board}", 200, {"settings": {threshold_key: "critical"}})
    edited = {**baseline["edited"], threshold_key: "critical"}
    assert policy(board) == edited and policy(fixtures["control"]["board"]) == baseline["control"]
    write_json(directory / "before.json", {"cases": before, "patch_fields": [threshold_key],
                                           "unrelated_settings_unchanged": True, "enabled_after_patch": True})
    print(edition, "threshold edited in an isolated Board", flush=True)

with serve(edition, directory, home, 2, sources) as origin:
    assert policy(board) == edited and policy(fixtures["control"]["board"]) == baseline["control"]
    after = observe({"edited_major"}, fresh=edition == "baseline")
    expect("PATCH", f"/boards/{board}", 200, {"settings": {threshold_key: "major"}})
    assert policy(board) == baseline["edited"]
    rollback = evaluate(board, fixtures["edited"]["bugs"]["rollback"], True)
    result = {"cases": after, "rollback_on_fresh_major_bug": rollback,
              "unrelated_settings_unchanged": True, "enabled_after_restart": True}
    if edition == "baseline":
        expect("PATCH", f"/boards/{board}", 200, {"settings": {threshold_key: "minor"}})
        assert policy(board) == {**baseline["edited"], threshold_key: "minor"}
        result["minor_threshold_control"] = evaluate(board, fixtures["edited"]["bugs"]["minor_control"], True)
        expect("PATCH", f"/boards/{board}", 200, {"settings": {threshold_key: "major"}})
        assert policy(board) == baseline["edited"]
    write_json(directory / "restart.json", result)
    print(edition, "moves after restart:", {label: row["move_http"] for label, row in after.items()}, flush=True)

write_json(directory / "provenance.json", {"artifacts": artifacts, "installed_package_members": package_members,
                                           "edition": edition, "original_stores_used": False})
