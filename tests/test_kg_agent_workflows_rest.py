"""Exercise retained agent workflows through REST and native MCP."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from core.domain.realm import RealmScope
from core.kg.cognitive_readiness import R7_HOLD_REASON_CODES
from core.kg.graph_export import export_board_jsonld
from core.kg.interfaces import get_kg_registry
from core.kg.rebuild_audit import CognitiveConsolidationItemStore, CognitivePendingMarker
from core.kg.rebuild_generation import generate_kg_generation_id
from core.mcp.catalog import CoreMcpCatalog
from core.mcp.kg_export_tools import register_kg_export_tools
from core.mcp.kg_power_tools import register_kg_power_tools
from core.mcp.kg_query_tools import register_kg_query_tools
from core.mcp.kg_tools import register_kg_tools
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from core.runtime_registry import register_unit_of_work_factory
from pulse_lite.adapters.composition import configure_community_kg_registry, require_community_routed_graph_composition
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.kg_agent_workflows import router
from pulse_lite.config import CommunitySettings


@pytest.fixture
async def workflows(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'kg-agent-workflows.db'}")
    sessions = build_community_session_factory(engine)
    secret = "isolated-workflow-key"
    identity = SimpleNamespace(id="kg-agent", agent_id="kg-agent", permissions=None, realm_id="local")

    class AuthContext:
        async def get_agent_id(self):
            return identity.id

        async def get_accessible_boards(self):
            return ["assigned"]

        async def get_realm_scope(self):
            return RealmScope.local()

    async def get_agent():
        return identity

    async def get_board_agent(board_id):
        return identity if board_id == "assigned" else None

    try:
        await initialize_current_schema(engine, current_schema_contract())
        async with sessions() as session:
            session.add_all([
                Board(id="assigned", name="Assigned", owner_id="owner", realm_id="local",
                      settings={"kg_query_timeout_ms": 25_000}),
                Board(id="foreign", name="Foreign", owner_id="owner", realm_id="local"),
                Agent(id=identity.id, name="KG Agent", created_by="owner", is_active=True,
                      api_key="test-marker", api_key_hash=hashlib.sha256(secret.encode()).hexdigest()),
            ])
            await session.flush()
            session.add(AgentBoard(agent_id=identity.id, board_id="assigned", granted_by="owner"))
            await session.commit()

        with runtime_value_scope(RuntimeValueRegistry()):
            register_relational_application_adapter(CommunityRelationalApplicationAdapter(
                enable_lite_progress_completion=True,
            ))
            factory = CommunityUnitOfWorkFactory(sessions)
            register_unit_of_work_factory(factory)
            settings = CommunitySettings(
                data_dir=str(tmp_path / "data"),
                kg_base_dir=str(tmp_path / "kg"),
                kg_embedding_mode="stub",
            )
            configure_community_kg_registry(sessions, settings=settings, auth_context_factory=AuthContext)
            registry = get_kg_registry()
            app = FastAPI()
            app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
            app.state.code_traceability_authenticator = CommunityMcpAuthenticator(
                session_factory=sessions, include_permissions=False,
            )
            app.include_router(router, prefix="/api/v1")
            catalog = CoreMcpCatalog(name="kg-agent-workflows", version="0.1.0")
            register_kg_power_tools(catalog, get_agent=get_agent, get_board_agent=get_board_agent)
            register_kg_tools(catalog, get_agent=get_agent, get_board_agent=get_board_agent, get_uow=factory)
            register_kg_export_tools(catalog, get_agent=get_agent, get_board_agent=get_board_agent)
            register_kg_query_tools(
                catalog, get_agent=get_agent, get_board_agent=get_board_agent,
                get_global_agent=get_agent, get_uow=factory,
            )
            try:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    yield client, catalog, registry, {"Authorization": f"Bearer {secret}"}
            finally:
                await registry.graph_lifecycle.close(None)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_jsonld_export_rest_matches_native_pages_and_provenance(workflows):
    client, catalog, registry, headers = workflows
    board_id = "assigned"
    require_community_routed_graph_composition(registry).initialize_board_route(board_id)
    await registry.graph_schema_manager.ensure_bootstrapped(board_id)
    store = registry.graph_store
    store.create_node(board_id, "Entity", "a-prior", {
        "title": "Versão anterior", "graph_layer": "canonical",
        "source_artifact_ref": "spec:architecture", "superseded_by": "b-current",
    })
    store.create_node(board_id, "Entity", "b-current", {
        "title": "Versão atual", "graph_layer": "canonical", "kind_of": "code_evidence",
        "source_artifact_ref": "spec:architecture", "source_session_id": "review-session",
        "created_by_agent": "kg-agent",
    })
    store.create_edge(
        board_id, "belongs_to", "a-prior", "b-current",
        {"confidence": 0.9, "layer": "cognitive"}, from_type="Entity", to_type="Entity",
    )
    existing = export_board_jsonld(board_id)
    path = f"/api/v1/kg/boards/{board_id}/export/jsonld"
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path.replace("assigned", "foreign"), headers=headers)).status_code == 404
    assert (await client.get(path, headers=headers, params={"page_size": "invalid"})).status_code == 422

    tool = await catalog.get_tool("okto_pulse_kg_export_jsonld")
    first = await client.get(path, headers=headers, params={"page_size": 0})
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "application/ld+json"
    assert first.content == (await tool.fn(board_id=board_id, page_size=0)).encode()
    page = first.json()
    assert [page["nodes_exported"], page["edges_exported"], page["last_page"]] == [1, 1, False]
    assert page["next_cursor"] == "a-prior"
    assert {node["@type"] for node in page["@graph"]} == {"prov:Entity", "pulse:Edge"}

    window = {"cursor": page["next_cursor"], "page_size": 1}
    last = await client.get(path, headers=headers, params=window)
    assert last.status_code == 200, last.text
    assert last.content == (await tool.fn(board_id=board_id, **window)).encode()
    end = last.json()
    assert end["last_page"] is True and end["next_cursor"] is None
    [successor] = end["@graph"]
    assert successor["pulse:kindOf"] == "code_evidence"
    assert successor["prov:wasRevisionOf"] == "pulse:a-prior"
    assert successor["prov:wasGeneratedBy"] == "pulse:session/review-session"
    assert successor["prov:wasAttributedTo"] == "pulse:agent/kg-agent"
    assert successor["prov:wasDerivedFrom"] == "spec:architecture"
    assert export_board_jsonld(board_id) == existing
    repeated = await client.get(path, headers=headers, params={"page_size": 1})
    assert repeated.content == first.content


@pytest.mark.asyncio
async def test_jsonld_export_rest_returns_no_partial_document_for_unreadable_graph(workflows, monkeypatch):
    from core.kg import graph_export

    def unreadable(*_args, **_kwargs):
        raise RuntimeError("synthetic provider failure")

    client, catalog, _registry, headers = workflows
    monkeypatch.setattr(graph_export, "_fetch_nodes", unreadable)
    native = await catalog.get_tool("okto_pulse_kg_export_jsonld")
    expected = json.loads(await native.fn(board_id="assigned"))
    response = await client.get("/api/v1/kg/boards/assigned/export/jsonld", headers=headers)
    assert response.status_code == 503
    assert response.json() == {"detail": {
        "code": expected["error"], "message": "Board graph could not be exported",
    }}
    assert expected["error"] == "kg_export_failed"


@pytest.mark.asyncio
async def test_related_context_rest_preserves_native_filters(workflows):
    client, catalog, registry, headers = workflows
    board_id = "assigned"
    require_community_routed_graph_composition(registry).initialize_board_route(board_id)
    await registry.graph_schema_manager.ensure_bootstrapped(board_id)
    store = registry.graph_store
    artifact = "spec:11111111-1111-1111-1111-111111111111"
    for node_id, layer, confidence, source_ref in (
        ("anchor", "canonical", 0.95, artifact),
        ("weak-anchor", "canonical", 0.2, artifact),
        ("outgoing", "canonical", 0.9, "spec:neighbour"),
        ("incoming", "canonical", 0.9, "spec:neighbour"),
        ("second-hop", "canonical", 0.9, "spec:neighbour"),
        ("working", "working", 0.9, "spec:neighbour"),
    ):
        store.create_node(board_id, "Entity", node_id, {
            "title": node_id, "graph_layer": layer, "source_confidence": confidence,
            "source_artifact_ref": source_ref,
        })
    for source, target in (
        ("anchor", "outgoing"), ("incoming", "anchor"), ("outgoing", "second-hop"),
        ("weak-anchor", "second-hop"), ("anchor", "working"),
    ):
        store.create_edge(
            board_id, "belongs_to", source, target, {"confidence": 0.9, "layer": "cognitive"},
            from_type="Entity", to_type="Entity",
        )

    path = f"/api/v1/kg/boards/{board_id}/related-context"
    anchor = {"artifact_id": artifact}
    assert (await client.get(path, params=anchor)).status_code == 401
    assert (
        await client.get(path.replace("assigned", "foreign"), headers=headers, params=anchor)
    ).status_code == 404
    tool = await catalog.get_tool("okto_pulse_kg_get_related_context")

    async def query(**params):
        query_params = {**anchor, **params}
        response = await client.get(path, headers=headers, params=query_params)
        assert response.status_code == 200, response.text
        expected = json.loads(await tool.fn(board_id=board_id, **query_params))
        assert response.json() == expected
        return expected

    outgoing = await query(direction="outgoing", max_depth=1, rel_types=" belongs_to | supersedes, ")
    assert outgoing["applied_graph_layer"] == "canonical"
    assert outgoing["count"] == 1
    [hop] = outgoing["context"]
    assert (hop["center_id"], hop["hop1_id"], hop["hop2_id"], hop["rel1_type"]) == (
        "anchor", "outgoing", None, "belongs_to",
    )
    incoming = await query(direction="incoming", max_depth=1, rel_types="belongs_to")
    assert {row["hop1_id"] for row in incoming["context"]} == {"incoming"}
    expanded = await query(direction="outgoing", max_depth=2, rel_types="belongs_to")
    assert "second-hop" in {row["hop2_id"] for row in expanded["context"]}
    all_layers = await query(direction="outgoing", max_depth=1, graph_layer="all")
    assert all_layers["applied_graph_layer"] == "all"
    assert {row["hop1_id"] for row in all_layers["context"]} == {"outgoing", "working"}
    assert (await query(direction="outgoing", max_depth=1, graph_layer="all", max_rows=1))["count"] == 1
    weaker = await query(direction="outgoing", max_depth=1, min_confidence=0.1)
    assert {row["center_id"] for row in weaker["context"]} == {"anchor", "weak-anchor"}
    assert (await query(direction="outgoing", max_depth=1, rel_types="supersedes"))["context"] == []
    assert (await query())["count"] > 1
    assert (await query(max_rows=1))["count"] == 1
    after_filter = await query(min_confidence=0.1)
    assert {row["center_id"] for row in after_filter["context"]} == {"anchor", "weak-anchor"}

    for bad in (
        {"artifact_id": artifact.removeprefix("spec:")},
        {"direction": "sideways"}, {"max_depth": 3},
    ):
        params = {**anchor, **bad}
        invalid = await client.get(path, headers=headers, params=params)
        native = json.loads(await tool.fn(board_id=board_id, **params))
        assert invalid.status_code == 422
        assert invalid.json() == {"detail": native["error"]}

    invalid_layer = {**anchor, "graph_layer": "unknown"}
    response = await client.get(path, headers=headers, params=invalid_layer)
    native_error = json.loads(await tool.fn(board_id=board_id, **invalid_layer))["error"]
    assert response.status_code == 400
    assert response.json()["type"] == f"/errors/{native_error['code']}" == "/errors/invalid_param"
    assert response.json()["detail"] == native_error["message"]

    invalid_edge = {**anchor, "rel_types": "invalid_edge"}
    response = await client.get(path, headers=headers, params=invalid_edge)
    native_error = json.loads(await tool.fn(board_id=board_id, **invalid_edge))["error"]
    assert native_error["code"] == "graph_error"
    assert response.status_code == 500
    assert response.json()["detail"] == native_error["message"]


@pytest.mark.asyncio
async def test_agent_natural_query_preserves_source_time_and_layer(workflows, monkeypatch):
    client, catalog, registry, headers = workflows
    path = "/api/v1/kg/boards/assigned/query/natural"
    payload = {
        "nl_query": "temporal needle", "limit": 1, "min_confidence": 0.8,
        "since": "2026-10-04", "until": "2026-10-06", "graph_layer": "working", "timeout_ms": 21_000,
    }
    assert (await client.post(path, json=payload)).status_code == 401
    assert (await client.post(path.replace("assigned", "foreign"), headers=headers, json=payload)).status_code == 404
    oversized = await client.post(path, headers=headers, json={"nl_query": "x" * 2001})
    assert oversized.status_code == 422
    assert oversized.json()["detail"]["embedding_invoked"] is False
    assert oversized.json()["detail"]["code"] == "query_too_large"

    require_community_routed_graph_composition(registry).initialize_board_route("assigned")
    await registry.graph_schema_manager.ensure_bootstrapped("assigned")
    monkeypatch.setattr(registry, "embedding_provider", SimpleNamespace(encode=lambda _query: None))
    for identity, layer, day, confidence in (
        ("current", "working", 5, 0.9), ("old", "working", 2, 0.9),
        ("canonical", "canonical", 5, 0.9), ("low-confidence", "working", 5, 0.5),
    ):
        registry.graph_store.create_node("assigned", "Bug", identity, {
            "title": "temporal needle", "content": "temporal needle",
            "graph_layer": layer, "source_confidence": confidence,
            "relevance_score": 0.5, "source_updated_at": datetime(2026, 10, day, tzinfo=timezone.utc),
        })

    tool = await catalog.get_tool("okto_pulse_kg_query_natural")
    response = await client.post(path, headers=headers, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result == json.loads(await tool.fn(board_id="assigned", **payload))
    assert result["applied_graph_layer"] == "working"
    assert [row["node_id"] for row in result["nodes"]] == ["current"]
    assert result["nodes"][0]["source_updated_at"].startswith("2026-10-05")
    assert result["temporal_filter"]["field"] == "source_updated_at"
    assert result["temporal_filter"]["history_complete"] is False


@pytest.mark.asyncio
async def test_agent_global_query_preserves_native_scope_and_layers(workflows, tmp_path, monkeypatch):
    from core.ports.coordination import register_coordination_providers
    from pulse_lite.adapters.coordination import build_root_bound_community_write_lock_port
    from test_grafx_global_discovery_providers import _DatabaseSlot, _runtime, _seed, _vector

    client, catalog, registry, headers = workflows
    path = "/api/v1/kg/query/global"
    payload = {"nl_query": "release decision", "top_k": 1, "graph_layer": "working"}
    assert (await client.post(path, json=payload)).status_code == 401
    assert (await client.post(path, headers=headers, json={**payload, "board_id": "foreign"})).status_code == 404
    invalid = await client.post(path, headers=headers, json={**payload, "graph_layer": "invalid"})
    assert invalid.status_code == 400 and invalid.json()["type"] == "/errors/invalid_param"

    require_community_routed_graph_composition(registry).initialize_board_route("assigned")
    await registry.graph_schema_manager.ensure_bootstrapped("assigned")
    monkeypatch.setattr(registry, "embedding_provider", SimpleNamespace(encode=lambda _query: _vector()))
    for layer in ("canonical", "working"):
        registry.graph_store.create_node("assigned", "Decision", layer, {
            "title": f"release {layer}", "source_artifact_ref": f"spec:{layer}", "graph_layer": layer,
        })
    slot = _DatabaseSlot(tmp_path / "local-global.grafx")
    discovery = _runtime(slot)
    monkeypatch.setattr(registry, "global_discovery_runtime", discovery)
    register_coordination_providers(write_lock_port=build_root_bound_community_write_lock_port(tmp_path / "discovery-lock"))
    try:
        assert discovery.bootstrap().opened
        _seed(discovery, board_id="assigned", digest_id="digest-canonical", source_id="canonical")
        _seed(discovery, board_id="foreign", digest_id="foreign-digest", source_id="working")
        discovery.upsert_decision_digest(
            digest_id="digest-working", board_id="assigned", original_node_id="working",
            title="release working", summary="working decision", node_type="Decision",
            graph_layer="working", embedding=_vector(), created_at="2026-08-28T12:00:00Z",
        )
        discovery.link_board_digest(board_id="assigned", digest_id="digest-working")
        search = Mock(wraps=discovery.search_decision_digests)
        monkeypatch.setattr(discovery, "search_decision_digests", search)
        tool = await catalog.get_tool("okto_pulse_kg_query_global")
        for fields, expected_id in ((payload, "working"), ({"board_id": "assigned"}, "canonical")):
            response = await client.post(path, headers=headers, json=fields)
            assert response.status_code == 200, response.text
            result = response.json()
            assert result == json.loads(await tool.fn(**fields))
            assert result["applied_graph_layer"] == fields.get("graph_layer", "canonical")
            assert [(row["board_id"], row["id"]) for row in result["results"]] == [("assigned", expected_id)]
        assert search.call_args_list
        assert all(call.kwargs["board_ids"] == ("assigned",) for call in search.call_args_list)
    finally:
        slot.close()


@pytest.mark.asyncio
async def test_agent_cypher_preserves_projection_and_read_only_bounds(workflows, monkeypatch):
    from core.kg.kg_service import KGService

    client, catalog, registry, headers = workflows
    path = "/api/v1/kg/boards/assigned/query/cypher"
    query = (
        "MATCH (n:Decision) WHERE n.title = $title "
        "RETURN n.id AS node_id, labels(n) AS node_type, n.embedding AS embedding, n.source_confidence AS confidence"
    )
    payload = {"cypher": query, "params": {"title": "cypher evidence"}, "timeout_ms": 21_000, "include_working": True}
    assert (await client.post(path, json=payload)).status_code == 401
    assert (await client.post(path.replace("assigned", "foreign"), headers=headers, json=payload)).status_code == 404
    tool = await catalog.get_tool("okto_pulse_kg_query_cypher")
    over_cap = {**payload, "max_rows": 1001}
    bound = await client.post(path, headers=headers, json=over_cap)
    assert bound.status_code == 422
    assert bound.json()["detail"] == json.loads(await tool.fn(board_id="assigned", **over_cap))["error"]
    refused = await client.post(path, headers=headers, json={"cypher": "CREATE (:Decision {id: 'rejected'})"})
    assert refused.status_code == 400 and refused.json()["type"] == "/errors/unsafe_cypher"

    require_community_routed_graph_composition(registry).initialize_board_route("assigned")
    await registry.graph_schema_manager.ensure_bootstrapped("assigned")
    node_id = "eddf4727-021a-4d0f-b915-caba2e4a8b39"
    registry.graph_store.create_node("assigned", "Decision", node_id, {
        "title": "cypher evidence", "graph_layer": "working", "source_confidence": 0.927364,
        "embedding": registry.require_embedding_provider().encode("cypher evidence"),
    })
    hit = asyncio.Event()
    observed = []

    async def record(_service, board, node_type, identity):
        observed.append((board, node_type, identity))
        hit.set()

    monkeypatch.setattr(KGService, "increment_hit", record)
    response = await client.post(path, headers=headers, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    await asyncio.wait_for(hit.wait(), timeout=5)
    assert observed == [("assigned", "Decision", node_id)]
    native = json.loads(await tool.fn(board_id="assigned", **payload))
    assert isinstance(result.pop("execution_time_ms"), (int, float))
    assert isinstance(native.pop("execution_time_ms"), (int, float))
    assert result == native
    assert result["row_bounds"] == {"effective_limit": 200, "hard_cap": 1000, "truncated": False}
    assert result["columns"] == ["node_id", "node_type", "embedding", "confidence"]
    assert result["sanitization"] == {"stripped_fields": ["columns[2]:embedding"], "stripped_count": 1}
    row, = result["rows"]
    assert row[0] == node_id and row[1] in ("Decision", ["Decision"])
    assert row[2:] == [None, 0.9274]
    filtered = await client.post(path, headers=headers, json={**payload, "include_working": False, "max_rows": 1})
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["row_bounds"]["effective_limit"] == 1
    assert filtered.json()["rows"] == []


@pytest.mark.asyncio
async def test_reflective_rest_matches_native_graph_loop(workflows):
    client, catalog, registry, headers = workflows
    require_community_routed_graph_composition(registry).initialize_board_route("assigned")
    await registry.graph_schema_manager.ensure_bootstrapped("assigned")
    assert registry.graph_store.vector_search(
        "assigned", "Decision", [1.0] + [0.0] * 383, 5, 0.5, graph_layer="canonical",
    ) == []
    path = "/api/v1/kg/boards/assigned/query/reflective"
    payload = {"nl_query": "decision evidence that does not exist", "deadline_ms": 30_000}
    assert (await client.post(path, json=payload)).status_code == 401
    assert (await client.post(path.replace("assigned", "foreign"), headers=headers, json=payload)).status_code == 404
    oversized = await client.post(path, headers=headers, json={"nl_query": "x" * 2001})
    assert oversized.status_code == 422
    assert oversized.json()["detail"]["embedding_invoked"] is False

    rest = await client.post(path, headers=headers, json=payload)
    assert rest.status_code == 200, rest.text
    tool = await catalog.get_tool("okto_pulse_kg_query_reflective")
    native = json.loads(await tool.fn(board_id="assigned", **payload))
    result = rest.json()
    assert result["terminal_reason"] == "rejected"
    assert result["budget"]["deadline_ms"] == 25_000
    for projection in (result, native):
        projection["budget"].pop("elapsed_ms")
        for iteration in projection["iterations"]:
            iteration.pop("elapsed_ms")
            iteration.pop("critic_cache_hit")
    assert result == native
    assert [item["action"] for item in result["iterations"]] == ["retry_with_rewrite", "fallback_semantic", "reject"]

    query = "decision about retention policy"
    registry.graph_store.create_node("assigned", "Decision", "retention", {
        "title": "Retention policy",
        "source_artifact_ref": "spec:retention",
        "graph_layer": "canonical",
        "maturity_status": "canonical_eligible",
        "source_confidence": 1.0,
        "relevance_score": 1.0,
        "embedding": registry.require_embedding_provider().encode(query),
    })
    accepted_payload = {
        "nl_query": query, "limit": 1, "min_confidence": 0.9, "graph_layer": "canonical",
        "max_iterations": 1, "budget_units": 1,
    }
    accepted = await client.post(path, headers=headers, json=accepted_payload)
    assert accepted.status_code == 200, accepted.text
    accepted_result = accepted.json()
    native = json.loads(await tool.fn(board_id="assigned", **accepted_payload))
    assert accepted_result["terminal_reason"] == native["terminal_reason"] == "accepted"
    assert accepted_result["nodes"] == native["nodes"]
    assert [node["node_id"] for node in accepted_result["nodes"]] == ["retention"]


@pytest.mark.asyncio
async def test_cognitive_readiness_rest_matches_native_for_tracked_and_untracked_refs(workflows, monkeypatch):
    from core.mcp import server

    client, _catalog, registry, headers = workflows
    board = "assigned"
    generation = generate_kg_generation_id()
    artifacts = registry.require_rebuild_audit_artifact_store()
    ledger = CognitiveConsolidationItemStore(artifact_store=artifacts)
    CognitivePendingMarker(artifact_store=artifacts).mark_for_generation(
        board_id=board, kg_generation_id=generation, event_ref="test-event",
        source_set=[{"artifact_type": "spec", "id": "tracked", "source_ref": "spec:tracked"}],
    )
    before = ledger.list_items(board, generation)

    async def get_agent_ctx(board_id):
        return SimpleNamespace(agent_id="kg-agent", permissions=None, realm_id="local") if board_id == board else None

    monkeypatch.setattr(server, "_get_agent_ctx", get_agent_ctx)
    native = server.okto_pulse_kg_evaluate_cognitive_readiness
    path = f"/api/v1/kg/boards/{board}/cognitive-readiness/evaluate"
    params = {"source_ref": "spec:tracked", "kg_generation_id": generation}
    assert (await client.get(path, params=params)).status_code == 401
    assert (await client.get(path.replace(board, "foreign"), headers=headers, params=params)).status_code == 404
    assert (await client.get(path, headers=headers)).status_code == 422

    for source_ref in ("spec:tracked", "spec:untracked", "task:untracked", "test:untracked"):
        params = {"source_ref": source_ref, "kg_generation_id": generation}
        response = await client.get(path, headers=headers, params=params)
        assert response.status_code == 200, response.text
        assert response.json() == json.loads(await native.fn(board_id=board, **params))
        verdict = response.json()
        assert verdict["blocking"] is (source_ref == "spec:tracked")
        assert verdict["precedence_explanation"]["tier"] == verdict["tier"]
    latest = await client.get(path, headers=headers, params={"source_ref": "spec:tracked"})
    assert latest.status_code == 200, latest.text
    assert latest.json() == json.loads(await native.fn(board_id=board, source_ref="spec:tracked"))
    unavailable_params = {"source_ref": "spec:tracked", "kg_generation_id": "absent-generation"}
    unavailable = await client.get(path, headers=headers, params=unavailable_params)
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"] == json.loads(await native.fn(board_id=board, **unavailable_params))
    assert unavailable.json()["detail"]["error"] == "readiness_source_unavailable"
    assert ledger.list_items(board, generation) == before


@pytest.mark.asyncio
async def test_cognitive_pending_rest_matches_native_validation_and_persists_one_item(workflows):
    client, catalog, registry, headers = workflows
    generation = generate_kg_generation_id()
    artifacts = registry.require_rebuild_audit_artifact_store()
    ledger = CognitiveConsolidationItemStore(artifact_store=artifacts)
    CognitivePendingMarker(artifact_store=artifacts).mark_for_generation(
        board_id="assigned", kg_generation_id=generation, event_ref="test-event",
        source_set=[{"artifact_type": "spec", "id": item, "source_ref": f"spec:{item}"} for item in ("a", "b")],
    )
    first, second = ledger.list_items("assigned", generation)
    protected = ledger.update_item(
        board_id="assigned", kg_generation_id=generation, item_id=second.item_id,
        new_status="pending", updated_by_agent_id="fixture", reason_code=sorted(R7_HOLD_REASON_CODES)[0],
    )
    assert protected is not None
    path = f"/api/v1/kg/boards/assigned/cognitive-pending/generations/{generation}/items/{first.item_id}"
    request = {"status": "consolidated", "consolidation_session_id": "sess-fixture"}
    assert (await client.patch(path, json=request)).status_code == 401
    assert (await client.patch(path.replace("assigned", "foreign"), headers=headers, json=request)).status_code == 404
    invalid = await client.patch(path, headers=headers, json=request)
    assert invalid.status_code == 422
    tool = await catalog.get_tool("okto_pulse_kg_update_cognitive_pending_item")
    native = json.loads(await tool.fn(board_id="assigned", kg_generation_id=generation, item_id=first.item_id, **request))
    assert invalid.json()["detail"] == native["error"]
    unsafe = await client.patch(path, headers=headers, json={**request, "summary_text": "x" * 2100})
    assert unsafe.status_code == 422 and unsafe.json()["detail"]["code"] == "unsafe_payload"
    hold = await client.patch(path.replace(first.item_id, second.item_id), headers=headers,
                              json={"status": "skipped", "reason": "Attempt to dismiss"})
    assert hold.status_code == 403 and hold.json()["detail"]["code"] == "human_only_reason_code"
    assert ledger.list_items("assigned", generation) == [first, protected]

    request |= {
        "outcome_type": "relation_created",
        "reason": "Saved a verified relation",
        "summary_text": "Verification complete",
        "evidence_refs": ["spec:proof"],
        "generated_candidate_decision_ids": ["candidate-1"],
        "promoted_formal_decision_ids": ["decision-1"],
    }
    updated = await client.patch(path, headers=headers, json=request)
    assert updated.status_code == 200, updated.text
    result = updated.json()
    persisted = {item.item_id: item for item in ledger.list_items("assigned", generation)}
    assert persisted[second.item_id] == protected
    assert persisted[first.item_id].outcome_type == result["item"]["outcome_type"] == "relation_created"
    assert result["item"]["evidence_refs"] == list(persisted[first.item_id].evidence_refs) == ["spec:proof"]
    assert persisted[first.item_id].reason == request["reason"]
    for field in ("generated_candidate_decision_ids", "promoted_formal_decision_ids"):
        assert result["item"][field] == list(getattr(persisted[first.item_id], field)) == request[field]
    assert persisted[first.item_id].updated_by_agent_id == result["item"]["updated_by_agent_id"] == "kg-agent"
    native = json.loads(await tool.fn(board_id="assigned", kg_generation_id=generation, item_id=first.item_id, **request))
    for projection in (result, native):
        projection["item"].pop("updated_at")
    assert result == native
    assert result["counts"]["consolidated"] == result["counts"]["pending"] == 1

@pytest.mark.asyncio
async def test_cognitive_pending_page_rest_matches_native_and_keeps_ledger_read_only(workflows):
    from core.kg.interfaces.rebuild_audit_storage import RebuildAuditKey

    client, catalog, registry, headers = workflows
    board_id = "assigned"
    path = f"/api/v1/kg/boards/{board_id}/cognitive-pending/items"
    tool = await catalog.get_tool("okto_pulse_kg_list_cognitive_pending_items")

    assert (await client.get(path)).status_code == 401
    assert (await client.get(path.replace("assigned", "foreign"), headers=headers)).status_code == 404
    empty = await client.get(path, headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json() == json.loads(await tool.fn(board_id=board_id))
    assert empty.json()["selected_kg_generation_id"] is None
    assert not empty.json()["items"]

    gen = generate_kg_generation_id()
    artifacts = registry.require_rebuild_audit_artifact_store()
    marker = CognitivePendingMarker(artifact_store=artifacts)
    marker.mark_for_generation(
        board_id=board_id, kg_generation_id=gen, event_ref="page-fixture",
        source_set=[
            {"artifact_type": "spec", "id": f"page-{index:03d}", "source_ref": f"spec:page-{index:03d}"}
            for index in range(107)
        ],
    )
    ledger = CognitiveConsolidationItemStore(artifact_store=artifacts)
    first = ledger.list_items(board_id, gen)[0]
    changed = ledger.update_item(
        board_id=board_id, kg_generation_id=gen, item_id=first.item_id,
        new_status="in_progress", updated_by_agent_id="kg-agent",
    )
    assert changed is not None
    before = ledger.list_items(board_id, gen)

    for params, count in (
        ({}, 100),
        ({"kg_generation_id": gen, "limit": 200}, 107),
        ({"status_filter": "pending", "limit": 1, "offset": 105}, 1),
        ({"status": "in_progress", "status_filter": "pending"}, 1),
        ({"offset": 107}, 0),
    ):
        response = await client.get(path, headers=headers, params=params)
        assert response.status_code == 200, (params, response.text)
        page = response.json()
        assert page == json.loads(await tool.fn(board_id=board_id, **params))
        assert page["selected_kg_generation_id"] == gen
        assert len(page["items"]) == page["counts"]["total"] == count

    for params, code, status in (
        ({"status": "invalid"}, "invalid_status", 400),
        ({"limit": 201}, "invalid_limit", 422),
        ({"offset": -1}, "invalid_offset", 422),
        ({"kg_generation_id": "absent-generation"}, "generation_not_found", 404),
    ):
        response = await client.get(path, headers=headers, params=params)
        assert response.status_code == status, response.text
        detail = response.json()["detail"]
        assert detail == json.loads(await tool.fn(board_id=board_id, **params))["error"]
        assert detail["code"] == code

    broken_gen = generate_kg_generation_id()
    broken_key = RebuildAuditKey(namespace="cognitive_pending", board_id=board_id, kg_generation_id=broken_gen)
    broken = {"board_id": board_id, "kg_generation_id": broken_gen, "pending_count": 1}
    artifacts.write_json_atomic(broken_key, broken)
    response = await client.get(path, headers=headers, params={"kg_generation_id": broken_gen})
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail == json.loads(await tool.fn(board_id=board_id, kg_generation_id=broken_gen))["error"]
    assert detail["code"] == "cognitive_pending_unavailable"
    assert artifacts.read_json(broken_key) == broken
    assert ledger.list_items(board_id, gen) == before
