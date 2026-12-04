"""Translate a Lite graph edge into its native operational relation."""

from dataclasses import replace
from hashlib import sha256

from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.mcp_ideation_crud import McpLinkStoryToIdeationCommand, McpLinkStoryToIdeationUseCase
from core.application.use_cases.spec_dependencies import (
    AddSpecDependencyCommand,
    AddSpecDependencyUseCase,
    RemoveSpecDependencyCommand,
    RemoveSpecDependencyUseCase,
    spec_dependency_actor_type,
)
from core.domain.delivery_inventory import delivery_digest
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from pulse_lite.adapters.sqlalchemy_lite_progress import CORRECTION_RECEIPT, RELATION_RECEIPT, LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_cards import save_card_dependency
from pulse_lite.inbound.lite_mcp_corrections import save_correction
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target, transition_revision
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET
from pulse_lite.inbound.lite_mcp_task_links import link_task

_CARD_SCOPES = {*CARD_TYPE_BY_TARGET, "card"}


class UnsupportedRelation(ValueError):
    """This combination of relation and endpoints has no Lite mutation binding."""


async def _link_discovery(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, source, target = arguments["board_id"], arguments["source"], arguments["target"]
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": RELATION_RECEIPT,
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        await _target(board_id, "story", source["id"], actor, uow, board=board, include_archived=True)
        await _target(board_id, "ideation", target["id"], actor, uow, board=board, include_archived=True)
        return replay
    story = await _target(board_id, "story", source["id"], actor, uow, board=board)
    await _target(board_id, "ideation", target["id"], actor, uow, board=board)
    if arguments["expected_revision"] != await transition_revision(story, uow):
        raise LiteMutationConflict("discovery_revision_changed")

    try:
        linked = await McpLinkStoryToIdeationUseCase().execute(
            McpLinkStoryToIdeationCommand(board_id, source["id"], target["id"]),
            actor=actor, uow=uow, commit_changes=False,
        )
        await uow.prepare_mutation_result()
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("discovery_revision_changed") from exc
    except ValueError as exc:
        reason = str(exc).partition(":")[0]
        guidance = {
            "story_link_requires_ready": (
                "Use pulse_next on the Story and complete it to Ready, then retry with its current transition_revision."
            ),
            "story_link_requires_editable_ideation": "Choose a Draft Ideation before linking the Ready Story.",
        }
        if reason in guidance:
            raise LiteToolError("POLICY_BLOCKED", reason, guidance[reason]) from exc
        raise LiteToolError("POLICY_BLOCKED", "story_link_rejected", "The native service blocked this Story link.") from exc
    if linked.perm_err:
        raise PermissionDeniedError("story_link_denied")
    if linked.not_found:
        raise EntityNotFoundError("story", source["id"])

    response = {
        "relation": {"id": linked.link.id, "source": source, "target": target,
                     "type": "feeds_ideation", "operation": "add"},
        "revision": await transition_revision(replace(story, entity=linked.story), uow),
        "graph_impacts": [source, target],
    }
    uow.lite_progress.remember(**key, response=response)
    return response


async def save_relation(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    source = arguments["source"]
    target = arguments["target"]
    operation = arguments["operation"]
    relation = arguments["relation_type"]
    receipt_operation = RELATION_RECEIPT
    if relation == "corrects":
        handler = save_correction
        receipt_operation = CORRECTION_RECEIPT
    elif relation == "feeds_ideation":
        handler = _link_discovery
    elif relation == "link_task":
        handler = link_task
    elif relation == "precedes" and source["type"] in _CARD_SCOPES and target["type"] in _CARD_SCOPES:
        handler = save_card_dependency
    elif relation == "precedes" and source["type"] == target["type"] == "spec":
        handler = None
        receipt_operation = None
    else:
        raise UnsupportedRelation("relation_binding_unavailable")

    await uow.begin_write()
    board_id = arguments["board_id"]
    await _accessible_board(board_id, actor, uow)
    request_id = arguments["request_id"]
    native_key = f"lite-relation:{sha256(request_id.encode('utf-8')).hexdigest()}"
    await uow.lite_progress.guard_relation_request(
        actor=actor, board_id=board_id, request_id=request_id, native_key=native_key,
        native_actor_type=spec_dependency_actor_type(actor), receipt_operation=receipt_operation,
        native_action=operation if handler is None else None,
    )
    if handler is not None:
        return await handler(arguments, actor, uow)

    # The public edge points from prerequisite to dependent. The native
    # command is addressed to the dependent Spec, whose version it advances.
    scope = {
        "board_id": board_id,
        "spec_id": target["id"],
        "target_spec_id": source["id"],
        "expected_spec_version": int(arguments["expected_revision"]),
        "expected_spec_edition": int(arguments["expected_edition"]),
        "idempotency_key": native_key,
    }
    if operation == "add":
        result = await AddSpecDependencyUseCase().execute(
            AddSpecDependencyCommand(**scope), actor=actor, uow=uow, commit_changes=False,
        )
    else:
        command = RemoveSpecDependencyCommand(**scope, dependency_id=None, reason=arguments["reason"])
        result = await RemoveSpecDependencyUseCase().execute(command, actor=actor, uow=uow, commit_changes=False)
    return {
        "relation": {
            "id": result.receipt.dependency.id,
            "source": source,
            "target": target,
            "type": "precedes",
            "operation": operation,
        },
        "revision": result.receipt.source_spec.version,
        "graph_impacts": [source, target],
    }
