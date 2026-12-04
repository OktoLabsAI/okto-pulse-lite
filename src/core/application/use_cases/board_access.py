"""Shared board-access preflight for transport-neutral use cases."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from core.application.use_cases.base import ActorContext
from core.domain.realm import LOCAL_REALM_ID
from core.ports.permission_policy import board_membership_allows_read
from core.repositories.interfaces.unit_of_work import PulseUnitOfWork


async def load_accessible_board(
    uow: PulseUnitOfWork,
    board_id: str,
    actor: ActorContext,
    *,
    allowed_share_permissions: Collection[str] | None = None,
) -> Any | None:
    """Return the board for its owner, a share recipient or a verified agent.

    ``None`` deliberately covers both a missing board and a denied board so callers
    can preserve non-enumerable not-found envelopes at their inbound boundary.
    """
    if actor.board_id is not None and actor.board_id != board_id:
        return None

    board = await uow.boards.get(board_id)
    if board is None:
        return None
    # Community actors that predate realm propagation are explicitly local.
    # Likewise a legacy board with no stored realm is local-only compatibility,
    # never a wildcard into tenant realms.
    actor_realm = actor.realm_id or LOCAL_REALM_ID
    board_realm = getattr(board, "realm_id", None) or LOCAL_REALM_ID
    if board_realm != actor_realm:
        return None
    # MCP already verifies the agent's grant at authentication. An agent REST
    # adapter can carry the same fact after checking the grant in its own UoW.
    verified_agent = actor.board_id == board_id and (
        actor.source == "mcp" or (actor.actor_kind == "agent" and actor.verified_agent_board_access)
    )
    if board_membership_allows_read(
        owner_id=getattr(board, "owner_id", None), actor_id=actor.actor_id,
        verified_agent_board_access=verified_agent,
    ):
        return board

    shares = uow.services.shares
    share_only = getattr(shares, "get_share_permission", None)
    permission = (
        await share_only(board_id, actor.actor_id)
        if callable(share_only)
        else await shares.get_user_permission(board_id, actor.actor_id)
    )
    if not board_membership_allows_read(owner_id=getattr(board, "owner_id", None), actor_id=actor.actor_id,
            share_permission=permission, allowed_share_permissions=allowed_share_permissions):
        return None
    return board


async def load_accessible_card(
    uow: PulseUnitOfWork,
    card_id: str,
    actor: ActorContext,
    *,
    expected_board_id: str | None = None,
    allowed_share_permissions: Collection[str] | None = None,
) -> Any | None:
    """Resolve ``card -> board -> actor`` without exposing global child IDs."""

    card = await uow.services.cards.get_card(card_id)
    if card is None:
        return None
    board_id = getattr(card, "board_id", None)
    if board_id is None or (
        expected_board_id is not None and board_id != expected_board_id
    ):
        return None
    if await load_accessible_board(
        uow,
        board_id,
        actor,
        allowed_share_permissions=allowed_share_permissions,
    ) is None:
        return None
    return card


__all__ = ["load_accessible_board", "load_accessible_card"]
