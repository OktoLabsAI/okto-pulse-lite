import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.ports.application_persistence import ApplicationFilter, PageResult
from pulse_lite.inbound.lite_mcp_list import LiteWorkListFilter, list_board_work


@pytest.mark.asyncio
async def test_task_listing_scopes_card_type_board_and_cursor():
    from jsonschema import Draft202012Validator

    now = datetime.now(timezone.utc)
    actor = ActorContext("agent", "mcp", board_id="one", realm_id="local",
                         permissions=["board.read", "card.entity.read"], actor_kind="agent")
    board = SimpleNamespace(id="one", owner_id="owner", realm_id="local")

    async def list_entities(request):
        assert request.surface == "card_list"
        assert request.scope == (
            ApplicationFilter("board_id", "eq", "one"),
            ApplicationFilter("archived", "is_false", None),
        )
        assert request.filters == (
            ApplicationFilter("status", "eq", "in_progress"),
            ApplicationFilter("card_type", "eq", "normal"),
            ApplicationFilter("spec_id", "eq", "spec-one"),
        )
        record = SimpleNamespace(values={
            "id": f"task-{request.offset + 1}", "board_id": "one", "spec_id": "spec-one",
            "title": "Implement the local change", "status": "in_progress",
            "assignee_id": None, "archived": False, "updated_at": now,
        })
        return PageResult((record,), 2, 8, request.offset, request.limit)

    pages = AsyncMock(side_effect=list_entities)
    uow = SimpleNamespace(
        begin_consistent_read=AsyncMock(),
        boards=SimpleNamespace(get=AsyncMock(return_value=board)),
        services=SimpleNamespace(entity_pages=SimpleNamespace(list=pages)),
    )
    query = {
        "board_id": "one", "entity_type": "task", "actor": actor, "uow": uow,
        "filter": LiteWorkListFilter(status="in_progress", parent_id="spec-one"), "limit": 1,
    }
    contract = Path(__file__).resolve().parents[1] / "contracts/migration/pulse_list.output.schema.json"
    validator = Draft202012Validator(json.loads(contract.read_text(encoding="utf-8")))
    first = await list_board_work(**query)
    validator.validate(first)
    assert [item["id"] for item in first["items"]] == ["task-1"]
    assert first["total_hint"] == 2
    second = await list_board_work(**query, cursor=first["next_cursor"])
    validator.validate(second)
    assert [item["id"] for item in second["items"]] == ["task-2"]
    assert second["next_cursor"] is None
    with pytest.raises(ValueError, match="list_cursor_invalid"):
        await list_board_work(**{**query, "entity_type": "bug"}, cursor=first["next_cursor"])
    with pytest.raises(EntityNotFoundError):
        await list_board_work(**{**query, "board_id": "another-board"})
    assert pages.await_count == 2
