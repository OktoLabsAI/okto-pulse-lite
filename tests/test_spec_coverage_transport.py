from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pulse_lite.api import analytics
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.domain.delivery_evidence import DeliveryScope, DeliveryEvidenceSnapshot, DeliveryObligation, DeliveryBinding
from core.domain.delivery_inventory import COLLECTIONS
from core.domain.effective_delivery_coverage import EffectiveDeliveryContext
from core.domain.effective_delivery_inventory import EffectiveDeliveryInventory, EffectiveDeliveryObligation
from core.domain.implementation_responsibility import ImplementationResponsibilityPlan, RequirementContribution
from core.kg.interfaces.graph_errors import GraphCorruption, GraphQueryTimeout
from core.ports.spec_coverage_query import SpecCoverageSnapshot, SpecCoverageGraphFacts
from core.services.spec_coverage_query import project_spec_coverage
from core.services.spec_coverage_graph import build_spec_coverage_graph_scope

URL = '/boards/board/specs/spec/coverage'
FLAGS = ['board.read', 'spec.entity.read', 'card.entity.read', 'spec.tests.read',
    'spec.integration_requirements.read', 'spec.observability_requirements.read']


@pytest_asyncio.fixture
async def api(monkeypatch):
    actor = ActorContext('agent', 'mcp', actor_kind='agent', realm_id='local', board_id='board',
        permissions=[*FLAGS, 'code_traceability.evidence.read'])
    monkeypatch.setattr(RESTAdapterContract, 'actor', lambda *args, **kwargs: actor)
    board = SimpleNamespace(id='board', owner_id='owner', realm_id='local', settings={'kg_query_timeout_ms': 700})
    calls = []
    graph_state = SimpleNamespace(generation=None)
    async def aggregate(query, **options):
        calls.append((query, options))
        scope = DeliveryScope(query.board_id, query.spec_id, 1)
        spec = SimpleNamespace(id=query.spec_id, board_id=query.board_id, edition=1, test_scenarios=[],
            **{field: [] for _, field in COLLECTIONS})
        proof = DeliveryEvidenceSnapshot(scope, tuple(DeliveryObligation(DeliveryBinding(f'fr:{i}', 'a' * 64), f'Requirement {i}')
            for i in range(2)), complete=True)
        contribution = RequirementContribution(
            "task", "direct", "selected_criteria", ("ac",), None, (), "b" * 64,
        )
        inventory = EffectiveDeliveryInventory(
            tuple(EffectiveDeliveryObligation(row.binding, "fr", (contribution,), ())
                  for row in proof.obligations),
            ImplementationResponsibilityPlan((), True, ()), True, (),
        )
        proof = replace(proof, effective_context=EffectiveDeliveryContext(
            inventory, (), (), frozenset({"automated_test"}),
            # The fixture declares an empty scenario collection above. None
            # means an unreadable population and must not be reported as zero.
            required_scenarios=(),
        ))
        facts = SpecCoverageSnapshot(scope, query.actor_scope_ref, 'revision', datetime.now(timezone.utc), spec, (), True, proof)
        if not query.read_delivery:
            facts = replace(facts, delivery=None, delivery_state='restricted')
        if graph_state.generation is not None:
            graph_scope = build_spec_coverage_graph_scope(facts)
            facts = replace(facts, graph_scope=graph_scope, graph=SpecCoverageGraphFacts(
                graph_scope.nodes, graph_scope.relations, graph_state.generation))
        return project_spec_coverage(query, facts)
    operation = AsyncMock(side_effect=aggregate)
    uow = SimpleNamespace(boards=SimpleNamespace(get=AsyncMock(return_value=board)),
        services=SimpleNamespace(analytics=SimpleNamespace(spec_coverage=operation)))
    app = FastAPI()
    app.include_router(analytics.router)
    app.dependency_overrides[require_user] = lambda: 'user'
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        yield SimpleNamespace(client=client, actor=actor, board=board, operation=operation, calls=calls, graph_state=graph_state)


@pytest.mark.asyncio
async def test_shared_authority_typed_response_pagination_and_policy(api):
    response = await api.client.get(URL, params={'limit': 1, 'timeout_ms': 30000})
    assert response.status_code == 200, response.text
    first = response.json()
    assert api.calls[0][1]['timeout_ms'] == 700
    assert api.calls[0][1]['deadline'] > 0
    assert api.calls[0][0].graph_mode == 'summary'
    assert first['authority'] == 'informational'
    assert first['delivery']['counts']['verification_proven'] == 0
    second = await api.client.get(URL, params={'limit': 1, 'cursor': first['next_cursor']})
    assert second.status_code == 200, second.text
    assert second.json()['delivery']['counts']['obligations'] == 2
    assert second.json()['items'][0]['obligation_ref'] != first['items'][0]['obligation_ref']


@pytest.mark.asyncio
async def test_planning_request_does_not_ask_for_delivery_proof(api):
    response = await api.client.get(URL, params={'include_graph': 'false', 'include_delivery': 'false'})
    assert response.status_code == 200, response.text
    assert not api.calls[0][0].read_delivery
    assert not api.calls[0][0].read_graph
    assert response.json()['structure']['complete_for_scope']
    assert response.json()['delivery']['counts']['obligations'] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(('params', 'status', 'reads'), [
    ({}, 200, 2),
    ({'cursor': 'spec-coverage-v1:' + 'a' * 64 + ':1'}, 409, 1),
    ({'graph_mode': 'detail'}, 409, 1),
])
async def test_source_change_retries_only_the_initial_summary(api, params, status, reads):
    aggregate = api.operation.side_effect

    async def read(query, **options):
        if api.operation.await_count == 1:
            raise ValueError('spec_coverage_source_changed')
        return await aggregate(query, **options)

    api.operation.side_effect = read
    response = await api.client.get(URL, params=params)
    assert response.status_code == status, response.text
    assert api.operation.await_count == reads
    if reads == 2:
        first, second = api.operation.await_args_list
        assert first == second
        assert response.json()['structure']['complete_for_scope']


@pytest.mark.asyncio
async def test_detail_mode_is_explicit_and_cannot_reuse_summary_cursor(api):
    first = (await api.client.get(URL, params={'limit': 1})).json()
    stale = await api.client.get(URL, params={'limit': 1,
        'cursor': first['next_cursor'], 'graph_mode': 'detail'})
    assert stale.status_code == 409
    detail = await api.client.get(URL, params={'graph_mode': 'detail'})
    assert detail.status_code == 200
    assert api.calls[-1][0].graph_mode == 'detail'


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['all', '', 'Summary'])
async def test_invalid_graph_mode_never_reaches_authorized_query(api, mode):
    assert (await api.client.get(URL, params={'graph_mode': mode})).status_code == 422
    api.operation.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('flag', FLAGS)
async def test_each_source_grant_precedes_aggregation(api, flag):
    api.actor.permissions.remove(flag)
    assert (await api.client.get(URL)).status_code == 403
    api.operation.assert_not_called()


@pytest.mark.asyncio
async def test_proof_grant_is_optional_and_cannot_be_enabled_by_query(api):
    api.actor.permissions.remove('code_traceability.evidence.read')
    result = (await api.client.get(URL, params={'read_delivery': True})).json()
    assert result['delivery']['state'] == 'restricted'
    assert all(value is None for value in result['delivery']['counts'].values())


@pytest.mark.asyncio
async def test_planning_summary_can_skip_the_optional_graph(api):
    api.actor.permissions.append('kg.query.related_context')
    result = await api.client.get(URL, params={'include_graph': 'false'})
    assert result.status_code == 200, result.text
    assert api.calls[0][0].read_graph is False
    assert result.json()['structure']['complete_for_scope']
    detail = await api.client.get(URL, params={'graph_mode': 'detail'})
    assert detail.status_code == 200, detail.text
    assert api.calls[1][0].read_graph is True


@pytest.mark.asyncio
@pytest.mark.parametrize(('error','status','code'), [
    (ValueError('spec_coverage_cursor_invalid'),400,'spec_coverage_cursor_invalid'),
    (ValueError('spec_coverage_cursor_stale'),409,'spec_coverage_cursor_stale'),
    (ValueError('spec_coverage_source_changed'),409,'spec_coverage_source_changed'),
    (ValueError('spec_coverage_graph_scope_mismatch'),503,'spec_coverage_unavailable'),
    (GraphCorruption('secret path'),503,'spec_coverage_unavailable'),
    (GraphQueryTimeout('secret query'),504,'graph_query_timeout'),
    (EntityNotFoundError('spec','secret'),404,'spec_not_found'),
])
async def test_failures_never_expose_native_details_or_become_empty_success(api,error,status,code):
    api.operation.side_effect = error
    response = await api.client.get(URL)
    assert response.status_code == status
    assert response.json()['detail']['code'] == code
    assert 'secret' not in response.text

@pytest.mark.asyncio
async def test_generation_change_alone_rejects_cursor_without_mixing_pages(api):
    api.actor.permissions.append("kg.query.related_context")
    api.graph_state.generation = "generation-a"
    first_response = await api.client.get(URL, params={"limit": 1})
    assert first_response.status_code == 200, first_response.text
    first = first_response.json()
    assert first["next_cursor"]
    params = {"limit": 1, "cursor": first["next_cursor"]}
    assert (await api.client.get(URL, params=params)).status_code == 200
    api.graph_state.generation = "generation-b"
    stale = await api.client.get(URL, params=params)
    assert stale.status_code == 409, stale.text
    assert stale.json()["detail"]["code"] == "spec_coverage_cursor_stale"
    assert "items" not in stale.json()
    restarted = await api.client.get(URL, params={"limit": 1})
    assert restarted.status_code == 200, restarted.text
    assert restarted.json()["projection_freshness"]["graph_generation"] == "generation-b"
