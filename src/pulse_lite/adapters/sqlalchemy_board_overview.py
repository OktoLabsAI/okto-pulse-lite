"""Read bounded MCP Board projections from the native relational tables."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.domain.realm import RealmScope
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, Card, Ideation, Spec


_COLLECTIONS = {
    "ideations": select(
        Ideation.id, Ideation.title, Ideation.status, Ideation.complexity,
        Ideation.edition, Ideation.version, Ideation.labels,
    ).join(Board, Board.id == Ideation.board_id).where(Ideation.archived.is_(False)).order_by(
        Ideation.updated_at.desc(), Ideation.id,
    ),
    "specs": select(
        Spec.id, Spec.title, Spec.status, Spec.edition, Spec.version, Spec.labels,
    ).join(Board, Board.id == Spec.board_id).where(Spec.archived.is_(False)).order_by(
        Spec.updated_at.desc(), Spec.id,
    ),
    "cards": select(
        Card.id, Card.title, Card.description, Card.status, Card.position,
        Card.assignee_id, Card.spec_id, Card.due_date, Card.labels,
    ).join(Board, Board.id == Card.board_id).order_by(Card.id),
    "agents": select(
        Agent.id, Agent.name, Agent.description, Agent.is_active,
    ).join(AgentBoard, AgentBoard.agent_id == Agent.id).join(
        Board, Board.id == AgentBoard.board_id,
    ).order_by(Agent.created_at, Agent.id),
}


class CommunityBoardOverviewStore:
    def __init__(self, session: AsyncSession, realm_scope: RealmScope) -> None:
        self._session = session
        self._realm_scope = realm_scope

    async def read_collections(
        self, board_id: str, include: set[str], *, offset: int, limit: int,
    ) -> tuple[dict, dict]:
        counts = {}
        collections = {}
        for kind, query in _COLLECTIONS.items():
            scoped = query.where(Board.id == board_id, Board.realm_id == self._realm_scope.realm_id)
            counts[kind] = await self._session.scalar(
                scoped.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
            )
            if kind in include:
                rows = await self._session.execute(scoped.offset(offset).limit(limit))
                collections[kind] = rows.all()
        return counts, collections

    async def list_granted_boards(self, agent_id: str, *, offset: int, limit: int) -> tuple[int, list[dict]]:
        scoped = select(Board.id, Board.name, Board.description).join(
            AgentBoard, AgentBoard.board_id == Board.id,
        ).where(
            AgentBoard.agent_id == agent_id, Board.realm_id == self._realm_scope.realm_id,
        )
        total = await self._session.scalar(scoped.with_only_columns(func.count(), maintain_column_froms=True))
        result = await self._session.execute(scoped.order_by(Board.name, Board.id).offset(offset).limit(limit))
        return total, [dict(row) for row in result.mappings()]
