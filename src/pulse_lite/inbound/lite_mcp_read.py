"""Board-scoped entity, graph and guide reads for pulse_read."""

from __future__ import annotations

from typing import Literal

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.card_crud import GetCardCommand, GetCardUseCase
from core.application.use_cases.ideations_crud import GetIdeationCommand, GetIdeationUseCase
from core.application.use_cases.lineage_query import LineageCommand, LineageUseCase
from core.application.use_cases.refinements_crud import GetRefinementCommand, GetRefinementUseCase
from core.application.use_cases.spec_crud import GetSpecCommand, GetSpecUseCase
from core.models.lineage_query import LineageRequest, LineageResponse
from core.models.schemas import (
    BoardResponse, BoardSummary, CardResponse, CardSummary, IdeationResponse, IdeationSummary,
    RefinementResponse, RefinementSummary, SpecResponse, SpecSummary, StoryResponse, StorySummary,
)
from core.repositories import PulseUnitOfWork
from pulse_lite.adapters.lite_operational_resources import read_operational_resource


CARD_TYPE_BY_TARGET = {"task": "normal", "test": "test", "bug": "bug"}
_DETAIL_USE_CASES = {
    "ideation": (GetIdeationUseCase, GetIdeationCommand),
    "refinement": (GetRefinementUseCase, GetRefinementCommand),
    "spec": (GetSpecUseCase, GetSpecCommand),
    "card": (GetCardUseCase, GetCardCommand),
}
_ENTITY_MODELS = {
    "board": (BoardSummary, BoardResponse),
    "story": (StorySummary, StoryResponse),
    "ideation": (IdeationSummary, IdeationResponse),
    "refinement": (RefinementSummary, RefinementResponse),
    "spec": (SpecSummary, SpecResponse),
    "card": (CardSummary, CardResponse),
}


async def read_entity(
    *,
    board_id: str,
    target_type: str,
    target_id: str | None,
    actor: ActorContext,
    uow: PulseUnitOfWork,
    profile: Literal["summary", "full"] = "summary",
) -> dict:
    entity_type = "card" if target_type in CARD_TYPE_BY_TARGET else target_type
    if target_type == "card" or entity_type not in _ENTITY_MODELS or profile not in {"summary", "full"}:
        raise ValueError("entity_read_profile_unsupported")
    if entity_type == "board":
        if target_id is not None and target_id != board_id:
            raise EntityNotFoundError("board", target_id)
        target_id = board_id
    elif not target_id:
        raise ValueError("entity_read_target_required")

    await uow.begin_consistent_read()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    requirements = [PermissionRequirement("board.read")]
    if entity_type != "board":
        requirements.append(PermissionRequirement(f"{entity_type}.entity.read"))
    await require_all(actor, *requirements, uow=uow, board_id=board_id)

    if entity_type == "board":
        row = board
    elif entity_type == "story":
        row = await uow.services.stories.get_story(target_id)
    else:
        use_case, command = _DETAIL_USE_CASES[entity_type]
        result = await use_case().execute(command(target_id), actor=actor, uow=uow)
        row = getattr(result, entity_type)
    if row is None or (entity_type != "board" and row.board_id != board_id):
        raise EntityNotFoundError(target_type, target_id)
    if entity_type == "card" and row.card_type != CARD_TYPE_BY_TARGET[target_type]:
        raise EntityNotFoundError(target_type, target_id)

    summary_model, full_model = _ENTITY_MODELS[entity_type]
    model = summary_model if profile == "summary" else full_model
    entity = model.model_validate(row)
    if entity_type in {"board", "story"}:
        revision = entity.updated_at.isoformat()
    elif entity_type == "card":
        revision = row.subject_version
    else:
        revision = entity.version
    return {
        "result": entity.model_dump(mode="json"),
        "revision": revision,
        "provenance": [{"type": target_type, "id": target_id}],
    }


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
