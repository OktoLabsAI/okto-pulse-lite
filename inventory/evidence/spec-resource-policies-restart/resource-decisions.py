"""Observe each Spec resource policy across two installed server restarts."""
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
AUTOMATION = "auto_derive_spec_resources_enabled"
TYPES = "auto_derive_spec_resource_types"
ALLOCATION = "require_spec_resource_task_coverage"
CONTROL = {AUTOMATION: True, TYPES: ["mockup"], ALLOCATION: False}
RESTORED = {
    "automation": {**CONTROL, AUTOMATION: False, TYPES: ["architecture"]},
    "type": CONTROL,
    "allocation": CONTROL,
    "control": CONTROL,
}
STRICT = {
    "automation": (AUTOMATION, True, "architecture", "resource_gate_spec_missing_architecture"),
    "type": (TYPES, ["architecture"], "architecture", "resource_gate_spec_missing_architecture"),
    "allocation": (ALLOCATION, True, "resource_coverage", "resource_gate_spec_task_coverage"),
}
OPTIONS = {**POLICY, "require_spec_validation": True, "require_full_context_for_critical_actions": False,
           "design_system_gate_mode": "off"}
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
    change = {name: value}
    if name == AUTOMATION and value:
        change[TYPES] = before[TYPES]
    after = api("PATCH", path, {"settings": change})["settings"]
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
    api("POST", f"/spec/{drafted['id']}/screen-mockups", {
        "title": "Status mockup", "html_content": "<main>Persisted note status</main>",
    }, expected=201)
    mockup, = api("GET", path)["screen_mockups"]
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
    print(edition, label, "authored:", state["status"], "with mockup and lint receipt", flush=True)
    return {"id": drafted["id"], "edition": drafted["edition"], "draft": drafted["status"],
            "review": review["status"], "approval": approval["status"] if approval else None,
            "decomposition": decomposition["success"], "lint_id": lint["result_id"],
            "mockup_id": mockup["id"], "status": state["status"]}

def history(spec):
    return sorted(api("GET", f"/specs/{spec}/validations")["validations"], key=lambda row: row["head_revision"])

def snapshot(spec):
    state = api("GET", f"/specs/{spec['id']}")
    return {field: state[field] for field in ("status", "version", "edition", "screen_mockups")}

def exercise(label, board, spec, blocked):
    path = f"/specs/{spec['id']}"
    cycle = api("GET", path + "/validation-cycle?include_planning=true")
    fence = cycle["submission_fence"]
    assert fence["expected_validation_edition"] == spec["edition"] and fence["expected_head_revision"] == 0
    state = snapshot(spec)
    assert state["status"] == spec["status"] and history(spec["id"]) == []
    components = {component["key"]: component for component in cycle["planning_readiness"]["components"]
                  if component["key"] in ("architecture", "resource_coverage")}
    coverage = api("GET", f"/resource-gate/specs/{spec['id']}/task-coverage?board_id={board}")
    affected, reason = STRICT[label][2:] if blocked else (None, None)
    off_reasons = {"architecture": "architecture_not_required_by_board_policy",
                   "resource_coverage": "resource_task_coverage_disabled_by_board_policy"}
    for key, component in components.items():
        expected = ("blocked", "blocking", "failed", [reason]) if key == affected else (
            "ready", "off", "off", [] if tagged else [off_reasons[key]],
        )
        assert (component["state"], component["mode"], component["native_result"], component["reason_codes"]) == expected, (label, key, component)
    assert {key for key in components} == set(off_reasons)
    allocation_blocked = affected == "resource_coverage"
    assert coverage["enabled"] is allocation_blocked and coverage["allowed"] is not allocation_blocked
    assert [(row["resource_type"], row["id"]) for row in coverage["required_resources"]] == [("mockup", spec["mockup_id"])]
    assert [(row["resource_id"], row["reason"]) for row in coverage["uncovered_resources"]] == (
        [(spec["mockup_id"], "uncovered")] if allocation_blocked else []
    )
    payload = {
        **SCORES, "expected_validation_edition": fence["expected_validation_edition"],
        "expected_spec_version": fence["expected_subject_version"], "expected_head_revision": fence["expected_head_revision"],
        "expected_planning_manifest": cycle["planning_manifest"], "recommendation": "approve",
        **{f"{name}_justification": "The isolated acceptance fixture defines the expected note status." for name in SCORES},
        "idempotency_key": "resource-policy-" + label, "pinpoints": [],
    }
    status_code = 409 if blocked else 201
    result = api("POST", path + "/validation", payload, expected=status_code)
    after, assessments = snapshot(spec), history(spec["id"])
    if blocked:
        detail = result["detail"]
        assert detail["error"] == reason and detail["details"]["spec_id"] == spec["id"], result
        assert after == state and assessments == []
    else:
        assert (result["outcome"], result["planning_result"], result["spec_status"]) == ("success", "ready", "validated")
        entry, = assessments
        assert entry["validation_id"] == result["validation_id"] and entry["head_revision"] == 1
        assert after["status"] == "validated" and after["edition"] == spec["edition"]
        assert after["screen_mockups"] == state["screen_mockups"]
    print(edition, label, status_code, reason or "validated", flush=True)
    return {"before": state, "after": after, "http": status_code, "post": result, "history": assessments,
            "coverage": {key: coverage[key] for key in ("allowed", "enabled", "required_resources", "uncovered_resources")},
            "components": components}

observed = {"edition": edition, "scores": SCORES, "original_stores_used": False}
serve_edition = "baseline" if tagged else "lite"
with serve(serve_edition, directory, home, 1, []) as origin:
    boards, specs, changed, base = {}, {}, {}, {}
    for label, settings in RESTORED.items():
        board = api("POST", "/boards", {"name": f"Spec resource rules {label}"}, expected=201)["id"]
        boards[label] = board
        base[label] = api("PATCH", f"/boards/{board}", {"settings": {**OPTIONS, **settings}})["settings"]
        assert {field: base[label][field] for field in settings} == settings
        specs[label] = author(label, board)
        changed[label] = patch_one(board, *STRICT[label][:2]) if label in STRICT else base[label]
    observed["fixtures"] = {"boards": boards, "specs": specs}
    observed["saved"] = changed

with serve(serve_edition, directory, home, 2, []) as origin:
    observed["after_first_restart"] = {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}
    assert observed["after_first_restart"] == changed
    observed["initial"] = {label: exercise(label, boards[label], spec, label in STRICT) for label, spec in specs.items()}
    restored = {label: patch_one(boards[label], control[0], RESTORED[label][control[0]]) for label, control in STRICT.items()}
    assert {**restored, "control": changed["control"]} == base
    observed["restored"] = base

with serve(serve_edition, directory, home, 3, []) as origin:
    observed["after_second_restart"] = {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}
    assert observed["after_second_restart"] == base
    observed["control_restored"] = history(specs["control"]["id"])
    assert observed["control_restored"] == observed["initial"]["control"]["history"]
    observed["after_restoration"] = {label: exercise(label, boards[label], specs[label], False) for label in STRICT}
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    observed["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert observed["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", observed)
