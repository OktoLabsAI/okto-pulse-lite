"""Expose scoped planning and Card context through the native MCP projectors."""

import json

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.domain.delivery_inventory import delivery_digest
from core.mcp.entity_context import (
    read_native_card_context, read_native_ideation_context, read_native_refinement_context, read_native_spec_context,
)
from core.repositories import PulseUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_read import read_card_spec_links


_READERS = {
    "card": read_native_card_context,
    "ideation": read_native_ideation_context,
    "refinement": read_native_refinement_context,
    "spec": read_native_spec_context,
}


async def read_entity_context(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id = arguments["board_id"]
    kind, identity = arguments["target_type"], arguments["target_id"]
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    requirements = [PermissionRequirement("board.read"), PermissionRequirement(f"{kind}.entity.read")]
    if kind == "card":
        requirements.append(PermissionRequirement("card.entity.context_read"))
    await require_all(actor, *requirements, uow=uow, board_id=board_id)

    options = arguments.get("context", {})
    result = json.loads(await _READERS[kind](board_id, identity, actor=actor, uow=uow, **options))
    if result.get("error") == f"{kind.title()} not found":
        raise EntityNotFoundError(kind, identity)
    if result.get("error"):
        raise LiteToolError(
            "CONFLICT", "planning_context_unavailable", "The native context could not be resolved consistently.",
        )
    if kind == "card" and options.get("context_scope", "all") == "all":
        card = await uow.services.cards.get_card(identity)
        if card is not None and card.board_id == board_id:
            links = await read_card_spec_links(card, actor, uow)
            if links is not None:
                result["spec_links"] = links
    return {
        "result": result, "revision": delivery_digest(result), "provenance": [{"type": kind, "id": identity}],
    }
