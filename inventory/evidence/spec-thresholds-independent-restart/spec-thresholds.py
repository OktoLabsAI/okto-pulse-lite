"""Apply one strict Spec Validation limit per installed Board and restore equality."""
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

SCORES = {"confidence": 88, "clarity": 83, "assertiveness": 84, "decidability": 82, "ambiguity": 21}
EQUAL = {"min_spec_confidence": 88, "min_spec_clarity": 83, "min_spec_assertiveness": 84,
         "min_spec_decidability": 82, "max_spec_ambiguity": 21}
STRICT = {"min_spec_confidence": (89, "confidence 88 < min 89"),
          "min_spec_clarity": (84, "clarity 83 < min 84"),
          "min_spec_assertiveness": (85, "assertiveness 84 < min 85"),
          "min_spec_decidability": (83, "decidability 82 < min 83"),
          "max_spec_ambiguity": (20, "ambiguity 21 > max 20")}
OPTIONS = {**POLICY, "require_spec_validation": True, "require_full_context_for_critical_actions": False}
LABELS = (*STRICT, "control")
directory.mkdir()
home = directory / "home"
assert home.is_relative_to(directory) and not home.exists()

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

def submit(label, spec, *, second, expected_bounds, violation):
    path = f"/specs/{spec['id']}"
    cycle = api("GET", path + "/validation-cycle?include_planning=true")
    fence = cycle["submission_fence"]
    assert fence["expected_validation_edition"] == spec["edition"] and fence["expected_head_revision"] == int(second)
    payload = {
        **SCORES, "expected_validation_edition": fence["expected_validation_edition"],
        "expected_spec_version": fence["expected_subject_version"], "expected_head_revision": fence["expected_head_revision"],
        "expected_planning_manifest": cycle["planning_manifest"], "recommendation": "approve",
        **{f"{name}_justification": "The same measured evidence is supplied on every Board." for name in SCORES},
        "idempotency_key": f"numeric-spec-limits-{label}-{int(second)}",
        "pinpoints": [],
    }
    submitted = api("POST", path + "/validation", payload, expected=201)
    recorded = history(spec["id"])
    decision = recorded[-1]
    assert decision["validation_id"] == submitted["validation_id"]
    assert decision["resolved_thresholds"] == expected_bounds
    assert decision["threshold_violations"] == ([violation] if violation else []), (label, decision)
    print(edition, label, "retry" if second else "initial", submitted["outcome"], submitted["spec_status"],
          submitted["planning_blockers"], decision["threshold_violations"], flush=True)
    assert submitted["outcome"] == ("failed" if violation else "success")
    status = spec["status"] if violation else "validated"
    assert submitted["spec_status"] == api("GET", path)["status"] == status
    assert submitted["planning_blockers"] == (["spec_validation_failed"] if violation else [])
    return {"response": submitted, "history": recorded}

observed = {"edition": edition, "scores": SCORES, "original_stores_used": False}
with serve("baseline" if tagged else "lite", directory, home, 1, []) as origin:
    boards, specs, equals, stricter = {}, {}, {}, {}
    for label in LABELS:
        board = api("POST", "/boards", {"name": f"Spec limits fixture {label}"}, expected=201)["id"]
        boards[label] = board
        equals[label] = api("PATCH", f"/boards/{board}", {"settings": {**OPTIONS, **EQUAL}})["settings"]
        assert {key: equals[label][key] for key in EQUAL} == EQUAL
        specs[label] = author(label, board)
        stricter[label] = patch_one(board, label, STRICT[label][0]) if label in STRICT else equals[label]
    observed["fixtures"] = {"boards": boards, "specs": specs}
    observed["before_restart"] = stricter

with serve("baseline" if tagged else "lite", directory, home, 2, []) as origin:
    first = {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}
    assert first == stricter
    observed["after_first_restart"] = first
    observed["initial"] = {}
    for label, spec in specs.items():
        assert history(spec["id"]) == []
        violation = STRICT[label][1] if label in STRICT else None
        bounds = {key: first[label][key] for key in EQUAL}
        observed["initial"][label] = submit(label, spec, second=False, expected_bounds=bounds, violation=violation)
    restored = {label: patch_one(board, label, EQUAL[label]) if label in STRICT else api("GET", f"/boards/{board}")["settings"]
                for label, board in boards.items()}
    assert restored == equals
    observed["restored_policy"] = restored

with serve("baseline" if tagged else "lite", directory, home, 3, []) as origin:
    second = {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}
    assert second == equals
    observed["after_second_restart"] = second
    observed["history_after_restart"] = {label: history(spec["id"]) for label, spec in specs.items()}
    assert observed["history_after_restart"] == {label: item["history"] for label, item in observed["initial"].items()}
    observed["after_restoration"] = {label: submit(label, specs[label], second=True, expected_bounds=EQUAL, violation=None)
                                     for label in STRICT}
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    observed["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert observed["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", observed)
