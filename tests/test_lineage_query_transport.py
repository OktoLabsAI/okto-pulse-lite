from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pulse_lite.api import analytics
from pulse_lite.adapters.lite_operational_resources import operational_resources, read_operational_resource
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from pulse_lite.inbound.lite_mcp_context import read_board_context
from pulse_lite.inbound.lite_mcp_read import read_entity, read_guide, read_lineage
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.kg.interfaces.graph_errors import GraphQueryTimeout
from core.ports.lineage_query import LineageSnapshot, LineageNode, LineageRelation
from core.ports.traceability import TraceabilityReadError
from core.services.lineage_query import project_lineage

URL = '/boards/board/lineage'
FLAGS = ['board.read','spec.entity.read','card.entity.read','ideation.entity.read',
    'refinement.entity.read','story.entity.read','amendment.revision.read']


@pytest_asyncio.fixture
async def api(monkeypatch):
    actor = ActorContext('agent','mcp',actor_kind='agent',realm_id='local',board_id='board',permissions=list(FLAGS))
    monkeypatch.setattr(RESTAdapterContract,'actor',lambda *args,**kwargs:actor)
    board = SimpleNamespace(id='board',owner_id='owner',realm_id='local',settings={'kg_query_timeout_ms':700})
    calls = []
    async def aggregate(query,**options):
        calls.append((query,options))
        snapshot = LineageSnapshot('board',query.subject_ref,query.actor_scope_ref,'revision',datetime.now(timezone.utc),
            tuple(LineageNode(f'spec:{i}','spec',f'Spec {i}','validated') for i in range(6)),
            tuple(LineageRelation(f'spec:{i}',f'spec:{i+1}','precedes',f'dependency:{i}') for i in range(5)),True)
        return project_lineage(query,snapshot)
    operation = AsyncMock(side_effect=aggregate)
    uow = SimpleNamespace(boards=SimpleNamespace(get=AsyncMock(return_value=board)),
        services=SimpleNamespace(analytics=SimpleNamespace(lineage=operation)))
    app = FastAPI(); app.include_router(analytics.router)
    app.dependency_overrides[require_user] = lambda:'user'
    app.dependency_overrides[get_unit_of_work] = lambda:uow
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
        yield SimpleNamespace(client=client,actor=actor,operation=operation,calls=calls,uow=uow)


@pytest.mark.asyncio
async def test_partial_expansion_and_pages_keep_global_counts_and_policy(api):
    response = await api.client.get(URL,params={'subject_ref':'spec:0','limit':1,'timeout_ms':30000})
    assert response.status_code == 200,response.text
    first = response.json()
    assert api.calls[0][1] == {'timeout_ms':700}
    assert first['frontier_refs'] == ['spec:4']
    second = await api.client.get(URL,params={'subject_ref':'spec:0','limit':1,'cursor':first['next_cursor']})
    assert second.status_code == 200,second.text
    assert second.json()['counts'] == first['counts']
    expanded = await api.client.get(URL,params={'subject_ref':'spec:0','max_depth':8})
    assert expanded.json()['counts']['reached_targets'] == 5
    assert expanded.json()['projection_freshness']['state'] == 'unknown'


@pytest.mark.asyncio
@pytest.mark.parametrize('flag',FLAGS)
async def test_grants_precede_source_aggregation(api,flag):
    api.actor.permissions.remove(flag)
    assert (await api.client.get(URL,params={'subject_ref':'spec:0'})).status_code == 403
    api.operation.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(('error','status','code'),[
    (ValueError('lineage_cursor_invalid'),400,'lineage_cursor_invalid'),
    (ValueError('lineage_cursor_stale'),409,'lineage_cursor_stale'),
    (ValueError('lineage_source_changed'),409,'lineage_source_changed'),
    (ValueError('lineage_source_node_bound'),409,'lineage_source_node_bound'),
    (ValueError('secret invalid source'),503,'lineage_unavailable'),
    (GraphQueryTimeout('secret query'),504,'graph_query_timeout'),
    (TraceabilityReadError('secret','secret',status_code=404),404,'lineage_subject_not_found'),
])
async def test_failures_are_sanitized_not_empty_success(api,error,status,code):
    api.operation.side_effect = error
    response = await api.client.get(URL,params={'subject_ref':'spec:0'})
    assert response.status_code == status
    assert response.json()['detail']['code'] == code
    assert 'secret' not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize('params',[{'limit':1001},{'max_depth':33},{'subject_ref':'spec:s:fr:x'}])
async def test_closed_bounds_precede_aggregation(api,params):
    assert (await api.client.get(URL,params={'subject_ref':'spec:0',**params})).status_code == 422
    api.operation.assert_not_called()


def _output_validator():
    from jsonschema import Draft202012Validator

    path = Path(__file__).resolve().parents[1] / "contracts/migration/pulse_read.output.schema.json"
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.asyncio
async def test_lite_read_lineage_preserves_rest_page_and_relation_direction(api):
    rest = await api.client.get(URL, params={"subject_ref": "spec:0", "limit": 1})
    assert rest.status_code == 200
    result = await read_lineage(
        board_id="board", target_id="spec:0", actor=api.actor, uow=api.uow, limit=1,
    )
    _output_validator().validate(result)
    graph = result["result"]
    rest_graph = rest.json()
    for key in ("scope", "counts", "items", "next_cursor"):
        assert graph[key] == rest_graph[key]
    assert graph["items"][0]["path"] == [{
        "source_ref": "spec:0", "target_ref": "spec:1",
        "relation": "precedes", "provenance_ref": "dependency:0", "direction": "outgoing",
    }]
    assert result["revision"] == graph["projection_freshness"]["source_checkpoint"]
    assert result["provenance"] == [{"type": "spec", "id": "0"}]
    second = await read_lineage(
        board_id="board", target_id="spec:0", actor=api.actor, uow=api.uow,
        limit=1, cursor=graph["next_cursor"],
    )
    assert second["result"]["items"][0]["subject_ref"] == "spec:2"


@pytest.mark.asyncio
async def test_lite_read_guides_uses_same_versioned_content_with_board_access(api):
    validator = _output_validator()
    for guide in operational_resources():
        result = await read_guide(board_id="board", target_id=guide.uri, actor=api.actor, uow=api.uow)
        validator.validate(result)
        assert result["result"] == read_operational_resource(guide.uri)
        assert result["revision"] == guide.version

    with pytest.raises(EntityNotFoundError):
        await read_guide(board_id="another-board", target_id=guide.uri, actor=api.actor, uow=api.uow)

    api.actor.permissions.remove("board.read")
    with pytest.raises(PermissionDeniedError):
        await read_guide(board_id="board", target_id=guide.uri, actor=api.actor, uow=api.uow)


@pytest.mark.asyncio
async def test_lite_board_context_preserves_effective_policies_and_exact_resource_revisions(api):
    api.actor.permissions.append("design_system.board_link.read")
    board = await api.uow.boards.get("board")
    board.settings.update(allow_agent_self_answering=False, reviewer_separation_mode="enforce")
    api.uow.begin_consistent_read = AsyncMock()
    api.uow.services.design_systems = SimpleNamespace(
        get_board_effective_design_system=AsyncMock(return_value={
            "source": "board_link", "design_system_id": "design", "version": 2,
            "pinned_version": 2, "catalog_version": 3, "version_is_current": False,
            "title": "Interface definitions", "status": "active", "scope": "global",
            "exists": True, "gate_mode": "blocking",
        }),
    )
    guidelines = [
        {
            "guideline": {
                "id": f"guide-{index}", "version": index,
                "title": "Write clear actions", "content": "Match the user workflow.",
                "revision_id": f"exact-r{index}", "revision_digest": str(index) * 64,
            },
            "scope": "global", "source_kind": "native", "priority": index,
            "binding_revision": 5, "enforcement": "blocking",
        }
        for index in (1, 2)
    ]
    api.uow.services.guidelines = SimpleNamespace(
        get_board_guidelines=AsyncMock(return_value=guidelines),
    )
    arguments = {"board_id": "board", "actor": api.actor, "uow": api.uow, "limit": 1}
    first = await read_board_context(**arguments)
    _output_validator().validate(first)
    document = first["result"]
    assert document["policy"]["allow_agent_self_answering"] is True
    assert document["policy"]["reviewer_separation_mode"] == "warn"
    assert document["design_system"]["effective"]["pinned_version"] == 2
    assert document["design_system"]["effective"]["catalog_version"] == 3
    assert document["design_system"]["mandate"] is True
    guideline = document["effective_guidelines"][0]
    assert guideline["content_ref"] == "exact-r1"
    assert guideline["content_sha256"] == sha256(b"Match the user workflow.").hexdigest()
    cursor = document["next_cursor"]
    second = await read_board_context(**arguments, cursor=cursor)
    _output_validator().validate(second)
    assert second["revision"] == first["revision"]
    assert second["result"]["effective_guidelines"][0]["content_ref"] == "exact-r2"
    assert second["result"]["next_cursor"] is None

    guidelines[1]["guideline"]["content"] = "A new revision changed the workflow."
    with pytest.raises(ValueError, match="context_cursor_stale"):
        await read_board_context(**arguments, cursor=cursor)
    api.actor.permissions.remove("design_system.board_link.read")
    with pytest.raises(PermissionDeniedError):
        await read_board_context(**arguments)


@pytest.mark.asyncio
async def test_lite_entity_reads_use_bounded_board_and_story_projections(api):
    now = datetime.now(timezone.utc)
    board = await api.uow.boards.get("board")
    board.name, board.description, board.created_at, board.updated_at = "Read board", None, now, now
    api.uow.begin_consistent_read = AsyncMock()
    story = SimpleNamespace(
        id="story-1", board_id="board", topic_id="topic-1", title="Deliver current results",
        description="Explain the active result.", actor=None, goal=None, benefit=None, labels=[],
        status="draft", assignee_id=None, created_by="owner", created_at=now, updated_at=now,
        topic=SimpleNamespace(id="topic-1", board_id="board", name="Delivery", description=None,
                              created_by="owner", created_at=now, updated_at=now),
    )
    api.uow.services.stories = SimpleNamespace(get_story=AsyncMock(return_value=story))
    scope = {"board_id": "board", "actor": api.actor, "uow": api.uow}
    validator = _output_validator()

    board_read = await read_entity(**scope, target_type="board", target_id=None)
    validator.validate(board_read)
    assert board_read["result"]["name"] == "Read board"
    assert set(board_read["result"]).isdisjoint({"agents", "cards"})

    arguments = {**scope, "target_type": "story", "target_id": story.id}
    summary = await read_entity(**arguments)
    full = await read_entity(**arguments, profile="full")
    validator.validate(summary)
    validator.validate(full)
    assert summary["revision"] == full["revision"] == now.isoformat()
    assert "topic" not in summary["result"]
    assert full["result"]["topic"]["name"] == "Delivery"
    story.board_id = "unrelated-board"
    with pytest.raises(EntityNotFoundError):
        await read_entity(**arguments)
