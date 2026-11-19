from types import SimpleNamespace

from fastmcp import Client
import pytest
from sqlalchemy import update

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.kg.interfaces.registry import get_kg_registry
from core.ports.coordination import register_coordination_providers
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.coordination import build_root_bound_community_write_lock_port, register_community_coordination_providers
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.grafx_cypher_executor import CommunityGrafxCypherExecutor
from pulse_lite.adapters.grafx_query_execution import CommunityGraphQueryExecution
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, ArchitectureDesign, Board, SpecKnowledgeBase
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from test_grafx_graph_store import BOARD_ID, _attrs, real_store  # noqa: F401
from test_grafx_global_discovery_providers import _DatabaseSlot, _runtime, _seed, _vector
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_knowledge_search_reads_native_sources_and_binds_cursors(tmp_path, monkeypatch, real_store):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'knowledge.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    register_community_coordination_providers()
    register_coordination_providers(write_lock_port=build_root_bound_community_write_lock_port(tmp_path / "kg"))
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    scoped = ActorContext("agent", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local", permissions=["*"])
    global_actor = ActorContext("agent", "mcp", actor_kind="agent", realm_id="local", permissions=["*"])
    current_actor = scoped

    async def authorize(board_id):
        return current_actor if board_id == BOARD_ID else None

    async def authorize_global():
        return global_actor

    configured_registry = get_kg_registry()
    graph_store, graph, _, _ = real_store
    execution = CommunityGraphQueryExecution()
    executor = CommunityGrafxCypherExecutor(lambda _: graph, query_timeout=execution.remaining)

    def encode(query):
        if query == "Delivery":
            return _vector()
        raise RuntimeError("Use the native literal fallback for this fixture")

    monkeypatch.setattr(configured_registry, "embedding_provider", SimpleNamespace(encode=encode))
    monkeypatch.setattr(configured_registry, "graph_store", graph_store)
    monkeypatch.setattr(configured_registry, "cypher_executor", executor)
    monkeypatch.setattr(configured_registry, "graph_query_execution", execution)
    for identity, layer, body in (
        ("knowledge-visible", "canonical", "Retry a delivery only after checking the durable state."),
        ("knowledge-working", "working", "Private in-progress candidate."),
    ):
        graph_store.create_node(BOARD_ID, "Decision", identity, {
            **_attrs("Delivery rule", "spec:spec", "search", content=body),
            "graph_layer": layer, "revocation_reason": None,
        })

    global_slot = _DatabaseSlot(tmp_path / "global.grafx")
    discovery = _runtime(global_slot)
    monkeypatch.setattr(configured_registry, "global_discovery_runtime", discovery)
    try:
        assert discovery.bootstrap().opened
        _seed(discovery, board_id=BOARD_ID, digest_id="digest-visible", source_id="knowledge-visible")
        _seed(discovery, board_id="foreign", digest_id="digest-foreign", source_id="knowledge-visible")
        _seed(discovery, board_id="restricted", digest_id="digest-restricted", source_id="knowledge-visible")
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id=BOARD_ID, name="Delivery", owner_id="owner", realm_id="local"),
                Board(id="foreign", name="Foreign", owner_id="elsewhere", realm_id="local"),
                Board(id="restricted", name="Restricted search", owner_id="owner", realm_id="local"),
                Agent(id="agent", name="Agent", api_key="test-marker", api_key_hash="test-hash", created_by="owner"),
            ])
            await session.flush()
            session.add_all([
                AgentBoard(agent_id="agent", board_id=BOARD_ID, granted_by="owner"),
                AgentBoard(agent_id="agent", board_id="restricted", granted_by="owner",
                           permission_overrides={"kg": {"query": {"global": False}}}),
                _draft_spec(scoped, "spec", screen_mockups=[{
                    "id": "screen", "title": "Overview", "html_content": "<main>Reconcile the ledger</main>",
                }]),
                _draft_spec(scoped, "other"),
            ])
            await session.flush()
            session.add(ArchitectureDesign(id="design", board_id=BOARD_ID, spec_id="spec", parent_type="spec",
                                           title="Journal", global_description="Reconcile the ledger", created_by="owner"))
            session.add_all([
                SpecKnowledgeBase(id=identity, spec_id=spec, title=title, content=body, created_by="owner")
                for identity, spec, title, body in (
                    ("document-1", "spec", "Delivery checklist", "Check the durable status."),
                    ("document-2", "spec", "Rules", "Delivery requires retry safety."),
                    ("elsewhere", "other", "Other delivery", "Must stay scoped."),
                )
            ])

        host = build_lite_mcp_host(authorize, lambda actor: uows(actor=actor), resolve_global_actor=authorize_global)
        async with Client(host) as client:
            async def search(arguments, *, error=None):
                reply = await client.call_tool_mcp("pulse_knowledge_search", arguments)
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            request = {"board_id": BOARD_ID, "scope": {"type": "spec", "id": "spec"}, "query": "Delivery", "limit": 1}
            first = await search(request)
            hit, = first["hits"]
            assert hit["source_ref"] == {"type": "knowledge_base", "id": "document-1"}
            assert hit["scope_ref"] == request["scope"]
            assert hit["revision"]
            second = await search({**request, "cursor": first["next_cursor"]})
            assert second["hits"][0]["source_ref"]["id"] == "document-2"
            assert "retry safety" in second["hits"][0]["excerpt"]
            assert second["next_cursor"] is None
            assert await search({key: value for key, value in request.items() if key != "board_id"}) == first
            resources = await search({**request, "query": "reconcile ledger", "limit": 5})
            assert {row["source_ref"]["type"] for row in resources["hits"]} == {"architecture", "mockup"}

            grouped = await search({"query": "Delivery"})
            assert [row["source_ref"]["id"] for row in grouped["hits"]] == ["knowledge-visible"]
            assert grouped["hits"][0]["board_id"] == BOARD_ID
            native = await search({"scope": {"type": "board", "id": BOARD_ID}, "query": "Delivery rule"})
            assert [row["source_ref"]["id"] for row in native["hits"]] == ["knowledge-visible"]
            assert "after checking the durable state" in native["hits"][0]["excerpt"]
            assert native["hits"][0]["revision"].startswith("sha256:")
            await search({"board_id": "foreign", "query": "Delivery"}, error="NOT_FOUND")
            await search({**request, "query": " "}, error="VALIDATION_ERROR")
            await search({**request, "query": "v" * 2001}, error="VALIDATION_ERROR")
            await search({**request, "cursor": "bad"}, error="VALIDATION_ERROR")
            await search({**request, "scope": {"type": "spec", "id": "missing"}}, error="NOT_FOUND")

            current_actor = ActorContext("agent", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                         permissions=["board.read", "spec.entity.read"])
            await search(request, error="POLICY_BLOCKED")
            current_actor = scoped
            async with factory.begin() as session:
                await session.execute(update(SpecKnowledgeBase).where(SpecKnowledgeBase.id == "document-2").values(
                    content="Delivery now requires a recovery check.",
                ))
            stale = await search({**request, "cursor": first["next_cursor"]}, error="CONFLICT")
            assert stale["reason"] == "knowledge_cursor_stale"
    finally:
        global_slot.close()
        await runtime.engine.dispose()
