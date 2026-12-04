"""Qualify current overlap projection and the Board's Card-start policy."""
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastmcp import Client
import pytest
from sqlalchemy import insert, select, update

from core.application.processors.consolidation import ConsolidationProcessor
from core.application.use_cases.base import ActorContext
from core.domain.code_traceability import CodeTraceabilitySubjectType, DeliveryContext
from core.domain.enums import CardStatus, SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from core.ports.code_traceability import TargetOverlapQuery
from core.ports.permission_policy import registered_permission_flags
from core.services.main import evaluate_code_traceability_transition
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.sqlalchemy_code_traceability import CommunitySqlAlchemyCodeTraceabilityStore
from pulse_lite.adapters.sqlalchemy_models import Base, Board, Card, Spec, ConsolidationQueue
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from test_code_traceability_kg_rebuild_e2e import seed_complete_traceability_source
from test_projection_materialized_parity import materialize, relationship_set
from test_skb3_semantic_guideline_persistence import semantic_relational_application_adapter  # noqa: F401
from test_spec_planning_lint_parity import composition_client, db_factory  # noqa: F401
from test_spec_validation_native_gate import USER_ID


async def seed_overlapping_targets(
    factory, *, now=None, board_id="board", spec_id="spec", peer_status="done",
    delivery_context=DeliveryContext.BROWNFIELD,
):
    now = now or datetime.now(timezone.utc)
    tables = Base.metadata.tables
    async with factory() as session:
        spec = await session.get(Spec, spec_id)
        await seed_complete_traceability_source(session, board_id=board_id,
            spec_id=spec_id, card_id="card", requirement_id="fr_one",
            include_parents=False, now=now, link_spec_version=spec.version + 1,
            delivery_context=delivery_context)
        spec.version += 1
        source_card = await session.get(Card, "card")
        session.add(Card(id="card-2", board_id=board_id, spec_id=spec_id, title="Other Card",
            status=peer_status, card_type="normal", created_by=source_card.created_by,
            test_scenario_ids=[], conclusions=[{"summary": "Completed"}] if peer_status == "done" else []))
        await session.flush()

        async def one(name):
            return dict((await session.execute(select(tables[name]))).mappings().one())

        request = await one("code_investigation_requests")
        receipt = await one("code_investigation_receipts")
        target = await one("implementation_targets")
        resolution = await one("implementation_target_resolutions")
        await session.execute(insert(tables["code_investigation_requests"]).values({
            **request, "id": "request-2", "subject_id": "card-2", "status": "open",
            "consumed_at": None, "expected_head_generation": 1, "challenge_token_hash": "d" * 64,
            "expected_predecessor_receipt_id": "receipt-1",
            "idempotency_key": "request-idempotency-2"}))
        await session.execute(insert(tables["code_investigation_receipts"]).values({
            **receipt, "id": "receipt-2", "request_id": "request-2", "subject_id": "card-2",
            "generation": 2, "predecessor_receipt_id": "receipt-1",
            "idempotency_key": "receipt-idempotency-2"}))
        await session.execute(update(tables["code_investigation_requests"])
            .where(tables["code_investigation_requests"].c.id == "request-2")
            .values(status="consumed", consumed_at=now + timedelta(seconds=1)))
        await session.execute(update(tables["code_investigation_heads"]).values(
            generation=2, latest_receipt_id="receipt-2", current_receipt_id="receipt-2", revision=2))
        await session.execute(insert(tables["implementation_targets"]).values({
            **target, "id": "target-2", "card_id": "card-2",
            "baseline_evidence_id": None, "current_resolution_id": None}))
        await session.execute(insert(tables["implementation_target_resolutions"]).values({
            **resolution, "id": "resolution-2", "target_id": "target-2",
            "investigation_receipt_id": "receipt-2", "receipt_generation": 2,
            "idempotency_key": "resolution-idempotency-2"}))
        await session.execute(update(tables["implementation_targets"])
            .where(tables["implementation_targets"].c.id == "target-2")
            .values(current_resolution_id="resolution-2"))
        await session.commit()


@pytest.mark.asyncio
async def test_board_overlap_policy_blocks_only_while_the_other_card_is_active(
    composition_client, db_factory,
):
    client, spec_id, _ = composition_client
    now = datetime.now(timezone.utc)
    async with db_factory.begin() as db:
        spec = await db.get(Spec, spec_id)
        board_id = spec.board_id
        delivery_context = DeliveryContext(spec.delivery_context)
        spec.status = SpecStatus.IN_PROGRESS
        spec.functional_requirements = [{
            "id": "fr_one", "title": "Update the shared module",
            "text": "The same module is the declared target of the two Cards.",
            "linked_task_ids": ["card", "card-2"],
        }]
        db.add(Card(
            id="card", board_id=board_id, spec_id=spec_id, title="Active Card",
            status=CardStatus.IN_PROGRESS, created_by=USER_ID,
        ))
    await seed_overlapping_targets(
        db_factory, now=now, board_id=board_id, spec_id=spec_id, peer_status="not_started",
        delivery_context=delivery_context,
    )
    card_id = "card-2"
    async with db_factory.begin() as db:
        await db.execute(insert(Base.metadata.tables["implementation_target_spec_links"]).values(
            id="target-spec-link-2", target_id="target-2", spec_id=spec_id,
            entity_type="functional_requirement", entity_id="fr_one", created_by=USER_ID,
            created_at=now + timedelta(seconds=4),
        ))
        await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
            board_id=board_id, entity_type=PolicyEntityType.CARD, subject_id=card_id,
            actor_id=USER_ID, idempotency_key="overlap-fixture",
            request_digest=canonical_sha256({"fixture": "overlap-fixture"}), changed_at=now,
        )

    board_route = f"/api/v1/boards/{board_id}"
    move_route = f"/api/v1/cards/{card_id}/move"
    gate_code = "implementation_overlap_blocking"
    actor = ActorContext(
        USER_ID, "mcp", actor_kind="agent", board_id=board_id,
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

    def rest_preview():
        response = client.get(f"{board_route}/allowed-transitions", params={
            "entity_type": "card", "entity_id": card_id,
        })
        assert response.status_code == 200, response.text
        return next(edge for edge in response.json()["allowed_transitions"]
                    if edge["to_status"] == "in_progress")

    async with Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp:
        async def current_gate():
            response = await mcp.call_tool_mcp("pulse_next", {
                "board_id": board_id, "target_type": "task", "target_id": card_id,
            })
            assert not response.isError, response.content
            guide = response.structuredContent
            gate = next(gate for gate in guide["gates"] if gate["id"].startswith("card.in_progress."))
            assert gate["scope"] == {"type": "task", "id": card_id}
            assert gate["revision"] == guide["revision"]
            return guide, gate

        async def start(guide, request_id):
            return await mcp.call_tool_mcp("pulse_transition", {
                "board_id": board_id, "entity_ref": {"type": "task", "id": card_id},
                "action": "start", "request_id": request_id,
                "expected_revision": guide["transition_revision"],
            })

        for mode in ("off", "warn", "block_parallel"):
            blocking = mode == "block_parallel"
            policy = {"mode": "blocking", "target_resolution": "required_current_receipt",
                      "overlap_policy": mode}
            patched = client.patch(board_route, json={"settings": {"code_traceability": policy}})
            assert patched.status_code == 200, patched.text
            async with db_factory() as db:
                board, card = await db.get(Board, board_id), await db.get(Card, card_id)
                assert policy.items() <= board.settings["code_traceability"].items()
                assert card.status is CardStatus.NOT_STARTED
                overlaps = await CommunitySqlAlchemyCodeTraceabilityStore(db).overlap_report(
                    TargetOverlapQuery(board_id=board_id, card_id=card_id),
                )
                overlap, = overlaps
                assert overlap.severity.value == "high"
                assert (overlap.target_a_id, overlap.target_b_id) == ("target-1", "target-2")
                assert overlap.acknowledgement is None
                result = await evaluate_code_traceability_transition(
                    db, board=board, subject=card, subject_type=CodeTraceabilitySubjectType.CARD,
                    from_status="not_started", to_status="in_progress",
                )
                assert result.receipt_currentness == {"receipt-2": "current"}
                assert result.allowed is not blocking
                assert [blocker.code for blocker in result.blockers] == ([gate_code] if blocking else [])
                if blocking:
                    assert result.blockers[0].details["other_card_id"] == "card"
                    assert result.blockers[0].details["target_ids"] == ["target-1", "target-2"]

            guide, gate = await current_gate()
            assert policy.items() <= guide["policy"]["code_traceability"].items()
            assert gate["result"] == ("fail" if blocking else "pass")
            assert bool(rest_preview()["blocked_reason"]) is blocking

        assert gate["evaluation_reason"] == rest_preview()["blocked_reason"]
        assert gate["evaluation_reason"].startswith(f"{gate_code}:")
        assert "transition:in_progress" not in guide["next_actions"]
        rejection = await start(guide, "overlap-blocked")
        assert rejection.isError
        assert rejection.structuredContent["error"]["details"]["reason"] == gate_code
        rest_rejection = client.post(move_route, json={"status": "in_progress"})
        assert rest_rejection.status_code == 409, rest_rejection.text
        assert rest_rejection.json()["detail"]["code"] == gate_code, rest_rejection.text

        async with db_factory.begin() as db:
            assert (await db.get(Card, card_id)).status is CardStatus.NOT_STARTED
            (await db.get(Card, "card")).status = CardStatus.DONE
        guide, gate = await current_gate()
        assert guide["policy"]["code_traceability"]["overlap_policy"] == "block_parallel"
        assert gate["result"] == "pass"
        assert not rest_preview()["blocked_reason"]
        moved = await start(guide, "overlap-peer-done")
        assert not moved.isError, moved.content
        assert moved.structuredContent["state"] == "in_progress"
        async with db_factory() as db:
            assert (await db.get(Card, card_id)).status is CardStatus.IN_PROGRESS


@pytest.mark.asyncio
@pytest.mark.timeout(300)
@pytest.mark.parametrize("fail_cleanup", [False, True])
async def test_overlap_retracts_after_current_resolution_is_invalidated(tmp_path, monkeypatch, fail_cleanup):
    targets = Base.metadata.tables["implementation_targets"]

    async def exercise(factory, graph):
        rule = "overlaps/code_traceability_current@v2.0"
        initial = relationship_set(graph)
        overlaps = {edge: count for edge, count in initial.items() if edge[3] == rule}
        assert len(overlaps) == 1 and set(overlaps.values()) == {1}
        assert {edge[1:3] for edge in overlaps} == {
            ("implementation_target:target-1", "implementation_target:target-2")}
        async with factory() as session:
            peer = dict((await session.execute(select(targets)
                .where(targets.c.id == "target-1"))).mappings().one())
            await session.execute(update(targets).where(targets.c.id == "target-2").values(
                revision=2, current_resolution_id=None, last_change_reason_sha256="c" * 64))
            await session.commit()
            assert await CommunitySqlAlchemyCodeTraceabilityStore(session).overlap_report(
                TargetOverlapQuery(board_id="board", card_id="card", include_informational=True)) == ()
        # Process both endpoints: this first proves reconciliation independent
        # of the separate causal invalidation requirement.
        previous_projection = None
        for replay in range(2):
            for identity in ("target-2", "target-1"):
                async with factory() as session:
                    session.add(ConsolidationQueue(id=f"overlap-{replay}-{identity}", board_id="board",
                        artifact_type="implementation_target", artifact_id=identity, source="state_transition"))
                    await session.commit()
                if fail_cleanup and replay == 0 and identity == "target-1":
                    from pulse_lite.adapters.grafx_graph_transaction import _GrafxTransactionScope
                    from pulse_lite.adapters.sqlalchemy_models import ConsolidationAudit
                    before_failure = relationship_set(graph)
                    async with factory() as session:
                        audits = (await session.scalars(select(ConsolidationAudit.session_id))).all()
                    mutate, reached = _GrafxTransactionScope._mutation, []
                    def fail_after_delete(scope, *args, **kwargs):
                        value = mutate(scope, *args, **kwargs)
                        if kwargs.get("operation") == "delete_projection_spec_relationship_edge":
                            reached.append(True)
                            raise RuntimeError("injected overlap deletion failure")
                        return value
                    with monkeypatch.context() as patch:
                        patch.setattr(_GrafxTransactionScope, "_mutation", fail_after_delete)
                        assert await ConsolidationProcessor(relational_scope_factory=factory).process_batch() == 0
                    assert reached == [True]
                    assert relationship_set(graph) == before_failure
                    async with factory() as session:
                        assert (await session.scalars(select(ConsolidationAudit.session_id))).all() == audits
                        pending = (await session.scalars(select(ConsolidationQueue))).one()
                        assert pending.artifact_id == "target-1" and pending.last_error
                        pending.next_retry_at = None
                        await session.commit()
                assert await ConsolidationProcessor(relational_scope_factory=factory).process_batch() == 1
            current = relationship_set(graph)
            assert not [edge for edge in current if edge[3] == rule]
            if replay:
                assert current == previous_projection
            previous_projection = current
        async with factory() as session:
            assert dict((await session.execute(select(targets)
                .where(targets.c.id == "target-1"))).mappings().one()) == peer

    await materialize(tmp_path / "overlap", incremental=False, card_type="normal",
        seed=seed_overlapping_targets, exercise=exercise, native_schema=True)


@pytest.mark.asyncio
@pytest.mark.timeout(300)
@pytest.mark.usefixtures("semantic_relational_application_adapter")
@pytest.mark.parametrize("lifecycle,fail_publish", [
    pytest.param("active", False, id="updated"),
    pytest.param("active", True, id="rollback"),
    pytest.param("revoked", False, id="revoked"),
])
async def test_update_event_preserves_disappeared_pair_owner_and_replays_exactly(tmp_path, monkeypatch, lifecycle, fail_publish):
    from core.application.use_cases.base import ActorContext
    from core.application.use_cases.code_traceability import UpdateImplementationTargetUseCase
    from core.events.handlers.consolidation_enqueuer import ConsolidationEnqueuer
    from core.events.types import ImplementationTargetUpdated, ImplementationTargetRevoked
    from core.models.code_traceability import ImplementationTargetUpdateInput
    from core.services.implementation_targets import ImplementationTargetService
    from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
    from pulse_lite.adapters.sqlalchemy_models import DomainEventRow

    event_class = ImplementationTargetRevoked if lifecycle == "revoked" else ImplementationTargetUpdated
    targets = Base.metadata.tables["implementation_targets"]
    actor = ActorContext("owner", "rest", actor_kind="user", board_id="board",
        permissions=("code_traceability.target.edit",))

    async def seed(factory):
        await seed_overlapping_targets(factory)
        async with factory() as session:
            await session.execute(update(Card).where(Card.id == "card-2").values(status="in_progress"))
            peer = dict((await session.execute(select(targets)
                .where(targets.c.id == "target-1"))).mappings().one())
            await session.execute(insert(targets).values({**peer, "id": "target-unrelated",
                "current_resolution_id": None, "baseline_evidence_id": None,
                "relative_path_hint": "src/unrelated.py"}))
            await session.commit()

    async def exercise(factory, graph):
        before = relationship_set(graph)
        async with factory() as session:
            unrelated = dict((await session.execute(select(targets)
                .where(targets.c.id == "target-unrelated"))).mappings().one())
        command = ImplementationTargetUpdateInput(board_id="board", card_id="card-2",
            target_id="target-2", expected_revision=1, lifecycle_status=lifecycle,
            intent="Revise the implementation intent", change_reason="Current scope changed")
        if fail_publish:
            from core.application.service_catalog import CoreApplicationServiceCatalog
            original_publish = CoreApplicationServiceCatalog.publish_domain_event
            reached = []
            async def reject_after_staging(catalog, event):
                await original_publish(catalog, event)
                reached.append(event)
                raise RuntimeError("injected after overlap event staging")
            with monkeypatch.context() as patch:
                patch.setattr(CoreApplicationServiceCatalog, "publish_domain_event", reject_after_staging)
                with pytest.raises(RuntimeError, match="injected after overlap event staging"):
                    async with CommunityUnitOfWork(factory(), actor=actor) as uow:
                        await UpdateImplementationTargetUseCase(ImplementationTargetService()).execute(
                            command, actor=actor, uow=uow)
            assert len(reached) == 1 and reached[0].overlap_projection_owner_ids == ("target-1",)
            assert relationship_set(graph) == before
            async with factory() as session:
                target = (await session.execute(select(targets).where(targets.c.id == "target-2"))).mappings().one()
                assert target["revision"] == 1 and target["current_resolution_id"] == "resolution-2"
                assert not (await session.scalars(select(DomainEventRow.id).where(
                    DomainEventRow.event_type == event_class.event_type))).all()
                assert not (await session.scalars(select(ConsolidationQueue.id))).all()
        async with CommunityUnitOfWork(factory(), actor=actor) as uow:
            result = await UpdateImplementationTargetUseCase(ImplementationTargetService()).execute(
                command, actor=actor, uow=uow)
            assert result.target.revision == 2 and result.target.current_resolution_id is None
        async with factory() as session:
            row, = (await session.scalars(select(DomainEventRow).where(
                DomainEventRow.event_type == event_class.event_type))).all()
            event = event_class.model_validate({
                **row.payload_json, "event_id": row.id, "board_id": row.board_id,
                "actor_id": row.actor_id, "actor_type": row.actor_type,
                "occurred_at": row.occurred_at})
            assert event.overlap_projection_owner_ids == ("target-1",)
            assert await CommunitySqlAlchemyCodeTraceabilityStore(session).overlap_report(
                TargetOverlapQuery(board_id="board", card_id="card", include_informational=True)) == ()
        previous = None
        for _ in range(2):
            async with factory() as session:
                await ConsolidationEnqueuer().handle(event, session)
                await session.commit()
                owners = (await session.execute(select(ConsolidationQueue.artifact_id))).scalars().all()
                assert sorted(owners) == ["target-1", "target-2"]
            for _owner in owners:
                assert await ConsolidationProcessor(relational_scope_factory=factory).process_batch() == 1
            current = relationship_set(graph)
            assert not [edge for edge in current if edge[3] == "overlaps/code_traceability_current@v2.0"]
            assert {edge: count for edge, count in current.items() if edge[1] == "implementation_target:target-unrelated"} == {
                edge: count for edge, count in before.items() if edge[1] == "implementation_target:target-unrelated"}
            if previous is not None:
                assert current == previous
            previous = current
        async with factory() as session:
            assert dict((await session.execute(select(targets)
                .where(targets.c.id == "target-unrelated"))).mappings().one()) == unrelated

    await materialize(tmp_path / "overlap-event", incremental=False, card_type="normal",
        seed=seed, exercise=exercise, native_schema=True)
