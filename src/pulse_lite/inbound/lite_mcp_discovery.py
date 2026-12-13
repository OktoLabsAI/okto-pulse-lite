"""Author discovery entities using the existing MCP write commands."""

from dataclasses import asdict

from pydantic import ValidationError

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.mcp_ideation_crud import (
    McpCreateIdeationCommand, McpCreateIdeationUseCase, McpUpdateIdeationCommand, McpUpdateIdeationUseCase,
)
from core.application.use_cases.mcp_refinement_crud import (
    McpCreateRefinementCommand, McpCreateRefinementUseCase, McpUpdateRefinementCommand, McpUpdateRefinementUseCase,
)
from core.application.use_cases.mcp_resource_stories import (
    McpCreateStoryCommand, McpCreateStoryUseCase, McpUpdateStoryCommand, McpUpdateStoryUseCase,
)
from core.domain.delivery_inventory import delivery_digest
from core.models.schemas import (
    IdeationCreate, IdeationResponse, IdeationUpdate, RefinementCreate, RefinementResponse, RefinementUpdate,
    StoryCreate, StoryResponse, StoryUpdate,
)
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.ports.lineage_query import LineageRelation
from core.domain.story_permissions import story_update_permissions
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target, transition_revision


_DISCOVERY = {
    "story": (StoryCreate, StoryUpdate, StoryResponse),
    "ideation": (IdeationCreate, IdeationUpdate, IdeationResponse),
    "refinement": (RefinementCreate, RefinementUpdate, RefinementResponse),
}
_CREATES = {
    "story": (McpCreateStoryUseCase, McpCreateStoryCommand),
    "ideation": (McpCreateIdeationUseCase, McpCreateIdeationCommand),
    "refinement": (McpCreateRefinementUseCase, McpCreateRefinementCommand),
}
_UPDATES = {
    "story": (McpUpdateStoryUseCase, McpUpdateStoryCommand),
    "ideation": (McpUpdateIdeationUseCase, McpUpdateIdeationCommand),
    "refinement": (McpUpdateRefinementUseCase, McpUpdateRefinementCommand),
}
_FIELD_PERMISSIONS = {"assignee_id": "assign", "labels": "label"}


def _update_permissions(kind: str, patch: dict, state: str) -> list[PermissionRequirement]:
    if kind == "story":
        flags = story_update_permissions(patch)
    else:
        flags = sorted({f"{kind}.entity.{_FIELD_PERMISSIONS.get(field, 'edit_fields')}" for field in patch})
    return [PermissionRequirement(flag, entity=kind, state=state) for flag in flags]


def _relations(kind: str, entity) -> list[dict]:
    reference = f"{kind}:{entity.id}"
    edges = set()
    if kind in {"story", "ideation"}:
        links = entity.ideation_links if kind == "story" else (
            link for story in entity.stories for link in story.ideation_links if link.ideation_id == entity.id
        )
        for link in links:
            if link.board_id == entity.board_id:
                source, target = f"story:{link.story_id}", f"ideation:{link.ideation_id}"
                edges.add(LineageRelation(source, target, "feeds_ideation", f"{source}:{target}:declared_link"))
    if kind == "ideation":
        for child in entity.refinements:
            source = f"refinement:{child.id}"
            edges.add(LineageRelation(source, reference, "derived_from", f"{source}:ideation_id"))
    if kind == "refinement":
        edges.add(LineageRelation(reference, f"ideation:{entity.ideation_id}", "derived_from", f"{reference}:ideation_id"))
    if kind in {"ideation", "refinement"}:
        for spec in entity.specs:
            source = f"spec:{spec.id}"
            edges.add(LineageRelation(source, reference, "derived_from", f"{source}:{kind}_id"))
    return [asdict(edge) for edge in sorted(edges, key=lambda item: (item.source_ref, item.target_ref, item.relation))]


async def save_discovery(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, kind, patch = arguments["board_id"], arguments["kind"], arguments["patch"]
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_discovery_save",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    if kind == "topic":
        from core.models.schemas import TopicCreate, TopicResponse
        from core.services import TopicOperationError

        await require_all(actor, PermissionRequirement("topic.entity.create"), PermissionRequirement("topic.entity.read"),
                          uow=uow, board_id=board_id)
        if prior := await uow.lite_progress.recall(**key):
            return prior
        try:
            topic = await uow.services.stories.create_topic(
                board_id, actor.actor_id, TopicCreate.model_validate(patch), skip_ownership_check=True,
            )
        except TopicOperationError as exc:
            raise LiteToolError("CONFLICT", "topic_creation_conflict",
                                "List Topics with pulse_list entity_type=topic and reuse the matching ID.") from exc
        if not topic:
            raise EntityNotFoundError("board", board_id)
        result = {"entity": TopicResponse.model_validate(topic).model_dump(mode="json"),
                  "instruction": "Use entity.id as patch.topic_id in pulse_discovery_save kind=story."}
        uow.lite_progress.remember(**key, response=result)
        return result
    identity = arguments.get("entity_id")
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        saved = replay["entity"]
        await _target(board_id, kind, saved["id"], actor, uow, board=board, include_archived=True)
        if identity is None and kind == "refinement":
            await _target(board_id, "ideation", saved["ideation_id"], actor, uow, board=board, include_archived=True)
        return replay

    create_model, update_model, response_model = _DISCOVERY[kind]
    try:
        data = (create_model if identity is None else update_model).model_validate(patch)
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_discovery_fields", "The discovery patch is invalid.") from exc

    if identity is None:
        await require_all(
            actor, PermissionRequirement(f"{kind}.entity.create"), PermissionRequirement(f"{kind}.entity.read"),
            uow=uow, board_id=board_id,
        )
        parent_id = board_id
        if kind == "refinement":
            await _target(board_id, "ideation", data.ideation_id, actor, uow, board=board)
            parent_id = data.ideation_id
        use_case, command_type = _CREATES[kind]
        command = command_type(parent_id, data)
    else:
        target = await _target(board_id, kind, identity, actor, uow, board=board)
        await require_all(actor, *_update_permissions(kind, patch, target.status), uow=uow, board_id=board_id)
        if arguments["expected_revision"] != await transition_revision(target, uow):
            raise LiteMutationConflict("discovery_revision_changed")
        use_case, command_type = _UPDATES[kind]
        command = (command_type(board_id, identity, patch, data) if kind == "story"
                   else command_type(identity, board_id, data))

    try:
        result = await use_case().execute(command, actor=actor, uow=uow, commit_changes=False)
        await uow.prepare_mutation_result()
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("discovery_revision_changed") from exc
    except ValueError as exc:
        if str(exc).startswith("refinement_ideation_not_done:"):
            raise LiteToolError(
                "POLICY_BLOCKED", "refinement_ideation_not_done",
                "Evaluate and complete the source Ideation. Use pulse_next to confirm Done before creating its Refinement.",
            ) from exc
        reason = getattr(exc, "code", "discovery_save_rejected")
        raise LiteToolError("POLICY_BLOCKED", reason, "The native service blocked the discovery change.") from exc
    if getattr(result, "perm_err", None):
        raise PermissionDeniedError("discovery_edit_denied")
    entity = getattr(result, kind)
    if entity is None:
        raise EntityNotFoundError(kind, identity or parent_id)

    target = await _target(board_id, kind, entity.id, actor, uow, board=board)
    projected = response_model.model_validate(target.entity)
    response = {
        "entity": projected.model_dump(mode="json"),
        "revision": await transition_revision(target, uow),
        "relations": _relations(kind, projected),
    }
    if identity is None and kind == "refinement" and result.resource_propagation is not None:
        response["resource_propagation"] = result.resource_propagation
    uow.lite_progress.remember(**key, response=response)
    return response
