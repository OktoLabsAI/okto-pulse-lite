"""Independent serial oracles for the composed Pulse operations on real Grafx."""

import asyncio
import json
from collections import Counter
from contextlib import contextmanager
from statistics import median
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from pulse_lite.adapters import grafx_graph_store as adapter
from pulse_lite.adapters.grafx_relationship_layout import (
    resolve_relationship_table,
)
from test_grafx_composed_reads import ObservedReader
from test_grafx_graph_store import BOARD_ID, DIMENSION, _attrs, _edge_attrs, real_store  # noqa: F401


@pytest.fixture(scope="module")
def composed_graph(request):
    store, db, _fence, _path = request.getfixturevalue("real_store")
    names = [
        "center",
        "left",
        "right",
        "diamond",
        "tail",
        "revoked",
        "hidden",
        "old",
        "oldhidden",
    ]
    for name in names:
        attrs = _attrs(name, f"composed:{name}", "composed-session")
        if name == "revoked":
            attrs["revocation_reason"] = "source_deleted"
        if name == "old":
            attrs["superseded_by"] = "composed:tail"
        store.create_node(BOARD_ID, "Decision", f"composed:{name}", attrs)
    # Same business ID in two native node tables must remain two identities.
    store.create_node(
        BOARD_ID,
        "Entity",
        "composed:left",
        _attrs("entity", "composed:entity", "composed-session"),
    )
    with db.begin("write") as tx:
        table = resolve_relationship_table("supersedes", "Decision", "Decision")
        for source, target in [
            ("center", "left"),
            ("center", "left"),
            ("center", "right"),
            ("center", "center"),
            ("center", "revoked"),
            ("center", "old"),
            ("left", "diamond"),
            ("right", "diamond"),
            ("diamond", "center"),
            ("diamond", "tail"),
            ("revoked", "hidden"),
            ("old", "oldhidden"),
        ]:
            tx.execute(
                f"MATCH(a:Decision {{id:$a}}),(b:Decision {{id:$b}}) CREATE(a)-[:{table}]->(b)",
                {"a": f"composed:{source}", "b": f"composed:{target}"},
            )
        table = resolve_relationship_table("belongs_to", "Decision", "Entity")
        tx.execute(
            f"MATCH(a:Decision {{id:'composed:center'}}),(b:Entity {{id:'composed:left'}}) "
            f"CREATE(a)-[:{table}]->(b)"
        )
    return store, db


def serial_adjacent(store, reader, node, *, rel_types=None, direction="both"):
    """Previous branch-per-execute algorithm; never calls the new helper."""
    projection = (
        "neighbor.id, neighbor.title, neighbor.source_artifact_ref, "
        "neighbor.source_confidence, neighbor.graph_layer, "
        "neighbor.superseded_by, neighbor.revocation_reason, neighbor.kind_of"
    )
    answer = []
    for entry in store._incident_entries(node.node_type):
        if rel_types is not None and entry.logical_type not in rel_types:
            continue
        if entry.from_type == node.node_type and direction != "incoming":
            result = reader.execute(
                f"MATCH(center:{entry.from_type})-[r:{entry.physical_table}]->"
                f"(neighbor:{entry.to_type}) WHERE center.id=$node_id RETURN {projection}",
                {"node_id": node.node_id},
            )
            answer.extend(
                (adapter._node_view(row, node_type=entry.to_type), entry.logical_type)
                for row in adapter._rows(result)
            )
        if entry.to_type == node.node_type and direction != "outgoing":
            result = reader.execute(
                f"MATCH(neighbor:{entry.from_type})-[r:{entry.physical_table}]->"
                f"(center:{entry.to_type}) WHERE center.id=$node_id RETURN {projection}",
                {"node_id": node.node_id},
            )
            answer.extend(
                (adapter._node_view(row, node_type=entry.from_type), entry.logical_type)
                for row in adapter._rows(result)
            )
    return answer


@pytest.mark.parametrize("direction", ["outgoing", "incoming", "both"])
@pytest.mark.parametrize("rel_types", [None, frozenset({"supersedes"}), frozenset()])
def test_exact_serial_adjacency_equivalence_and_bounded_calls(
    composed_graph, direction, rel_types, record_property
):
    store, db = composed_graph
    node = adapter._node_view(
        ["composed:center", "center", None, 0.9, "canonical", None, "", "semantic"],
        node_type="Decision",
    )
    with db.begin("read") as tx:
        serial, composed = ObservedReader(tx), ObservedReader(tx)
        expected = serial_adjacent(
            store, serial, node, direction=direction, rel_types=rel_types
        )
        actual = store._adjacent(
            composed, node, direction=direction, rel_types=rel_types
        )
        assert actual == expected
        assert len(composed.calls) == (len(serial.calls) + 15) // 16
        record_property("serial_queries", len(serial.calls))
        record_property("composed_queries", len(composed.calls))
        if direction == "both" and rel_types is None:
            counts = Counter((n.node_type, n.node_id, kind) for n, kind in actual)
            assert counts[("Decision", "composed:left", "supersedes")] == 2
            assert counts[("Entity", "composed:left", "belongs_to")] == 1
            assert counts[("Decision", "composed:center", "supersedes")] == 2


def serial_chain(reader, node_id, max_depth):
    table = resolve_relationship_table("supersedes", "Decision", "Decision")
    answer, frontier, seen = [], [node_id], {node_id}
    for _depth in range(max_depth):
        following = []
        for current in frontier:
            rows = adapter._rows(
                reader.execute(
                    f"MATCH(current:Decision)-[r:{table}]->(next:Decision) "
                    f"WHERE current.id=$current_id AND {adapter.tpl.active_read_filter_clause('current')} "
                    f"AND {adapter.tpl.active_read_filter_clause('next')} "
                    "RETURN next.id,next.title,next.created_at,next.superseded_by,next.superseded_at",
                    {"current_id": current},
                )
            )
            for row in rows:
                if type(row[0]) is str and row[0] not in seen:
                    seen.add(row[0])
                    following.append(row[0])
                    answer.append(row)
        if not following:
            break
        frontier = following
    return answer


@pytest.mark.parametrize("depth", [0, 1, 2, 3, 4, 100])
def test_supersedence_exact_bfs_order_depth_dedup_and_active_filter(
    composed_graph, monkeypatch, depth
):
    store, db = composed_graph
    with db.begin("read") as tx:
        serial, composed = ObservedReader(tx), ObservedReader(tx)
        expected = serial_chain(serial, "composed:center", depth)
        monkeypatch.setattr(
            store, "_read", lambda _board, *, operation, callback: callback(composed)
        )
        actual = store.traverse_supersedence(
            BOARD_ID, "composed:center", max_depth=depth
        )
        assert actual == expected
        ids = [row[0] for row in actual]
        assert len(ids) == len(set(ids))
        assert not set(ids).intersection(
            {f"composed:{x}" for x in ["center", "revoked", "hidden"]}
        )
        # History deliberately keeps superseded decisions; active-read excludes
        # permanent tombstones, not superseded_by (Core cypher_templates.py).
        if depth:
            assert "composed:old" in ids
        if depth >= 2:
            assert "composed:oldhidden" in ids
        assert len(composed.calls) == min(depth, 4)
        if depth >= 2:
            assert len(composed.calls) < len(serial.calls)
        if depth >= 3:
            assert set(ids) == {
                f"composed:{x}"
                for x in ["left", "right", "old", "diamond", "oldhidden", "tail"]
            }


def test_warm_adjacency_cost_observation(composed_graph, record_property):
    """Record a small fixture observation, not a performance acceptance gate."""
    store, db = composed_graph
    node = adapter._node_view(
        ["composed:center", "center", None, 0.9, "canonical", None, "", "semantic"],
        node_type="Decision",
    )
    serial_ms, composed_ms = [], []
    with db.begin("read") as tx:
        expected = serial_adjacent(store, tx, node)
        assert store._adjacent(tx, node) == expected
        for iteration in range(6):
            cases = [
                (serial_adjacent, serial_ms),
                (lambda s, r, n: s._adjacent(r, n), composed_ms),
            ]
            for operation, timings in cases if iteration % 2 else reversed(cases):
                started = perf_counter()
                assert operation(store, tx, node) == expected
                timings.append((perf_counter() - started) * 1000)
    record_property("serial_warm_median_ms", round(median(serial_ms), 3))
    record_property("composed_warm_median_ms", round(median(composed_ms), 3))


@pytest.fixture
def graph_rest_client(composed_graph, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pulse_lite.adapters.routed_board_graph_facades import (
        CommunityRoutedSemanticGraphStore,
    )
    from pulse_lite.api import kg_routes
    from core.application.use_cases.base import ActorContext
    from core.kg import kg_service

    store, _db = composed_graph
    events = []

    @contextmanager
    def window(board):
        assert board == BOARD_ID
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    facade = CommunityRoutedSemanticGraphStore(
        None, grafx=None, operation_window=window
    )
    facade._provider = lambda _board: store
    monkeypatch.setattr(kg_service, "_get_graph_store", lambda: facade)
    monkeypatch.setattr(kg_routes, "get_kg_service", kg_service.KGService)
    admitted = AsyncMock()
    monkeypatch.setattr(kg_routes, "_require_kg_operation", admitted)
    app = FastAPI()
    app.include_router(kg_routes.router, prefix="/api/v1")
    app.dependency_overrides[kg_routes.require_kg_board_actor] = lambda: ActorContext(
        "test-user", "rest"
    )
    app.dependency_overrides[kg_routes.require_kg_actor] = app.dependency_overrides[
        kg_routes.require_kg_board_actor
    ]
    app.dependency_overrides[kg_routes.get_unit_of_work] = lambda: object()
    with TestClient(app) as client:
        yield client, store, events, admitted


@pytest.fixture
def native_kg_query(monkeypatch):
    from fastmcp import Client, FastMCP
    from core.kg import kg_service
    from core.mcp import kg_query_tools

    agent = SimpleNamespace(id="test-user", permissions=["*"])
    monkeypatch.setattr(kg_query_tools, "_get_user_boards", AsyncMock(return_value=(agent, [BOARD_ID])))
    monkeypatch.setattr(kg_query_tools, "get_kg_service", kg_service.KGService)
    host = FastMCP("Native Knowledge query reference")
    kg_query_tools.register_kg_query_tools(
        host, get_agent=None, get_uow=None, get_board_agent=AsyncMock(return_value=agent),
    )

    async def call(tool, **params):
        async with Client(host) as mcp:
            result = await mcp.call_tool(f"okto_pulse_kg_{tool}", {"board_id": BOARD_ID, **params})
            return json.loads(result.content[0].text)

    return call


def test_rest_supersedence_uses_real_core_routed_store_and_native_engine(
    graph_rest_client, native_kg_query,
):
    """Transport + service + adapter; ACL denial is covered by its separate suite."""
    client, _store, events, admitted = graph_rest_client
    response = client.get(f"/api/v1/kg/boards/{BOARD_ID}/supersedence/composed:right")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert [row["id"] for row in payload["chain"]] == [
        "composed:diamond",
        "composed:center",
        "composed:left",
    ]
    assert payload["depth"] == 3 and payload["current_active"] == "composed:right"
    assert all(
        row["created_at"].startswith("2026-08-28T00:00:00") for row in payload["chain"]
    )
    assert payload == asyncio.run(native_kg_query("get_supersedence_chain", decision_id="composed:right"))
    assert events and events == ["enter", "exit"] * (len(events) // 2)
    admitted.assert_awaited_once()
    assert admitted.call_args.kwargs["operation"] == "kg.query.supersedence_chain"


def test_rest_supersedence_preserves_native_learning_type(
    graph_rest_client, native_kg_query,
):
    client, store, events, _admitted = graph_rest_client
    # The root ID exists in both graph tables. Both paths have different histories.
    root, predecessor = "composed:right", "composed:learning-v1"
    for node_id in (root, predecessor):
        attrs = _attrs(node_id, f"spec:{node_id}", "learning-supersedence")
        store.create_node(BOARD_ID, "Learning", node_id, attrs)
    store.create_edge(
        BOARD_ID, "supersedes", root, predecessor, _edge_attrs("learning-supersedence", "revised"),
        from_type="Learning", to_type="Learning",
    )
    url = f"/api/v1/kg/boards/{BOARD_ID}/supersedence/{root}"
    response = client.get(url, params={"node_type": "Learning"})
    assert response.status_code == 200, response.text
    assert response.json() == asyncio.run(native_kg_query(
        "get_supersedence_chain", decision_id=root, node_type="Learning",
    ))
    assert [row["id"] for row in response.json()["chain"]] == [predecessor]
    assert response.json()["depth"] == 1 and response.json()["current_active"] == root

    before = list(events)
    response = client.get(url, params={"node_type": "InvalidNodeType"})
    assert response.status_code == 400
    assert response.json()["type"] == "/errors/invalid_node_type"
    assert events == before


@pytest.fixture(scope="module")
def similar_query_vector(composed_graph):
    store, _db = composed_graph
    embedding = [1.0, *([0.0] * (DIMENSION - 1))]
    for layer in ("canonical", "working"):
        ref = f"spec:similar-{layer}"
        attrs = _attrs(f"{layer} decision", ref, "similar-rest", embedding=embedding)
        attrs["graph_layer"] = layer
        store.create_node(BOARD_ID, "Decision", f"similar:{layer}", attrs)
    return embedding


@pytest.mark.parametrize(("topic", "top_k"), [("API design", 2), ("API design", 51), ("", 2)])
def test_rest_similar_decisions_keep_canonical_ranking(
    graph_rest_client, native_kg_query, similar_query_vector, monkeypatch, topic, top_k,
):
    from core.kg.interfaces import registry

    client, store, events, admitted = graph_rest_client
    provider = SimpleNamespace(encode=lambda _topic: similar_query_vector)
    monkeypatch.setattr(
        registry, "get_kg_registry",
        lambda: SimpleNamespace(require_embedding_provider=lambda: provider),
    )
    vector_search = Mock(wraps=store.vector_search)
    monkeypatch.setattr(store, "vector_search", vector_search)
    url = f"/api/v1/kg/boards/{BOARD_ID}/similar"
    lookup = {"topic": topic, "top_k": top_k, "min_similarity": 0.9}
    response = client.get(url, params=lookup)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    decision, = payload["results"]
    assert decision["id"] == "similar:canonical"
    assert decision["title"] == "canonical decision"
    assert decision["source_artifact_ref"] == "spec:similar-canonical"
    assert decision["similarity"] == pytest.approx(1.0)
    assert decision["combined_score"] == pytest.approx(0.75)
    expected = asyncio.run(native_kg_query("find_similar_decisions", **lookup))
    assert payload == {"results": expected["decisions"], "total": expected["count"]}
    assert [call.args[3] for call in vector_search.call_args_list] == [2 * top_k, 2 * top_k]
    assert events and events == ["enter", "exit"] * (len(events) // 2)
    admitted.assert_awaited_once()
    assert admitted.call_args.kwargs["operation"] == "kg.query.similar_decisions"
    assert client.get(url).status_code == 400


@pytest.fixture(scope="module")
def retained_knowledge(composed_graph):
    store, _db = composed_graph
    nodes = (
        ("Decision", "decision", "Retention policy", 0.9),
        ("Decision", "draft-decision", "Retention review", 0.6),
        ("Alternative", "alternative", "Retain raw files", 0.9),
        ("Alternative", "other-alternative", "Retain only hashes", 0.6),
        ("Constraint", "constraint", "Delete expired records", 0.9),
        ("Bug", "bug", "Retention incident", 0.9),
        ("Learning", "learning", "Recheck expiration after restart", 0.9),
        ("Learning", "other-learning", "Review time zone handling", 0.6),
    )
    for node_type, node_id, title, confidence in nodes:
        attrs = _attrs(title, f"spec:retention/{node_id}", "retained-knowledge")
        attrs["source_confidence"] = confidence
        store.create_node(BOARD_ID, node_type, f"retained:{node_id}", attrs)
    edges = (
        ("relates_to", "Decision", "decision", "Alternative", "alternative"),
        ("relates_to", "Decision", "decision", "Alternative", "other-alternative"),
        ("violates", "Bug", "bug", "Constraint", "constraint"),
        ("validates", "Learning", "learning", "Bug", "bug"),
        ("validates", "Learning", "other-learning", "Bug", "bug"),
    )
    for edge, source_type, source, target_type, target in edges:
        attrs = _edge_attrs("retained-knowledge", f"retention/{edge}")
        if edge == "violates":
            attrs.update(
                rule_id="violates/bug_origin_proxy_tr/retention-origin@v2.1",
                created_by="worker_layer1",
                fallback_reason="inferred_origin_proxy:card:retention-origin",
            )
        store.create_edge(
            BOARD_ID, edge, f"retained:{source}", f"retained:{target}",
            attrs, from_type=source_type, to_type=target_type,
        )


@pytest.fixture
def knowledge_query_client(retained_knowledge, graph_rest_client, monkeypatch):
    from core.kg.interfaces import registry
    from core.kg.providers.testing.memory import InMemoryCacheBackend

    cache = InMemoryCacheBackend()
    monkeypatch.setattr(
        registry, "get_kg_registry",
        lambda: SimpleNamespace(require_cache_backend=lambda: cache),
    )
    return graph_rest_client


def test_rest_preserves_native_knowledge_query_payloads(knowledge_query_client, native_kg_query):
    client, _store, events, admitted = knowledge_query_client
    cases = (
        ("decisions/history", {"topic": "Retention", "use_semantic": False}, {},
         "get_decision_history", "kg.query.decision_history"),
        ("constraints/retained:constraint/context", {}, {"constraint_id": "retained:constraint"},
         "explain_constraint", "kg.query.constraint_explain"),
        ("decisions/retained:decision/alternatives", {}, {"decision_id": "retained:decision"},
         "list_alternatives", "kg.query.alternatives"),
        ("bug-learnings", {"area": "Retention"}, {},
         "get_learning_from_bugs", "kg.query.learning_from_bugs"),
    )

    async def native_payloads():
        return [
            await native_kg_query(name, **params, **path_args)
            for _route, params, path_args, name, _operation in cases
        ]

    responses = {}
    for (route, params, _path_args, _name, operation), expected in zip(
        cases, asyncio.run(native_payloads()), strict=True,
    ):
        result = client.get(f"/api/v1/kg/boards/{BOARD_ID}/{route}", params=params)
        assert result.status_code == 200, result.text
        assert "error" not in expected, expected
        responses[operation] = result.json()
        assert result.json() == expected

    decisions = responses["kg.query.decision_history"]["decisions"]
    assert {row["id"] for row in decisions} == {"retained:decision", "retained:draft-decision"}
    constraint = responses["kg.query.constraint_explain"]["constraint"]
    assert constraint["source_artifact_ref"] == "spec:retention/constraint"
    assert constraint["origins"] == []
    violation, = constraint["violations"]
    assert violation["id"] == "retained:bug"
    assert violation["assertion_basis"] == "origin_proxy"
    assert violation["causal_conclusion"] == "not_established"
    assert violation["origin_card_ref"] == "card:retention-origin"
    alternatives = responses["kg.query.alternatives"]["alternatives"]
    assert alternatives[0]["id"] == "retained:alternative"
    assert alternatives[0]["justification"] == "justification"
    learnings = responses["kg.query.learning_from_bugs"]["learnings"]
    assert learnings[0]["learning_id"] == "retained:learning"
    assert learnings[0]["bug_id"] == "retained:bug"
    assert events and events == ["enter", "exit"] * (len(events) // 2)
    assert [call.kwargs["operation"] for call in admitted.await_args_list] == [
        case[-1] for case in cases
    ]
    assert all(call.kwargs["require_board_read"] for call in admitted.await_args_list)

    missing = client.get(f"/api/v1/kg/boards/{BOARD_ID}/constraints/missing/context")
    assert missing.status_code == 404
    assert missing.json()["type"] == "/errors/not_found"


@pytest.mark.parametrize(
    ("route", "params", "filter_params"),
    [
        ("decisions/history", {"topic": "Retention", "use_semantic": False}, {"min_confidence": 0.8}),
        ("decisions/retained:decision/alternatives", {}, {"max_rows": 1}),
        ("bug-learnings", {"area": "Retention"}, {"min_confidence": 0.8, "max_rows": 1}),
    ],
)
def test_rest_knowledge_query_cache_keeps_requested_filters(
    knowledge_query_client, route, params, filter_params,
):
    client, _store, events, _admitted = knowledge_query_client
    url = f"/api/v1/kg/boards/{BOARD_ID}/{route}"
    all_results = client.get(url, params=params)
    assert all_results.status_code == 200, all_results.text
    assert all_results.json()["count"] == 2
    limited = client.get(url, params={**params, **filter_params})
    assert limited.status_code == 200, limited.text
    assert limited.json()["count"] == 1
    graph_call_count = len(events)
    assert client.get(url, params=params).json() == all_results.json()
    assert client.get(url, params={**params, **filter_params}).json() == limited.json()
    assert len(events) == graph_call_count

def test_rest_contradictions_matches_native_with_warm_limits(knowledge_query_client, monkeypatch):
    from fastmcp import Client, FastMCP
    from core.kg import kg_service
    from core.mcp import kg_query_tools

    client, store, _events, admitted = knowledge_query_client
    agent = SimpleNamespace(id="test-user", permissions=["*"])
    monkeypatch.setattr(kg_query_tools, "_get_user_boards", AsyncMock(return_value=(agent, [BOARD_ID])))
    monkeypatch.setattr(kg_query_tools, "get_kg_service", kg_service.KGService)
    host = FastMCP("Native contradictions")
    kg_query_tools.register_kg_query_tools(
        host, get_agent=None, get_uow=None, get_board_agent=AsyncMock(return_value=agent),
    )
    for a, b in (("decision", "draft-decision"), ("draft-decision", "decision")):
        store.create_edge(
            BOARD_ID, "contradicts", f"retained:{a}", f"retained:{b}",
            _edge_attrs("retained-knowledge", f"retention/contradicts/{a}"),
            from_type="Decision", to_type="Decision",
        )

    cases = (
        ({}, {}, 2),
        ({"limit": 1}, {"max_rows": 1}, 1),
        ({"max_rows": 1}, {"max_rows": 1}, 1),
        ({"max_rows": 201}, {"max_rows": 201}, 2),
        ({"max_rows": 0}, {"max_rows": 0}, 2),
        ({"node_id": "missing"}, {"node_id": "missing"}, 0),
        ({"node_id": "retained:decision"}, {"node_id": "retained:decision"}, 2),
        ({}, {}, 2),
    )

    async def native_payloads():
        async with Client(host) as mcp:
            return [
                json.loads((await mcp.call_tool(
                    "okto_pulse_kg_find_contradictions", {"board_id": BOARD_ID, **params},
                )).content[0].text)
                for _, params, _ in cases
            ]

    url = f"/api/v1/kg/boards/{BOARD_ID}/contradictions"
    for (params, _, count), native in zip(cases, asyncio.run(native_payloads()), strict=True):
        response = client.get(url, params=params)
        assert response.status_code == 200, response.text
        assert response.json() == {"contradictions": native["pairs"], "total": native["count"]}
        assert native["count"] == count
    assert client.get(url, params={"limit": 201}).status_code == 422
    assert admitted.await_count == len(cases)
    assert all(call.kwargs["operation"] == "kg.query.contradictions" for call in admitted.await_args_list)


def test_rest_kg_schema_matches_public_native_global_and_board(graph_rest_client, monkeypatch):
    from fastmcp import Client, FastMCP
    from pulse_lite.api import kg_routes
    from core.kg.interfaces import registry
    from core.mcp import kg_power_tools

    client, store, _events, admitted = graph_rest_client
    board_access = AsyncMock()
    monkeypatch.setattr(kg_routes, "_ensure_board_access", board_access)
    calls = []

    def get_registry():
        calls.append("board")
        return SimpleNamespace(graph_store=store)

    monkeypatch.setattr(registry, "get_kg_registry", get_registry)
    agent = SimpleNamespace(id="test-user", permissions=["*"])
    host = FastMCP("Native schema")
    kg_power_tools.register_kg_power_tools(
        host, get_agent=AsyncMock(return_value=agent),
        get_global_agent=AsyncMock(return_value=agent), get_board_agent=AsyncMock(return_value=agent),
    )

    async def native_payloads():
        async with Client(host) as mcp:
            return [
                json.loads((await mcp.call_tool("okto_pulse_kg_schema_info", params)).content[0].text)
                for params in ({}, {"board_id": BOARD_ID})
            ]

    expected = asyncio.run(native_payloads())
    assert calls == ["board"]
    url = "/api/v1/kg/schema"
    for params, native in zip(({}, {"board_id": BOARD_ID}), expected, strict=True):
        result = client.get(url, params=params)
        assert result.status_code == 200, result.text
        assert result.json() == native
        assert set(native) == {
            "schema_version", "stable_node_types", "stable_rel_types", "vector_indexes",
            "label_properties", "query_contract",
        }
    assert calls == ["board", "board"]
    board_access.assert_awaited_once()
    assert admitted.await_count == 2
    assert client.get(url, params={"include_internal": "true"}).status_code == 400
    assert calls == ["board", "board"]
