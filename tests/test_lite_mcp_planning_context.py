import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Ideation, IdeationKnowledgeBase, IdeationQAItem, Refinement, RefinementKnowledgeBase, SpecKnowledgeBase,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_planning_context_matches_native_profiles_without_writes(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'planning-context.db'}")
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
    ctx = SimpleNamespace(agent_id=actor.actor_id, agent_name=actor.actor_name, permissions=actor.permissions, realm_id="local")
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=ctx))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    forbid_commit = AsyncMock(side_effect=AssertionError("Planning context must be read-only"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", forbid_commit)

    async def authorize(board_id):
        return actor if board_id == "work" else None

    def open_uow(principal):
        return uows(actor=principal)

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local"),
                Board(id="outside", name="Outside", owner_id="other", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Ideation(id="idea", board_id="work", title="Scoped idea", created_by="reader"),
                Ideation(id="foreign", board_id="outside", title="Unrelated idea", created_by="other"),
            ])
            await session.flush()
            session.add(Refinement(id="refine", board_id="work", ideation_id="idea", title="Derived plan",
                                   delivery_context="greenfield", created_by="reader"))
            await session.flush()
            session.add_all([
                _draft_spec(actor, "spec", ideation_id="idea", refinement_id="refine",
                            functional_requirements=[{"id": "fr_a", "text": "Keep the context intact"}],
                            decisions=[
                                {"id": "active", "title": "Current plan", "status": "active"},
                                {"id": "older", "title": "Previous plan", "status": "superseded"},
                            ]),
                IdeationQAItem(id="idea-question", ideation_id="idea", question="Which material?", asked_by="reader"),
                IdeationKnowledgeBase(id="idea-kb", ideation_id="idea", title="Idea evidence", content="Original content", created_by="reader"),
                RefinementKnowledgeBase(id="refine-kb", refinement_id="refine", title="Refinement evidence", content="Plan content", created_by="reader"),
            ])
            await session.flush()
            session.add(SpecKnowledgeBase(id="spec-kb", spec_id="spec", title="Spec evidence", content="Spec content", created_by="reader"))

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def read(kind, identity, **options):
                return await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": kind, "target_id": identity, "profile": "context",
                    **({"context": options} if options else {}),
                })

            for kind, identity, kb_id in (
                ("ideation", "idea", "idea-kb"), ("refinement", "refine", "refine-kb"), ("spec", "spec", "spec-kb"),
            ):
                tool = await native_mcp.mcp.get_tool(f"okto_pulse_get_{kind}_context")
                old_arguments = {"board_id": "work", f"{kind}_id": identity}
                options_to_compare = [
                    {}, {"profile": "summary"}, {"profile": "detail"}, {"profile": "full"},
                    {"profile": "full", "include_knowledge": False, "include_mockups": False,
                     "include_qa": False, "include_architecture": False},
                ]
                if kind == "spec":
                    options_to_compare.append({"profile": "full", "include_superseded": True})
                for options in options_to_compare:
                    current = await read(kind, identity, **options)
                    assert not current.isError, current.content
                    native = json.loads(await tool.fn(**old_arguments, **options))
                    assert current.structuredContent["result"] == native
                    assert current.structuredContent["provenance"] == [{"type": kind, "id": identity}]
                    if options.get("include_superseded"):
                        assert [entry["id"] for entry in native["decisions"]] == ["active", "older"]
                full = (await read(kind, identity, profile="full")).structuredContent
                assert kb_id in {item["id"] for item in full["result"]["knowledge_bases"]}
                assert full == (await read(kind, identity, profile="full")).structuredContent
                if kind == "refinement":
                    assert full["result"]["parent_ideation"]["id"] == "idea"
                if kind == "spec":
                    assert full["result"]["functional_requirements"][0]["id"] == "fr_a"
                    assert [entry["id"] for entry in full["result"]["decisions"]] == ["active"]
                    checklist = full["result"]["gate_readiness"]["spec_checklist"]
                    assert checklist["mode"] is None and checklist["allowed"] is False
                    assert checklist["reason"] == "checklist_validation_binding_snapshot_missing"
                    assert checklist["configuration_error"]["details"]["gate_type"] == "spec_checklist"

            foreign = await read("ideation", "foreign")
            assert foreign.structuredContent["error"]["code"] == "NOT_FOUND"
            invalid = await read("ideation", "idea", include_superseded=True)
            assert invalid.structuredContent["error"]["code"] == "VALIDATION_ERROR"
            before = (await read("ideation", "idea")).structuredContent
            async with factory.begin() as session:
                session.info["realm_scope"] = RealmScope.local()
                idea = await session.get(Ideation, "idea")
                idea.title = "Edited title"
            after = (await read("ideation", "idea")).structuredContent
            assert after["revision"] != before["revision"]
            assert after["result"]["title"] == "Edited title"
            forbid_commit.assert_not_awaited()
    finally:
        await runtime.engine.dispose()
