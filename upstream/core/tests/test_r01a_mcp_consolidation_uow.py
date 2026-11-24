"""Spec R01A MCP-FU1 — KG consolidation write tools on the UnitOfWork path.

The three consolidation write tools (begin/propose/commit_consolidation) now route
through transport-free use cases + the MCP ``UnitOfWorkFactory`` instead of a raw
``get_db()`` session. Write parity is proven EMPIRICALLY (codex: prove, don't
assume):

- golden success: a full begin->add->propose->commit driven through the use cases
  PERSISTS the canonical node to the board graph — identical to the legacy
  primitive+db path (test_kg_cognitive_canonical_invariant). This proves the
  commit primitive's graph persistence runs on ``session_of(uow)``. The MCP
  adapter then commits the UnitOfWork once so relational records staged by the
  use case become durable in the same transaction.
- rollback oracle: a mid-commit failure persists NO partial node (no leak).
"""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import contextmanager
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from kg_registry_testing import (
    configure_real_graph_and_data_test_kg_registry,
    configure_real_graph_test_kg_registry,
)
from test_kg_cognitive_canonical_invariant import (
    _get_decision_layer_maturity,
    _seed_spec_root_and_decision,
)

from core.application.use_cases import (
    BeginConsolidationCommand,
    BeginConsolidationUseCase,
    CommitConsolidationCommand,
    CommitConsolidationUseCase,
    ProposeReconciliationCommand,
    ProposeReconciliationUseCase,
)
from core.application.use_cases.base import ActorContext
from core.kg.primitives import (
    KGPrimitiveError,
    add_edge_candidate,
    add_node_candidate,
    finalize_deferred_consolidation,
)
from kg_schema_testing import bootstrap_board_graph
from core.kg.schemas import (
    AddEdgeCandidateRequest,
    AddNodeCandidateRequest,
    BeginConsolidationRequest,
    CommitConsolidationRequest,
    EdgeCandidate,
    KGEdgeType,
    KGNodeType,
    NodeCandidate,
    ProposeReconciliationRequest,
)
from core.kg.source_maturity import MATURITY_CANONICAL_ELIGIBLE
from sqlalchemy_test_unit_of_work import SQLAlchemyUnitOfWorkFactory
def _uowf(db_factory):
    """The MCP UnitOfWorkFactory equivalent over the test session factory — the
    same shape get_unit_of_work_factory_for_mcp() builds in production."""
    return lambda: SQLAlchemyUnitOfWorkFactory(db_factory)


@pytest.fixture
def fu1_board():
    """A graph-isolated board for this suite — a unique board id with its own
    bootstrapped graph, so the consolidation commits here never bleed into the
    shared BOARD_ID graph used by other real-graph suites."""
    board = f"board-r01a-fu1-{uuid.uuid4().hex[:8]}"
    bootstrap_board_graph(board)
    return board


async def _begin_add_propose(board_id, agent_id, db_factory, spec_id, decision_ref, existing_decision_id):
    actor = ActorContext(agent_id, "mcp")
    uowf = _uowf(db_factory)

    async with uowf()(actor=actor) as uow:
        begin = (
            await BeginConsolidationUseCase().execute(
                BeginConsolidationCommand(
                    BeginConsolidationRequest(
                        board_id=board_id,
                        artifact_type="spec",
                        artifact_id=spec_id,
                        raw_content="r01a mcp-fu1 uow persist",
                    )
                ),
                actor=actor,
                uow=uow,
            )
        ).resp

    await add_node_candidate(
        AddNodeCandidateRequest(
            session_id=begin.session_id,
            candidate=NodeCandidate(
                candidate_id="cog_canonical",
                node_type=KGNodeType.DECISION,
                title="Canonical decision",
                source_artifact_ref=decision_ref,
                maturity_status="working_immature",
            ),
        ),
        agent_id=agent_id,
    )
    await add_edge_candidate(
        AddEdgeCandidateRequest(
            session_id=begin.session_id,
            candidate=EdgeCandidate(
                candidate_id="cog_canonical_depends",
                edge_type=KGEdgeType.DEPENDS_ON,
                from_candidate_id="cog_canonical",
                to_candidate_id=f"kg:{existing_decision_id}",
                confidence=0.8,
                layer="cognitive",
                rule_id="test/r01a_fu1",
            ),
        ),
        agent_id=agent_id,
    )

    async with uowf()(actor=actor) as uow:
        await ProposeReconciliationUseCase().execute(
            ProposeReconciliationCommand(
                ProposeReconciliationRequest(session_id=begin.session_id)
            ),
            actor=actor,
            uow=uow,
        )
    return begin


@pytest.mark.asyncio
async def test_consolidation_via_use_cases_persists_canonical(
    fu1_board, agent_id, db_factory, monkeypatch: pytest.MonkeyPatch
):
    """Golden write parity: begin->add->propose->commit through the UoW use cases
    PERSISTS the canonical node to the board graph (no commit(uow) needed)."""
    board_id = fu1_board
    configure_real_graph_test_kg_registry()

    async def _healthy(*_args, **_kwargs) -> str:
        return "healthy"

    monkeypatch.setattr(
        "core.kg.primitives._resolve_commit_kg_health_state",
        _healthy,
    )
    spec_id = f"spec-{uuid.uuid4().hex[:8]}"
    spec_ref = f"spec:{spec_id}"
    _root_id, existing_decision_id = _seed_spec_root_and_decision(board_id, spec_ref)
    decision_ref = f"{spec_ref}:decision:canon"

    begin = await _begin_add_propose(
        board_id, agent_id, db_factory, spec_id, decision_ref, existing_decision_id
    )

    actor = ActorContext(agent_id, "mcp")
    async with _uowf(db_factory)()(actor=actor) as uow:
        commit = (
            await CommitConsolidationUseCase().execute(
                CommitConsolidationCommand(
                    CommitConsolidationRequest(session_id=begin.session_id),
                    board_id=board_id,
                ),
                actor=actor,
                uow=uow,
            )
        ).resp
        await uow.commit()
        await finalize_deferred_consolidation(
            begin.session_id,
            agent_id=agent_id,
        )

    assert commit.connectivity["passed"] is True
    layer, maturity = _get_decision_layer_maturity(board_id, decision_ref)
    assert layer == "canonical"
    assert maturity == MATURITY_CANONICAL_ELIGIBLE


@pytest.mark.asyncio
async def test_rest_consolidation_session_persists_and_hides_foreign_sessions(
    fu1_board, db_factory, monkeypatch: pytest.MonkeyPatch,
):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from core.kg.session_manager import compute_content_hash
    from core.mcp import kg_tools
    from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
    from pulse_lite.api import kg_consolidation
    from sqlalchemy_test_models import Agent, AgentBoard, Board, ConsolidationAudit

    configure_real_graph_and_data_test_kg_registry(db_factory)

    async def healthy(*_args, **_kwargs):
        return "healthy"

    monkeypatch.setattr("core.kg.primitives._resolve_commit_kg_health_state", healthy)
    other_board = f"{fu1_board}-other"
    owners = ("consolidator", "other-agent")

    def token(agent_id):
        return f"fixture-consolidation-{agent_id}"

    def headers(agent_id):
        return {"Authorization": f"Bearer {token(agent_id)}"}

    async with db_factory() as db:
        for board_id in (fu1_board, other_board):
            db.add(Board(id=board_id, owner_id="owner", name=board_id, realm_id="local"))
        for agent_id in (*owners, "unassigned"):
            db.add(Agent(id=agent_id, name=agent_id, api_key=f"marker-{agent_id}",
                         api_key_hash=sha256(token(agent_id).encode()).hexdigest(), created_by="owner"))
        await db.flush()
        for agent_id in owners:
            for board_id in (fu1_board, other_board):
                db.add(AgentBoard(agent_id=agent_id, board_id=board_id, granted_by="owner"))
        await db.commit()

    spec_id = f"spec-{uuid.uuid4().hex[:8]}"
    spec_ref = f"spec:{spec_id}"
    _, existing_node = _seed_spec_root_and_decision(fu1_board, spec_ref)
    decision_ref = f"{spec_ref}:decision:rest"
    app = FastAPI()
    app.include_router(kg_consolidation.router, prefix="/api/v1")
    factory = SQLAlchemyUnitOfWorkFactory(db_factory)
    app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
    app.state.code_traceability_authenticator = CommunityMcpAuthenticator(
        session_factory=db_factory, include_permissions=False,
    )

    async def native_agent():
        return SimpleNamespace(id=owners[0], permissions=None, realm_id="local")

    async def native_board_agent(board_id):
        if board_id == fu1_board:
            return SimpleNamespace(agent_id=owners[0], permissions=None, realm_id="local")
        return None

    native_catalog = _MCPRegistryDouble()
    kg_tools.register_kg_tools(
        native_catalog, get_agent=native_agent, get_board_agent=native_board_agent, get_uow=lambda: factory,
    )

    async def native(operation, **fields):
        return json.loads(await native_catalog.tools[f"okto_pulse_kg_{operation}"](**fields))

    def without(payload, *keys):
        return {name: value for name, value in payload.items() if name not in keys}

    base = f"/api/v1/kg/boards/{fu1_board}/consolidation/sessions"
    initial = {"artifact_type": "spec", "artifact_id": spec_id, "raw_content": "Consolidation candidate"}

    def result(response, expected=200):
        assert response.status_code == expected, response.text
        return response.json()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(base, json=initial)).status_code == 401
        assert (await client.post(base, headers=headers("unassigned"), json=initial)).status_code == 404
        client.headers.update(headers(owners[0]))
        begin = result(await client.post(base, json=initial), 201)
        assert begin["status"] == "open" and begin["board_id"] == fu1_board
        assert begin["content_hash"] == compute_content_hash(initial["raw_content"], spec_id, fu1_board)
        native_begin = await native("begin_consolidation", board_id=fu1_board, **initial)
        assert without(begin, "session_id", "expires_at") == without(native_begin, "session_id", "expires_at")
        native_id = native_begin["session_id"]
        session = f"{base}/{begin['session_id']}"
        node = {"candidate_id": "rest-decision", "node_type": "Decision", "title": "Canonical REST decision",
                "source_artifact_ref": decision_ref, "maturity_status": "working_immature"}
        added = result(await client.post(session + "/nodes", json={"candidate": node}))
        assert added["accepted"] and added["node_count_in_session"] == 1
        native_node = await native("add_node_candidate", session_id=native_id, candidate=node)
        assert without(added, "session_id") == without(native_node, "session_id")

        similar_path = session + "/nodes/rest-decision/similar"
        for window in ({}, {"top_k": 1, "min_similarity": 0.0}):
            similar = result(await client.get(similar_path, params=window))
            assert similar == await native(
                "get_similar_nodes", session_id=begin["session_id"], candidate_id="rest-decision", **window,
            )
        assert (await client.get(similar_path, params={"top_k": 51})).status_code == 422

        edge = {"candidate_id": "rest-dependent", "edge_type": "depends_on",
                "from_candidate_id": "rest-decision", "to_candidate_id": f"kg:{existing_node}"}
        invalid_value = "fixture-rejected-input"
        rejected = await client.post(session + "/edges", json={"candidate": {**edge, "rule_id": invalid_value}})
        assert rejected.status_code == 422
        assert invalid_value not in rejected.text
        assert rejected.json()["detail"][0]["loc"] == ["body", "candidate", "rule_id"]
        edge_result = result(await client.post(session + "/edges", json={"candidate": edge}))
        assert edge_result["edge_count_in_session"] == 1
        native_edge = await native("add_edge_candidate", session_id=native_id, candidate=edge)
        assert without(edge_result, "session_id") == without(native_edge, "session_id")

        for foreign_url, credential in ((session, headers(owners[1])),
                                        (session.replace(fu1_board, other_board), headers(owners[0]))):
            inaccessible = await client.post(foreign_url + "/commit", headers=credential)
            assert inaccessible.status_code == 404
            assert inaccessible.json() == {"detail": "Consolidation session not found"}
            hidden = await client.get(foreign_url + "/nodes/rest-decision/similar", headers=credential)
            assert hidden.status_code == 404 and hidden.json() == inaccessible.json()

        deferred_ref = f"{spec_ref}:decision:deferred"
        deferred = {**node, "candidate_id": "deferred-decision", "title": "Defer this decision", "source_artifact_ref": deferred_ref}
        assert result(await client.post(session + "/nodes", json={"candidate": deferred}))["node_count_in_session"] == 2
        reconciliation = result(await client.post(session + "/reconciliation"))
        assert reconciliation == await native("propose_reconciliation", session_id=begin["session_id"])
        assert {hint["candidate_id"] for hint in reconciliation["hints"]} == {"rest-decision", "deferred-decision"}
        hint_by_candidate = {hint["candidate_id"]: hint for hint in reconciliation["hints"]}
        assert hint_by_candidate["deferred-decision"]["operation"] == "ADD"
        committed = result(await client.post(session + "/commit", json={
            "summary_text": "REST commit",
            "agent_overrides": {"deferred-decision": {
                "candidate_id": "deferred-decision", "operation": "NOOP", "confidence": 0.8, "reason": "Preserve as a draft",
            }},
        }))
        assert committed["status"] == "committed" and committed["connectivity"]["passed"]
        assert committed["nodes_added"] == 1 and committed["edges_added"] >= 1
        assert committed["nodes_noop"] == 1 and committed["processed_candidates"] == 2

        unchanged = result(await client.post(base, json=initial), 201)
        assert unchanged["nothing_changed"] and unchanged["previous_session_id"] == begin["session_id"]
        pending = result(await client.post(base, json={
            **initial, "raw_content": "Discarded draft", "deterministic_candidates": [deferred],
        }), 201)
        assert pending["deterministic_candidates_count"] == 1 and not pending["nothing_changed"]
        pending_path = f"{base}/{pending['session_id']}"
        pending_hints = result(await client.post(pending_path + "/reconciliation"))
        assert [hint["candidate_id"] for hint in pending_hints["hints"]] == ["deferred-decision"]
        aborted = result(await client.post(pending_path + "/abort", json={"reason": "Discard"}))
        assert aborted["status"] == "aborted" and not aborted["compensating_delete_applied"]
        native_abort = await native("abort_consolidation", session_id=native_id, reason="Discard")
        assert without(aborted, "session_id") == without(native_abort, "session_id")
        assert (await client.post(pending_path + "/commit")).status_code == 404
        result(await client.post(f"{base}/{unchanged['session_id']}/abort"))

    async with db_factory() as db:
        audit = await db.get(ConsolidationAudit, begin["session_id"])
        assert (audit.board_id, audit.artifact_id, audit.agent_id) == (fu1_board, spec_id, owners[0])
        assert audit.summary_text == "REST commit" and audit.content_hash == begin["content_hash"]
        assert await db.get(ConsolidationAudit, pending["session_id"]) is None

    layer, maturity = _get_decision_layer_maturity(fu1_board, decision_ref)
    assert layer == "canonical" and maturity == MATURITY_CANONICAL_ELIGIBLE
    assert _get_decision_layer_maturity(fu1_board, deferred_ref) == (None, None)
    from kg_schema_testing import open_board_connection
    with open_board_connection(fu1_board) as (_, connection):
        edge = connection.execute(
            "MATCH (a:Decision)-[:depends_on]->(b:Decision) "
            "WHERE a.source_artifact_ref = $source AND b.id = $target RETURN b.id",
            {"source": decision_ref, "target": existing_node},
        )
        try:
            assert [tuple(row) for row in edge.rows] == [(existing_node,)]
        finally:
            edge.close()


class _MCPRegistryDouble:
    """Minimal FastMCP double that captures registered tool callables."""

    def __init__(self) -> None:
        self.tools: dict[str, object] = {}

    def tool(self):
        def _decorator(fn):
            self.tools[fn.__name__] = fn
            return fn

        return _decorator


class _RecordingUow:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.commits = 0
        self.rollbacks = 0
        self.fail_commit = False
        self.stages = 0
        self.services = SimpleNamespace(kg=SimpleNamespace(stage_deferred_consolidation=self._stage))

    async def _stage(self, session_id: str, *, agent_id: str) -> None:
        assert session_id and agent_id == "agent-mcp-commit"
        assert "durability" in self.events and "commit" not in self.events
        self.stages += 1

    async def commit(self) -> None:
        self.events.append("commit")
        self.commits += 1
        if self.fail_commit:
            raise RuntimeError("relational commit failed")

    async def rollback(self) -> None:
        self.events.append("rollback")
        self.rollbacks += 1


class _RecordingUowContext:
    def __init__(self, uow: _RecordingUow) -> None:
        self.uow = uow

    async def __aenter__(self) -> _RecordingUow:
        self.uow.events.append("enter")
        return self.uow

    async def __aexit__(self, exc_type, _exc, _tb) -> None:
        if exc_type is not None:
            await self.uow.rollback()
        self.uow.events.append("exit")


class _RecordingUowFactory:
    def __init__(self, uow: _RecordingUow) -> None:
        self.uow = uow

    def __call__(self, *, actor):
        assert actor.actor_id == "agent-mcp-commit"
        return _RecordingUowContext(self.uow)


class _ToolResponse:
    def model_dump_json(self) -> str:
        return '{"committed":true}'


async def _registered_commit_tool(monkeypatch, execute):
    from core.application import use_cases
    from core.kg import consolidation_transaction
    from core.mcp import kg_tools

    events: list[str] = []
    uow = _RecordingUow(events)
    factory = _RecordingUowFactory(uow)
    registry = _MCPRegistryDouble()

    async def _get_agent():
        return SimpleNamespace(id="agent-mcp-commit")

    async def _get_board_agent(_board_id: str):
        return SimpleNamespace(agent_id="agent-mcp-commit", permissions=None)

    async def _require_session(
        _session_id: str,
        _agent_id: str,
        *,
        allow_pending_commit: bool = False,
    ):
        assert allow_pending_commit is True
        return SimpleNamespace(board_id="board-mcp-commit")

    class _CommitUseCaseDouble:
        async def execute(self, command, *, actor, uow):
            return await execute(command, actor=actor, uow=uow)

    monkeypatch.setattr(kg_tools, "_require_open_session", _require_session)

    async def _finalize(_session_id: str, *, agent_id: str) -> None:
        assert agent_id == "agent-mcp-commit"
        events.append("finalize")

    async def _abort(_session_id: str, *, agent_id: str) -> None:
        assert agent_id == "agent-mcp-commit"
        events.append("abort")

    monkeypatch.setattr(consolidation_transaction, "finalize_deferred_consolidation", _finalize)
    monkeypatch.setattr(consolidation_transaction, "abort_deferred_consolidation", _abort)
    monkeypatch.setattr(
        use_cases, "CommitConsolidationUseCase", _CommitUseCaseDouble
    )

    class _WriteLease:
        def ensure_durable(self, **_kwargs) -> None:
            events.append("durability")

        def ensure_owned(self, **_kwargs) -> None:
            return None

    @contextmanager
    def _guarded_write(*_args, **_kwargs):
        yield _WriteLease()

    monkeypatch.setattr(consolidation_transaction, "guarded_board_write", _guarded_write)
    kg_tools.register_kg_tools(
        registry,
        get_agent=_get_agent,
        get_uow=lambda: factory,
        get_board_agent=_get_board_agent,
    )
    return registry.tools["okto_pulse_kg_commit_consolidation"], uow, events


@pytest.mark.asyncio
async def test_mcp_commit_consolidation_commits_uow_once_after_execute(
    monkeypatch,
):
    async def _execute(_command, *, actor, uow):
        assert actor.actor_id == "agent-mcp-commit"
        assert uow.commits == 0
        uow.events.append("execute")
        return SimpleNamespace(resp=_ToolResponse())

    tool, uow, events = await _registered_commit_tool(monkeypatch, _execute)

    assert await tool(session_id="session-success") == '{"committed":true}'
    assert uow.commits == 1
    assert uow.rollbacks == 0
    assert uow.stages == 1
    assert events == [
        "enter",
        "execute",
        "durability",
        "commit",
        "finalize",
        "exit",
    ]


@pytest.mark.asyncio
async def test_mcp_commit_consolidation_does_not_commit_and_rolls_back_on_failure(
    monkeypatch,
):
    async def _execute(_command, *, actor, uow):
        assert actor.actor_id == "agent-mcp-commit"
        uow.events.append("execute")
        raise KGPrimitiveError("commit_failed", "expected failure")

    tool, uow, events = await _registered_commit_tool(monkeypatch, _execute)

    response = await tool(session_id="session-failure")

    assert '"code": "commit_failed"' in response
    assert uow.commits == 0
    assert uow.rollbacks == 1
    assert "abort" not in events
    assert events == ["enter", "execute", "durability", "rollback", "exit"]


@pytest.mark.asyncio
async def test_mcp_relational_commit_failure_compensates_graph_before_returning(
    monkeypatch,
):
    async def _execute(_command, *, actor, uow):
        assert actor.actor_id == "agent-mcp-commit"
        uow.events.append("execute")
        return SimpleNamespace(resp=_ToolResponse())

    tool, uow, events = await _registered_commit_tool(monkeypatch, _execute)
    uow.fail_commit = True

    with pytest.raises(RuntimeError, match="relational commit failed"):
        await tool(session_id="session-relational-failure")

    assert uow.commits == 1
    assert uow.rollbacks == 1
    assert "finalize" not in events
    assert events == [
        "enter",
        "execute",
        "durability",
        "commit",
        "rollback",
        "exit",
        "abort",
        "durability",
    ]


@pytest.mark.asyncio
async def test_competing_mcp_commit_cannot_abort_owner_pending_snapshot(
    monkeypatch,
):
    async def _execute(_command, *, actor, uow):
        assert actor.actor_id == "agent-mcp-commit"
        uow.events.append("execute")
        raise KGPrimitiveError(
            "session_commit_in_progress",
            "owner commit is still in flight",
        )

    tool, uow, events = await _registered_commit_tool(monkeypatch, _execute)

    response = await tool(session_id="session-competing-commit")

    assert '"code": "session_commit_in_progress"' in response
    assert uow.commits == 0
    assert uow.rollbacks == 1
    assert "abort" not in events
    assert events == ["enter", "execute", "durability", "rollback", "exit"]


@pytest.mark.asyncio
async def test_mcp_cancel_during_execute_rolls_back_after_primitive_cleanup(
    monkeypatch,
):
    execute_entered = asyncio.Event()
    allow_cleanup = asyncio.Event()

    async def _execute(_command, *, actor, uow):
        assert actor.actor_id == "agent-mcp-commit"
        uow.events.append("execute")
        execute_entered.set()
        try:
            await allow_cleanup.wait()
        except asyncio.CancelledError:
            # Witness the primitive contract: its cancellation handler drains
            # and compensates graph state before UOW rollback regains control.
            uow.events.append("primitive_cleanup")
            raise

    tool, uow, events = await _registered_commit_tool(monkeypatch, _execute)
    parent = asyncio.create_task(tool(session_id="session-cancel-during-execute"))
    await execute_entered.wait()
    parent.cancel()
    allow_cleanup.set()

    with pytest.raises(asyncio.CancelledError):
        await parent

    assert uow.commits == 0
    assert uow.rollbacks == 1
    assert "abort" not in events  # adapter never aborts an unowned snapshot
    assert events == [
        "enter",
        "execute",
        "primitive_cleanup",
        "durability",
        "rollback",
        "exit",
    ]


@pytest.mark.asyncio
async def test_consolidation_commit_failure_persists_no_partial_node(
    fu1_board, agent_id, db_factory
):
    """Rollback oracle: a failure in the middle of the commit (graph write raises)
    persists NO partial canonical node — no leak."""
    board_id = fu1_board
    configure_real_graph_test_kg_registry()
    spec_id = f"spec-{uuid.uuid4().hex[:8]}"
    spec_ref = f"spec:{spec_id}"
    _root_id, existing_decision_id = _seed_spec_root_and_decision(board_id, spec_ref)
    decision_ref = f"{spec_ref}:decision:canon"

    begin = await _begin_add_propose(
        board_id, agent_id, db_factory, spec_id, decision_ref, existing_decision_id
    )

    actor = ActorContext(agent_id, "mcp")
    with patch(
        "core.kg.primitives._apply_graph_node_create",
        side_effect=RuntimeError("mid-commit failure (R01A MCP-FU1)"),
    ):
        try:
            async with _uowf(db_factory)()(actor=actor) as uow:
                await CommitConsolidationUseCase().execute(
                    CommitConsolidationCommand(
                        CommitConsolidationRequest(session_id=begin.session_id),
                        board_id=board_id,
                    ),
                    actor=actor,
                    uow=uow,
                )
        except Exception:
            pass  # the commit failed mid-flow (raised or wrapped) — expected

    # No partial persistence: the canonical node never landed in the board graph.
    layer, _maturity = _get_decision_layer_maturity(board_id, decision_ref)
    assert layer != "canonical"


# --- structural strangler proofs -------------------------------------------


def _ast_fn(module, name):
    import ast
    from pathlib import Path

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and node.name == name:
            return node, tree
    raise AssertionError(f"{name} not found in {module.__file__}")


def test_migrated_consolidation_tools_have_no_relational_session():
    import ast

    from core.mcp import kg_tools

    for tool in (
        "okto_pulse_kg_begin_consolidation",
        "okto_pulse_kg_propose_reconciliation",
        "okto_pulse_kg_commit_consolidation",
    ):
        node, _ = _ast_fn(kg_tools, tool)
        names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        assert "get_db" not in names, tool
        assert "get_db_for_mcp" not in names, tool
        assert "get_uow" in names, tool

    reg, _ = _ast_fn(kg_tools, "register_kg_tools")
    params = [a.arg for a in reg.args.kwonlyargs]
    assert "get_db" not in params and "get_uow" in params


def test_server_injects_uow_not_get_db_for_mcp_into_kg_tools():
    import ast
    from pathlib import Path

    from core.mcp import server as mcp_server

    tree = ast.parse(Path(mcp_server.__file__).read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_register_kg_tools"
    ]
    assert len(calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in calls[0].keywords}
    assert isinstance(keywords.get("get_uow"), ast.Name)
    assert keywords["get_uow"].id == "get_unit_of_work_factory_for_mcp"
    assert isinstance(keywords.get("get_board_agent"), ast.Name)
    assert keywords["get_board_agent"].id == "_get_agent_ctx"
    assert "get_db" not in keywords


def test_commit_tool_preserves_ownership_precheck_and_r7_hold():
    """The migration kept the session ownership pre-check and the R7 cognitive-hold
    side effect in the commit adapter (only the session source changed)."""
    import ast

    from core.mcp import kg_tools

    node, _ = _ast_fn(kg_tools, "okto_pulse_kg_commit_consolidation")
    called = {
        c.func.id if isinstance(c.func, ast.Name) else getattr(c.func, "attr", None)
        for c in ast.walk(node)
        if isinstance(c, ast.Call)
    }
    assert "_authorized_session" in called
    assert "_maybe_record_r7_cognitive_hold" in called
