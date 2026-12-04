"""BASE T42: operational scenario updates invalidate readiness without an edition bump."""
import copy
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

import test_adopted_delivery_report as adopted
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_delivery_evidence import CommunityDeliveryEvidenceStore
from pulse_lite.adapters.sqlalchemy_models import Card, Spec, CardDeliveryEvidenceRecordRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from core.services.main import SpecService

ledger = adopted.ledger


@pytest.mark.asyncio
async def test_scenario_status_writer_invalidates_passing_rollup_without_spec_version_bump(
    ledger, tmp_path, monkeypatch,
):
    session, uow, actor = await adopted.setup(ledger, tmp_path, monkeypatch)
    try:
        await session.execute(update(Card).where(Card.id == 'task').values(status='done'))
        implementation = await adopted.contract.delivery.record(
            uow.services.delivery_evidence, adopted.contract.implementation())
        # Adoption changes the basis that the ledger's original run covered.
        basis = ledger[2]["execution_attestation"]["execution_basis"]
        await adopted.contract.delivery.issue_runner_verification(
            session, tmp_path / "current-readiness-proof",
            source_ref=basis["source_ref"], revision=basis["revision"],
            executed_at=datetime.now(timezone.utc).isoformat(),
        )
        await adopted.contract.delivery.record(uow.services.delivery_evidence,
            adopted.contract.delivery.command('test', obligation_refs=['fr:fr', 'ac:ac-about'],
                implementation_ids=[implementation['id']]))
        await session.commit()
        initial = await uow.services.delivery_evidence.projection(adopted.BOARD, adopted.SPEC)
        assert initial['allowed'], initial
        spec = await session.get(Spec, adopted.SPEC, populate_existing=True)
        version = spec.version
        original_evidence = copy.deepcopy(spec.test_scenarios[0]['evidence'])
        rows = list(await session.scalars(select(CardDeliveryEvidenceRecordRow)))
        history = {row.id: copy.deepcopy(row.payload) for row in rows}

        await session.commit()
        sessions = build_community_session_factory(session.bind)
        async with sessions() as write_session, CommunityUnitOfWork(write_session, actor=actor):
            changed = await SpecService(write_session).set_test_scenario_status(
                adopted.SPEC, actor.actor_id, adopted.contract.signed.SCENARIO_ID,
                'ready', actor_kind=actor.actor_kind,
            )
        assert changed['old_status'] == 'passed' and changed['new_status'] == 'ready'
        await session.refresh(spec)
        assert spec.version == version
        assert spec.test_scenarios[0]['evidence'] == original_evidence
        same_request = await uow.services.delivery_evidence.projection(adopted.BOARD, adopted.SPEC)
        assert not same_request['allowed']
        assert 'delivery_test_result_missing' in same_request['blockers']
        async with async_sessionmaker(session.bind, expire_on_commit=False)() as next_session:
            new_request = await CommunityDeliveryEvidenceStore(next_session).projection(adopted.BOARD, adopted.SPEC)
            assert not new_request['allowed']
            assert 'delivery_test_result_missing' in new_request['blockers']
            persisted = list(await next_session.scalars(select(CardDeliveryEvidenceRecordRow)))
            assert {row.id: row.payload for row in persisted} == history
            assert (await next_session.get(Spec, adopted.SPEC)).version == version
    finally:
        await session.close()
