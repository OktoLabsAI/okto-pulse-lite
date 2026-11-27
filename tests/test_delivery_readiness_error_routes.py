"""Transport error paths retain the assessed gate and a bounded readiness query."""
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import httpx
from fastapi import FastAPI, HTTPException

import test_delivery_evidence_integration as delivery
from test_delivery_readiness_surfaces import surfaces
from pulse_lite.adapters.readiness_projection_worker import ReadinessProjectionProcessor
from pulse_lite.adapters.worker_runners import TrackedBlockingExecution
from pulse_lite.api import cards, specs, code_traceability
from core.application import use_cases
from core.domain.delivery_assessment import assess_delivery_gate, assess_obligation_delivery
from core.domain.delivery_evidence import DeliveryScope
from core.mcp import server
from core.mcp.code_traceability_tools import _error_outcome
from core.models.schemas import CardMove, SpecMove
from core.ports.delivery_readiness import ReadinessReadError
from core.application.delivery_errors import DeliveryGateBlocked

ledger = delivery.ledger


@pytest.mark.parametrize('code,status', [('readiness_query_invalid', 422), ('readiness_scope_mismatch', 404),
    ('readiness_cursor_stale', 409), ('readiness_snapshot_changed', 409),
    ('readiness_limit_exceeded', 503), ('readiness_assessment_unavailable', 503)])
def test_read_error_http_classification_preserves_the_mcp_code_and_native_reason(code, status):
    error = ReadinessReadError(code, native_code='native_context_unavailable')
    rest, mcp = code_traceability._http_error(error), _error_outcome(error)
    assert rest.status_code == status and rest.detail['code'] == mcp.code == code
    assert rest.detail['retryable'] == mcp.retryable
    assert rest.detail['details']['native_code'] == mcp.details['native_code']


@pytest.mark.asyncio
@pytest.mark.parametrize('ledger', ['native_schema'], indirect=True)
@pytest.mark.parametrize('entity', ['spec', 'card'])
async def test_existing_move_routes_and_tools_publish_compact_delivery_error(ledger, monkeypatch, entity):
    session, store, _ = ledger
    rest_app, _, _ = await surfaces(session, monkeypatch)
    worker = ReadinessProjectionProcessor(session.bind, TrackedBlockingExecution())
    assert await worker.process_once() == 1
    facts = await store.load_snapshot(DeliveryScope(delivery.BOARD_ID, delivery.SPEC_ID, 1))
    assessed = assess_obligation_delivery(facts, **({'card_id': 'task', 'card_type': 'normal'} if entity == 'card' else {}))
    error = DeliveryGateBlocked(assessed, assess_delivery_gate(assessed))
    assert not error.gate.allowed
    # Isolate boundary projection; real native closeout and rollback run in
    # test_delivery_readiness_closeout and the canonical report integration.
    rest_case = cards.MoveCardUseCase if entity == 'card' else specs.MoveSpecUseCase
    mcp_case = use_cases.McpMoveCardUseCase if entity == 'card' else use_cases.McpMoveSpecUseCase
    monkeypatch.setattr(rest_case, 'execute', AsyncMock(side_effect=error))
    monkeypatch.setattr(mcp_case, 'execute', AsyncMock(side_effect=error))
    uow = SimpleNamespace()
    report = dict(status='done', conclusion='Implementation report for this contribution', completeness=100,
        completeness_justification='Assigned contribution implemented', drift=0, drift_justification='Scope unchanged')
    with pytest.raises(HTTPException) as caught:
        if entity == 'card':
            await cards.move_card('task', CardMove(**report), user_id='owner', uow=uow)
        else:
            await specs.move_spec(delivery.SPEC_ID, SpecMove(status='done'), user_id='owner', uow=uow)
    assert caught.value.status_code == 409
    native = error.to_error_dict()
    action, = caught.value.detail["remediation"]
    query = native["details"]["readiness_query"]
    path = f"/api/v1/boards/{delivery.BOARD_ID}/specs/{delivery.SPEC_ID}/delivery-evidence?view=readiness"
    if entity == "card":
        path += "&card_id=task"
    assert caught.value.detail == {**native, "remediation": [{
        "action": "review_delivery_readiness", "method": "GET", "path": path, "arguments": query,
    }]}
    assert code_traceability._http_error(error).detail == caught.value.detail
    app = FastAPI()
    app.mount("/api/v1", rest_app)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        follow_up = await client.request(action["method"], action["path"])
    assert follow_up.status_code == 200, follow_up.text
    assert follow_up.headers["cache-control"] == "no-store"

    @asynccontextmanager
    async def scope(**kwargs):
        yield uow

    monkeypatch.setattr(server, '_get_agent_ctx', AsyncMock(return_value=SimpleNamespace(
        agent_id='agent', agent_name='Agent', realm_id='local', permissions=())))
    monkeypatch.setattr(server, 'get_unit_of_work_factory_for_mcp', lambda: scope)
    tool = await server.mcp.get_tool(f'okto_pulse_move_{entity}')
    payload = json.loads(await tool.fn(board_id=delivery.BOARD_ID, **(
        {'card_id': 'task', **report} if entity == 'card' else {'spec_id': delivery.SPEC_ID, 'status': 'done'})))
    assert payload == {'error': error.code, **native}
    assert len(json.dumps(payload).encode()) < 8192
