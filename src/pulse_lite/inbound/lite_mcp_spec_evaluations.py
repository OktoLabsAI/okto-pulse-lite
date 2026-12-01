"""Expose the native Spec evaluation ledger through the Lite lifecycle tools."""

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.spec_crud import (
    DeleteSpecEvaluationUseCase, ListSpecEvaluationsCommand, ListSpecEvaluationsUseCase,
    SubmitSpecEvaluationCommand, SubmitSpecEvaluationUseCase,
)
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import LifecycleTransitionConflictError
from core.services.critical_context_guard import FullContextGuardError
from core.services.gate_contracts import GateContractError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError, full_context_denial
from pulse_lite.inbound.lite_mcp_progress import _Target, _target


def _revision(spec) -> int:
    digest = delivery_digest([
        spec.board_id, spec.id, spec.status.value, spec.archived, spec.edition, spec.version, spec.evaluations or [],
    ])
    return int(digest[:13], 16) + 1


async def read_spec_evaluations(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_consistent_read()
    board_id, spec_id = arguments["board_id"], arguments["target_id"]
    target = await _target(board_id, "spec", spec_id, actor, uow, include_archived=True)
    await require_all(actor, PermissionRequirement("spec.evaluations.read"), uow=uow, board_id=board_id)
    if "evaluation_id" in arguments:
        evaluation_id = arguments["evaluation_id"]
        entry = next((item for item in target.entity.evaluations or [] if item.get("id") == evaluation_id), None)
        if entry is None:
            raise EntityNotFoundError("spec_evaluation", evaluation_id)
        result = {"evaluation": entry}
    else:
        command = ListSpecEvaluationsCommand(
            spec_id, view=arguments.get("view", "all"), offset=arguments.get("offset", 0), limit=arguments.get("limit", 25),
        )
        try:
            result = (await ListSpecEvaluationsUseCase().execute(command, actor=actor, uow=uow)).data
        except ValueError as exc:
            if str(exc) != "spec_evaluation_edition_required":
                raise
            raise LiteToolError(
                "STORE_INCOMPATIBLE", "spec_evaluation_edition_required", "A stored evaluation has no valid Spec edition.",
            ) from exc
    return {"result": result, "revision": _revision(target.entity), "provenance": [{"type": "spec", "id": spec_id}]}


async def save_spec_evaluation(
    arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork, target: _Target,
) -> dict:
    if _revision(target.entity) != arguments["expected_revision"]:
        raise LiteToolError(
            "CONFLICT", "spec_evaluation_revision_changed",
            "Use pulse_transition with action=validate and validation.decomposition for unified Spec validation. "
            "For this evaluation-only action, read the ledger revision from pulse_read with profile=evaluations.",
            retryable=True,
        )
    spec_id = target.entity.id
    if arguments["action"] == "delete_evaluation":
        evaluation_id = arguments["evaluation_id"]
        await DeleteSpecEvaluationUseCase().execute(spec_id, evaluation_id, actor=actor, uow=uow, commit_changes=False)
        response = {"deleted_evaluation_id": evaluation_id}
    else:
        response = {"spec_evaluation": await _submit(spec_id, arguments["evaluation"], actor, uow)}
    await uow.prepare_mutation_result()
    updated = await uow.services.specs.get_spec(spec_id)
    return {**response, "state": updated.status.value, "revision": _revision(updated)}


async def _submit(spec_id: str, evaluation: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    try:
        result = await SubmitSpecEvaluationUseCase().execute(
            SubmitSpecEvaluationCommand(spec_id, evaluation), actor=actor, uow=uow, commit_changes=False,
        )
    except LifecycleTransitionConflictError as exc:
        raise LiteMutationConflict("spec_evaluation_revision_changed") from exc
    except FullContextGuardError as exc:
        raise await full_context_denial(
            uow, exc, message="The native full-context check blocked this evaluation.",
        ) from exc
    except GateContractError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, "The native Spec evaluation gate blocked this action.") from exc
    except ValueError as exc:
        raise LiteToolError("POLICY_BLOCKED", "spec_evaluation_blocked", str(exc)) from exc
    return {
        **result.payload,
        "next_action": {
            "tool": "pulse_next",
            "params": {"board_id": actor.board_id, "target_type": "spec", "target_id": spec_id},
            "hint": "Read the current Spec gates and next actions.",
        },
    }
