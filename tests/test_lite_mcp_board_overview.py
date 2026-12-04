from datetime import datetime, timezone
import json
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest
from sqlalchemy import event

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.design_system import register_design_system_store
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_design_system import CommunitySqlAlchemyDesignSystemStore
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, BoardDesignSystem, Card, DesignSystem, Ideation
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_board_overview_matches_native_totals_and_reads_only_requested_pages(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "board-overview.db")
    _register_effect_ports()
    register_design_system_store(CommunitySqlAlchemyDesignSystemStore())
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)

    async def authorize(board_id):
        if board_id in {"work", "fallback", "empty", "foreign"}:
            return ActorContext("reader", "mcp", actor_kind="agent", board_id=board_id, realm_id="local",
                                permissions=_BOARD_OPERATIONS)
        return None

    async def legacy_context(board_id):
        actor = await authorize(board_id)
        return SimpleNamespace(agent_id=actor.actor_id, agent_name="Reader", realm_id="local", permissions=actor.permissions)

    monkeypatch.setattr(native_mcp, "_get_agent_ctx", legacy_context)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    no_commit = AsyncMock(side_effect=AssertionError("Board overview must remain read-only"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)
    collections = ("ideations", "specs", "cards", "agents")
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local",
                      settings={"design_system_gate_mode": "blocking"}),
                Board(id="fallback", name="Fallback", owner_id="operator", realm_id="local",
                      settings={"design_system_gate_mode": "advisory"},
                      default_config_snapshot={"design_system": {"design_system_id": "ds", "version": 1, "gate_mode": "off"}}),
                Board(id="empty", name="Empty", owner_id="operator", realm_id="local",
                      settings={"design_system_gate_mode": "blocking"}),
                Board(id="foreign", name="Private", owner_id="outside", realm_id="another"),
                DesignSystem(id="ds", title="Catalog v2", version=2, owner_id="operator"),
            ])
            await session.flush()
            session.add(BoardDesignSystem(board_id="work", design_system_id="ds", design_system_version=1))
            actor = await authorize("work")
            for index in range(3):
                stamp = datetime(2026, 11, 1 + index, tzinfo=timezone.utc)
                session.add_all([
                    Ideation(id=f"idea-{index}", board_id="work", title=f"Idea {index}", created_by="reader",
                             archived=index == 2, updated_at=stamp, labels=["reviewed"]),
                    _draft_spec(actor, f"spec-{index}", archived=index == 2, updated_at=stamp),
                    Card(id=f"card-{index}", board_id="work", title=f"Card {index}", created_by="reader",
                         archived=index == 2, description="Authored detail", details="Excluded rich body"),
                    Agent(id=f"agent-{index}", name=f"Agent {index}", is_active=index == 0, created_by="operator",
                          api_key=f"marker-{index}", api_key_hash=f"digest-{index}", created_at=stamp),
                ])
            await session.flush()
            session.add_all([
                AgentBoard(board_id="work", agent_id="agent-0", granted_by="operator"),
                AgentBoard(board_id="work", agent_id="agent-1", granted_by="operator"),
                AgentBoard(board_id="foreign", agent_id="agent-2", granted_by="outside"),
            ])

        legacy = await native_mcp.mcp.get_tool("okto_pulse_get_board")
        async with Client(build_lite_mcp_host(authorize, lambda principal: uows(actor=principal))) as mcp:
            async def read(board_id="work", **options):
                response = await mcp.call_tool_mcp("pulse_read", {
                    "board_id": board_id, "target_type": "board", "profile": "overview", **options,
                })
                assert not response.isError, response.content
                assert response.structuredContent["provenance"] == [{"type": "board", "id": board_id}]
                return response.structuredContent

            sql = []

            def capture(connection, cursor, statement, params, context, executemany):
                sql.append(" ".join(statement.lower().split()))

            event.listen(engine.sync_engine, "before_cursor_execute", capture)
            try:
                default = (await read())["result"]
                count_reads = [query for query in sql if re.search(r"\bfrom (agents|cards|ideations|specs)\b", query)]
                assert len(count_reads) == 4 and all(query.startswith("select count(*)") for query in count_reads)
                sql.clear()
                preview = (await read(include=list(collections), limit=1))["result"]
                row_reads = [query for query in sql if re.search(r"\bfrom (agents|cards|ideations|specs)\b", query)
                             and not query.startswith("select count(*)")]
                assert len(row_reads) == 4 and all(" limit ? offset ?" in query for query in row_reads)
                assert all("cards.details" not in query and "agents.api_key" not in query for query in row_reads)
            finally:
                event.remove(engine.sync_engine, "before_cursor_execute", capture)

            assert default == json.loads(await legacy.fn(board_id="work"))
            assert default["counts"] == {"ideations": 2, "specs": 2, "cards": 3, "agents": 2}
            assert default["design_system"]["mandate"] is True
            effective = default["design_system"]["effective"]
            assert effective["pinned_version"] == 1 and effective["catalog_version"] == 2
            assert effective["version_is_current"] is False

            expected = json.loads(await legacy.fn(board_id="work", include="*"))
            assert preview["collection_page"] == {"offset": 0, "limit": 1, "next_offset": 1}
            assert {kind: preview[kind] for kind in collections} == {kind: expected[kind][:1] for kind in collections}
            second = (await read(include=list(collections), offset=1, limit=1))["result"]
            assert {kind: second[kind] for kind in collections} == {kind: expected[kind][1:2] for kind in collections}
            last = (await read(include=list(collections), offset=2, limit=1))["result"]
            assert last["collection_page"] == {"offset": 2, "limit": 1, "next_offset": None}
            assert last["cards"] == expected["cards"][2:] and last["agents"] == []
            cards = (await read(include=["cards"]))["result"]
            assert cards["cards"] == expected["cards"]
            assert set(cards) == set(default) | {"cards", "collection_page"}
            assert (await read(include=["cards"], offset=2**63 - 1))["result"]["cards"] == []

            for board_id in ("fallback", "empty"):
                current = (await read(board_id))["result"]
                assert current == json.loads(await legacy.fn(board_id=board_id))
                if board_id == "fallback":
                    assert current["design_system"]["effective"]["source"] == "default_snapshot"
                    assert current["design_system"]["gate_mode"] == "advisory"
                else:
                    assert current["design_system"]["effective"] is None

            from pulse_lite.adapters.sqlalchemy_board_overview import CommunityBoardOverviewStore

            read_collections = CommunityBoardOverviewStore.read_collections

            async def insert_after_board_lookup(store, *args, **kwargs):
                async with factory.begin() as writer:
                    writer.info["realm_scope"] = RealmScope.local()
                    writer.add(Card(id="card-3", board_id="work", title="New Card", created_by="reader"))
                return await read_collections(store, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(CommunityBoardOverviewStore, "read_collections", insert_after_board_lookup)
                during = await read(include=["cards"])
            after = await read(include=["cards"])
            assert len(during["result"]["cards"]) == during["result"]["counts"]["cards"] == 3
            assert len(after["result"]["cards"]) == after["result"]["counts"]["cards"] == 4
            assert during["revision"] != after["revision"]

            for options, code in (
                ({"target_id": "fallback"}, "NOT_FOUND"),
                ({"board_id": "foreign"}, "NOT_FOUND"),
                ({"include": ["cards", "cards"]}, "VALIDATION_ERROR"),
                ({"include": "cards"}, "VALIDATION_ERROR"),
                ({"limit": 1}, "VALIDATION_ERROR"),
                ({"include": ["cards"], "offset": 2**63}, "VALIDATION_ERROR"),
            ):
                response = await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": "board", "profile": "overview",
                } | options)
                assert response.isError and response.structuredContent["error"]["code"] == code
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
