"""Observe native Spec validation and direct moves under one saved Board switch."""
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import Request

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
tagged = edition == "tagged"
sys.path[:0] = [str(repo / "inventory/evidence/card-spec-historical-runners"), str(repo / "scripts")]
from stage_replay import opener, serve, write_json
from verify_lite_spec_dependency_gate import POLICY, REVIEW

SCORES = {"confidence": 95, "clarity": 95, "assertiveness": 95, "decidability": 95, "ambiguity": 5}
FIELD = "require_spec_validation"
OPTIONS = {**POLICY, FIELD: True, "require_full_context_for_critical_actions": False}
directory.mkdir()
home = directory / "home"
assert home.resolve().is_relative_to(directory.resolve()) and not home.exists()
runtime = "baseline" if tagged else "lite"

def api(method, path, data=None, *, expected=200):
    request = Request(origin + "/api/v1" + path, method=method,
                      headers={"Content-Type": "application/json"},
                      data=None if data is None else json.dumps(data).encode())
    try:
        response = opener.open(request, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        body = json.load(response)
        assert response.status == expected, (method, path, response.status, expected, body)
        return body

def patch_one(board, name, value):
    path = f"/boards/{board}"
    before = api("GET", path)["settings"]
    after = api("PATCH", path, {"settings": {name: value}})["settings"]
    assert after == {**before, name: value} and api("GET", path)["settings"] == after
    return after

def author(label, board):
    binding = f"/boards/{board}/checklist-bindings/spec/spec_validation"
    before = api("GET", binding)
    if before["mode"] != "off":
        saved = api("PUT", binding, {"mode": "off", "expected_revision": before["expected_revision"],
                                    "template_version_id": "/specify/v1"})
        assert saved["effective"]["mode"] == "off"
    drafted = api("POST", f"/boards/{board}/specs", {
        "title": f"Spec threshold fixture {label}", "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
        "acceptance_criteria": [{"id": "ac_note", "text": "The saved note is visible."}],
    }, expected=201)
    assert drafted["status"] == "draft"
    path = f"/specs/{drafted['id']}"
    review = api("POST", path + "/move", {"status": "review"})
    assert review["status"] == "review"
    approval = None
    if tagged:
        approval = api("POST", path + "/move", {"status": "approved"})
        assert approval["status"] == "approved"
    decomposition = api("POST", path + "/evaluations", REVIEW, expected=201)
    assert decomposition["success"]
    preflight = api("GET", path + "/requirement-lint/preflight")
    fence = preflight["submission_fence"]
    lint = api("POST", path + "/requirement-lint", {
        "assessment_kind": "requirement_lint", "idempotency_key": "lint-" + label,
        "expected_subject_version": fence["expected_subject_version"],
        "expected_subject_edition": preflight["subject_edition"],
        "expected_head_revision": fence["expected_head_revision"], "ruleset_digest": preflight["ruleset_digest"],
        "assessment": {"score": 0, "summary": "No material lint findings for the disposable fixture.", "findings": []},
    }, expected=201)
    assert lint["idempotent_replay"] is False
    state = api("GET", path)
    assert state["status"] == ("approved" if tagged else "review")
    print(edition, label, "native", state["status"], "with lint receipt", flush=True)
    return {"id": drafted["id"], "edition": drafted["edition"], "draft": drafted["status"],
            "review": review["status"], "approval": approval["status"] if approval else None,
            "decomposition": decomposition["success"], "lint_id": lint["result_id"], "status": state["status"]}

def history(spec):
    return sorted(api("GET", f"/specs/{spec}/validations")["validations"], key=lambda row: row["head_revision"])

def spec_snapshot(path):
    state = api("GET", path)
    return {field: state[field] for field in ("id", "status", "version", "edition")}

def verify_switch(label, name, board, entity, required):
    path = f"/specs/{entity['id']}"
    before = spec_snapshot(path)
    assert before["status"] == entity["status"] and history(entity["id"]) == []
    cycle = api("GET", path + "/validation-cycle?include_planning=true")
    fence = cycle["submission_fence"]
    assert fence["expected_validation_edition"] == before["edition"] and fence["expected_head_revision"] == 0
    validation = {
        **SCORES, "expected_validation_edition": fence["expected_validation_edition"],
        "expected_spec_version": fence["expected_subject_version"], "expected_head_revision": fence["expected_head_revision"],
        "expected_planning_manifest": cycle["planning_manifest"], "recommendation": "approve", "pinpoints": [],
        **{f"{name}_justification": "The isolated fixture defines the expected note status." for name in SCORES},
        "idempotency_key": "native-spec-validation-switch-" + label,
    }
    move = {"status": "validated"}
    actions = {
        "direct": (path + "/move", move, 409 if required else 200),
        "validation": (path + "/validation", validation, 201 if required else 409),
    }
    refused, admitted = ("direct", "validation") if required else ("validation", "direct")
    refusal = api("POST", *actions[refused][:2], expected=actions[refused][2])["detail"]
    assert refusal["code"] == ("spec_validation_gate_required" if required else "spec_validation_gate_not_ready"), refusal
    if not required:
        assert refusal["details"]["reason"] == "gate_disabled", refusal
    denied_state = spec_snapshot(path)
    assert denied_state == before and history(entity["id"]) == []
    accepted = api("POST", *actions[admitted][:2], expected=actions[admitted][2])
    after, stored = spec_snapshot(path), history(entity["id"])
    assert after["status"] == "validated" and after["edition"] == before["edition"]
    if required:
        assert accepted["outcome"] == "success" and not accepted["planning_blockers"]
        entry, = stored
        assert accepted["validation_id"] == entry["validation_id"] and entry["head_revision"] == 1
        assert entry["board_id"] == board and entry["spec_id"] == before["id"]
    else:
        assert accepted["status"] == "validated" and stored == []
    assert api("GET", f"/boards/{board}")["name"] == name
    print(edition, label, "validation required" if required else "direct move allowed", flush=True)
    return {"required": required, "before": before, "denied_state": denied_state, "after": after,
            "refused": {"route": refused, "status": actions[refused][2], "detail": refusal},
            "accepted": {"route": admitted, "status": actions[admitted][2]}, "history": stored}

observed = {"edition": edition, "original_stores_used": False, "scores": SCORES}
with serve(runtime, directory, home, 1, []) as origin:
    boards = {}
    for label in ("edited", "control"):
        name = f"Spec switch fixture {label}"
        board = api("POST", "/boards", {"name": name}, expected=201)["id"]
        base = api("PATCH", f"/boards/{board}", {"settings": OPTIONS})["settings"]
        boards[label] = {"id": board, "name": name, "initial": base}
    cases = {name: author(name, boards[label]["id"]) for name, label in (
        ("direct", "edited"), ("restored", "edited"), ("control", "control"),
    )}
    observed["fixtures"] = {"boards": boards, "specs": cases}
    saved = {"edited": patch_one(boards["edited"]["id"], FIELD, False), "control": boards["control"]["initial"]}
    observed["saved"] = saved

def read_settings():
    return {label: api("GET", f"/boards/{board['id']}")["settings"] for label, board in boards.items()}

def measure(label, target, required):
    return verify_switch(label, boards[target]["name"], boards[target]["id"], cases[label], required)

with serve(runtime, directory, home, 2, []) as origin:
    observed["after_first_restart"] = read_settings()
    assert observed["after_first_restart"] == saved
    observed["decisions"] = {"direct": measure("direct", "edited", False),
                             "control": measure("control", "control", True)}
    restored = {"edited": patch_one(boards["edited"]["id"], FIELD, True), "control": boards["control"]["initial"]}
    assert restored == {label: board["initial"] for label, board in boards.items()}
    observed["restored"] = restored

with serve(runtime, directory, home, 3, []) as origin:
    observed["after_second_restart"] = read_settings()
    assert observed["after_second_restart"] == restored
    observed["decisions"]["restored"] = measure("restored", "edited", True)
    observed["old_direct_after_restore"] = history(cases["direct"]["id"])
    assert observed["old_direct_after_restore"] == []
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    observed["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert observed["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", observed)
