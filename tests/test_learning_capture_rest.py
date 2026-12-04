"""REST capture uses the authorized UOW and real signed evidence path."""

import json
from contextlib import asynccontextmanager
from dataclasses import asdict
from types import SimpleNamespace

from fastapi import FastAPI
import httpx
import pytest

from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.bug_cognitive_closure import router
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from core.application.use_cases.base import ActorContext
from core.ports.permission_policy import set_permission_flag
import test_learning_capture_writer as writer
from test_learning_capture_writer import uow, actor, BOARD

runtime = writer.runtime


@pytest.fixture
async def api(runtime, monkeypatch):
    factory, assembler, store, request = runtime
    principal = ActorContext('owner', 'rest', board_id=BOARD, permissions=actor().permissions)
    monkeypatch.setattr(RESTAdapterContract, 'actor', staticmethod(lambda *args, **kwargs: principal))
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    async def unit():
        async with factory() as session:
            value = uow(session)
            value.commit = session.commit
            try:
                yield value
            finally:
                await session.rollback()
    app.dependency_overrides[get_unit_of_work] = unit
    app.dependency_overrides[require_user] = lambda: 'owner'
    body = asdict(request)
    del body['intent']  # Use the default create intent unless a case supplies one.
    del body['bug_id']
    body['scenario_ids'] = list(body['scenario_ids'])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        yield client, store, principal, body


async def test_rest_context_capture_commit_and_exact_retry(api):
    client, store, _, body = api
    context = await client.get('/api/v1/bugs/bug-context/learning-capture-context', params={'board_id': BOARD})
    assert context.status_code == 200, context.text
    observed = context.json()
    assert observed['contract_version'] == 'learning-capture-context/v1'
    assert observed['scenarios'][0]['authenticated'] is True
    assert await store.enumerate(BOARD) == ()
    body.update(expected_source_digest=observed['source_digest'], expected_source_version=observed['source_policy_version'])
    saved = await client.post('/api/v1/bugs/bug-context/learning-captures', json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()['status'] == 'captured_pending_materialization'
    retry = await client.post('/api/v1/bugs/bug-context/learning-captures', json=body)
    assert retry.status_code == 200 and retry.json() == saved.json()
    record, = await store.enumerate(BOARD)
    assert record.payload['author_id'] == 'owner'


async def test_rest_read_authority_does_not_grant_capture_write(api):
    client, store, principal, body = api
    set_permission_flag(principal.permissions, 'kg.session.commit', False)
    read = await client.get('/api/v1/bugs/bug-context/learning-capture-context', params={'board_id': BOARD})
    assert read.status_code == 200
    denied = await client.post('/api/v1/bugs/bug-context/learning-captures', json=body)
    assert denied.status_code == 403, denied.text
    assert await store.enumerate(BOARD) == ()


@pytest.mark.parametrize('change,status', [('author', 422), ('version', 409), ('digest', 409), ('unknown', 422)])
async def test_rest_rejects_untrusted_authority_or_stale_basis_without_commit(api, change, status):
    client, store, _, body = api
    if change == 'author': body['author_id'] = 'impersonated'
    elif change == 'version': body['expected_source_version'] += 1
    elif change == 'digest': body['expected_source_digest'] = 'f' * 64
    else: body['approved'] = True
    result = await client.post('/api/v1/bugs/bug-context/learning-captures', json=body)
    assert result.status_code == status, result.text
    assert await store.enumerate(BOARD) == ()


async def test_rest_missing_bug_is_not_found_and_internal_failures_do_not_leak_details(api, monkeypatch):
    from core.application.kg_operations import CoreKnowledgeGraphOperations
    client, store, _, _ = api
    missing = await client.get('/api/v1/bugs/missing/learning-capture-context', params={'board_id': BOARD})
    assert missing.status_code == 404 and missing.json()['detail']['code'] == 'bug_not_found'
    async def failed(*args, **kwargs):
        raise RuntimeError('sensitive internal path and provider detail')
    monkeypatch.setattr(CoreKnowledgeGraphOperations, 'get_learning_capture_source', failed)
    result = await client.get('/api/v1/bugs/bug-context/learning-capture-context', params={'board_id': BOARD})
    assert result.status_code == 503
    assert result.json() == {'detail': {'code': 'learning_capture_unavailable'}}
    assert await store.enumerate(BOARD) == ()

async def test_learning_capture_rest_and_native_mcp_share_source_write_and_history(api, runtime, monkeypatch):
    from core.application import learning_candidates
    from core.domain.learning_intent import LearningCreateIntent, LearningReuseIntent
    from core.mcp import server

    client, store, principal, body = api
    factory, _, _, _ = runtime
    agent = SimpleNamespace(agent_id=principal.actor_id, permissions=principal.permissions)

    async def assigned_agent(board_id):
        return agent if board_id == BOARD else None

    @asynccontextmanager
    async def unit(*, actor):
        assert actor.actor_id == principal.actor_id and actor.board_id == BOARD
        async with factory() as session:
            value = uow(session)
            value.commit = session.commit
            try:
                yield value
            finally:
                await session.rollback()

    monkeypatch.setattr(server, '_get_agent_ctx', assigned_agent)
    monkeypatch.setattr(server, 'get_unit_of_work_factory_for_mcp', lambda: unit)
    monkeypatch.setattr(learning_candidates, 'get_kg_registry', lambda: SimpleNamespace(
        ranked_graph_search=None, embedding_provider=None,
    ))
    tools = await server.mcp.get_tools()
    read = tools['okto_pulse_kg_get_learning_capture_context'].fn
    create = tools['okto_pulse_kg_create_learning_capture'].fn
    history = tools['okto_pulse_kg_list_learning_captures'].fn
    bug_id = 'bug-context'
    scope = {'board_id': BOARD, 'bug_id': bug_id}
    capture_url = f'/api/v1/bugs/{bug_id}/learning-captures'
    context_url = f'/api/v1/bugs/{bug_id}/learning-capture-context'

    source = await client.get(context_url, params={'board_id': BOARD})
    assert source.status_code == 200, source.text
    observed = source.json()
    assert observed == json.loads(await read(**scope))
    assert observed['scenarios'][0]['authenticated']

    suggested = await client.get(context_url, params={'board_id': BOARD, 'candidate_query': 'release'})
    assert suggested.status_code == 200, suggested.text
    assert suggested.json() == json.loads(await read(**scope, candidate_query='release'))
    assert suggested.json()['candidates']['status'] == 'unavailable'
    assert await store.enumerate(BOARD) == ()

    body.update(
        expected_source_digest=observed['source_digest'],
        expected_source_version=observed['source_policy_version'],
    )
    first = await client.post(capture_url, json=body)
    assert first.status_code == 200, first.text
    assert first.json() == json.loads(await create(bug_id=bug_id, **body))
    assert first.json()['status'] == 'captured_pending_materialization'

    second_body = {**body, 'capture_id': 'capture-2'}
    second = json.loads(await create(bug_id=bug_id, **second_body, intent=LearningCreateIntent(kind='create')))
    replay = await client.post(capture_url, json={**second_body, 'intent': {'kind': 'create'}})
    assert replay.status_code == 200 and replay.json() == second
    assert second['learning_id'] != first.json()['learning_id']

    denied_intent = LearningReuseIntent(
        kind='reuse', target_node_id='missing-learning', target_generation=0, expected_fingerprint='a' * 64,
        reason='Reuse the selected Learning only',
    )
    third_body = {**body, 'capture_id': 'capture-3'}
    refused = await client.post(capture_url, json={**third_body, 'intent': denied_intent.model_dump()})
    assert refused.status_code == 409, refused.text
    native_error = json.loads(await create(bug_id=bug_id, **third_body, intent=denied_intent))
    assert refused.json()['detail'] == {
        'code': native_error['code'],
        'current_target': native_error['current_target'],
    }
    assert native_error['code'] == 'learning_capture_target_changed'

    seen = set()
    cursor = None
    for _ in range(2):
        params = {'board_id': BOARD, 'limit': 1}
        if cursor is not None:
            params['cursor'] = cursor
        response = await client.get(capture_url, params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        assert page == json.loads(await history(**scope, limit=1, cursor=cursor))
        item, = page['items']
        assert item['capture']['author_id'] == principal.actor_id
        seen.add(item['fingerprint'])
        cursor = page['next_cursor']
    assert cursor is None
    assert seen == {first.json()['fingerprint'], second['fingerprint']}
    assert len(await store.enumerate(BOARD)) == 2
