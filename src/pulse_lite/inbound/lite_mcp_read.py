"""Board-scoped entity, graph and guide reads for pulse_read."""

from __future__ import annotations

from hashlib import sha256
import json
from typing import Literal

from core.application.use_cases.allowed_transitions import ListAllowedTransitionsCommand, ListAllowedTransitionsUseCase
from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import ActorContext, CommandValidationError, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.card_crud import GetCardCommand, GetCardUseCase
from core.application.use_cases.ideations_crud import GetIdeationCommand, GetIdeationUseCase
from core.application.use_cases.lineage_query import LineageCommand, LineageUseCase, require_lineage_read
from core.application.use_cases.mcp_admin_validation_analytics import McpGetDesignSystemCommand, McpGetDesignSystemUseCase
from core.application.use_cases.mcp_card_crud import McpGetCardCommand, McpGetCardUseCase
from core.application.use_cases.mcp_ideation_crud import McpGetIdeationHistoryCommand, McpGetIdeationHistoryUseCase
from core.application.use_cases.mcp_refinement_crud import (
    McpGetRefinementHistoryCommand, McpGetRefinementHistoryUseCase,
)
from core.application.use_cases.operational_rest import GetLineageGraphCommand, GetLineageGraphUseCase
from core.application.use_cases.mutation_permissions import entity_state
from core.application.use_cases.refinements_crud import GetRefinementCommand, GetRefinementUseCase
from core.application.use_cases.spec_crud import GetSpecCommand, GetSpecUseCase, ListSpecHistoryCommand, ListSpecHistoryUseCase
from core.domain.delivery_inventory import delivery_digest
from core.domain.execution_contract import SpecExecutionContract
from core.mcp.history_projection import project_history_page
from core.mcp.entity_projection import project_native_board_overview, project_native_card_detail, project_native_spec_detail
from core.models.lineage_query import LineageRequest, LineageResponse
from core.models.schemas import (
    BoardResponse, BoardSummary, CardResponse, CardSummary, IdeationResponse, IdeationSummary,
    RefinementResponse, RefinementSummary, SpecResponse, SpecSummary, StoryResponse, StorySummary,
)
from core.repositories import PulseUnitOfWork
from core.ports.lineage_query import MAX_LINEAGE_BYTES
from core.ports.traceability import TraceabilityReadError
from core.services.design_system import DesignSystemError
from pulse_lite.adapters.lite_operational_resources import read_operational_resource
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError, public_transition_blocker


CARD_TYPE_BY_TARGET = {"task": "normal", "test": "test", "bug": "bug"}
_DETAIL_USE_CASES = {
    "ideation": (GetIdeationUseCase, GetIdeationCommand),
    "refinement": (GetRefinementUseCase, GetRefinementCommand),
    "spec": (GetSpecUseCase, GetSpecCommand),
    "card": (GetCardUseCase, GetCardCommand),
}
_DISCOVERY_HISTORY_USE_CASES = {
    "ideation": (McpGetIdeationHistoryCommand, McpGetIdeationHistoryUseCase),
    "refinement": (McpGetRefinementHistoryCommand, McpGetRefinementHistoryUseCase),
}


class LiteSpecResponse(SpecResponse):
    """Carry the stored execution contract when one exists."""

    execution_contract: SpecExecutionContract | None = None


_ENTITY_MODELS = {
    "board": (BoardSummary, BoardResponse),
    "story": (StorySummary, StoryResponse),
    "ideation": (IdeationSummary, IdeationResponse),
    "refinement": (RefinementSummary, RefinementResponse),
    "spec": (SpecSummary, LiteSpecResponse),
    "card": (CardSummary, CardResponse),
}


_CARD_SPEC_LINK_FIELDS = (
    ("functional_requirement_ids", "functional_requirements", None),
    ("technical_requirement_ids", "technical_requirements", None),
    ("business_rule_ids", "business_rules", "spec.rules.read"),
    ("criterion_ids", "acceptance_criteria", "spec.tests.read"),
    ("test_scenario_ids", "test_scenarios", "spec.tests.read"),
    ("decision_ids", "decisions", None),
    ("api_contract_ids", "api_contracts", "spec.contracts.read"),
    ("integration_requirement_ids", "integration_requirements", "spec.integration_requirements.read"),
    ("observability_requirement_ids", "observability_requirements", "spec.observability_requirements.read"),
)


def card_spec_link_permissions(links: dict, spec) -> tuple[PermissionRequirement, ...]:
    state = entity_state(spec)
    return tuple(
        PermissionRequirement(flag, entity="spec", state=state)
        for flag in sorted({"spec.entity.read", *(
            permission for key, _, permission in _CARD_SPEC_LINK_FIELDS if permission and links.get(key)
        )})
    )


async def read_card_spec_links(card, actor: ActorContext, uow: CommunityUnitOfWork) -> dict | None:
    if not card.spec_id or not decide_authorization(actor, PermissionRequirement(
        "card.entity.read", entity="card", state=entity_state(card),
    )).allowed:
        return None
    spec = await uow.services.specs.get_spec(card.spec_id)
    if spec is None or spec.board_id != card.board_id:
        return None
    state = entity_state(spec)
    if not decide_authorization(
        actor, PermissionRequirement("spec.entity.read", entity="spec", state=state),
    ).allowed:
        return None

    card_revision = await uow.lite_progress.card_revision(board_id=card.board_id, card_id=card.id)
    if card_revision is None:
        return None
    links = {
        "board_id": card.board_id, "spec_id": spec.id, "spec_revision": spec.version,
        "spec_edition": spec.edition, "card_revision": card_revision,
    }
    for key, field, permission in _CARD_SPEC_LINK_FIELDS:
        if permission and not decide_authorization(
            actor, PermissionRequirement(permission, entity="spec", state=state),
        ).allowed:
            continue
        links[key] = list(dict.fromkeys(
            item["id"] for item in getattr(spec, field, None) or ()
            if isinstance(item, dict) and isinstance(item.get("id"), str)
            and card.id in (item.get("linked_task_ids") or ())
        ))
    return links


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
    payload = entity.model_dump(mode="json")
    if entity_type == "card" and profile == "full":
        links = await read_card_spec_links(row, actor, uow)
        if links is not None:
            payload["spec_links"] = links
    return {
        "result": payload,
        "revision": revision,
        "provenance": [{"type": target_type, "id": target_id}],
    }


async def read_board_overview(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id = arguments["board_id"]
    identity = arguments.get("target_id", board_id)
    if identity != board_id:
        raise EntityNotFoundError("board", identity)
    await uow.begin_consistent_read()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)

    include = set(arguments.get("include", ()))
    offset, limit = arguments.get("offset", 0), arguments.get("limit", 25)
    counts, collections = await uow.board_overview.read_collections(board_id, include, offset=offset, limit=limit)
    design = await uow.services.design_systems.get_board_effective_design_system(board_id)
    payload = project_native_board_overview(board, counts, design, collections)
    if include:
        end = offset + limit
        payload["collection_page"] = {
            "offset": offset, "limit": limit,
            "next_offset": end if any(counts[kind] > end for kind in include) else None,
        }
    result = json.loads(json.dumps(payload, default=str))
    return {"result": result, "revision": delivery_digest(result), "provenance": [{"type": "board", "id": board_id}]}


async def read_card_detail(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id, card_id = arguments["board_id"], arguments["target_id"]
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"), PermissionRequirement("card.entity.read"),
        uow=uow, board_id=board_id,
    )
    card = await McpGetCardUseCase().execute(McpGetCardCommand(card_id, board_id), actor=actor, uow=uow)
    result = json.loads(json.dumps(project_native_card_detail(card.card), default=str))
    links = await read_card_spec_links(card.card, actor, uow)
    if links is not None:
        result["spec_links"] = links
    return {"result": result, "revision": delivery_digest(result), "provenance": [{"type": "card", "id": card_id}]}


async def read_spec_detail(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id, spec_id = arguments["board_id"], arguments["target_id"]
    await uow.begin_consistent_read()
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), PermissionRequirement("spec.entity.read"),
                      uow=uow, board_id=board_id)
    spec = (await GetSpecUseCase().execute(GetSpecCommand(spec_id), actor=actor, uow=uow)).spec
    payload = project_native_spec_detail(
        spec, board.settings,
        include_integration=decide_authorization(actor, PermissionRequirement("spec.integration_requirements.read")).allowed,
        include_observability=decide_authorization(actor, PermissionRequirement("spec.observability_requirements.read")).allowed,
    )
    result = json.loads(json.dumps(payload, default=str))
    return {
        "profile": "detail", "result": result, "revision": delivery_digest(result),
        "provenance": [{"type": "spec", "id": spec_id}],
    }


async def read_history(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id, kind, identity = arguments["board_id"], arguments["target_type"], arguments["target_id"]
    limit, offset = arguments.get("limit", 30), arguments.get("offset", 0)
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"), PermissionRequirement(f"{kind}.entity.read"),
        PermissionRequirement(f"{kind}.history_read"), uow=uow, board_id=board_id,
    )
    if kind == "spec":
        command = ListSpecHistoryCommand(identity, limit=limit, offset=offset)
        history = await ListSpecHistoryUseCase().execute(command, actor=actor, uow=uow)
        entries = history.history
    else:
        command_type, use_case = _DISCOVERY_HISTORY_USE_CASES[kind]
        command = command_type(identity, board_id, limit, offset)
        history = await use_case().execute(command, actor=actor, uow=uow)
        entries = history.entries
    payload = project_history_page(
        kind, identity, entries, limit=command.limit, offset=command.offset,
        total=history.total, has_more=history.has_more, next_offset=history.next_offset, truncated=history.truncated,
    )
    result = json.loads(json.dumps(payload, default=str))
    return {"result": result, "revision": delivery_digest(result), "provenance": [{"type": kind, "id": identity}]}


async def read_allowed_transitions(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id = arguments["board_id"]
    await uow.begin_consistent_read()
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    command = ListAllowedTransitionsCommand(
        board_id, arguments["target_type"], entity_id=arguments.get("target_id"),
        current_status=arguments.get("current_status"),
    )
    try:
        preview = await ListAllowedTransitionsUseCase().execute(command, actor=actor, uow=uow)
    except CommandValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_transition_selector", str(exc)) from exc
    model = preview.read_model
    result = model.to_dict()
    for edge in result["allowed_transitions"]:
        if edge["blocked_reason"]:
            edge["blocked_reason"] = public_transition_blocker(edge["blocked_reason"])
    subject = {"type": model.entity_type, "id": model.entity_id} if model.entity_id else {"type": "board", "id": board_id}
    return {"result": result, "revision": delivery_digest(result), "provenance": [subject]}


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


async def read_design_system(
    *, board_id: str, target_id: str, actor: ActorContext, uow: PulseUnitOfWork, profile: str,
) -> dict:
    await uow.begin_consistent_read()
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    try:
        catalog_item = await McpGetDesignSystemUseCase().execute(
            McpGetDesignSystemCommand(board_id, target_id, profile=profile), actor=actor, uow=uow,
        )
    except DesignSystemError as exc:
        if exc.status_code == 404:
            raise EntityNotFoundError("design_system", target_id) from exc
        raise
    result = catalog_item.data
    return {
        "result": result,
        "revision": result["version"],
        "provenance": [{"type": "design_system", "id": result["id"]}],
    }


async def read_dependencies(
    *,
    board_id: str,
    target_id: str,
    actor: ActorContext,
    uow: PulseUnitOfWork,
) -> dict:
    entity_type, entity_id = target_id.split(":", 1)
    await uow.begin_consistent_read()
    await require_lineage_read(board_id, actor=actor, uow=uow)
    result = await GetLineageGraphUseCase().execute(
        GetLineageGraphCommand(board_id, entity_type, entity_id, False, "dependency", "lineage"),
        actor=actor, uow=uow,
    )
    graph = result.data
    encoded = json.dumps(graph, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    if len(encoded) > MAX_LINEAGE_BYTES:
        raise TraceabilityReadError(
            "lineage_dependency_payload_bound",
            "The dependency snapshot exceeds the query resource limit.",
            status_code=409,
        )
    return {
        "result": graph,
        "revision": sha256(encoded).hexdigest(),
        "provenance": [{"type": entity_type, "id": entity_id}],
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
