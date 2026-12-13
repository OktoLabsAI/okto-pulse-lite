"""Board-scoped authoring and reads for native project resources."""

from base64 import b64decode
from binascii import Error as Base64Error
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from pydantic import ValidationError

from core.application.knowledge_propagation_projection import project_knowledge_propagation_error
from core.application.use_cases.architecture_crud import (
    CreateArchitectureCommand,
    CreateArchitectureUseCase,
    GetArchitectureDesignCommand,
    GetArchitectureDesignUseCase,
    UpdateArchitectureDesignCommand,
    UpdateArchitectureDesignUseCase,
)
from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, ConflictError, EntityNotFoundError
from core.application.use_cases.mcp_collaboration import McpUploadAttachmentCommand, McpUploadAttachmentUseCase
from core.application.use_cases.mcp_ideation_crud import McpGetIdeationKnowledgeCommand, McpGetIdeationKnowledgeUseCase
from core.application.use_cases.mcp_mockups_copy_lists import (
    McpAddScreenMockupUseCase,
    McpGetCardKnowledgeCommand,
    McpGetCardKnowledgeUseCase,
    McpListScreenMockupsUseCase,
    McpScreenMockupCommand,
    McpUpdateScreenMockupUseCase,
)
from core.application.use_cases.mcp_refinement_crud import McpGetRefinementKnowledgeCommand, McpGetRefinementKnowledgeUseCase
from core.application.use_cases.mutation_permissions import card_requirement, entity_state
from core.application.use_cases.spec_crud import GetSpecKnowledgeCommand, GetSpecKnowledgeUseCase
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import SubjectEditRequiresDraftError
from core.domain.knowledge_governance import KnowledgeGovernanceInvalidMetadata
from core import get_storage_provider
from core.models.schemas import (
    ArchitectureDesignCreate,
    ArchitectureDesignUpdate,
    IdeationKnowledgeCreate,
    IdeationKnowledgeUpdate,
    RefinementKnowledgeCreate,
    RefinementKnowledgeUpdate,
    SpecKnowledgeCreate,
    SpecKnowledgeUpdate,
)
from core.ports.knowledge_propagation import KnowledgePropagationPortError
from core.services.architecture import (
    ArchitecturePayloadValidationError,
    ArchitecturePropagationBlocked,
    ArchitectureVersionConflict,
    ArchitectureWarningAcknowledgementRequired,
)
from core.services.knowledge_governance_projection import serialize_knowledge_base
from core.services.knowledge_propagation import KnowledgePropagationServiceError
from core.application.errors import CardOperationError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _Target, _accessible_board, _target


_KNOWLEDGE_DTOS = {
    "ideation": (IdeationKnowledgeCreate, IdeationKnowledgeUpdate),
    "refinement": (RefinementKnowledgeCreate, RefinementKnowledgeUpdate),
    "spec": (SpecKnowledgeCreate, SpecKnowledgeUpdate),
}
_PERMISSION_SECTIONS = {"knowledge": "knowledge", "diagram": "architecture", "mockup": "mockups", "attachment": "attachments"}
_RESOURCE_SCOPES = {
    "knowledge": frozenset(_KNOWLEDGE_DTOS),
    "diagram": frozenset(_KNOWLEDGE_DTOS),
    "mockup": frozenset({*_KNOWLEDGE_DTOS, "story"}),
    "attachment": frozenset({"card"}),
}
_CARD_SNAPSHOT_KINDS = frozenset({"diagram", "mockup"})
MAX_ATTACHMENT_BYTES = 1024 * 1024
_DIAGRAM_AUTHOR_FIELDS = (
    "id", "title", "diagram_type", "format", "is_conceptual", "connectivity_justifications",
    "adapter_payload", "description", "order_index",
)


@dataclass(frozen=True, slots=True)
class _Resource:
    identity: str
    title: str
    description: str | None
    mime_type: str
    content: Any
    source_version: Any
    metadata: dict

    @property
    def revision(self) -> str:
        return delivery_digest([self.identity, self.title, self.description, self.mime_type,
                                self.content_hash, self.source_version, self.metadata])

    @property
    def content_hash(self) -> str:
        if isinstance(self.content, bytes):
            return sha256(self.content).hexdigest()
        if isinstance(self.content, str):
            return sha256(self.content.encode("utf-8")).hexdigest()
        return delivery_digest(self.content)

    def response(self, *, board_id: str, scope_ref: dict, kind: str) -> dict:
        identity = {"type": kind, "id": self.identity, "scope_ref": scope_ref}
        revision = self.revision
        return {
            "resource": {**identity, "title": self.title, "description": self.description},
            "revision": revision,
            "preview": {
                "content_ref": {**identity, "board_id": board_id, "revision": revision},
                "mime_type": self.mime_type, "hash": self.content_hash,
            },
        }


async def _load_resource(
    target: _Target, kind: str, resource_id: str, actor: ActorContext, uow: CommunityUnitOfWork,
) -> _Resource:
    parent_id, parent_type = target.entity.id, target.native_kind
    await require_all(actor, PermissionRequirement(f"{parent_type}.{_PERMISSION_SECTIONS[kind]}.read"),
                      uow=uow, board_id=target.board.id)
    if kind == "knowledge":
        record = await getattr(uow.services, f"{parent_type}_knowledge").get_knowledge(resource_id)
        if record is None or getattr(record, f"{parent_type}_id") != parent_id:
            raise EntityNotFoundError("resource", resource_id)
        return _Resource(
            record.id, record.title, record.description, record.mime_type, record.content,
            record.updated_at.isoformat(), {"governance": getattr(record, "governance_metadata", None)},
        )
    if kind == "diagram":
        result = await GetArchitectureDesignUseCase().execute(
            GetArchitectureDesignCommand(resource_id, include_payloads=True, board_id=target.board.id),
            actor=actor, uow=uow,
        )
        design = result.response
        if design.parent_type != parent_type or design.parent_id != parent_id:
            raise EntityNotFoundError("resource", resource_id)
        diagrams = [
            diagram.model_dump(mode="json", include=set(_DIAGRAM_AUTHOR_FIELDS), exclude_none=True)
            for diagram in design.diagrams
        ]
        return _Resource(design.id, design.title, design.global_description, "application/json", diagrams, design.version, {})

    if kind == "attachment":
        attachment = await uow.services.attachments.get_attachment(resource_id)
        if attachment is None or attachment.card_id != parent_id:
            raise EntityNotFoundError("resource", resource_id)
        if attachment.size > MAX_ATTACHMENT_BYTES:
            raise LiteToolError("UNSUPPORTED_ACTION", "attachment_exceeds_mcp_limit", "Use the native attachment download for this file.")
        try:
            storage = get_storage_provider()
            stat = await storage.stat(attachment.path)
            if stat.size != attachment.size:
                raise LiteToolError("STORE_INCOMPATIBLE", "attachment_size_mismatch", "The attachment size differs from its catalog record.")
            content = await storage.load(attachment.path)
        except FileNotFoundError as exc:
            raise EntityNotFoundError("resource", resource_id) from exc
        return _Resource(attachment.id, attachment.original_filename, None, attachment.mime_type, content,
                         attachment.size, {})

    screen = next((item for item in (target.entity.screen_mockups or []) if item.get("id") == resource_id), None)
    if screen is None:
        raise EntityNotFoundError("resource", resource_id)
    return _Resource(resource_id, screen["title"], screen.get("description"), "text/html", screen.get("html_content", ""),
                     target.revision, screen)


async def _save_knowledge(target: _Target, resource_id: str | None, fields: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> str:
    service = getattr(uow.services, f"{target.native_kind}_knowledge")
    create, update = _KNOWLEDGE_DTOS[target.native_kind]
    if resource_id is None:
        record = await service.create_knowledge(target.entity.id, actor.actor_id, create(**fields))
    else:
        record = await service.update_knowledge(resource_id, update(**fields))
    if record is None:
        raise EntityNotFoundError("resource", resource_id or target.entity.id)
    return record.id


async def _save_diagram(
    target: _Target, current: _Resource | None, fields: dict, actor: ActorContext, uow: CommunityUnitOfWork,
) -> str:
    if "content" in fields:
        fields["diagrams"] = fields.pop("content")
    if current is None:
        result = await CreateArchitectureUseCase().execute(
            CreateArchitectureCommand(target.native_kind, target.entity.id, ArchitectureDesignCreate(**fields), target.board.id),
            actor=actor, uow=uow, commit_changes=False,
        )
    else:
        result = await UpdateArchitectureDesignUseCase().execute(
            UpdateArchitectureDesignCommand(
                current.identity, ArchitectureDesignUpdate(expected_version=current.source_version, **fields), target.board.id,
            ),
            actor=actor, uow=uow, commit_changes=False,
        )
    return result.response.id


async def _save_mockup(
    target: _Target, resource_id: str | None, fields: dict, actor: ActorContext, uow: CommunityUnitOfWork,
) -> tuple[str, dict]:
    if "content" in fields:
        fields["html_content"] = fields.pop("content")
    create = resource_id is None
    use_case = McpAddScreenMockupUseCase() if create else McpUpdateScreenMockupUseCase()
    command = McpScreenMockupCommand(target.board.id, target.entity.id, target.native_kind, screen_id=resource_id or "", **fields)
    result = (await use_case.execute(command, actor=actor, uow=uow, commit_changes=False)).payload
    if "screen" not in result:
        raise LiteToolError(
            "POLICY_BLOCKED", result.get("code", "mockup_rejected"),
            result.get("message", "The native design system gate rejected the mockup."),
            details=result.get("details"),
        )
    return result["screen"]["id"], result["design_system_gate"]


def _resource_error(error: ValueError) -> LiteToolError:
    if isinstance(error, KnowledgeGovernanceInvalidMetadata):
        return LiteToolError(
            "VALIDATION_ERROR",
            error.code,
            "Knowledge governance metadata failed validation.",
            details={"issues": error.to_error_dict()["issues"]},
        )
    if isinstance(error, SubjectEditRequiresDraftError):
        return LiteToolError("POLICY_BLOCKED", "subject_edit_requires_draft", "Edit this resource while its parent is in Draft.")
    if isinstance(error, ArchitectureWarningAcknowledgementRequired):
        return LiteToolError("POLICY_BLOCKED", "architecture_warning_acknowledgement_required", "Review and acknowledge the architecture warnings before saving.")
    reason = "invalid_resource_payload" if isinstance(error, (ValidationError, ArchitecturePayloadValidationError)) else "resource_save_rejected"
    return LiteToolError("VALIDATION_ERROR", reason, "The native resource writer rejected the submitted content.")


async def _save_attachment(target: _Target, fields: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> str:
    content = fields.pop("content")
    if not isinstance(content, bytes):
        try:
            content = b64decode(content, validate=True)
        except (Base64Error, ValueError) as exc:
            raise LiteToolError("VALIDATION_ERROR", "invalid_base64", "Supply attachment content as base64.") from exc
    if not 0 < len(content) <= MAX_ATTACHMENT_BYTES:
        raise LiteToolError("VALIDATION_ERROR", "attachment_size_invalid", "Supply a file with at most 1 MiB of content.")
    command = McpUploadAttachmentCommand(
        target.board.id, target.entity.id, fields["filename"], content, fields["mime_type"],
    )
    result = (await McpUploadAttachmentUseCase().execute(
        command, actor=actor, uow=uow, stage_upload=uow.stage_attachment_upload,
    )).payload
    if "attachment" not in result:
        reason = result.get("code")
        if reason:
            raise LiteToolError("VALIDATION_ERROR", reason, "The native attachment writer could not store the file.")
        raise EntityNotFoundError("card", target.entity.id)
    return result["attachment"]["id"]


async def _resource_target(
    board_id: str, scope_ref: dict, kind: str, actor: ActorContext, uow: CommunityUnitOfWork, *, board=None,
    include_archived: bool = False, read_card_snapshot: bool = False,
) -> _Target:
    target = await _target(
        board_id, scope_ref["type"], scope_ref["id"], actor, uow, board=board, include_archived=include_archived,
    )
    is_readable_snapshot = read_card_snapshot and target.native_kind == "card" and kind in _CARD_SNAPSHOT_KINDS
    if target.native_kind not in _RESOURCE_SCOPES[kind] and not is_readable_snapshot:
        raise LiteToolError("UNSUPPORTED_ACTION", "resource_scope_unsupported", "Use a supported parent for this resource.")
    return target


async def read_resource(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_consistent_read()
    board_id, scope_ref, kind = arguments["board_id"], arguments["scope_ref"], arguments["resource_type"]
    target = await _resource_target(board_id, scope_ref, kind, actor, uow, read_card_snapshot=True)
    item = await _load_resource(target, kind, arguments["target_id"], actor, uow)
    result = item.response(board_id=board_id, scope_ref=scope_ref, kind=kind)
    return {"result": result, "revision": item.revision, "provenance": [scope_ref]}


async def list_native_mockups(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_consistent_read()
    board_id, filters = arguments["board_id"], arguments["filter"]
    await _accessible_board(board_id, actor, uow)
    command = McpScreenMockupCommand(
        board_id, filters["parent_id"], filters["parent_type"], screen_type=filters.get("screen_type", ""),
        offset=arguments.get("offset", 0), limit=arguments.get("limit", 50),
        include_content=filters.get("include_content", False),
    )
    result = (await McpListScreenMockupsUseCase().execute(command, actor=actor, uow=uow)).payload
    return {
        "items": result["screens"], "total_hint": result["total"], "next_cursor": None,
        "mockup_page": {field: result[field] for field in ("entity_type", "entity_id", "offset", "limit")},
    }


@asynccontextmanager
async def knowledge_read_scope(
    board_id: str, kind: str, actor: ActorContext, uow: CommunityUnitOfWork,
) -> AsyncIterator[None]:
    await uow.begin_consistent_read()
    await _accessible_board(board_id, actor, uow)
    permission = "card.entity.read" if kind == "card" else f"{kind}.knowledge.read"
    await require_all(actor, PermissionRequirement(permission), uow=uow, board_id=board_id)
    try:
        yield
    except KnowledgeGovernanceInvalidMetadata as exc:
        raise LiteToolError(
            "STORE_INCOMPATIBLE", exc.code, "Stored Knowledge governance metadata is invalid.",
            details={"issues": exc.to_error_dict()["issues"]},
        ) from exc
    except (KnowledgePropagationPortError, KnowledgePropagationServiceError) as exc:
        error = project_knowledge_propagation_error(exc)
        retryable = error["retryable"] is True
        raise LiteToolError(
            "CONFLICT" if retryable else "STORE_INCOMPATIBLE",
            exc.code, "The effective Knowledge source is unavailable.", retryable=retryable,
        ) from exc


async def read_knowledge_detail(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id, scope, knowledge_id = arguments["board_id"], arguments["scope_ref"], arguments["target_id"]
    kind, parent_id = scope["type"], scope["id"]
    async with knowledge_read_scope(board_id, kind, actor, uow):
        if kind == "card":
            found = await McpGetCardKnowledgeUseCase().execute(
                McpGetCardKnowledgeCommand(board_id, parent_id, knowledge_id), actor=actor, uow=uow,
            )
            result = found.payload["knowledge"]
        elif kind == "spec":
            found = await GetSpecKnowledgeUseCase().execute(
                GetSpecKnowledgeCommand(parent_id, knowledge_id), actor=actor, uow=uow,
            )
            result = serialize_knowledge_base(found.knowledge)
        else:
            if kind == "ideation":
                found = await McpGetIdeationKnowledgeUseCase().execute(
                    McpGetIdeationKnowledgeCommand(parent_id, board_id, knowledge_id), actor=actor, uow=uow,
                )
            else:
                found = await McpGetRefinementKnowledgeUseCase().execute(
                    McpGetRefinementKnowledgeCommand(parent_id, board_id, knowledge_id), actor=actor, uow=uow,
                )
            if found.kb_not_found:
                raise EntityNotFoundError("resource", knowledge_id)
            result = serialize_knowledge_base(found.kb)
    return {"profile": "knowledge", "result": result, "revision": delivery_digest(result), "provenance": [scope]}


async def save_resource(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    if arguments["resource_type"] in {"diagram_preview", "mockup_annotation", "copy_mockups", "copy_answers"}:
        return await _material_action(arguments, actor, uow)
    if arguments["resource_type"] == "code_evidence":
        from pulse_lite.inbound.lite_mcp_evidence import save_proof
        return await save_proof(arguments, actor, uow)
    board_id, scope_ref, kind = arguments["board_id"], arguments["scope_ref"], arguments["resource_type"]
    board = await _accessible_board(board_id, actor, uow)
    target = await _resource_target(board_id, scope_ref, kind, actor, uow, board=board, include_archived=True)
    resource_id = arguments.get("resource_id")
    section = f"{target.native_kind}.{_PERMISSION_SECTIONS[kind]}"
    operation = "edit" if resource_id and kind in {"diagram", "mockup"} else "create"
    writer = (
        card_requirement("card.attachments.upload", state=entity_state(target.entity))
        if kind == "attachment" else PermissionRequirement(f"{section}.{operation}")
    )
    await require_all(actor, PermissionRequirement(f"{section}.read"), writer, uow=uow, board_id=board_id)
    receipt = {
        "actor": actor, "board_id": board_id, "operation": "pulse_resource_save",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**receipt)
    if replay is not None:
        return replay
    if target.entity.archived:
        raise EntityNotFoundError(scope_ref["type"], scope_ref["id"])
    if target.spec is not None and target.spec.archived:
        raise EntityNotFoundError("spec", target.spec.id)
    current = await _load_resource(target, kind, resource_id, actor, uow) if resource_id else None
    if current is not None and current.revision != arguments["expected_revision"]:
        raise LiteMutationConflict("resource_revision_changed")

    fields = dict(arguments.get("patch", {}))
    if "content_ref" in arguments:
        ref = arguments["content_ref"]
        if ref["board_id"] != board_id or ref["type"] != kind:
            raise EntityNotFoundError("resource", ref["id"])
        source = await _resource_target(board_id, ref["scope_ref"], kind, actor, uow, board=board)
        source_resource = await _load_resource(source, kind, ref["id"], actor, uow)
        if source_resource.revision != ref["revision"]:
            raise LiteMutationConflict("resource_source_revision_changed")
        content = source_resource.content
        if kind == "diagram" and ref["id"] != resource_id:
            content = [{key: value for key, value in item.items() if key != "id"} for item in content]
        fields["content"] = content
    elif "content" in arguments:
        fields["content"] = arguments["content"]

    design_system_gate = None
    try:
        if kind == "knowledge":
            identity = await _save_knowledge(target, resource_id, fields, actor, uow)
        elif kind == "diagram":
            identity = await _save_diagram(target, current, fields, actor, uow)
        elif kind == "mockup":
            identity, design_system_gate = await _save_mockup(target, resource_id, fields, actor, uow)
        else:
            identity = await _save_attachment(target, fields, actor, uow)
        await uow.prepare_mutation_result()
    except LiteToolError:
        raise
    except ArchitectureVersionConflict as exc:
        raise LiteMutationConflict("resource_revision_changed") from exc
    except (ConflictError, CardOperationError, ArchitecturePropagationBlocked) as exc:
        raise LiteToolError("POLICY_BLOCKED", "resource_write_blocked", "The native resource policy blocked this write.") from exc
    except ValueError as exc:
        raise _resource_error(exc) from exc

    target = await _resource_target(board_id, scope_ref, kind, actor, uow, board=board)
    item = await _load_resource(target, kind, identity, actor, uow)
    result = item.response(board_id=board_id, scope_ref=scope_ref, kind=kind)
    if design_system_gate is not None:
        result["design_system_gate"] = design_system_gate
    uow.lite_progress.remember(**receipt, response=result)
    return result


async def _material_action(arguments, actor, uow):
    from core.application.use_cases import mcp_mockups_copy_lists as material
    from core.services.architecture_mermaid import mermaid_syntax_issues

    board_id, kind = arguments["board_id"], arguments["resource_type"]
    board = await _accessible_board(board_id, actor, uow)
    if kind == "diagram_preview":
        import asyncio
        issues = await asyncio.to_thread(mermaid_syntax_issues, [("diagram", arguments["mermaid"])])
        return {"operation": kind, "result": {"issues": issues, "valid": not issues},
                "instruction": "Correct the listed syntax issues." if issues else "Syntax passed. Save with resource_type=diagram."}
    key = dict(actor=actor, board_id=board_id, operation="pulse_resource_save",
               request_id=arguments["request_id"], request_digest=delivery_digest(arguments))
    if kind == "mockup_annotation":
        scope = arguments["scope_ref"]
        parent = await _resource_target(board_id, scope, "mockup", actor, uow, board=board)
        await require_all(actor, PermissionRequirement(f"{parent.native_kind}.mockups.annotate"),
                          PermissionRequirement(f"{parent.native_kind}.mockups.read"), uow=uow, board_id=board_id)
        if prior := await uow.lite_progress.recall(**key):
            return prior
        screen = await _load_resource(parent, "mockup", arguments["resource_id"], actor, uow)
        if screen.revision != arguments["expected_revision"]:
            raise LiteMutationConflict("resource_revision_changed")
        if parent.native_kind != "story" and parent.status != "draft":
            raise LiteToolError("POLICY_BLOCKED", "draft_required", "Review the parent status before annotating.")
        command = material.McpScreenMockupCommand(board_id, parent.entity.id, parent.native_kind,
                                                  screen_id=screen.identity, text=arguments["text"])
        handler = material.McpAnnotateMockupUseCase()
    else:
        spec = await _target(board_id, "spec", arguments["spec_id"], actor, uow, board=board)
        task = await _target(board_id, "task", arguments["card_id"], actor, uow, board=board)
        if task.entity.spec_id != spec.entity.id:
            raise EntityNotFoundError("task", arguments["card_id"])
        section = "qa" if kind == "copy_answers" else "mockups"
        await require_all(actor, PermissionRequirement(f"spec.{section}.read"),
                          card_requirement(f"card.copy_from_spec.{section}", state=entity_state(task.entity)),
                          uow=uow, board_id=board_id)
        if prior := await uow.lite_progress.recall(**key):
            return prior
        if spec.revision != arguments["expected_spec_revision"] or task.revision != arguments["expected_card_revision"]:
            raise LiteMutationConflict("copy_source_or_task_changed")
        if kind == "copy_answers":
            command = material.McpCopyQaToCardCommand(board_id, spec.entity.id, task.entity.id)
            handler = material.McpCopyQaToCardUseCase()
        else:
            command = material.McpCopyMockupsToCardCommand(board_id, spec.entity.id, task.entity.id, arguments["screen_ids"])
            handler = material.McpCopyMockupsToCardUseCase()
    result = await handler.execute(command, actor=actor, uow=uow, commit_changes=False)
    payload = result.to_payload() if kind == "copy_mockups" else result.payload
    response = {"operation": kind, "result": payload, "instruction": "Read the destination again to verify its current revision."}
    uow.lite_progress.remember(**key, response=response)
    return response
