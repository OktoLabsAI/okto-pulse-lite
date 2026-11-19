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
)
from core.domain.delivery_inventory import delivery_digest
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_cards import save_card_dependency
from pulse_lite.inbound.lite_mcp_corrections import save_correction
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target, transition_revision
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET

_CARD_SCOPES = {*CARD_TYPE_BY_TARGET, "card"}


class UnsupportedRelation(ValueError):
    """This combination of relation and endpoints has no Lite mutation binding."""


async def _link_discovery(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, source, target = arguments["board_id"], arguments["source"], arguments["target"]
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_relation_save",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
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
    if arguments["relation_type"] == "corrects":
        return await save_correction(arguments, actor, uow)
    if arguments["relation_type"] == "feeds_ideation":
        return await _link_discovery(arguments, actor, uow)
    if arguments["relation_type"] == "precedes" and source["type"] in _CARD_SCOPES and target["type"] in _CARD_SCOPES:
        return await save_card_dependency(arguments, actor, uow)
    if arguments["relation_type"] != "precedes" or source["type"] != "spec" or target["type"] != "spec":
        raise UnsupportedRelation("relation_binding_unavailable")

    # The public edge points from prerequisite to dependent. The native
    # command is addressed to the dependent Spec, whose version it advances.
    request_id = sha256(arguments["request_id"].encode("utf-8")).hexdigest()
    scope = {
        "board_id": arguments["board_id"],
        "spec_id": target["id"],
        "target_spec_id": source["id"],
        "expected_spec_version": int(arguments["expected_revision"]),
        "expected_spec_edition": int(arguments["expected_edition"]),
        "idempotency_key": f"lite-relation:{request_id}",
    }
    await uow.begin_write()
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
