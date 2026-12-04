"""Verify each persisted numeric Task Validation threshold independently."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import Request
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
server_kind = "baseline" if edition == "tagged" else "lite"
adapter, core = ("okto_pulse.community", "okto_pulse.core") if edition == "tagged" else ("pulse_lite", "core")
models = import_module(adapter + ".adapters.sqlalchemy_models")
enums = import_module(core + ".domain.enums")
assert Path(models.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

MATCH = {"min_confidence": 88, "min_completeness": 90, "max_drift": 20}
STRICT = {"min_confidence": (89, "confidence 88 < min 89"),
          "min_completeness": (91, "completeness 90 < min 91"),
          "max_drift": (19, "drift 20 > max 19")}
OPTIONS = {"require_task_validation": True, "require_full_context_for_critical_actions": False,
           "skip_cognitive_consolidation": True, "delivery_evidence_gate": "advisory", "missing_link_gate": "advisory"}
SCORES = {"confidence": 88, "estimated_completeness": 90, "estimated_drift": 20}
AUTHOR = "independent-fixture-author"
LABELS = (*STRICT, "control")
home = directory / "home"
assert home.exists() and home.resolve().is_relative_to(directory.resolve())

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

def patch_field(board, field, value):
    path = f"/boards/{board}"
    prior = api("GET", path)["settings"]
    updated = api("PATCH", path, {"settings": {field: value}})["settings"]
    assert updated == {**prior, field: value} and api("GET", path)["settings"] == updated
    return updated

def not_applicable(board, card):
    for kind in ("architecture", "mockup"):
        api("POST", f"/resource-gate/card/{card}/not-applicable?board_id={board}", {
            "resource_type": kind, "source_channel": "ui",
            "justification": "The disposable fixture validates a stored result without design resources.",
        })

def history(card):
    return api("GET", f"/cards/{card}/validations")

def validate(label, card, *, violations, bounds):
    path = f"/cards/{card}"
    before = api("GET", path)
    assert before["status"] == "validation" and history(card)["total"] == 0
    payload = {
        **SCORES, "idempotency_key": f"numeric-threshold-{label}-{card}",
        "expected_subject_version": before["subject_version"], "recommendation": "approve",
        "confidence_justification": "The declared result can be checked independently.",
        "completeness_justification": "The complete expected result is visible in the fixture.",
        "drift_justification": "The fixture has a small documented scope deviation.",
        "general_justification": "The same validation input is used across every disposable Board.",
    }
    response = api("POST", path + "/validate", payload, expected=201)
    assert response["threshold_violations"] == violations, (label, response)
    assert response["validation_outcome"] == ("failed" if violations else "success"), (label, response)
    assert response["resolved_thresholds"] == {
        **bounds, "required": True, "resolved_from": "board",
        "resolved_sources": dict.fromkeys(("required", *MATCH), "board"),
    }, (label, response["resolved_thresholds"])
    assert response["replayed"] is False and response["reviewer_id"] != AUTHOR
    assert api("POST", path + "/validate", payload, expected=201) == {**response, "replayed": True}
    assert history(card) == {"card_id": card, "total": 1, "validations": [response]}
    after = api("GET", path)
    assert after["status"] == response["card_status"]
    print(edition, label, response["validation_outcome"], response["card_status"],
          response["threshold_violations"], [i["code"] for i in response["completion_gate_failures"]], flush=True)
    return {"before_subject_version": before["subject_version"], "validation": response, "persisted_status": after["status"]}

def seed_cards(database, boards, slots):
    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        with Session(engine) as session, session.begin():
            for label, cases in slots.items():
                for index, (phase, card) in enumerate(cases.items()):
                    session.add(models.Card(id=card, board_id=boards[label], title=f"Threshold fixture {label} {phase}",
                                            created_by=AUTHOR, status=enums.CardStatus.VALIDATION,
                                            card_type=enums.CardType.NORMAL, position=index))
    finally:
        engine.dispose()

async def seed_policy(database, boards, slots):
    writer = import_module(adapter + ".adapters.sqlalchemy_semantic_guideline_assessment")
    domain = import_module(core + ".domain.guideline_policy")
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=str(database)))
    try:
        async with async_sessionmaker(engine)() as session:
            ledger = writer.CommunitySqlAlchemySemanticGuidelineAssessment(session)
            for label, cases in slots.items():
                for identity in cases.values():
                    key = "task-threshold-fixture:" + identity
                    await ledger.record_semantic_subject_mutation(
                        board_id=boards[label], entity_type=domain.PolicyEntityType.CARD, subject_id=identity, actor_id=AUTHOR,
                        idempotency_key=key, request_digest=sha256(key.encode()).hexdigest(), changed_at=datetime.now(timezone.utc),
                    )
            await session.commit()
    finally:
        await engine.dispose()

stages = {"edition": edition, "original_stores_used": False, "fixture_seeded_offline": True, "scores": SCORES}
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    boards, saved_options = {}, {}
    for label in LABELS:
        board, raw = conn.execute("SELECT id,settings FROM boards WHERE name=?", (f"Threshold fixture {label}",)).fetchone()
        count, = conn.execute("SELECT count(*) FROM cards WHERE board_id=?", (board,)).fetchone()
        assert count == 0
        boards[label] = board
        settings = json.loads(raw)
        expected = {**OPTIONS, **MATCH}
        if label in STRICT:
            expected[label] = STRICT[label][0]
        saved_options[label] = {key: settings[key] for key in expected}
        assert saved_options[label] == expected
stages["saved_options"] = saved_options
slots = {label: {"initial": str(uuid4()), **({"restored": str(uuid4())} if label in STRICT else {})} for label in LABELS}
seed_cards(database, boards, slots)
asyncio.run(seed_policy(database, boards, slots))
stages["fixtures"] = {"boards": boards, "cards": slots}
with serve(server_kind, directory, home, 2, []) as origin:
    stages["after_first_restart"] = {}
    stages["initial"] = {}
    equals = {}
    for label, board in boards.items():
        stages["after_first_restart"][label] = api("GET", f"/boards/{board}")["settings"]
        current = stages["after_first_restart"][label]
        assert {key: current[key] for key in saved_options[label]} == saved_options[label]
        equals[label] = {**current, **MATCH}
        for card in slots[label].values():
            not_applicable(board, card)
        card = slots[label]["initial"]
        bounds = {k: current[k] for k in MATCH}
        violations = [STRICT[label][1]] if label in STRICT else []
        stages["initial"][label] = validate(label, card, violations=violations, bounds=bounds)
    stages["restored_policy"] = {
        label: patch_field(board, label, MATCH[label]) if label in STRICT else api("GET", f"/boards/{board}")["settings"]
        for label, board in boards.items()
    }
    assert stages["restored_policy"] == equals
with serve(server_kind, directory, home, 3, []) as origin:
    stages["after_second_restart"] = {label: api("GET", f"/boards/{board}")["settings"] for label, board in boards.items()}
    assert stages["after_second_restart"] == equals
    stages["old_history"] = {}
    for label, slot in slots.items():
        card = slot["initial"]
        stages["old_history"][label] = history(card)
        assert stages["old_history"][label] == {"card_id": card, "total": 1, "validations": [stages["initial"][label]["validation"]]}
    stages["restored"] = {label: validate(label + "-restored", slots[label]["restored"], violations=[], bounds=MATCH) for label in STRICT}
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    stages["sqlite_integrity"], = conn.execute("PRAGMA integrity_check").fetchone()
    assert stages["sqlite_integrity"] == "ok"
write_json(directory / "observed.json", stages)

