"""Project bounded board settings, guideline revisions and design system references."""

from __future__ import annotations

from hashlib import sha256
import json
import re
from typing import Literal

from pydantic import Field

from core.application.use_cases.admin_catalog import DesignSystemCommand, GetBoardDesignSystemUseCase
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.guidelines_crud import GetBoardGuidelinesCommand, GetBoardGuidelinesUseCase
from core.domain.guideline_policy import GuidelineBindingProvenance, GuidelineEnforcement, GuidelineScope
from core.models.schemas import BoardSettings
from core.models.spec_coverage_query import Closed
from core.repositories import PulseUnitOfWork
from core.services.board_governance import BoardGovernanceService
from core.services.reviewer_separation import resolve_reviewer_separation_mode


class LiteGuidelineContext(Closed):
    id: str
    revision: int = Field(ge=1)
    scope: GuidelineScope
    source: GuidelineBindingProvenance
    priority: int
    title: str
    content_ref: str
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    binding_revision: int = Field(ge=1)
    enforcement: GuidelineEnforcement
    reason: Literal["active_board_binding"]


class LiteDesignSystemReference(Closed):
    source: Literal["board_link", "default_snapshot"]
    design_system_id: str | None
    version: int | None
    pinned_version: int | None
    catalog_version: int | None
    version_is_current: bool
    title: str | None
    status: str | None
    scope: str | None
    exists: bool
    configured: bool
    resolvable: bool
    mandate: bool
    gate_mode: str


class LiteDesignSystemContext(Closed):
    board_id: str
    effective: LiteDesignSystemReference | None
    configured: bool
    resolvable: bool
    mandate: bool
    gate_mode: str


class LiteBoardContext(Closed):
    board_id: str
    policy: BoardSettings
    effective_guidelines: list[LiteGuidelineContext] = Field(max_length=100)
    design_system: LiteDesignSystemContext
    next_cursor: str | None


def _guideline_ref(item: dict) -> LiteGuidelineContext:
    guideline = item["guideline"]
    return LiteGuidelineContext(
        id=guideline["id"], revision=guideline["version"],
        scope=item["scope"], source=item["source_kind"], priority=item["priority"],
        title=guideline["title"], content_ref=guideline["revision_id"],
        content_sha256=sha256(guideline["content"].encode("utf-8")).hexdigest(),
        revision_digest=guideline["revision_digest"], binding_revision=item["binding_revision"],
        enforcement=item["enforcement"], reason="active_board_binding",
    )


def effective_board_policy(board) -> BoardSettings:
    resolved = BoardGovernanceService.from_settings(board.settings)
    reviewer_mode, _ = resolve_reviewer_separation_mode(board)
    return BoardSettings.model_validate({
        **resolved.settings,
        "allow_agent_self_answering": resolved.allow_agent_self_answering,
        "reviewer_separation_mode": reviewer_mode,
    })


async def read_board_context(
    *,
    board_id: str,
    actor: ActorContext,
    uow: PulseUnitOfWork,
    cursor: str | None = None,
    limit: int = 25,
) -> dict:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("context_limit_invalid")
    await uow.begin_consistent_read()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    policy = effective_board_policy(board)

    design = await GetBoardDesignSystemUseCase().execute(
        DesignSystemCommand(board_id=board_id), actor=actor, uow=uow,
    )
    design_system = LiteDesignSystemContext.model_validate(design.data)
    guideline_result = await GetBoardGuidelinesUseCase().execute(
        GetBoardGuidelinesCommand(board_id), actor=actor, uow=uow,
    )
    guidelines = [_guideline_ref(item) for item in guideline_result.items]
    stable = {
        "board_id": board_id,
        "policy": policy.model_dump(mode="json"),
        "guidelines": [guideline.model_dump(mode="json") for guideline in guidelines],
        "design_system": design_system.model_dump(mode="json"),
    }
    revision = sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    offset = 0
    if cursor is not None:
        matched = re.fullmatch(r"context-v1:([0-9a-f]{64}):([1-9][0-9]{0,5})", cursor)
        if matched is None:
            raise ValueError("context_cursor_invalid")
        if matched[1] != revision:
            raise ValueError("context_cursor_stale")
        offset = int(matched[2])
        if offset >= len(guidelines):
            raise ValueError("context_cursor_invalid")

    current = guidelines[offset : offset + limit]
    end = offset + len(current)
    result = LiteBoardContext(
        board_id=board_id, policy=policy, effective_guidelines=current, design_system=design_system,
        next_cursor=f"context-v1:{revision}:{end}" if end < len(guidelines) else None,
    )
    return {
        "result": result.model_dump(mode="json"),
        "revision": revision,
        "provenance": [
            {"type": "board", "id": board_id},
            *({"type": "guideline", "id": item.id} for item in current),
        ],
    }
