"""U2/UV07: accepted native lint is required; its findings remain advisory."""
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import (
    ActivityLog, Board, DomainEventRow, QualityAssessmentReceiptRow,
    Spec, SpecHistory, SpecValidationOperationReceiptRow,
)
from pulse_lite.adapters.sqlalchemy_quality_assessment import (
    CommunitySqlAlchemyQualityAssessmentPreflightReader,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from core.application.use_cases.base import ActorContext
from core.application.use_cases.quality_assessment import (
    GetRequirementLintPreflightCommand, GetRequirementLintPreflightUseCase,
    RecordRequirementLintCommand, RecordRequirementLintUseCase,
)
from core.domain.quality_assessment import (
    FindingAnchorType, FindingSeverity, UnboundFindingAnchor, UnboundQualityFindingDraft,
)
from core.domain.realm import RealmScope
from core.domain.spec_planning import SpecPlanningManifest
from core.mcp import server
from core.ports import relational_application
from core.services.main import SpecService
from test_spec_validation_native_gate import (
    db_factory, USER_ID, ACTOR, _decomposition_submit_data as decomposition_payload,
    _seed_native_checklist_board, _canonical_submit_data,
)
from test_spec_validation_lifecycle_gate import _new_spec

__all__ = ['db_factory']
_NATIVE_LINT_GATE = SpecService._enforce_spec_requirement_lint_gate


async def current_manifest(db, spec_id):
    from pulse_lite.adapters.sqlalchemy_spec_planning_manifest import CommunitySpecPlanningManifest
    spec = await db.get(Spec, spec_id)
    manifest, = await CommunitySpecPlanningManifest(db, RealmScope.local()).read_many(
        board_id=spec.board_id, spec_ids=(spec_id,),
    )
    return manifest.model_dump(mode='json')


def _validation_payload():
    return {**_canonical_submit_data(), 'pinpoints': [],
            'expected_validation_edition': 1, 'expected_head_revision': 0}


@pytest_asyncio.fixture
async def composition_client(db_factory, monkeypatch, request):
    from pulse_lite.api import specs, allowed_transitions, auth_deps, boards, cards
    from core.ports.authentication import Principal
    from core.ports.permission_policy import registered_permission_flags
    # The reusable fixture bypasses lint for unrelated gate cases. This suite
    # restores the actual requirement-lint predicate before doing any work.
    monkeypatch.setattr(SpecService, '_enforce_spec_requirement_lint_gate', _NATIVE_LINT_GATE)
    relational_application.register_relational_application_adapter(
        CommunityRelationalApplicationAdapter(),
    )
    board_id, spec_id = 'planning-native-board', 'planning-native-spec'
    source_status = getattr(request, 'param', 'approved')
    async with db_factory() as db:
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            db.add(Board(id=board_id, realm_id='local', name='Native planning parity', owner_id=USER_ID,
                         settings={'require_spec_validation': True}))
            db.add(_new_spec(id=spec_id, board_id=board_id, title='Native mock planning',
                            created_by=USER_ID, status='approved' if source_status == 'approved' else 'draft',
                            version=1, edition=1,
                            functional_requirements=[], business_rules=[], technical_requirements=[],
                            acceptance_criteria=[], test_scenarios=[], api_contracts=[],
                            integration_requirements=[], observability_requirements=[], decisions=[]))
            await db.flush()
            await _seed_native_checklist_board(db, board_id)
            await uow.commit()

    @asynccontextmanager
    async def uow_factory(*, actor, realm_scope=None):
        async with db_factory() as db:
            async with CommunityUnitOfWork(db, actor=actor, realm_scope=realm_scope or RealmScope.local()) as uow:
                yield uow

    async def uow_dependency():
        async with uow_factory(actor=ACTOR) as uow:
            yield uow

    app = FastAPI()
    app.include_router(specs.router, prefix='/api/v1')
    app.include_router(allowed_transitions.router, prefix='/api/v1')
    app.include_router(boards.router, prefix='/api/v1/boards')
    app.include_router(cards.router, prefix='/api/v1/cards')
    app.dependency_overrides[auth_deps.require_principal] = lambda: Principal(
        subject=USER_ID, realm_id='local', actor_kind='human',
        claims={"permissions": registered_permission_flags()},
    )
    app.dependency_overrides[auth_deps.require_user] = lambda: USER_ID
    app.dependency_overrides[auth_deps.get_realm_id] = lambda: 'local'
    app.dependency_overrides[specs.get_unit_of_work] = uow_dependency
    app.dependency_overrides[specs.get_read_unit_of_work] = uow_dependency
    monkeypatch.setattr(server, 'get_unit_of_work_factory_for_mcp', lambda: uow_factory)
    with TestClient(app) as client:
        if source_status == 'review':
            response = client.post(f'/api/v1/specs/{spec_id}/move', json={'status': 'review'})
            assert response.status_code == 200, response.text
        yield client, spec_id, None


async def _record_lint(db_factory, board_id, spec_id, *, findings, reviewer_id=USER_ID):
    """Use the public coordinator with real preflight, authority, CAS and commit."""
    actor = ActorContext(reviewer_id, 'rest', board_id=board_id, actor_kind='human',
                         realm_scope=RealmScope.local())
    reader = CommunitySqlAlchemyQualityAssessmentPreflightReader(db_factory)
    preflight = await GetRequirementLintPreflightUseCase(preflight_reader=reader).execute(
        GetRequirementLintPreflightCommand(spec_id), actor=actor,
    )

    @asynccontextmanager
    async def uow_factory(*, realm_scope, actor):
        async with db_factory() as db:
            async with CommunityUnitOfWork(db, actor=actor, realm_scope=realm_scope) as uow:
                yield uow

    return await RecordRequirementLintUseCase(preflight_reader=reader, uow_factory=uow_factory).execute(
        RecordRequirementLintCommand(
            board_id=board_id, spec_id=spec_id, idempotency_key='native-lint-parity',
            expected_subject_version=preflight.submission_fence.expected_subject_version,
            expected_subject_edition=preflight.subject_edition,
            expected_head_revision=preflight.submission_fence.expected_head_revision,
            ruleset_digest=preflight.ruleset_digest, score=len(findings),
            summary='External mock review of this planning edition.', findings=findings,
        ), actor=actor,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize('surface', ['rest', 'mcp'])
@pytest.mark.parametrize('quality_enabled', [True, False])
@pytest.mark.parametrize('lint', ['missing', 'accepted_clean', 'accepted_findings'])
@pytest.mark.parametrize('composition_client', ['review', 'approved'], indirect=True)
async def test_native_lint_readiness_and_public_promotions(
    composition_client, db_factory, monkeypatch, surface, quality_enabled, lint,
):
    client, spec_id, _ = composition_client
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        board_id = spec.board_id
        board = await db.get(Board, board_id)
        board.settings = {**board.settings, 'require_spec_validation': quality_enabled}
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            await SpecService(db).submit_spec_evaluation(
                spec_id, USER_ID, 'Planning reviewer', decomposition_payload(),
            )
            await uow.commit()

    findings = () if lint != 'accepted_findings' else (UnboundQualityFindingDraft(
        finding_key='mock-scope-clarity', category_code='functional_scope_behavior',
        severity=FindingSeverity.HIGH, confidence=0.95, deterministic=False,
        title='Clarify the mock objective', detail='The mock plan has no stated observable objective.',
        remediation='State the intended observable behavior.',
        anchor=UnboundFindingAnchor(FindingAnchorType.WHOLE_ARTIFACT),
    ),)
    accepted = await _record_lint(db_factory, board_id, spec_id, findings=findings) if lint != 'missing' else None

    async def persisted():
        async with db_factory() as db:
            row = await db.get(Spec, spec_id)
            return (row.status.value, row.version, row.edition, row.validations, row.evaluations,
                    [(await db.execute(select(func.count()).select_from(model))).scalar_one()
                     for model in (ActivityLog, DomainEventRow, SpecHistory, SpecValidationOperationReceiptRow,
                                   QualityAssessmentReceiptRow)])

    before = await persisted()
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        board = await db.get(Board, board_id)
        summary = await SpecService(db).get_planning_readiness(
            spec, board, can_read=lambda _: True, can_act=lambda _: True,
        )
        component = next(item for item in summary.components if item.key == 'requirement_lint')
        blocked = quality_enabled and lint == 'missing'
        assert component.state == ('blocked' if blocked else 'ready'), component
        assert component.mode == ('blocking' if quality_enabled else 'off')
        if accepted and quality_enabled:
            assert component.result_ids == (accepted.receipt_id,)
        payload = {**_validation_payload(), 'expected_spec_version': spec.version,
                   'expected_planning_manifest': await current_manifest(db, spec_id),
                   'idempotency_key': 'lint-parity-conclusion'}

    preview = client.get(f'/api/v1/boards/{board_id}/allowed-transitions', params={
        'entity_type': 'spec', 'entity_id': spec_id,
    })
    assert preview.status_code == 200, preview.text
    transition = next(item for item in preview.json()['allowed_transitions'] if item['to_status'] == 'validated')
    expected_gate = 'spec_validation_gate_required' if before[0] == 'review' else 'spec_validation_required'
    assert (expected_gate in transition['blocked_reason']) if quality_enabled else transition['blocked_reason'] is None
    assert await persisted() == before

    if surface == 'rest':
        response = client.post(
            f'/api/v1/specs/{spec_id}/validation' if quality_enabled else f'/api/v1/specs/{spec_id}/move',
            json=payload if quality_enabled else {'status': 'validated'},
        )
        if blocked:
            assert response.status_code == 409, response.text
            assert 'requirement_lint_required' in response.text
        else:
            assert response.status_code == (201 if quality_enabled else 200), response.text
    else:
        monkeypatch.setattr(server, '_get_agent_ctx', AsyncMock(return_value=SimpleNamespace(
            agent_id=USER_ID, agent_name='Lint parity reviewer', realm_id='local',
            permissions=['spec.read', 'spec.update', 'spec.entity.read', 'spec.entity.edit_fields',
                         f'spec.interact_in.{before[0]}', 'spec.validation.submit',
                         f'spec.move.{before[0]}_to_validated'],
        )))
        if quality_enabled:
            tool = await server.mcp.get_tool('okto_pulse_submit_spec_validation')
            result = json.loads(await tool.fn(board_id=board_id, spec_id=spec_id, **{
                **payload, 'expected_planning_manifest': SpecPlanningManifest.model_validate(payload['expected_planning_manifest']),
            }))
        else:
            tool = await server.mcp.get_tool('okto_pulse_move_spec')
            result = json.loads(await tool.fn(board_id=board_id, spec_id=spec_id, status='validated'))
        if blocked:
            assert result['code'] == 'requirement_lint_required', result
        elif quality_enabled:
            assert result['planning_result'] == 'ready' and result['spec_status'] == 'validated', result
        else:
            assert result['success'] is True and result['to_status'] == 'validated', result

    after = await persisted()
    if blocked:
        assert after == before
    else:
        assert after[0] == 'validated'
        assert after[4] == before[4]  # original decomposition is reused
        assert len(after[3] or []) == int(quality_enabled)
        assert after[5][-1] == before[5][-1]  # conclusion never rewrites the lint evidence


@pytest.mark.asyncio
@pytest.mark.parametrize("composition_client", ["review", "approved"], indirect=True)
async def test_edited_board_thresholds_govern_native_validation_and_preserve_its_history(
    composition_client, db_factory,
):
    client, spec_id, _ = composition_client
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        board_id, initial_status = spec.board_id, spec.status.value
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            await SpecService(db).submit_spec_evaluation(
                spec_id, USER_ID, "Planning reviewer", decomposition_payload(),
            )
            await uow.commit()
    await _record_lint(db_factory, board_id, spec_id, findings=())

    board_path = f"/api/v1/boards/{board_id}"
    spec_path = f"/api/v1/specs/{spec_id}"
    strict = {
        "min_spec_confidence": 89,
        "min_spec_clarity": 84,
        "min_spec_assertiveness": 85,
        "min_spec_decidability": 83,
        "max_spec_ambiguity": 20,
    }
    permissive = {
        "min_spec_confidence": 88,
        "min_spec_clarity": 83,
        "min_spec_assertiveness": 84,
        "min_spec_decidability": 82,
        "max_spec_ambiguity": 21,
    }
    scores = {
        **_validation_payload(),
        "confidence": 88, "clarity": 83, "assertiveness": 84, "decidability": 82,
        "ambiguity": 21,
    }
    outcomes = []
    for head, thresholds in enumerate((strict, permissive)):
        saved = client.patch(board_path, json={"settings": thresholds})
        assert saved.status_code == 200, saved.text
        persisted_board = client.get(board_path)
        assert persisted_board.status_code == 200, persisted_board.text
        settings = persisted_board.json()["settings"]
        assert settings["require_spec_validation"] is True
        assert {key: settings[key] for key in thresholds} == thresholds
        async with db_factory() as db:
            spec = await db.get(Spec, spec_id)
            request = {
                **scores,
                "expected_validation_edition": spec.edition,
                "expected_spec_version": spec.version,
                "expected_planning_manifest": await current_manifest(db, spec_id),
                "expected_head_revision": head,
                "idempotency_key": f"edited-board-thresholds-{head}",
            }
        response = client.post(f"{spec_path}/validation", json=request)
        assert response.status_code == 201, response.text
        outcomes.append(response.json())

    rejected, accepted = outcomes
    assert rejected["outcome"] == "failed"
    assert rejected["spec_status"] == initial_status
    assert rejected["planning_blockers"] == ["spec_validation_failed"]
    assert accepted["outcome"] == "success"
    assert accepted["spec_status"] == "validated"
    assert rejected["validation_edition"] == accepted["validation_edition"]
    history = client.get(f"{spec_path}/validations")
    assert history.status_code == 200, history.text
    previous, current = sorted(history.json()["validations"], key=lambda record: record["head_revision"])
    assert previous["validation_id"] == rejected["validation_id"] and previous["head_revision"] == 1
    assert previous["resolved_thresholds"] == strict
    assert previous["threshold_violations"] == [
        "confidence 88 < min 89",
        "clarity 83 < min 84",
        "assertiveness 84 < min 85",
        "decidability 82 < min 83",
        "ambiguity 21 > max 20",
    ]
    assert current["validation_id"] == accepted["validation_id"] and current["head_revision"] == 2
    assert current["resolved_thresholds"] == permissive
    assert current["threshold_violations"] == []
    assert not previous["is_current"] and current["is_current"]
