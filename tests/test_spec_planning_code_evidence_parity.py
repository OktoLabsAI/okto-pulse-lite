"""U2/UV09/22: native projection integrity survives skips and public writers."""
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from fastmcp import Client
import pytest

from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_code_traceability import CommunitySqlAlchemyCodeTraceabilityStore
from pulse_lite.adapters.sqlalchemy_models import Board, Card, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.config import CommunitySettings
from core.application.use_cases.base import ActorContext
from core.domain.code_traceability import (
    CODE_TRACEABILITY_CONTEXT_COLLECTION_LIMITS,
    CodeInvestigationCurrentnessUnknown, CodeTraceabilityContractError,
    CodeTraceabilityOmittedContent, CodeTraceabilitySubjectType, DeliveryContext,
)
from core.domain.enums import SpecStatus
from core.domain.realm import RealmScope
from core.ports.permission_policy import registered_permission_flags
from core.services import main as main_services
from core.services.code_traceability_gate import (
    CodeTraceabilityGateEvaluator,
    CodeTraceabilityProjectionService,
)
from core.services.main import SpecService, evaluate_code_traceability_transition
from test_code_traceability_kg_rebuild_e2e import seed_complete_traceability_source
from test_spec_planning_lint_parity import (
    composition_client, db_factory, current_manifest, _validation_payload, _record_lint,
)
from test_spec_planning_resource_parity import _promote, _state
from test_spec_validation_native_gate import ACTOR, USER_ID, _decomposition_submit_data

__all__ = ['composition_client', 'db_factory']


def _register_live_adapters(tmp_path):
    register_community_relational_effects(settings=CommunitySettings(
        data_dir=str(tmp_path / 'data'), kg_base_dir=str(tmp_path / 'kg'), kg_embedding_mode='stub',
    ))


@pytest.mark.asyncio
async def test_lite_spec_exposes_native_structure_and_code_evidence_writes(composition_client, db_factory, tmp_path):
    _register_live_adapters(tmp_path)
    _, spec_id, _ = composition_client
    async with db_factory.begin() as db:
        spec = await db.get(Spec, spec_id)
        board_id = spec.board_id
        spec.status = SpecStatus.DRAFT
        spec.functional_requirements = [{'id': 'fr-1', 'text': 'Use the module.'}]
        db.add(Card(id='trace-card', board_id=board_id, spec_id=spec_id, created_by=USER_ID,
                    title='Inspect module', status='not_started', card_type='normal'))
        await db.flush()
        await seed_complete_traceability_source(
            db, board_id=board_id, spec_id=spec_id, card_id='trace-card', include_parents=False,
            now=datetime.now(timezone.utc), link_spec_version=spec.version + 1,
            delivery_context=DeliveryContext(spec.delivery_context),
        )
        spec.version += 1

    async def resolve_actor(requested_board):
        if requested_board == board_id:
            return ActorContext(USER_ID, 'mcp', board_id=board_id, actor_kind='agent',
                                permissions=registered_permission_flags(), realm_scope=RealmScope.local())

    @asynccontextmanager
    async def open_uow(actor):
        async with db_factory() as db, CommunityUnitOfWork(db, actor=actor, realm_scope=RealmScope.local()) as uow:
            yield uow

    async with Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp:
        async def call(tool, **args):
            result = await mcp.call_tool_mcp(tool, {'board_id': board_id, **args})
            assert not result.isError, result.structuredContent
            return result.structuredContent

        read = {'target_type': 'spec', 'target_id': spec_id}
        first = await call('pulse_read', **read, profile='detail')
        create = {
            'spec_id': spec_id, 'expected_revision': first['result']['version'], 'request_id': 'test-structure',
            'project_structure_batch': {
                'expected_structure_revision': first['result']['project_structure_revision'],
                'operations': [{'operation': 'create', 'payload': {
                    'id': 'psn_module', 'kind': 'file', 'name': 'module.py', 'classification': 'to_be',
                }}],
            },
        }
        tree = await call('pulse_spec_save', **create)
        assert await call('pulse_spec_save', **create) == tree
        assert tree['project_structure']['nodes'][0]['id'] == 'psn_module'
        assert tree['project_structure']['revision'] == 1
        detail = (await call('pulse_read', **read, profile='detail'))['result']
        assert detail['project_structure_revision'] == 1 and detail['version'] == tree['revision']
        assert detail['project_structure'][0]['name'] == 'module.py'

        matrix = await call('pulse_read', **read, profile='code_evidence_matrix', limit=1)
        assert matrix['revision'] == detail['version']
        link = {
            'spec_id': spec_id, 'expected_revision': matrix['revision'], 'request_id': 'test-code-evidence-link',
            'code_evidence_link': {
                'evidence_id': 'evidence-1', 'entity_type': 'spec', 'entity_id': spec_id,
                'relation_type': 'constrains', 'rationale': 'The existing module defines the persisted boundary.',
            },
        }
        receipt = await call('pulse_spec_save', **link)
        assert receipt['revision'] == matrix['revision'] + 1
        assert await call('pulse_spec_save', **link) == receipt

    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        links = await CommunitySqlAlchemyCodeTraceabilityStore(db).list_spec_links(board_id=board_id, spec_id=spec_id)
        assert spec.version == receipt['revision']
        assert {item.id for item in links} >= {receipt['code_evidence_link']['id']}


@pytest.mark.asyncio
async def test_board_traceability_mode_patch_reaches_the_card_start_gate(
    composition_client, db_factory,
):
    client, spec_id, _ = composition_client
    card_id = 'traceability-policy-card'
    async with db_factory.begin() as db:
        spec = await db.get(Spec, spec_id)
        board_id = spec.board_id
        db.add(Card(
            id=card_id, board_id=board_id, spec_id=spec_id,
            title='Task with no implementation target', created_by=USER_ID,
        ))

    route = f'/api/v1/boards/{board_id}'
    for mode in ('blocking', 'advisory'):
        reply = client.patch(route, json={'settings': {'code_traceability': {'mode': mode}}})
        assert reply.status_code == 200, reply.text
        assert reply.json()['settings']['code_traceability']['mode'] == mode
        readback = client.get(route)
        assert readback.status_code == 200, readback.text
        assert readback.json()['settings']['code_traceability']['mode'] == mode

        async with db_factory() as db:
            board = await db.get(Board, board_id)
            card = await db.get(Card, card_id)
            assert board.settings['code_traceability']['mode'] == mode
            assert card.status.value == 'not_started'
            arguments = {
                'board': board, 'subject': card,
                'subject_type': CodeTraceabilitySubjectType.CARD,
                'from_status': 'not_started', 'to_status': 'in_progress',
            }
            result = await evaluate_code_traceability_transition(db, **arguments)
            assert result.mode.value == mode
            assert result.allowed is (mode == 'advisory')
            blocker, = result.blockers
            assert blocker.code == 'implementation_target_invalid'
            assert blocker.details['reason'] == 'active_target_required'
            assert blocker.blocking is (mode == 'blocking')
            if blocker.blocking:
                with pytest.raises(CodeTraceabilityContractError) as denied:
                    await evaluate_code_traceability_transition(db, enforce=True, **arguments)
                assert denied.value.code == 'implementation_target_invalid'
            else:
                assert (await evaluate_code_traceability_transition(db, enforce=True, **arguments)).allowed

    rejected = client.patch(route, json={'settings': {'code_traceability': {'mode': 'off'}}})
    assert rejected.status_code == 422, rejected.text
    assert client.get(route).json()['settings']['code_traceability']['mode'] == 'advisory'


@pytest.mark.asyncio
@pytest.mark.parametrize('declared_dirty', [False, True], ids=['committed', 'dirty_worktree'])
async def test_board_receipt_policy_patch_reaches_the_card_start_gate(
    composition_client, db_factory, monkeypatch, declared_dirty,
):
    client, spec_id, _ = composition_client
    card_id = 'traceability-receipt-card'
    captured_at = datetime.now(timezone.utc)
    evaluation_time = captured_at + timedelta(minutes=15)
    evaluator = CodeTraceabilityGateEvaluator(clock=lambda: evaluation_time)
    monkeypatch.setattr(
        main_services, 'CodeTraceabilityProjectionService',
        lambda: CodeTraceabilityProjectionService(evaluator=evaluator),
    )
    async with db_factory.begin() as db:
        spec = await db.get(Spec, spec_id)
        board_id = spec.board_id
        spec.status = SpecStatus.IN_PROGRESS
        spec.functional_requirements = [{
            'id': 'fr-1', 'title': 'Use the accepted implementation target',
            'text': 'The Task has an agent-resolved implementation target.',
            'linked_task_ids': [card_id],
        }]
        db.add(Card(
            id=card_id, board_id=board_id, spec_id=spec_id,
            title='Task with a resolved implementation target', created_by=USER_ID,
        ))
        await db.flush()
        await seed_complete_traceability_source(
            db, board_id=board_id, spec_id=spec_id, card_id=card_id,
            include_parents=False, now=captured_at,
            link_spec_version=spec.version + 1,
            delivery_context=DeliveryContext(spec.delivery_context),
            declared_dirty=declared_dirty,
        )
        spec.version += 1

    route = f'/api/v1/boards/{board_id}'
    move = f'/api/v1/cards/{card_id}/move'
    actor = ActorContext(
        USER_ID, 'mcp', actor_kind='agent', board_id=board_id,
        realm_scope=RealmScope.local(), permissions=registered_permission_flags(),
    )

    async def resolve_actor(requested_board):
        return actor if requested_board == board_id else None

    @asynccontextmanager
    async def open_uow(actor):
        async with db_factory() as db, CommunityUnitOfWork(
            db, actor=actor, realm_scope=RealmScope.local(),
        ) as uow:
            yield uow

    host = build_lite_mcp_host(resolve_actor, open_uow)
    policy_revisions = set()
    base_policy = {
        'mode': 'blocking',
        'target_resolution': 'required_current_receipt',
        'preflight_freshness_seconds': 1800,
        'minimum_trust': 'single_attestation',
        'observed_state_policy': 'allow_dirty_attestation',
    }
    resolved_target_policy = {'target_resolution': 'required', 'preflight_freshness_seconds': 300}
    policies = (
        ({}, 'current', None, False),
        ({'preflight_freshness_seconds': 300}, 'expired',
         'code_investigation_receipt_expired', True),
        (resolved_target_policy, 'expired',
         'code_investigation_receipt_expired', False),
        ({'minimum_trust': 'corroborated'}, 'trust_insufficient',
         'code_investigation_trust_insufficient', True),
    )
    passing_policy = base_policy | resolved_target_policy
    if declared_dirty:
        policies = (
            ({}, 'current', None, False),
            ({'observed_state_policy': 'require_committed_attestation'}, 'committed_attestation_required',
             'code_investigation_unavailable', True),
        )
        passing_policy = base_policy
    for overrides, currentness, code, blocking in policies:
        selected = base_policy | overrides
        reply = client.patch(route, json={'settings': {'code_traceability': selected}})
        assert reply.status_code == 200, reply.text
        saved = reply.json()['settings']['code_traceability']
        assert selected.items() <= saved.items()
        readback = client.get(route)
        assert readback.status_code == 200, readback.text
        assert readback.json()['settings']['code_traceability'] == saved

        async with db_factory() as db:
            board, card = await db.get(Board, board_id), await db.get(Card, card_id)
            assert board.settings['code_traceability'] == saved
            assert card.status.value == 'not_started'
            arguments = {
                'board': board, 'subject': card, 'subject_type': CodeTraceabilitySubjectType.CARD,
                'from_status': 'not_started', 'to_status': 'in_progress',
            }
            result = await evaluate_code_traceability_transition(db, **arguments)
            assert result.receipt_currentness == {'receipt-1': currentness}
            assert result.resolution_freshness['target-1']['resolution_id'] == 'resolution-1'
            assert result.allowed is not blocking
            assert [item.code for item in result.blockers] == ([code] if code else [])
            if blocking:
                assert result.blockers[0].blocking
                with pytest.raises(CodeTraceabilityContractError) as denied:
                    await evaluate_code_traceability_transition(db, enforce=True, **arguments)
                assert denied.value.code == code
            else:
                assert (await evaluate_code_traceability_transition(db, enforce=True, **arguments)).allowed
        preview = client.get(f'{route}/allowed-transitions', params={
            'entity_type': 'card', 'entity_id': card_id,
        })
        assert preview.status_code == 200, preview.text
        rest_edge = next(
            edge for edge in preview.json()['allowed_transitions']
            if edge['to_status'] == 'in_progress'
        )

        async with Client(host) as mcp:
            response = await mcp.call_tool_mcp('pulse_next', {
                'board_id': board_id, 'target_type': 'task', 'target_id': card_id,
            })
            assert not response.isError, response.content
            guide = response.structuredContent
            gate = next(gate for gate in guide['gates'] if gate['id'].startswith('card.in_progress.'))
            assert gate['scope'] == {'type': 'task', 'id': card_id}
            assert gate['revision'] == guide['revision']
            assert selected.items() <= guide['policy']['code_traceability'].items()
            assert guide['policy_revision'] not in policy_revisions
            policy_revisions.add(guide['policy_revision'])
            assert gate['result'] == ('fail' if blocking else 'pass')
            assert bool(rest_edge['blocked_reason']) is blocking
            if blocking:
                assert gate['enabled'] and gate['severity'] == 'blocking'
                assert gate['evaluation_reason'] == rest_edge['blocked_reason']
                assert gate['evaluation_reason'].startswith(f'{code}:')
                assert 'transition:in_progress' not in guide['next_actions']
                denied_move = await mcp.call_tool_mcp('pulse_transition', {
                    'board_id': board_id, 'entity_ref': {'type': 'task', 'id': card_id},
                    'action': 'start', 'request_id': f'start-{currentness}',
                    'expected_revision': guide['transition_revision'],
                })
                assert denied_move.isError
                assert denied_move.structuredContent['error']['details']['reason'] == code

        if blocking:
            rejected = client.post(move, json={'status': 'in_progress'})
            assert rejected.status_code == 409, rejected.text
            assert rejected.json()['detail'] == denied.value.to_error_dict()
            async with db_factory() as db:
                persisted = await db.get(Card, card_id)
                assert persisted.status.value == 'not_started'

    invalid = client.patch(route, json={'settings': {
        'code_traceability': {'preflight_freshness_seconds': 59},
    }})
    assert invalid.status_code == 422, invalid.text
    assert client.get(route).json()['settings']['code_traceability'] == saved
    allowed = client.patch(route, json={'settings': {'code_traceability': passing_policy}})
    assert allowed.status_code == 200, allowed.text
    moved = client.post(move, json={'status': 'in_progress'})
    assert moved.status_code == 200, moved.text
    assert moved.json()['status'] == 'in_progress'
    async with db_factory() as db:
        persisted = await db.get(Card, card_id)
        assert persisted.status.value == 'in_progress'


@pytest.mark.asyncio
@pytest.mark.parametrize('surface', ['rest', 'mcp'])
@pytest.mark.parametrize('quality_enabled', [True, False])
@pytest.mark.parametrize('skip', ['none', 'spec', 'board'])
@pytest.mark.parametrize('projection', ['complete', 'incomplete', 'unavailable'])
async def test_native_code_evidence_integrity_matches_public_promotions(
    composition_client, db_factory, monkeypatch, surface, quality_enabled, skip, projection, tmp_path,
):
    client, spec_id, _ = composition_client
    async with db_factory() as db:
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            spec = await db.get(Spec, spec_id)
            board_id = spec.board_id
            board = await db.get(Board, board_id)
            board.settings = {**board.settings, 'require_spec_validation': quality_enabled,
                              'skip_code_evidence_coverage_global': skip == 'board'}
            spec.skip_code_evidence_coverage = skip == 'spec'
            await SpecService(db).submit_spec_evaluation(
                spec_id, USER_ID, 'Planning reviewer', _decomposition_submit_data(),
            )
            await uow.commit()
    if quality_enabled:
        await _record_lint(db_factory, board_id, spec_id, findings=())

    # Positive reads remain native. Faults are introduced only after the real
    # relational projection has resolved this exact subject, never in the gate.
    native_read = CommunitySqlAlchemyCodeTraceabilityStore.spec_context

    async def read_with_fault(store, query):
        context = await native_read(store, query)
        assert context.subject_id == spec_id and context.board_id == board_id
        if projection == 'unavailable':
            raise CodeInvestigationCurrentnessUnknown(details={'reason': 'injected_read_unavailable'})
        if projection == 'incomplete':
            return replace(context, omitted_content_manifest=(CodeTraceabilityOmittedContent(
                collection='evidence', included_count=0,
                hard_limit=CODE_TRACEABILITY_CONTEXT_COLLECTION_LIMITS['evidence'],
            ),))
        return context

    monkeypatch.setattr(CommunitySqlAlchemyCodeTraceabilityStore, 'spec_context', read_with_fault)
    before = await _state(db_factory, spec_id)
    async with db_factory() as db:
        spec, board = await db.get(Spec, spec_id), await db.get(Board, board_id)
        summary = await SpecService(db).get_planning_readiness(
            spec, board, can_read=lambda _: True, can_act=lambda _: True,
        )
        component = next(item for item in summary.components if item.key == 'code_evidence')
        assert component.state == ('ready' if projection == 'complete' else 'unavailable')
        if projection == 'complete':
            assert component.mode == ('blocking' if skip == 'none' else 'off')
        else:
            assert component.native_result is None and component.next_action is None
            assert component.message is None
        payload = {**_validation_payload(), 'expected_spec_version': spec.version,
                   'expected_planning_manifest': await current_manifest(db, spec_id),
                   'idempotency_key': 'code-evidence-parity-conclusion'}
    preview = client.get(f'/api/v1/boards/{board_id}/allowed-transitions', params={
        'entity_type': 'spec', 'entity_id': spec_id,
    })
    assert preview.status_code == 200, preview.text
    transition = next(item for item in preview.json()['allowed_transitions'] if item['to_status'] == 'validated')
    if projection != 'complete':
        assert component.reason_codes[0] in transition['blocked_reason'], transition
    else:
        assert transition['blocked_reason'].startswith('spec_validation_gate_required:')
    assert await _state(db_factory, spec_id) == before

    if projection != 'complete':
        status, response = await _promote(client, monkeypatch, board_id, spec_id, surface, quality_enabled, payload)
        assert status in {None, 409}, response
        diagnosis = response['detail'] if surface == 'rest' else response
        assert isinstance(diagnosis, dict), diagnosis
        if quality_enabled:
            assert diagnosis['code'] == 'spec_validation_gate_not_ready'
            assert diagnosis['details']['reason'] == component.reason_codes[0]
        else:
            assert diagnosis['code'] == component.reason_codes[0]
        assert await _state(db_factory, spec_id) == before
    else:
        _register_live_adapters(tmp_path)
        async with db_factory.begin() as db:
            db.info['realm_scope'] = RealmScope.local()
            spec = await db.get(Spec, spec_id)
            spec.status = SpecStatus.DRAFT
            spec.functional_requirements = [{
                'id': 'fr-visible', 'text': 'Show the saved result.', 'linked_task_ids': ['task-visible'],
                'verification': {'mode': 'explicit', 'required_profiles': ['functional']},
            }]
            spec.acceptance_criteria = [{
                'id': 'ac-visible', 'text': 'The saved result is visible.',
                'verification_profile': 'functional',
                'requirement_links': [{'requirement_type': 'functional_requirement', 'requirement_id': 'fr-visible'}],
                'linked_task_ids': ['task-visible'],
            }]
            spec.test_scenarios = [{
                'id': 'scenario-visible', 'title': 'Open a saved result',
                'scenario_type': 'integration',
                'given': 'There is a saved result', 'when': 'The user opens it', 'then': 'The result is shown',
                'verification_method': 'automated_test', 'linked_criteria': ['ac-visible'],
                'linked_task_ids': ['task-visible'],
            }]
            spec.business_rules = [{
                'id': 'br-visible', 'title': 'Display the current result', 'rule': 'Display the current saved result.',
                'when': 'A user opens a saved result', 'then': 'Show the current saved value',
                'linked_requirements': ['fr-visible'], 'linked_task_ids': ['task-visible'],
                'verification': {'mode': 'explicit', 'required_profiles': ['functional']},
            }]
            spec.acceptance_criteria[0]['requirement_links'].append({
                'requirement_type': 'business_rule', 'requirement_id': 'br-visible',
            })
            db.add(Card(id='task-visible', board_id=board_id, spec_id=spec_id, created_by=USER_ID,
                        title='Show the saved result', status='not_started', card_type='normal'))

        actor = ActorContext(USER_ID, 'mcp', board_id=board_id, actor_kind='agent',
                             permissions=registered_permission_flags(), realm_scope=RealmScope.local())

        async def resolve_actor(requested_board):
            return actor if requested_board == board_id else None

        @asynccontextmanager
        async def open_uow(bound_actor):
            async with db_factory() as db, CommunityUnitOfWork(db, actor=bound_actor, realm_scope=RealmScope.local()) as uow:
                yield uow

        async with Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp:
            async def validate(**data):
                if surface == 'rest':
                    result = client.post(f'/api/v1/specs/{spec_id}/validation-report', json=data)
                    assert result.status_code == 200, result.text
                    return result.json()
                result = await mcp.call_tool_mcp('pulse_transition', {
                    'board_id': board_id, 'entity_ref': {'type': 'spec', 'id': spec_id}, 'action': 'validate', **data,
                })
                assert not result.isError, result.structuredContent
                return result.structuredContent

            report = (await validate(request_id='code-evidence-parity-preview'))['validation_report']
            evidence = next(check for check in report['checks'] if check['key'] == 'code_evidence')
            assert evidence['state'] == 'ready'
            submission = {'expected_planning_manifest': report['planning_manifest'], 'findings': []}
            submission['qualitative_assessment'] = {
                name: {'score': 0 if name == 'ambiguity' else 100,
                       'justification': 'The Task and scenario specify the saved result the user can see.'}
                for name in report['qualitative_review']['thresholds']
            }
            response = await validate(expected_revision=report['transition_revision'], validation=submission,
                                      request_id='code-evidence-parity-conclusion')
        assert response['state'] == 'validated', '\n'.join(
            f"{item['action']}: {item['reason_codes']}" for item in response['validation_report']['remaining_work']
        )
        after = await _state(db_factory, spec_id)
        assert after[0] == 'validated' and after[4] == before[4]
        assert response['validation_report']['qualitative_review']['current']
