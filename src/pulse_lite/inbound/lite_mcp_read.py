"""Board-scoped bindings for the graph and guide variants of pulse_read."""

from __future__ import annotations

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.lineage_query import LineageCommand, LineageUseCase
from core.models.lineage_query import LineageRequest, LineageResponse
from core.repositories import PulseUnitOfWork
from pulse_lite.adapters.lite_operational_resources import read_operational_resource


async def read_lineage(
    *,
    board_id: str,
    target_id: str,
    actor: ActorContext,
    uow: PulseUnitOfWork,
    cursor: str | None = None,
    limit: int = 25,
) -> dict:
    request = LineageRequest(view="lineage", subject_ref=target_id, cursor=cursor, limit=limit)
    command = LineageCommand(
        board_id, request.subject_ref, request.limit, request.cursor, request.max_depth,
    )
    graph = LineageResponse.model_validate(await LineageUseCase().execute(command, actor=actor, uow=uow))
    subject_type, subject_id = graph.subject_ref.split(":", 1)
    return {
        "result": graph.model_dump(mode="json"),
        "revision": graph.projection_freshness.source_checkpoint,
        "provenance": [{"type": subject_type, "id": subject_id}],
    }


async def read_guide(
    *,
    board_id: str,
    target_id: str,
    actor: ActorContext,
    uow: PulseUnitOfWork,
) -> dict:
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    try:
        resource = read_operational_resource(target_id)
    except KeyError:
        raise EntityNotFoundError("resource", target_id) from None
    return {
        "result": resource,
        "revision": resource["version"],
        "provenance": [{"type": "resource", "id": resource["uri"]}],
    }
