"""Transaction-bound Lite progress, corrective work and mutation receipts."""

from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import and_, case, delete, exists, func, literal, literal_column, or_, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.application.lite_scope_progress import AuthoredProgressScope, ProgressObservation, resolve_authored_progress_scope
from core.application.use_cases.base import ActorContext
from core.domain.delivery_inventory import delivery_digest
from core.domain.implementation_responsibility import resolve_implementation_responsibility
from core.domain.requirement_verification_resolution import resolve_requirement_verification
from core.domain.requirement_verification import VERIFICATION_REQUIREMENT_FIELDS
from core.domain.enums import CardStatus, CardType, SpecStatus
from core.domain.scope_progress import ProgressMetric, ScopeProgress
from core.models.schemas import ImpactEvidence
from core.services.persisted_delivery_readiness import EVALUATOR_VERSION
from core.events.types import (
    ArtifactArchiveChanged, CardMoved, IdeationMoved, QualityAssessmentRecorded, QualityClarificationChanged,
    RefinementMoved, SpecMoved, StoryMoved, StructuredSpecEntityCreated,
)
from pulse_lite.adapters.sqlalchemy_models import (
    ActivityLog, AppSetting, Board, Card, CardDeliveryEvidenceRecordRow, Comment, DomainEventRow, Ideation, IdeationQAItem,
    LiteCardProgressRevisionRow, LiteCorrectiveLinkRow, LiteMutationReceiptRow,
    LiteProgressResultRow, QAItem, Refinement, RefinementQAItem, Spec, SpecDependencyOperation, SpecQAItem,
    ReadinessGenerationRow, ReadinessJobRow, ReadinessScopeRow, ReadinessSummaryRow,
    ValidationSourceRevisionRow, VerificationScenarioStateRow,
)
from pulse_lite.adapters.readiness_invalidation_schema import invalidate_recorded_progress
from pulse_lite.adapters.sqlalchemy_verification_currentness import CommunityVerificationCurrentnessStore


class LiteMutationConflict(ValueError):
    """The caller must refresh its scope or choose a new request ID."""


RELATION_RECEIPT = "pulse_relation_save"
CORRECTION_RECEIPT = "pulse_relation_save.corrects"
PROGRESS_RECEIPT = "pulse_report_progress"


_LIFECYCLE_EVENTS = {
    "card": CardMoved.event_type, "ideation": IdeationMoved.event_type,
    "refinement": RefinementMoved.event_type, "spec": SpecMoved.event_type, "story": StoryMoved.event_type,
}
_THREAD_PARENTS = {"card": Card, "ideation": Ideation, "refinement": Refinement, "spec": Spec}
_QUESTION_MODELS = {"card": QAItem, "ideation": IdeationQAItem, "refinement": RefinementQAItem, "spec": SpecQAItem}
_PROJECT_GRAPH_PREFIX = "lite.project.pending_graph."
_PROGRESS_BATCH_SIZE = 32
_SCENARIO_AUTHORITY_KEY = "_scenario_authority"


def progress_metric(metric: ProgressMetric) -> dict:
    return {"completed": metric.completed, "total": metric.total, "percent": metric.percent}


def card_progress_metrics(scope: AuthoredProgressScope, progress: ScopeProgress) -> dict:
    implementation: dict[str, tuple[int, int]] = {}
    verification: dict[str, tuple[int, int]] = {}
    outcomes: dict[str, tuple[int, int]] = {}
    for item in progress.items:
        if item.kind == "criterion":
            counts, subjects, satisfied = implementation, scope.criteria, item.status == "done"
        else:
            counts, subjects, satisfied = verification, scope.scenarios, item.verified
        for owner in subjects[item.id].card_ids & scope.card_ids:
            completed, total = counts.get(owner, (0, 0))
            counts[owner] = (completed + satisfied, total + 1)
            if item.kind == "scenario":
                passed, total = outcomes.get(owner, (0, 0))
                outcomes[owner] = (passed + (item.status == "passed"), total + 1)
    return {
        "card_implementation": {owner: progress_metric(ProgressMetric(*counts)) for owner, counts in implementation.items()},
        "card_verification": {owner: progress_metric(ProgressMetric(*counts)) for owner, counts in verification.items()},
        "card_validation": {owner: progress_metric(ProgressMetric(*counts)) for owner, counts in outcomes.items()},
    }


def _current_scenario_authority():
    state = VerificationScenarioStateRow
    return and_(
        state.board_id == Spec.board_id, state.spec_id == Spec.id,
        state.spec_edition == Spec.edition, state.deleted.is_(False),
    )


@dataclass(frozen=True, slots=True)
class SpecProgressSource:
    id: str
    title: str
    version: int
    status: SpecStatus
    skip_delivery_evidence: bool
    card_states: frozenset[CardStatus]
    scope: AuthoredProgressScope
    progress: ScopeProgress


class CommunityLiteProgressStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def invalidate_summary(self, *, board_id: str, spec_id: str) -> None:
        await invalidate_recorded_progress(self.session, board_id=board_id, spec_id=spec_id)

    async def recorded_summary(
        self, *, board_id: str, spec_id: str, edition: int, allow_previous: bool = False,
        section: str | None = None,
    ) -> tuple[str, dict, bool] | None:
        summary, generation, scope = ReadinessSummaryRow, ReadinessGenerationRow, ReadinessScopeRow
        current = generation.captured_revision == scope.source_revision
        admissible = or_(current, ReadinessJobRow.state.in_(("pending", "running"))) if allow_previous else current
        payload = summary.payload["recorded_progress"]
        if section is not None:
            payload = payload[section]
        row = (await self.session.execute(
            select(generation.id, payload, current).select_from(scope)
            .outerjoin(ReadinessJobRow, ReadinessJobRow.scope_id == scope.id)
            .join(generation, and_(generation.id == scope.active_generation_id, generation.scope_id == scope.id))
            .join(summary, and_(summary.generation_id == generation.id, summary.card_key == ""))
            .where(scope.board_id == board_id, scope.spec_id == spec_id, scope.edition == edition,
                   scope.tombstone.is_(False), generation.state == "complete",
                   generation.evaluator_version == EVALUATOR_VERSION, admissible)
        )).one_or_none()
        return (row[0], row[1], row[2]) if row is not None and isinstance(row[1], dict) else None

    async def capture_recorded_summary(self, *, board_id: str, spec_id: str, edition: int, revision: int) -> dict | None:
        from pulse_lite.adapters.sqlalchemy_spec_coverage import CommunitySpecCoverageReader

        live = await self.session.scalar(select(ReadinessScopeRow.source_revision).where(
            ReadinessScopeRow.board_id == board_id, ReadinessScopeRow.spec_id == spec_id,
            ReadinessScopeRow.edition == edition, ReadinessScopeRow.tombstone.is_(False),
        ))
        if live != revision:
            return None
        scope = await self.authored_scope(board_id=board_id, spec_id=spec_id)
        if scope is None:
            return None
        progress = await self.project(scope, board_id=board_id, spec_id=spec_id)
        recorded = {
            "implementation": progress_metric(progress.implementation),
            "validation": progress_metric(progress.validation),
            "verified": progress_metric(progress.verified or ProgressMetric(0, 0)),
            **card_progress_metrics(scope, progress),
        }
        try:
            recorded["planning"] = await CommunitySpecCoverageReader(self.session).capture_planning_summary(
                board_id=board_id, spec_id=spec_id,
            )
        except ValueError as exc:
            if str(exc) not in {"spec_coverage_source_invalid", "spec_coverage_source_bound"}:
                raise
        return recorded

    async def thread_parent(self, *, board_id: str, kind: str, identity: str):
        model = _THREAD_PARENTS[kind]
        columns = [model.status, model.archived]
        if kind == "card":
            columns.append(model.card_type)
        return (await self.session.execute(select(*columns).where(
            model.board_id == board_id, model.id == identity,
        ))).one_or_none()

    async def thread_records(self, *, kind: str, identity: str, discussion: bool):
        model = Comment if discussion else _QUESTION_MODELS[kind]
        records = await self.session.stream_scalars(
            select(model).where(getattr(model, f"{kind}_id") == identity)
            .order_by(model.created_at, model.id)
            .execution_options(yield_per=100, populate_existing=True)
        )
        try:
            async for record in records:
                yield record
        finally:
            await records.close()

    async def lifecycle_event_head(self, *, board_id: str, entity_kind: str, entity_id: str) -> str | None:
        payload = DomainEventRow.payload_json
        relevant = or_(
            (DomainEventRow.event_type == _LIFECYCLE_EVENTS[entity_kind])
            & (payload[f"{entity_kind}_id"].as_string() == entity_id),
            (DomainEventRow.event_type == ArtifactArchiveChanged.event_type)
            & (payload["artifact_type"].as_string() == entity_kind)
            & (payload["artifact_id"].as_string() == entity_id),
        )
        if entity_kind in {"ideation", "refinement"}:
            relevant = or_(
                relevant,
                DomainEventRow.event_type.in_((
                    QualityAssessmentRecorded.event_type, QualityClarificationChanged.event_type,
                ))
                & (payload["subject_type"].as_string() == entity_kind)
                & (payload["subject_id"].as_string() == entity_id),
            )
        return await self.session.scalar(
            select(DomainEventRow.id).where(
                DomainEventRow.board_id == board_id, relevant,
            ).order_by(literal_column("domain_events.rowid").desc()).limit(1)
        )

    async def archive_checkpoint(self, *, board_id: str) -> int:
        return await self.session.scalar(select(
            func.coalesce(func.max(literal_column("domain_events.rowid")), 0),
        ).where(
            DomainEventRow.board_id == board_id, DomainEventRow.event_type == ArtifactArchiveChanged.event_type,
        ))

    async def archive_impacts(self, *, board_id: str, after: int) -> list[dict[str, str]]:
        rowid = literal_column("domain_events.rowid")
        rows = await self.session.scalars(select(DomainEventRow.payload_json).where(
            DomainEventRow.board_id == board_id, DomainEventRow.event_type == ArtifactArchiveChanged.event_type,
            rowid > after,
        ).order_by(rowid))
        return [{"type": payload["artifact_type"], "id": payload["artifact_id"]} for payload in rows]

    async def discovery_edit_head(self, *, board_id: str, kind: str, identity: str) -> str | None:
        return await self.session.scalar(
            select(ActivityLog.id).where(
                ActivityLog.board_id == board_id,
                ActivityLog.action == f"{kind}_updated",
                ActivityLog.details[f"{kind}_id"].as_string() == identity,
            ).order_by(literal_column("activity_logs.rowid").desc()).limit(1)
        )

    async def project_edit_head(self, *, board_id: str) -> str | None:
        return await self.session.scalar(
            select(ActivityLog.id).where(
                ActivityLog.board_id == board_id,
                ActivityLog.action.in_(("board_created", "board_updated", "lite_project_saved")),
            ).order_by(literal_column("activity_logs.rowid").desc()).limit(1)
        )

    def stage_project_graph(self, board_id: str) -> None:
        self.session.add(AppSetting(key=f"{_PROJECT_GRAPH_PREFIX}{board_id}", value=board_id))

    async def project_graph_pending(self, board_id: str, realm_id: str | None) -> bool:
        key = await self.session.scalar(
            select(AppSetting.key).join(Board, Board.id == AppSetting.value).where(
                AppSetting.key == f"{_PROJECT_GRAPH_PREFIX}{board_id}",
                Board.id == board_id,
                Board.realm_id == realm_id,
            )
        )
        return key is not None

    async def complete_project_graph(self, board_id: str) -> None:
        await self.session.execute(delete(AppSetting).where(
            AppSetting.key == f"{_PROJECT_GRAPH_PREFIX}{board_id}", AppSetting.value == board_id,
        ))

    async def card_revision(self, *, board_id: str, card_id: str) -> int | None:
        revision = Card.policy_version + func.coalesce(LiteCardProgressRevisionRow.increments, 0)
        return await self.session.scalar(
            select(revision).select_from(Card).outerjoin(
                LiteCardProgressRevisionRow, LiteCardProgressRevisionRow.card_id == Card.id,
            ).where(Card.board_id == board_id, Card.id == card_id)
        )

    async def recall(
        self, *, actor: ActorContext, board_id: str, operation: str, request_id: str, request_digest: str,
    ) -> dict | None:
        key = (board_id, actor.actor_kind, actor.actor_id, operation, request_id)
        row = await self.session.get(LiteMutationReceiptRow, key)
        if row is None:
            return None
        if row.request_digest != request_digest:
            raise LiteMutationConflict("request_id_reused")
        return row.response

    async def recall_progress(
        self, *, actor: ActorContext, board_id: str, request: dict, current_spec_id: str | None,
    ) -> tuple[str, dict] | None:
        key = (board_id, actor.actor_kind, actor.actor_id, PROGRESS_RECEIPT, request["request_id"])
        row = await self.session.get(LiteMutationReceiptRow, key)
        if row is None:
            return None

        def matches(spec_id: str) -> bool:
            return row.request_digest == delivery_digest({**request, "spec_id": spec_id})

        if current_spec_id is not None and matches(current_spec_id):
            return current_spec_id, row.response

        # Receipts bind the original Spec in their digest. Recover that binding
        # within the same Board when the Card's parent has changed.
        spec_ids = await self.session.stream_scalars(
            select(Spec.id).where(Spec.board_id == board_id, Spec.id != current_spec_id),
        )
        try:
            async for spec_id in spec_ids:
                if matches(spec_id):
                    return spec_id, row.response
        finally:
            await spec_ids.close()
        raise LiteMutationConflict("request_id_reused")

    async def guard_relation_request(
        self, *, actor: ActorContext, board_id: str, request_id: str, native_key: str,
        native_actor_type: str, receipt_operation: str | None, native_action: str | None,
    ) -> None:
        """Fence a public request ID across the existing relation receipt stores."""
        lite_operations = set(await self.session.scalars(
            select(LiteMutationReceiptRow.operation).where(
                LiteMutationReceiptRow.board_id == board_id,
                LiteMutationReceiptRow.actor_kind == actor.actor_kind,
                LiteMutationReceiptRow.actor_id == actor.actor_id,
                LiteMutationReceiptRow.operation.in_((RELATION_RECEIPT, CORRECTION_RECEIPT)),
                LiteMutationReceiptRow.request_id == request_id,
            )
        ))
        if receipt_operation in lite_operations:
            return
        native_actions = set(await self.session.scalars(
            select(SpecDependencyOperation.operation).where(
                SpecDependencyOperation.board_id == board_id,
                SpecDependencyOperation.actor_id == actor.actor_id,
                SpecDependencyOperation.actor_type == native_actor_type,
                SpecDependencyOperation.operation.in_(("add", "remove")),
                SpecDependencyOperation.idempotency_key == native_key,
            )
        ))
        if native_action in native_actions:
            return
        if lite_operations or native_actions:
            raise LiteMutationConflict("request_id_reused")

    def remember(
        self, *, actor: ActorContext, board_id: str, operation: str, request_id: str,
        request_digest: str, response: dict,
    ) -> None:
        self.session.add(LiteMutationReceiptRow(
            board_id=board_id, actor_kind=actor.actor_kind, actor_id=actor.actor_id,
            operation=operation, request_id=request_id, request_digest=request_digest,
            response=response, created_at=datetime.now(timezone.utc),
        ))

    async def results(self, *, board_id: str, spec_id: str) -> dict[tuple[str, str], LiteProgressResultRow]:
        rows = await self.session.scalars(
            select(LiteProgressResultRow).where(
                LiteProgressResultRow.board_id == board_id,
                LiteProgressResultRow.spec_id == spec_id,
            ).execution_options(populate_existing=True)
        )
        return {(row.kind, row.item_id): row for row in rows}

    @staticmethod
    def _declared_results(board_id: str, spec_ids: list[str]):
        result, state = LiteProgressResultRow, VerificationScenarioStateRow
        earlier = aliased(state)
        previous_edition = exists(select(earlier.scenario_id).where(
            earlier.board_id == result.board_id, earlier.spec_id == result.spec_id,
            earlier.scenario_id == result.item_id, earlier.spec_edition < Spec.edition,
        ).correlate(result, Spec))
        return select(
            result.spec_id, result.kind, result.item_id, result.card_id, result.subject_digest,
            result.result, result.reported_by, result.reported_at, state.scenario_sha256,
            state.spec_edition, state.generation,
            case((state.generation == 1, previous_edition), else_=False).label("previous_edition"),
        ).select_from(result).join(
            Spec, and_(Spec.board_id == result.board_id, Spec.id == result.spec_id),
        ).outerjoin(
            state, and_(_current_scenario_authority(), result.kind == "scenario", state.scenario_id == result.item_id),
        ).where(result.board_id == board_id, result.spec_id.in_(spec_ids))

    @staticmethod
    def _checkpoint_query(board_id: str, spec_ids: list[str]):
        """Non-revoked progress records from the current edition and execution."""
        record = CardDeliveryEvidenceRecordRow
        revoked = aliased(record)
        event = DomainEventRow
        started = select(func.max(event.occurred_at)).where(
            event.board_id == record.board_id, event.event_type == CardMoved.event_type,
            event.payload_json["card_id"].as_string() == record.card_id,
            event.payload_json["to_status"].as_string() == CardStatus.IN_PROGRESS.value,
            event.payload_json["from_status"].as_string() != CardStatus.ON_HOLD.value,
        ).correlate(record).scalar_subquery()
        return select(record).join(
            Spec, and_(Spec.board_id == record.board_id, Spec.id == record.spec_id,
                       Spec.edition == record.spec_edition),
        ).where(
            record.board_id == board_id, record.spec_id.in_(spec_ids),
            record.kind == "progress", record.payload["progress"].as_string().is_not(None),
            or_(started.is_(None), record.created_at >= started),
            ~exists(select(revoked.id).where(
                revoked.board_id == record.board_id, revoked.card_id == record.card_id,
                revoked.spec_id == record.spec_id, revoked.spec_edition == record.spec_edition,
                revoked.kind == "revoke", revoked.actor_kind.in_(("human", "user")),
                revoked.payload["record_id"].as_string() == record.id,
            ).correlate(record)),
        )
    async def current_checkpoints(
        self, *, board_id: str, spec_ids: list[str], card_id: str | None = None, material_only: bool = False,
    ):
        record = CardDeliveryEvidenceRecordRow
        query = self._checkpoint_query(board_id, spec_ids)
        if material_only:
            query = query.where(record.payload["progress"]["material_change"].as_string() != "none")
        by_recency = (record.created_at.desc(), record.id.desc())
        if card_id is not None:
            query = query.where(record.card_id == card_id).order_by(*by_recency).limit(1)
        else:
            ranked = query.with_only_columns(
                record.id, func.row_number().over(partition_by=record.card_id, order_by=by_recency).label("rank"),
            ).subquery()
            query = select(record).join(ranked, ranked.c.id == record.id).where(ranked.c.rank == 1)
        return {row.card_id: row for row in await self.session.scalars(query)}

    @staticmethod
    def _checkpoint_source(record) -> tuple[datetime, str | None, str | None]:
        source = record.payload["progress"]["source_state"]
        return record.created_at, source.get("source_ref"), source.get("declared_revision")

    async def checkpoint_impact(self, *, board_id: str, spec_id: str, card_id: str) -> ImpactEvidence | None:
        """Project declared impact from the current execution's non-revoked checkpoints."""
        record = CardDeliveryEvidenceRecordRow
        identities = {
            "files": ("repo", "path"),
            "symbols": ("repo", "file", "kind", "name"),
            "surfaces": ("kind", "identifier"),
            "tests": ("repo", "test_file_path", "test_function", "scenario_id"),
        }
        delta = record.payload["progress"]["impact_delta"]
        query = self._checkpoint_query(board_id, [spec_id]).where(
            record.card_id == card_id,
            or_(*(func.json_array_length(delta[section]) > 0 for section in identities)),
        ).order_by(record.created_at.desc(), record.id.desc())
        impact = {section: {} for section in identities}
        limits = {"files": 200, "symbols": 200, "surfaces": 50, "tests": 100}
        async for checkpoint in await self.session.stream_scalars(query):
            for section, keys in identities.items():
                claims = impact[section]
                for item in checkpoint.payload["progress"]["impact_delta"].get(section, ()):
                    if len(claims) >= limits[section]:
                        break
                    claims.setdefault(tuple(item.get(key) for key in keys), item)
        if not any(impact.values()):
            return None
        return ImpactEvidence.model_validate({section: list(claims.values()) for section, claims in impact.items()})

    async def checkpoint_file_history(self, *, board_id: str, spec_id: str, card_id: str) -> dict:
        """Latest declared change per path, including work without a registered source."""
        record = CardDeliveryEvidenceRecordRow
        rows = list(await self.session.scalars(
            self._checkpoint_query(board_id, [spec_id]).where(
                record.card_id == card_id,
                func.json_array_length(record.payload["progress"]["impact_delta"]["files"]) > 0,
            ).order_by(record.created_at.desc(), record.id.desc()).limit(21)
        ))
        files = {}
        for row in rows[:20]:
            for change in row.payload["progress"]["impact_delta"]["files"]:
                files.setdefault((change["repo"], change["path"]), {**change, "checkpoint_id": row.id})
        return {"files": list(files.values())[:100], "truncated": len(rows) > 20 or len(files) > 100,
                "claim_only": True}

    async def authored_scope(
        self, *, board_id: str, spec_id: str, include_corrections: bool = True,
    ) -> AuthoredProgressScope | None:
        spec = (
            await self.session.execute(
                select(Spec.acceptance_criteria, Spec.test_scenarios,
                       *(getattr(Spec, name) for name in VERIFICATION_REQUIREMENT_FIELDS.values())).where(
                    Spec.board_id == board_id, Spec.id == spec_id, Spec.archived.is_(False),
                )
            )
        ).one_or_none()
        if spec is None:
            return None
        cards = (await self.session.execute(
            select(Card.id, Card.test_scenario_ids, Card.card_type, Card.status).where(*self._active_cards(board_id, spec_id))
        )).all()
        corrections = await self.corrective_links(board_id=board_id, spec_id=spec_id) if include_corrections else []
        scope = self._build_scope(board_id, spec_id, spec, cards, corrections)
        checkpoints = await self.current_checkpoints(board_id=board_id, spec_ids=[spec_id])
        material = await self.current_checkpoints(board_id=board_id, spec_ids=[spec_id], material_only=True)
        return replace(scope, checkpoint_card_ids=frozenset(checkpoints),
                       material_checkpoints={card_id: self._checkpoint_source(row) for card_id, row in material.items()})

    @staticmethod
    def _build_scope(board_id: str, spec_id: str, spec, cards, corrections) -> AuthoredProgressScope:
        collections = {name: getattr(spec, name, None) or [] for name in VERIFICATION_REQUIREMENT_FIELDS.values()}
        collections["acceptance_criteria"] = spec.acceptance_criteria or []
        responsibility = resolve_implementation_responsibility(
            board_id=board_id, spec_id=spec_id, collections=collections,
            qualification=resolve_requirement_verification(spec_id=spec_id, collections=collections),
            cards=[{"id": row.id, "card_type": row.card_type.value, "status": row.status.value,
                    "board_id": board_id, "spec_id": spec_id, "archived": False} for row in cards],
        )
        criterion_owners = defaultdict(set)
        if responsibility.population_complete:
            for row in responsibility.rows:
                if not row.blockers:
                    for contribution in row.contributions:
                        for criterion_id in contribution.criterion_ids:
                            criterion_owners[criterion_id].add(contribution.card_id)
        scope = resolve_authored_progress_scope(
            board_id=board_id,
            spec_id=spec_id,
            criteria=spec.acceptance_criteria or [],
            scenarios=spec.test_scenarios or [],
            inherited_criterion_owners={key: frozenset(value) for key, value in criterion_owners.items()},
            card_scenarios={row.id: row.test_scenario_ids or [] for row in cards},
            implementation_card_ids=frozenset(
                row.id for row in cards if row.card_type != CardType.TEST
            ),
        )
        if not corrections:
            return scope
        criteria, scenarios = dict(scope.criteria), dict(scope.scenarios)
        for link in corrections:
            if not {link.bug_id, link.origin_id} <= scope.card_ids:
                continue
            for identity in link.criterion_ids:
                item = scope.criteria.get(identity)
                if item and item.card_ids == {link.origin_id}:
                    criteria[identity] = replace(item, card_ids=frozenset({link.bug_id}))
            for identity in link.scenario_ids:
                authored, effective = scope.scenarios.get(identity), scenarios.get(identity)
                if authored and link.origin_id in authored.card_ids:
                    scenarios[identity] = replace(effective, card_ids=effective.card_ids | {link.bug_id})
        return replace(scope, criteria=criteria, scenarios=scenarios)

    async def board_spec_progress(self, board_id: str) -> AsyncIterator[SpecProgressSource]:
        """Read only progress inputs, in checked batches within the caller's snapshot."""
        specs = select(
            Spec.id, Spec.title, Spec.version, Spec.status, Spec.skip_delivery_evidence,
            Spec.acceptance_criteria, Spec.test_scenarios,
            *(getattr(Spec, name) for name in VERIFICATION_REQUIREMENT_FIELDS.values()),
        ).where(
            Spec.board_id == board_id, Spec.archived.is_(False), Spec.status != SpecStatus.CANCELLED,
        ).order_by(Spec.id).limit(_PROGRESS_BATCH_SIZE)
        after = None
        while True:
            batch = (await self.session.execute(specs if after is None else specs.where(Spec.id > after))).all()
            if not batch:
                break
            spec_ids = [row.id for row in batch]
            cards = defaultdict(list)
            for row in await self.session.execute(
                select(Card.spec_id, Card.id, Card.test_scenario_ids, Card.card_type, Card.status).where(
                    *self._active_board_cards(board_id), Card.spec_id.in_(spec_ids),
                )
            ):
                cards[row.spec_id].append(row)
            corrections = defaultdict(list)
            links = await self.session.scalars(
                select(LiteCorrectiveLinkRow).where(
                    LiteCorrectiveLinkRow.board_id == board_id,
                    LiteCorrectiveLinkRow.spec_id.in_(spec_ids),
                    LiteCorrectiveLinkRow.removed_at.is_(None),
                ).order_by(LiteCorrectiveLinkRow.created_at, LiteCorrectiveLinkRow.id)
            )
            for link in links:
                corrections[link.spec_id].append(link)
            observations = defaultdict(list)
            for row in await self.session.execute(self._declared_results(board_id, spec_ids)):
                observations[row.spec_id].append(row)
            native = await CommunityVerificationCurrentnessStore(self.session).read_operational_results(
                board_id=board_id, spec_ids=spec_ids,
            )
            checkpoint_ids = defaultdict(set)
            for card_id, row in (await self.current_checkpoints(board_id=board_id, spec_ids=spec_ids)).items():
                checkpoint_ids[row.spec_id].add(card_id)
            material_checkpoints = defaultdict(dict)
            for row in (await self.current_checkpoints(board_id=board_id, spec_ids=spec_ids, material_only=True)).values():
                material_checkpoints[row.spec_id][row.card_id] = self._checkpoint_source(row)
            for spec in batch:
                spec_cards = cards[spec.id]
                scope = self._build_scope(board_id, spec.id, spec, spec_cards, corrections[spec.id])
                scope = replace(scope, checkpoint_card_ids=frozenset(checkpoint_ids[spec.id]),
                                material_checkpoints=material_checkpoints[spec.id])
                yield SpecProgressSource(
                    spec.id, spec.title, spec.version, spec.status, spec.skip_delivery_evidence,
                    frozenset(row.status for row in spec_cards), scope,
                    scope.project(self._observations(scope, observations[spec.id], native.get(spec.id, {}))),
                )
            if len(batch) < _PROGRESS_BATCH_SIZE:
                break
            after = batch[-1].id

    async def spec_work_cards(self, *, board_id: str, spec_id: str):
        query = select(Card.id, Card.status).where(
            *self._active_cards(board_id, spec_id),
            Card.card_type != CardType.TEST, Card.status != CardStatus.DONE,
        ).order_by(
            case((Card.status.in_((CardStatus.STARTED, CardStatus.IN_PROGRESS, CardStatus.VALIDATION)), 0), else_=1),
            case((Card.priority == "critical", 0), (Card.priority == "very_high", 1),
                 (Card.priority == "high", 2), (Card.priority == "medium", 3),
                 (Card.priority == "low", 4), else_=5),
            Card.position, Card.id,
        ).limit(_PROGRESS_BATCH_SIZE)
        offset = 0
        while True:
            rows = (await self.session.execute(query.offset(offset))).all()
            for row in rows:
                yield row
            if len(rows) < _PROGRESS_BATCH_SIZE:
                break
            offset += len(rows)

    async def spec_review(self, *, board_id: str, spec_id: str, edition: int,
                          operation: str = "spec_review") -> dict | None:
        return await self.session.scalar(
            select(LiteMutationReceiptRow.response).where(
                LiteMutationReceiptRow.board_id == board_id,
                LiteMutationReceiptRow.operation == operation,
                LiteMutationReceiptRow.response["spec_id"].as_string() == spec_id,
                LiteMutationReceiptRow.response["edition"].as_integer() == edition,
            ).order_by(LiteMutationReceiptRow.created_at.desc(), LiteMutationReceiptRow.request_id.desc()).limit(1)
        )

    async def record_spec_review(self, *, actor: ActorContext, board_id: str, details: dict,
                                 operation: str = "spec_review") -> None:
        review_id = str(uuid4())
        self.remember(actor=actor, board_id=board_id, operation=operation, request_id=review_id,
                      request_digest=delivery_digest(details), response={**details, "review_id": review_id})
        revision = ValidationSourceRevisionRow
        await self.session.execute(update(revision).where(
            revision.scope_kind == "spec", revision.scope_id == details["spec_id"],
        ).values(revision=revision.revision + 1))

    async def corrective_links(self, *, board_id: str, spec_id: str) -> list[LiteCorrectiveLinkRow]:
        return list(await self.session.scalars(
            select(LiteCorrectiveLinkRow).where(
                LiteCorrectiveLinkRow.board_id == board_id,
                LiteCorrectiveLinkRow.spec_id == spec_id,
                LiteCorrectiveLinkRow.removed_at.is_(None),
            ).order_by(LiteCorrectiveLinkRow.created_at, LiteCorrectiveLinkRow.id)
        ))

    def add_corrective_link(
        self, *, actor: ActorContext, board_id: str, spec_id: str, bug_id: str, origin_id: str,
        criterion_ids: list[str], scenario_ids: list[str],
    ) -> LiteCorrectiveLinkRow:
        link = LiteCorrectiveLinkRow(
            id=str(uuid4()), board_id=board_id, spec_id=spec_id, bug_id=bug_id, origin_id=origin_id,
            criterion_ids=criterion_ids, scenario_ids=scenario_ids,
            created_by=actor.actor_id, created_at=datetime.now(timezone.utc),
        )
        self.session.add(link)
        return link

    @staticmethod
    def remove_corrective_link(link: LiteCorrectiveLinkRow, *, actor: ActorContext, reason: str) -> None:
        link.removed_at = datetime.now(timezone.utc)
        link.removed_by = actor.actor_id
        link.removal_reason = reason

    async def related_bugs(self, *, board_id: str, spec_id: str, origin_id: str) -> list[tuple[str, CardStatus]]:
        return list((await self.session.execute(
            select(Card.id, Card.status).join(LiteCorrectiveLinkRow, LiteCorrectiveLinkRow.bug_id == Card.id).where(
                *self._active_cards(board_id, spec_id),
                LiteCorrectiveLinkRow.board_id == board_id,
                LiteCorrectiveLinkRow.spec_id == spec_id,
                LiteCorrectiveLinkRow.origin_id == origin_id,
                LiteCorrectiveLinkRow.removed_at.is_(None),
                Card.origin_task_id == origin_id,
            ).order_by(LiteCorrectiveLinkRow.created_at.desc(), LiteCorrectiveLinkRow.id)
        )).tuples())

    async def active_card_states(self, *, board_id: str, spec_id: str) -> tuple[CardStatus, ...]:
        return tuple(await self.session.scalars(
            select(Card.status).where(*self._active_cards(board_id, spec_id)).distinct().order_by(Card.status)
        ))

    async def scenario_card_links(
        self, *, board_id: str, spec_id: str, scenario_id: str, declared_card_ids: frozenset[str],
        include_corrections: bool = False,
    ) -> list[str]:
        cards = (await self.session.execute(
            select(Card.id, Card.test_scenario_ids).where(*self._active_cards(board_id, spec_id))
        )).all()
        linked = {identity for identity, links in cards
                  if identity in declared_card_ids or scenario_id in (links or ())}
        if not include_corrections:
            return sorted(linked)
        active = {identity for identity, _ in cards}
        corrections = await self.corrective_links(board_id=board_id, spec_id=spec_id)
        corrective = {link.bug_id for link in corrections if link.bug_id in active
                      and link.origin_id in linked and scenario_id in link.scenario_ids}
        return sorted(linked | corrective)

    async def scenarios_created_after_completion(
        self, *, board_id: str, spec_id: str, card_id: str, scenario_ids: tuple[str, ...],
    ) -> frozenset[str]:
        payload = DomainEventRow.payload_json
        completed_at = await self.session.scalar(
            select(func.max(DomainEventRow.occurred_at)).where(
                DomainEventRow.board_id == board_id,
                DomainEventRow.event_type == CardMoved.event_type,
                payload["card_id"].as_string() == card_id,
                payload["to_status"].as_string() == CardStatus.DONE.value,
            )
        )
        if completed_at is None:
            return frozenset()
        identity = payload["entity_id"].as_string()
        return frozenset(await self.session.scalars(
            select(identity).where(
                DomainEventRow.board_id == board_id,
                DomainEventRow.event_type == StructuredSpecEntityCreated.event_type,
                payload["spec_id"].as_string() == spec_id,
                payload["entity_type"].as_string() == "test_scenario",
                identity.in_(scenario_ids),
            ).group_by(identity).having(func.min(DomainEventRow.occurred_at) > completed_at)
        ))

    @staticmethod
    def _active_board_cards(board_id: str) -> tuple:
        return (
            Card.board_id == board_id,
            Card.archived.is_(False), Card.status != CardStatus.CANCELLED,
        )

    @classmethod
    def _active_cards(cls, board_id: str, spec_id: str) -> tuple:
        return (*cls._active_board_cards(board_id), Card.spec_id == spec_id)

    async def project(
        self, scope: AuthoredProgressScope, *, board_id: str, spec_id: str, card_id: str | None = None,
    ) -> ScopeProgress:
        observations = await self.observations(scope, board_id=board_id, spec_id=spec_id)
        return scope.project(observations, card_id=card_id)

    async def observations(
        self, scope: AuthoredProgressScope, *, board_id: str, spec_id: str,
    ) -> dict[tuple[str, str], ProgressObservation]:
        declared = await self.session.execute(self._declared_results(board_id, [spec_id]))
        native = await CommunityVerificationCurrentnessStore(self.session).read_operational_results(
            board_id=board_id, spec_ids=[spec_id],
        )
        return self._observations(scope, declared, native.get(spec_id, {}))

    @staticmethod
    def _declared_status(row) -> str:
        if row.kind == "scenario":
            if row.scenario_sha256 is None or row.subject_digest != "sha256:" + row.scenario_sha256:
                return "stale"
            current = {"edition": row.spec_edition, "generation": row.generation}
            if _SCENARIO_AUTHORITY_KEY in row.result:
                if row.result[_SCENARIO_AUTHORITY_KEY] != current:
                    return "stale"
            elif row.generation != 1 or row.previous_edition:
                # Old Lite rows are unambiguous only before a scope reset.
                return "stale"
        return row.result["status"]

    @staticmethod
    def _observations(scope, declared, native):
        observations = {}
        for row in declared:
            current = CommunityLiteProgressStore._declared_status(row)
            observations[(row.kind, row.item_id)] = ProgressObservation(
                row.card_id, row.subject_digest, current, row.reported_at,
                reported_status=row.result["status"], reported_by=row.reported_by,
                reported_at=row.reported_at.isoformat(),
                summary=row.result.get("summary") or row.result.get("notes"),
            )
        for scenario_id, outcome in native.items():
            subject = scope.scenarios.get(scenario_id)
            digest = "sha256:" + outcome.scenario_sha256
            if subject is None or subject.digest != digest:
                continue
            key = ("scenario", scenario_id)
            observation = observations.get(key)
            if (observation is None or observation.digest != digest or observation.status == "stale"
                    or (outcome.recorded_at is not None and outcome.recorded_at > observation.observed_at)):
                observation = replace(observation, card_id=None, digest=digest, status=outcome.status,
                                      observed_at=outcome.observed_at) if observation else ProgressObservation(
                    None, digest, outcome.status, outcome.observed_at,
                )
            evidence_status = outcome.status
            issue = "The recorded proof covers a previous version of this scenario." if outcome.status == "stale" else None
            for card_id in sorted(subject.card_ids):
                if issue is not None:
                    break
                checkpoint = scope.material_checkpoints.get(card_id)
                if checkpoint is None:
                    continue
                changed_at, source_ref, revision = checkpoint
                changed_at = changed_at if changed_at.tzinfo else changed_at.replace(tzinfo=timezone.utc)
                if outcome.observed_at is None:
                    issue = "The accepted record has no observation time for the latest work."
                elif changed_at >= outcome.observed_at:
                    issue = (
                        f"The reported observation ({outcome.observed_at.isoformat()}) is not after "
                        f"the material checkpoint ({changed_at.isoformat()})."
                    )
                elif source_ref and revision and (source_ref, revision) not in outcome.sources:
                    issue = "The reported sources do not include the registered source revision from the material checkpoint."
                if issue is not None:
                    evidence_status = "stale"
            observations[key] = replace(observation, verification_status=evidence_status,
                                        verification_id=outcome.accepted_result_id, verification_issue=issue)
        return observations

    async def record_result(
        self, *, actor: ActorContext, board_id: str, spec_id: str, card_id: str,
        kind: str, item_id: str, subject_digest: str, result: dict,
    ) -> None:
        if kind == "scenario":
            state = VerificationScenarioStateRow
            authority = (await self.session.execute(select(state.spec_edition, state.generation)
                .join(Spec, _current_scenario_authority()).where(
                    state.board_id == board_id, state.spec_id == spec_id, state.scenario_id == item_id,
                    state.scenario_sha256 == subject_digest.removeprefix("sha256:"),
                ))).one_or_none()
            if authority is None:
                raise LiteMutationConflict("scenario_revision_changed")
            result = {**result, _SCENARIO_AUTHORITY_KEY: {
                "edition": authority.spec_edition, "generation": authority.generation,
            }}
        fields = {
            "card_id": card_id,
            "subject_digest": subject_digest,
            "result": result,
            "reported_by": actor.actor_id,
            "reported_at": datetime.now(timezone.utc),
        }
        statement = insert(LiteProgressResultRow).values(
            board_id=board_id, spec_id=spec_id, kind=kind, item_id=item_id, **fields,
        )
        stored_id = await self.session.scalar(statement.on_conflict_do_update(
            index_elements=["spec_id", "kind", "item_id"],
            set_=fields,
            where=LiteProgressResultRow.board_id == board_id,
        ).returning(LiteProgressResultRow.item_id))
        if stored_id is None:
            raise LiteMutationConflict("result_scope_changed")

    async def advance_card_revision(
        self, *, board_id: str, spec_id: str, card_id: str, expected_revision: int,
    ) -> int:
        revisions = LiteCardProgressRevisionRow
        revision = Card.policy_version + func.coalesce(revisions.increments, 0)
        source = select(Card.id, literal(1)).outerjoin(revisions, revisions.card_id == Card.id).where(
            Card.id == card_id, Card.board_id == board_id, Card.spec_id == spec_id,
            Card.archived.is_(False), revision == expected_revision,
        )
        updated = await self.session.scalar(self._advance_revisions(source).returning(revisions.card_id))
        if updated is None:
            raise LiteMutationConflict("card_revision_changed")
        return expected_revision + 1

    @staticmethod
    def _advance_revisions(source):
        revisions = LiteCardProgressRevisionRow
        return insert(revisions).from_select(("card_id", "increments"), source).on_conflict_do_update(
            index_elements=[revisions.card_id], set_={"increments": revisions.increments + 1},
        )

    async def advance_related_card_revisions(
        self, *, board_id: str, spec_id: str, card_ids: frozenset[str],
    ) -> None:
        if card_ids:
            source = select(Card.id, literal(1)).where(*self._active_cards(board_id, spec_id), Card.id.in_(card_ids))
            await self.session.execute(self._advance_revisions(source))
