"""Typed Lite routes to the same attestation and evidence authorities as Core."""
from pydantic import ValidationError

from core import get_settings
from core.application.use_cases import code_traceability as cases
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.domain.code_traceability import CodeTraceabilityContractError
from core.domain.delivery_inventory import delivery_digest
from core.mcp.code_traceability_tools import _challenge_service, _native
from core.models import code_traceability as models
from core.ports.code_traceability import CodeTraceabilityPersistenceError
from core.services.code_evidence import CodeEvidenceService
from core.services.implementation_targets import ImplementationTargetService
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_spec_structure import _evidence_error


async def read_proof(*, board_id, target_id, kind, actor, uow):
    await uow.begin_consistent_read()
    if kind == "investigation_receipt":
        command = cases.GetCodeInvestigationReceiptCommand(board_id, target_id)
        use_case = cases.GetCodeInvestigationReceiptUseCase(_challenge_service(get_settings))
    else:
        command = cases.GetCodeEvidenceCommand(board_id, target_id)
        use_case = cases.GetCodeEvidenceUseCase()
    try:
        result = await use_case.execute(command, actor=actor, uow=uow)
    except (CodeTraceabilityContractError, CodeTraceabilityPersistenceError) as exc:
        raise _evidence_error(exc) from exc
    payload = _native(result)
    return {"profile": kind, "result": payload, "revision": delivery_digest(payload),
            "provenance": [{"type": kind, "id": target_id}]}


_ACTIONS = {
    "start_investigation": (models.StartCodeInvestigationInput, cases.StartCodeInvestigationUseCase,
                            "investigation.start", "Inspect the requested scope. Use submit_receipt with request.id "
                            "as its nested request_id, challenge_token and only observed capabilities."),
    "submit_receipt": (models.CodeInvestigationReceiptSubmission, cases.SubmitCodeInvestigationReceiptUseCase,
                       "investigation.receipt_submit", "Check receipt.id and outcome. For applicable observations "
                       "use submit_evidence with investigation_receipt_id=receipt.id and exact hashes."),
    "submit_evidence": (models.CodeEvidenceSubmission, cases.SubmitCodeEvidenceUseCase,
                        "evidence.submit", "Read code_evidence by ID. Use pulse_spec_save code_evidence_link "
                        "for the Spec item supported by this observation."),
    "code_evidence_disposition": (models.CodeEvidenceDispositionInput, cases.SetCodeEvidenceDispositionUseCase,
                                  "spec_link.set_disposition", "Recheck the Spec code_evidence_matrix and pulse_next."),
    "create_target": (models.ImplementationTargetCreateInput, cases.CreateImplementationTargetUseCase,
                      "target.suggest", "Resolve this target using resolve_target with an accepted investigation receipt."),
    "resolve_target": (models.ImplementationTargetResolutionSubmission, cases.SubmitImplementationTargetResolutionUseCase,
                       "target.resolution_submit", "Verify the resolved selector before editing. Check pulse_next."),
    "target_execution": (models.ImplementationTargetExecutionSubmission, cases.SubmitImplementationTargetExecutionUseCase,
                         "target.execution_submit", "Check pulse_next for the Task and report remaining work."),
}


async def save_proof(arguments, actor, uow):
    board_id = arguments["board_id"]
    operation = next(key for key in _ACTIONS if key in arguments)
    model, factory, permission, instruction = _ACTIONS[operation]
    await require_all(actor, PermissionRequirement("code_traceability." + permission), board_id=board_id, uow=uow)
    fields = dict(arguments[operation], board_id=board_id)
    investigation = _challenge_service(get_settings)
    if operation == "code_evidence_disposition":
        fields.update(spec_id=arguments["spec_id"], expected_spec_version=arguments["expected_revision"])
        handler = factory(CodeEvidenceService())
    elif operation == "submit_evidence":
        handler = factory(investigation, CodeEvidenceService())
    elif operation in {"start_investigation", "submit_receipt"}:
        handler = factory(investigation)
    else:
        handler = factory(investigation, ImplementationTargetService())

    # The challenge must never be stored in a generic replay response. Core
    # rotates its visibility when the receipt consumes the request.
    key = None
    if "idempotency_key" in model.model_fields:
        fields["idempotency_key"] = arguments["request_id"]
    else:
        key = dict(actor=actor, board_id=board_id, operation="lite." + operation,
                   request_id=arguments["request_id"], request_digest=delivery_digest(arguments))
        if replay := await uow.lite_progress.recall(**key):
            return replay
    try:
        command = model.model_validate(fields)
        if operation == "target_execution":
            result = await handler.execute_in_transaction(command, actor=actor, uow=uow)
        else:
            result = await handler.execute(command, actor=actor, uow=uow, commit_changes=False)
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_" + operation, "Correct the indicated observation fields.",
                            details={"fields": [{"path": list(e["loc"]), "message": e["msg"]}
                                                for e in exc.errors(include_input=False)]}) from exc
    except (CodeTraceabilityContractError, CodeTraceabilityPersistenceError) as exc:
        raise _evidence_error(exc) from exc
    if operation == "start_investigation" and not result.challenge_token:
        instruction = "Read consumed_receipt_id with pulse_read target_type=investigation_receipt if present. Otherwise start a fresh investigation."
    response = {"operation": operation, "result": _native(result), "instruction": instruction}
    if key:
        uow.lite_progress.remember(**key, response=response)
    return response
