"""Lifecycle-edition validation-cycle read model for Community."""

from __future__ import annotations

from .sqlalchemy_spec_planning_manifest import CommunitySpecPlanningManifest
from .sqlalchemy_unit_of_work import begin_community_consistent_read

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    event,
    func,
    literal,
    select,
    tuple_,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from pulse_lite.adapters.sqlalchemy_models import (
    ActivityLog,
    Board,
    Card,
    ValidationSourceRevisionRow,
    ChecklistExecutionHeadRow,
    ChecklistItemResultRow,
    ChecklistReceiptRow,
    ChecklistValidationBindingSnapshotRow,
    Ideation,
    QualityAssessmentHeadRow,
    QualityAssessmentLifecycleTransitionRow,
    QualityAssessmentReceiptRow,
    Refinement,
    Spec,
)
from pulse_lite.adapters.sqlalchemy_quality_assessment import (
    _quality_actor_permissions,
)
from core.models.schemas import SpecValidationResponse
from core.application.service_catalog import build_application_service_catalog
from core.domain.spec_validation import SPEC_VALIDATION_SOURCE_STATES, require_spec_validation_edition
from core.domain.spec_planning_readiness import SpecPlanningReadiness, SpecValidationSummary
from core.domain.quality_assessment import (
    AssessmentKind,
    AssessmentSubjectType,
)
from core.domain.workspace_revisions import (
    WorkspaceRevision, WorkspaceRevisionToken, WorkspaceRevisions, WorkspaceRevisionsQuery,
)
from core.domain.human_validation_cycle import is_current_edition
from core.domain.realm import LOCAL_REALM_ID, RealmScope
from core.domain.validation_cycle import (
    ValidationCycleCheckSummary,
    ValidationCycleResultSummary,
    ValidationCycleResultType,
    ValidationCycleState,
    ValidationCycleSubjectRef,
    ValidationCycleSummary,
    ValidationEditionExceptionAudit,
    ValidationEditionExceptionType,
    ValidationSubmissionFence,
    ValidationTechnicalAudit,
    ValidationTechnicalAuditDetails,
)
from core.ports.validation_cycle import (
    ValidationCycleReadAccessDenied,
    ValidationCycleResultNotFound,
    ValidationCycleSubjectNotFound,
    WorkspaceRevisionsUnavailable,
)
from core.services.ska_observability import (
    observe_validation_cycle_summary_selects,
)
from core.services.ambiguity_assessment import (
    AmbiguityGateReason,
    resolve_ambiguity_gate_configuration,
)


_SUBJECT_MODEL = {
    AssessmentSubjectType.IDEATION: Ideation,
    AssessmentSubjectType.REFINEMENT: Refinement,
    AssessmentSubjectType.SPEC: Spec,
}
_VALIDATION_STATUSES = {
    AssessmentSubjectType.IDEATION: {"evaluating"},
    AssessmentSubjectType.REFINEMENT: {"evaluating", "review", "approved"},
    AssessmentSubjectType.SPEC: {"approved"},
}

_SPEC_SECTION_PERMISSIONS = (
    (ValidationCycleResultType.SPEC_VALIDATION, "spec.validation.read"),
    (ValidationCycleResultType.REQUIREMENT_LINT, "spec.quality.read"),
    (ValidationCycleResultType.CURATED_CHECKLIST, "spec.checklist.read"),
)


@dataclass(frozen=True, slots=True)
class _ValidationCycleAccess:
    permissions: object
    visible_sections: tuple[ValidationCycleResultType, ...]

    def can(self, section: ValidationCycleResultType) -> bool:
        return section in self.visible_sections

    def has(self, permission: str) -> bool:
        checker = getattr(self.permissions, "has", self.permissions)
        return bool(callable(checker) and checker(permission))

    @property
    def visible_exception_types(
        self,
    ) -> tuple[ValidationEditionExceptionType, ...]:
        items: list[ValidationEditionExceptionType] = []
        if self.can(ValidationCycleResultType.AMBIGUITY_ASSESSMENT):
            items.append(ValidationEditionExceptionType.AMBIGUITY_GATE_SKIP)
        return tuple(items)


def _value(value: object) -> str:
    return str(getattr(value, "value", value))


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


_POLICY_DETAILS_LIMIT = 100


async def _count_session_selects(
    session: AsyncSession,
) -> tuple[list[int], object, object]:
    """Attach a connection-local SELECT counter for one summary read."""

    connection = await session.connection()
    sync_connection = connection.sync_connection
    counter = [0]

    def before_cursor_execute(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        normalized = statement.lstrip().upper()
        if normalized.startswith("SELECT") or normalized.startswith("WITH"):
            counter[0] += 1

    event.listen(sync_connection, "before_cursor_execute", before_cursor_execute)
    return counter, sync_connection, before_cursor_execute


def _quality_result(row: QualityAssessmentReceiptRow) -> ValidationCycleResultSummary:
    return ValidationCycleResultSummary(
        result_id=row.id,
        result_type=ValidationCycleResultType.AMBIGUITY_ASSESSMENT,
        subject_edition=(
            None if row.subject_edition is None else int(row.subject_edition)
        ),
        status="completed",
        summary={
            "score": row.score,
            "scale_minimum": row.scale_minimum,
            "scale_maximum": row.scale_maximum,
            "scale_direction": row.scale_direction,
            "justification": row.justification,
            "created_at": _aware(row.created_at).isoformat(),
        },
    )


def _current_quality_result(
    row: QualityAssessmentReceiptRow,
    *,
    subject_type: AssessmentSubjectType,
    subject: object,
) -> ValidationCycleResultSummary:
    """Project the human gate outcome for the subject's current edition."""

    configuration = resolve_ambiguity_gate_configuration(
        subject_type,
        getattr(getattr(subject, "board"), "settings", None),
    )
    skipped = bool(getattr(subject, "skip_ambiguity_gate", False)) and (
        is_current_edition(
            getattr(subject, "skip_ambiguity_gate_edition", None),
            getattr(subject, "edition", None),
        )
    )
    if not configuration.required:
        allowed = True
        reason = AmbiguityGateReason.DISABLED
        headline = "Ambiguity gate is disabled"
    elif skipped:
        allowed = True
        reason = AmbiguityGateReason.SKIPPED
        headline = "Ambiguity gate skipped by override"
    elif row.score > configuration.maximum_score:
        allowed = False
        reason = AmbiguityGateReason.SCORE_EXCEEDS_THRESHOLD
        headline = "Ambiguity exceeds the allowed limit"
    else:
        allowed = True
        reason = AmbiguityGateReason.READY
        headline = "Ambiguity within the allowed limit"

    historical = _quality_result(row)
    return ValidationCycleResultSummary(
        result_id=historical.result_id,
        result_type=historical.result_type,
        subject_edition=historical.subject_edition,
        status="passed" if allowed else "failed",
        summary={
            **historical.summary,
            "enabled": configuration.required,
            "allowed": allowed,
            "reason_code": reason.value,
            "threshold": configuration.maximum_score,
            "skipped": skipped,
            "headline": headline,
            "created_by": row.created_by,
        },
    )


def _spec_result(record: Mapping[str, Any]) -> ValidationCycleResultSummary:
    SpecValidationResponse.model_validate(record)
    return ValidationCycleResultSummary(
        result_id=str(record["id"]),
        result_type=ValidationCycleResultType.SPEC_VALIDATION,
        subject_edition=require_spec_validation_edition(record),
        status=str(record.get("outcome") or "completed"),
        summary={
            key: record.get(key)
            for key in (
                "confidence",
                "clarity",
                "decidability",
                "assertiveness",
                "ambiguity",
                "recommendation",
                "outcome",
                "created_at",
            )
            if record.get(key) is not None
        },
    )


def _current_spec_validation_record(subject: object) -> Mapping[str, Any] | None:
    """Resolve the pointer only when it names evidence for this edition."""

    for record in (getattr(subject, "validations", None) or ()):
        require_spec_validation_edition(record)
        SpecValidationResponse.model_validate(record)
    pointer_id = getattr(subject, "current_validation_id", None)
    if not isinstance(pointer_id, str) or not pointer_id:
        return None
    edition = getattr(subject, "edition", None)
    return next(
        (
            item
            for item in (getattr(subject, "validations", None) or ())
            if isinstance(item, dict)
            and item.get("id") == pointer_id
            and is_current_edition(item.get("edition"), edition)
        ),
        None,
    )


def _spec_remaining_actions(
    *,
    lint_status: str | None,
    checklist_status: str | None,
    has_current_validation: bool,
    validation_visible: bool = True,
) -> tuple[str, ...]:
    """Human actions derived only from sections visible to the caller."""

    actions: list[str] = []
    if lint_status == "not_started":
        actions.append("record_requirement_lint")
    if checklist_status is not None and checklist_status not in {"passed", "off"}:
        actions.append("complete_curated_checklist")
    all_checks_visible = lint_status is not None and checklist_status is not None
    if (
        not actions
        and validation_visible
        and all_checks_visible
        and not has_current_validation
    ):
        actions.append("submit_spec_validation")
    return tuple(actions)


async def _spec_planning_summary(
    session: AsyncSession, subject: Spec, access: _ValidationCycleAccess,
    current: ValidationCycleResultSummary | None,
) -> tuple[SpecPlanningReadiness, SpecValidationSummary]:
    from core.domain.spec_planning_readiness import SpecPlanningComponent, build_spec_validation_summary
    from core.domain.spec_qualitative_assessment import failing_spec_dimensions, spec_qualitative_thresholds
    from core.services.spec_planning_readiness import count_effective_planning_exceptions
    from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore

    services = build_application_service_catalog(session)
    spec = await services.specs.get_spec(subject.id)
    board = await services.boards.get_board(subject.board_id)
    planning = await services.specs.get_planning_readiness(
        spec, board, can_read=access.has, can_act=access.has,
    )
    status = _value(subject.status)
    edition = int(subject.edition)
    current_edition = None if current is None else current.subject_edition
    current_outcome = None if current is None else current.status
    if access.has("spec.validation.read"):
        review = await CommunityLiteProgressStore(session).spec_review(
            board_id=subject.board_id, spec_id=subject.id, edition=edition,
        )
        if review or current_outcome is None:
            blocking_findings = bool(review and any(entry["severity"] == "blocking" for entry in review["findings"]))
            ratings = review.get("qualitative_assessment") if review else None
            quality_passed = bool(ratings and not failing_spec_dimensions(
                ratings, spec_qualitative_thresholds(
                    board.settings or {}, planning_threshold=getattr(spec, "validation_threshold", None),
                ),
            ))
            reviewed = bool(review and not blocking_findings and review.get("findings_reviewed", True) and (
                status in {"validated", "in_progress", "done"}
                or quality_passed and review["spec_revision"] == spec.version
            ))
            if reviewed:
                current_edition, current_outcome = edition, "success"
            review_check = SpecPlanningComponent(
                "spec_validation", "ready" if reviewed else "blocked", "blocking", True,
                native_result="spec_review_recorded" if reviewed else None,
                reason_codes=() if reviewed else ("spec_review_findings_open" if blocking_findings else "spec_review_required",),
                next_action=None if reviewed else "validate_spec",
            )
            planning = SpecPlanningReadiness(tuple(
                review_check if part.key == "spec_validation" else
                SpecPlanningComponent("decomposition", "ready", "off", False) if part.key == "decomposition" else
                SpecPlanningComponent("requirement_lint", "ready", "advisory", True) if part.key == "requirement_lint" else part
                for part in planning.components
            ))
    summary = build_spec_validation_summary(
        planning=planning, edition=edition, subject_status=status,
        current_validation_edition=current_edition,
        current_validation_outcome=current_outcome,
        exception_count=count_effective_planning_exceptions(
            spec=spec, board=board, planning=planning,
        ),
        can_conclude=access.has("spec.validation.submit"),
    )
    return planning, summary


class CommunitySqlAlchemyValidationCycleReader:
    """Read only human lifecycle state; technical evidence is lazy."""

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        if not callable(session_factory):
            raise TypeError("validation_cycle_session_factory_invalid")
        self._session_factory = session_factory

    @classmethod
    async def spec_cycle_in_transaction(
        cls, session: AsyncSession, *, subject: Spec, can: Callable[[str], bool],
        include_previous: bool, offset: int, limit: int, include_planning: bool,
    ) -> ValidationCycleSummary:
        """Read the native cycle for an authorized Spec in the caller's snapshot."""
        visible_sections = tuple(section for section, permission in _SPEC_SECTION_PERMISSIONS if can(permission))
        if not visible_sections and not include_planning:
            raise ValidationCycleReadAccessDenied()
        return await cls._spec_cycle(
            session, subject, access=_ValidationCycleAccess(can, visible_sections),
            include_previous=include_previous, offset=offset, limit=limit, include_planning=include_planning,
        )

    @staticmethod
    async def spec_summary_in_transaction(
        session: AsyncSession, *, board_id: str, spec_id: str, can: Callable[[str], bool],
    ) -> dict:
        """Project permission-filtered validation facts on the caller's transaction."""
        subject = await session.scalar(select(Spec).where(Spec.id == spec_id, Spec.board_id == board_id))
        if subject is None:
            raise ValidationCycleSubjectNotFound()
        access = _ValidationCycleAccess(
            can, tuple(section for section, permission in _SPEC_SECTION_PERMISSIONS if can(permission)),
        )
        pointer = _current_spec_validation_record(subject) if access.can(ValidationCycleResultType.SPEC_VALIDATION) else None
        current = None if pointer is None else _spec_result(pointer)
        _, summary = await _spec_planning_summary(session, subject, access, current)
        return summary.to_dict()

    @staticmethod
    def _require_local(realm_scope: RealmScope) -> None:
        if (
            not isinstance(realm_scope, RealmScope)
            or realm_scope.realm_id != LOCAL_REALM_ID
        ):
            raise ValidationCycleReadAccessDenied()

    async def _subject(
        self,
        session: AsyncSession,
        *,
        subject_type: AssessmentSubjectType,
        subject_id: str,
        actor_id: str,
        board_id: str | None = None,
        allow_planning: bool = False,
    ) -> tuple[object, _ValidationCycleAccess]:
        model = _SUBJECT_MODEL[subject_type]
        subject = (
            await session.execute(
                select(model)
                .options(joinedload(model.board))
                .where(model.id == subject_id)
            )
        ).scalar_one_or_none()
        if (
            subject is None
            or subject.board.realm_id != LOCAL_REALM_ID
            or (board_id is not None and subject.board_id != board_id)
        ):
            raise ValidationCycleSubjectNotFound()
        permissions, access_level = await _quality_actor_permissions(
            session,
            actor_id=actor_id,
            board_id=str(getattr(subject, "board_id")),
        )
        entity_read = f"{subject_type.value}.entity.read"
        if (
            permissions is None
            or access_level is None
            or not permissions.has(entity_read)
        ):
            # A caller without entity visibility must not be able to
            # distinguish an existing subject from a random identifier.
            raise ValidationCycleSubjectNotFound()
        if subject_type is AssessmentSubjectType.SPEC:
            visible_sections = tuple(
                section
                for section, permission in _SPEC_SECTION_PERMISSIONS
                if permissions.has(permission)
            )
        else:
            visible_sections = (
                (ValidationCycleResultType.AMBIGUITY_ASSESSMENT,)
                if permissions.has(f"{subject_type.value}.quality.read")
                else ()
            )
        if not visible_sections and not (allow_planning and subject_type is AssessmentSubjectType.SPEC):
            raise ValidationCycleReadAccessDenied()
        return subject, _ValidationCycleAccess(permissions, visible_sections)

    async def get_workspace_revisions(
        self, query: WorkspaceRevisionsQuery, *, actor_id: str, realm_scope: RealmScope,
    ) -> WorkspaceRevisions:
        self._require_local(realm_scope)
        async with self._session_factory() as session:
            await begin_community_consistent_read(session)
            revision = ValidationSourceRevisionRow
            authority = (await session.execute(
                select(Board.id, revision.incarnation, revision.revision)
                .outerjoin(revision, (revision.scope_kind == "board") & (revision.scope_id == Board.id))
                .where(Board.id == query.board_id, Board.realm_id == realm_scope.realm_id)
            )).one_or_none()
            if authority is None:
                raise ValidationCycleSubjectNotFound()
            permissions, access_level = await _quality_actor_permissions(
                session, actor_id=actor_id, board_id=query.board_id,
            )
            if permissions is None or access_level is None or any(
                not permissions.has(f"{item.subject_type.removesuffix('_collection')}.entity.read") for item in query.subjects
            ):
                raise ValidationCycleReadAccessDenied()
            if authority.incarnation is None or authority.revision is None:
                raise WorkspaceRevisionsUnavailable()
            selects = []
            collections = [item.subject_type for item in query.subjects if item.subject_type.endswith("_collection")]
            if collections:
                selects.append(select(
                    revision.scope_kind.label("subject_type"), revision.scope_id.label("subject_id"),
                    revision.incarnation, revision.revision,
                ).where(revision.scope_kind.in_(collections), revision.scope_id == query.board_id))
            for kind, model in (("spec", Spec), ("card", Card)):
                ids = [item.subject_id for item in query.subjects if item.subject_type == kind]
                if ids:
                    selects.append(select(
                        literal(kind).label("subject_type"), model.id.label("subject_id"),
                        revision.incarnation, revision.revision,
                    ).outerjoin(revision, (revision.scope_kind == kind) & (revision.scope_id == model.id))
                      .where(model.board_id == query.board_id, model.id.in_(ids)))
            # One bounded column projection regardless of the number of cards/specs.
            rows = (await session.execute(union_all(*selects))).all()
            tokens = {}
            for row in rows:
                if row.incarnation is None or row.revision is None:
                    raise WorkspaceRevisionsUnavailable()
                tokens[row.subject_type, row.subject_id] = WorkspaceRevisionToken(
                    incarnation=row.incarnation, revision=row.revision,
                )
            if any((kind, query.board_id) not in tokens for kind in collections):
                raise WorkspaceRevisionsUnavailable()
            return WorkspaceRevisions(
                board_id=query.board_id,
                authority=WorkspaceRevisionToken(incarnation=authority.incarnation, revision=authority.revision),
                subjects=tuple(WorkspaceRevision(
                    subject_type=item.subject_type, subject_id=item.subject_id,
                    token=tokens.get((item.subject_type, item.subject_id)),
                ) for item in query.subjects),
            )

    async def get_validation_cycle(
        self,
        *,
        subject_type: AssessmentSubjectType,
        subject_id: str,
        include_previous: bool,
        offset: int,
        limit: int,
        actor_id: str,
        realm_scope: RealmScope,
        board_id: str | None = None,
        include_planning: bool = False,
    ) -> ValidationCycleSummary:
        self._require_local(realm_scope)
        async with self._session_factory() as session:
            session.info["realm_scope"] = realm_scope
            await begin_community_consistent_read(session)
            counter, connection, listener = await _count_session_selects(session)
            outcome = "error"
            try:
                subject, access = await self._subject(
                    session,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    actor_id=actor_id,
                    board_id=board_id,
                    allow_planning=include_planning,
                )
                if subject_type is AssessmentSubjectType.SPEC:
                    result = await self._spec_cycle(
                        session,
                        subject,
                        access=access,
                        include_previous=include_previous,
                        offset=offset,
                        limit=limit,
                        include_planning=include_planning,
                    )
                else:
                    result = await self._ambiguity_cycle(
                        session,
                        subject_type=subject_type,
                        subject=subject,
                        include_previous=include_previous,
                        offset=offset,
                        limit=limit,
                    )
                outcome = "success"
                return result
            finally:
                event.remove(connection, "before_cursor_execute", listener)
                observe_validation_cycle_summary_selects(
                    subject_type=subject_type.value,
                    query_mode="single",
                    outcome=outcome,
                    select_count=counter[0],
                )

    async def get_validation_cycles(
        self,
        *,
        subjects: tuple[ValidationCycleSubjectRef, ...],
        actor_id: str,
        realm_scope: RealmScope,
        board_id: str | None = None,
    ) -> tuple[ValidationCycleSummary, ...]:
        """Return bounded current-edition summaries with set-based reads.

        Subject and validation rows are loaded once per entity family, never
        once per requested subject.  Permission resolution is cached per board
        because a batch may legitimately span multiple boards.
        """

        self._require_local(realm_scope)
        refs = tuple(subjects)
        if not 1 <= len(refs) <= 50:
            raise ValueError("validation_cycle_batch_size_invalid")
        if len({(item.subject_type, item.subject_id) for item in refs}) != len(refs):
            raise ValueError("validation_cycle_batch_subject_duplicate")

        async with self._session_factory() as session:
            await begin_community_consistent_read(session)
            counter, connection, listener = await _count_session_selects(session)
            outcome = "error"
            try:
                result = await self._get_validation_cycles_in_session(
                    session,
                    refs=refs,
                    actor_id=actor_id,
                    board_id=board_id,
                )
                outcome = "success"
                return result
            finally:
                event.remove(connection, "before_cursor_execute", listener)
                subject_types = {item.subject_type for item in refs}
                observe_validation_cycle_summary_selects(
                    subject_type=(
                        next(iter(subject_types)).value
                        if len(subject_types) == 1
                        else "mixed"
                    ),
                    query_mode="batch",
                    outcome=outcome,
                    select_count=counter[0],
                )

    async def _get_validation_cycles_in_session(
        self,
        session: AsyncSession,
        *,
        refs: tuple[ValidationCycleSubjectRef, ...],
        actor_id: str,
        board_id: str | None = None,
    ) -> tuple[ValidationCycleSummary, ...]:
        loaded: dict[tuple[AssessmentSubjectType, str], object] = {}
        for subject_type, model in _SUBJECT_MODEL.items():
            ids = tuple(
                item.subject_id for item in refs if item.subject_type is subject_type
            )
            if not ids:
                continue
            rows = (
                (
                    await session.execute(
                        select(model)
                        .options(joinedload(model.board))
                        .where(model.id.in_(ids))
                    )
                )
                .scalars()
                .all()
            )
            loaded.update(
                ((subject_type, str(getattr(row, "id"))), row) for row in rows
            )

        if len(loaded) != len(refs):
            raise ValidationCycleSubjectNotFound()
        if any(
            subject.board.realm_id != LOCAL_REALM_ID
            or (board_id is not None and subject.board_id != board_id)
            for subject in loaded.values()
        ):
            raise ValidationCycleSubjectNotFound()

        permission_cache: dict[str, object] = {}
        access_by_ref: dict[
            tuple[AssessmentSubjectType, str],
            _ValidationCycleAccess,
        ] = {}
        for ref in refs:
            subject = loaded[(ref.subject_type, ref.subject_id)]
            board_id = str(getattr(subject, "board_id"))
            if board_id not in permission_cache:
                permissions, access_level = await _quality_actor_permissions(
                    session,
                    actor_id=actor_id,
                    board_id=board_id,
                )
                permission_cache[board_id] = (
                    permissions if access_level is not None else None
                )
            permissions = permission_cache[board_id]
            if permissions is None or not permissions.has(
                f"{ref.subject_type.value}.entity.read"
            ):
                raise ValidationCycleSubjectNotFound()
            if ref.subject_type is AssessmentSubjectType.SPEC:
                visible_sections = tuple(
                    section
                    for section, permission in _SPEC_SECTION_PERMISSIONS
                    if permissions.has(permission)
                )
            else:
                visible_sections = (
                    (ValidationCycleResultType.AMBIGUITY_ASSESSMENT,)
                    if permissions.has(f"{ref.subject_type.value}.quality.read")
                    else ()
                )
            if not visible_sections:
                raise ValidationCycleReadAccessDenied()
            access_by_ref[(ref.subject_type, ref.subject_id)] = _ValidationCycleAccess(
                permissions, visible_sections
            )

        ambiguity_keys = tuple(
            (item.subject_type.value, item.subject_id)
            for item in refs
            if item.subject_type is not AssessmentSubjectType.SPEC
        )
        ambiguity_heads: dict[
            tuple[str, str],
            tuple[QualityAssessmentHeadRow, QualityAssessmentReceiptRow],
        ] = {}
        ambiguity_counts: dict[tuple[str, str], int] = {}
        if ambiguity_keys:
            pairs = (
                await session.execute(
                    select(QualityAssessmentHeadRow, QualityAssessmentReceiptRow)
                    .join(
                        QualityAssessmentReceiptRow,
                        QualityAssessmentReceiptRow.id
                        == QualityAssessmentHeadRow.receipt_id,
                    )
                    .where(
                        tuple_(
                            QualityAssessmentHeadRow.subject_type,
                            QualityAssessmentHeadRow.subject_id,
                        ).in_(ambiguity_keys),
                        QualityAssessmentHeadRow.assessment_kind
                        == AssessmentKind.AMBIGUITY.value,
                    )
                )
            ).all()
            for head, receipt in pairs:
                ref_type = AssessmentSubjectType(receipt.subject_type)
                subject = loaded[(ref_type, receipt.subject_id)]
                if receipt.subject_edition == int(getattr(subject, "edition")):
                    ambiguity_heads[(receipt.subject_type, receipt.subject_id)] = (
                        head,
                        receipt,
                    )
            count_rows = (
                await session.execute(
                    select(
                        QualityAssessmentReceiptRow.subject_type,
                        QualityAssessmentReceiptRow.subject_id,
                        func.count(),
                    )
                    .where(
                        tuple_(
                            QualityAssessmentReceiptRow.subject_type,
                            QualityAssessmentReceiptRow.subject_id,
                        ).in_(ambiguity_keys),
                        QualityAssessmentReceiptRow.assessment_kind
                        == AssessmentKind.AMBIGUITY.value,
                    )
                    .group_by(
                        QualityAssessmentReceiptRow.subject_type,
                        QualityAssessmentReceiptRow.subject_id,
                    )
                )
            ).all()
            ambiguity_counts = {
                (str(subject_type), str(subject_id)): int(count)
                for subject_type, subject_id, count in count_rows
            }

        spec_rows = tuple(
            loaded[(AssessmentSubjectType.SPEC, item.subject_id)]
            for item in refs
            if item.subject_type is AssessmentSubjectType.SPEC
        )
        spec_access = {
            str(getattr(subject, "id")): access_by_ref[
                (AssessmentSubjectType.SPEC, str(getattr(subject, "id")))
            ]
            for subject in spec_rows
        }
        spec_checks = await self._batch_spec_checks(
            session,
            spec_rows,
            access_by_spec=spec_access,
        )
        planning_manifests = {}
        manifest_reader = CommunitySpecPlanningManifest(session, RealmScope.local())
        for board_id in {str(subject.board_id) for subject in spec_rows}:
            spec_ids = tuple(
                str(subject.id) for subject in spec_rows
                if str(subject.board_id) == board_id
                and spec_access[str(subject.id)].can(ValidationCycleResultType.SPEC_VALIDATION)
            )
            if spec_ids:
                planning_manifests.update((item.spec_id, item) for item in await manifest_reader.read_many(
                    board_id=board_id, spec_ids=spec_ids,
                ))

        results: list[ValidationCycleSummary] = []
        for ref in refs:
            subject = loaded[(ref.subject_type, ref.subject_id)]
            edition = int(getattr(subject, "edition"))
            subject_status = _value(getattr(subject, "status"))
            if ref.subject_type is AssessmentSubjectType.SPEC:
                access = access_by_ref[(ref.subject_type, ref.subject_id)]
                validation_visible = access.can(
                    ValidationCycleResultType.SPEC_VALIDATION
                )
                validations = tuple(
                    item
                    for item in (getattr(subject, "validations", None) or ())
                    if isinstance(item, dict)
                )
                pointer = (
                    _current_spec_validation_record(subject)
                    if validation_visible
                    else None
                )
                current = None if pointer is None else _spec_result(pointer)
                navigable_previous = (
                    tuple(item for item in validations if item is not pointer)
                    if validation_visible
                    else ()
                )
                checks, actions = spec_checks[str(getattr(subject, "id"))]
                any_started = any(
                    item.status not in {"not_started", "off"} for item in checks
                )
                cycle_state = (
                    (
                        ValidationCycleState.COMPLETED
                        if current is not None
                        else (
                            ValidationCycleState.IN_PROGRESS
                            if subject_status in SPEC_VALIDATION_SOURCE_STATES and any_started
                            else (
                                ValidationCycleState.PENDING
                                if subject_status in SPEC_VALIDATION_SOURCE_STATES
                                else ValidationCycleState.NOT_STARTED
                            )
                        )
                    )
                    if validation_visible
                    else None
                )
                head_revision = (
                    0 if pointer is None else int(pointer.get("head_revision", 1))
                )
                results.append(
                    ValidationCycleSummary(
                        subject_type=ref.subject_type,
                        subject_id=ref.subject_id,
                        edition=edition,
                        status=subject_status,
                        cycle_state=cycle_state,
                        current_result=current,
                        previous_result_count=(
                            len(navigable_previous) if validation_visible else None
                        ),
                        submission_fence=(
                            ValidationSubmissionFence(
                                edition,
                                int(getattr(subject, "version")),
                                head_revision,
                            )
                            if validation_visible
                            else None
                        ),
                        checks=checks,
                        remaining_actions=(
                            actions if subject_status in SPEC_VALIDATION_SOURCE_STATES else ()
                        ),
                        visible_sections=access.visible_sections,
                        planning_manifest=planning_manifests.get(ref.subject_id),
                    )
                )
                continue

            key = (ref.subject_type.value, ref.subject_id)
            current_pair = ambiguity_heads.get(key)
            current = (
                None
                if current_pair is None
                else _current_quality_result(
                    current_pair[1],
                    subject_type=ref.subject_type,
                    subject=subject,
                )
            )
            total = ambiguity_counts.get(key, 0)
            results.append(
                ValidationCycleSummary(
                    subject_type=ref.subject_type,
                    subject_id=ref.subject_id,
                    edition=edition,
                    status=subject_status,
                    cycle_state=(
                        ValidationCycleState.COMPLETED
                        if current is not None
                        else (
                            ValidationCycleState.PENDING
                            if subject_status in _VALIDATION_STATUSES[ref.subject_type]
                            else ValidationCycleState.NOT_STARTED
                        )
                    ),
                    current_result=current,
                    previous_result_count=max(
                        0,
                        total - (1 if current is not None else 0),
                    ),
                    submission_fence=ValidationSubmissionFence(
                        edition,
                        int(getattr(subject, "version")),
                        0 if current_pair is None else int(current_pair[0].revision),
                    ),
                    visible_sections=(ValidationCycleResultType.AMBIGUITY_ASSESSMENT,),
                )
            )
        return tuple(results)

    async def _ambiguity_cycle(
        self,
        session: AsyncSession,
        *,
        subject_type: AssessmentSubjectType,
        subject: object,
        include_previous: bool,
        offset: int,
        limit: int,
    ) -> ValidationCycleSummary:
        board_id = str(getattr(subject, "board_id"))
        subject_id = str(getattr(subject, "id"))
        edition = int(getattr(subject, "edition"))
        current_pair = (
            await session.execute(
                select(QualityAssessmentHeadRow, QualityAssessmentReceiptRow)
                .join(
                    QualityAssessmentReceiptRow,
                    QualityAssessmentReceiptRow.id
                    == QualityAssessmentHeadRow.receipt_id,
                )
                .where(
                    QualityAssessmentHeadRow.board_id == board_id,
                    QualityAssessmentHeadRow.subject_type == subject_type.value,
                    QualityAssessmentHeadRow.subject_id == subject_id,
                    QualityAssessmentHeadRow.assessment_kind
                    == AssessmentKind.AMBIGUITY.value,
                    QualityAssessmentReceiptRow.subject_edition == edition,
                )
            )
        ).one_or_none()
        current_row = None if current_pair is None else current_pair[1]
        previous_filter = (
            QualityAssessmentReceiptRow.board_id == board_id,
            QualityAssessmentReceiptRow.subject_type == subject_type.value,
            QualityAssessmentReceiptRow.subject_id == subject_id,
            QualityAssessmentReceiptRow.assessment_kind
            == AssessmentKind.AMBIGUITY.value,
            (
                QualityAssessmentReceiptRow.id
                != ("" if current_row is None else current_row.id)
            ),
        )
        previous_count = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(QualityAssessmentReceiptRow)
                    .where(*previous_filter)
                )
            ).scalar_one()
        )
        previous: tuple[ValidationCycleResultSummary, ...] = ()
        if include_previous:
            rows = (
                (
                    await session.execute(
                        select(QualityAssessmentReceiptRow)
                        .where(
                            *previous_filter,
                        )
                        .order_by(
                            QualityAssessmentReceiptRow.created_at.desc(),
                            QualityAssessmentReceiptRow.id.desc(),
                        )
                        .offset(offset)
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
            previous = tuple(_quality_result(row) for row in rows)
        status = _value(getattr(subject, "status"))
        current = (
            None
            if current_row is None
            else _current_quality_result(
                current_row,
                subject_type=subject_type,
                subject=subject,
            )
        )
        return ValidationCycleSummary(
            subject_type=subject_type,
            subject_id=subject_id,
            edition=edition,
            status=status,
            cycle_state=(
                ValidationCycleState.COMPLETED
                if current is not None
                else (
                    ValidationCycleState.PENDING
                    if status in _VALIDATION_STATUSES[subject_type]
                    else ValidationCycleState.NOT_STARTED
                )
            ),
            current_result=current,
            previous_result_count=previous_count,
            previous_results=previous,
            submission_fence=ValidationSubmissionFence(
                expected_validation_edition=edition,
                expected_subject_version=int(getattr(subject, "version")),
                expected_head_revision=(
                    0 if current_pair is None else int(current_pair[0].revision)
                ),
            ),
            visible_sections=(ValidationCycleResultType.AMBIGUITY_ASSESSMENT,),
        )

    @classmethod
    async def _spec_cycle(
        cls,
        session: AsyncSession,
        subject: Spec,
        *,
        access: _ValidationCycleAccess,
        include_previous: bool,
        offset: int,
        limit: int,
        include_planning: bool = False,
    ) -> ValidationCycleSummary:
        edition = int(subject.edition)
        validation_visible = access.can(ValidationCycleResultType.SPEC_VALIDATION)
        validations = (
            [item for item in (subject.validations or ()) if isinstance(item, dict)]
            if validation_visible
            else []
        )
        pointer = (
            _current_spec_validation_record(subject) if validation_visible else None
        )
        historical = (
            [item for item in reversed(validations) if item is not pointer]
            if validation_visible
            else []
        )
        previous = tuple(
            _spec_result(item)
            for item in historical[offset : offset + limit]
            if include_previous
        )
        current = None if pointer is None else _spec_result(pointer)
        checks, actions = await cls._spec_checks(
            session,
            subject,
            access=access,
        )
        status = _value(subject.status)
        any_started = any(item.status not in {"not_started", "off"} for item in checks)
        planning = None
        validation_summary = None
        if include_planning:
            planning, validation_summary = await _spec_planning_summary(session, subject, access, current)
        manifest = None
        if validation_visible:
            manifest, = await CommunitySpecPlanningManifest(session, RealmScope.local()).read_many(
                board_id=str(subject.board_id), spec_ids=(str(subject.id),),
            )
        return ValidationCycleSummary(
            subject_type=AssessmentSubjectType.SPEC,
            subject_id=subject.id,
            edition=edition,
            status=status,
            cycle_state=(
                (
                    ValidationCycleState.COMPLETED
                    if current is not None
                    else (
                        ValidationCycleState.IN_PROGRESS
                        if status in SPEC_VALIDATION_SOURCE_STATES and any_started
                        else (
                            ValidationCycleState.PENDING
                            if status in SPEC_VALIDATION_SOURCE_STATES
                            else ValidationCycleState.NOT_STARTED
                        )
                    )
                )
                if validation_visible
                else None
            ),
            current_result=current,
            previous_result_count=(len(historical) if validation_visible else None),
            previous_results=previous,
            submission_fence=(
                ValidationSubmissionFence(
                    expected_validation_edition=edition,
                    expected_subject_version=int(subject.version),
                    expected_head_revision=(
                        0 if pointer is None else int(pointer.get("head_revision", 1))
                    ),
                )
                if validation_visible
                else None
            ),
            checks=checks,
            remaining_actions=actions if status in SPEC_VALIDATION_SOURCE_STATES else (),
            visible_sections=access.visible_sections,
            planning_manifest=manifest,
            planning_readiness=planning,
            validation_summary=validation_summary,
        )

    async def _batch_spec_checks(
        self,
        session: AsyncSession,
        subjects: tuple[Spec, ...],
        *,
        access_by_spec: Mapping[str, _ValidationCycleAccess],
    ) -> dict[
        str,
        tuple[tuple[ValidationCycleCheckSummary, ...], tuple[str, ...]],
    ]:
        """Resolve all Spec check badges with a fixed number of SELECTs."""

        if not subjects:
            return {}
        by_id = {str(subject.id): subject for subject in subjects}
        lint_spec_ids = tuple(
            spec_id
            for spec_id in by_id
            if access_by_spec[spec_id].can(ValidationCycleResultType.REQUIREMENT_LINT)
        )
        checklist_spec_ids = tuple(
            spec_id
            for spec_id in by_id
            if access_by_spec[spec_id].can(ValidationCycleResultType.CURATED_CHECKLIST)
        )
        lint_by_spec: dict[str, QualityAssessmentReceiptRow] = {}
        if lint_spec_ids:
            for _head, receipt in (
                await session.execute(
                    select(QualityAssessmentHeadRow, QualityAssessmentReceiptRow)
                    .join(
                        QualityAssessmentReceiptRow,
                        QualityAssessmentReceiptRow.id
                        == QualityAssessmentHeadRow.receipt_id,
                    )
                    .where(
                        QualityAssessmentHeadRow.subject_type == "spec",
                        QualityAssessmentHeadRow.subject_id.in_(lint_spec_ids),
                        QualityAssessmentHeadRow.assessment_kind
                        == AssessmentKind.REQUIREMENT_LINT.value,
                    )
                )
            ).all():
                subject = by_id.get(str(receipt.subject_id))
                if subject is not None and receipt.subject_edition == int(
                    subject.edition
                ):
                    lint_by_spec[str(receipt.subject_id)] = receipt

        bindings: dict[str, ChecklistValidationBindingSnapshotRow] = {}
        if checklist_spec_ids:
            for row in (
                (
                    await session.execute(
                        select(ChecklistValidationBindingSnapshotRow).where(
                            ChecklistValidationBindingSnapshotRow.spec_id.in_(
                                checklist_spec_ids
                            ),
                            ChecklistValidationBindingSnapshotRow.target_type == "spec",
                            ChecklistValidationBindingSnapshotRow.phase
                            == "spec_validation",
                        )
                    )
                )
                .scalars()
                .all()
            ):
                subject = by_id.get(str(row.spec_id))
                if subject is not None and row.spec_edition == int(subject.edition):
                    bindings[str(row.spec_id)] = row

        checklist_by_spec: dict[
            str,
            tuple[ChecklistExecutionHeadRow, ChecklistReceiptRow],
        ] = {}
        if checklist_spec_ids:
            for head, receipt in (
                await session.execute(
                    select(ChecklistExecutionHeadRow, ChecklistReceiptRow)
                    .join(
                        ChecklistReceiptRow,
                        ChecklistReceiptRow.id == ChecklistExecutionHeadRow.receipt_id,
                    )
                    .where(
                        ChecklistExecutionHeadRow.spec_id.in_(checklist_spec_ids),
                        ChecklistExecutionHeadRow.phase == "spec_validation",
                    )
                )
            ).all():
                subject = by_id.get(str(receipt.spec_id))
                if subject is not None and receipt.spec_edition == int(subject.edition):
                    checklist_by_spec[str(receipt.spec_id)] = (head, receipt)

        receipt_ids = tuple(pair[1].id for pair in checklist_by_spec.values())
        checklist_counts: dict[str, dict[str, int]] = {}
        if receipt_ids:
            for receipt_id, outcome, count in (
                await session.execute(
                    select(
                        ChecklistItemResultRow.receipt_id,
                        ChecklistItemResultRow.outcome,
                        func.count(),
                    )
                    .where(ChecklistItemResultRow.receipt_id.in_(receipt_ids))
                    .group_by(
                        ChecklistItemResultRow.receipt_id,
                        ChecklistItemResultRow.outcome,
                    )
                )
            ).all():
                checklist_counts.setdefault(str(receipt_id), {})[str(outcome)] = int(
                    count
                )

        result: dict[
            str,
            tuple[tuple[ValidationCycleCheckSummary, ...], tuple[str, ...]],
        ] = {}
        for spec_id, subject in by_id.items():
            access = access_by_spec[spec_id]
            checks: list[ValidationCycleCheckSummary] = []
            lint_status: str | None = None
            checklist_status: str | None = None

            if access.can(ValidationCycleResultType.REQUIREMENT_LINT):
                lint = lint_by_spec.get(spec_id)
                if lint is None:
                    lint_status, lint_summary = "not_started", "Not started"
                else:
                    finding_count = int(lint.score)
                    lint_status = "passed" if finding_count == 0 else "needs_attention"
                    lint_summary = (
                        "No findings"
                        if finding_count == 0
                        else f"{finding_count} finding{'s' if finding_count != 1 else ''}"
                    )
                checks.append(
                    ValidationCycleCheckSummary(
                        ValidationCycleResultType.REQUIREMENT_LINT,
                        lint_status,
                        lint_summary,
                    )
                )

            if access.can(ValidationCycleResultType.CURATED_CHECKLIST):
                binding = bindings.get(spec_id)
                checklist_pair = checklist_by_spec.get(spec_id)
                if binding is not None and binding.mode == "off":
                    checklist_status, checklist_summary = "off", "Not required"
                elif checklist_pair is None:
                    checklist_status, checklist_summary = (
                        "not_started",
                        "Not started",
                    )
                else:
                    counts = checklist_counts.get(str(checklist_pair[1].id), {})
                    failed = int(counts.get("fail", 0))
                    checklist_status = "passed" if failed == 0 else "needs_attention"
                    checklist_summary = (
                        "All items passed"
                        if failed == 0
                        else f"{failed} item{'s' if failed != 1 else ''} failed"
                    )
                checks.append(
                    ValidationCycleCheckSummary(
                        ValidationCycleResultType.CURATED_CHECKLIST,
                        checklist_status,
                        checklist_summary,
                    )
                )

            actions = _spec_remaining_actions(
                lint_status=lint_status,
                checklist_status=checklist_status,
                has_current_validation=(
                    _current_spec_validation_record(subject) is not None
                ),
                validation_visible=access.can(
                    ValidationCycleResultType.SPEC_VALIDATION
                ),
            )
            result[spec_id] = tuple(checks), actions
        return result

    @staticmethod
    async def _spec_checks(
        session: AsyncSession,
        subject: Spec,
        *,
        access: _ValidationCycleAccess,
    ) -> tuple[tuple[ValidationCycleCheckSummary, ...], tuple[str, ...]]:
        edition = int(subject.edition)
        checks: list[ValidationCycleCheckSummary] = []
        lint_status: str | None = None
        checklist_status: str | None = None

        if access.can(ValidationCycleResultType.REQUIREMENT_LINT):
            lint_pair = (
                await session.execute(
                    select(QualityAssessmentHeadRow, QualityAssessmentReceiptRow)
                    .join(
                        QualityAssessmentReceiptRow,
                        QualityAssessmentReceiptRow.id
                        == QualityAssessmentHeadRow.receipt_id,
                    )
                    .where(
                        QualityAssessmentHeadRow.board_id == subject.board_id,
                        QualityAssessmentHeadRow.subject_type == "spec",
                        QualityAssessmentHeadRow.subject_id == subject.id,
                        QualityAssessmentHeadRow.assessment_kind == "requirement_lint",
                        QualityAssessmentReceiptRow.subject_edition == edition,
                    )
                )
            ).one_or_none()
            if lint_pair is None:
                lint_status, lint_summary = "not_started", "Not started"
            else:
                lint_score = int(lint_pair[1].score)
                lint_status = "passed" if lint_score == 0 else "needs_attention"
                lint_summary = (
                    "No findings"
                    if lint_score == 0
                    else f"{lint_score} finding{'s' if lint_score != 1 else ''}"
                )
            checks.append(
                ValidationCycleCheckSummary(
                    ValidationCycleResultType.REQUIREMENT_LINT,
                    lint_status,
                    lint_summary,
                )
            )

        if access.can(ValidationCycleResultType.CURATED_CHECKLIST):
            binding = await session.get(
                ChecklistValidationBindingSnapshotRow,
                (
                    subject.board_id,
                    subject.id,
                    edition,
                    "spec",
                    "spec_validation",
                ),
            )
            checklist_pair = (
                await session.execute(
                    select(ChecklistExecutionHeadRow, ChecklistReceiptRow)
                    .join(
                        ChecklistReceiptRow,
                        ChecklistReceiptRow.id == ChecklistExecutionHeadRow.receipt_id,
                    )
                    .where(
                        ChecklistExecutionHeadRow.board_id == subject.board_id,
                        ChecklistExecutionHeadRow.spec_id == subject.id,
                        ChecklistExecutionHeadRow.phase == "spec_validation",
                        ChecklistReceiptRow.spec_edition == edition,
                    )
                )
            ).one_or_none()
            if binding is not None and binding.mode == "off":
                checklist_status, checklist_summary = "off", "Not required"
            elif checklist_pair is None:
                checklist_status, checklist_summary = "not_started", "Not started"
            else:
                counts = dict(
                    (
                        await session.execute(
                            select(
                                ChecklistItemResultRow.outcome,
                                func.count(),
                            )
                            .where(
                                ChecklistItemResultRow.receipt_id
                                == checklist_pair[1].id
                            )
                            .group_by(ChecklistItemResultRow.outcome)
                        )
                    ).all()
                )
                failed = int(counts.get("fail", 0))
                checklist_status = "passed" if failed == 0 else "needs_attention"
                checklist_summary = (
                    "All items passed"
                    if failed == 0
                    else f"{failed} item{'s' if failed != 1 else ''} failed"
                )
            checks.append(
                ValidationCycleCheckSummary(
                    ValidationCycleResultType.CURATED_CHECKLIST,
                    checklist_status,
                    checklist_summary,
                )
            )

        actions = _spec_remaining_actions(
            lint_status=lint_status,
            checklist_status=checklist_status,
            has_current_validation=(
                _current_spec_validation_record(subject) is not None
            ),
            validation_visible=access.can(ValidationCycleResultType.SPEC_VALIDATION),
        )
        return tuple(checks), actions

    async def get_result_technical_audit(
        self,
        *,
        subject_type: AssessmentSubjectType,
        subject_id: str,
        result_id: str,
        result_type: ValidationCycleResultType,
        actor_id: str,
        realm_scope: RealmScope,
    ) -> ValidationTechnicalAudit:
        self._require_local(realm_scope)
        async with self._session_factory() as session:
            subject, access = await self._subject(
                session,
                subject_type=subject_type,
                subject_id=subject_id,
                actor_id=actor_id,
            )
            if subject_type is AssessmentSubjectType.SPEC:
                if result_type is ValidationCycleResultType.SPEC_VALIDATION:
                    if not access.can(ValidationCycleResultType.SPEC_VALIDATION):
                        raise ValidationCycleResultNotFound()
                    record = next(
                        (
                            item
                            for item in (getattr(subject, "validations", None) or ())
                            if isinstance(item, dict) and item.get("id") == result_id
                        ),
                        None,
                    )
                    if record is None:
                        raise ValidationCycleResultNotFound()
                    if (
                        record.get("receipt_id") != result_id
                        or not isinstance(record.get("subject_version"), int)
                        or not isinstance(record.get("head_revision"), int)
                        or not isinstance(record.get("digests"), dict)
                    ):
                        raise ValidationCycleResultNotFound()
                    edition = require_spec_validation_edition(record)
                    SpecValidationResponse.model_validate(record)
                    details = ValidationTechnicalAuditDetails(
                        receipt_id=result_id,
                        subject_version=int(record["subject_version"]),
                        head_revision=int(record["head_revision"]),
                        digests=record["digests"],
                        exceptions=(
                            ()
                            if edition is None
                            else await self._exceptions(
                                session,
                                subject_type=subject_type,
                                subject=subject,
                                edition=edition,
                                access=access,
                            )
                        ),
                        visible_exception_types=access.visible_exception_types,
                    )
                    return ValidationTechnicalAudit(
                        subject_type=subject_type,
                        subject_id=subject_id,
                        result_id=result_id,
                        result_type=result_type,
                        subject_edition=edition,
                        technical_audit=details,
                    )

                if (
                    result_type is not ValidationCycleResultType.REQUIREMENT_LINT
                    or not access.can(ValidationCycleResultType.REQUIREMENT_LINT)
                ):
                    raise ValidationCycleResultNotFound()
                receipt = (
                    await session.execute(
                        select(QualityAssessmentReceiptRow).where(
                            QualityAssessmentReceiptRow.id == result_id,
                            QualityAssessmentReceiptRow.board_id
                            == getattr(subject, "board_id"),
                            QualityAssessmentReceiptRow.subject_type == "spec",
                            QualityAssessmentReceiptRow.subject_id == subject_id,
                            QualityAssessmentReceiptRow.assessment_kind
                            == AssessmentKind.REQUIREMENT_LINT.value,
                        )
                    )
                ).scalar_one_or_none()
                if receipt is None:
                    raise ValidationCycleResultNotFound()
                edition = (
                    None
                    if receipt.subject_edition is None
                    else int(receipt.subject_edition)
                )
                return ValidationTechnicalAudit(
                    subject_type=subject_type,
                    subject_id=subject_id,
                    result_id=result_id,
                    result_type=result_type,
                    subject_edition=edition,
                    technical_audit=ValidationTechnicalAuditDetails(
                        receipt_id=receipt.id,
                        subject_version=int(receipt.subject_version),
                        head_revision=int(receipt.head_revision),
                        digests={
                            "content": receipt.content_digest,
                            "clarification": receipt.clarification_digest,
                            "ruleset": receipt.ruleset_digest,
                            "taxonomy": receipt.taxonomy_digest,
                            "policy": receipt.policy_digest,
                            "input": receipt.input_digest,
                        },
                        exceptions=(
                            ()
                            if edition is None
                            else await self._exceptions(
                                session,
                                subject_type=subject_type,
                                subject=subject,
                                edition=edition,
                                access=access,
                            )
                        ),
                        visible_exception_types=access.visible_exception_types,
                    ),
                )

            if result_type is not ValidationCycleResultType.AMBIGUITY_ASSESSMENT:
                raise ValidationCycleResultNotFound()
            receipt = (
                await session.execute(
                    select(QualityAssessmentReceiptRow).where(
                        QualityAssessmentReceiptRow.id == result_id,
                        QualityAssessmentReceiptRow.board_id
                        == getattr(subject, "board_id"),
                        QualityAssessmentReceiptRow.subject_type == subject_type.value,
                        QualityAssessmentReceiptRow.subject_id == subject_id,
                        QualityAssessmentReceiptRow.assessment_kind == "ambiguity",
                    )
                )
            ).scalar_one_or_none()
            if receipt is None:
                raise ValidationCycleResultNotFound()
            edition = (
                None
                if receipt.subject_edition is None
                else int(receipt.subject_edition)
            )
            return ValidationTechnicalAudit(
                subject_type=subject_type,
                subject_id=subject_id,
                result_id=result_id,
                result_type=result_type,
                subject_edition=edition,
                technical_audit=ValidationTechnicalAuditDetails(
                    receipt_id=receipt.id,
                    subject_version=int(receipt.subject_version),
                    head_revision=int(receipt.head_revision),
                    digests={
                        "content": receipt.content_digest,
                        "clarification": receipt.clarification_digest,
                        "ruleset": receipt.ruleset_digest,
                        "taxonomy": receipt.taxonomy_digest,
                        "policy": receipt.policy_digest,
                        "input": receipt.input_digest,
                    },
                    exceptions=(
                        ()
                        if edition is None
                        else await self._exceptions(
                            session,
                            subject_type=subject_type,
                            subject=subject,
                            edition=edition,
                            access=access,
                        )
                    ),
                    visible_exception_types=access.visible_exception_types,
                ),
            )

    async def _exceptions(
        self,
        session: AsyncSession,
        *,
        subject_type: AssessmentSubjectType,
        subject: object,
        edition: int,
        access: _ValidationCycleAccess,
    ) -> tuple[ValidationEditionExceptionAudit, ...]:
        board_id = str(getattr(subject, "board_id"))
        subject_id = str(getattr(subject, "id"))
        items: list[ValidationEditionExceptionAudit] = []
        action = f"{subject_type.value}.ambiguity_gate_skip_updated"
        if (
            subject_type is not AssessmentSubjectType.SPEC
            and ValidationEditionExceptionType.AMBIGUITY_GATE_SKIP
            in access.visible_exception_types
        ):
            activity_rows = list(
                (
                    (
                        await session.execute(
                            select(ActivityLog).where(
                                ActivityLog.board_id == board_id,
                                ActivityLog.action == action,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
            )
            id_key = f"{subject_type.value}_id"
            for row in activity_rows:
                details = row.details if isinstance(row.details, dict) else {}
                if (
                    details.get(id_key) != subject_id
                    or details.get("edition") != edition
                ):
                    continue
                items.append(
                    ValidationEditionExceptionAudit(
                        exception_id=row.id,
                        exception_type=ValidationEditionExceptionType.AMBIGUITY_GATE_SKIP,
                        subject_edition=edition,
                        status="active" if details.get("new_value") else "revoked",
                        reason=str(details.get("reason") or "Recorded by a human"),
                        actor_id=row.actor_id,
                        recorded_at=_aware(row.created_at),
                    )
                )

        return tuple(
            sorted(items, key=lambda item: (item.recorded_at, item.exception_id))
        )


__all__ = ["CommunitySqlAlchemyValidationCycleReader"]
