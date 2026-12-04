from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from core.domain.realm import RealmScope
from core.mcp.catalog import CoreMcpCatalog
from core.mcp.code_traceability_tools import register_code_traceability_tools
from core.ports.authentication import Principal
from pulse_lite.adapters.readiness_projection_worker import ReadinessProjectionProcessor
from pulse_lite.adapters.sqlalchemy_models import Board, ReadinessJobRow, ReadinessOperationAuditRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.adapters.worker_runners import TrackedBlockingExecution
from pulse_lite.api import code_traceability as api

import test_delivery_evidence_integration as delivery
from test_code_traceability_rest import _projection_rest_app
from test_decision_reviews import command as review_command, reviews
from test_delivery_readiness_surfaces import surfaces, url
from test_delivery_reused_impact import register_report_adapters
from test_native_delivery_authority import call as call_delivery, snapshot

ledger = delivery.ledger


@pytest.mark.asyncio
async def test_decision_review_read_and_write_match_native_mcp(reviews):
    session, store = reviews
    command = await review_command(store)
    board = await session.get(Board, command.board_id)
    board.owner_id = "reviewer"
    await session.commit()
    register_report_adapters()
    permissions = ["spec.entity.read", "code_traceability.evidence.read",
                   "spec.validation.submit", "spec.interact_in.in_progress"]
    uow = CommunityUnitOfWork(session, realm_scope=RealmScope.local())
    rest = _projection_rest_app(uow)
    rest.dependency_overrides[api.require_principal] = lambda: Principal(
        subject="reviewer", realm_id="local", actor_kind="agent", claims={"permissions": permissions},
    )

    @asynccontextmanager
    async def scope(**_kwargs):
        yield uow

    async def agent(board_id):
        return SimpleNamespace(agent_id="reviewer", agent_name="Reviewer", board_id=board_id,
                               realm_id="local", permissions=permissions)

    catalog = CoreMcpCatalog(name="native-review", version="1")
    register_code_traceability_tools(catalog, get_board_agent=agent, get_uow=lambda: scope, get_settings=SimpleNamespace)
    read = await catalog.get_tool("okto_pulse_get_decision_reviews")
    record = await catalog.get_tool("okto_pulse_record_decision_reviews")
    identity = {"board_id": command.board_id, "spec_id": command.spec_id}
    body = command.model_dump(mode="json", exclude=set(identity))
    path = f"/api/v1/boards/{command.board_id}/specs/{command.spec_id}/decision-reviews"
    app = FastAPI()
    app.mount("/api/v1", rest)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def state():
            response = await client.get(path)
            native = await read.fn(**identity)
            assert response.status_code == 200 and not native.is_error, (response.text, native)
            assert response.headers["cache-control"] == "no-store"
            assert response.json() == native.payload
            return native.payload

        before = await state()
        first = await client.post(path, json=body)
        assert first.status_code == 200, first.text
        replay = await record.fn(**identity, review=body)
        assert not replay.is_error, replay
        assert replay.payload == {"id": first.json()["id"], "replayed": True}
        after = await state()
        assert after["review_revision"] != before["review_revision"]
        conflict = await client.post(path, json={**body, "entries": [{**body["entries"][0], "result": "failed"}]})
        assert conflict.status_code == 409, conflict.text
        detail = conflict.json()["detail"]
        assert detail["code"] == "decision_review_idempotency_conflict"
        assert detail["details"] == {}
        remediation, = detail["remediation"]
        assert remediation == {"action": "review_decision_verification", "method": "GET", "path": path}
        recovered = await client.request(remediation["method"], remediation["path"])
        assert recovered.status_code == 200 and recovered.json() == after
        assert await state() == after


@pytest.mark.asyncio
@pytest.mark.parametrize("ledger", ["native_schema"], indirect=True)
async def test_delivery_evidence_replays_across_rest_and_native_mcp(ledger, monkeypatch):
    session, store, _ = ledger
    command = delivery.command()
    permissions = ["code_traceability.target.execution_submit"]
    accepted, first = await call_delivery("rest", session, store, command, permissions)
    assert accepted, first
    after = await snapshot(session)
    accepted, replay = await call_delivery("mcp", session, store, command, permissions)
    assert accepted and replay == {"id": first["id"], "replayed": True}, replay
    conflict = command.model_copy(update={"justification": "A different recorded explanation."})
    accepted, detail = await call_delivery("rest", session, store, conflict, permissions)
    assert not accepted and detail["code"] == "delivery_idempotency_conflict", detail
    assert detail["details"] == {}
    remediation, = detail["remediation"]
    assert remediation == {
        "action": "review_delivery_evidence", "method": "GET",
        "path": f"/api/v1/boards/{command.board_id}/specs/{command.spec_id}/delivery-evidence",
    }
    assert await snapshot(session) == after

    rest, read, _ = await surfaces(session, monkeypatch)
    app = FastAPI()
    app.mount("/api/v1", rest)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        recovered = await client.request(remediation["method"], remediation["path"])
    native = await read.fn(board_id=command.board_id, spec_id=command.spec_id)
    assert recovered.status_code == 200 and not native.is_error, recovered.text
    assert recovered.headers["cache-control"] == "no-store"
    assert recovered.json() == native.payload


@pytest.mark.asyncio
@pytest.mark.parametrize("ledger", ["native_schema"], indirect=True)
async def test_persisted_readiness_cursor_crosses_rest_and_native_mcp(ledger, monkeypatch):
    session, store, _ = ledger
    rest, tool, uow = await surfaces(session, monkeypatch, persisted=True)
    proof = await delivery.record(store, delivery.command())
    await delivery.record(store, delivery.command("test", implementation_ids=[proof["id"]]))
    await session.commit()
    worker = ReadinessProjectionProcessor(session.bind, TrackedBlockingExecution())
    assert await worker.process_once() == 1
    args = {"board_id": delivery.BOARD_ID, "spec_id": delivery.SPEC_ID}
    path = url().replace("/delivery-evidence", "/delivery-readiness-projection")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=rest), base_url="http://test") as client:
        query = {"card_id": "task", "unit_limit": 1}
        first = await client.get(path, params=query)
        assert first.status_code == 200, first.text
        generation = first.json()["projection"]["generation_id"]
        cursor = first.json()["page"]["next_cursor"]
        assert generation and cursor
        native = await tool.fn(**args, **query, cursor=cursor)
        assert not native.is_error, native
        second = await client.get(path, params={**query, "cursor": cursor})
        assert second.status_code == 200 and second.headers["cache-control"] == "no-store", second.text
        assert second.json() == native.payload
        assert native.payload["projection"]["generation_id"] == generation
        assert native.payload["page"]["next_cursor"] is None

    uow.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("ledger", ["native_schema"], indirect=True)
async def test_readiness_requeue_keeps_both_http_paths_and_native_replay(ledger, monkeypatch):
    session, _, _ = ledger
    rest, tool, uow = await surfaces(session, monkeypatch, tool_name="okto_pulse_requeue_persisted_delivery_readiness")
    rest.dependency_overrides[api.get_read_unit_of_work] = lambda: uow
    scope_id = f"{delivery.SPEC_ID}:1"
    job = await session.get(ReadinessJobRow, scope_id)
    assert job is not None
    job.state, job.error_code, job.attempt = "terminal", "storage_unavailable", 8
    revision = job.requested_revision
    await session.commit()
    identity = {"board_id": delivery.BOARD_ID, "spec_id": delivery.SPEC_ID}
    body = {"edition": 1, "expected_target_revision": revision,
            "idempotency_key": "requeue", "reason": "Fixture storage recovered"}
    canonical = url().replace("/delivery-evidence", "/readiness/requeue")
    alias = url().replace("/delivery-evidence", "/delivery-readiness-projection/requeue")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=rest), base_url="http://test") as client:
        stale = {**body, "expected_target_revision": revision + 1}
        refused = await client.post(canonical, json=stale)
        legacy = await tool.fn(**identity, **stale)
        assert refused.status_code == 409 and legacy.is_error, (refused.text, legacy)
        assert refused.json()["detail"]["code"] == legacy.code == "readiness_requeue_conflict"

        accepted = await client.post(canonical, json=body)
        assert accepted.status_code == 202, accepted.text
        first = accepted.json()
        assert first["queued"] and not first["replayed"] and first["requested_revision"] == revision
        replay = await tool.fn(**identity, **body)
        assert not replay.is_error and replay.payload == {**first, "replayed": True}, replay
        aliased = await client.post(alias, json=body)
        assert aliased.status_code == 202 and aliased.json() == replay.payload, aliased.text

    await session.refresh(job)
    assert (job.state, job.attempt, job.error_code) == ("pending", 0, None)
    assert await session.scalar(select(func.count()).select_from(ReadinessOperationAuditRow)) == 1
