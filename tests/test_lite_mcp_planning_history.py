from datetime import datetime, timezone
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from core.services.main import IdeationService
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Ideation, IdeationHistory, IdeationSnapshot, Refinement, RefinementHistory, RefinementSnapshot, SpecHistory,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.api import ideations, refinements
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


def _history(model, kind, identity, version):
    return model(
        **{f"{kind}_id": identity}, id=f"{identity}-v{version}", action="updated",
        actor_type="agent", actor_id="reviewer", actor_name="Reviewer", version=version,
        changes=[{"field": "title", "old": f"Title {version - 1}", "new": f"Title {version}"}],
        summary=f"Edit {version}", created_at=datetime(2026, 11, version, tzinfo=timezone.utc),
    )


@pytest.mark.asyncio
async def test_planning_history_and_rest_snapshots_preserve_native_records(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "planning-history.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    limited = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                           permissions=("board.read", "ideation.entity.read"))
    principal = actor

    async def authorize(board_id):
        return principal if board_id == "work" else None

    def open_uow(scoped_actor):
        return uows(actor=scoped_actor)

    ctx = SimpleNamespace(agent_id=actor.actor_id, agent_name="Reader", realm_id="local", permissions=actor.permissions)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=ctx))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    no_commit = AsyncMock(side_effect=AssertionError("History and snapshots are read-only"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)

    entities = (
        ("ideation", "idea", IdeationHistory),
        ("refinement", "refine", RefinementHistory),
        ("spec", "spec", SpecHistory),
    )
    qa = [{"question": "Which version?", "answer": "The reviewed version", "asked_by": "operator", "answered_by": "reviewer"}]
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local"),
                Board(id="outside", name="Outside", owner_id="other", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Ideation(id="idea", board_id="work", title="Current idea", created_by="reviewer"),
                Ideation(id="foreign-idea", board_id="outside", title="Outside idea", created_by="other"),
            ])
            await session.flush()
            session.add_all([
                Refinement(id="refine", board_id="work", ideation_id="idea", title="Current plan",
                           delivery_context="greenfield", created_by="reviewer"),
                Refinement(id="foreign-refine", board_id="outside", ideation_id="foreign-idea",
                           title="Outside plan", delivery_context="greenfield", created_by="other"),
            ])
            await session.flush()
            session.add(_draft_spec(actor, "spec", ideation_id="idea", refinement_id="refine"))
            await session.flush()
            session.add_all([
                _history(model, kind, identity, version)
                for kind, identity, model in entities for version in (1, 2)
            ])
            session.add_all([
                IdeationSnapshot(ideation_id="idea", title="Reviewed idea", qa_snapshot=qa, version=1, created_by="reviewer"),
                IdeationSnapshot(ideation_id="foreign-idea", title="Private", version=1, created_by="other"),
                RefinementSnapshot(refinement_id="refine", title="Reviewed plan", qa_snapshot=qa, version=1,
                                   created_by="reviewer", delivery_context="brownfield",
                                   in_scope=["Authored records"], decisions=["Keep review"]),
                RefinementSnapshot(refinement_id="foreign-refine", title="Private", version=1, created_by="other"),
            ])

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def read(kind, identity, **window):
                return await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": kind, "target_id": identity, "profile": "history", **window,
                })

            for kind, identity, model in entities:
                legacy = await native_mcp.mcp.get_tool(f"okto_pulse_get_{kind}_history")
                for window in ({}, {"limit": 1}, {"limit": 1, "offset": 1}, {"limit": 200, "offset": 2**63 - 1}):
                    reply = await read(kind, identity, **window)
                    assert not reply.isError, reply.content
                    actual = reply.structuredContent
                    expected = json.loads(await legacy.fn(
                        **{"board_id": "work", f"{kind}_id": identity},
                        **{key: str(value) for key, value in window.items()},
                    ))
                    assert actual["result"] == expected
                    assert actual["provenance"] == [{"type": kind, "id": identity}]
                    assert actual["result"]["total"] == 2
                    if not window:
                        assert actual["result"]["limit"] == 30
                        latest, first = actual["result"]["history"]
                        assert latest["id"] == f"{identity}-v2"
                        assert latest["changes"] == [{"field": "title", "old": "Title 1", "new": "Title 2"}]
                        assert latest["actor_name"] == first["actor_name"] == "Reviewer"

            for reply, code in (
                (await read("ideation", "foreign-idea"), "NOT_FOUND"),
                (await read("refinement", "foreign-refine"), "NOT_FOUND"),
                (await read("spec", "missing"), "NOT_FOUND"),
                (await read("spec", "spec", limit=201), "VALIDATION_ERROR"),
                (await read("spec", "spec", offset=2**63), "VALIDATION_ERROR"),
                (await read("spec", "spec", cursor="unused"), "VALIDATION_ERROR"),
            ):
                assert reply.isError and reply.structuredContent["error"]["code"] == code

            principal = limited
            denied = await read("ideation", "idea")
            assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            principal = actor

            fetch_rows = IdeationService.list_history

            async def write_between_rows_and_count(service, *args, **kwargs):
                rows = await fetch_rows(service, *args, **kwargs)
                async with factory.begin() as writer:
                    writer.info["realm_scope"] = RealmScope.local()
                    writer.add(_history(IdeationHistory, "ideation", "idea", 3))
                return rows

            with monkeypatch.context() as patch:
                patch.setattr(IdeationService, "list_history", write_between_rows_and_count)
                before = (await read("ideation", "idea")).structuredContent
            after = (await read("ideation", "idea")).structuredContent
            assert before["result"]["count"] == before["result"]["total"] == 2
            assert before["result"]["has_more"] is False
            assert after["result"]["count"] == after["result"]["total"] == 3
            assert after["result"]["history"][0]["id"] == "idea-v3"
            assert before["revision"] != after["revision"]

        app = FastAPI()
        app.include_router(ideations.router, prefix="/api/v1")
        app.include_router(refinements.router, prefix="/api/v1")
        app.dependency_overrides[require_user] = lambda: "operator"

        async def rest_uow():
            async with uows(actor=ActorContext("operator", "rest", realm_id="local")) as uow:
                yield uow

        app.dependency_overrides[get_unit_of_work] = rest_uow
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest:
            for kind, identity, title in (
                ("ideation", "idea", "Reviewed idea"), ("refinement", "refine", "Reviewed plan"),
            ):
                legacy = await native_mcp.mcp.get_tool(f"okto_pulse_get_{kind}_snapshot")
                expected = json.loads(await legacy.fn(**{"board_id": "work", f"{kind}_id": identity, "version": "1"}))
                response = await rest.get(f"/api/v1/{kind}s/{identity}/snapshots/1")
                assert response.status_code == 200, response.text
                current = response.json()
                assert {key: current[key] for key in expected} == expected
                assert current["title"] == title and current["qa_snapshot"] == qa and current["created_by"] == "reviewer"
                if kind == "refinement":
                    assert current["delivery_context"] == "brownfield"
                assert (await rest.get(f"/api/v1/{kind}s/{identity}/snapshots/2")).status_code == 404
                assert (await rest.get(f"/api/v1/{kind}s/foreign-{identity}/snapshots/1")).status_code == 404
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
