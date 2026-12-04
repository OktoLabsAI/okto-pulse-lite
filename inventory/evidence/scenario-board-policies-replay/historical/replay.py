"""Replay saved scenario evidence and Test Card limits on an installed edition."""

import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent / "a03-coverage-02146596"))
from stage_replay import serve, write_json


STRICT = {"max_scenarios_per_card": 3, "skip_test_evidence_global": False}
EDITED = {"max_scenarios_per_card": 1, "skip_test_evidence_global": True}
SCENARIOS = ("ts_first", "ts_second", "ts_declared", "ts_after_restore")
OPENER = build_opener(ProxyHandler({}))


def call(origin, method, path, expect, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(origin + "/api/v1" + path, body, {"Content-Type": "application/json"}, method=method)
    try:
        response = OPENER.open(request, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        data = json.load(response)
        assert response.status == expect, (method, path, response.status, expect, data)
        return data


def prepare(api, name):
    board = api("POST", "/boards", 201, {"name": "Scenario policy " + name})["id"]
    path = f"/boards/{board}"
    api("POST", path + "/runtime/activate", 200)
    scenarios = [{"id": name, "title": name, "status": "ready"} for name in SCENARIOS]
    scenarios[2]["verification_method"] = "automated_test"
    spec = api("POST", path + "/specs", 201, {
        "title": "Scenario policy", "delivery_context": "greenfield", "test_scenarios": scenarios,
    })["id"]
    cards = {label: api("POST", path + "/cards", 201, {
        "title": label, "spec_id": spec, "card_type": "test", "test_scenario_ids": list(scenario_ids),
    })["card"]["id"] for label, scenario_ids in {"single": SCENARIOS[:1], "existing": SCENARIOS[:2]}.items()}
    return {"board": board, "spec": spec, **cards}


def settings(api, fixture, expected, before=None):
    path = f"/boards/{fixture['board']}"
    observed = api("GET", path, 200)["settings"]
    assert {field: observed[field] for field in expected} == expected
    if before is not None:
        assert observed == {**before, **expected}
    return observed


def change_policy(api, fixture, expected, before):
    updated = api("PATCH", f"/boards/{fixture['board']}", 200, {"settings": expected})["settings"]
    assert updated == settings(api, fixture, expected, before)


def spec_state(api, fixture):
    spec = api("GET", f"/specs/{fixture['spec']}", 200)
    return {field: spec[field] for field in ("version", "status", "test_scenarios")}


def scenario_status(api, fixture, scenario, *, bypass=False, declared=False):
    path = f"/specs/{fixture['spec']}/scenarios/{scenario}/status"
    before = spec_state(api, fixture)
    response = api("PATCH", path, 200 if bypass else 422, {"status": "passed"})
    after = spec_state(api, fixture)
    if bypass:
        expected = {"scenario_id": scenario, "old_status": "ready", "new_status": "passed",
                    "evidence_provided": False, "evidence_gate_skipped": True,
                    "evidence_verification_status": "bypassed"}
        assert response["result"] == expected, response
        assert all(row.get("evidence") is None for row in after["test_scenarios"] if row["id"] == scenario)
        observed = {row["id"]: row["status"] for row in after["test_scenarios"]}
        original = {row["id"]: row["status"] for row in before["test_scenarios"]}
        assert observed == {**original, scenario: "passed"}
        return {"http": 200, **expected}
    reason = response["detail"]
    if declared:
        assert reason == "verification_evidence_authenticated_result_required", reason
    else:
        assert reason.startswith("evidence_required:"), reason
    assert after == before
    return {"http": 422, "detail": reason, "spec_unchanged": True}


def link(api, fixture, *, limit):
    spec_id, card_id = fixture["spec"], fixture["single"]
    before = spec_state(api, fixture)
    card_path = f"/cards/{card_id}"
    card_before = api("GET", card_path, 200)
    assert card_before["test_scenario_ids"] == list(SCENARIOS[:1])
    status = 409 if limit == 1 else 200
    response = api("POST", f"/specs/{spec_id}/scenarios/ts_second/link-task/{card_id}", status)
    after = spec_state(api, fixture)
    card_after = api("GET", card_path, 200)
    if status == 409:
        detail = response["detail"]
        assert detail["code"] == "max_scenarios_per_card_exceeded"
        assert detail["facts"] == {"provided_count": 2, "max_scenarios_per_card": 1}
        assert after == before and card_after == card_before
        return {"http": status, "detail": detail, "spec_and_card_unchanged": True}
    assert response == {"success": True, "spec_id": spec_id, "scenario_id": "ts_second", "card_id": card_id}
    assert card_after["test_scenario_ids"] == list(SCENARIOS[:2])
    row, = (row for row in after["test_scenarios"] if row["id"] == "ts_second")
    assert set(row["linked_task_ids"]) == {fixture["existing"], card_id}
    return {"http": status, "card_scenarios": card_after["test_scenario_ids"], "reciprocal_link": True}


def read_audit(home, fixture):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        integrity, = db.execute("PRAGMA quick_check").fetchone()
        cases = [json.loads(row[0]) for row in db.execute(
            "SELECT details FROM activity_logs WHERE board_id = ? AND action = 'test_scenario_status_changed'",
            (fixture["board"],),
        )]
        count, = db.execute("SELECT COUNT(*) FROM verification_acceptances WHERE spec_id = ?", (fixture["spec"],)).fetchone()
    assert integrity == "ok" and count == 0
    audit, = cases
    assert audit["spec_id"] == fixture["spec"] and audit["scenario_id"] == "ts_first"
    return {"sqlite_quick_check": integrity, "verification_acceptances": count,
            "activity": {key: audit[key] for key in ("scenario_id", "from_status", "to_status", "actor_kind",
                          "evidence_provided", "evidence_gate_skipped", "evidence_verification_status")}}


def run(edition, wheels):
    directory = LAB / edition
    directory.mkdir()
    home = directory / "home"
    members = {}
    for wheel in wheels:
        with ZipFile(wheel) as archive:
            names = [entry.filename for entry in archive.infolist()
                     if not entry.is_dir() and ".dist-info/" not in entry.filename]
            assert names
            for name in names:
                installed = Path(sys.prefix) / "Lib/site-packages" / name
                assert installed.is_file() and installed.read_bytes() == archive.read(name), name
            members[wheel.name] = len(names)
    observations = {}
    with serve(edition, directory, home, 1, []) as origin:
        api = lambda *args: call(origin, *args)
        subject, control = (prepare(api, label) for label in ("edited", "control"))
        initial = settings(api, subject, STRICT)
        original_control = settings(api, control, STRICT)
        observations["before_edit"] = scenario_status(api, subject, "ts_first")
        change_policy(api, subject, EDITED, initial)
    with serve(edition, directory, home, 2, []) as origin:
        assert settings(api, subject, EDITED, initial)
        assert settings(api, control, STRICT) == original_control
        existing = api("GET", f"/cards/{subject['existing']}", 200)["test_scenario_ids"]
        assert existing == list(SCENARIOS[:2])
        observations["after_edit_restart"] = {
            "edited_settings": EDITED, "control_settings": STRICT, "existing_links": existing,
            "edited_link": link(api, subject, limit=1), "control_link": link(api, control, limit=3),
            "control_status": scenario_status(api, control, "ts_first"),
            "edited_status": scenario_status(api, subject, "ts_first", bypass=True),
            "declared_without_authentication": scenario_status(api, subject, "ts_declared", declared=True),
        }
        change_policy(api, subject, STRICT, initial)
    with serve(edition, directory, home, 3, []) as origin:
        assert settings(api, subject, STRICT) == initial
        assert settings(api, control, STRICT) == original_control
        preserved = {row["id"]: row["status"] for row in spec_state(api, subject)["test_scenarios"]}
        assert preserved == dict.fromkeys(SCENARIOS, "ready") | {"ts_first": "passed"}
        observations["after_restore_restart"] = {
            "edited_settings": STRICT, "control_settings": STRICT,
            "statuses_before_new_attempt": preserved,
            "edited_link": link(api, subject, limit=3),
            "edited_status": scenario_status(api, subject, "ts_after_restore"),
        }
    observations["durable_audit"] = read_audit(home, subject)
    write_json(directory / "observed.json", observations)
    write_json(directory / "provenance.json", {"installed_members": members, "original_stores_used": False,
                                               "fixtures": {"edited": subject, "control": control}})


if __name__ == "__main__":
    run(sys.argv[1], [Path(wheel) for wheel in sys.argv[2:]])
