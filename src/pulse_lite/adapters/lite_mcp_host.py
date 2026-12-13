"""MCP protocol projection for the Lite operation contracts."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from copy import deepcopy
from importlib.resources import files
from pathlib import Path
from typing import AsyncContextManager
from weakref import WeakValueDictionary

from fastmcp import FastMCP
from fastmcp.tools.tool import Tool
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from mcp.types import TextContent, ToolAnnotations
from pydantic import PrivateAttr
from sqlalchemy.exc import OperationalError
from starlette.types import ASGIApp

from core.application.knowledge_workspace import KnowledgeWorkspaceProjectionError
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.composition import RuntimeComposition, RuntimeProviderMissing
from core.domain.spec_dependency import SpecDependencyOperationError
from core.inbound.spec_dependency_error import (
    SpecDependencyErrorCategory, project_spec_dependency_error, spec_dependency_error_category,
)
from core.kg.blocking_io import run_blocking_graph_io
from core.application.graph_write_contracts import GuardedWriteError
from core.kg.interfaces.graph_errors import GraphError
from core.mcp import get_authenticated_principal_for_mcp
from core.ports.mcp_trace import McpTraceSink
from core.ports.spec_planning_manifest import SpecPlanningManifestUnavailable
from core.ports.traceability import TraceabilityReadError
from core.repositories import PulseUnitOfWork
from core.runtime_registry import resolve_unit_of_work_factory
from core.services.application_kg import get_current_provider_registry
from pulse_lite import __version__
from pulse_lite.adapters.lite_operational_resources import register_operational_resources
from pulse_lite.adapters.mcp_admission import McpAdmissionController, McpAdmissionPolicy, McpAdmissionRejected, McpWorkClass
from pulse_lite.adapters.mcp_host import (
    CommunityApiKeySessionMiddleware, CommunityMcpAdmissionMiddleware, CommunityMcpRuntimeCompositionMiddleware,
    _OutcomeToolResult, _sqlite_contention_outcome,
)
from pulse_lite.adapters.mcp_trace_middleware import install_trace_sink
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.inbound.lite_mcp_access import local_mcp_actor, resolve_granted_board
from pulse_lite.inbound.lite_mcp_cards import save_card
from pulse_lite.inbound.lite_mcp_context import effective_design, read_board_context, read_effective_guideline, with_board_material
from pulse_lite.inbound.lite_mcp_discovery import save_discovery
from pulse_lite.inbound.lite_mcp_knowledge import query_knowledge_cypher, search_knowledge
from pulse_lite.inbound.lite_mcp_knowledge_proposals import propose_knowledge, read_knowledge_proposal
from pulse_lite.inbound.lite_mcp_messages import post_message, read_choice_comment, read_thread
from pulse_lite.inbound.lite_mcp_planning_context import read_entity_context
from pulse_lite.inbound.lite_mcp_specs import save_spec
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_list import (
    LiteWorkListFilter, list_board_work, list_effective_resources, list_granted_boards, list_native_board_entities, list_native_cards,
    list_native_knowledge, list_native_spec_children, list_spec_children,
)
from pulse_lite.inbound.lite_mcp_progress import next_progress, report_progress
from pulse_lite.inbound.lite_mcp_projects import read_project, save_project
from pulse_lite.inbound.lite_mcp_read import (
    read_allowed_transitions, read_board_overview, read_card_detail, read_dependencies, read_design_system,
    read_entity, read_guide, read_history, read_lineage, read_spec_detail,
)
from pulse_lite.inbound.lite_mcp_relation import UnsupportedRelation, save_relation
from pulse_lite.inbound.lite_mcp_resources import list_native_mockups, read_knowledge_detail, read_resource, save_resource
from pulse_lite.inbound.lite_mcp_retire import read_lifecycle, retire_work
from pulse_lite.inbound.lite_mcp_spec_children import save_criterion, save_decision, save_requirement, save_scenario
from pulse_lite.inbound.lite_mcp_research_decisions import read_research_decisions
from pulse_lite.inbound.lite_mcp_spec_structure import read_code_evidence_matrix
from pulse_lite.inbound.lite_mcp_spec_evaluations import read_spec_evaluations
from pulse_lite.inbound.lite_mcp_traceability import read_traceability
from pulse_lite.inbound.lite_mcp_transition import save_transition


ResolveBoardActor = Callable[[str], Awaitable[ActorContext | None]]
ResolveGlobalActor = Callable[[], Awaitable[ActorContext | None]]
OpenUnitOfWork = Callable[[ActorContext], AsyncContextManager[PulseUnitOfWork]]
_CONFLICT_REASONS = frozenset({
    "context_cursor_stale", "lineage_cursor_stale", "lineage_source_changed", "list_cursor_stale",
})
_REQUEST_REASONS = frozenset({
    "context_cursor_invalid", "lineage_cursor_invalid", "list_cursor_invalid",
    "list_parent_filter_unsupported", "list_assignee_filter_unsupported",
    "list_kind_filter_unsupported", "list_parent_required",
    "list_resource_scope_required", "list_resource_filter_unsupported",
})
_RELATION_ERROR_CODES = {
    SpecDependencyErrorCategory.INVALID_ARGUMENT: "VALIDATION_ERROR",
    SpecDependencyErrorCategory.NOT_FOUND: "NOT_FOUND",
    SpecDependencyErrorCategory.CONFLICT: "CONFLICT",
}


class UnsupportedRead(ValueError):
    """A recognized request for a projection awaiting its service binding."""


def _result(payload: dict, *, is_error: bool = False) -> _OutcomeToolResult:
    return _OutcomeToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, separators=(",", ":")))],
        structured_content=payload,
        is_error=is_error,
    )


def _error(code: str, message: str, *, retryable: bool = False, **details: object) -> _OutcomeToolResult:
    return _result({
        "error": {"code": code, "message": message, "details": details, "retryable": retryable},
    }, is_error=True)


def _schema(name: str, direction: str) -> dict:
    filename = f"{name}.{direction}.schema.json"
    packaged = files("pulse_lite").joinpath("resources", "mcp-contracts", filename)
    if packaged.is_file():
        return json.loads(packaged.read_text(encoding="utf-8"))
    editable = Path(__file__).resolve().parents[3] / "contracts" / "migration" / filename
    return json.loads(editable.read_text(encoding="utf-8"))


def _schema_issues(error) -> list[dict]:
    errors = [error]
    if error.validator in {"oneOf", "anyOf"} and error.context:
        branches = {}
        for issue in error.context:
            branches.setdefault(issue.schema_path[0], []).append(issue)
        errors = min(branches.values(), key=lambda items: sum(
            10 if item.validator == "const" else 1 for item in items
        ))
    issues = []
    for error in errors[:8]:
        field = ".".join(map(str, error.absolute_path)) or "$"
        issue = {"field": field, "rule": error.validator}
        if error.validator in {"additionalProperties", "required"} and isinstance(error.instance, dict):
            props = error.schema.get("properties", {})
            if error.validator == "additionalProperties" and not error.schema.get("patternProperties"):
                issue["unknown_fields"] = sorted(set(error.instance) - set(props))[:10]
                issue["allowed_fields"] = sorted(props)[:32]
            elif error.validator == "required":
                issue["missing_fields"] = sorted(set(error.validator_value) - set(error.instance))[:10]
        elif error.validator in {"type", "enum", "const", "minimum", "maximum", "minLength", "minItems", "pattern"}:
            allowed = error.validator_value
            issue["expected"] = allowed[:20] if isinstance(allowed, list) else allowed
        if issue not in issues:
            issues.append(issue)
    return issues


def _public_transition_input(accepted: dict) -> dict:
    """Keep cached client requests working without advertising the retired inputs.

    The projection of the committed accepted contract must equal the committed
    public contract; tests/test_lite_transition_contract.py pins that equality.
    """
    schema = deepcopy(accepted)
    branches = schema["oneOf"]
    branches[:] = [
        branch for branch in branches
        if branch["properties"]["action"].get("const") not in {"submit_evaluation", "delete_evaluation"}
    ]
    spec = next(branch for branch in branches if "spec_validation" in branch["properties"])
    properties = spec["properties"]
    del properties["spec_validation"]
    properties["action"]["enum"].remove("approve")
    properties["action"]["enum"].remove("evaluate")
    spec["allOf"] = [
        rule for rule in spec["allOf"] if rule["if"].get("required") != ["spec_validation"]
    ]
    next(rule for rule in spec["allOf"] if rule["if"].get("required") == ["validation"])["then"].pop("not")
    for name in ("SpecValidationSubmit", "SpecEvaluationInput", "SpecValidationPinpoint", "UnifiedSpecAssessment"):
        schema["$defs"].pop(name, None)
    return schema


async def _read(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    target = arguments["target_type"]
    target_id = arguments.get("target_id")
    profile = arguments.get("profile")
    scope = {"board_id": arguments["board_id"], "actor": actor, "uow": uow}
    page = {"cursor": arguments.get("cursor"), "limit": arguments.get("limit", 25)}
    if profile == "research_decisions":
        return await read_research_decisions(arguments, actor, uow)
    if profile == "code_evidence_matrix":
        return await read_code_evidence_matrix(arguments, actor, uow)
    if target == "context" and target_id in {None, arguments["board_id"]} and profile in {None, "effective"}:
        return await read_board_context(**scope, **page)
    if target in {"investigation_receipt", "code_evidence"}:
        from pulse_lite.inbound.lite_mcp_evidence import read_proof
        return await read_proof(**scope, target_id=target_id, kind=target)
    if target == "guideline":
        return await read_effective_guideline(**scope, guideline_id=target_id)
    if target == "board" and profile == "project":
        if target_id not in {None, arguments["board_id"]}:
            raise EntityNotFoundError("board", target_id)
        return await read_project(**scope)
    if target == "board" and profile == "overview":
        return await read_board_overview(arguments, actor, uow)
    if target == "design_system" and profile == "effective":
        await uow.begin_consistent_read()
        design = await effective_design(**scope, target_id=target_id)
        return {"result": design, "revision": design.get("content_sha256", "unavailable"),
                "provenance": [{"type": "design_system", "id": target_id}]}
    if target == "design_system":
        return await read_design_system(**scope, target_id=target_id, profile=profile or "full")
    if target == "card" and profile == "detail":
        return await read_card_detail(arguments, actor, uow)
    if target == "spec" and profile == "detail":
        return await read_spec_detail(arguments, actor, uow)
    if target == "traceability":
        return await read_traceability(arguments, actor, uow)
    if target == "lineage" and profile in {None, "summary"}:
        return await read_lineage(**scope, **page, target_id=target_id)
    if target == "lineage" and profile == "dependencies":
        return await read_dependencies(**scope, target_id=target_id)
    if target == "resource" and profile == "native":
        return await read_resource(arguments, actor, uow)
    if target == "resource" and profile == "knowledge":
        return await read_knowledge_detail(arguments, actor, uow)
    if target == "resource" and profile in {None, "full"} and "cursor" not in arguments:
        return await read_guide(**scope, target_id=target_id)
    if target == "knowledge_proposal" and profile in {None, "full"}:
        return await read_knowledge_proposal(**scope, target_id=target_id)
    if profile == "lifecycle":
        return await read_lifecycle(**scope, target_type=target, target_id=target_id)
    if profile == "allowed_transitions":
        return await read_allowed_transitions(arguments, actor, uow)
    if profile == "history":
        return await read_history(arguments, actor, uow)
    if profile == "evaluations":
        return await read_spec_evaluations(arguments, actor, uow)
    if profile == "context":
        return await read_entity_context(arguments, actor, uow)
    if target == "choice_comment":
        return await read_choice_comment(**scope, target_id=target_id)
    if profile in {"questions", "discussion"}:
        return await read_thread(
            **scope, **page, target_type=target, target_id=target_id, profile=profile,
            qa_filter=arguments.get("qa_filter"),
        )
    if target not in {"context", "lineage", "resource"} and profile in {None, "summary", "full"}:
        if "cursor" not in arguments and "limit" not in arguments:
            return await read_entity(**scope, target_type=target, target_id=target_id, profile=profile or "summary")
    raise UnsupportedRead("read_projection_unsupported")


async def _list(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    entity_type = arguments["entity_type"]
    projection = arguments.get("projection", "summary")
    if entity_type in {"guideline", "activity", "mention"}:
        from pulse_lite.inbound.lite_mcp_directory import list_directory
        return await list_directory(arguments, actor, uow)
    if entity_type == "board" and "board_id" not in arguments:
        return await list_granted_boards(arguments, actor, uow)
    scope = {"board_id": arguments["board_id"], "actor": actor, "uow": uow}
    if projection == "native":
        if entity_type == "card":
            return await list_native_cards(arguments, actor, uow)
        if entity_type == "resource":
            if arguments["filter"].get("resource_type") == "mockup":
                return await list_native_mockups(arguments, actor, uow)
            return await list_native_knowledge(arguments, actor, uow)
        if entity_type in {"requirement", "scenario"}:
            return await list_native_spec_children(arguments, actor, uow)
        return await list_native_board_entities(arguments, actor, uow)
    if entity_type == "board":
        if arguments.get("filter") or "cursor" in arguments:
            raise UnsupportedRead("board_list_filter_unsupported")
        result = await read_entity(**scope, target_type="board", target_id=None, profile=projection)
        return {"items": [result["result"]], "next_cursor": None, "total_hint": 1}
    filter = LiteWorkListFilter.model_validate(arguments.get("filter", {}))
    if entity_type == "resource":
        return await list_effective_resources(
            **scope, filter=filter, cursor=arguments.get("cursor"),
            limit=arguments.get("limit"), projection=projection,
        )
    handler = list_spec_children if entity_type in {"requirement", "criterion", "scenario", "decision"} else list_board_work
    return await handler(
        **scope, entity_type=entity_type,
        filter=filter,
        cursor=arguments.get("cursor"), limit=arguments.get("limit", 25),
        projection=projection,
    )


class _LiteTool(Tool):
    _resolve_actor: ResolveBoardActor = PrivateAttr()
    _resolve_global_actor: ResolveGlobalActor | None = PrivateAttr(default=None)
    _open_uow: OpenUnitOfWork = PrivateAttr()
    _handler: Callable[[dict, ActorContext, PulseUnitOfWork], Awaitable[dict]] = PrivateAttr()
    _input_validator: Draft202012Validator = PrivateAttr()
    _output_validator: Draft202012Validator = PrivateAttr()
    _commit_on_success: bool = PrivateAttr(default=False)
    _finish_project_create: Callable[[str, ActorContext], Awaitable[None]] | None = PrivateAttr(default=None)

    async def run(self, arguments: dict) -> _OutcomeToolResult:
        if self.name == "pulse_card_save" and arguments.get("card_type") == "test":
            return _error("VALIDATION_ERROR", "Use pulse_scenario_save to author tests in the Spec.",
                          reason="test_card_write_unsupported")
        invalid = best_match(self._input_validator.iter_errors(arguments))
        if invalid is not None:
            if self.name == "pulse_transition" and arguments.get("action") == "record_ambiguity":
                ref = arguments.get("entity_ref")
                assessment = arguments.get("ambiguity_assessment")
                if isinstance(ref, dict) and ref.get("type") == "refinement" and isinstance(assessment, dict) and "scope" in assessment:
                    return _error(
                        "VALIDATION_ERROR", "Remove ambiguity_assessment.scope for a Refinement. "
                        "Submit score, summary and anchored findings for a positive score. "
                        "Use next_step.example_fields from pulse_next for the Refinement format.",
                        reason="refinement_ambiguity_scope_unsupported", field="ambiguity_assessment.scope",
                    )
            issues = _schema_issues(invalid)
            return _error("VALIDATION_ERROR", "Correct the reported fields and retry.", rule=str(invalid.validator), issues=issues)
        board_id = arguments.get("board_id")
        scope = arguments.get("scope")
        if board_id is None and scope and scope.get("type") == "board":
            board_id = scope["id"]
        try:
            if board_id is not None:
                actor = await self._resolve_actor(board_id)
            else:
                actor = await self._resolve_global_actor() if self._resolve_global_actor else None
            if actor is None or actor.board_id != board_id:
                if board_id is None:
                    return _error("NOT_FOUND", "Pulse Lite could not authenticate this agent connection.")
                return _error(
                    "NOT_FOUND", "This board ID is unavailable on the current agent connection. "
                    "List boards using the same connection and copy the selected item's id into board_id. "
                    "If the board is absent from the list, check the connected agent and its board association.",
                    reason="board_id_unavailable",
                    remediation={"tool": "pulse_list", "arguments": {"entity_type": "board"},
                                 "result_field": "items[].id"},
                )
            async with self._open_uow(actor) as uow:
                payload = await self._handler(arguments, actor, uow)
                if self.name in {"pulse_next", "pulse_report_progress"}:
                    guide = await with_board_material(
                        payload if self.name == "pulse_next" else payload["next"],
                        board_id=board_id, actor=actor, uow=uow, known_revision=arguments.get("known_material_revision"),
                    )
                    payload = guide if self.name == "pulse_next" else {**payload, "next": guide}
                if not self._output_validator.is_valid(payload):
                    raise LiteToolError(
                        "VALIDATION_ERROR", "response_contract_mismatch",
                        "The operation produced a response outside its contract.",
                    )
                response = _result(payload)
                if self._commit_on_success:
                    await uow.commit()
            if board_id is None and self._finish_project_create is not None:
                await self._finish_project_create(payload["board"]["id"], actor)
        except EntityNotFoundError:
            return _error("NOT_FOUND", "The requested item is unavailable.")
        except PermissionDeniedError:
            return _error("POLICY_BLOCKED", "The credential cannot perform this operation.")
        except SpecPlanningManifestUnavailable as exc:
            return _error("CONFLICT", "Planning revision authority is unavailable.", reason=exc.code)
        except SpecDependencyOperationError as exc:
            code = _RELATION_ERROR_CODES.get(spec_dependency_error_category(exc))
            if code is None:
                raise
            public = project_spec_dependency_error(exc)
            details = {"reason": public["code"]}
            if "remediation" in public:
                details["remediation"] = public["remediation"]
            return _error(code, public["message"], retryable=public["retryable"], **details)
        except KnowledgeWorkspaceProjectionError as exc:
            if exc.status_code == 409:
                return _error("CONFLICT", "The resource page could not be read.", reason=exc.code)
            if exc.status_code == 400:
                return _error("VALIDATION_ERROR", "The resource page request is invalid.", reason=exc.code)
            raise
        except TraceabilityReadError as exc:
            if exc.status_code == 404:
                return _error("NOT_FOUND", "The requested item is unavailable.")
            if exc.status_code == 409:
                return _error("CONFLICT", "The graph could not be read as a consistent snapshot.", reason=exc.code)
            if exc.status_code == 400:
                return _error("VALIDATION_ERROR", "The lineage request is invalid.", reason=exc.code)
            raise
        except UnsupportedRead as exc:
            return _error("UNSUPPORTED_ACTION", "This projection is unavailable.", reason=str(exc))
        except UnsupportedRelation as exc:
            return _error("UNSUPPORTED_ACTION", "This relation is unavailable.", reason=str(exc))
        except LiteToolError as exc:
            details = {**exc.details, "reason": exc.reason}
            return _error(exc.code, str(exc), retryable=exc.retryable, **details)
        except LiteMutationConflict as exc:
            reason = str(exc)
            if reason == "request_id_reused":
                return _error("CONFLICT", "Use a new request ID for different contents.", reason=reason)
            return _error("CONFLICT", "The scope changed. Refresh the current revision.", retryable=True, reason=reason)
        except OperationalError as exc:
            if _sqlite_contention_outcome(exc) is None:
                raise
            if self._commit_on_success:
                return _error("CONFLICT", "The store is busy. Retry the same request ID and body.",
                              retryable=True, reason="persistence_busy")
            return _error("CONFLICT", "The store is busy. Check the current state before retrying.",
                          reason="persistence_busy")
        except ValueError as exc:
            reason = str(exc)
            if reason in _CONFLICT_REASONS:
                return _error("CONFLICT", "The data changed. Read the first page again.", reason=reason)
            if reason in _REQUEST_REASONS:
                return _error("VALIDATION_ERROR", "The filter or cursor is invalid.", reason=reason)
            if reason == "list_child_missing_identity":
                return _error("STORE_INCOMPATIBLE", "A stored Spec item is missing its identity.", reason=reason)
            raise
        return response


class _LiteAdmissionMiddleware(CommunityMcpAdmissionMiddleware):
    @staticmethod
    def _busy_result(
        *, tool_name: str, arguments: dict, rejected: McpAdmissionRejected,
    ) -> _OutcomeToolResult:
        return _error(
            "CONFLICT", "MCP tool capacity is busy. Retry after the advertised delay.",
            retryable=True, reason="mcp_admission_saturated", retry_after_ms=rejected.retry_after_ms,
        )


def build_lite_mcp_host(
    resolve_actor: ResolveBoardActor, open_uow: OpenUnitOfWork, *,
    resolve_global_actor: ResolveGlobalActor | None = None,
    admission_policy: McpAdmissionPolicy | None = None,
) -> FastMCP:
    """Publish the Lite tool schemas and operational guides."""
    host = FastMCP(
        "Pulse Lite", version=__version__,
        instructions=(
            "Select a board with pulse_list(entity_type=board) on this connection. Copy items[].id into board_id. "
            "Use only the Pulse MCP tools and guides for Pulse operations. Read pulse-lite://guides/bootstrap. "
            "Before changes, even on resumed work, use pulse_read target_type=context for board policy, "
            "use pulse_next to read board_material.guidelines and design_system. Apply their text, constraints and tokens "
            "through planning, implementation and verification. If content is missing, read target_type=guideline or "
            "target_type=design_system profile=effective. Pause affected work if the pin is unavailable. "
            "Use pulse_next for the assigned artifact. Resolve open decisions through choice Q&A with a recommendation "
            "and allow_free_text=true. Use optional mockups, diagrams and Knowledge when useful. "
            "For Story-led work, link Ready Stories to a Draft Ideation. Complete the Ideation before deriving its "
            "Refinement, and complete the Refinement before deriving its Spec. Plan Tasks in Draft. "
            "Record real prerequisites between Specs and between Tasks before validation. Keep independent work parallel. "
            "Validate and start the Spec, then start the selected Task and confirm In Progress before editing code. "
            "Report checkpoints, criterion changes and scenario proof with pulse_report_progress. "
            "Submit completeness and drift at finalization. Confirm Task and Spec completion through pulse_next."
        ),
        mask_error_details=True, strict_input_validation=False,
    )
    project_graph_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def finish_project_create(board_id: str, actor: ActorContext) -> None:
        # The Board and its replay receipt are already committed. Serializing
        # callers for this board prevents concurrent retries from racing DDL.
        lock = project_graph_locks.setdefault(board_id, asyncio.Lock())
        async with lock:
            async with open_uow(actor) as uow:
                if not await uow.lite_progress.project_graph_pending(board_id, actor.realm_id):
                    return

            def initialize() -> None:
                schemas = get_current_provider_registry().graph_schema_manager
                asyncio.run(schemas.ensure_bootstrapped(board_id))

            try:
                await run_blocking_graph_io(initialize, task_name="lite.project_graph.initialize")
            except (GraphError, GuardedWriteError, RuntimeProviderMissing) as exc:
                retryable = getattr(exc, "retryable", False) is True
                message = "Project graph setup is pending. Retry with the same request ID and body."
                if not retryable:
                    message = "The saved project requires graph storage recovery."
                raise LiteToolError(
                    "CONFLICT" if retryable else "STORE_INCOMPATIBLE",
                    "project_graph_initialization_pending", message, retryable=retryable,
                ) from exc
            async with open_uow(actor) as uow:
                await uow.lite_progress.complete_project_graph(board_id)
                await uow.commit()

    admission_classes = {}
    for name, description, handler, read_only, commit_on_success in (
        ("pulse_project_save", "Create or edit a board, policy or bindings only when authorized. "
         "For edits read pulse_read target_type=board profile=project for expected_revision. "
         "Use guideline_preview before adoption. For automated proof use runner_request to request or check operator authorization on a Task.", save_project, False, True),
        ("pulse_resource_save", (
            "Create or edit optional HTML mockups, Mermaid architecture diagrams or Markdown Knowledge Base entries "
            "on an Ideation, Refinement or Spec. Set scope_ref.type to ideation, refinement or spec and scope_ref.id "
            "to the corresponding entity ID. See pulse-lite://guides/project-resources for examples. "
            "Stories also accept mockups. For UI work check result.design_system in the board context before authoring. "
            "Supply the effective design_system_ref, design_system_version and actual design_system_evidence in patch. "
            "Also supports attachments, diagram_preview, mockup_annotation, copy_answers and copy_mockups. For code_evidence start with start_investigation. See pulse-lite://guides/discovery."
        ), save_resource, False, True),
        ("pulse_read", "Read a board-scoped entity or guide. Start with target_type=context. "
         "For bound rules use target_type=guideline and target_id=effective_guidelines[].id. "
         "For UI use target_type=design_system profile=effective and the bound ID. Read investigation_receipt or code_evidence by ID. For Task detail use target_type=card, profile=detail. "
         "Card detail and context include spec_links with saved requirement "
         "and scenario IDs and the revisions for link edits. For a Spec, use detail to read its Project Structure and "
         "code_evidence_matrix to read inherited evidence, saved links and pending dispositions. Also supports history, "
         "allowed transitions, Spec evaluations, lineage, traceability, design system and Knowledge. "
         "In allowed_transitions, blocked_reason describes the current blocker and reason_codes lists possible failures. "
         "Use pulse_next for executable MCP arguments.", _read, True, False),
        ("pulse_list", "Use guideline for the authorized catalog, activity for the board log and mention for your inbox. Call with entity_type=board to discover boards on this agent connection. Copy the selected items[].id to board_id to list work inside that board. Use each item's name for selection only.", _list, True, False),
        ("pulse_next", "Read next_step first. Apply board_material when present. Only send known_material_revision for content already retained. When it contains a tool, copy arguments and fill required_fields from real work. "
         "After a write, use its next result or call pulse_next again. If blocked, follow the instruction before retrying. "
         "Get executable work, saved Task prerequisites in work.prerequisites, work.resume and instructions "
         "in work.reporting. Before editing code, start or resume the Task through pulse_transition and confirm "
         "lifecycle=in_progress with pulse_next. Check pending and confirm completion with pulse_next. "
         "For Ideation and Refinement, copy next_transition.arguments and add its required_fields to call pulse_transition. "
         "For a planning Spec, check precedences and follow validation_report. After validation, use start_execution.arguments when offered. "
         "For blocked Specs use target_type=board with board_blockers.filter_type=spec_dependency_blocked.",
         next_progress, True, False),
        ("pulse_report_progress", "Record a Task checkpoint, criterion results and Spec scenario proof. Criterion results advance the linked requirements in pulse_next. Copy revisions from work.reporting and consult pulse-lite://guides/progress.", report_progress, False, True),
        ("pulse_relation_save", "Record execution precedence with relation_type=precedes, source=prerequisite, target=dependent. "
         "Use the dependent Task revision, or the dependent Spec version and edition. See execution and specification guides for examples. "
         "Link a Ready Story to a Draft Ideation with relation_type=feeds_ideation, operation=add and the Story transition_revision. "
         "To attach a Task to a Spec child, use relation_type=link_task, operation=add, source=Task, target=child and spec_id. "
         "Read the Task with pulse_read target_type=card profile=detail for spec_links.spec_revision, spec_edition and card_revision. "
         "Provide them as expected_revision, expected_edition and expected_card_revision, with a new request_id.", save_relation, False, True),
        ("pulse_criterion_save", "Write a measurable acceptance criterion in Draft. Link it to requirements and disambiguate Task ownership when needed.", save_criterion, False, True),
        ("pulse_scenario_save", "Write a Spec scenario in Draft. Set given, when, then, linked_criteria and the verification_method you can prove. Report results through pulse_report_progress.", save_scenario, False, True),
        ("pulse_requirement_save", "Create or edit a typed requirement in Draft. Use pulse_next.spec_revision. Keep returned IDs for criteria, rules and responsible Tasks. See pulse-lite://guides/specification.", save_requirement, False, True),
        ("pulse_decision_save", "Save a decision in a Draft Spec or a Research Decision in a Draft Refinement. "
         "Use pulse_next for the current revision and pulse-lite://guides/discovery for research examples.",
         save_decision, False, True),
        ("pulse_transition", (
            "Apply a lifecycle action. For an Ideation or Refinement, use action=evaluate from Draft, "
            "then action=record_ambiguity in Evaluating, then action=complete when allowed. "
            "For record_ambiguity, Ideation requires ambiguity_assessment.scope with Domains and Dependencies. "
            "Refinement uses score, summary and findings, with scope omitted. A positive score requires an anchored finding. "
            "Use pulse_next.next_step for the matching command and example. "
            "For a Spec, action=validate previews or submits the unified validation. "
            "Omit validation, request_id and expected_revision to preview. Submit the six evidence-based scores and concrete "
            "findings together. See pulse-lite://guides/specification for scoring anchors and the full request. "
            "For a Task in Validation, submit a Task review using action=review_task with task_validation when pulse_next offers it. "
            "If the client cannot read MCP resources, use pulse_read with target_type=resource and target_id set to that URI."
        ), save_transition, False, True),
        ("pulse_discovery_save", (
            "Create a Topic with kind=topic and patch.name when needed. Create or edit a Story, Ideation or Refinement. Pass the selected board_id, kind, request_id and patch "
            "at the top level. For a new Story, first list Topics and put title, description and topic_id in patch. "
            "To derive a Refinement, put the Done Ideation ID in patch.ideation_id. "
            "For an edit, add entity_id and the current expected_revision."
        ), save_discovery, False, True),
        ("pulse_message_post", "Use mark_mentions_seen only for reviewed IDs. For decisions use message_type=choice, plausible alternatives, one recommended option and allow_free_text=true. "
         "Reuse existing answers. Also post answers or manage your own Card comments.", post_message, False, True),
        ("pulse_spec_save", "Create or edit a Spec, apply a Project Structure batch, use code_evidence_disposition for justified exceptions, or link inherited Code Evidence "
         "to a Spec item. To derive a Draft Spec from a Done Refinement, pass patch.refinement_id. "
         "Use the current Spec revision for edits and a unique request_id for writes.", save_spec, False, True),
        ("pulse_card_save", "Create or edit a Task or Bug. patch.depends_on replaces ALL prerequisites, including clearing them with []. "
         "To add one edge use pulse_relation_save with precedes. Define tests as Spec scenarios with pulse_scenario_save.", save_card, False, True),
        ("pulse_knowledge_search", "Find canonical Knowledge or effective resources with source references. Pass board_id to search a specific board. Omit it to search published digests across your boards.", search_knowledge, True, False),
        ("pulse_knowledge_cypher", "Run a read-only Cypher query on the canonical graph of one accessible board. Use named nodes and explicit hops. See pulse-lite://guides/knowledge for examples.", query_knowledge_cypher, True, False),
        ("pulse_knowledge_propose", "Record a pending Knowledge proposal with verified sources.", propose_knowledge, False, True),
        ("pulse_retire", "Archive, cancel or restore work through the native lifecycle.", retire_work, False, True),
    ):
        if name == "pulse_transition":
            # The committed input contract is the public projection. Validation
            # keeps the fuller accepted schema so cached clients sending retired
            # inputs still pass schema validation.
            accepted_input = _schema(name, "accepted")
            public_input = _public_transition_input(accepted_input)
        else:
            accepted_input = _schema(name, "input")
            public_input = accepted_input
        tool = _LiteTool(
            name=name, description=description,
            parameters=public_input, output_schema=_schema(name, "output"),
            annotations=ToolAnnotations(readOnlyHint=read_only, destructiveHint=not read_only),
        )
        tool._resolve_actor = resolve_actor
        if name in {"pulse_knowledge_search", "pulse_list", "pulse_project_save"}:
            tool._resolve_global_actor = resolve_global_actor
        tool._open_uow = open_uow
        tool._handler = handler
        tool._commit_on_success = commit_on_success
        if name == "pulse_project_save":
            tool._finish_project_create = finish_project_create
        tool._input_validator = Draft202012Validator(accepted_input)
        tool._output_validator = Draft202012Validator(tool.output_schema)
        host.add_tool(tool)
        admission_classes[name] = McpWorkClass.READER if read_only else McpWorkClass.WRITER
    register_operational_resources(host)
    if admission_policy is not None:
        host.add_middleware(_LiteAdmissionMiddleware(
            McpAdmissionController(admission_policy), admission_classes=admission_classes,
        ))
    return host


def build_lite_mcp_asgi_app(
    composition: RuntimeComposition, *, admission_policy: McpAdmissionPolicy | None = None,
    trace_sink: McpTraceSink | None = None,
) -> ASGIApp:
    """Adapt the Lite catalog to the existing request credential and UoW ports."""
    def open_uow(actor: ActorContext) -> AsyncContextManager[PulseUnitOfWork]:
        return resolve_unit_of_work_factory()(actor=actor)

    async def resolve_global_actor() -> ActorContext | None:
        return local_mcp_actor(await get_authenticated_principal_for_mcp())

    async def resolve_board_actor(board_id: str) -> ActorContext | None:
        actor = await resolve_global_actor()
        if actor is None:
            return None
        async with open_uow(actor) as uow:
            return await resolve_granted_board(uow, actor, board_id)

    host = build_lite_mcp_host(
        resolve_board_actor, open_uow, resolve_global_actor=resolve_global_actor,
        admission_policy=admission_policy or McpAdmissionPolicy(),
    )
    install_trace_sink(host, trace_sink)
    app = CommunityApiKeySessionMiddleware(host.http_app(transport="streamable-http"))
    return CommunityMcpRuntimeCompositionMiddleware(app, composition)
