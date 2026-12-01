
"""Replay cognitive Spec closeout on disposable installed stores."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlencode
from uuid import uuid4
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

EDITION = sys.argv[1]
TAGGED = EDITION == "baseline"
ROOT = LAB / (EDITION + "-cognitive-isolated")
POLICY = "skip_cognitive_consolidation"


def inventory(name):
    return json.loads((REPO / "inventory" / name).read_bytes())


def verify_packages():
    wheel_report = inventory("r5-bug-learning-board-restart-verification.json")
    product = inventory("r5-target-receipt-rest-admission.json")
    site = Path(sys.prefix) / "Lib" / "site-packages"
    packages = wheel_report["tagged_wheels"].values() if TAGGED else [product["wheel"]]
    result = []
    for package in packages:
        path = Path(package["path"])
        assert sha256(path.read_bytes()).hexdigest() == package["sha256"]
        with ZipFile(path) as archive:
            members = [name for name in archive.namelist()
                       if name.startswith(("core/", "pulse_lite/", "okto_pulse/")) and not name.endswith("/")]
            assert members and all((site / name).read_bytes() == archive.read(name) for name in members)
        result.append({"proof": package, "package_members": len(members)})
    return result


def seed_pending(home, board, entities):
    if TAGGED:
        from okto_pulse.community.adapters.rebuild_audit_storage import CommunityFileSystemRebuildAuditArtifactStore
        from okto_pulse.core.kg.rebuild_audit import CognitivePendingMarker, CognitiveConsolidationItemStore
    else:
        from pulse_lite.adapters.rebuild_audit_storage import CommunityFileSystemRebuildAuditArtifactStore
        from core.kg.rebuild_audit import CognitivePendingMarker, CognitiveConsolidationItemStore
    kg = home.resolve(strict=True)
    assert (kg / "rebuild").is_dir()
    archive = CommunityFileSystemRebuildAuditArtifactStore(kg)
    generation = str(uuid4())
    source_set = []
    for item in entities.values():
        spec_id = item["id"]
        if item["decision"] is None:
            source_set.append({"artifact_type": "spec", "id": spec_id, "source_ref": f"spec:{spec_id}"})
        else:
            decision_id = item["decision"]
            source_set.append({"artifact_type": "decision", "id": decision_id,
                               "source_ref": f"decision:{spec_id}:{decision_id}"})
    CognitivePendingMarker(artifact_store=archive).mark_for_generation(
        board_id=board, kg_generation_id=generation, source_set=source_set, event_ref="test-closeout-source",
    )
    items = CognitiveConsolidationItemStore(artifact_store=archive).list_items(board, generation)
    assert {item.source_ref for item in items} == {row["source_ref"] for row in source_set}, items
    assert all(item.status == "pending" for item in items)
    path = kg / "rebuild" / "audit" / "cognitive_pending" / board / (generation + ".json")
    assert path.is_file()
    return path, sha256(path.read_bytes()).hexdigest()


async def seal_spec_fixtures(database, board, entities):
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
            for fixture in entities.values():
                key = f"disposable-spec:{fixture['id']}"
                await adapter.record_semantic_subject_mutation(
                    board_id=board, entity_type=types.PolicyEntityType.SPEC, subject_id=fixture["id"],
                    actor_id=fixture["owner"], idempotency_key=key, request_digest=sha256(key.encode()).hexdigest(),
                    changed_at=datetime.now(timezone.utc),
                )
            await session.commit()
    finally:
        await engine.dispose()


def create_fixtures(client, home):
    fixtures = {}
    for group, cases in {"edited": ("direct", "decision", "rollback"), "control": ("direct", "decision")}.items():
        board = client.call(f"{group}.create", "POST", "/boards", 201, {
            "name": f"Cognitive Spec {group}",
            "settings": {POLICY: False, "delivery_evidence_gate": "advisory"},
        })
        board_id = board["id"]
        entities = {}
        for case in cases:
            label = f"{group}.{case}"
            spec = client.call(f"{label}.create", "POST", f"/boards/{board_id}/specs", 201,
                               {"title": f"Spec {label}", "delivery_context": "greenfield"})
            entity_id = spec["id"]
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            for resource in ("architecture", "mockup", "knowledge_base"):
                client.call(f"{label}.{resource}", "POST",
                            f"/resource-gate/spec/{entity_id}/not-applicable?board_id={board_id}",
                            200, {"resource_type": resource, "justification": "Out of scope for the isolated fixture."})
            decision_id = f"dec_cognitive_{group}" if case == "decision" else None
            decisions = [{"id": decision_id, "title": "Keep the knowledge graph current", "rationale": "The isolated replay requires a pending Decision source.", "status": "active"}] if decision_id else []
            with sqlite3.connect(database, timeout=30) as sql:
                sql.execute("UPDATE specs SET status = 'in_progress', decisions = ? WHERE id = ?",
                            (json.dumps(decisions), entity_id))
                assert sql.execute("SELECT changes()").fetchone() == (1,)
                owner, adoption = sql.execute(
                    "SELECT created_by, architecture_adoption FROM specs WHERE id = ?", (entity_id,)
                ).fetchone()
                assert json.loads(adoption)["spec_id"] == entity_id
            entities[case] = {"id": entity_id, "owner": owner, "decision": decision_id}
        asyncio.run(seal_spec_fixtures(database, board_id, entities))
        path, digest = seed_pending(home, board_id, entities)
        fixtures[group] = {"board": board_id, "entities": entities, "ledger": path, "ledger_sha256": digest}
        print(f"{group} fixture provisioned", flush=True)
    return fixtures


def board_settings(client, name, group, edit=None):
    route = f"/boards/{group['board']}"
    if edit is not None:
        client.call(f"{name}.patch", "PATCH", route, 200, {"settings": {POLICY: edit}})
    return client.call(f"{name}.read", "GET", route)["settings"]


def entity_state(client, label, case):
    result = client.call(label, "GET", f"/specs/{case['id']}")
    return {key: result[key] for key in ("status", "edition", "version")}


def history_count(home, spec_id):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30) as sql:
        return sql.execute("SELECT count(*) FROM spec_history WHERE spec_id = ? AND action = 'status_changed'", (spec_id,)).fetchone()[0]


def evaluate(client, home, name, group, *, allow, case="direct"):
    ref = group["entities"][case]
    board = group["board"]
    spec_id = ref["id"]
    before = entity_state(client, f"{name}.before", ref)
    before_count = history_count(home, spec_id)
    assert before["status"] == "in_progress" and before_count == 0, (name, before, before_count)
    query = urlencode({"entity_type": "spec", "entity_id": spec_id})
    preview = client.call(f"{name}.preview", "GET", f"/boards/{board}/allowed-transitions?{query}")
    done, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "done"]
    print(f"{name} preview {done['blocked_reason']}", flush=True)
    status = 200 if allow else 400
    result = client.call(f"{name}.move", "POST", f"/specs/{spec_id}/move", status, {"status": "done"})
    after = entity_state(client, f"{name}.after", ref)
    after_count = history_count(home, spec_id)
    assert (done["blocked_reason"] is None) is allow, (done, result)
    assert after["status"] == ("done" if allow else "in_progress")
    if allow:
        assert after_count == 1, (name, after_count)
        assert result["status"] == after["status"]
    else:
        assert "cognitive_consolidation_pending" in str(done["blocked_reason"]), done
        assert "cognitive_consolidation_pending" in str(result["detail"]), result
        assert (after, after_count) == (before, before_count)
    pending_preserved = sha256(group["ledger"].read_bytes()).hexdigest() == group["ledger_sha256"]
    assert pending_preserved
    return {"preview_blocked": done["blocked_reason"] is not None,
            "reason": None if allow else "cognitive_consolidation_pending", "move_http": status,
            "status": after["status"], "status_history": after_count, "pending_ledger_preserved": pending_preserved}


def evaluate_pair(replay, home, fixtures, phase, allow_edited):
    return {f"{group}.{case}": evaluate(replay, home, f"{group}.{case}.{phase}", board,
                                       allow=allow_edited and group == "edited", case=case)
            for group, board in fixtures.items() for case in ("direct", "decision")}


def run():
    ROOT.mkdir()
    home = ROOT / "home"
    packages = verify_packages()
    replay = Replay(ROOT)
    report = {"packages": packages, "original_stores_used": False}
    try:
        with serve(EDITION, ROOT, home, 1, []) as replay.origin:
            fixtures = create_fixtures(replay, home)
            settings = {key: board_settings(replay, f"{key}.initial", value) for key, value in fixtures.items()}
            assert not any(row[POLICY] for row in settings.values())
            report["before"] = evaluate_pair(replay, home, fixtures, "initial", False)
            after_edit = board_settings(replay, "edited.enable", fixtures["edited"], edit=True)
            assert after_edit == {**settings["edited"], POLICY: True}
        with serve(EDITION, ROOT, home, 2, []) as replay.origin:
            assert board_settings(replay, "edited.restarted", fixtures["edited"]) == after_edit
            assert board_settings(replay, "control.restarted", fixtures["control"]) == settings["control"]
            report["after_restart"] = evaluate_pair(replay, home, fixtures, "restarted", True)
            restored = board_settings(replay, "edited.disable", fixtures["edited"], edit=False)
            assert restored == settings["edited"]
            report["restored"] = evaluate(
                replay, home, "edited.restored", fixtures["edited"], allow=False, case="rollback",
            )
        report["settings"] = {"initial": False, "edited_after_restart": True, "control_after_restart": False,
                              "restored": False, "unrelated_preserved": True}
        write_json(ROOT / "result.json", report)
    finally:
        write_json(ROOT / "http.json", replay.cases)


if __name__ == "__main__":
    run()




