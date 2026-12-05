import asyncio
from types import SimpleNamespace

from fastmcp import Client
import pytest
from sqlalchemy import select, update

from core.application.use_cases.base import ActorContext
from core.domain.delivery_inventory import delivery_digest
from core.domain.realm import RealmScope
from core.kg.interfaces.graph_errors import GraphCapabilityUnavailable
from core.kg.interfaces.registry import get_kg_registry
from core.ports.coordination import register_coordination_providers
from core.ports.relational_application import register_relational_application_adapter
from core.services.discovery_executor import _exec_similar_decisions
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.coordination import build_root_bound_community_write_lock_port, register_community_coordination_providers
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.grafx_cypher_executor import CommunityGrafxCypherExecutor
from pulse_lite.adapters.grafx_query_execution import CommunityGraphQueryExecution
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_lite_knowledge import CommunityLiteKnowledgeStore
from pulse_lite.adapters.sqlalchemy_models import (
    Agent, AgentBoard, ArchitectureDesign, Board, KGCurationProposal, LiteMutationReceiptRow, SpecKnowledgeBase,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_knowledge
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from test_grafx_graph_store import BOARD_ID, _attrs, real_store  # noqa: F401
from test_grafx_global_discovery_providers import _DatabaseSlot, _runtime, _seed, _vector
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_missing_graph_query_port_keeps_typed_lite_error(monkeypatch):
    def missing_query_execution():
        raise GraphCapabilityUnavailable("No graph query execution port.")

    monkeypatch.setattr(lite_mcp_knowledge, "resolve_graph_query_execution", missing_query_execution)
    with pytest.raises(LiteToolError) as caught:
        await lite_mcp_knowledge._run_board_query(
            SimpleNamespace(settings={}), None, task_name="lite.knowledge.test",
        )
    assert (caught.value.code, caught.value.reason) == ("STORE_INCOMPATIBLE", "knowledge_query_unavailable")


@pytest.mark.asyncio
async def test_knowledge_search_and_proposals_use_native_sources(tmp_path, monkeypatch, real_store):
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
    graph_store.create_node(BOARD_ID, "Decision", "hidden-code-source", {
        **_attrs("Protected source", "spec:spec", "search", content="Code traceability evidence.", kind_of="code_evidence"),
        "revocation_reason": None,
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
                _draft_spec(
                    scoped, "spec",
                    screen_mockups=[{"id": "screen", "title": "Overview", "html_content": "<main>Reconcile the ledger</main>"}],
                    decisions=[{"id": "recorded-decision", "title": "Check state", "rationale": "Use the durable record."}],
                ),
                _draft_spec(scoped, "other"),
                _draft_spec(ActorContext("elsewhere", "rest", board_id="foreign"), "foreign-spec"),
                KGCurationProposal(
                    proposal_id="maintenance-record", board_id=BOARD_ID, operation="dedup_entities",
                    plan={"old": True}, proposal_hash="a" * 64, created_by="original", status="pending",
                ),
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
            async def call(name, arguments, *, error=None):
                reply = await client.call_tool_mcp(name, arguments)
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            async def search(arguments, *, error=None):
                return await call("pulse_knowledge_search", arguments, error=error)

            async def cypher(arguments, *, error=None):
                return await call("pulse_knowledge_cypher", arguments, error=error)

            async def propose(arguments, *, error=None):
                return await call("pulse_knowledge_propose", arguments, error=error)

            def proposal_receipt_key(request_id):
                return (BOARD_ID, scoped.actor_kind, scoped.actor_id, "pulse_knowledge_propose", request_id)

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
            assert {(row["board_id"], row["source_ref"]["id"]) for row in grouped["hits"]} == {
                (BOARD_ID, "knowledge-visible"), ("restricted", "knowledge-visible"),
            }
            native = await search({"scope": {"type": "board", "id": BOARD_ID}, "query": "Delivery rule"})
            assert [row["source_ref"]["id"] for row in native["hits"]] == ["knowledge-visible"]
            assert "after checking the durable state" in native["hits"][0]["excerpt"]
            assert native["hits"][0]["revision"].startswith("sha256:")
            query = {
                "board_id": BOARD_ID,
                "cypher": "MATCH (d:Decision) WHERE d.id IN $ids RETURN d.id AS id, d.title AS title",
                "params": {"ids": ["knowledge-visible", "knowledge-working"]},
            }
            queried = await cypher(query)
            assert queried == {
                "board_id": BOARD_ID, "graph_layer": "canonical", "columns": ["id", "title"],
                "rows": [["knowledge-visible", "Delivery rule"]], "max_rows": 25,
                "truncated": False, "sanitized_fields": 0,
            }
            page = await cypher({
                "board_id": BOARD_ID, "cypher": "MATCH (d:Decision) RETURN d.id ORDER BY d.id", "max_rows": 1,
            })
            assert len(page["rows"]) == 1 and page["truncated"]
            await cypher({"cypher": query["cypher"]}, error="VALIDATION_ERROR")
            await cypher({**query, "board_id": "foreign"}, error="NOT_FOUND")
            unsafe = await cypher({
                "board_id": BOARD_ID, "cypher": "MATCH (d:Decision) SET d.title = 'changed' RETURN d.id",
            }, error="VALIDATION_ERROR")
            assert unsafe["reason"] == "unsafe_cypher"
            assert await cypher(query) == queried
            with monkeypatch.context() as stub:
                stub.setattr(configured_registry, "embedding_provider", SimpleNamespace(
                    embedding_metadata=lambda: {"is_stub": True},
                ))
                topic = await _exec_similar_decisions(BOARD_ID, {"topic": "DURABLE state"})
                assert [row["id"] for row in topic["rows"]] == ["knowledge-visible"]
                assert "durable state" in topic["rows"][0]["summary"]
                text = await search({"query": "KNOWLEDGE-visible"})
                assert {row["board_id"] for row in text["hits"]} == {BOARD_ID, "restricted"}
                assert {row["source_ref"]["id"] for row in text["hits"]} == {"knowledge-visible"}
                assert (await search({"query": "nonexistentterm"}))["hits"] == []
            await search({"board_id": "foreign", "query": "Delivery"}, error="NOT_FOUND")
            await search({**request, "query": " "}, error="VALIDATION_ERROR")
            await search({**request, "query": "v" * 2001}, error="VALIDATION_ERROR")
            await search({**request, "cursor": "bad"}, error="VALIDATION_ERROR")
            await search({**request, "scope": {"type": "spec", "id": "missing"}}, error="NOT_FOUND")

            document = second["hits"][0]
            draft = {
                "board_id": BOARD_ID, "scope_ref": request["scope"], "request_id": "proposal-1",
                "proposal": {"title": "Retry after recovery", "body": "Update the recovery guidance.", "supersedes": ["document-2"]},
                "source_refs": [
                    {**document["source_ref"], "scope_ref": document["scope_ref"], "revision": document["revision"]},
                    {**grouped["hits"][0]["source_ref"], "revision": grouped["hits"][0]["revision"]},
                    request["scope"],
                    {"type": "decision", "id": "recorded-decision"},
                ],
            }
            created, replay = await asyncio.gather(propose(draft), propose(draft))
            assert created == replay
            proposal = created["proposal"]
            assert proposal["created_by"] == scoped.actor_id and proposal["status"] == "pending" and created["revision"] == 1
            assert proposal["source_refs"][0]["revision"] == document["revision"]
            assert proposal["source_refs"][1]["revision"] == native["hits"][0]["revision"]
            assert proposal["source_refs"][1]["digest_revision"] == grouped["hits"][0]["revision"]
            assert proposal["source_refs"][2]["revision"] >= 1
            assert proposal["source_refs"][3]["scope_ref"] == request["scope"]
            assert proposal["source_refs"][3]["revision"].startswith("sha256:")
            reading = {"board_id": BOARD_ID, "target_type": "knowledge_proposal", "target_id": proposal["id"]}
            assert (await call("pulse_read", reading))["result"] == proposal
            await call("pulse_read", {**reading, "target_id": "maintenance-record"}, error="NOT_FOUND")
            await propose({**draft, "proposal": {"title": "Different", "body": "Same request ID."}}, error="CONFLICT")
            await propose({**draft, "source_refs": [], "request_id": "missing-sources"}, error="VALIDATION_ERROR")
            await propose({
                **draft, "request_id": "foreign-source", "source_refs": [{"type": "spec", "id": "foreign-spec"}],
            }, error="NOT_FOUND")
            await propose({
                **draft, "request_id": "working-source", "source_refs": [{"type": "kg_node", "id": "knowledge-working"}],
            }, error="NOT_FOUND")
            invalid_replacement = await propose({
                **draft, "request_id": "uncited", "source_refs": [request["scope"]],
            }, error="VALIDATION_ERROR")
            assert invalid_replacement["reason"] == "knowledge_replacement_uncited"
            assert await search(request) == first
            async with factory() as session:
                rows = list((await session.scalars(select(KGCurationProposal))).all())
                assert len(rows) == 2
                receipt = await session.get(LiteMutationReceiptRow, proposal_receipt_key(draft["request_id"]))
                assert receipt.response == created and receipt.request_digest == delivery_digest(draft)
                historical = next(row for row in rows if row.proposal_id == "maintenance-record")
                assert historical.plan == {"old": True} and historical.created_by == "original"
                legacy_grant = (await session.scalars(select(AgentBoard).where(AgentBoard.board_id == "restricted"))).one()
                assert legacy_grant.permission_overrides == {"kg": {"query": {"global": False}}}

            current_actor = ActorContext("agent", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                         permissions=["board.read", "spec.entity.read"])
            await cypher(query, error="POLICY_BLOCKED")
            await search(request, error="POLICY_BLOCKED")
            await propose(draft, error="POLICY_BLOCKED")
            await call("pulse_read", reading, error="POLICY_BLOCKED")
            current_actor = ActorContext("agent", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                         permissions=["board.read", "spec.entity.read", "kg.session.propose"])
            limited_draft = {
                **draft, "proposal": {"title": "Narrow source", "body": "Follow the current rule."},
                "source_refs": [native["hits"][0]["source_ref"]], "request_id": "normal-readable-source",
            }
            competing_draft = {**limited_draft, "proposal": {**limited_draft["proposal"], "body": "Use competing guidance."}}
            drafts = (limited_draft, competing_draft)
            replies = await asyncio.gather(*(client.call_tool_mcp("pulse_knowledge_propose", item) for item in drafts))
            winner, = (index for index, reply in enumerate(replies) if not reply.isError)
            accepted = replies[winner].structuredContent
            assert accepted["status"] == "pending"
            rejected = replies[1 - winner].structuredContent["error"]
            assert (rejected["code"], rejected["retryable"], rejected["details"]["reason"]) == (
                "CONFLICT", False, "request_id_reused",
            )
            assert await propose(drafts[winner]) == accepted
            async with factory() as session:
                receipt = await session.get(LiteMutationReceiptRow, proposal_receipt_key(limited_draft["request_id"]))
                assert receipt.response == accepted and receipt.request_digest == delivery_digest(drafts[winner])
                persisted = await session.scalar(select(KGCurationProposal).where(
                    KGCurationProposal.proposal_id == accepted["proposal"]["id"],
                ))
                assert persisted.plan["body"] == drafts[winner]["proposal"]["body"]
            await propose({
                **limited_draft, "request_id": "protected",
                "source_refs": [{"type": "kg_node", "id": "hidden-code-source"}],
            }, error="NOT_FOUND")
            current_actor = ActorContext("reviewer", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                         permissions=["board.read", "spec.entity.read", "kg.session.propose"])
            await call("pulse_read", reading, error="POLICY_BLOCKED")
            current_actor = ActorContext("reviewer", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                         permissions=["*"])
            assert (await call("pulse_read", reading))["result"] == proposal
            current_actor = scoped
            async with factory.begin() as session:
                await session.execute(update(SpecKnowledgeBase).where(SpecKnowledgeBase.id == "document-2").values(
                    content="Delivery now requires a recovery check.",
                ))
            stale = await search({**request, "cursor": first["next_cursor"]}, error="CONFLICT")
            assert stale["reason"] == "knowledge_cursor_stale"
            stale = await client.call_tool_mcp("pulse_knowledge_propose", {**draft, "request_id": "stale"})
            assert stale.isError
            stale_error = stale.structuredContent["error"]
            assert (stale_error["code"], stale_error["retryable"], stale_error["details"]["reason"]) == (
                "CONFLICT", True, "knowledge_source_changed",
            )
            assert await propose(draft) == created
            await runtime.engine.dispose()
            assert (await call("pulse_read", reading))["result"] == proposal

            store_propose = CommunityLiteKnowledgeStore.propose

            def invalid_projection(store, **values):
                return {**store_propose(store, **values), "title": None}

            rollback = {
                **draft, "request_id": "rollback",
                "proposal": {"title": "Rollback", "body": "Only a valid projection may commit."},
                "source_refs": [request["scope"]],
            }
            with monkeypatch.context() as patch:
                patch.setattr(CommunityLiteKnowledgeStore, "propose", invalid_projection)
                invalid = await client.call_tool_mcp("pulse_knowledge_propose", rollback)
                assert invalid.isError
            async with factory() as session:
                assert len(list((await session.scalars(select(KGCurationProposal))).all())) == 3
                for failed_request in ("stale", "rollback"):
                    assert await session.get(LiteMutationReceiptRow, proposal_receipt_key(failed_request)) is None
            recovered = (await propose(rollback))["proposal"]
            async with factory.begin() as session:
                await session.execute(update(KGCurationProposal).where(KGCurationProposal.proposal_id == recovered["id"]).values(
                    proposal_hash="b" * 64,
                ))
            corrupted = await call("pulse_read", {**reading, "target_id": recovered["id"]}, error="STORE_INCOMPATIBLE")
            assert corrupted["reason"] == "knowledge_proposal_integrity"
    finally:
        global_slot.close()
        await runtime.engine.dispose()

def test_native_graph_supplies_known_conflicts_and_title_matches(real_store, monkeypatch):
    from pulse_lite.inbound import lite_spec_knowledge_review as review
    from test_grafx_graph_store import _edge_attrs

    store, graph, _, _ = real_store
    for identity, title, ref, layer in (
        ("new", "Storage choice", "spec:current:decision:new", "canonical"),
        ("old", "Prior storage", "spec:prior:decision:old", "canonical"),
        ("similar", "Storage choice", "spec:previous:decision:similar", "canonical"),
        ("private", "Storage choice", "spec:previous:decision:private", "working"),
    ):
        store.create_node(BOARD_ID, "Decision", identity, {
            **_attrs(title, ref, "knowledge-validation-fixture"), "graph_layer": layer,
        })
    store.create_edge(BOARD_ID, "contradicts", "new", "old", _edge_attrs("review-edge", "test/contradiction"),
                      from_type="Decision", to_type="Decision")
    executor = CommunityGrafxCypherExecutor(lambda _: graph)
    # The review reads the canonical graph through the public execute_cypher_read_only
    # facade; this unit test substitutes the embedded executor at that seam.
    monkeypatch.setattr(
        review, "execute_cypher_read_only",
        lambda board_id, query, params=None, **kwargs: executor.execute_read_only(
            board_id, query, params, max_rows=kwargs.get("max_rows"),
        ),
    )
    def contradictions(board, node, max_rows):
        return [{"id_a": a, "id_b": b} for a, _, b, _, _ in store.find_contradictions(board, node, max_rows)]
    monkeypatch.setattr(review, "get_kg_service", lambda: SimpleNamespace(
        find_contradictions=contradictions, find_similar_decisions=lambda *args, **kwargs: [],
    ))
    results = review._graph_candidates(BOARD_ID, [{"id": "new", "title": "Storage choice"}], "current")
    assert [(kind, row[0]) for _, kind, row in results] == [
        ("contradiction", "old"), ("possible_supersession", "similar"),
    ]
