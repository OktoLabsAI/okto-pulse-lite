"""Read-only board directory extensions, restricted to the connected actor."""
from pydantic import TypeAdapter
from typing import Any

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.guidelines_crud import ListGuidelinesCommand, ListGuidelinesUseCase
from core.application.use_cases.mcp_profile_activity import McpGetActivityLogCommand, McpGetActivityLogUseCase
from core.services.analytics_contract import decode_activity_cursor
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board


async def list_directory(arguments, actor, uow):
    await uow.begin_consistent_read()
    board_id, kind = arguments["board_id"], arguments["entity_type"]
    await _accessible_board(board_id, actor, uow)
    offset, limit = arguments.get("offset", 0), arguments.get("limit", 25)
    page = {"entity_type": kind}
    if kind == "activity":
        filters = dict(board_id=board_id, action=arguments.get("action", ""), card_id=arguments.get("card_id", ""))
        cursor = decode_activity_cursor(arguments["cursor"], **filters) if "cursor" in arguments else None
        if cursor and not cursor.valid:
            raise LiteToolError("VALIDATION_ERROR", "invalid_activity_cursor", "Restart with the original activity filters.")
        result = await McpGetActivityLogUseCase().execute(
            McpGetActivityLogCommand(**filters, limit=limit, cursor_pair=cursor.position if cursor else None,
                                     effective_offset=0), actor=actor, uow=uow, commit_changes=False,
        )
        return {**page, "items": TypeAdapter(Any).dump_python(result.rows, mode="json"), "next_cursor": result.next_cursor}
    if kind == "mention":
        rows, _ = await uow.services.list_my_mentions(
            board_id=board_id, agent_id=actor.actor_id, agent_name=actor.actor_name,
            include_seen=arguments.get("include_seen", False),
        )
        page["unseen_count"] = sum(not item.get("seen") for item in rows)
        items = TypeAdapter(Any).dump_python(rows[offset:offset + limit], mode="json")
        more = offset + limit < len(rows)
    else:
        await require_all(actor, PermissionRequirement("guidelines.read"),
                          PermissionRequirement("guidelines.revisions.read"), uow=uow, board_id=board_id)
        rows = (await ListGuidelinesUseCase().execute(
            ListGuidelinesCommand(offset=offset, limit=limit + 1), actor=actor, uow=uow,
        )).guidelines
        store = uow.services.guidelines.policy_persistence()
        items = []
        for row in rows[:limit]:
            head = await store.get_head(guideline_id=row.id)
            if head:
                items.append({"id": row.id, "title": row.title, "revision_id": head.revision_id})
        more = len(rows) > limit
    return {**page, "items": items, "next_offset": offset + limit if more else None}
