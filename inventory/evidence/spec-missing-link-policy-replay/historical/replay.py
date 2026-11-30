
"""Replay Spec missing-link policy closeout on disposable installed stores."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlencode

from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

EDITION = sys.argv[1]
TAGGED = EDITION == "baseline"
ROOT = LAB / (EDITION + "-missing-link")
POLICY = "missing_link_gate"


def inventory(name):
    return json.loads((REPO / "inventory" / name).read_bytes())


def verify_packages():
    wheel_report = inventory("r5-bug-learning-board-restart-verification.json")
    product = inventory("r5-guide-clipboard-verification.json")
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
    for group, cases in {"edited": ("decision", "rollback"), "control": ("decision",)}.items():
        board = client.call(f"{group}.create", "POST", "/boards", 201, {
            "name": f"Missing link Spec {group}",
            "settings": {POLICY: "blocking", "delivery_evidence_gate": "advisory"},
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
            decision_id = f"dec_missing_{group}_{case}"
            decisions = [{"id": decision_id, "title": "Legacy decision with a lost reference",
                          "rationale": "A disposable fixture for current reference integrity.", "status": "active",
                          "linked_requirements": ["fr_absent"]}]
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
        fixtures[group] = {"board": board_id, "entities": entities}
        print(f"{group} fixture provisioned", flush=True)
    return fixtures


def board_settings(client, name, group, edit=None):
    route = f"/boards/{group['board']}"
    if edit is not None:
        client.call(f"{name}.patch", "PATCH", route, 200, {"settings": {POLICY: edit}})
    return client.call(f"{name}.read", "GET", route)["settings"]


def entity_state(client, label, case):
    result = client.call(label, "GET", f"/specs/{case['id']}")
    return {key: result[key] for key in ("status", "edition", "version", "decisions", "missing_link_context")}


def history_count(home, spec_id):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30) as sql:
        return sql.execute("SELECT count(*) FROM spec_history WHERE spec_id = ? AND action = 'status_changed'", (spec_id,)).fetchone()[0]


def evaluate(client, home, name, group, *, allow, case="decision"):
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
    status = 200 if allow else 409
    result = client.call(f"{name}.move", "POST", f"/specs/{spec_id}/move", status, {"status": "done"})
    after = entity_state(client, f"{name}.after", ref)
    after_count = history_count(home, spec_id)
    assert (done["blocked_reason"] is None) is allow, (done, result)
    assert after["status"] == ("done" if allow else "in_progress")
    if allow:
        assert after_count == 1, (name, after_count)
        assert result["status"] == after["status"]
    else:
        assert "missing_links_open" in str(done["blocked_reason"]), done
        assert "missing_links_open" in str(result["detail"]), result
        assert (after, after_count) == (before, before_count)
    context = before["missing_link_context"]
    assert context == {**after["missing_link_context"]}, (context, after)
    finding = {
        "source_ref": f"spec:{spec_id}:decisions:{ref['decision']}", "field": "linked_requirements",
        "target_ref": "fr_absent", "reason": "target_absent", "correction_operation": "update_spec_entity",
    }
    assert context["mode"] == ("advisory" if allow else "blocking")
    assert context["authority"] == "relational_source" and context["status"] == "available"
    assert context["would_block_done"] is (not allow) and context["findings"] == [finding] and context["finding_count"] == 1
    assert before["decisions"] == after["decisions"] and before["decisions"][0]["linked_requirements"] == ["fr_absent"]
    return {"preview_blocked": done["blocked_reason"] is not None, "reason": None if allow else "missing_links_open",
            "move_http": status, "status": after["status"], "status_history": after_count,
            "mode": context["mode"], "authority": context["authority"], "findings": context["finding_count"],
            "source_ref_preserved": True}

def evaluate_pair(replay, home, fixtures, phase, allow_edited):
    return {f"{group}.{case}": evaluate(replay, home, f"{group}.{case}.{phase}", board,
                                       allow=allow_edited and group == "edited", case=case)
            for group, board in fixtures.items() for case in ("decision",)}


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
            assert all(row[POLICY] == "blocking" for row in settings.values())
            report["before"] = evaluate_pair(replay, home, fixtures, "initial", False)
            after_edit = board_settings(replay, "edited.enable", fixtures["edited"], edit="advisory")
            assert after_edit == {**settings["edited"], POLICY: "advisory"}
        with serve(EDITION, ROOT, home, 2, []) as replay.origin:
            assert board_settings(replay, "edited.restarted", fixtures["edited"]) == after_edit
            assert board_settings(replay, "control.restarted", fixtures["control"]) == settings["control"]
            report["after_restart"] = evaluate_pair(replay, home, fixtures, "restarted", True)
            restored = board_settings(replay, "edited.disable", fixtures["edited"], edit="blocking")
            assert restored == settings["edited"]
            report["restored"] = evaluate(
                replay, home, "edited.restored", fixtures["edited"], allow=False, case="rollback",
            )
        report["settings"] = {"initial": "blocking", "edited_after_restart": "advisory", "control_after_restart": "blocking",
                              "restored": "blocking", "unrelated_preserved": True}
        write_json(ROOT / "result.json", report)
    finally:
        write_json(ROOT / "http.json", replay.cases)


if __name__ == "__main__":
    run()





