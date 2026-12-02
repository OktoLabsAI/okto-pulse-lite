"""Author native Cards and their prerequisites in a single Lite transaction."""

from pydantic import ValidationError

from core.application.knowledge_propagation_projection import project_knowledge_mutation_response
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.card_crud import (
    AddCardDependencyCommand, AddCardDependencyUseCase,
    RemoveCardDependencyCommand, RemoveCardDependencyUseCase,
)
from core.application.use_cases.card_reference_context import CARD_REFERENCE_CONTEXT_PERMISSIONS
from core.application.use_cases.knowledge_propagation import KnowledgeCreationRaceError
from core.application.use_cases.mcp_card_crud import (
    McpCreateCardCommand, McpCreateCardUseCase, McpUpdateCardCommand, McpUpdateCardUseCase,
)
from core.application.use_cases.missing_link_context import MISSING_LINK_CONTEXT_PERMISSIONS
from core.domain.delivery_inventory import delivery_digest
from core.domain.spec_content_lock import SpecLockedError
from core.models.schemas import CardCreate, CardUpdate, redact_card_validation_projection
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.application.errors import CardOperationError
from core.services.knowledge_propagation import KnowledgePropagationServiceError
from pulse_lite.adapters.sqlalchemy_lite_progress import RELATION_RECEIPT, LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError, card_policy_rejection
from pulse_lite.inbound.lite_mcp_progress import _Target, _accessible_board, _guide, _target
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET, card_spec_link_permissions, read_entity


def _card_operation_error(exc: CardOperationError) -> LiteToolError | LiteMutationConflict:
    if exc.code == "card_dependency_conflict":
        return LiteMutationConflict(exc.code)
    return card_policy_rejection(exc)


async def _replace_dependencies(
    target: _Target, prerequisites: list[str], actor: ActorContext, uow: CommunityUnitOfWork,
) -> None:
    board_id, card_id = target.board.id, target.entity.id
    await require_all(actor, PermissionRequirement(
        "card.entity.manage_dependencies", entity="card", state=target.status,
    ), uow=uow, board_id=board_id)

    for identity in prerequisites:
        await _target(board_id, "card", identity, actor, uow, board=target.board)
    existing = {
        card.id for card in await uow.services.cards.get_dependencies(card_id)
        if card.board_id == board_id
    }
    requested = set(prerequisites)
    for identity in sorted(existing - requested):
        await RemoveCardDependencyUseCase().execute(
            RemoveCardDependencyCommand(card_id, identity), actor=actor, uow=uow, commit_changes=False,
        )
    for identity in sorted(requested - existing):
        await AddCardDependencyUseCase().execute(
            AddCardDependencyCommand(card_id, identity), actor=actor, uow=uow, commit_changes=False,
        )


async def save_card(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, spec_id, kind = (arguments[field] for field in ("board_id", "spec_id", "card_type"))
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_card_save",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        saved_card = replay["card"]
        target = await _target(board_id, kind, saved_card["id"], actor, uow, board=board, include_archived=True)
        spec = target.spec
        if spec is None or spec.id != spec_id:
            spec = (await _target(board_id, "spec", spec_id, actor, uow, board=board, include_archived=True)).entity
        if links := saved_card.get("spec_links"):
            await require_all(actor, *card_spec_link_permissions(links, spec), uow=uow, board_id=board_id)
        permissions = set()
        if (saved_card.get("missing_link_context") or {}).get("status") == "available":
            permissions.update(MISSING_LINK_CONTEXT_PERMISSIONS["card"])
        if (saved_card.get("scenario_reference_context") or {}).get("status") == "available":
            permissions.update(CARD_REFERENCE_CONTEXT_PERMISSIONS)
        if redact_card_validation_projection(saved_card) != saved_card:
            permissions.add("card.validation.read")
        if any(
            item["kind"] == "transition_blocked" and ": Policy Compliance blocks this transition." in item["reason"]
            for item in replay["blockers"]
        ):
            permissions.add("guidelines.assessments.read")
        await require_all(actor, *(PermissionRequirement(flag) for flag in sorted(permissions)), uow=uow, board_id=board_id)
        return replay

    await _target(board_id, "spec", spec_id, actor, uow, board=board)
    card_id = arguments.get("card_id")
    if card_id is None and kind == "test":
        raise LiteToolError("VALIDATION_ERROR", "test_card_creation_retired",
                            "Create the scenario in the Spec using pulse_scenario_save.")
    patch = dict(arguments["patch"])
    prerequisites = patch.pop("depends_on", None)
    knowledge_propagation = None
    if card_id is not None:
        target = await _target(board_id, kind, card_id, actor, uow, board=board)
        if target.entity.spec_id != spec_id:
            raise EntityNotFoundError(kind, card_id)
        if target.revision != arguments["expected_revision"]:
            raise LiteMutationConflict("card_revision_changed")

    try:
        if card_id is None:
            if kind == "bug":
                origin = await _target(board_id, "card", patch["origin_task_id"], actor, uow, board=board)
                if origin.entity.spec_id != spec_id:
                    raise EntityNotFoundError("card", origin.entity.id)
            knowledge = patch.pop("knowledge_propagation", {"selection_state": "omitted"})
            native_key = delivery_digest([board_id, actor.actor_kind, actor.actor_id, arguments["request_id"]])
            data = CardCreate.model_validate({
                **patch, "spec_id": spec_id, "card_type": CARD_TYPE_BY_TARGET[kind],
                "knowledge_propagation": {**knowledge, "idempotency_key": f"lite-card-{native_key}"},
            })
            created = await McpCreateCardUseCase().execute(
                McpCreateCardCommand(board_id, spec_id, data, data.test_scenario_ids or [], {"source": "lite_mcp"}),
                actor=actor, uow=uow, commit_changes=False,
            )
            knowledge_propagation = project_knowledge_mutation_response(created.knowledge_mutation)
            card_id = knowledge_propagation.target_id
        elif patch:
            await McpUpdateCardUseCase().execute(
                McpUpdateCardCommand(card_id, board_id, CardUpdate.model_validate(patch), {"source": "lite_mcp"}),
                actor=actor, uow=uow, commit_changes=False,
            )

        if prerequisites is not None:
            target = await _target(board_id, kind, card_id, actor, uow, board=board)
            await _replace_dependencies(target, prerequisites, actor, uow)
        await uow.prepare_mutation_result()
    except (GuidelinePolicyVersionConflict, KnowledgeCreationRaceError) as exc:
        raise LiteMutationConflict("card_revision_changed") from exc
    except CardOperationError as exc:
        raise _card_operation_error(exc) from exc
    except KnowledgePropagationServiceError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, "Native Knowledge propagation blocked this Card.") from exc
    except SpecLockedError as exc:
        raise LiteToolError("POLICY_BLOCKED", "spec_locked", "The native Spec lock blocked this Card.") from exc
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_card_patch", "The Card patch is invalid.") from exc
    except ValueError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_card_content", "The native Card writer rejected this content.") from exc

    target = await _target(board_id, kind, card_id, actor, uow, board=board)
    card = await read_entity(board_id=board_id, target_type=kind, target_id=card_id, actor=actor, uow=uow, profile="full")
    guide = await _guide(target, actor=actor, uow=uow, limit=None)
    response = {
        "card": card["result"], "revision": target.revision,
        "blockers": [item for item in guide["pending"] if item["blocking"]],
    }
    if knowledge_propagation is not None:
        response["knowledge_propagation"] = knowledge_propagation.model_dump(mode="json")
    uow.lite_progress.remember(**key, response=response)
    return response


async def save_card_dependency(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id, source, target = (arguments[field] for field in ("board_id", "source", "target"))
    board = await _accessible_board(board_id, actor, uow)
    key = {
        "actor": actor, "board_id": board_id, "operation": RELATION_RECEIPT,
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        for reference in (source, target):
            await _target(board_id, reference["type"], reference["id"], actor, uow, board=board, include_archived=True)
        return replay

    await _target(board_id, source["type"], source["id"], actor, uow, board=board)
    dependent = await _target(board_id, target["type"], target["id"], actor, uow, board=board)
    if dependent.revision != arguments["expected_revision"]:
        raise LiteMutationConflict("card_revision_changed")
    relation = {"type": "precedes", "operation": arguments["operation"], "source": source, "target": target}
    try:
        if relation["operation"] == "add":
            added = await AddCardDependencyUseCase().execute(
                AddCardDependencyCommand(target["id"], source["id"]), actor=actor, uow=uow, commit_changes=False,
            )
            relation["id"] = added.dependency_id
        else:
            await RemoveCardDependencyUseCase().execute(
                RemoveCardDependencyCommand(target["id"], source["id"]), actor=actor, uow=uow, commit_changes=False,
            )
        await uow.prepare_mutation_result()
    except GuidelinePolicyVersionConflict as exc:
        raise LiteMutationConflict("card_revision_changed") from exc
    except CardOperationError as exc:
        raise _card_operation_error(exc) from exc
    except SpecLockedError as exc:
        raise LiteToolError("POLICY_BLOCKED", "spec_locked", "The native Spec lock blocked this Card.") from exc

    dependent = await _target(board_id, target["type"], target["id"], actor, uow, board=board)
    response = {"relation": relation, "revision": dependent.revision, "graph_impacts": [source, target]}
    uow.lite_progress.remember(**key, response=response)
    return response
