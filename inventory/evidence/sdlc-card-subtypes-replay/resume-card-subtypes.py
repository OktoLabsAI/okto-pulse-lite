"""Replay Card subtype visibility and mutation behavior on a fresh installed store."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
from uuid import uuid4

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

repo, directory = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
server_kind = "baseline" if edition == "tagged" else "lite"
adapter, core = ("okto_pulse.community", "okto_pulse.core") if edition == "tagged" else ("pulse_lite", "core")
models = import_module(adapter + ".adapters.sqlalchemy_models")
status, kind = (getattr(import_module(core + ".domain.enums"), name) for name in ("CardStatus", "CardType"))
assert Path(models.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

CASES = {
    "task_return": ("normal", "in_progress", "not_started", "reopen", None),
    "test_migrated": ("test", "started", "not_started", "legacy_migration_return", None),
    "bug_migrated": ("bug", "started", "not_started", "legacy_migration_return", None),
    "test_current": ("test", "in_progress", "not_started", "legacy_migration_return", "card_legacy_return_not_eligible"),
    "bug_current": ("bug", "in_progress", "not_started", "legacy_migration_return", "card_legacy_return_not_eligible"),
    "test_rework": ("test", "validation", "in_progress", "test_rework", None),
    "task_rework": ("normal", "rejected", "in_progress", "rework_handoff", "current_rejection_cause_missing"),
    "bug_rework": ("bug", "rejected", "in_progress", "rework_handoff", "current_rejection_cause_missing"),
    "task_internal": ("normal", "validation", "rejected", None, "card_transition_not_allowed"),
    "bug_internal": ("bug", "validation", "rejected", None, "card_transition_not_allowed"),
}

home = directory / "home"
assert home.exists() and home.resolve().is_relative_to(directory.resolve())
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    board, owner = conn.execute("SELECT id,owner_id FROM boards WHERE name='My Board'").fetchone()
    cards = conn.execute("SELECT id,title,card_type,status FROM cards WHERE board_id=?", (board,)).fetchall()
    assert len(cards) == len(CASES) and {row[1] for row in cards} == CASES.keys()
    ids = {label: identity for identity,label,_,_ in cards}
    for identity,label,subtype,state in cards:
        expected,seed,*_ = CASES[label]
        assert (subtype,state) == (expected,"in_progress" if seed=="started" else seed)
        count, = conn.execute("SELECT count(*) FROM activity_logs WHERE card_id=? AND action='card_moved'",
                              (identity,)).fetchone()
        assert count == 0

async def seed_policy_heads():
    writer = import_module(adapter + ".adapters.sqlalchemy_semantic_guideline_assessment")
    domain = import_module(core + ".domain.guideline_policy")
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=str(database)))
    try:
        async with async_sessionmaker(engine)() as session:
            ledger = writer.CommunitySqlAlchemySemanticGuidelineAssessment(session)
            for label, identity in ids.items():
                key = "card-subtype-fixture:" + identity
                await ledger.record_semantic_subject_mutation(
                    board_id=board, entity_type=domain.PolicyEntityType.CARD, subject_id=identity, actor_id=owner,
                    idempotency_key=key, request_digest=sha256(key.encode()).hexdigest(), changed_at=datetime.now(timezone.utc),
                )
            await session.commit()
    finally:
        await engine.dispose()

asyncio.run(seed_policy_heads())

def call(method, path, data=None):
    request = Request(origin + "/api/v1" + path, method=method,
                      headers={"Content-Type": "application/json"},
                      data=None if data is None else json.dumps(data).encode())
    try:
        response = opener.open(request, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        return {"status": response.status, "body": json.load(response)}

result = {}
with serve(server_kind, directory, home, 3, []) as origin:
    for label, (card_type, seed, target, expected_gate, expected_error) in CASES.items():
        identity = ids[label]
        path = f"/cards/{identity}"
        before = call("GET", path)
        assert before["status"] == 200
        initial = "in_progress" if seed == "started" else seed
        assert (before["body"]["status"], before["body"]["card_type"]) == (initial, card_type)
        query = urlencode({"entity_type": "card", "entity_id": identity})
        preview = call("GET", f"/boards/{board}/allowed-transitions?{query}")
        assert preview["status"] == 200, (label, preview)
        edges = [edge for edge in preview["body"]["allowed_transitions"] if edge["to_status"] == target]
        result[label] = {"id": identity, "card_type": card_type, "seed_status": seed, "before": before,
                         "preview": preview, "target": target}
        if expected_gate is None:
            assert not edges, (label, edges)
        else:
            edge, = edges
            assert edge["gate"] == expected_gate, (label, edge)
            if expected_error:
                assert edge["blocked_reason"].startswith(expected_error + ":"), (label, edge)
        move = call("POST", path + "/move", {"status": target})
        after = call("GET", path)
        print(edition, label, [edge["blocked_reason"] for edge in edges], move["status"],
              move["body"].get("detail"), flush=True)
        result[label].update(move=move, after=after)
    write_json(directory / "responses.json", result)

with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
    integrity, = conn.execute("PRAGMA integrity_check").fetchone()
    assert integrity == "ok"
    effects = {}
    for label, identity in ids.items():
        rows = conn.execute("SELECT action,details FROM activity_logs WHERE card_id=? "
                            "AND action IN ('card_status_normalized','card_moved') ORDER BY created_at,id", (identity,)).fetchall()
        effects[label] = [{"action": action, "details": json.loads(details)} for action, details in rows]
write_json(directory / "observed.json", {"edition": edition, "board": board, "responses": result, "effects": effects,
                                         "original_stores_used": False, "fixture_seeded_offline": True,
                                         "sqlite_integrity": integrity})
print(edition, len(result), "Card subtype cases", flush=True)

