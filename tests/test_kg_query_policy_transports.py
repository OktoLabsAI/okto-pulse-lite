"""Existing query transports cannot widen an authorized Board's deadline."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pulse_lite.api import kg_routes as kg, kg_exploration as exploration
from core.domain.permissions import ALL_FLAGS
from core.domain.realm import LOCAL_REALM_ID
from test_kg_power_rest_authorization import _actor, _permission_set, BOARD_ID


def test_remaining_time_never_rounds_above_the_board_budget(monkeypatch):
    from pulse_lite.adapters import grafx_query_execution

    monkeypatch.setattr(grafx_query_execution, "time", SimpleNamespace(monotonic=lambda: 1_000_000.0))
    execution = grafx_query_execution.CommunityGraphQueryExecution()
    with execution.scope(BOARD_ID, timeout_ms=800):
        assert execution.remaining(BOARD_ID) == 0.8
        with execution.scope(BOARD_ID, timeout_ms=30000):
            assert execution.remaining(BOARD_ID) == 0.8


@pytest.mark.asyncio
@pytest.mark.parametrize('door', ['cypher', 'search', 'analytics'])
@pytest.mark.parametrize('requested,expected', [(None, 800), (30000, 800), (12, 12)])
async def test_rest_reads_persisted_board_deadline(monkeypatch, door, requested, expected):
    from pulse_lite.adapters.grafx_query_execution import CommunityGraphQueryExecution
    execution = CommunityGraphQueryExecution()
    monkeypatch.setattr(kg, 'resolve_graph_query_execution', lambda: execution)
    actor = _actor(_permission_set({flag: True for flag in ALL_FLAGS}))
    board = SimpleNamespace(id=BOARD_ID, owner_id=actor.actor_id, realm_id=LOCAL_REALM_ID,
                            settings={'kg_query_timeout_ms': 800})
    uow = SimpleNamespace(boards=SimpleNamespace(get=AsyncMock(return_value=board)))
    observed = []
    if door == 'cypher':
        def read(*args, **kwargs):
            assert 0 < execution.remaining(BOARD_ID) <= expected / 1000
            observed.append(kwargs['timeout_ms'])
            assert kwargs['max_rows'] == 200
            return {'rows': []}
        monkeypatch.setattr(kg, 'execute_cypher_read_only', read)
        result = await kg.cypher_query(BOARD_ID, cypher='MATCH (n) RETURN n.id',
                                       timeout_ms=requested, actor=actor, uow=uow)
    else:
        def read_search(board_id, request):
            observed.append(round(request.timeout_seconds * 1000))
            return {'hits': []}

        def read_analytics(board_id, **options):
            observed.append(round(options['timeout_seconds'] * 1000))
            return {'components': []}

        monkeypatch.setattr(exploration, 'get_kg_registry', lambda: SimpleNamespace(
            ranked_graph_search=SimpleNamespace(search=read_search),
            graph_analytics=SimpleNamespace(analyze=read_analytics)))
        timeout = {} if requested is None else {'timeout_seconds': requested / 1000}
        if door == 'search':
            body = exploration.SearchRequest(node_type='Decision', query='query', **timeout)
            result = await exploration.search(BOARD_ID, body, actor=actor, uow=uow)
        else:
            body = exploration.AnalyticsRequest(node_types=['Decision'], algorithm='cycles', **timeout)
            result = await exploration.analyze_graph(BOARD_ID, body, actor=actor, uow=uow)
    assert isinstance(result, dict), result
    assert observed == [expected]
    uow.boards.get.assert_awaited_once_with(BOARD_ID)
