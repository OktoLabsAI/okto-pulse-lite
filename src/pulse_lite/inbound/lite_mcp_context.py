"""Project bounded board settings, guideline revisions and design system references."""

from __future__ import annotations

from hashlib import sha256
import json
import re
from typing import Literal

from pydantic import Field

from core.application.scope import ActorScope
from core.application.use_cases.admin_catalog import DesignSystemCommand, GetBoardDesignSystemUseCase
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.guidelines_crud import GetBoardGuidelinesCommand, GetBoardGuidelinesUseCase
from core.domain.guideline_policy import GuidelineBindingProvenance, GuidelineEnforcement, GuidelineScope
from core.models.schemas import BoardSettings
from core.models.spec_coverage_query import Closed
from core.repositories import PulseUnitOfWork
from core.application.board_policy import resolve_board_governance
from core.ports.reviewer_policy import resolve_reviewer_separation_mode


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
    resolved = resolve_board_governance(board.settings)
    reviewer_mode, _ = resolve_reviewer_separation_mode(board)
    return BoardSettings.model_validate({
        **resolved.settings,
        "allow_agent_self_answering": resolved.allow_agent_self_answering,
        "reviewer_separation_mode": reviewer_mode,
    })


async def read_effective_guideline(
    *, board_id: str, guideline_id: str, actor: ActorContext, uow: PulseUnitOfWork,
) -> dict:
    """Resolve only the effective board binding, never an unlinked catalog head."""
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"), PermissionRequirement("guidelines.read"),
        PermissionRequirement("guidelines.revisions.read"), uow=uow, board_id=board_id,
    )
    bound = await GetBoardGuidelinesUseCase().execute(
        GetBoardGuidelinesCommand(board_id), actor=actor, uow=uow,
    )
    for item in bound.items:
        if item["guideline"]["id"] == guideline_id:
            ref = _guideline_ref(item)
            return {
                "result": {**ref.model_dump(mode="json"), "content": item["guideline"]["content"]},
                "revision": ref.content_ref,
                "provenance": [{"type": "board", "id": board_id}, {"type": "guideline", "id": ref.id}],
            }
    raise EntityNotFoundError("guideline", guideline_id)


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


async def effective_design(*, board_id, target_id, actor, uow, binding=None):
    """Return only a verified pin. The catalog does not retain historical payloads."""
    from pulse_lite.inbound.lite_mcp_read import read_design_system

    if binding is None:
        board_design = await GetBoardDesignSystemUseCase().execute(
            DesignSystemCommand(board_id=board_id), actor=actor, uow=uow,
        )
        binding = board_design.data["effective"]
    if not binding or binding["design_system_id"] != target_id:
        raise EntityNotFoundError("design_system", target_id)
    pin = binding["pinned_version"]
    item = {
        "id": target_id, "pinned_version": pin, "catalog_version": binding["catalog_version"],
        "gate_mode": binding["gate_mode"], "mandate": binding["mandate"],
    }
    if binding["exists"] and pin is not None and binding["catalog_version"] == pin:
        design = await read_design_system(board_id=board_id, target_id=target_id, actor=actor, uow=uow, profile="full")
        data = design["result"]
        if data["version"] == pin and data.get("payload") is not None:
            digest = sha256(json.dumps(data["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            return {**item, "state": "available", "title": data["title"],
                    "content_sha256": digest, "payload": data["payload"]}
    return {
        **item, "state": "pinned_version_unavailable", "owner": "board_administrator",
        "instruction": "Pause design-dependent work. Ask the board administrator to restore the pinned "
                       "Design System or approve a new binding. Retry pulse_next. Continue independent work.",
    }


async def with_board_material(guide, *, board_id, actor, uow, known_revision=None):
    """Attach effective material once per public call, outside persisted progress receipts."""
    try:
        return await _attach_board_material(guide, board_id=board_id, actor=actor, uow=uow,
                                            known_revision=known_revision)
    except (PermissionDeniedError, EntityNotFoundError):
        # A valid progress report must survive a change to catalog permissions.
        # Never disclose protected content or offer a start when the rules cannot be read.
        return {**guide, "next_step": {
            "state": "blocked",
            "instruction": "Board material is inaccessible. Pause affected work. Ask the board administrator "
                           "to check the active guideline revisions and Design System read access, then retry pulse_next.",
        }}


async def _attach_board_material(guide, *, board_id, actor, uow, known_revision):
    # next_progress/report_progress have already authorized and loaded this board
    # in this transaction. Reuse its scope rather than repeating the board lookup.
    if actor.board_id != board_id:
        raise EntityNotFoundError("board", board_id)
    bound = await uow.services.guidelines.get_board_guidelines(
        board_id, surface="menu_board", query_scope=ActorScope.from_context(actor).query_scope(
            target_board_id=board_id, allowed_board_ids={board_id}, require_ownership=False,
        ),
    )
    try:
        binding = await uow.services.design_systems.get_board_effective_design_system(board_id)
    except RuntimeError as exc:
        if str(exc) != "design_system_store_not_configured":
            raise
        binding = None
        guide = {**guide, "next_step": {
            **guide["next_step"],
            "instruction": "Design System lookup is unavailable. Defer design-dependent work. "
                           + guide["next_step"]["instruction"],
        }}
    if not bound and not binding:
        return guide
    rules = []
    if bound:
        await require_all(actor, PermissionRequirement("guidelines.read"),
                          PermissionRequirement("guidelines.revisions.read"), uow=uow, board_id=board_id)
        for item in bound:
            rules.append({**_guideline_ref(item).model_dump(mode="json"), "content": item["guideline"]["content"]})
    material = {"board_id": board_id, "guidelines": rules}
    notice = []
    if rules:
        notice.append(f"{len(rules)} board guideline(s)")
    if binding:
        await require_all(actor, PermissionRequirement("design_system.board_link.read"),
                          PermissionRequirement("design_system.entity.read"), uow=uow, board_id=board_id)
        ds = await effective_design(board_id=board_id, target_id=binding["design_system_id"],
                                    actor=actor, uow=uow, binding=binding)
        material["design_system"] = ds
        notice.append(f"Design System v{ds['pinned_version']}")
    # Hash the content digests, without serializing large documents a second time.
    fingerprint = {"board_id": board_id,
                   "guidelines": [{k: v for k, v in rule.items() if k != "content"} for rule in rules],
                   "design_system": {k: v for k, v in material.get("design_system", {}).items() if k != "payload"}}
    revision = sha256(json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    unchanged = revision == known_revision
    if unchanged:
        for rule in rules:
            rule.pop("content")
        if binding:
            ds.pop("payload", None)
    material.update(revision=revision, unchanged=unchanged)
    message = ("Reuse the previously read " if unchanged else "Read board_material and apply ") + " and ".join(notice)
    message += " where applicable before this step. "
    if binding and ds["state"] != "available":
        message = ds["instruction"] + " " + ("Apply the attached guidelines. " if rules else "")
    step = guide["next_step"]
    return {**guide, "board_material": material,
            "next_step": {**step, "instruction": message + step["instruction"]}}
