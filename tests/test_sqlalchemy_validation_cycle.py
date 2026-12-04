"""Focused lifecycle-edition validation-cycle adapter contracts."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

from spec_validation_fixtures import native_validation

import pytest
from core.domain.architecture_adoption import ArchitectureAdoptionScope
from core.domain.execution_contract import new_execution_contract
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from pulse_lite.adapters import sqlalchemy_quality_assessment
from pulse_lite.adapters import sqlalchemy_validation_cycle
from pulse_lite.adapters.sqlalchemy_models import (
    Base,
    Board,
    Ideation,
    QualityAssessmentHeadRow,
    QualityAssessmentLifecycleTransitionRow,
    QualityAssessmentReceiptRow,
    Refinement,
    SemanticGuidelineSkipRow,
    SemanticGuidelineWaiverEventRow,
    SemanticGuidelineWaiverRow,
    Spec,
)
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import (
    CommunitySemanticSession,
)
from pulse_lite.adapters.sqlite_validation_revisions import install_validation_revision_triggers
from pulse_lite.adapters.sqlalchemy_quality_assessment import (
    CommunitySqlAlchemyQualityAssessmentPreflightReader,
)
from pulse_lite.adapters.sqlalchemy_quality_assessment_lifecycle import (
    CommunitySqlAlchemyQualityAssessmentLifecycle,
)
from pulse_lite.adapters.sqlalchemy_validation_cycle import (
    CommunitySqlAlchemyValidationCycleReader,
    _spec_remaining_actions,
)
from core.domain.enums import IdeationStatus, RefinementStatus, SpecStatus
from core.domain.quality_assessment import (
    AssessmentSubjectRef,
    AssessmentSubjectType,
)
from core.domain.quality_assessment_lifecycle import (
    AssessmentLifecycleAction,
    AssessmentLifecycleSubjectSnapshot,
    AssessmentLifecycleTransition,
)
from core.services.quality_assessment_lifecycle import (
    QualityAssessmentLifecycleService,
)
from core.domain.realm import RealmScope
from core.domain.validation_cycle import (
    ValidationCycleResultType,
    ValidationCycleSubjectRef,
)
from core.models.validation_cycle import (
    project_validation_cycle,
    project_validation_technical_audit,
)
from core.ports.validation_cycle import (
    ValidationCycleReadAccessDenied,
    ValidationCycleResultNotFound,
    ValidationCycleSubjectNotFound,
)

pytestmark = pytest.mark.asyncio

BOARD_ID = "board-validation-cycle"
NOW = datetime(2026, 8, 11, 12, tzinfo=timezone.utc)


class _AllQualityPermissions:
    def has(self, _permission: str) -> bool:
        return True


class _SelectedPermissions:
    def __init__(self, *permissions: str) -> None:
        self._permissions = frozenset(permissions)

    def has(self, permission: str) -> bool:
        return permission in self._permissions


def _permit_only(monkeypatch, *permissions: str) -> None:
    resolved = _SelectedPermissions(*permissions)

    async def permit(*_args, **_kwargs):
        return resolved, "viewer"

    monkeypatch.setattr(
        sqlalchemy_validation_cycle,
        "_quality_actor_permissions",
        permit,
    )


def _spec(index: int) -> Spec:
    return Spec(
        architecture_adoption=ArchitectureAdoptionScope(
            board_id=BOARD_ID, spec_id=f"spec-cycle-{index:02d}", adopted_in_edition=1,
            actor_id="owner", inherited_resource_ids=(),
        ).model_dump(mode="json"),
        execution_contract=new_execution_contract(
            board_id=BOARD_ID, spec_id=f"spec-cycle-{index:02d}", edition=1,
            actor_id="owner", origin="new_spec",
        ),
        id=f"spec-cycle-{index:02d}",
        board_id=BOARD_ID,
        title=f"Validation cycle {index}",
        description="A governed validation-cycle subject.",
        context="Human lifecycle",
        functional_requirements=[],
        technical_requirements=[],
        acceptance_criteria=[],
        test_scenarios=[],
        business_rules=[],
        api_contracts=[],
        integration_requirements=[],
        observability_requirements=[],
        decisions=[],
        status=SpecStatus.APPROVED,
        edition=1,
        version=1,
        created_by="owner",
    )


def _ambiguity_receipt(
    *,
    receipt_id: str,
    subject_id: str,
    edition: int,
    score: float,
    head_revision: int,
    subject_type: str = "ideation",
) -> QualityAssessmentReceiptRow:
    digest = "d" * 64
    return QualityAssessmentReceiptRow(
        id=receipt_id,
        board_id=BOARD_ID,
        subject_type=subject_type,
        subject_id=subject_id,
        subject_version=7,
        subject_edition=edition,
        assessment_kind="ambiguity",
        origin="human_or_agent",
        source="native",
        channel="rest:ambiguity",
        outcome="recorded",
        scale_kind="ambiguity_score",
        scale_minimum=1,
        scale_maximum=5,
        scale_direction="lower_better",
        score=score,
        justification="Current-edition ambiguity assessment.",
        content_digest=digest,
        clarification_digest=digest,
        ruleset_digest=digest,
        taxonomy_digest=digest,
        policy_digest=digest,
        input_digest=digest,
        canonicalization_version="quality-canonicalization/v1",
        ruleset_version="ambiguity/v1",
        taxonomy_version="ambiguity-taxonomy/v1",
        analyzer_version="test-agent",
        policy_version="quality-policy/v1",
        run_identity_digest=digest,
        authority_digest=digest,
        idempotency_key=receipt_id,
        request_digest=digest,
        created_by="test-agent",
        created_at=NOW,
        predecessor_receipt_id=None,
        contract_version="quality-assessment/v1",
        event_id=f"{receipt_id}-event",
        history_id=f"{receipt_id}-history",
        outbox_id=f"{receipt_id}-outbox",
        head_revision=head_revision,
    )


def _requirement_lint_receipt(
    *,
    receipt_id: str,
    spec_id: str,
    edition: int,
    score: float = 0,
) -> QualityAssessmentReceiptRow:
    digest = "e" * 64
    return QualityAssessmentReceiptRow(
        id=receipt_id,
        board_id=BOARD_ID,
        subject_type="spec",
        subject_id=spec_id,
        subject_version=4,
        subject_edition=edition,
        assessment_kind="requirement_lint",
        origin="human_or_agent",
        source="native",
        channel="rest:requirement_lint",
        outcome="advisory",
        scale_kind="finding_count",
        scale_minimum=0,
        scale_maximum=100,
        scale_direction="lower_better",
        score=score,
        justification="Current-edition requirement lint.",
        content_digest=digest,
        clarification_digest=digest,
        ruleset_digest=digest,
        taxonomy_digest=digest,
        policy_digest=digest,
        input_digest=digest,
        canonicalization_version="quality-canonicalization/v1",
        ruleset_version="requirement-lint/v1",
        taxonomy_version="ambiguity-taxonomy/v1",
        analyzer_version="test-agent",
        policy_version="quality-policy/v1",
        run_identity_digest=digest,
        authority_digest=digest,
        idempotency_key=receipt_id,
        request_digest=digest,
        created_by="test-agent",
        created_at=NOW,
        predecessor_receipt_id=None,
        contract_version="quality-assessment/v1",
        event_id=f"{receipt_id}-event",
        history_id=f"{receipt_id}-history",
        outbox_id=f"{receipt_id}-outbox",
        head_revision=1,
    )


@pytest.fixture
async def cycle_rig(tmp_path, monkeypatch):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'validation-cycle.db'}"
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.run_sync(lambda connection: install_validation_revision_triggers(connection, Base.metadata))
    factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        sync_session_class=CommunitySemanticSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        session.add(Board(realm_id="local", id=BOARD_ID, name="Cycle", owner_id="owner"))
        session.add_all(_spec(index) for index in range(50))
        await session.commit()

    async def permit(*_args, **_kwargs):
        return _AllQualityPermissions(), "owner"

    monkeypatch.setattr(
        sqlalchemy_validation_cycle,
        "_quality_actor_permissions",
        permit,
    )
    monkeypatch.setattr(
        sqlalchemy_quality_assessment,
        "_quality_actor_permissions",
        permit,
    )
    try:
        yield SimpleNamespace(engine=engine, factory=factory)
    finally:
        await engine.dispose()


@pytest.mark.parametrize("receipt_edition", [1, 2])
async def test_restore_reconciles_only_native_current_edition_and_keeps_history(
    cycle_rig, receipt_edition
):
    subject_id = "ideation-restore-edition"
    receipt_id = "restore-native-result"
    async with cycle_rig.factory() as session:
        session.add(Ideation(
            id=subject_id, board_id=BOARD_ID, title="Restore edition",
            created_by="owner", edition=2, version=9,
        ))
        session.add(_ambiguity_receipt(
            receipt_id=receipt_id, subject_id=subject_id,
            edition=receipt_edition, score=2, head_revision=3,
        ))
        await session.flush()
        session.add(QualityAssessmentHeadRow(
            board_id=BOARD_ID, subject_type="ideation", subject_id=subject_id,
            assessment_kind="ambiguity", receipt_id=receipt_id,
            revision=3, updated_at=NOW,
        ))
        await session.commit()

    subject = AssessmentSubjectRef(
        board_id=BOARD_ID, subject_type=AssessmentSubjectType.IDEATION,
        subject_id=subject_id, subject_version=9, subject_edition=2,
    )
    before = AssessmentLifecycleSubjectSnapshot(
        subject=subject, status="draft", archived=True,
    )
    transition = AssessmentLifecycleTransition(
        action=AssessmentLifecycleAction.RESTORE,
        before=before, after=replace(before, archived=False),
        idempotency_key="restore-native-edition", actor_id="owner", occurred_at=NOW,
    )
    async with cycle_rig.factory() as session:
        adapter = CommunitySqlAlchemyQualityAssessmentLifecycle(session)
        heads, receipts = await adapter.load_lifecycle_state(
            board_id=BOARD_ID, subject_type="ideation", subject_id=subject_id,
        )
        plan = QualityAssessmentLifecycleService().prepare_transition(
            transition, heads=heads, receipts=receipts,
        )
        await adapter.apply_lifecycle_plan(plan)
        await session.commit()

    async with cycle_rig.factory() as session:
        head = await session.get(QualityAssessmentHeadRow, (
            BOARD_ID, "ideation", subject_id, "ambiguity",
        ))
        assert (head.receipt_id if head else None) == (
            receipt_id if receipt_edition == 2 else None
        )
        if head:
            assert head.revision == 3
        receipt = await session.get(QualityAssessmentReceiptRow, receipt_id)
        assert receipt.subject_edition == receipt_edition
        assert receipt.subject_version == 7
        audit = await session.get(
            QualityAssessmentLifecycleTransitionRow, transition.transition_digest,
        )
        assert audit.head_rebuilds_json[0]["selected_state"] == (
            "current" if receipt_edition == 2 else None
        )
        assert "stale_transition_key" not in audit.head_rebuilds_json[0]
        # A retry uses the same transition and does not recreate a cleared head.
        await CommunitySqlAlchemyQualityAssessmentLifecycle(session).apply_lifecycle_plan(plan)
        await session.commit()


async def _count_selects(engine, operation):
    statements: list[str] = []

    def record(
        _connection,
        _cursor,
        statement,
        _parameters,
        _context,
        _executemany,
    ) -> None:
        if statement.lstrip().upper().startswith(("SELECT", "WITH")):
            statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        result = await operation
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    return result, statements


async def test_batch_of_fifty_is_summary_only_and_has_constant_select_budget(
    cycle_rig,
) -> None:
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    one = (ValidationCycleSubjectRef(AssessmentSubjectType.SPEC, "spec-cycle-00"),)
    fifty = tuple(
        ValidationCycleSubjectRef(
            AssessmentSubjectType.SPEC,
            f"spec-cycle-{index:02d}",
        )
        for index in range(50)
    )

    one_result, one_selects = await _count_selects(
        cycle_rig.engine,
        reader.get_validation_cycles(
            subjects=one,
            actor_id="owner",
            realm_scope=RealmScope.local(),
        ),
    )
    fifty_result, fifty_selects = await _count_selects(
        cycle_rig.engine,
        reader.get_validation_cycles(
            subjects=fifty,
            actor_id="owner",
            realm_scope=RealmScope.local(),
        ),
    )

    assert len(one_result) == 1
    assert len(fifty_result) == 50
    assert len(fifty_selects) == len(one_selects) == 5
    assert sum("validation_source_revisions" in statement for statement in fifty_selects) == 1
    assert all(item.planning_manifest is not None for item in fifty_result)
    assert all(item.previous_results == () for item in fifty_result)
    assert [item.subject_id for item in fifty_result] == [
        item.subject_id for item in fifty
    ]


async def test_cycle_exposes_current_manifest_and_hides_it_without_validation_read(cycle_rig, monkeypatch):
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    async def read():
        return await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC, subject_id="spec-cycle-00",
            actor_id="owner", realm_scope=RealmScope.local(), include_previous=False, offset=0, limit=25,
        )
    initial = await read()
    assert initial.planning_manifest.spec_id == initial.subject_id
    assert initial.planning_manifest.spec_version == initial.submission_fence.expected_subject_version
    assert project_validation_cycle(initial)["planning_manifest"] == initial.planning_manifest.model_dump(mode="json")
    async with cycle_rig.factory() as session:
        from sqlalchemy import text
        await session.execute(text("UPDATE specs SET evaluations='[]' WHERE id='spec-cycle-00'"))
        await session.commit()
    changed = await read()
    assert changed.planning_manifest.subject_revision > initial.planning_manifest.subject_revision
    _permit_only(monkeypatch, "spec.entity.read", "spec.checklist.read")
    hidden = await read()
    assert hidden.planning_manifest is None
    assert "planning_manifest" not in project_validation_cycle(hidden)


@pytest.mark.parametrize("only_decomposition", [False, True])
async def test_planning_read_keeps_providers_and_does_not_write(cycle_rig, monkeypatch, only_decomposition):
    from core.composition import isolated_runtime_provider_scope
    from core.runtime_context import current_runtime_values
    from core.ports.application_persistence import register_application_persistence_port
    from core.ports.relational_application import register_relational_application_adapter
    from pulse_lite.adapters.sqlalchemy_application_persistence import CommunitySqlAlchemyApplicationPersistence
    from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
    from core.ports.relational_services import register_resource_gate_adapter_factory
    from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter

    statements = []
    commits = []

    def record(_conn, _cursor, statement, *_args):
        statements.append(statement.lstrip().split()[0].upper())

    def committed(_conn):
        commits.append(True)

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    arguments = dict(subject_type=AssessmentSubjectType.SPEC, subject_id="spec-cycle-00",
                     actor_id="owner", realm_scope=RealmScope.local(),
                     include_previous=False, offset=0, limit=25)
    before = await reader.get_validation_cycle(**arguments)
    original_permissions = sqlalchemy_validation_cycle._quality_actor_permissions
    if only_decomposition:
        _permit_only(monkeypatch, "spec.entity.read", "spec.evaluations.read")
        with pytest.raises(ValidationCycleReadAccessDenied):
            await reader.get_validation_cycle(**arguments)
    with isolated_runtime_provider_scope():
        register_application_persistence_port(CommunitySqlAlchemyApplicationPersistence())
        register_relational_application_adapter(CommunityRelationalApplicationAdapter())
        register_resource_gate_adapter_factory(CommunitySqlAlchemyResourceGateAdapter)
        registry = current_runtime_values()
        providers = registry.snapshot()
        event.listen(cycle_rig.engine.sync_engine, "before_cursor_execute", record)
        event.listen(cycle_rig.engine.sync_engine, "commit", committed)
        try:
            result = await reader.get_validation_cycle(**arguments, include_planning=True)
        finally:
            event.remove(cycle_rig.engine.sync_engine, "before_cursor_execute", record)
            event.remove(cycle_rig.engine.sync_engine, "commit", committed)
        assert current_runtime_values() is registry
        assert all(registry.resolve(key) is value for key, value in providers.items())
        # Native read observability may allocate its bounded sample buffer;
        # composing the read must never install or replace runtime providers.
        added = set(registry.snapshot()) - set(providers)
        assert all(key.startswith("observability.samples.") for key in added)
    components = {item.key: item for item in result.planning_readiness.components}
    assert result.validation_summary.edition == result.edition
    assert result.validation_summary.verdict in {'not_validated', 'unavailable'}
    assert project_validation_cycle(result)['validation_summary'] == result.validation_summary.to_dict()
    assert 'validation_summary' not in project_validation_cycle(before)
    from pulse_lite.api.validation_cycles import SpecValidationCycleResponse
    assert SpecValidationCycleResponse.model_validate(project_validation_cycle(result)).validation_summary.edition == result.edition
    assert components["spec_validation"].native_result == (None if only_decomposition else "missing")
    if only_decomposition:
        assert result.visible_sections == ()
        assert result.planning_manifest is None
        assert "current_result" not in project_validation_cycle(result)
    assert components["decomposition"].state == "blocked"
    assert components["decision_verification"].native_result == "not_applicable"
    if only_decomposition:
        assert components["task_requirement_links"].state == "unavailable"
        assert result.validation_summary.verdict == 'unavailable'
        assert result.validation_summary.blockers_count is None
        assert result.validation_summary.exception_count is None
    else:
        assert components["task_requirement_links"].state != "unavailable"
    assert not commits
    assert not set(statements) & {"INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "ALTER", "DROP"}
    monkeypatch.setattr(sqlalchemy_validation_cycle, "_quality_actor_permissions", original_permissions)
    after = await reader.get_validation_cycle(**arguments)
    assert before == after
    if not only_decomposition:
        assert result.planning_manifest == before.planning_manifest


async def test_workspace_metadata_is_bounded_and_tracks_card_changes_without_spec_version(cycle_rig):
    from sqlalchemy import text
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery
    from pulse_lite.adapters.sqlalchemy_models import Card

    async with cycle_rig.factory() as session:
        session.add(Card(id="workspace-card", board_id=BOARD_ID, spec_id="spec-cycle-00",
                         title="Before", created_by="owner"))
        await session.commit()
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    subjects = [{"subject_type": "spec", "subject_id": f"spec-cycle-{index:02d}"} for index in range(49)]
    subjects.append({"subject_type": "card", "subject_id": "workspace-card"})
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=subjects)
    async def read(query):
        return await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())
    before, statements = await _count_selects(cycle_rig.engine, read(query))
    _, one_statements = await _count_selects(cycle_rig.engine, read(query.model_copy(update={"subjects": query.subjects[:1]})))
    assert len(statements) == len(one_statements) == 2  # Permissions isolated by cycle_rig.
    assert all("description" not in sql.lower() and "evaluations" not in sql.lower() for sql in statements)
    async with cycle_rig.factory() as session:
        await session.execute(text("UPDATE cards SET title='After' WHERE id='workspace-card'"))
        await session.commit()
    after = await read(query)
    assert after.subjects[0].token.revision > before.subjects[0].token.revision
    assert after.subjects[-1].token.revision > before.subjects[-1].token.revision
    assert after.subjects[1:-1] == before.subjects[1:-1]
    async with cycle_rig.factory() as session:
        assert (await session.get(Spec, "spec-cycle-00")).version == 1
        await session.execute(text("DELETE FROM cards WHERE id='workspace-card'"))
        await session.commit()
    deleted = await read(query)
    assert deleted.subjects[-1].token is None


@pytest.mark.parametrize("kind", ["spec", "card"])
async def test_workspace_collection_detects_unknown_insert_edit_delete_and_rollback(cycle_rig, kind):
    from sqlalchemy import text
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery
    from pulse_lite.adapters.sqlalchemy_models import Card

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=[
        {"subject_type": kind + "_collection", "subject_id": BOARD_ID},
    ])
    async def read():
        return await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())

    before, statements = await _count_selects(cycle_rig.engine, read())
    assert len(statements) == 2  # Permission resolution isolated by cycle_rig.
    assert all("description" not in sql.lower() and "evaluations" not in sql.lower() for sql in statements)
    assert before.subjects[0].token is not None  # Even an empty Card collection.
    identity = "spec-cycle-99" if kind == "spec" else "new-card-not-in-client"
    async with cycle_rig.factory() as session:
        session.add(_spec(99) if kind == "spec" else Card(
            id=identity, board_id=BOARD_ID, spec_id="spec-cycle-00", title="New", created_by="owner",
        ))
        await session.commit()
    inserted = await read()
    assert inserted.authority == before.authority
    assert inserted.subjects[0].token.revision > before.subjects[0].token.revision
    async with cycle_rig.factory() as session:
        await session.execute(text(f"UPDATE {kind}s SET title='Rolled back' WHERE id=:id"), {"id": identity})
        await session.rollback()
    assert await read() == inserted
    async with cycle_rig.factory() as session:
        await session.execute(text(f"UPDATE {kind}s SET title='Edited' WHERE id=:id"), {"id": identity})
        await session.commit()
    edited = await read()
    assert edited.subjects[0].token.revision > inserted.subjects[0].token.revision
    async with cycle_rig.factory() as session:
        await session.execute(text(f"DELETE FROM {kind}s WHERE id=:id"), {"id": identity})
        await session.commit()
    deleted = await read()
    assert deleted.subjects[0].token.revision > edited.subjects[0].token.revision
    assert deleted.authority == before.authority


@pytest.mark.parametrize("kind", ["spec", "card"])
async def test_workspace_collection_requires_entity_read_and_existing_metadata(cycle_rig, monkeypatch, kind):
    from sqlalchemy import text
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery
    from core.ports.validation_cycle import WorkspaceRevisionsUnavailable

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=[
        {"subject_type": kind + "_collection", "subject_id": BOARD_ID},
    ])
    _permit_only(monkeypatch, "spec.validation.read")
    with pytest.raises(ValidationCycleReadAccessDenied):
        await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())
    _permit_only(monkeypatch, kind + ".entity.read")
    assert (await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())).subjects[0].token
    async with cycle_rig.engine.begin() as connection:
        # Explicit damaged-store fixture; runtime never reconstructs this token.
        await connection.execute(text("DROP TRIGGER validation_revision_no_delete"))
        await connection.execute(text("DELETE FROM validation_source_revisions WHERE scope_kind=:kind AND scope_id=:board"),
                                 {"kind": kind + "_collection", "board": BOARD_ID})
    with pytest.raises(WorkspaceRevisionsUnavailable):
        await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())


async def test_workspace_metadata_reauthorizes_and_hides_foreign_subjects(cycle_rig, monkeypatch):
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=[
        {"subject_type": "spec", "subject_id": "spec-cycle-00"},
        {"subject_type": "spec", "subject_id": "missing-or-other-board"},
    ])
    result = await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())
    assert result.subjects[0].token is not None and result.subjects[1].token is None
    _permit_only(monkeypatch, "spec.validation.read")
    with pytest.raises(ValidationCycleReadAccessDenied):
        await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())
    _permit_only(monkeypatch, "spec.entity.read")
    async with cycle_rig.factory() as session:
        board = await session.get(Board, BOARD_ID)
        board.realm_id = "another-realm"
        await session.commit()
    with pytest.raises(ValidationCycleSubjectNotFound):
        await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())


async def test_workspace_authority_and_subject_tokens_share_a_snapshot(cycle_rig, monkeypatch):
    from sqlalchemy import text
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery

    async with cycle_rig.engine.connect() as connection:
        await connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=[
        {"subject_type": "spec", "subject_id": "spec-cycle-00"},
    ])
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    async def read():
        return await reader.get_workspace_revisions(query, actor_id="owner", realm_scope=RealmScope.local())
    before = await read()
    reached, release = asyncio.Event(), asyncio.Event()
    original = sqlalchemy_validation_cycle._quality_actor_permissions
    async def hold(*args, **kwargs):
        result = await original(*args, **kwargs)
        reached.set()
        await release.wait()
        return result
    monkeypatch.setattr(sqlalchemy_validation_cycle, "_quality_actor_permissions", hold)
    pending = asyncio.create_task(read())
    await asyncio.wait_for(reached.wait(), 5)
    try:
        async with cycle_rig.factory() as session:
            await session.execute(text("UPDATE specs SET title='Changed concurrently' WHERE id='spec-cycle-00'"))
            await session.execute(text("UPDATE boards SET settings='{}' WHERE id=:id"), {"id": BOARD_ID})
            await session.commit()
    finally:
        release.set()
    during = await asyncio.wait_for(pending, 5)
    assert during == before
    monkeypatch.setattr(sqlalchemy_validation_cycle, "_quality_actor_permissions", original)
    after = await read()
    assert after.subjects[0].token.revision > before.subjects[0].token.revision
    assert after.authority.revision > before.authority.revision


async def test_workspace_missing_revision_fails_closed(cycle_rig):
    from sqlalchemy import text
    from core.domain.workspace_revisions import WorkspaceRevisionsQuery
    from core.ports.validation_cycle import WorkspaceRevisionsUnavailable

    async with cycle_rig.engine.begin() as connection:
        # Deliberate damaged-store fixture; normal runtime guards forbid this.
        await connection.execute(text("DROP TRIGGER validation_revision_no_delete"))
        await connection.execute(text("DELETE FROM validation_source_revisions WHERE scope_kind='spec' AND scope_id='spec-cycle-00'"))
    query = WorkspaceRevisionsQuery(board_id=BOARD_ID, subjects=[
        {"subject_type": "spec", "subject_id": "spec-cycle-00"},
    ])
    with pytest.raises(WorkspaceRevisionsUnavailable):
        await CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory).get_workspace_revisions(
            query, actor_id="owner", realm_scope=RealmScope.local(),
        )


@pytest.mark.parametrize("foreign_realm", [False, True])
async def test_single_and_batch_cycle_enforce_requested_board_and_realm(cycle_rig, foreign_realm):
    # The fixture grants all read permissions: scope must be checked separately.
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    if foreign_realm:
        async with cycle_rig.factory() as session:
            board = await session.get(Board, BOARD_ID)
            board.realm_id = "other-realm"
            await session.commit()
    requested_board = BOARD_ID if foreign_realm else "different-board"
    with pytest.raises(ValidationCycleSubjectNotFound):
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC, subject_id="spec-cycle-00",
            actor_id="owner", realm_scope=RealmScope.local(), board_id=requested_board,
            include_previous=False, offset=0, limit=25,
        )
    with pytest.raises(ValidationCycleSubjectNotFound):
        await reader.get_validation_cycles(
            subjects=(ValidationCycleSubjectRef(AssessmentSubjectType.SPEC, "spec-cycle-00"),),
            actor_id="owner", realm_scope=RealmScope.local(), board_id=requested_board,
        )


async def test_cycle_manifest_shares_snapshot_with_results_during_concurrent_card_write(cycle_rig, monkeypatch):
    from pulse_lite.adapters.sqlalchemy_models import Card

    async with cycle_rig.engine.connect() as connection:
        await connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    arguments = dict(
        subjects=(ValidationCycleSubjectRef(AssessmentSubjectType.SPEC, "spec-cycle-00"),),
        actor_id="owner", realm_scope=RealmScope.local(),
    )
    before, = await reader.get_validation_cycles(**arguments)
    reached = asyncio.Event()
    release = asyncio.Event()
    original = reader._batch_spec_checks

    async def hold(*args, **kwargs):
        checks = await original(*args, **kwargs)
        reached.set()
        await release.wait()
        return checks

    monkeypatch.setattr(reader, "_batch_spec_checks", hold)
    pending = asyncio.create_task(reader.get_validation_cycles(**arguments))
    await asyncio.wait_for(reached.wait(), 5)
    try:
        async with cycle_rig.factory() as session:
            session.add(Card(id="concurrent-card", board_id=BOARD_ID, spec_id="spec-cycle-00",
                             title="Added during read", created_by="owner"))
            await session.commit()
    finally:
        release.set()
    during, = await asyncio.wait_for(pending, 5)
    assert during.planning_manifest == before.planning_manifest
    monkeypatch.setattr(reader, "_batch_spec_checks", original)
    after, = await reader.get_validation_cycles(**arguments)
    assert after.planning_manifest.subject_revision > before.planning_manifest.subject_revision


async def test_cycle_keeps_history_findings_and_audit_lazy(cycle_rig) -> None:
    current_digest = {
        name: character * 64
        for name, character in zip(
            (
                "content",
                "clarification",
                "ruleset",
                "taxonomy",
                "policy",
                "input",
            ),
            "abcdef",
            strict=True,
        )
    }
    async with cycle_rig.factory() as session:
        spec = await session.get(Spec, "spec-cycle-00")
        assert spec is not None
        spec.edition = 2
        spec.version = 3
        spec.current_validation_id = "validation-current"
        spec.validations = [
            {
                **native_validation("validation-previous", 1),
                "id": "validation-previous",
                "receipt_id": "validation-previous",
                "edition": 1,
                "validation_edition": 1,
                "subject_version": 1,
                "head_revision": 1,
                "confidence": 72,
                "confidence_justification": "Previous human assessment.",
                "outcome": "success",
                "digests": current_digest,
                "clarity_justification": "technical history" * 100,
            },
            {
                **native_validation("validation-current", 2),
                "id": "validation-current",
                "receipt_id": "validation-current",
                "edition": 2,
                "validation_edition": 2,
                "subject_version": 3,
                "head_revision": 2,
                "confidence": 91,
                "confidence_justification": "Current human assessment.",
                "outcome": "success",
                "digests": current_digest,
                "clarity_justification": "technical current" * 100,
            },
        ]
        await session.commit()

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    cycle, statements = await _count_selects(
        cycle_rig.engine,
        reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id="spec-cycle-00",
            include_previous=False,
            offset=0,
            limit=25,
            actor_id="owner",
            realm_scope=RealmScope.local(),
        ),
    )
    payload = project_validation_cycle(cycle)
    encoded = json.dumps(payload)

    assert payload["previous_result_count"] == 1
    assert payload["previous_results"] == []
    assert "digests" not in encoded
    assert "findings" not in encoded
    assert "technical current" not in encoded
    assert "technical history" not in encoded
    assert all("quality_findings" not in statement.lower() for statement in statements)

    audit = await reader.get_result_technical_audit(
        subject_type=AssessmentSubjectType.SPEC,
        subject_id="spec-cycle-00",
        result_id="validation-current",
        result_type=ValidationCycleResultType.SPEC_VALIDATION,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    audit_payload = project_validation_technical_audit(audit)
    assert audit_payload["technical_audit"]["digests"] == current_digest


async def test_current_ambiguity_projects_real_edition_gate_outcomes(
    cycle_rig,
) -> None:
    failed_id = "ideation-gate-failed"
    skipped_id = "ideation-gate-skipped"
    async with cycle_rig.factory() as session:
        board = await session.get(Board, BOARD_ID)
        assert board is not None
        board.settings = {
            "require_ideation_ambiguity_gate": True,
            "max_ideation_ambiguity": 2,
        }
        session.add_all(
            (
                Ideation(
                    id=failed_id,
                    board_id=BOARD_ID,
                    title="Failed current ambiguity gate",
                    status=IdeationStatus.EVALUATING,
                    edition=2,
                    version=7,
                    skip_ambiguity_gate=True,
                    skip_ambiguity_gate_edition=1,
                    created_by="owner",
                ),
                Ideation(
                    id=skipped_id,
                    board_id=BOARD_ID,
                    title="Skipped current ambiguity gate",
                    status=IdeationStatus.EVALUATING,
                    edition=2,
                    version=7,
                    skip_ambiguity_gate=True,
                    skip_ambiguity_gate_edition=2,
                    created_by="owner",
                ),
                _ambiguity_receipt(
                    receipt_id="ambiguity-failed-previous",
                    subject_id=failed_id,
                    edition=1,
                    score=1,
                    head_revision=1,
                ),
                _ambiguity_receipt(
                    receipt_id="ambiguity-failed-current",
                    subject_id=failed_id,
                    edition=2,
                    score=4,
                    head_revision=2,
                ),
                _ambiguity_receipt(
                    receipt_id="ambiguity-skipped-current",
                    subject_id=skipped_id,
                    edition=2,
                    score=5,
                    head_revision=1,
                ),
                QualityAssessmentHeadRow(
                    board_id=BOARD_ID,
                    subject_type="ideation",
                    subject_id=failed_id,
                    assessment_kind="ambiguity",
                    receipt_id="ambiguity-failed-current",
                    revision=2,
                    updated_at=NOW,
                ),
                QualityAssessmentHeadRow(
                    board_id=BOARD_ID,
                    subject_type="ideation",
                    subject_id=skipped_id,
                    assessment_kind="ambiguity",
                    receipt_id="ambiguity-skipped-current",
                    revision=1,
                    updated_at=NOW,
                ),
            )
        )
        await session.commit()

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    failed_cycle = await reader.get_validation_cycle(
        subject_type=AssessmentSubjectType.IDEATION,
        subject_id=failed_id,
        include_previous=True,
        offset=0,
        limit=25,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    failed_payload = project_validation_cycle(failed_cycle)

    assert failed_payload["current_result"]["status"] == "failed"
    assert failed_payload["current_result"]["summary"]["score"] == 4
    assert failed_payload["current_result"]["summary"]["threshold"] == 2
    assert failed_payload["current_result"]["summary"]["enabled"] is True
    assert failed_payload["current_result"]["summary"]["allowed"] is False
    assert failed_payload["current_result"]["summary"]["skipped"] is False
    assert failed_payload["current_result"]["summary"]["reason_code"] == (
        "ambiguity_score_exceeds_threshold"
    )
    assert failed_payload["previous_result_count"] == 1
    assert failed_payload["previous_results"][0]["subject_edition"] == 1
    assert failed_payload["previous_results"][0]["status"] == "completed"

    batch = await reader.get_validation_cycles(
        subjects=(
            ValidationCycleSubjectRef(AssessmentSubjectType.IDEATION, failed_id),
            ValidationCycleSubjectRef(AssessmentSubjectType.IDEATION, skipped_id),
        ),
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    batch_payload = tuple(project_validation_cycle(item) for item in batch)

    assert batch_payload[0]["current_result"]["status"] == "failed"
    assert batch_payload[0]["current_result"]["summary"]["threshold"] == 2
    assert batch_payload[1]["current_result"]["status"] == "passed"
    assert batch_payload[1]["current_result"]["summary"]["skipped"] is True
    assert batch_payload[1]["current_result"]["summary"]["reason_code"] == (
        "ambiguity_gate_skipped"
    )


async def test_refinement_cycle_loads_board_settings_for_single_and_batch(
    cycle_rig,
) -> None:
    refinement_id = "refinement-current-ambiguity"
    async with cycle_rig.factory() as session:
        board = await session.get(Board, BOARD_ID)
        assert board is not None
        board.settings = {
            "require_refinement_ambiguity_gate": True,
            "max_refinement_ambiguity": 2,
        }
        session.add_all(
            (
                Refinement(
                    id=refinement_id,
                    ideation_id="ideation-refinement-parent",
                    board_id=BOARD_ID,
                    title="Current refinement ambiguity",
                    status=RefinementStatus.APPROVED,
                    edition=2,
                    version=7,
                    created_by="owner",
                ),
                Ideation(
                    id="ideation-refinement-parent",
                    board_id=BOARD_ID,
                    title="Refinement parent",
                    status=IdeationStatus.DONE,
                    edition=1,
                    version=1,
                    created_by="owner",
                ),
                _ambiguity_receipt(
                    receipt_id="refinement-ambiguity-current",
                    subject_id=refinement_id,
                    edition=2,
                    score=4,
                    head_revision=1,
                    subject_type="refinement",
                ),
                QualityAssessmentHeadRow(
                    board_id=BOARD_ID,
                    subject_type="refinement",
                    subject_id=refinement_id,
                    assessment_kind="ambiguity",
                    receipt_id="refinement-ambiguity-current",
                    revision=1,
                    updated_at=NOW,
                ),
            )
        )
        await session.commit()

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    single = await reader.get_validation_cycle(
        subject_type=AssessmentSubjectType.REFINEMENT,
        subject_id=refinement_id,
        include_previous=False,
        offset=0,
        limit=25,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    batch = await reader.get_validation_cycles(
        subjects=(
            ValidationCycleSubjectRef(
                AssessmentSubjectType.REFINEMENT,
                refinement_id,
            ),
        ),
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )

    for cycle in (single, batch[0]):
        payload = project_validation_cycle(cycle)
        assert payload["current_result"]["status"] == "failed"
        assert payload["current_result"]["summary"]["enabled"] is True
        assert payload["current_result"]["summary"]["threshold"] == 2
        assert payload["current_result"]["summary"]["reason_code"] == (
            "ambiguity_score_exceeds_threshold"
        )


async def test_requirement_lint_result_has_subject_scoped_technical_audit(
    cycle_rig,
) -> None:
    digest = "a" * 64
    async with cycle_rig.factory() as session:
        spec = await session.get(Spec, "spec-cycle-01")
        assert spec is not None
        spec.edition = 2
        spec.version = 4
        session.add(
            QualityAssessmentReceiptRow(
                id="lint-result-1",
                board_id=BOARD_ID,
                subject_type="spec",
                subject_id=spec.id,
                subject_version=4,
                subject_edition=2,
                assessment_kind="requirement_lint",
                origin="human_or_agent",
                source="native",
                channel="rest:requirement_lint",
                outcome="advisory",
                scale_kind="finding_count",
                scale_minimum=0,
                scale_maximum=100,
                scale_direction="lower_better",
                score=2,
                justification="Two findings require human attention.",
                content_digest=digest,
                clarification_digest=digest,
                ruleset_digest=digest,
                taxonomy_digest=digest,
                policy_digest=digest,
                input_digest=digest,
                canonicalization_version="quality-canonicalization/v1",
                ruleset_version="requirement-lint/v1",
                taxonomy_version="ambiguity-taxonomy/v1",
                analyzer_version="external-agent",
                policy_version="quality-policy/v1",
                run_identity_digest=digest,
                authority_digest=digest,
                idempotency_key="lint-result-1",
                request_digest=digest,
                created_by="external-agent",
                created_at=NOW,
                predecessor_receipt_id=None,
                contract_version="quality-assessment/v1",
                event_id="lint-event-1",
                history_id="lint-history-1",
                outbox_id="lint-outbox-1",
                head_revision=1,
            )
        )
        await session.commit()

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    audit = await reader.get_result_technical_audit(
        subject_type=AssessmentSubjectType.SPEC,
        subject_id="spec-cycle-01",
        result_id="lint-result-1",
        result_type=ValidationCycleResultType.REQUIREMENT_LINT,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )

    assert audit.result_id == "lint-result-1"
    assert audit.subject_edition == 2
    assert audit.technical_audit.receipt_id == "lint-result-1"
    assert audit.technical_audit.subject_version == 4


async def test_native_previous_edition_ambiguity_is_previous_only_and_auditable(
    cycle_rig,
) -> None:
    digest = "b" * 64
    async with cycle_rig.factory() as session:
        session.add(
            Ideation(
                id="ideation-native-ambiguity",
                board_id=BOARD_ID,
                title="Native ambiguity",
                created_by="owner",
                edition=2,
                version=3,
            )
        )
        session.add(
            QualityAssessmentReceiptRow(
                id="ambiguity-previous",
                board_id=BOARD_ID,
                subject_type="ideation",
                subject_id="ideation-native-ambiguity",
                subject_version=1,
                subject_edition=1,
                assessment_kind="ambiguity",
                origin="human_or_agent",
                source="native",
                channel="mcp",
                outcome="recorded",
                scale_kind="ambiguity_score",
                scale_minimum=1,
                scale_maximum=5,
                scale_direction="lower_better",
                score=2,
                justification="Recorded in the previous lifecycle edition.",
                content_digest=digest,
                clarification_digest=digest,
                ruleset_digest=digest,
                taxonomy_digest=digest,
                policy_digest=digest,
                input_digest=digest,
                canonicalization_version="quality-canonicalization/v1",
                ruleset_version="ambiguity/v1",
                taxonomy_version="ambiguity-taxonomy/v1",
                analyzer_version="reviewer",
                policy_version="quality-policy/v1",
                run_identity_digest=digest,
                authority_digest=digest,
                idempotency_key="ambiguity-previous",
                request_digest=digest,
                created_by="reviewer",
                created_at=NOW,
                predecessor_receipt_id=None,
                contract_version="quality-assessment/v1",
                event_id="ambiguity-native-event",
                history_id="ambiguity-native-history",
                outbox_id="ambiguity-native-outbox",
                head_revision=1,
            )
        )
        session.add(
            QualityAssessmentHeadRow(
                board_id=BOARD_ID,
                subject_type="ideation",
                subject_id="ideation-native-ambiguity",
                assessment_kind="ambiguity",
                receipt_id="ambiguity-previous",
                revision=1,
                updated_at=NOW,
            )
        )
        await session.commit()

    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    cycle = await reader.get_validation_cycle(
        subject_type=AssessmentSubjectType.IDEATION,
        subject_id="ideation-native-ambiguity",
        include_previous=True,
        offset=0,
        limit=25,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    batch = await reader.get_validation_cycles(
        subjects=(
            ValidationCycleSubjectRef(
                AssessmentSubjectType.IDEATION,
                "ideation-native-ambiguity",
            ),
        ),
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )

    assert cycle.current_result is None
    assert cycle.previous_result_count == 1
    assert cycle.previous_results[0].subject_edition == 1
    assert batch[0].current_result is None
    assert batch[0].previous_result_count == 1
    assert (
        project_validation_cycle(cycle)["previous_results"][0]["subject_edition"]
        == 1
    )

    audit = await reader.get_result_technical_audit(
        subject_type=AssessmentSubjectType.IDEATION,
        subject_id="ideation-native-ambiguity",
        result_id="ambiguity-previous",
        result_type=ValidationCycleResultType.AMBIGUITY_ASSESSMENT,
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )
    assert audit.subject_edition == 1
    assert audit.technical_audit.exceptions == ()
    assert project_validation_technical_audit(audit)["subject_edition"] == 1


async def test_null_edition_spec_validation_is_refused_without_repair(cycle_rig):
    record = {"id": "incompatible", "receipt_id": "incompatible", "edition": None,
        "validation_edition": None, "subject_version": 1, "head_revision": 1,
        "outcome": "success", "digests": {}}
    async with cycle_rig.factory() as session:
        spec = await session.get(Spec, "spec-cycle-04")
        spec.validations = [record]
        spec.current_validation_id = "incompatible"
        await session.commit()
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)
    for include_previous in (False, True):
        with pytest.raises(ValueError, match="spec_validation_edition_required"):
            await reader.get_validation_cycle(subject_type=AssessmentSubjectType.SPEC,
                subject_id="spec-cycle-04", include_previous=include_previous, offset=0, limit=25,
                actor_id="owner", realm_scope=RealmScope.local())
    with pytest.raises(ValueError, match="spec_validation_edition_required"):
        await reader.get_validation_cycles(subjects=(ValidationCycleSubjectRef(
            AssessmentSubjectType.SPEC, "spec-cycle-04"),), actor_id="owner", realm_scope=RealmScope.local())
    with pytest.raises(ValueError, match="spec_validation_edition_required"):
        await reader.get_result_technical_audit(subject_type=AssessmentSubjectType.SPEC,
            subject_id="spec-cycle-04", result_id="incompatible",
            result_type=ValidationCycleResultType.SPEC_VALIDATION, actor_id="owner", realm_scope=RealmScope.local())
    async with cycle_rig.factory() as session:
        spec = await session.get(Spec, "spec-cycle-04")
        assert spec.validations == [record]
        assert spec.current_validation_id == "incompatible"


async def test_requirement_lint_preflight_closes_transaction_before_agent_wait(
    cycle_rig,
) -> None:
    sessions: list[AsyncSession] = []

    def tracked_factory() -> AsyncSession:
        session = cycle_rig.factory()
        sessions.append(session)
        return session

    reader = CommunitySqlAlchemyQualityAssessmentPreflightReader(tracked_factory)
    preflight = await reader.resolve_requirement_lint_preflight(
        spec_id="spec-cycle-02",
        actor_id="owner",
        realm_scope=RealmScope.local(),
    )

    assert preflight.subject_edition == 1
    assert sessions and all(not session.in_transaction() for session in sessions)
    await asyncio.sleep(0)
    assert all(not session.in_transaction() for session in sessions)


async def test_twenty_concurrent_cycle_reads_do_not_lock_sqlite(cycle_rig) -> None:
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    results = await asyncio.wait_for(
        asyncio.gather(
            *(
                reader.get_validation_cycle(
                    subject_type=AssessmentSubjectType.SPEC,
                    subject_id="spec-cycle-03",
                    include_previous=False,
                    offset=0,
                    limit=25,
                    actor_id="owner",
                    realm_scope=RealmScope.local(),
                )
                for _ in range(20)
            )
        ),
        timeout=20,
    )

    assert len(results) == 20
    assert {item.subject_id for item in results} == {"spec-cycle-03"}


async def test_lint_findings_are_advisory_not_a_request_to_run_lint_again() -> None:
    assert _spec_remaining_actions(
        lint_status="needs_attention",
        checklist_status="passed",
        has_current_validation=False,
    ) == ("submit_spec_validation",)


async def _seed_authorization_results(cycle_rig, spec_id: str) -> None:
    digests = {
        name: character * 64
        for name, character in zip(
            ("content", "clarification", "ruleset", "taxonomy", "policy", "input"),
            "abcdef",
            strict=True,
        )
    }
    async with cycle_rig.factory() as session:
        spec = await session.get(Spec, spec_id)
        assert spec is not None
        spec.edition = 2
        spec.version = 4
        spec.current_validation_id = f"{spec_id}-validation"
        spec.validations = [
            {
                **native_validation(f"{spec_id}-validation", 2),
                "id": f"{spec_id}-validation",
                "receipt_id": f"{spec_id}-validation",
                "edition": 2,
                "validation_edition": 2,
                "subject_version": 4,
                "head_revision": 1,
                "confidence": 91,
                "outcome": "success",
                "confidence_justification": "Restricted validation justification.",
                "digests": digests,
            }
        ]
        lint = _requirement_lint_receipt(
            receipt_id=f"{spec_id}-lint",
            spec_id=spec_id,
            edition=2,
            score=2,
        )
        session.add(lint)
        session.add(
            QualityAssessmentHeadRow(
                board_id=BOARD_ID,
                subject_type="spec",
                subject_id=spec_id,
                assessment_kind="requirement_lint",
                receipt_id=lint.id,
                revision=1,
                updated_at=NOW,
            )
        )
        await session.commit()


async def _seed_policy_exception_rows(cycle_rig, spec_id: str) -> None:
    digest = "9" * 64
    skip_event_id = "8" * 64
    waiver_event_id = "7" * 64
    async with cycle_rig.factory() as session:
        session.add(
            SemanticGuidelineSkipRow(
                event_id=skip_event_id,
                predecessor_event_id=None,
                skip_id="skip-authz",
                skip_revision=1,
                event_type="create",
                from_status=None,
                status="active",
                board_id=BOARD_ID,
                subject_type="spec",
                subject_id=spec_id,
                subject_version=4,
                validation_edition=2,
                subject_content_digest=digest,
                guideline_id="guideline-authz",
                revision_id="revision-authz",
                revision_digest=digest,
                binding_id="binding-authz",
                binding_revision=1,
                configuration_digest=digest,
                scope_digest=digest,
                reason="Policy skip visible only to assessment readers.",
                created_by="owner",
                created_at=NOW,
                actor_id="owner",
                actor_kind="human",
                occurred_at=NOW,
                revoked_by=None,
                revoked_at=None,
                revocation_reason=None,
                skip_digest=digest,
                idempotency_key="skip-authz-key",
                request_digest=digest,
            )
        )
        waiver = SemanticGuidelineWaiverRow(
            waiver_id="waiver-authz",
            board_id=BOARD_ID,
            metric_result_id="metric-result-authz",
            finding_id="finding-authz",
            receipt_id="policy-receipt-authz",
            subject_type="spec",
            subject_id=spec_id,
            subject_version=4,
            validation_edition=2,
            subject_content_digest=digest,
            receipt_digest=digest,
            guideline_id="guideline-authz",
            revision_id="revision-authz",
            revision_digest=digest,
            binding_id="binding-authz",
            binding_revision=1,
            configuration_digest=digest,
            metric_id="metric-authz",
            metric_code="metric.authz",
            metric_result_digest=digest,
            finding_digest=digest,
            scope_digest=digest,
            justification="Restricted waiver reason.",
            evidence_refs=[],
            requested_by="owner",
            requested_at=NOW,
            original_expires_at=None,
            status="requested",
            waiver_revision=1,
            expires_at=None,
            last_event_id=waiver_event_id,
            last_event_type="request",
            last_event_at=NOW,
            reviewed_by=None,
            reviewed_at=None,
            review_reason=None,
            revoked_by=None,
            revoked_at=None,
            expire_reason_code=None,
            head_digest=digest,
            idempotency_key="waiver-authz-key",
            request_digest=digest,
            assessment_assessor_id="assessor-authz",
            last_event_idempotency_key="waiver-event-authz-key",
            last_revalidation_status=None,
            last_revalidation_current=None,
            last_revalidation_reason_code=None,
            last_revalidation_evaluated_at=None,
            last_revalidation_currentness_reasons=[],
            last_revalidation_scheduled_expiry_observed=False,
        )
        waiver_event = SemanticGuidelineWaiverEventRow(
            event_id=waiver_event_id,
            predecessor_event_id=None,
            waiver_id=waiver.waiver_id,
            board_id=BOARD_ID,
            validation_edition=2,
            waiver_revision=1,
            event_type="request",
            from_status=None,
            to_status="requested",
            actor_id="owner",
            occurred_at=NOW,
            reason="Restricted waiver reason.",
            evidence_refs=[],
            expires_at=None,
            scope_digest=digest,
            waiver_digest=digest,
            reviewed_by=None,
            reviewed_at=None,
            review_reason=None,
            revoked_by=None,
            revoked_at=None,
            expire_reason_code=None,
            idempotency_key="waiver-event-authz-key",
            request_digest=digest,
            evaluated_at=None,
            revalidation_status=None,
            revalidation_current=None,
            revalidation_reason_code=None,
            currentness_reasons=[],
            scheduled_expiry_observed=False,
        )
        session.add_all((waiver, waiver_event))
        await session.commit()


@pytest.mark.parametrize(
    ("leaf", "expected_sections", "expected_checks", "primary_visible"),
    (
        (
            "spec.validation.read",
            ["spec_validation"],
            [],
            True,
        ),
        (
            "spec.quality.read",
            ["requirement_lint"],
            ["requirement_lint"],
            False,
        ),
        (
            "spec.checklist.read",
            ["curated_checklist"],
            ["curated_checklist"],
            False,
        ),
    ),
)
async def test_single_spec_cycle_projects_only_the_authorized_leaf(
    cycle_rig,
    monkeypatch,
    leaf: str,
    expected_sections: list[str],
    expected_checks: list[str],
    primary_visible: bool,
) -> None:
    await _seed_authorization_results(cycle_rig, "spec-cycle-05")
    _permit_only(monkeypatch, "spec.entity.read", leaf)
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    payload = project_validation_cycle(
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id="spec-cycle-05",
            include_previous=True,
            offset=0,
            limit=25,
            actor_id="partial-reader",
            realm_scope=RealmScope.local(),
        )
    )

    assert payload["visible_sections"] == expected_sections
    assert [item["result_type"] for item in payload["checks"]] == expected_checks
    primary_keys = {
        "cycle_state",
        "current_result",
        "previous_result_count",
        "previous_results",
        "submission_fence",
    }
    if primary_visible:
        assert primary_keys <= payload.keys()
        assert payload["current_result"]["summary"]["confidence"] == 91
        assert "general_justification" not in payload["current_result"]["summary"]
    else:
        assert primary_keys.isdisjoint(payload)
        assert "Restricted validation justification." not in json.dumps(payload)


async def test_spec_cycle_projects_an_authorized_combination_without_cross_leaks(
    cycle_rig,
    monkeypatch,
) -> None:
    await _seed_authorization_results(cycle_rig, "spec-cycle-06")
    _permit_only(
        monkeypatch,
        "spec.entity.read",
        "spec.quality.read",
        "guidelines.assessments.read",
    )
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    payload = project_validation_cycle(
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id="spec-cycle-06",
            include_previous=True,
            offset=0,
            limit=25,
            actor_id="partial-reader",
            realm_scope=RealmScope.local(),
        )
    )

    assert payload["visible_sections"] == [
        "requirement_lint",
    ]
    assert [item["result_type"] for item in payload["checks"]] == [
        "requirement_lint",
    ]
    assert "current_result" not in payload
    assert "curated_checklist" not in json.dumps(payload)


@pytest.mark.parametrize(
    ("permissions", "expected_error"),
    (
        (("spec.entity.read",), ValidationCycleReadAccessDenied),
        (("spec.entity.read", "guidelines.assessments.read"), ValidationCycleReadAccessDenied),
        (("guidelines.assessments.read",), ValidationCycleSubjectNotFound),
    ),
)
async def test_spec_cycle_requires_entity_read_and_at_least_one_section(
    cycle_rig,
    monkeypatch,
    permissions: tuple[str, ...],
    expected_error: type[Exception],
) -> None:
    _permit_only(monkeypatch, *permissions)
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    with pytest.raises(expected_error):
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id="spec-cycle-07",
            include_previous=False,
            offset=0,
            limit=25,
            actor_id="no-visible-section",
            realm_scope=RealmScope.local(),
        )


async def test_entity_invisibility_matches_random_id_for_single_audit_and_batch(
    cycle_rig,
    monkeypatch,
) -> None:
    _permit_only(monkeypatch, "spec.validation.read")
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    async def single(subject_id: str) -> None:
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=subject_id,
            include_previous=False,
            offset=0,
            limit=25,
            actor_id="entity-blind-reader",
            realm_scope=RealmScope.local(),
        )

    async def audit(subject_id: str) -> None:
        await reader.get_result_technical_audit(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=subject_id,
            result_id="opaque-result",
            result_type=ValidationCycleResultType.SPEC_VALIDATION,
            actor_id="entity-blind-reader",
            realm_scope=RealmScope.local(),
        )

    async def batch(subject_id: str) -> None:
        await reader.get_validation_cycles(
            subjects=(
                ValidationCycleSubjectRef(AssessmentSubjectType.SPEC, subject_id),
            ),
            actor_id="entity-blind-reader",
            realm_scope=RealmScope.local(),
        )

    for operation in (single, audit, batch):
        with pytest.raises(ValidationCycleSubjectNotFound) as hidden:
            await operation("spec-cycle-07")
        with pytest.raises(ValidationCycleSubjectNotFound) as missing:
            await operation("spec-random-missing")
        assert type(hidden.value) is type(missing.value)


async def test_batch_applies_the_same_field_visibility_to_every_spec(
    cycle_rig,
    monkeypatch,
) -> None:
    await _seed_authorization_results(cycle_rig, "spec-cycle-08")
    await _seed_authorization_results(cycle_rig, "spec-cycle-09")
    _permit_only(monkeypatch, "spec.entity.read", "spec.quality.read")
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    payloads = tuple(
        project_validation_cycle(item)
        for item in await reader.get_validation_cycles(
            subjects=(
                ValidationCycleSubjectRef(
                    AssessmentSubjectType.SPEC,
                    "spec-cycle-08",
                ),
                ValidationCycleSubjectRef(
                    AssessmentSubjectType.SPEC,
                    "spec-cycle-09",
                ),
            ),
            actor_id="batch-quality-reader",
            realm_scope=RealmScope.local(),
        )
    )

    assert [item["subject_id"] for item in payloads] == [
        "spec-cycle-08",
        "spec-cycle-09",
    ]
    assert all(item["visible_sections"] == ["requirement_lint"] for item in payloads)
    assert all("current_result" not in item for item in payloads)
    assert all(
        [check["result_type"] for check in item["checks"]] == ["requirement_lint"]
        for item in payloads
    )


async def test_technical_audit_is_result_typed_and_hides_result_existence(
    cycle_rig,
    monkeypatch,
) -> None:
    spec_id = "spec-cycle-10"
    validation_id = f"{spec_id}-validation"
    lint_id = f"{spec_id}-lint"
    await _seed_authorization_results(cycle_rig, spec_id)
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    _permit_only(monkeypatch, "spec.entity.read", "spec.validation.read")
    validation_audit = await reader.get_result_technical_audit(
        subject_type=AssessmentSubjectType.SPEC,
        subject_id=spec_id,
        result_id=validation_id,
        result_type=ValidationCycleResultType.SPEC_VALIDATION,
        actor_id="validation-reader",
        realm_scope=RealmScope.local(),
    )
    assert validation_audit.technical_audit.visible_exception_types == ()
    with pytest.raises(ValidationCycleResultNotFound) as hidden_lint:
        await reader.get_result_technical_audit(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=spec_id,
            result_id=lint_id,
            result_type=ValidationCycleResultType.REQUIREMENT_LINT,
            actor_id="validation-reader",
            realm_scope=RealmScope.local(),
        )

    _permit_only(monkeypatch, "spec.entity.read", "spec.quality.read")
    lint_audit = await reader.get_result_technical_audit(
        subject_type=AssessmentSubjectType.SPEC,
        subject_id=spec_id,
        result_id=lint_id,
        result_type=ValidationCycleResultType.REQUIREMENT_LINT,
        actor_id="quality-reader",
        realm_scope=RealmScope.local(),
    )
    assert lint_audit.technical_audit.visible_exception_types == ()
    with pytest.raises(ValidationCycleResultNotFound) as hidden_validation:
        await reader.get_result_technical_audit(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=spec_id,
            result_id=validation_id,
            result_type=ValidationCycleResultType.SPEC_VALIDATION,
            actor_id="quality-reader",
            realm_scope=RealmScope.local(),
        )
    with pytest.raises(ValidationCycleResultNotFound) as missing:
        await reader.get_result_technical_audit(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=spec_id,
            result_id="does-not-exist",
            result_type=ValidationCycleResultType.REQUIREMENT_LINT,
            actor_id="quality-reader",
            realm_scope=RealmScope.local(),
        )

    assert (
        type(hidden_lint.value) is type(hidden_validation.value) is type(missing.value)
    )
    assert hidden_lint.value.code == hidden_validation.value.code == missing.value.code


async def test_validation_excludes_archived_policy_even_with_governance_permissions(
    cycle_rig,
    monkeypatch,
) -> None:
    spec_id = "spec-cycle-11"
    await _seed_authorization_results(cycle_rig, spec_id)
    await _seed_policy_exception_rows(cycle_rig, spec_id)
    _permit_only(
        monkeypatch,
        "spec.entity.read",
        "spec.validation.read",
        "guidelines.assessments.read",
        "guidelines.waiver.read",
    )
    reader = CommunitySqlAlchemyValidationCycleReader(cycle_rig.factory)

    payload = project_validation_technical_audit(
        await reader.get_result_technical_audit(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=spec_id,
            result_id=f"{spec_id}-validation",
            result_type=ValidationCycleResultType.SPEC_VALIDATION,
            actor_id="validation-reader",
            realm_scope=RealmScope.local(),
        )
    )

    assert payload["technical_audit"]["visible_exception_types"] == []
    assert payload["technical_audit"]["exceptions"] == []
    assert "Policy skip visible" not in json.dumps(payload)
    cycle = project_validation_cycle(
        await reader.get_validation_cycle(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=spec_id,
            include_previous=True,
            offset=0,
            limit=25,
            actor_id="validation-reader",
            realm_scope=RealmScope.local(),
        )
    )
    assert "policy_compliance" not in cycle["visible_sections"]
    assert all(check["result_type"] != "policy_compliance" for check in cycle["checks"])
    async with cycle_rig.factory() as session:
        from sqlalchemy import select
        assert (await session.scalars(select(SemanticGuidelineSkipRow))).first() is not None
        assert (await session.scalars(select(SemanticGuidelineWaiverRow))).first() is not None
