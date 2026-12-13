"""Native project administration through the Lite mutation boundary."""

from uuid import UUID, uuid5

from pydantic import TypeAdapter, ValidationError

from core.application.use_cases.admin_catalog import (
    DesignSystemCommand, LinkBoardDesignSystemUseCase, UnlinkBoardDesignSystemUseCase,
)
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.boards_crud import UpdateBoardCommand, UpdateBoardUseCase
from core.application.use_cases.create_board import CreateBoardCommand, CreateBoardUseCase
from core.application.use_cases.guidelines_crud import UnlinkBoardGuidelineCommand, UnlinkBoardGuidelineUseCase
from core.application.use_cases.policy_governance import (
    AdoptGuidelineRevisionCommand, AdoptGuidelineRevisionUseCase,
    PreviewGuidelineImpactCommand, PreviewGuidelineImpactUseCase,
)
from core.domain.checklist import ChecklistContractError
from core.domain.delivery_inventory import delivery_digest
from core.domain.guideline_policy import GuidelineEnforcement
from core.inbound.guideline_policy_error import project_guideline_policy_error
from core.models import BoardCreate, BoardSummary, BoardUpdate
from core.models.schemas import BoardSettings
from core.ports.guideline_policy import GuidelinePolicyPersistenceError
from core.application.board_policy import normalize_board_settings
from core.services.default_board_configuration import DefaultBoardConfigurationError
from core.services.design_system import DesignSystemError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_access import resolve_granted_board
from pulse_lite.inbound.lite_mcp_context import effective_board_policy
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board


_PROJECT_ID_NAMESPACE = UUID("123bbc3e-a5ba-4a6f-9901-69d6d9044941")
_PROJECT_ERROR_CODES = {
    403: "POLICY_BLOCKED", 404: "NOT_FOUND", 409: "CONFLICT",
    422: "VALIDATION_ERROR", 400: "VALIDATION_ERROR", 503: "POLICY_BLOCKED",
}
_SETTINGS_ADAPTERS = {
    name: TypeAdapter(field.rebuild_annotation()) for name, field in BoardSettings.model_fields.items()
}


def _merge_nested(current: dict, patch: dict) -> dict:
    result = dict(current)
    for name, value in patch.items():
        previous = current.get(name)
        result[name] = _merge_nested(previous, value) if isinstance(previous, dict) and isinstance(value, dict) else value
    return result


def _board_fields(patch: dict, board) -> dict:
    values = {key: patch[key] for key in ("name", "description") if key in patch}
    if "gate_policy" not in patch:
        return values
    policy = patch["gate_policy"]
    if board is not None:
        current = normalize_board_settings(board.settings)
        policy = {key: _merge_nested(current[key], value) if isinstance(current.get(key), dict) and isinstance(value, dict)
                  else value for key, value in policy.items()}
    # Validate each authored field and leave whole-policy validation to the
    # Core merge, where the active template or live board settings are known.
    settings = {key: _SETTINGS_ADAPTERS[key].validate_python(value) for key, value in policy.items()}
    return {**values, "settings": BoardSettings.model_construct(**settings)}


async def _project_snapshot(board, uow: CommunityUnitOfWork) -> tuple[dict, dict, str]:
    policy = effective_board_policy(board)
    summary = BoardSummary.model_validate(board)
    design = await uow.services.design_systems.get_board_effective_design_system(board.id)
    bindings = await uow.services.guidelines.policy_persistence().list_bindings(board_id=board.id)
    refs = {
        "design_system": [design[key] for key in ("source", "design_system_id", "pinned_version", "catalog_version", "status", "exists")]
        if design else None,
        "guidelines": sorted((binding.guideline_id, binding.binding_revision, binding.revision_digest) for binding in bindings),
    }
    result = {
        "board": summary.model_dump(mode="json", exclude={"settings"}),
        "effective_policy": policy.model_dump(mode="json"),
    }
    revision = delivery_digest({
        "project": result, "persisted_settings": board.settings, "refs": refs,
        "default_config_snapshot": board.default_config_snapshot,
        "edit_head": await uow.lite_progress.project_edit_head(board_id=board.id),
    })
    return result, refs, revision


async def read_project(*, board_id: str, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_consistent_read()
    board = await _accessible_board(board_id, actor, uow)
    result, _, revision = await _project_snapshot(board, uow)
    return {"result": result, "revision": revision, "provenance": [{"type": "board", "id": board_id}]}


async def _preview_guideline(board_id, change, request_id, actor, uow):
    digest = delivery_digest([actor.actor_id, board_id, request_id, change["guideline_id"]])
    try:
        return await PreviewGuidelineImpactUseCase().execute(
            PreviewGuidelineImpactCommand(
                board_id=board_id, guideline_id=change["guideline_id"], to_revision_id=change["revision_id"],
                proposed_priority=change["priority"], proposed_enforcement=GuidelineEnforcement(change["enforcement"]),
                proposed_minimum_confidence=change["minimum_confidence"], proposed_metric_threshold_overrides=None,
                idempotency_key=f"lite_project_preview:{digest}",
            ), actor=actor, uow=uow, commit_changes=False,
        )
    except (GuidelinePolicyPersistenceError, ValueError) as exc:
        error = project_guideline_policy_error(exc)
        raise _project_error(
            error["http_status"], error["details"].get("reason_code", error["code"]),
            error["message"], retryable=error["retryable"],
        ) from exc


async def _edit_guidelines(board_id: str, changes: list[dict], key: str, actor: ActorContext, uow: CommunityUnitOfWork) -> None:
    if len({change["guideline_id"] for change in changes}) != len(changes):
        raise LiteToolError("VALIDATION_ERROR", "duplicate_guideline", "Include each guideline once per request.")
    for change in changes:
        guideline_id, action = change["guideline_id"], change["action"]
        if action == "unlink":
            await UnlinkBoardGuidelineUseCase().execute(
                UnlinkBoardGuidelineCommand(board_id, guideline_id), actor=actor, uow=uow, commit_changes=False,
            )
            continue

        mutation_key = delivery_digest([actor.actor_id, board_id, key, guideline_id])
        if action == "bind":
            # New boards have no user-authored artifacts. Seal the preview for
            # the explicitly selected revision in the same transaction.
            preview = await _preview_guideline(board_id, change, key, actor, uow)
            receipt_id, digest = preview.receipt.impact_receipt_id, preview.receipt.impact_digest
        else:
            receipt_id, digest = change["impact_receipt_id"], change["impact_digest"]
        await AdoptGuidelineRevisionUseCase().execute(
            AdoptGuidelineRevisionCommand(
                board_id, guideline_id, receipt_id, digest, f"lite_project_adopt:{mutation_key}",
                preserve_metric_overrides=True,
            ), actor=actor, uow=uow, commit_changes=False,
        )


def _project_error(status: int, reason: str, message: str, *, retryable: bool = False) -> LiteToolError:
    code = _PROJECT_ERROR_CODES.get(status)
    if code is None:
        code = "STORE_INCOMPATIBLE"
    return LiteToolError(code, reason, message, retryable=retryable)


async def save_project(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    if "runner_request" in arguments:
        return await _request_runner(arguments, actor, uow)
    agent = await uow.services.agents.get_agent(actor.actor_id)
    if agent is None or not agent.is_active or actor.actor_kind != "agent":
        raise EntityNotFoundError("agent", actor.actor_id)
    request_id, patch = arguments["request_id"], arguments.get("patch", {})
    board_id = arguments.get("board_id")
    create = board_id is None
    if create:
        await require_all(actor, PermissionRequirement("board.admin.create"), uow=uow)
        board_id = str(uuid5(_PROJECT_ID_NAMESPACE, delivery_digest([actor.realm_id, actor.actor_id, request_id])))
        board = await uow.boards.get(board_id)
        scoped = await resolve_granted_board(uow, actor, board_id) if board is not None else None
        if board is not None and scoped is None:
            raise EntityNotFoundError("board", board_id)
    else:
        scoped = await resolve_granted_board(uow, actor, board_id)
        if scoped is None:
            raise EntityNotFoundError("board", board_id)
        board = await _accessible_board(board_id, scoped, uow)
        await require_all(scoped, PermissionRequirement("board.admin.edit"), uow=uow, board_id=board_id)
    if board is not None and board.owner_id not in {agent.created_by, actor.actor_id}:
        raise EntityNotFoundError("board", board_id)
    receipt_key = {
        "actor": actor, "board_id": board_id,
        "operation": "pulse_project_save.create" if create else "pulse_project_save.update",
        "request_id": request_id, "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**receipt_key)
    if replay is not None:
        await _accessible_board(board_id, scoped, uow)
        return replay
    if create and board is not None:
        raise LiteMutationConflict("project_identity_occupied")
    if not create:
        previous, previous_refs, revision = await _project_snapshot(board, uow)
        if revision != arguments["expected_revision"]:
            raise LiteMutationConflict("project_revision_changed")
        previous_settings = normalize_board_settings(board.settings)

    try:
        if change := arguments.get("guideline_preview"):
            preview = await _preview_guideline(board_id, change, request_id, scoped, uow)
            receipt = preview.receipt
            response = {
                "revision": revision,
                "impact": {
                    "guideline_id": receipt.guideline_id, "revision_id": receipt.to_revision_id,
                    "enforcement": receipt.proposed_enforcement.value, "priority": receipt.proposed_priority,
                    "minimum_confidence": receipt.proposed_minimum_confidence,
                    "affected_entity_types": [kind.value for kind in receipt.affected_entity_types],
                    "item_count": len(receipt.items),
                    "items": [{"kind": item.item_kind.value, "type": item.entity_type, "id": item.entity_id,
                               "revision": item.entity_version} for item in receipt.items],
                },
                "adoption": {"action": "adopt", "guideline_id": receipt.guideline_id,
                             "impact_receipt_id": receipt.impact_receipt_id, "impact_digest": receipt.impact_digest},
                "instruction": "Review impact. Only with approval, send adoption in pulse_project_save "
                               "patch.guidelines with this expected_revision and a new request_id.",
            }
            uow.lite_progress.remember(**receipt_key, response=response)
            return response
        fields = _board_fields(patch, board)
        if create:
            await CreateBoardUseCase().execute(
                CreateBoardCommand(BoardCreate(**fields)), actor=actor, uow=uow,
                commit_changes=False, board_id=board_id, owner_id=agent.created_by,
            )
            await uow.services.agents.grant_board_access(actor.actor_id, board_id, granted_by=actor.actor_id)
            await uow.synchronize()
            scoped = await resolve_granted_board(uow, actor, board_id)
            if scoped is None:
                raise EntityNotFoundError("board", board_id)
            board = await _accessible_board(board_id, scoped, uow)
        elif fields:
            await UpdateBoardUseCase().execute(
                UpdateBoardCommand(board_id, BoardUpdate(**fields)), actor=scoped, uow=uow,
                expected_owner_id=board.owner_id, commit_changes=False,
            )
        try:
            await _edit_guidelines(board_id, patch.get("guidelines", []), request_id, scoped, uow)
        except LiteToolError:
            raise
        except (GuidelinePolicyPersistenceError, ValueError) as exc:
            error = project_guideline_policy_error(exc)
            raise _project_error(
                error["http_status"], error["details"].get("reason_code", error["code"]),
                error["message"], retryable=error["retryable"],
            ) from exc
        if "design_system" in patch:
            design_system = patch["design_system"]
            command = DesignSystemCommand(board_id=board_id, payload={"design_system_id": design_system})
            if design_system is None:
                await UnlinkBoardDesignSystemUseCase().execute(command, actor=scoped, uow=uow, commit_changes=False)
            else:
                await LinkBoardDesignSystemUseCase().execute(
                    command, actor=scoped, uow=uow, commit_changes=False, resource_owner_id=board.owner_id,
                )
        await uow.prepare_mutation_result()
    except ValidationError as exc:
        raise _project_error(400, "invalid_board_settings", "The native board settings are invalid.") from exc
    except (DesignSystemError, DefaultBoardConfigurationError) as exc:
        raise _project_error(exc.status_code, exc.code, "The requested project configuration could not be applied.") from exc
    except ChecklistContractError as exc:
        raise _project_error(500, exc.code, "The board checklist could not be initialized.") from exc

    board = await _accessible_board(board_id, scoped, uow)
    result, refs, revision = await _project_snapshot(board, uow)
    if create:
        changed = sorted(patch)
    else:
        changed = [key for key in ("name", "description") if result["board"][key] != previous["board"][key]]
        changed.extend(key for key in refs if refs[key] != previous_refs[key])
        current_settings = normalize_board_settings(board.settings)
        changed.extend(
            f"gate_policy.{key}" for key, value in result["effective_policy"].items()
            if value != previous["effective_policy"][key] or current_settings[key] != previous_settings[key]
        )
        if changed and not fields:
            await uow.services.boards._log_activity(
                board_id=board_id, action="lite_project_saved", actor_type="agent", actor_id=actor.actor_id,
                actor_name=actor.actor_name or actor.actor_id, details={"changed_fields": sorted(changed)},
            )
            await uow.synchronize()
            _, _, revision = await _project_snapshot(board, uow)
    response = {**result, "revision": revision, "changed_fields": sorted(changed)}
    if create:
        uow.lite_progress.stage_project_graph(board_id)
    uow.lite_progress.remember(**receipt_key, response=response)
    return response


async def _request_runner(arguments, actor, uow):
    """Only the operator can admit a checkout. Record an observable request on the owning Task."""
    from pulse_lite.inbound.lite_mcp_messages import post_message
    from pulse_lite.inbound.lite_mcp_progress import _guide, _target

    board_id, request = arguments["board_id"], arguments["runner_request"]
    await require_all(actor, PermissionRequirement("spec.tests.execute"), uow=uow, board_id=board_id)
    task = await _target(board_id, "task", request["card_id"], actor, uow)
    key = dict(actor=actor, board_id=board_id, operation="pulse_project_save.runner",
               request_id=arguments["request_id"], request_digest=delivery_digest(arguments))
    if replay := await uow.lite_progress.recall(**key):
        return replay
    if task.revision != request["expected_card_revision"]:
        raise LiteMutationConflict("task_revision_changed")
    guide = await _guide(task, actor=actor, uow=uow)
    scenario = next((s for s in guide.get("work", {}).get("scenarios", ())
                     if s["id"] == request["scenario_id"] and s["verification_method"] == "automated_test"), None)
    if not scenario:
        raise EntityNotFoundError("automated_test", request["scenario_id"])
    runners = [r for r in scenario.get("external_runners", ()) if r["source_ref"] == request["source_ref"]]
    if runners:
        response = {"runner_status": "available", "runners": runners,
                    "instruction": "Use the matching runner_ref and test_selector from pulse_next on this Task."}
    else:
        message = await post_message({
            "board_id": board_id, "request_id": "runner-" + delivery_digest([actor.actor_id, arguments["request_id"]]),
            "scope_ref": {"type": "task", "id": task.entity.id}, "message_type": "comment",
            "body": f"Runner approval requested from the board operator for source {request['source_ref']}, "
                    f"Spec {task.spec.id}, automated scenario {scenario['id']}. Confirm repository access before approval.",
        }, actor, uow)
        response = {"runner_status": "requested", "runners": [], "comment_id": message["message"]["id"],
                    "instruction": "Request recorded on the Task. Operator approval is pending. Recheck "
                                   "work.scenarios[].external_runners with pulse_next. Continue independent work."}
    uow.lite_progress.remember(**key, response=response)
    return response
