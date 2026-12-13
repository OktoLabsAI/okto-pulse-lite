"""Read and write native Q&A and Card discussion through Lite MCP."""

from hashlib import sha256
import re

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.mcp_collaboration import (
    McpDeleteCommentCommand, McpDeleteCommentUseCase, McpUpdateCommentCommand, McpUpdateCommentUseCase,
)
from core.application.use_cases.mcp_mockups_copy_lists import QA_STATUS_ANSWERED
from core.application.use_cases.mutation_permissions import entity_state
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.models.schemas import (
    CommentCreate, CommentResponse, IdeationQAAnswer, IdeationQACreate, IdeationQAResponse,
    QAAnswer, QACreate, QAResponse, RefinementQAAnswer, RefinementQACreate, RefinementQAResponse,
    SpecQAAnswer, SpecQACreate, SpecQAResponse,
)
from core.ports.application_persistence import PAGE_OFFSET_MAX
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.application.errors import QASelectionError, QASelfAnsweringNotAllowedError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET


_QUESTION_MODELS = {
    "card": (QACreate, QAAnswer, QAResponse),
    "ideation": (IdeationQACreate, IdeationQAAnswer, IdeationQAResponse),
    "refinement": (RefinementQACreate, RefinementQAAnswer, RefinementQAResponse),
    "spec": (SpecQACreate, SpecQAAnswer, SpecQAResponse),
}
_THREAD_CURSOR = re.compile(r"thread-v1:([1-9][0-9]{0,15}):([1-9][0-9]{0,8})(?::([a-f0-9]{64}))?")


async def _parent_state(
    uow: CommunityUnitOfWork, actor: ActorContext, board_id: str, scope: dict, *, write: bool,
) -> tuple[str, str | None]:
    scope_type, identity = scope["type"], scope["id"]
    kind = "card" if scope_type in CARD_TYPE_BY_TARGET else scope_type
    parent = await uow.lite_progress.thread_parent(board_id=board_id, kind=kind, identity=identity)
    if (
        parent is None or write and parent.archived
        or scope_type in CARD_TYPE_BY_TARGET and parent.card_type != CARD_TYPE_BY_TARGET[scope_type]
    ):
        raise EntityNotFoundError(scope_type, identity)
    state = "archived" if parent.archived else entity_state(parent)
    await require_all(actor, PermissionRequirement(f"{kind}.entity.read", entity=kind, state=state),
                      uow=uow, board_id=board_id)
    return kind, state


async def _require_thread_read(
    uow: CommunityUnitOfWork, actor: ActorContext, board_id: str, kind: str, state: str | None, *, discussion: bool,
) -> None:
    permission = "card.comments.read" if discussion else f"{kind}.qa.read"
    await require_all(actor, PermissionRequirement(permission, entity=kind, state=state),
                      uow=uow, board_id=board_id)


async def _thread_snapshot(
    uow: CommunityUnitOfWork, board_id: str, kind: str, identity: str, *,
    discussion: bool, offset: int = 0, limit: int = 0, focus: str | None = None,
    asked_by: str | None = None, answered: bool | None = None,
) -> tuple[int, list[dict], int, dict | None]:
    model = CommentResponse if discussion else _QUESTION_MODELS[kind][2]
    digest = sha256(bytes.fromhex(delivery_digest([board_id, kind, identity, discussion])))
    items, count, focused = [], 0, None
    async for row in uow.lite_progress.thread_records(kind=kind, identity=identity, discussion=discussion):
        data = model.model_validate(row).model_dump(mode="json")
        digest.update(bytes.fromhex(delivery_digest(data)))
        if asked_by is not None and data.get("asked_by") != asked_by:
            continue
        if answered is not None and (data.get("answered_at") is not None) != answered:
            continue
        if offset <= count < offset + limit:
            items.append(data)
        if row.id == focus:
            focused = data
        count += 1
    return int(digest.hexdigest()[:13], 16) + 1, items, count, focused


async def read_thread(
    *, board_id: str, target_type: str, target_id: str, profile: str, actor: ActorContext,
    uow: CommunityUnitOfWork, cursor: str | None, limit: int, qa_filter: dict | None = None,
) -> dict:
    await uow.begin_consistent_read()
    await _accessible_board(board_id, actor, uow)
    scope = {"type": target_type, "id": target_id}
    kind, state = await _parent_state(uow, actor, board_id, scope, write=False)
    discussion = profile == "discussion"
    await _require_thread_read(uow, actor, board_id, kind, state, discussion=discussion)

    asked_by = (qa_filter or {}).get("asked_by")
    status = (qa_filter or {}).get("status")
    answered = None if status is None else status == QA_STATUS_ANSWERED
    filter_digest = None if not qa_filter else delivery_digest([asked_by, answered])
    offset = 0
    if cursor is not None:
        match = _THREAD_CURSOR.fullmatch(cursor)
        if match is None or int(match[2]) > PAGE_OFFSET_MAX or match[3] != filter_digest:
            raise LiteToolError("VALIDATION_ERROR", "invalid_thread_cursor", "Read the first thread page again.")
        offset = int(match[2])
    revision, items, count, _ = await _thread_snapshot(
        uow, board_id, kind, target_id, discussion=discussion, offset=offset, limit=limit,
        asked_by=asked_by, answered=answered,
    )
    if cursor is not None and int(match[1]) != revision:
        raise LiteMutationConflict("thread_revision_changed")
    next_offset = offset + len(items)
    next_cursor = (
        f"thread-v1:{revision}:{next_offset}"
        if next_offset < count and next_offset <= PAGE_OFFSET_MAX else None
    )
    if next_cursor and filter_digest:
        next_cursor = f"{next_cursor}:{filter_digest}"
    return {
        "result": {"thread": profile, "items": items, "total_hint": count, "next_cursor": next_cursor},
        "revision": revision,
        "provenance": [scope],
    }


async def read_choice_comment(
    *, board_id: str, target_id: str, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict:
    await uow.begin_consistent_read()
    await _accessible_board(board_id, actor, uow)
    comment = await uow.services.comments.get_comment(target_id)
    if comment is None or comment.comment_type == "text":
        raise EntityNotFoundError("choice_comment", target_id)
    scope = {"type": "card", "id": comment.card_id}
    kind, state = await _parent_state(uow, actor, board_id, scope, write=False)
    await _require_thread_read(uow, actor, board_id, kind, state, discussion=True)
    revision, _, _, message = await _thread_snapshot(
        uow, board_id, "card", comment.card_id, discussion=True, focus=target_id,
    )
    if message is None:
        raise EntityNotFoundError("choice_comment", target_id)
    return {
        "profile": "choice_responses",
        "result": {"message": message, "response_count": len(message["responses"] or [])},
        "revision": revision,
        "provenance": [scope],
    }


async def _write_message(
    arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, kind: str, *, discussion: bool,
):
    identity = arguments["scope_ref"]["id"]
    message_type, body = arguments["message_type"], arguments.get("body")
    selected = arguments.get("selected")
    mode = arguments.get("choice_mode", "choice")
    choices = arguments.get("choices")
    free_text = arguments.get("allow_free_text", False)
    if choices and len({option["id"] for option in choices}) != len(choices):
        raise LiteToolError("VALIDATION_ERROR", "duplicate_choice_id", "Each option needs a distinct ID.")

    if discussion:
        service = uow.services.comments
        if message_type != "answer":
            data = CommentCreate(content=body, comment_type=mode if choices else "text",
                                 choices=choices, allow_free_text=free_text)
            return await service.create_comment(identity, actor.actor_id, data)
        reply = await service.get_comment(arguments["reply_to"])
        if reply is None or reply.card_id != identity or reply.comment_type == "text":
            raise EntityNotFoundError("choice_comment", arguments["reply_to"])
        return await service.respond_to_choice(reply.id, actor.actor_id, actor.actor_name or actor.actor_id,
                                               selected or [], free_text=body)

    service = uow.services.qa if kind == "card" else getattr(uow.services, f"{kind}_qa")
    create_model, answer_model, _ = _QUESTION_MODELS[kind]
    if message_type != "answer":
        data = (create_model(question=body) if kind == "card" else create_model(
            question=body, question_type=mode if choices else "text", choices=choices, allow_free_text=free_text,
        ))
        return await service.create_question(identity, actor.actor_id, data)
    reply = await service.get_question(arguments["reply_to"])
    if reply is None or getattr(reply, f"{kind}_id") != identity:
        raise EntityNotFoundError("question", arguments["reply_to"])
    if selected and getattr(reply, "question_type", "text") == "text":
        raise LiteToolError("VALIDATION_ERROR", "text_question_selection", "Provide a text answer to this question.")
    data = answer_model(answer=body) if kind == "card" else answer_model(answer=body, selected=selected)
    return await service.answer_question(reply.id, actor.actor_id, data, actor_type="agent", surface="mcp")


async def post_message(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    if "mark_mentions_seen" in arguments:
        board_id = arguments["board_id"]
        await _accessible_board(board_id, actor, uow)
        key = dict(actor=actor, board_id=board_id, operation="pulse_message_post.seen",
                   request_id=arguments["request_id"], request_digest=delivery_digest(arguments))
        if replay := await uow.lite_progress.recall(**key):
            return replay
        marked, total = await uow.services.mark_mentions_seen(
            board_id=board_id, agent_id=actor.actor_id, agent_name=actor.actor_name,
            item_ids=arguments["mark_mentions_seen"],
        )
        response = {"marked_count": marked, "total_requested": total}
        uow.lite_progress.remember(**key, response=response)
        return response
    board_id, scope = arguments["board_id"], arguments["scope_ref"]
    await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_message_post",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    kind, state = await _parent_state(uow, actor, board_id, scope, write=replay is None)
    message_type = arguments["message_type"]
    discussion = kind == "card" and (
        message_type in {"comment", "choice", "comment_edit", "comment_delete"}
        or arguments.get("reply_kind") == "choice_comment"
    )
    if replay is not None:
        await _require_thread_read(uow, actor, board_id, kind, state, discussion=discussion)
        return replay

    if message_type in {"comment_edit", "comment_delete"}:
        response = await _mutate_comment(arguments, actor, uow, state=state)
        uow.lite_progress.remember(**key, response=response)
        return response
    if discussion:
        operation = {"comment": "create", "choice": "create_choice", "answer": "respond_choice"}[message_type]
        permission = f"card.comments.{operation}"
        action = {"comment": "comment_added", "choice": "choice_comment_added", "answer": "choice_comment_answered"}[message_type]
    else:
        operation = {"question": "ask", "choice": "ask_choice", "answer": "answer"}[message_type]
        permission = f"{kind}.qa.{operation}"
        action = {"question": "question_added", "choice": "choice_question_added", "answer": "question_answered"}[message_type]
        if kind != "card":
            action = f"{kind}_{action}"
    await require_all(actor, PermissionRequirement(permission, entity=kind, state=state),
                      uow=uow, board_id=board_id)
    if message_type == "answer":
        revision, _, _, _ = await _thread_snapshot(
            uow, board_id, kind, scope["id"], discussion=discussion,
        )
        if revision != arguments["expected_revision"]:
            raise LiteMutationConflict("thread_revision_changed")

    try:
        row = await _write_message(arguments, actor, uow, kind, discussion=discussion)
        if row is None:
            raise EntityNotFoundError("message", arguments.get("reply_to", scope["id"]))
        details = {f"{kind}_id": scope["id"], "comment_id" if discussion else "qa_id": row.id}
        text_field = {"comment": "content", "question": "question", "choice": "question", "answer": "answer"}[message_type]
        details[text_field] = arguments.get("body", "")[:100]
        if message_type == "choice":
            details["option_count"] = len(arguments["choices"])
            if discussion:
                details["type"] = row.comment_type
        if message_type == "answer" and "selected" in arguments:
            details["selected"] = arguments["selected"]
        await uow.services.boards._log_activity(
            board_id=board_id, card_id=scope["id"] if kind == "card" else None, action=action,
            actor_type="agent", actor_id=actor.actor_id, actor_name=actor.actor_name or actor.actor_id,
            details=details,
        )
        await uow.prepare_mutation_result()
    except QASelectionError as exc:
        raise LiteToolError("VALIDATION_ERROR", exc.code, str(exc)) from exc
    except SubjectEditRequiresDraftError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, "Revise the parent to Draft before editing its Q&A.") from exc
    except QASelfAnsweringNotAllowedError as exc:
        await uow.commit()
        raise LiteToolError("POLICY_BLOCKED", exc.reason, str(exc)) from exc
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("thread_revision_changed") from exc

    revision, _, _, message = await _thread_snapshot(
        uow, board_id, kind, scope["id"], discussion=discussion, focus=row.id,
    )
    if message is None:
        raise RuntimeError("thread_mutation_missing")
    response = {"message": message, "thread_revision": revision}
    uow.lite_progress.remember(**key, response=response)
    return response


async def _mutate_comment(
    arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, *, state: str | None,
) -> dict:
    board_id = arguments["board_id"]
    card_id = arguments["scope_ref"]["id"]
    comment_id = arguments["comment_id"]
    await _require_thread_read(uow, actor, board_id, "card", state, discussion=True)
    revision, _, _, comment = await _thread_snapshot(uow, board_id, "card", card_id, discussion=True, focus=comment_id)
    if comment is None or comment["author_id"] != actor.actor_id:
        raise EntityNotFoundError("comment", comment_id)
    if revision != arguments["expected_revision"]:
        raise LiteMutationConflict("thread_revision_changed")

    deleting = arguments["message_type"] == "comment_delete"
    if deleting:
        result = await McpDeleteCommentUseCase().execute(
            McpDeleteCommentCommand(board_id, comment_id), actor=actor, uow=uow, commit_changes=False,
        )
    else:
        result = await McpUpdateCommentUseCase().execute(
            McpUpdateCommentCommand(board_id, comment_id, arguments["body"]), actor=actor, uow=uow, commit_changes=False,
        )
    if not result.payload.get("success"):
        raise EntityNotFoundError("comment", comment_id)
    await uow.prepare_mutation_result()
    revision, _, _, message = await _thread_snapshot(uow, board_id, "card", card_id, discussion=True, focus=comment_id)
    if deleting:
        return {"deleted_comment_id": comment_id, "thread_revision": revision}
    if message is None:
        raise RuntimeError("thread_mutation_missing")
    return {"message": message, "thread_revision": revision}
