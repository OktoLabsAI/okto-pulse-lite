"""Reversible retirement using the native archive and workflow commands."""

from dataclasses import replace

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.boards_crud import (
    ArchiveTreeCommand, ArchiveTreeUseCase, RestoreTreeCommand, RestoreTreeUseCase,
)
from core.domain.delivery_inventory import delivery_digest
from core.domain.spec_dependency import SpecDependencyOperationError
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.application.errors import CardOperationError
from core.domain.story_permissions import story_state
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _Target, _accessible_board, _load_target_entity, _target, transition_revision
from pulse_lite.inbound.lite_mcp_transition import _apply_move, _destination


def _ref(target: _Target) -> dict:
    return {"type": target.kind, "id": target.entity.id}


async def read_lifecycle(
    *, board_id: str, target_type: str, target_id: str, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict:
    await uow.begin_consistent_read()
    target = await _target(board_id, target_type, target_id, actor, uow, include_archived=True)
    ref = _ref(target)
    return {
        "result": {"entity_ref": ref, "status": target.status, "archived": bool(target.entity.archived)},
        "revision": await transition_revision(target, uow),
        "provenance": [ref],
    }


async def _archive(
    target: _Target, *, archived: bool, reason: str | None, actor: ActorContext, uow: CommunityUnitOfWork,
) -> tuple[_Target, list[dict]]:
    kind, identity, board_id = target.native_kind, target.entity.id, target.board.id
    if kind == "card":
        raise LiteToolError("UNSUPPORTED_ACTION", "archive_requires_parent", "Archive or restore this Card through its parent Spec.")
    checkpoint = await uow.lite_progress.archive_checkpoint(board_id=board_id)

    try:
        if kind == "story":
            permission = "story.entity.archive" if archived else "story.entity.restore"
            await require_all(actor, PermissionRequirement(
                permission, entity="story", state=story_state(target.entity.status, archived=bool(target.entity.archived)),
            ), uow=uow, board_id=board_id)
            if not await uow.services.stories.archive_story(
                identity, actor.actor_id, archived=archived, reason=reason, actor_type="agent",
            ):
                raise EntityNotFoundError("story", identity)
        else:
            command, use_case = (ArchiveTreeCommand, ArchiveTreeUseCase) if archived else (RestoreTreeCommand, RestoreTreeUseCase)
            await use_case().execute(
                command(board_id, kind, identity, record_activity=True, reason=reason),
                actor=actor, uow=uow, commit_changes=False,
            )
        await uow.prepare_mutation_result()
    except SpecDependencyOperationError:
        raise
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("transition_revision_changed") from exc
    except CardOperationError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, "A Card gate blocked the archive operation.") from exc
    except ValueError as exc:
        if str(exc) == "archive_tree_scope_conflict":
            raise LiteToolError("STORE_INCOMPATIBLE", "archive_tree_scope_conflict", "The tree contains a link outside its board.") from exc
        raise LiteToolError("POLICY_BLOCKED", "archive_rejected", "The native archive gate blocked this action.") from exc

    updated = replace(target, entity=await _load_target_entity(uow, kind, identity))
    impacts = await uow.lite_progress.archive_impacts(board_id=board_id, after=checkpoint)
    return updated, impacts


async def retire_work(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, ref = arguments["board_id"], arguments["entity_ref"]
    board = await _accessible_board(board_id, actor, uow)
    expected = int(arguments["expected_revision"])
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_retire",
        "request_id": arguments["request_id"],
        "request_digest": delivery_digest({**arguments, "expected_revision": expected}),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay
    target = await _target(board_id, ref["type"], ref["id"], actor, uow, board=board, include_archived=True)
    if await transition_revision(target, uow) != expected:
        raise LiteMutationConflict("transition_revision_changed")

    action = arguments["action"]
    reason = arguments.get("reason")
    archived = bool(target.entity.archived)
    cancellation = action == "cancel" or (action == "retire" and target.native_kind == "card")
    if cancellation and archived:
        raise LiteToolError("UNSUPPORTED_ACTION", "retire_archived_target", "Restore the archived work before cancelling it.")
    if cancellation:
        fields = {"status": _destination(target, "cancel"), "cancellation_reason": reason}
        updated = await _apply_move(target, fields, actor, uow)
        outcome, impacts = "cancelled", [_ref(updated)]
    elif action == "restore" and not archived and target.status == "cancelled":
        updated = await _apply_move(target, {"status": _destination(target, "reopen")}, actor, uow)
        if reason is not None:
            await uow.services.boards._log_activity(
                board_id=board_id, card_id=updated.entity.id if updated.native_kind == "card" else None,
                action="work_restored", actor_type="agent", actor_id=actor.actor_id,
                actor_name=actor.actor_name or actor.actor_id,
                details={"entity_type": updated.kind, "entity_id": updated.entity.id, "reason": reason},
            )
        outcome, impacts = "restored", [_ref(updated)]
    elif action == "restore" and target.native_kind == "card" and not archived:
        raise LiteToolError("UNSUPPORTED_ACTION", "retire_restore_unavailable", "Restore requires archived or cancelled work.")
    else:
        updated, impacts = await _archive(target, archived=action != "restore", reason=reason, actor=actor, uow=uow)
        outcome = "restored" if action == "restore" else "archived"

    result = {
        "lifecycle_result": outcome, "status": updated.status, "archived": bool(updated.entity.archived),
        "revision": await transition_revision(updated, uow), "impacts": impacts,
    }
    uow.lite_progress.remember(**key, response=result)
    return result
