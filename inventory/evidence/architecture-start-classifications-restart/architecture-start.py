"""Verify that saved architecture classifications govern native Spec start after restart."""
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

directory.mkdir()
home = directory / "home"
assert home.resolve().is_relative_to(directory.resolve()) and not home.exists()
runtime = "baseline" if tagged else "lite"
SETTINGS = {**POLICY, "require_full_context_for_critical_actions": False}
CODE = "spec_architecture_classification_incomplete"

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

def subject_state(path):
    state = api("GET", path)
    return {key: state[key] for key in ("id", "status", "version", "edition", "functional_requirements", "test_scenarios")}

def classifications(board, subject):
    return f"/boards/{board}/specs/{subject}/architecture-classifications"

def author(board, label):
    root = f"/boards/{board}"
    spec = api("POST", root + "/specs", {
        "title": f"Architecture restart Spec {label}", "delivery_context": "greenfield",
        "acceptance_criteria": [{"id": "ac-note", "text": "Open the saved note."}],
        "test_scenarios": [{"id": "scenario-note", "title": "Open a saved note", "status": "ready",
                            "given": "A saved note", "when": "The operator opens it", "then": "It is visible",
                            "verification_method": "automated_test", "scenario_type": "integration",
                            "linked_criteria": ["ac-note"]}],
    }, expected=201)
    subject = spec["id"]
    path = f"/specs/{subject}"
    task = api("POST", root + "/cards", {
        "title": "Open the saved note", "details": "Display the saved note and retain the stored metadata.",
        "card_type": "normal", "spec_id": subject,
    }, expected=201)["card"]["id"]
    test = api("POST", root + "/cards", {
        "title": "Verify note retrieval", "card_type": "test", "spec_id": subject, "test_scenario_ids": ["scenario-note"],
    }, expected=201)["card"]["id"]
    for card in (task, test):
        for kind in ("architecture", "mockup"):
            api("POST", f"/resource-gate/card/{card}/not-applicable?board_id={board}", {
                "source_channel": "ui", "resource_type": kind, "justification": "Test an existing note retrieval path.",
            })
    api("PATCH", path, {
        "functional_requirements": [{
            "id": "fr-note", "text": "Reveal a stored note", "linked_task_ids": [task],
            "verification": {"mode": "explicit", "required_profiles": ["functional"]},
            "implementation_plan": {"contributions": [{"card_id": task, "scope": "whole_requirement"}]},
        }],
        "acceptance_criteria": [{
            "id": "ac-note", "text": "Open the saved note.", "linked_task_ids": [task],
            "verification_profile": "functional",
            "requirement_links": [{"requirement_type": "functional_requirement", "requirement_id": "fr-note"}],
        }],
    })
    designs = []
    for boundary in ("Storage", "Audit", "Navigation"):
        design = api("POST", path + "/architecture", {
            "title": f"{boundary} boundary", "global_description": "Preserve the existing interface.",
            "interfaces": [{"id": "boundary", "name": f"{boundary} event", "contract_type": "JSON Schema",
                            "event_schema": {"type": "object"}}],
            "architecture_warning_acknowledgement": {"accepted": True, "warning_keys": [],
                                                       "statement": "Reviewed the interface in the disposable fixture."},
        }, expected=201)
        designs.append(design["id"])
    items = api("GET", root + path + "/architecture-candidates")["candidates"]
    ids = {item["id"] for item in items}
    assert len(ids) == len(designs) == 3, (label, sorted(ids))
    cls = classifications(board, subject)
    unreviewed = api("GET", cls)
    assert unreviewed["state_counts"]["pending"] == 3
    current = api("GET", path)
    decided = items if label == "classified" else items[:-1]
    reviewed = api("POST", cls, {
        "expected_spec_version": current["version"], "expected_spec_edition": current["edition"],
        "idempotency_key": "fixture-architecture-classification-" + label,
        "decisions": [{"candidate_ref": row["id"], "expected_source_digest": row["source_digest"],
                       "disposition": "context_only", "reason": "The interface is existing contextual architecture."}
                      for row in decided],
    })
    binding = root + "/checklist-bindings/spec/spec_validation"
    stored = api("GET", binding)
    api("PUT", binding, {"mode": "off", "expected_revision": stored["expected_revision"],
                         "template_version_id": "/specify/v1"})
    assert api("POST", path + "/move", {"status": "review"})["status"] == "review"
    if tagged:
        assert api("POST", path + "/move", {"status": "approved"})["status"] == "approved"
    assert api("POST", path + "/evaluations", REVIEW, expected=201)["success"]
    assert api("POST", path + "/move", {"status": "validated"})["status"] == "validated"
    saved = api("GET", cls)
    count = 3 if label == "classified" else 2
    assert saved["state_counts"]["pending"] == 3 - count and saved["state_counts"]["current"] == count
    print(edition, label, count, "persisted classifications and a validated Spec", flush=True)
    return {"board": board, "spec": subject, "task": task, "test": test, "designs": designs,
            "candidates": sorted(ids), "unreviewed": unreviewed, "intent": reviewed,
            "pending": [] if label == "classified" else [items[-1]["id"]],
            "saved": saved, "spec_before": subject_state(path)}

def start(case, *, allowed):
    board, subject = case["board"], case["spec"]
    path = f"/specs/{subject}"
    state = subject_state(path)
    assert state == case["spec_before"] and state["status"] == "validated"
    reread = api("GET", classifications(board, subject))
    assert reread == case["saved"]
    before_cards = {key: api("GET", f"/cards/{case[key]}") for key in ("task", "test")}
    assert all(card["status"] == "not_started" for card in before_cards.values())
    reply = api("POST", path + "/move", {"status": "in_progress"}, expected=200 if allowed else 409)
    after = subject_state(path)
    if allowed:
        assert reply["status"] == after["status"] == "in_progress"
        expected = {**state, "status": "in_progress", "version": state["version"] + 1}
        assert after == expected, [key for key in expected if after[key] != expected[key]]
    else:
        detail = reply["detail"]
        assert detail["code"] == CODE and detail["details"]["blocking_candidate_ids"] == case["pending"], detail
        assert detail["details"]["blocking_candidate_count"] == len(case["pending"])
        assert after == state
    assert {key: api("GET", f"/cards/{case[key]}") for key in before_cards} == before_cards
    print(edition, subject, "started" if allowed else "blocked by persisted pending candidate", flush=True)
    return {"classification": reread, "before": state, "after": after, "cards_unchanged": True,
            "http": 200 if allowed else 409, "outcome": "started" if allowed else reply["detail"]}

record = {"edition": edition, "original_stores_used": False}
with serve(runtime, directory, home, 1, []) as origin:
    cases = {}
    for label in ("classified", "pending"):
        board = api("POST", "/boards", {"name": "Architecture restart " + label}, expected=201)["id"]
        policy = api("PATCH", f"/boards/{board}", {"settings": SETTINGS})["settings"]
        assert policy["require_spec_validation"] is False
        cases[label] = author(board, label)
    record["cases"] = cases
    write_json(directory / "prepared.json", record)

with serve(runtime, directory, home, 2, []) as origin:
    record["starts"] = {key: start(case, allowed=key == "classified") for key, case in cases.items()}
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    record["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert record["sqlite_integrity"] == "ok"
    record["stored_starts"] = {}
    for label, case in cases.items():
        rows = conn.execute("SELECT changes, version FROM spec_history WHERE spec_id = ? AND action = 'status_changed'",
                            (case["spec"],)).fetchall()
        record["stored_starts"][label] = [version for encoded, version in rows if any(
            change.get("field") == "status" and change.get("old") == "validated"
            and change.get("new") == "in_progress" for change in json.loads(encoded)
        )]
        assert record["stored_starts"][label] == ([case["spec_before"]["version"]] if label == "classified" else [])
write_json(directory / "observed.json", record)
