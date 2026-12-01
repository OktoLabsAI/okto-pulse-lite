"""Replay cognitive readiness and consolidation through installed Task closeout."""
import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys
from urllib.parse import urlencode
from uuid import uuid4

LAB = Path(__file__).resolve().parent
prior = runpy.run_path("D:/tmp/r5qa-5ff971bc/card-execution-policy-4d83b661/replay.py")
Replay, serve, write_json, support, ledger, COMPLETION = (
    prior[name] for name in ("Replay", "serve", "write_json", "support", "ledger", "COMPLETION")
)
EDITION, TAGGED = prior["EDITION"], prior["TAGGED"]
seal_spec = prior["start"]["seal_spec"]
ROLLOUT = "COGNITIVE_READINESS_BLOCKING_ENABLED"
LEGACY = "cognitive_readiness_policy"
SKIP = "skip_cognitive_consolidation"
BLOCKED = "cognitive_consolidation_pending"
EXPIRED = "skip_expired"
SETTINGS = {
    "delivery_evidence_gate": "advisory", "require_task_validation": False, "require_spec_validation": False,
    "skip_task_requirement_link_gate_global": True, "skip_test_coverage_global": True,
    "skip_test_evidence_global": True, "skip_code_evidence_coverage_global": True, "impact_evidence_mode": "off",
}


def stored_policy(database, board):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        saved, = db.execute("SELECT settings FROM boards WHERE id = ?", (board,)).fetchone()
    settings = json.loads(saved)
    return {"raw_legacy_policy": settings.get(LEGACY), "skip_consolidation": settings[SKIP]}


def make_board(client, database, name, blocking, agent, cases):
    board = client.call(f"{name}.board", "POST", "/boards", 201, body={"name": f"Cognitive replay {name}"})["id"]
    path = f"/boards/{board}"
    patched = client.call(f"{name}.typed_settings", "PATCH", path, 200, body={"settings": {
        **SETTINGS, SKIP: not blocking, LEGACY: "blocking",
    }})
    assert LEGACY not in patched["settings"]
    assert stored_policy(database, board) == {"raw_legacy_policy": None, "skip_consolidation": not blocking}
    with closing(sqlite3.connect(database, timeout=30)) as db:
        with db:
            raw, = db.execute("SELECT settings FROM boards WHERE id = ?", (board,)).fetchone()
            mode = "blocking" if blocking else "advisory"
            assert db.execute("UPDATE boards SET settings = ? WHERE id = ?",
                              (json.dumps({**json.loads(raw), LEGACY: mode}), board)).rowcount == 1
    client.call(f"{name}.assign", "POST", f"/agents/{agent}/boards/{board}", 201, keep=False)
    spec = client.call(f"{name}.spec", "POST", f"{path}/specs", 201, body={
        "title": "Disposable readiness fixture", "delivery_context": "greenfield",
    })["id"]
    fixtures = {}
    for label in cases:
        card = client.call(f"{label}.card", "POST", f"{path}/cards", 201, body={
            "title": f"Readiness {label}", "spec_id": spec,
        })["card"]["id"]
        for resource in ("architecture", "mockup", "knowledge_base"):
            client.call(f"{label}.resource.{resource}", "POST",
                        f"/resource-gate/card/{card}/not-applicable?board_id={board}", 200, body={
                            "resource_type": resource, "justification": "Out of scope for this disposable fixture.",
                        })
        fixtures[label] = {"board": board, "card": card}
    with closing(sqlite3.connect(database, timeout=30)) as db:
        with db:
            assert db.execute("UPDATE specs SET status = 'in_progress' WHERE id = ?", (spec,)).rowcount == 1
            owner, = db.execute("SELECT created_by FROM specs WHERE id = ?", (spec,)).fetchone()
    asyncio.run(seal_spec(database, board, spec, owner))
    for label, fixture in fixtures.items():
        moved = client.call(f"{label}.start", "POST", f"/cards/{fixture['card']}/move", 200, body={"status": "in_progress"})
        assert moved["status"] == "in_progress"
    return board, fixtures


def seed_ledger(store, board, fixtures, states):
    generation = str(uuid4())
    now = datetime.now(timezone.utc)
    sources = {f"task:{fixtures[label]['card']}": state for label, state in states.items()}
    report = store.materialize_from_marker(
        board_id=board, kg_generation_id=generation, event_ref="evt-r5-readiness-positive",
        source_set=tuple({"artifact_type": "task", "source_ref": ref, "content_hash": sha256(ref.encode()).hexdigest()}
                         for ref in sources),
        recorded_at=(now - timedelta(days=2)).isoformat(),
    )
    assert report.item_count == len(sources)
    for item in store.list_items(board, generation):
        mode = sources[item.source_ref]
        if mode != "pending":
            revisit = now - timedelta(days=1) if mode == "expired" else now + timedelta(days=1)
            skipped = store.update_item(
                board_id=board, kg_generation_id=generation, item_id=item.item_id,
                new_status="skipped", updated_by_agent_id="fixture-writer",
                outcome_type="no_action_required", reason_code="root_cause_unconfirmed",
                revisit_at=revisit.isoformat(), justification="Isolated synthetic revisit.", actor="fixture-writer",
            )
            assert skipped.status == "skipped"
    return generation


def exercise(client, database, label, fixture, key, phase=1, code=None):
    card, board = fixture["card"], fixture["board"]
    card_uri = f"/cards/{card}"
    query = urlencode({"entity_type": "card", "entity_id": card})
    before = client.call(f"{label}.before", "GET", card_uri, 200)
    available = client.call(f"{label}.preview", "GET", f"/boards/{board}/allowed-transitions?{query}", 200)
    edge, = [edge for edge in available["allowed_transitions"] if edge["to_status"] == "done"]
    reason = edge["blocked_reason"]
    print(f"{EDITION} {label}: {reason or 'allowed'}", flush=True)
    assert before["status"] == "in_progress"
    assert (reason.startswith(code + ":") if code else reason is None), (label, edge)
    if not TAGGED:
        guide = client.mcp(key, phase, "pulse_next", {"board_id": board, "target_type": "task", "target_id": card})
        gate, = [record for record in guide["gates"] if record["id"] == f"card.done.{edge['gate']}"]
        assert gate["result"] == ("fail" if code else "pass"), gate
        if code:
            assert gate["evaluation_reason"] == reason and "transition:done" not in guide["next_actions"]
        client.http[f"{label}.mcp"] = {"gate": gate, "has_completion_action": "transition:done" in guide["next_actions"]}
    status = 409 if code else 200
    moved = client.call(f"{label}.move", "POST", f"{card_uri}/move", status, body=COMPLETION)
    after = client.call(f"{label}.after", "GET", card_uri, 200)
    moves = ledger(database, fixture)["moves"]
    history = [["not_started", "in_progress"]]
    if code:
        detail = moved["detail"]
        returned = detail["code"] if isinstance(detail, dict) else detail.partition(":")[0]
        assert returned == code and before == after and moves == history, (label, detail)
    else:
        assert after["status"] == moved["status"] == "done" and moves == history + [["in_progress", "done"]]
    return {"reason": code, "http": status, "status": after["status"], "moves": len(moves)}


def run():
    suffix = sys.argv[2] if len(sys.argv) > 2 else ""
    root = LAB / (EDITION + suffix)
    root.mkdir()
    home = root / "home"
    client = Replay(root)
    result = {"packages": support["verify_packages"](), "original_stores_used": False}
    adapter = import_module(f"{support['COMMUNITY']}.adapters.rebuild_audit_storage")
    cognitive = import_module(f"{support['CORE']}.kg.rebuild_audit")
    store = cognitive.CognitiveConsolidationItemStore(
        artifact_store=adapter.CommunityFileSystemRebuildAuditArtifactStore(home))
    fixtures = {}
    try:
        os.environ[ROLLOUT] = "true"
        with serve(EDITION, root, home, 1, []) as client.origin:
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            credentials = client.call("agent", "POST", "/agents", 201, body={"name": "Readiness replay agent"}, keep=False)
            agent, key = credentials["agent"]["id"], credentials["reveal_once_secret"]
            strict, strict_cards = make_board(client, database, "strict", True, agent, ("pending", "expired", "valid", "ready"))
            advisory, advisory_cards = make_board(client, database, "advisory", False, agent, ("advisory_expired",))
            fixtures.update(strict_cards, **advisory_cards)
            ledgers = {
                strict: seed_ledger(store, strict, fixtures, {"pending": "pending", "expired": "expired", "valid": "valid"}),
                advisory: seed_ledger(store, advisory, fixtures, {"advisory_expired": "expired"}),
            }
            before_ledgers = {board: store.load_record(board, generation) for board, generation in ledgers.items()}
            assert all(before_ledgers.values())
            result["before_toggle"] = stored_policy(database, strict)
            decisions = {"pending": exercise(client, database, "pending", fixtures["pending"], key, code=BLOCKED)}
            typed = client.call("strict.toggle_skip", "PATCH", f"/boards/{strict}", 200, body={"settings": {SKIP: True}})
            assert typed["settings"][SKIP] is True and LEGACY not in typed["settings"]
            result["after_toggle"] = stored_policy(database, strict)
            assert result["after_toggle"] == {"raw_legacy_policy": "blocking", "skip_consolidation": True}
            decisions["pending_with_skip"] = exercise(client, database, "pending_with_skip", fixtures["pending"], key)
            decisions["expired"] = exercise(client, database, "expired", fixtures["expired"], key, code=EXPIRED)
            for name in ("valid", "ready", "advisory_expired"):
                decisions[name] = exercise(client, database, name, fixtures[name], key)
            assert before_ledgers == {board: store.load_record(board, generation) for board, generation in ledgers.items()}
        os.environ[ROLLOUT] = "false"
        with serve(EDITION, root, home, 2, []) as client.origin:
            result["after_restart"] = stored_policy(database, strict)
            assert result["after_restart"] == result["after_toggle"]
            decisions["rollout_disabled"] = exercise(client, database, "rollout_disabled", fixtures["expired"], key, phase=2)
            assert before_ledgers == {board: store.load_record(board, generation) for board, generation in ledgers.items()}
        result.update(decisions=decisions, ledger_unchanged=True, completion_count=5)
        write_json(root / "result.json", result)
        print(f"{EDITION} confirmed all cognitive completion cases", flush=True)
    finally:
        write_json(root / "http.json", client.http)


if __name__ == "__main__":
    run()
