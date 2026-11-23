import asyncio

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.enums import SpecStatus
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, KnowledgeSnapshotRecord, LiteMutationReceiptRow, Spec, SpecKnowledgeBase,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import cards
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_cards
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_card_save_uses_native_cards_dependencies_and_revisions(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'cards.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(factory)
    owner = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["*"])
    reader = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "spec.entity.read", "card.entity.read"])
    current_actor = owner

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    async def rest_uow():
        actor = ActorContext("owner", "rest", actor_kind="user", realm_id="local")
        async with uows(actor=actor) as uow:
            yield uow

    app = FastAPI()
    app.include_router(cards.router, prefix="/cards")
    app.dependency_overrides[cards.require_user] = lambda: "owner"
    app.dependency_overrides[cards.get_unit_of_work] = rest_uow
    scenario = {"id": "scenario", "title": "Preserve status", "given": "Current data",
                "when": "It changes", "then": "Status is preserved"}
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="owner", realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "skip_task_requirement_link_gate_global": True,
                }),
                Board(id="foreign", name="Foreign", owner_id="elsewhere", realm_id="local"),
            ])
            await session.flush()
            working = _draft_spec(owner, "spec", test_scenarios=[scenario])
            working.status = SpecStatus.IN_PROGRESS
            session.add_all([working, _draft_spec(owner, "other")])
            await session.flush()
            session.add_all([
                Card(id="foreign-card", board_id="foreign", title="Foreign", created_by="elsewhere"),
                SpecKnowledgeBase(id="example", spec_id="spec", title="Rules", content="Keep the status.", created_by="owner"),
            ])

        async with (Client(build_lite_mcp_host(authorize, lambda actor: uows(actor=actor))) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def save(request_id, patch, *, kind="task", spec_id="spec", error=None, **arguments):
                reply = await mcp.call_tool_mcp("pulse_card_save", {
                    "board_id": "work", "spec_id": spec_id, "card_type": kind,
                    "request_id": request_id, "patch": patch, **arguments,
                })
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            async def guide(identity, kind="task"):
                reply = await mcp.call_tool_mcp("pulse_next", {
                    "board_id": "work", "target_type": kind, "target_id": identity,
                })
                assert not reply.isError, reply.content
                return reply.structuredContent

            first, second = await asyncio.gather(*(save("task", {"title": "Build it"}) for _ in range(2)))
            assert first == second
            task = first["card"]["id"]
            assert (await save("task", {"title": "Different"}, error="CONFLICT"))["reason"] == "request_id_reused"
            assert first["card"]["status"] == "not_started"
            assert first["revision"] == (await guide(task))["revision"]
            await save("foreign", {"title": "No leak", "depends_on": ["foreign-card"]}, error="NOT_FOUND")
            await save("bad-test", {"title": "Missing scenario"}, kind="test", error="VALIDATION_ERROR")
            tested = await save("test", {
                "title": "Verify it", "test_scenario_ids": ["scenario"], "depends_on": [task],
            }, kind="test")
            test = tested["card"]["id"]
            assert tested["card"]["test_scenario_ids"] == ["scenario"]
            assert tested["blockers"] == [item for item in (await guide(test, "test"))["pending"] if item["blocking"]]
            bug = await save("bug", {
                "title": "Fix it", "origin_task_id": task, "severity": "major",
                "expected_behavior": "Status persists", "observed_behavior": "Status reset",
            }, kind="bug")
            assert bug["card"]["origin_task_id"] == task
            edited_bug = await save("bug-edit", {"severity": "minor"}, kind="bug", card_id=bug["card"]["id"],
                                    expected_revision=bug["revision"])
            assert edited_bug["card"]["severity"] == "minor"

            await save("wrong-spec", {"title": "Bad binding"}, spec_id="other", card_id=task,
                       expected_revision=first["revision"], error="NOT_FOUND")
            current_actor = reader
            await save("reader-edit", {"title": "No permission"}, card_id=task,
                       expected_revision=first["revision"], error="POLICY_BLOCKED")
            current_actor = owner

            before_cycle = (await guide(task))["revision"]
            assert (await save("cycle", {"title": "Rollback", "depends_on": [test]}, card_id=task,
                               expected_revision=before_cycle, error="POLICY_BLOCKED"))["reason"] == "dependency_cycle_detected"
            persisted = await rest.get(f"/cards/{task}")
            assert persisted.status_code == 200, persisted.text
            assert persisted.json()["title"] == "Build it"
            assert (await guide(task))["revision"] == before_cycle

            dependencies = await rest.get(f"/cards/{test}/dependencies")
            assert dependencies.status_code == 200, dependencies.text
            assert [card["id"] for card in dependencies.json()] == [task]
            removed = await rest.delete(f"/cards/{test}/dependencies/{task}")
            assert removed.is_success, removed.text
            assert (await save("stale", {"title": "Stale edit"}, kind="test", card_id=test,
                               expected_revision=tested["revision"], error="CONFLICT"))["reason"] == "card_revision_changed"

            added_back = await save("restore", {"depends_on": [task]}, kind="test", card_id=test,
                                    expected_revision=(await guide(test, "test"))["revision"])
            edited = await save("test-edit", {"title": "Edited test"}, kind="test", card_id=test,
                                expected_revision=added_back["revision"])
            assert edited["card"]["title"] == "Edited test"
            assert [card["id"] for card in (await rest.get(f"/cards/{test}/dependencies")).json()] == [task]
            cleared = await save("clear", {"depends_on": []}, kind="test", card_id=test,
                                 expected_revision=edited["revision"])
            assert cleared["revision"] > edited["revision"]
            assert (await rest.get(f"/cards/{test}/dependencies")).json() == []

            edge = {
                "board_id": "work", "source": {"type": "task", "id": task}, "target": {"type": "test", "id": test},
                "relation_type": "precedes", "operation": "add", "request_id": "edge", "expected_revision": cleared["revision"],
            }
            added = await mcp.call_tool_mcp("pulse_relation_save", edge)
            assert not added.isError, added.content
            assert added.structuredContent["graph_impacts"] == [edge["source"], edge["target"]]
            assert (await mcp.call_tool_mcp("pulse_relation_save", edge)).structuredContent == added.structuredContent
            spec_edge = {
                "board_id": "work", "source": {"type": "spec", "id": "spec"},
                "target": {"type": "spec", "id": "other"}, "relation_type": "precedes",
                "operation": "add", "request_id": "edge", "expected_revision": 1, "expected_edition": 1,
            }
            reused = await mcp.call_tool_mcp("pulse_relation_save", spec_edge)
            assert reused.isError, reused.structuredContent
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            reused_correction = await mcp.call_tool_mcp("pulse_relation_save", {
                **edge, "source": {"type": "bug", "id": edited_bug["card"]["id"]},
                "target": {"type": "task", "id": task}, "relation_type": "corrects",
                "expected_revision": edited_bug["revision"],
            })
            assert reused_correction.isError, reused_correction.structuredContent
            assert reused_correction.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            spec_edge["request_id"] = "spec-edge"
            spec_added = await mcp.call_tool_mcp("pulse_relation_save", spec_edge)
            assert not spec_added.isError, spec_added.content
            reused = await mcp.call_tool_mcp("pulse_relation_save", {
                **edge, "request_id": spec_edge["request_id"],
                "operation": "remove", "expected_revision": added.structuredContent["revision"],
            })
            assert reused.isError, reused.structuredContent
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            assert (await mcp.call_tool_mcp("pulse_relation_save", spec_edge)).structuredContent == spec_added.structuredContent

            # Reproduce receipts from a store that accepted the same public ID
            # through both branches before this shared check existed.
            legacy_remove = {
                **spec_edge, "request_id": edge["request_id"], "operation": "remove",
                "expected_revision": spec_added.structuredContent["revision"], "reason": "Remove the Spec dependency",
            }

            async def allow_legacy_receipts(*args, **kwargs):
                return None

            with monkeypatch.context() as legacy:
                legacy.setattr(CommunityLiteProgressStore, "guard_relation_request", allow_legacy_receipts)
                legacy_removed = await mcp.call_tool_mcp("pulse_relation_save", legacy_remove)
                assert not legacy_removed.isError, legacy_removed.content
            assert (await mcp.call_tool_mcp("pulse_relation_save", legacy_remove)).structuredContent == legacy_removed.structuredContent
            assert (await mcp.call_tool_mcp("pulse_relation_save", edge)).structuredContent == added.structuredContent
            graph = await mcp.call_tool_mcp("pulse_read", {
                "board_id": "work", "target_type": "lineage", "target_id": f"card:{test}", "profile": "dependencies",
            })
            assert not graph.isError, graph.content
            relation, = graph.structuredContent["result"]["edges"]
            assert (relation["source"], relation["target"], relation["relationship"]) == (f"task:{task}", f"test:{test}", "precedes")
            removed = await mcp.call_tool_mcp("pulse_relation_save", {
                **edge, "operation": "remove", "request_id": "edge-remove",
                "expected_revision": added.structuredContent["revision"],
            })
            assert not removed.isError, removed.content
            assert removed.structuredContent["revision"] > added.structuredContent["revision"]
            assert (await rest.get(f"/cards/{test}/dependencies")).json() == []

            race = (
                {**edge, "request_id": "cross-race", "expected_revision": removed.structuredContent["revision"]},
                {**spec_edge, "request_id": "cross-race", "expected_revision": legacy_removed.structuredContent["revision"]},
            )
            attempts = await asyncio.gather(*(mcp.call_tool_mcp("pulse_relation_save", item) for item in race))
            winner, = [index for index, attempt in enumerate(attempts) if not attempt.isError]
            conflict = attempts[1 - winner].structuredContent["error"]
            assert conflict["code"] == "CONFLICT" and conflict["details"]["reason"] == "request_id_reused"
            replay = await mcp.call_tool_mcp("pulse_relation_save", race[winner])
            assert replay.structuredContent == attempts[winner].structuredContent
            dependencies = (await rest.get(f"/cards/{test}/dependencies")).json()
            assert [card["id"] for card in dependencies] == ([task] if winner == 0 else [])

            original = lite_mcp_cards.read_entity

            async def malformed(**kwargs):
                result = await original(**kwargs)
                result["result"].pop("id")
                return result

            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_cards, "read_entity", malformed)
                failure = await mcp.call_tool_mcp("pulse_card_save", {
                    "board_id": "work", "spec_id": "spec", "card_type": "task",
                    "request_id": "atomic", "patch": {"title": "Atomic", "depends_on": [task]},
                })
                assert failure.isError
            async with factory() as session:
                assert not await session.scalar(select(Card).where(Card.title == "Atomic"))
                assert await session.get(LiteMutationReceiptRow, ("work", "agent", "owner", "pulse_card_save", "atomic")) is None
                assert (await session.get(Spec, "spec")).status == SpecStatus.IN_PROGRESS
                assert not (await session.scalars(select(KnowledgeSnapshotRecord))).all()
            assert (await save("atomic", {"title": "Atomic", "depends_on": [task]}))["card"]["title"] == "Atomic"
            inherited = await save("inherit", {
                "title": "Use the rule",
                "knowledge_propagation": {
                    "selection_state": "explicit_ids", "mode": "snapshot",
                    "knowledge_ids": ["example"], "justification": "Read the rule while implementing.",
                },
            })
            knowledge = await rest.get(f"/cards/{inherited['card']['id']}/knowledge")
            assert knowledge.is_success, knowledge.text
            assert [item["title"] for item in knowledge.json()["knowledge"]] == ["Rules"]
            async with factory() as session:
                snapshot = await session.scalar(select(KnowledgeSnapshotRecord).where(KnowledgeSnapshotRecord.root_id == "example"))
                assert snapshot and b"Keep the status." in snapshot.content_bytes
    finally:
        await runtime.engine.dispose()
