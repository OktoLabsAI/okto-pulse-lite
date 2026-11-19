"""Transaction-bound Lite progress records and technical mutation receipts."""

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.application.lite_scope_progress import AuthoredProgressScope, ProgressObservation, resolve_authored_progress_scope
from core.application.use_cases.base import ActorContext
from core.domain.enums import CardStatus
from core.domain.scope_progress import ScopeProgress
from pulse_lite.adapters.sqlalchemy_models import Card, LiteMutationReceiptRow, LiteProgressResultRow, Spec


class LiteProgressConflict(ValueError):
    """The caller must refresh its scope or choose a new request ID."""


class CommunityLiteProgressStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def recall(
        self, *, actor: ActorContext, board_id: str, operation: str, request_id: str, request_digest: str,
    ) -> dict | None:
        key = (board_id, actor.actor_kind, actor.actor_id, operation, request_id)
        row = await self.session.get(LiteMutationReceiptRow, key)
        if row is None:
            return None
        if row.request_digest != request_digest:
            raise LiteProgressConflict("request_id_reused")
        return row.response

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

    async def authored_scope(self, *, board_id: str, spec_id: str) -> AuthoredProgressScope | None:
        spec = (
            await self.session.execute(
                select(Spec.acceptance_criteria, Spec.test_scenarios).where(
                    Spec.board_id == board_id, Spec.id == spec_id, Spec.archived.is_(False),
                )
            )
        ).one_or_none()
        if spec is None:
            return None
        cards = await self.session.execute(
            select(Card.id, Card.test_scenario_ids).where(
                Card.board_id == board_id,
                Card.spec_id == spec_id,
                Card.archived.is_(False),
                Card.status != CardStatus.CANCELLED,
            )
        )
        return resolve_authored_progress_scope(
            board_id=board_id,
            spec_id=spec_id,
            criteria=spec.acceptance_criteria or [],
            scenarios=spec.test_scenarios or [],
            card_scenarios={identity: links or [] for identity, links in cards},
        )

    async def project(
        self, scope: AuthoredProgressScope, *, board_id: str, spec_id: str, card_id: str | None = None,
    ) -> ScopeProgress:
        heads = await self.results(board_id=board_id, spec_id=spec_id)
        return scope.project({
            key: ProgressObservation(row.card_id, row.subject_digest, row.result["status"])
            for key, row in heads.items()
        }, card_id=card_id)

    async def record_result(
        self, *, actor: ActorContext, board_id: str, spec_id: str, card_id: str,
        kind: str, item_id: str, subject_digest: str, result: dict,
    ) -> None:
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
            raise LiteProgressConflict("result_scope_changed")

    async def advance_card_revision(
        self, *, board_id: str, spec_id: str, card_id: str, expected_revision: int,
    ) -> int:
        revision = await self.session.scalar(
            update(Card).where(
                Card.id == card_id,
                Card.board_id == board_id,
                Card.spec_id == spec_id,
                Card.policy_version == expected_revision,
                Card.archived.is_(False),
            ).values(policy_version=Card.policy_version + 1).returning(Card.policy_version)
        )
        if revision is None:
            raise LiteProgressConflict("card_revision_changed")
        return revision
