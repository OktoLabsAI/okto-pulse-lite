"""Persist Lite proposals alongside the existing board-scoped proposal records."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.domain.delivery_inventory import delivery_digest
from pulse_lite.adapters.sqlalchemy_models import KGCurationProposal


_PROPOSAL_OPERATION = "pulse_knowledge_update.v1"


class InvalidKnowledgeProposalRecord(ValueError):
    """A stored Lite proposal no longer matches its original plan."""


class CommunityLiteKnowledgeStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _project(record: KGCurationProposal) -> dict:
        created_at = record.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return {
            **record.plan,
            "id": record.proposal_id,
            "board_id": record.board_id,
            "created_by": record.created_by,
            "created_at": created_at.isoformat(),
            "status": record.status,
        }

    def propose(self, *, board_id: str, actor_id: str, plan: dict) -> dict:
        record = KGCurationProposal(
            proposal_id=f"prop_{uuid4().hex}", board_id=board_id, operation=_PROPOSAL_OPERATION,
            plan=plan, proposal_hash=delivery_digest(plan), created_by=actor_id,
            created_at=datetime.now(timezone.utc), status="pending",
        )
        self.session.add(record)
        return self._project(record)

    async def get(self, *, board_id: str, proposal_id: str) -> dict | None:
        record = await self.session.scalar(select(KGCurationProposal).where(
            KGCurationProposal.board_id == board_id,
            KGCurationProposal.proposal_id == proposal_id,
            KGCurationProposal.operation == _PROPOSAL_OPERATION,
        ))
        if record is None:
            return None
        if (
            not isinstance(record.plan, dict) or record.plan.get("revision") != 1
            or delivery_digest(record.plan) != record.proposal_hash
        ):
            raise InvalidKnowledgeProposalRecord(proposal_id)
        return self._project(record)
