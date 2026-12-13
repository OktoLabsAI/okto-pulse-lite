"""Lite access to the native Project Structure batch and Code Evidence Matrix."""

from collections import defaultdict

from pydantic import ValidationError

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import PermissionDeniedError
from core.application.use_cases.code_traceability import (
    GetCodeTraceabilityProjectionUseCase,
    LinkCodeEvidenceToSpecUseCase,
)
from core.application.use_cases.project_structure import MutateProjectStructureCommand, MutateProjectStructureUseCase
from core.domain.code_traceability import CodeTraceabilityContractError
from core.domain.code_traceability_kg import CODE_TRACEABILITY_KG_READ_PERMISSIONS
from core.domain.delivery_inventory import delivery_digest
from core.domain.project_structure import ProjectStructureBatch
from core.models.code_traceability import CodeEvidenceSpecLinkInput
from core.ports.code_traceability import CodeTraceabilityPersistenceError, CodeTraceabilityProjectionQuery
from core.services.code_evidence import CodeEvidenceService
from pulse_lite.inbound.lite_mcp_errors import LiteToolError, stale_revision
from pulse_lite.inbound.lite_mcp_progress import _page, _target


CODE_EVIDENCE_LINK_PERMISSION = "code_traceability.spec_link.create"


async def save_project_structure(arguments, actor, uow):
    board_id, spec_id = arguments["board_id"], arguments["spec_id"]
    await _target(board_id, "spec", spec_id, actor, uow)
    data = arguments["project_structure_batch"]
    try:
        batch = ProjectStructureBatch.model_validate({"operations": data["operations"]})
    except ValidationError as exc:
        raise LiteToolError(
            "VALIDATION_ERROR", "project_structure_batch_invalid", "Check the listed Project Structure fields.",
            details={"fields": [{"path": list(error["loc"]), "message": error["msg"]}
                                for error in exc.errors(include_input=False, include_context=False)]},
        ) from exc
    result = await MutateProjectStructureUseCase().execute(
        MutateProjectStructureCommand(
            board_id, spec_id, operations=batch.model_dump(mode="json")["operations"],
            expected_spec_version=arguments["expected_revision"],
            expected_structure_revision=data["expected_structure_revision"],
            idempotency_key=delivery_digest(["lite-project-structure", actor.actor_id, arguments["request_id"]]),
        ),
        actor=actor, uow=uow, commit_changes=False,
    )
    change = result.structured_result
    if not change.success:
        reason = change.error_code or "project_structure_invalid"
        if reason == "authorization_denied":
            raise PermissionDeniedError("project_structure_write_denied")
        code = {
            "version_conflict": "CONFLICT", "idempotency_conflict": "CONFLICT",
            "spec_locked": "POLICY_BLOCKED", "project_structure_relation_status_conflict": "POLICY_BLOCKED",
            "entity_not_found": "NOT_FOUND",
        }.get(reason, "VALIDATION_ERROR")
        raise LiteToolError(code, reason, change.error_message or "Check the Project Structure batch.",
                            retryable=reason == "version_conflict", details=change.details or {})
    await uow.prepare_mutation_result()
    return {
        "revision": change.spec_version,
        "project_structure": {"revision": change.structure_revision, "nodes": change.details["nodes"]},
    }


async def save_code_evidence_link(arguments, actor, uow):
    board_id, spec_id = arguments["board_id"], arguments["spec_id"]
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_spec_save:code_evidence_link",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    target = await _target(board_id, "spec", spec_id, actor, uow, include_archived=True)
    await require_all(actor, *(PermissionRequirement(flag) for flag in (
        "code_traceability.evidence.read", CODE_EVIDENCE_LINK_PERMISSION,
    )), uow=uow, board_id=board_id)
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay
    if target.entity.archived:
        raise LiteToolError("POLICY_BLOCKED", "spec_archived", "Restore the Spec before editing its links.")
    if target.revision != arguments["expected_revision"]:
        raise stale_revision("spec", arguments["expected_revision"], target.revision)
    data = arguments["code_evidence_link"]
    command = CodeEvidenceSpecLinkInput(
        board_id=board_id, spec_id=spec_id, expected_spec_version=target.revision, **data,
    )
    try:
        change = await LinkCodeEvidenceToSpecUseCase(CodeEvidenceService()).execute(
            command, actor=actor, uow=uow, commit_changes=False,
        )
    except (CodeTraceabilityContractError, CodeTraceabilityPersistenceError) as exc:
        raise _evidence_error(exc) from exc
    await uow.prepare_mutation_result()
    response = {"revision": change.spec_version, "code_evidence_link": {"id": change.link.id, **data}}
    uow.lite_progress.remember(**key, response=response)
    return response


def _evidence_error(exc):
    if exc.code == "code_delivery_context_required":
        return LiteToolError(
            "POLICY_BLOCKED", exc.code,
            "Read the source Refinement with pulse_read profile=full. Confirm delivery_context is greenfield, "
            "brownfield or hybrid. For an editable Refinement save the correct context with pulse_discovery_save. "
            "A derived Spec must retain the approved source context. If missing, request a board owner review. "
            "Do not supply provenance in a receipt. Recheck pulse_next before starting a new investigation.",
        )
    if exc.code == "code_investigation_unavailable":
        return LiteToolError(
            "POLICY_BLOCKED", exc.code,
            "Investigation authority is unavailable. Ask the operator to check the signing configuration. "
            "Retry start_investigation after recovery. Never invent a challenge or receipt.",
        )
    if exc.code == "code_evidence_immutable":
        return LiteToolError("CONFLICT", exc.code, "The evidence link already exists. Read the matrix for the saved links.")
    conflict = exc.code.endswith("_conflict") or exc.details.get("reason") == "spec_version_conflict"
    code = "CONFLICT" if conflict else "VALIDATION_ERROR"
    if exc.code.endswith("_not_found"):
        code = "NOT_FOUND"
    elif exc.code in {"code_investigation_currentness_unknown", "code_traceability_projection_incomplete"}:
        code = "STORE_INCOMPATIBLE"
    return LiteToolError(code, exc.code, str(exc), retryable=conflict, details=dict(exc.details))


async def read_code_evidence_matrix(arguments, actor, uow):
    await uow.begin_consistent_read()
    board_id, spec_id = arguments["board_id"], arguments["target_id"]
    target = await _target(board_id, "spec", spec_id, actor, uow)
    await require_all(actor, *(PermissionRequirement(flag) for flag in CODE_TRACEABILITY_KG_READ_PERMISSIONS),
                      uow=uow, board_id=board_id)
    try:
        matrix = await GetCodeTraceabilityProjectionUseCase().execute(
            CodeTraceabilityProjectionQuery(
                board_id=board_id, subject_type="spec", subject_id=spec_id, subject_version=target.revision,
                profile="full", context_scope="gate",
            ),
            actor=actor, uow=uow,
        )
    except (CodeTraceabilityContractError, CodeTraceabilityPersistenceError) as exc:
        raise _evidence_error(exc) from exc
    coverage = matrix.gate_readiness.evidence_coverage
    links = defaultdict(list)
    for link in matrix.context.evidence_links:
        links[link.evidence_id].append({
            "type": link.entity_type.value, "id": link.entity_id, "relation": link.relation_type.value,
        })
    dispositions = {item.evidence_id: item.disposition.value
                    for item in matrix.context.evidence_dispositions if item.active}
    pending = set(coverage.pending_ids)
    items = [{
        "id": item.id, "source_ref": item.source_ref, "path": item.relative_path,
        "symbol": item.qualified_symbol, "claim": item.claim[:500],
        "pending": item.id in pending, "links": links[item.id], "disposition": dispositions.get(item.id),
    } for item in matrix.inherited_evidence]
    items.sort(key=lambda item: (not item["pending"], item["id"]))
    counts = {
        **coverage.as_dict(),
        "projection_complete": not matrix.context.omitted_content_manifest,
        "skipped": matrix.gate_readiness.evidence_coverage_skipped,
    }
    if not counts["projection_complete"]:
        counts["coverage_pct"] = None
    page, cursor = _page(items, delivery_digest([board_id, spec_id, target.revision, items, counts]),
                         arguments.get("cursor"), arguments.get("limit", 25))
    return {
        "profile": "code_evidence_matrix", "revision": target.revision,
        "provenance": [{"type": "spec", "id": spec_id}],
        "result": {"spec_id": spec_id, "coverage": counts, "items": page, "next_cursor": cursor},
    }
