"""Replay native Card missing-reference enforcement on disposable installed stores."""

import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import json
import sqlite3
import sys
from urllib.parse import urlencode

LAB = Path(__file__).resolve().parent
sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/missing-link-spec-527d6f55")
from replay import EDITION, POLICY, TAGGED, Replay, board_settings, serve, verify_packages, write_json

ROOT = LAB / (EDITION + "-missing-link" + (sys.argv[2] if len(sys.argv) > 2 else ""))
TARGET = "00000000-0000-4000-a000-000000000002"


def database_path(home):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    return database


async def seal_fixtures(database, board_id, cards):
    from sqlalchemy.engine import URL
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    adapters = "okto_pulse.community.adapters" if TAGGED else "pulse_lite.adapters"
    core = "okto_pulse.core" if TAGGED else "core"
    assessment = import_module(f"{adapters}.sqlalchemy_semantic_guideline_assessment")
    types = import_module(f"{core}.domain.guideline_policy")
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=str(database)))
    try:
        async with async_sessionmaker(engine)() as session:
            adapter = assessment.CommunitySqlAlchemySemanticGuidelineAssessment(session)
            for card_id, owner in cards:
                key = f"disposable-card:{card_id}"
                await adapter.record_semantic_subject_mutation(
                    board_id=board_id, entity_type=types.PolicyEntityType.CARD, subject_id=card_id,
                    actor_id=owner, idempotency_key=key, request_digest=sha256(key.encode()).hexdigest(),
                    changed_at=datetime.now(timezone.utc),
                )
            await session.commit()
    finally:
        await engine.dispose()


def create_fixtures(client, home):
    fixtures = {}
    for group, cases in {"edited": ("card", "rollback"), "control": ("card",)}.items():
        board = client.call(f"{group}.create", "POST", "/boards", 201, {
            "name": f"Missing reference on Card {group}",
            "settings": {POLICY: "blocking", "delivery_evidence_gate": "advisory", "require_task_validation": False},
        })
        board_id = board["id"]
        spec = client.call(f"{group}.spec", "POST", f"/boards/{board_id}/specs", 201,
                           {"title": f"Task source {group}", "delivery_context": "greenfield"})
        database = database_path(home)
        cards = {}
        owners = []
        for case in cases:
            label = f"{group}.{case}"
            card = client.call(f"{label}.create", "POST", f"/boards/{board_id}/cards", 201, {"title": f"Task {label}", "spec_id": spec["id"]})["card"]
            card_id = card["id"]
            for resource in ("architecture", "mockup", "knowledge_base"):
                client.call(f"{label}.{resource}", "POST",
                            f"/resource-gate/card/{card_id}/not-applicable?board_id={board_id}",
                            200, {"resource_type": resource, "justification": "Out of scope for the isolated fixture."})
            with sqlite3.connect(database, timeout=30) as sql:
                assert sql.execute(
                    "UPDATE cards SET status = 'validation', spec_id = NULL, linked_test_task_ids = ? WHERE id = ?",
                    (json.dumps([TARGET]), card_id),
                ).rowcount == 1
                owner, = sql.execute("SELECT created_by FROM cards WHERE id = ?", (card_id,)).fetchone()
            cards[case] = card_id
            owners.append((card_id, owner))
        asyncio.run(seal_fixtures(database, board_id, owners))
        fixtures[group] = {"board": board_id, "cards": cards}
    return fixtures


def entity_state(client, name, card_id):
    body = client.call(name, "GET", f"/cards/{card_id}")
    return {key: body[key] for key in ("status", "linked_test_task_ids", "missing_link_context", "subject_version")}


def history(home, card_id):
    with sqlite3.connect(database_path(home).as_uri() + "?mode=ro", uri=True, timeout=30) as sql:
        return [json.loads(details) for (details,) in sql.execute(
            "SELECT details FROM activity_logs WHERE card_id = ? AND action = 'card_moved'", (card_id,),
        )]


def evaluate(client, home, name, group, *, allow, case="card"):
    card_id = group["cards"][case]
    board = group["board"]
    before = entity_state(client, f"{name}.before", card_id)
    assert before["status"] == "validation" and history(home, card_id) == [], (name, before)
    query = urlencode({"entity_type": "card", "entity_id": card_id})
    preview = client.call(f"{name}.preview", "GET", f"/boards/{board}/allowed-transitions?{query}")
    done, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "done"]
    print(f"{EDITION} {name}: {done['blocked_reason']}", flush=True)
    status = 200 if allow else 409
    result = client.call(f"{name}.move", "POST", f"/cards/{card_id}/move", status, {
        "status": "done",
        "completeness": 100,
        "completeness_justification": "The disposable validation fixture was fully exercised.",
        "drift": 0,
        "drift_justification": "The fixture does not require a product code change.",
        "conclusion": "Completed the disposable validation fixture. The missing Test Task reference is retained for review. "
                      "The native transition preview and persisted Card readback were checked. No product files were changed.",
    })
    after = entity_state(client, f"{name}.after", card_id)
    activities = history(home, card_id)
    assert (done["blocked_reason"] is None) is allow, (done, result)
    assert after["status"] == ("done" if allow else "validation")
    if allow:
        event, = activities
        assert (event["from_status"], event["to_status"]) == ("validation", "done")
        assert result["status"] == after["status"]
    else:
        assert "missing_links_open" in str(done["blocked_reason"]), done
        assert result["detail"]["code"] == "missing_links_open", result
        assert after == before and activities == []
    context = before["missing_link_context"]
    assert context == after["missing_link_context"]
    assert context["mode"] == ("advisory" if allow else "blocking")
    assert context["authority"] == "relational_source" and context["status"] == "available"
    assert context["would_block_done"] is (not allow) and context["finding_count"] == 1
    assert context["findings"] == [{
        "source_ref": f"card:{card_id}", "field": "linked_test_task_ids",
        "target_ref": TARGET, "reason": "target_absent", "correction_operation": "update_card",
    }]
    assert before["linked_test_task_ids"] == after["linked_test_task_ids"] == [TARGET]
    return {"preview_blocked": done["blocked_reason"] is not None, "reason": None if allow else "missing_links_open",
            "move_http": status, "status": after["status"], "status_history": len(activities),
            "mode": context["mode"], "authority": context["authority"], "findings": context["finding_count"],
            "source_ref_preserved": True}


def run():
    ROOT.mkdir()
    home = ROOT / "home"
    replay = Replay(ROOT)
    report = {"packages": verify_packages(), "original_stores_used": False}
    try:
        with serve(EDITION, ROOT, home, 1, []) as replay.origin:
            fixtures = create_fixtures(replay, home)
            settings = {key: board_settings(replay, f"{key}.initial", value) for key, value in fixtures.items()}
            assert all(row[POLICY] == "blocking" for row in settings.values())
            report["before"] = {name: evaluate(replay, home, f"{name}.card.initial", fixture, allow=False)
                                for name, fixture in fixtures.items()}
            after_edit = board_settings(replay, "edited.enable", fixtures["edited"], edit="advisory")
            assert after_edit == {**settings["edited"], POLICY: "advisory"}
        with serve(EDITION, ROOT, home, 2, []) as replay.origin:
            assert board_settings(replay, "edited.restarted", fixtures["edited"]) == after_edit
            assert board_settings(replay, "control.restarted", fixtures["control"]) == settings["control"]
            report["after_restart"] = {name: evaluate(replay, home, f"{name}.card.restarted", fixture, allow=name == "edited")
                                       for name, fixture in fixtures.items()}
            restored = board_settings(replay, "edited.disable", fixtures["edited"], edit="blocking")
            assert restored == settings["edited"]
            report["restored"] = evaluate(replay, home, "edited.restored", fixtures["edited"], allow=False, case="rollback")
        report["settings"] = {"initial": "blocking", "edited_after_restart": "advisory", "control_after_restart": "blocking",
                              "restored": "blocking", "unrelated_preserved": True}
        write_json(ROOT / "result.json", report)
    finally:
        write_json(ROOT / "http.json", replay.cases)


if __name__ == "__main__":
    run()