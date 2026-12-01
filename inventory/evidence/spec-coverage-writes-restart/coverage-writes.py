"""Exercise native Spec validation writes under independent coverage settings."""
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
POLICIES = {
    "business_coverage": "skip_rules_coverage_global",
    "technical_coverage": "skip_trs_coverage_global",
    "contract_coverage": "skip_contract_coverage_global",
    "integration_coverage": "skip_ir_coverage_global",
    "observability_coverage": "skip_or_coverage_global",
    "task_requirement_links": "skip_task_requirement_link_gate_global",
}
OPTIONS = {**POLICY, "require_spec_validation": True, "require_full_context_for_critical_actions": False}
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
    saved = api("PUT", binding, {"mode": "off", "expected_revision": before["expected_revision"],
                                "template_version_id": "/specify/v1"})
    assert saved["effective"]["mode"] == "off"
    drafted = api("POST", f"/boards/{board}/specs", {
        "title": "Policy effect fixture", "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
        "technical_requirements": [{"id": "tr_note", "text": "Store the note atomically."}],
        "api_contracts": [{"id": "api_notes", "method": "POST", "path": "/notes"}],
        "integration_requirements": [{"id": "ir_note", "title": "Sync notes"}],
        "observability_requirements": [{"id": "or_note", "title": "Track note writes"}],
    }, expected=201)
    assert drafted["status"] == "draft"
    path = f"/specs/{drafted['id']}"
    card = api("POST", f"/boards/{board}/cards", {
        "title": "Record a note", "card_type": "normal", "spec_id": drafted["id"],
    }, expected=201)["card"]["id"]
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
    print(edition, label, "native", state["status"], "with lint receipt and Task", flush=True)
    return {"id": drafted["id"], "edition": drafted["edition"], "draft": drafted["status"],
            "review": review["status"], "approval": approval["status"] if approval else None,
            "decomposition": decomposition["success"], "lint_id": lint["result_id"], "status": state["status"], "card": card}

def history(spec):
    return sorted(api("GET", f"/specs/{spec}/validations")["validations"], key=lambda row: row["head_revision"])

def exercise(label, board, spec, strict):
    path = f"/specs/{spec['id']}"
    cycle = api("GET", path + "/validation-cycle?include_planning=true")
    components = {row["key"]: row for row in cycle["planning_readiness"]["components"] if row["key"] in POLICIES}
    assert components.keys() == POLICIES.keys()
    assert {key for key, item in components.items() if item["state"] == "blocked"} == ({label} if strict else set()), components
    before = api("GET", path)
    assert before["status"] == spec["status"] and history(spec["id"]) == []
    card = api("GET", f"/cards/{spec['card']}")
    assert card["spec_id"] == spec["id"]
    fence = cycle["submission_fence"]
    assert fence["expected_head_revision"] == 0 and fence["expected_validation_edition"] == spec["edition"]
    payload = {
        **SCORES, "expected_validation_edition": fence["expected_validation_edition"],
        "expected_spec_version": fence["expected_subject_version"], "expected_head_revision": fence["expected_head_revision"],
        "expected_planning_manifest": cycle["planning_manifest"],
        "recommendation": "approve", "pinpoints": [], "idempotency_key": "spec-coverage-setting-" + label,
        **{f"{name}_justification": "The bounded fixture describes the expected note retrieval." for name in SCORES},
    }
    status = 409 if strict else 201
    result = api("POST", path + "/validation", payload, expected=status)
    after = api("GET", path)
    ledger = history(spec["id"])
    if strict:
        component = components[label]
        detail = result["detail"]
        assert component["reason_codes"] == [label + "_required"], component
        assert detail["message"] == component["message"], (detail, component)
        assert before == after and ledger == []
    else:
        assert result["spec_status"] == after["status"] == "validated" and result["outcome"] == "success"
        assert result["planning_result"] == "ready" and not result["planning_blockers"]
        item, = ledger
        assert item["validation_id"] == result["validation_id"] and item["spec_id"] == spec["id"]
        assert item["board_id"] == board and item["head_revision"] == 1 and item["validation_edition"] == spec["edition"]
    assert api("GET", f"/cards/{spec['card']}") == card
    print(edition, label, status, result.get("outcome", "no validation written"), flush=True)
    return {"preview": components, "status": status, "reply": result, "ledger": ledger, "task_unchanged": True,
            "before": {key: before[key] for key in ("id", "status", "version", "edition")},
            "after": {key: after[key] for key in ("id", "status", "version", "edition")}}

record = {"edition": edition, "scores": SCORES, "original_stores_used": False}
with serve(runtime, directory, home, 1, []) as origin:
    boards, specs, base, strict = {}, {}, {}, {}
    for label in (*POLICIES, "control"):
        board = api("POST", "/boards", {"name": "Effective coverage " + label}, expected=201)["id"]
        boards[label] = board
        base[label] = api("PATCH", f"/boards/{board}", {"settings": OPTIONS})["settings"]
        assert all(base[label][key] is True for key in POLICIES.values())
        specs[label] = author(label, board)
        strict[label] = patch_one(board, POLICIES[label], False) if label in POLICIES else base[label]
    record["fixtures"] = {"boards": boards, "specs": specs}
    record["settings"] = {"baseline": base, "strict": strict}

def read_settings():
    return {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}

with serve(runtime, directory, home, 2, []) as origin:
    record["settings"]["after_first_restart"] = read_settings()
    assert record["settings"]["after_first_restart"] == strict
    record["initial"] = {label: exercise(label, board, specs[label], label in POLICIES) for label, board in boards.items()}
    for label in POLICIES:
        assert patch_one(boards[label], POLICIES[label], True) == base[label]

with serve(runtime, directory, home, 3, []) as origin:
    record["settings"]["after_second_restart"] = read_settings()
    assert record["settings"]["after_second_restart"] == base
    record["restored"] = {label: exercise(label, boards[label], specs[label], False) for label in POLICIES}
    assert record["initial"]["control"]["ledger"] == history(specs["control"]["id"])
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    record["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert record["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", record)
