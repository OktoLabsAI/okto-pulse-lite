"""Legacy guideline bindings do not affect Card readiness."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import update

import test_delivery_evidence_integration as delivery
from test_delivery_readiness_authorization import setup, read
from test_delivery_readiness_batch import statements
from test_skb3_semantic_guideline_persistence import _native_guideline_binding
from pulse_lite.adapters.sqlalchemy_models import Board, Card
from core.domain.guideline_policy import (
    GuidelineRevision, GuidelineMetric, GuidelineMetricDirection, PolicyEntityType,
)
from core.services.delivery_readiness import EvaluatedDeliveryReadiness

ledger = delivery.ledger
pytestmark = [pytest.mark.asyncio, pytest.mark.parametrize('ledger', ['native_schema'], indirect=True)]


async def test_legacy_policy_binding_does_not_affect_card_readiness(ledger):
    session, store, _ = ledger
    await setup(session)
    await session.execute(update(Board).where(Board.id == delivery.BOARD_ID).values(settings={'require_task_validation': False}))
    await session.execute(update(Card).where(Card.id == 'task').values(status='in_progress'))
    await session.commit()
    implementation = await delivery.record(store, delivery.command())
    await delivery.record(store, delivery.command('test', implementation_ids=[implementation['id']]))
    await session.commit()
    before = await read(session, card_id='task')
    revision = GuidelineRevision(revision_id='readiness-policy-revision',
        guideline_id='readiness-policy', revision_number=1, semantic_version='1.0.0',
        title='Private policy title', content='Private policy content',
        metrics=(GuidelineMetric(metric_id='boundary', code='boundary', title='Private metric title',
            description='Inspect responsibility boundaries.', evaluation_rubric='Score isolation from 0 to 100.',
            target_entity_types=(PolicyEntityType.CARD,), direction=GuidelineMetricDirection.MINIMUM,
            default_threshold=70),), created_by='owner', created_at=datetime.now(timezone.utc))
    await _native_guideline_binding(session, board_id=delivery.BOARD_ID, revision=revision)
    await session.commit()
    with statements(session.bind) as sql:
        after = await read(session, card_id='task')
    assert all(s.lstrip().upper().startswith(('SELECT', 'PRAGMA DATA_VERSION', 'BEGIN')) for s in sql)
    assert after.native_lifecycle == before.native_lifecycle
    projected = EvaluatedDeliveryReadiness(after, actor_id=after.access.actor_id)
    context = projected.context('task')
    assert context.implementation.percent == context.verification.percent == 100
    assert context.delivery_gate.status == 'allowed'
    assert not session.new and not session.dirty and not session.deleted
