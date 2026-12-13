import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardType, SpecStatus
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.mcp.context_projection import CONTEXT_GATE_BUDGET_BYTES
from core.ports.relational_application import register_relational_application_adapter
from core.services.main import CardService
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board, Card, CardDependency, Comment, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_card_context_preserves_native_profiles_and_one_snapshot(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'card-context.db'}")
    factory = runtime.session_factory
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"), kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("reader", "mcp", actor_name="Reader", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    restricted = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                              permissions=tuple(flag for flag in actor.permissions if flag != "card.validation.read"))
    current_actor = actor

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    def open_uow(principal):
        return uows(actor=principal)

    ctx = SimpleNamespace(agent_id=actor.actor_id, agent_name=actor.actor_name, permissions=actor.permissions, realm_id="local")
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=ctx))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    forbid_commit = AsyncMock(side_effect=AssertionError("Card context must hold its read snapshot"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", forbid_commit)

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local"),
                Board(id="outside", name="Outside", owner_id="other", realm_id="local"),
            ])
            await session.flush()
            spec = _draft_spec(actor, "spec", require_task_validation=False, validation_min_confidence=92,
                               functional_requirements=[{"id": "fr_card", "text": "Retain the task plan"}])
            spec.title = "Original Spec"
            spec.status = SpecStatus.IN_PROGRESS
            session.add_all([spec, _draft_spec(ActorContext("other", "mcp", board_id="outside"), "external-spec")])
            await session.flush()
            session.add_all([
                Card(id="task", title="Task", board_id="work", spec_id="spec", created_by="reader"),
                Card(id="test", title="Test", board_id="work", spec_id="spec", card_type=CardType.TEST, created_by="reader"),
                Card(id="bug", title="Bug", board_id="work", spec_id="spec", card_type=CardType.BUG, created_by="reader"),
                Card(id="external", title="External dependency", board_id="outside", spec_id="external-spec", created_by="other"),
                Card(id="mislinked", title="Mislinked", board_id="work", spec_id="external-spec", created_by="reader"),
            ])
            await session.flush()
            session.add_all([
                Comment(id="discussion", card_id="task", author_id="reader", content="Planning thread"),
                CardDependency(id="dependency", card_id="task", depends_on_id="test"),
                CardDependency(id="legacy-cross-board", card_id="task", depends_on_id="external"),
            ])

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def read(card_id, **options):
                return await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": "card", "target_id": card_id,
                    "profile": "context", **({"context": options} if options else {}),
                })

            legacy = await native_mcp.mcp.get_tool("okto_pulse_get_task_context")
            for card_id, options in (
                ("task", {}), ("task", {"profile": "detail"}), ("task", {"profile": "full"}),
                ("task", {"profile": "full", "context_scope": "gate"}),
                ("task", {"profile": "full", "include_comments": False, "include_knowledge": False}),
                ("test", {"profile": "full", "context_scope": "gate"}), ("bug", {"profile": "full"}),
            ):
                response = await read(card_id, **options)
                assert not response.isError, response.content
                current = response.structuredContent
                native = json.loads(await legacy.fn(board_id="work", card_id=card_id, **options))
                assert {k: v for k, v in current["result"].items() if k != "spec_links"} == native
                if card_id == "task" and not options:
                    links = current["result"]["spec_links"]
                    assert links["board_id"] == "work"
                    assert links["card_revision"] > 0
                    assert links["spec_revision"] > 0
                assert current["provenance"] == [{"type": "card", "id": card_id}]
                data = current["result"]
                if card_id == "task":
                    assert [dep["id"] for dep in data["card"]["depends_on"]] == ["test"]
                    assert data["validation_config"]["min_confidence"] == 92
                    if options.get("include_comments") is False:
                        assert "comments" not in data["card"]
                    elif options == {"profile": "full"}:
                        assert data["card"]["comments"][0]["id"] == "discussion"
                if options.get("context_scope") == "gate":
                    assert data["projection"]["payload_bytes"] <= CONTEXT_GATE_BUDGET_BYTES
                    assert data["content_manifest"]["inventory_sha256"]
                if card_id == "test":
                    assert data["test_card_operational_flow"]["applies_to_task_validation"] is False

            for card_id in ("external", "mislinked"):
                for options in ({}, {"profile": "full", "context_scope": "gate"}):
                    assert (await read(card_id, **options)).structuredContent["error"]["code"] == "NOT_FOUND"
                    assert json.loads(await legacy.fn(board_id="work", card_id=card_id, **options)) == {
                        "error": "Card not found"
                    }
            assert (await read("task", context_scope="gate")).structuredContent["error"]["code"] == "VALIDATION_ERROR"

            current_actor = restricted
            limited = await read("task", profile="full", context_scope="gate")
            assert not limited.isError, limited.content
            assert "validations" not in limited.structuredContent["result"]
            assert "validation_history" not in limited.structuredContent["result"]
            current_actor = actor

            get_card = CardService.get_card

            async def change_parent_during_read(service, identity):
                card = await get_card(service, identity)
                async with factory.begin() as writer:
                    writer.info["realm_scope"] = RealmScope.local()
                    parent = await writer.get(Spec, "spec")
                    parent.title = "Updated Spec"
                return card

            with monkeypatch.context() as patch:
                patch.setattr(CardService, "get_card", change_parent_during_read)
                during = await read("task", profile="full")
            after = await read("task", profile="full")
            assert during.structuredContent["result"]["spec"]["title"] == "Original Spec"
            assert after.structuredContent["result"]["spec"]["title"] == "Updated Spec"
            assert during.structuredContent["revision"] != after.structuredContent["revision"]
            forbid_commit.assert_not_awaited()
    finally:
        await runtime.engine.dispose()
