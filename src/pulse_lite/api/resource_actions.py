"""REST destinations for native mockup annotations and Spec context copies."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict

from core.application.artifact_propagation import ArtifactResourceSelectionError
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.mcp_mockups_copy_lists import (
    McpAnnotateMockupUseCase,
    McpCopyMockupsToCardCommand,
    McpCopyMockupsToCardUseCase,
    McpCopyQaToCardCommand,
    McpCopyQaToCardUseCase,
    McpScreenMockupCommand,
)
from core.domain.spec_content_lock import SpecLockedError
from core.models.schemas import MockupAnnotation
from core.repositories import PulseUnitOfWork
from core.services import CARD_RESOURCE_READ_ONLY_MESSAGE
from core.services.card_errors import CardOperationError
from core.services.effective_resource_propagation import ResourceLineageResolutionError
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.inbound.rest_adapter import RESTAdapterContract

router = APIRouter()


class AnnotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class AnnotationResponse(BaseModel):
    success: Literal[True]
    annotation: MockupAnnotation


class CopySpecMockupsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    screen_ids: list[str] | None = None


class CopySpecMockupsResponse(BaseModel):
    success: Literal[True]
    copied: int
    total_on_card: int | None = None
    fallback: bool | None = None
    reason: Literal["not_applicable", "no_resource_required"] | None = None
    resource_type: Literal["mockup"] | None = None


class CopyAnsweredSpecQaResponse(BaseModel):
    success: Literal[True]
    copied: int
    reason: Literal["no_answered_qa"] | None = None


async def _resource_board_writer(
    board_id: str,
    user_id: str = Depends(require_user),
    uow: PulseUnitOfWork = Depends(get_unit_of_work),
) -> ActorContext:
    actor = RESTAdapterContract.actor(user_id, board_id=board_id)
    board = await load_accessible_board(
        uow, board_id, actor, allowed_share_permissions={"editor", "admin"},
    )
    if board is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Board not found")
    return actor


def _resource_write_error(exc: Exception) -> HTTPException:
    if isinstance(exc, SpecLockedError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "spec_locked", "message": str(exc)},
        )
    if isinstance(exc, CardOperationError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_dict())
    if isinstance(exc, EntityNotFoundError):
        return RESTAdapterContract.http_error(exc, not_found_detail=f"{exc.entity_type.title()} not found")
    return RESTAdapterContract.http_error(exc)


@router.post(
    "/boards/{board_id}/{entity_type}/{entity_id}/screen-mockups/{screen_id}/annotations",
    status_code=status.HTTP_201_CREATED,
    response_model=AnnotationResponse,
)
async def append_screen_mockup_annotation(
    board_id: str,
    entity_type: Literal["spec", "ideation", "refinement", "card", "story"],
    entity_id: str,
    screen_id: str,
    payload: AnnotationRequest,
    actor: ActorContext = Depends(_resource_board_writer),
    uow: PulseUnitOfWork = Depends(get_unit_of_work),
):
    """Append an authored note to a source screen in the selected Board."""
    if entity_type == "card":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "card_resource_read_only", "message": CARD_RESOURCE_READ_ONLY_MESSAGE},
        )
    try:
        result = await McpAnnotateMockupUseCase().execute(
            McpScreenMockupCommand(board_id, entity_id, entity_type, screen_id=screen_id, text=payload.text),
            actor=actor,
            uow=uow,
        )
    except (EntityNotFoundError, PermissionDeniedError, SpecLockedError, ValueError) as exc:
        raise _resource_write_error(exc) from exc
    return result.payload


@router.post(
    "/boards/{board_id}/specs/{spec_id}/cards/{card_id}/copy-mockups",
    response_model=CopySpecMockupsResponse,
    response_model_exclude_unset=True,
)
async def copy_spec_mockups_to_card(
    board_id: str,
    spec_id: str,
    card_id: str,
    payload: CopySpecMockupsRequest | None = None,
    actor: ActorContext = Depends(_resource_board_writer),
    uow: PulseUnitOfWork = Depends(get_unit_of_work),
):
    """Copy direct and inherited mockups as governed Card snapshots."""
    selection = payload.screen_ids if payload else None
    selected = [item.strip() for item in selection if item.strip()] if selection else None
    try:
        result = await McpCopyMockupsToCardUseCase().execute(
            McpCopyMockupsToCardCommand(board_id, spec_id, card_id, selected),
            actor=actor,
            uow=uow,
        )
    except ArtifactResourceSelectionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.to_error_dict()) from exc
    except ResourceLineageResolutionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_error_dict()) from exc
    except (EntityNotFoundError, PermissionDeniedError, SpecLockedError, ValueError) as exc:
        raise _resource_write_error(exc) from exc
    response = result.to_payload()
    if "error" in response:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=response)
    return response


@router.post(
    "/boards/{board_id}/specs/{spec_id}/cards/{card_id}/copy-answered-qa",
    response_model=CopyAnsweredSpecQaResponse,
    response_model_exclude_unset=True,
)
async def copy_answered_spec_qa_to_card(
    board_id: str,
    spec_id: str,
    card_id: str,
    actor: ActorContext = Depends(_resource_board_writer),
    uow: PulseUnitOfWork = Depends(get_unit_of_work),
):
    """Copy answered Spec Q&A into one traceable Card comment."""
    try:
        result = await McpCopyQaToCardUseCase().execute(
            McpCopyQaToCardCommand(board_id, spec_id, card_id), actor=actor, uow=uow,
        )
    except (EntityNotFoundError, PermissionDeniedError, ValueError) as exc:
        raise _resource_write_error(exc) from exc
    return result.payload
