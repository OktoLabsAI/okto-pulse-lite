"""Draft the R5 transport contracts from the frozen application schemas."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from core.application.use_cases.mcp_mockups_copy_lists import QA_STATUS_VALUES
from core.services.ambiguity_assessment import AmbiguityGateReason
from lite_baseline_inventory import ROOT, write_json
from lite_baseline_matrix import (
    AGENT_ACTIVITY_FIELD_EVIDENCE,
    AGENT_ACTIVITY_FIELD_TOOLS,
    ALLOWED_TRANSITIONS_TRANSPORT_TEST,
    ARCHITECTURE_MOCKUP_FIELD_EVIDENCE,
    ARCHITECTURE_MOCKUP_FIELD_TOOLS,
    AUTHORING_RETIREMENT_EVIDENCE,
    AUTHORING_RETIREMENT_ROUTES,
    SPEC_CHILD_AUTHORING_EVIDENCE,
    SPEC_CHILD_AUTHORING_TOOLS,
    BOARD_BLOCKERS_TRANSPORT_TEST,
    BOARD_DIRECTORY_TRANSPORT_TEST,
    BOARD_ENTITY_LIST_TRANSPORT_TEST,
    BOARD_OVERVIEW_TRANSPORT_TEST,
    CONVERSATION_EVIDENCE,
    CONVERSATION_TOOLS,
    CARD_AUTHORING_EVIDENCE,
    CARD_AUTHORING_TOOLS,
    EXECUTION_FIELD_EVIDENCE,
    EXECUTION_FIELD_TOOLS,
    CODE_TRACEABILITY_FIELD_EVIDENCE,
    CODE_TRACEABILITY_TRANSPORT_EVIDENCE,
    COLLABORATION_FIELD_EVIDENCE,
    COLLABORATION_FIELD_TOOLS,
    CONSOLIDATION_FIELD_EVIDENCE,
    CONSOLIDATION_REST,
    KG_QUERY_FIELD_EVIDENCE,
    KG_QUERY_FIELD_TOOLS,
    KG_COGNITIVE_FIELD_EVIDENCE,
    KG_COGNITIVE_FIELD_TOOLS,
    KG_NATIVE_QUERY_FIELD_EVIDENCE,
    KG_NATIVE_QUERY_REST,
    STRUCTURED_SPEC_FIELD_EVIDENCE,
    STRUCTURED_SPEC_FIELD_TOOLS,
    PLANNING_FIELD_EVIDENCE,
    PLANNING_FIELD_TOOLS,
    CARD_CONTEXT_TRANSPORT_TEST,
    CARD_KNOWLEDGE_ASSIGNMENTS_ROUTES,
    KNOWLEDGE_DETAIL_TOOLS,
    KNOWLEDGE_DETAIL_TRANSPORT_TEST,
    KNOWLEDGE_LIST_TRANSPORT_TEST,
    CARD_READ_TRANSPORT_TEST,
    CHECKLIST_TRANSPORT_EVIDENCE,
    DELIVERY_REST_TRANSPORT_TEST,
    DESIGN_SYSTEM_TRANSPORT_TEST,
    GUIDELINE_FIELD_EVIDENCE,
    GUIDELINE_FIELD_TOOLS,
    WAIVER_REST_CONTRACT_EVIDENCE,
    LIFECYCLE_MOVE_KINDS,
    LIFECYCLE_TRANSPORT_TEST,
    NATIVE_DELETION_TRANSPORT_TEST,
    NATIVE_SPEC_REQUIREMENT_LISTS,
    PLANNING_CONTEXT_TRANSPORT_TEST,
    PLANNING_HISTORY_TOOLS,
    PLANNING_HISTORY_TRANSPORT_TEST,
    PLANNING_SNAPSHOT_KINDS,
    QUALITY_TRANSPORT_TEST,
    SCENARIO_TRANSPORT_TEST,
    SPEC_EVALUATION_TRANSPORT_TEST,
    SPEC_COLLECTION_TRANSPORT_TEST,
    SPEC_DETAIL_TRANSPORT_TEST,
    TASK_LINK_REST_ROUTES,
    TASK_LINK_TRANSPORT_TEST,
    TOPIC_DISCUSSION_TRANSPORT_TEST,
    TRACEABILITY_REST_ROUTES,
    TRACEABILITY_TRANSPORT_TEST,
    FORMAL_RECEIPT_REMOVAL_EVIDENCE,
    MCP_GROUPS,
    VALIDATION_TRANSPORT_TEST,
    VERIFIED_FORMAL_REMOVALS,
    VERIFIED_REST_DESTINATIONS,
    read_csv,
    read_json,
)
from core.domain.enums import CardPriority, CardStatus, IdeationStatus, RefinementStatus, SpecStatus, StoryStatus
from core.domain.code_traceability import CodeEvidenceDispositionKind, CodeEvidenceSpecRelationType, SpecEntityType
from core.domain.guideline_policy import GUIDELINE_ID_MAX_LENGTH, GUIDELINE_REVISION_ID_MAX_LENGTH, POLICY_IMPACT_RECEIPT_ID_MAX_LENGTH
from core.domain.spec_dependency import SPEC_DEPENDENCY_REMOVAL_REASON_MAX_LENGTH
from core.domain.test_scenarios import VALID_SCENARIO_TYPES
from core.mcp.filters import ALLOWED_FILTERS_BY_BOARD
from core.ports.application_persistence import PAGE_LIMIT_MAX, PAGE_OFFSET_MAX
from pulse_lite.inbound.physical_identity import COMMUNITY_BOARD_ID_MAX_LENGTH


INVENTORY = ROOT / "inventory"
CONTRACTS = ROOT / "contracts"
DRAFT = "https://json-schema.org/draft/2020-12/schema"
COMPONENT_REF = "#/components/schemas/"
DEFINITION_REF = "#/$defs/"

DEFAULT_BOARD_CONFIG_EVIDENCE = "inventory/r5-default-board-administration-verification.json"
RESOURCE_GATE_EVIDENCE = "inventory/r5-resource-gate-rest-verification.json"
ARCHITECTURE_COPY_EVIDENCE = "inventory/r5-architecture-copy-rest-verification.json"
ARCHITECTURE_CONTRACT_EVIDENCE = "inventory/r5-architecture-contract-preservation.json"
KG_JSONLD_EXPORT_EVIDENCE = "inventory/r5-kg-jsonld-export-verification.json"
KG_RELATED_CONTEXT_EVIDENCE = "inventory/r5-kg-related-context-verification.json"
KG_CONTRADICTIONS_AND_SCHEMA_EVIDENCE = "inventory/r5-kg-contradictions-schema-preservation.json"
KG_LEARNING_AND_READINESS_LIST_EVIDENCE = "inventory/r5-kg-learning-capture-readiness-list.json"
KG_HEALTH_PROFILE_EVIDENCE = "inventory/r5-kg-health-profiles.json"
KG_COGNITIVE_PENDING_LIST_EVIDENCE = "inventory/r5-kg-cognitive-pending-list.json"
SPEC_DEPENDENCY_REST_EVIDENCE = "inventory/r5-spec-dependency-rest.json"
CARD_DEPENDENCY_READ_EVIDENCE = "inventory/r5-card-dependency-read-rest.json"
KNOWLEDGE_RESOURCES_EVIDENCE = "inventory/r5-knowledge-resources-verification.json"
DISCOVERY_DETAIL_EVIDENCE = "inventory/r5-a1-lineage-verification.json"
KG_COGNITIVE_READINESS_EVIDENCE = "inventory/r5-kg-cognitive-readiness-evaluation.json"
DEFAULT_BOARD_AUTH_CONTEXT = (
    "Native MCP authentication context. The global REST catalogue uses the local operator principal."
)
RESOURCE_GATE_SCOPE_FIELDS = {
    "board_id": "required query.board_id",
    "entity_type": "path.entity_type, limited to ideation, refinement, spec or card",
    "entity_id": "path.entity_id within the named board",
}
SPEC_READ_SCOPE = {
    "board_id": "path.board_id within the accessible Board",
    "spec_id": "path.spec_id within the named Board",
    "offset": "query.offset defaults to 0",
    "limit": "query.limit defaults to 25 and accepts 1 to 100",
}
ARCHITECTURE_CANDIDATE_DETAIL_FIELDS = {
    "candidate_id": "query.candidate_id paired with source_digest for detail. Omit both to list",
    "source_digest": "query.source_digest paired with candidate_id. A stale digest returns HTTP 409",
}
LEARNING_CAPTURE_READ_SCOPE = {
    "board_id": "required query.board_id within the authorized Board",
    "bug_id": "path.bug_id with the native Bug and Board binding",
}

SPEC_DEPENDENCY_SCOPE = {
    "board_id": "path.board_id within the accessible Board",
    "spec_id": "path.spec_id, the subject Spec on that Board",
}
SPEC_DEPENDENCY_MUTATION_FIELDS = {
    "expected_spec_version": "body.expected_spec_version under the native concurrency fence",
    "expected_spec_edition": "body.expected_spec_edition under the native concurrency fence",
    "idempotency_key": "body.idempotency_key, partitioned by Board and authenticated actor ID and type",
}

CHECKLIST_EXECUTION_SCOPE = {
    "board_id": "path.board_id within the accessible Board",
    "spec_id": "path.spec_id within that Board",
    "spec_edition": "body.spec_edition for the frozen Spec edition",
    "expected_spec_version": "body.expected_spec_version for the native version fence",
}
CHECKLIST_REST_FIELDS = {
    "get_checklist_binding": {
        "board_id": "path.board_id. The Board binding route uses target_type=spec and phase=spec_validation",
        "spec_id": "when supplied, path.spec_id on checklist-state. Read binding from its response",
    },
    "start_checklist_execution": {
        **CHECKLIST_EXECUTION_SCOPE,
        "binding_version": "body.binding_version for the effective Spec binding",
    },
    "submit_checklist_execution": {
        **CHECKLIST_EXECUTION_SCOPE,
        "execution_id": "path.execution_id and matching body.execution_id",
        "item_results": "body.item_results with all ten native item IDs, outcomes, anchors and rationales",
    },
    "get_checklist_receipt": {
        "board_id": "path.board_id within the accessible Board",
        "receipt_id": "path.receipt_id under that Board",
    },
}


SPEC_EVALUATION_INPUT_FIELDS = (
    "breakdown_completeness", "breakdown_justification", "granularity", "granularity_justification",
    "dependency_coherence", "dependency_justification", "test_coverage_quality", "test_coverage_justification",
    "overall_score", "overall_justification", "recommendation",
)

SPEC_EVALUATION_LITE_FIELDS = {
    "get_spec_evaluation": {"board_id": "board_id", "spec_id": "target_id", "evaluation_id": "evaluation_id"},
    "list_spec_evaluations": {
        "board_id": "board_id", "spec_id": "target_id", "view": "view", "offset": "offset", "limit": "limit",
    },
    "submit_spec_evaluation": {
        "board_id": "board_id", "spec_id": "entity_ref.id", **{field: f"evaluation.{field}" for field in SPEC_EVALUATION_INPUT_FIELDS},
    },
    "delete_spec_evaluation": {"board_id": "board_id", "spec_id": "entity_ref.id", "evaluation_id": "evaluation_id"},
}

PLANNING_CONTEXT_LITE_FIELDS = {
    f"get_{kind}_context": {
        "board_id": "board_id", f"{kind}_id": "target_id",
        **{field: f"context.{field}" for field in (
            "profile", "include_knowledge", "include_mockups", "include_qa", "include_architecture",
        )},
        **({"include_superseded": "context.include_superseded"} if kind == "spec" else {}),
    }
    for kind in ("ideation", "refinement", "spec")
}

CARD_CONTEXT_LITE_FIELDS = {
    "board_id": "board_id", "card_id": "target_id",
    **{field: f"context.{field}" for field in (
        "profile", "context_scope", "include_knowledge", "include_mockups", "include_qa", "include_comments",
        "include_architecture", "include_superseded",
    )},
}

ALLOWED_TRANSITIONS_LITE_FIELDS = {
    "board_id": "board_id", "entity_type": "target_type", "entity_id": "target_id",
    "current_status": "current_status",
}

CARD_READ_LITE_FIELDS = {
    "get_card": {"board_id": "board_id", "card_id": "target_id"},
    "list_cards_by_status": {
        "board_id": "board_id", "status": "filter.status", "spec_id": "filter.parent_id",
        "priority": "filter.priority", "assignee_id": "filter.assignee_id",
        "include_archived": "filter.include_archived", "offset": "offset", "limit": "limit",
    },
}

BOARD_ENTITY_LIST_FIELDS = {
    "board_id": "board_id", "entity_type": "entity_type", "filters": "filter", "offset": "offset", "limit": "limit",
}

BOARD_OVERVIEW_FIELDS = {"board_id": "board_id", "include": "include"}
BOARD_OVERVIEW_COLLECTIONS = ("ideations", "specs", "cards", "agents")

SPEC_COLLECTION_LITE_FIELDS = {
    name: {"board_id": "board_id", "spec_id": "filter.parent_id", "include_inactive": "filter.include_inactive"}
    for name in NATIVE_SPEC_REQUIREMENT_LISTS
}
SPEC_COLLECTION_LITE_FIELDS["list_test_scenarios"] = {
    "board_id": "board_id", "spec_id": "filter.parent_id", "status": "filter.status",
    "scenario_type": "filter.scenario_type", "linked": "filter.linked", "offset": "offset", "limit": "limit",
}

DELIVERY_REST_FIELDS = {
    "get_delivery_evidence": {
        field: f"query.{field}" for field in (
            "card_id", "cursor", "record_id", "limit", "view", "edition", "phase", "issue_id", "snapshot_id",
        )
    },
    "record_delivery_evidence": {"card_id": "path.card_id", "evidence": "entire Card-scoped request body"},
    "get_delivery_readiness_summary": {},
    "get_persisted_delivery_readiness": {
        field: f"query.{field}" for field in ("card_id", "unit_limit", "cursor")
    },
    "requeue_persisted_delivery_readiness": {
        field: f"body.{field}" for field in ("edition", "expected_target_revision", "idempotency_key", "reason")
    },
    "get_decision_reviews": {},
    "record_decision_reviews": {"review": "entire Decision review request body"},
}

CARD_MOVE_REPORT_FIELDS = (
    "conclusion", "completeness", "completeness_justification", "drift", "drift_justification",
    "impact_evidence", "delivery_selection", "learning_submission",
)
CARD_MOVE_REPORT_MAPPING = {
    **{field: f"body.{field}" for field in CARD_MOVE_REPORT_FIELDS},
    "conclusion": "body.conclusion with actual newline characters; omit the empty legacy value",
    "completeness": "body.completeness; omit the negative legacy sentinel",
    "completeness_justification": "body.completeness_justification; omit the empty legacy value",
    "drift": "body.drift; omit the negative legacy sentinel",
    "drift_justification": "body.drift_justification; omit the empty legacy value",
}
LIFECYCLE_REST_FIELDS = {
    f"move_{kind}": {
        "board_id": f"resolved from the authorized {kind}; check that it matches the source Board",
        f"{kind}_id": f"path.{kind}_id",
        "status": "body.status; subject to the native lifecycle registry",
        **({"cancellation_reason": "body.cancellation_reason; omit the empty legacy value"} if kind != "story" else {}),
        **({"position": "body.position; omit a negative legacy value to use default placement",
            **CARD_MOVE_REPORT_MAPPING} if kind == "card" else {}),
    } for kind in LIFECYCLE_MOVE_KINDS
}
LIFECYCLE_REST_FIELDS["evaluate_ideation"] = {
    "board_id": "resolved from the authorized Ideation; check that it matches the source Board",
    "ideation_id": "path.ideation_id",
    **{
        dimension: f"body.{dimension}; omit the empty legacy value"
        for dimension in ("domains", "ambiguity", "dependencies")
    },
    **{
        f"{dimension}_justification": (
            f"body.{dimension}_justification with actual newline characters; omit the empty legacy value"
        )
        for dimension in ("domains", "ambiguity", "dependencies")
    },
}
LIFECYCLE_LITE_FIELDS = {
    f"move_{kind}": {
        "board_id": "board_id",
        f"{kind}_id": (
            "entity_ref.id with entity_ref.type matching the Task, Test or Bug"
            if kind == "card" else f"entity_ref.id with entity_ref.type={kind}"
        ),
        "status": "choose action from the current state and desired status; use REST for explicit status",
        **({"cancellation_reason": "reason on cancel"} if kind != "story" else {}),
        **({
            **{field: f"report.{field} on validate or complete" for field in CARD_MOVE_REPORT_FIELDS},
            "position": "REST only",
        } if kind == "card" else {}),
    } for kind in LIFECYCLE_MOVE_KINDS
}

SPEC_VALIDATION_CYCLE_FIELDS = ("include_previous", "offset", "limit", "include_planning")
TASK_VALIDATION_SUBMIT_FIELDS = (
    "expected_subject_version", "idempotency_key", "confidence", "confidence_justification",
    "estimated_completeness", "completeness_justification", "estimated_drift", "drift_justification",
    "general_justification", "recommendation", "learning_capture",
)
VALIDATION_REST_FIELDS = {
    "get_spec_validation_cycle": {
        "board_id": "resolved from the authorized Spec",
        "spec_id": "path.subject_id",
        **{field: f"query.{field}" for field in SPEC_VALIDATION_CYCLE_FIELDS},
    },
    "list_spec_validations": {
        "board_id": "resolved from the authorized Spec",
        "spec_id": "path.spec_id",
        **{field: f"query.{field}" for field in ("limit", "offset", "lifecycle_state")},
    },
    "get_task_validation": {
        "board_id": "resolved from the authorized Card",
        "card_id": "path.card_id",
        "validation_id": "path.validation_id",
    },
    "list_task_validations": {
        "board_id": "resolved from the authorized Card",
        "card_id": "path.card_id",
    },
    "submit_task_validation": {
        "board_id": "resolved from the authorized Card",
        "card_id": "path.card_id",
        **{field: f"body.{field}" for field in TASK_VALIDATION_SUBMIT_FIELDS},
    },
}
VALIDATION_LITE_FIELDS = {
    "get_spec_validation_cycle": {
        "board_id": "board_id",
        "spec_id": "target_id with target_type=spec",
        **{field: f"validation_cycle.{field}" for field in SPEC_VALIDATION_CYCLE_FIELDS},
    },
    "get_task_validation": {
        "board_id": "board_id",
        "card_id": "target_id with the matching Task, Test or Bug target_type",
        "validation_id": "validation_id",
    },
}
QUALITY_REST_FIELDS = {
    "get_requirement_lint_preflight": {
        "board_id": "resolved from the authorized Spec",
        "spec_id": "path.spec_id",
    },
    "record_requirement_lint": {
        "board_id": "resolved from the authorized Spec",
        "spec_id": "path.spec_id",
        **{name: f"body.{name}" for name in (
            "idempotency_key", "expected_subject_version", "expected_subject_edition",
            "expected_head_revision", "ruleset_digest",
        )},
        **{name: f"body.assessment.{name}" for name in ("score", "summary", "findings", "evaluated_rule_count")},
    },
    "get_quality_assessment_receipt": {
        "board_id": "resolved from the authorized receipt subject",
        "receipt_id": "path.receipt_id",
    },
    "set_ideation_ambiguity_gate_skip": {
        "board_id": "resolved from the authorized Ideation",
        "ideation_id": "path.ideation_id",
        "skip_ambiguity_gate": "body.skip_ambiguity_gate submitted by the operator",
    },
    "get_publish_health": {},
}
QUALITY_REQUIRED_REST_FIELDS = {
    "get_requirement_lint_preflight": {
        "query.assessment_kind": "requirement_lint on the quality-assessments alias",
    },
    "record_requirement_lint": {"body.assessment_kind": "requirement_lint"},
    "set_ideation_ambiguity_gate_skip": {
        "body.reason": "operator's reason",
        "body.expected_ideation_version": "current technical version",
        "body.expected_ideation_edition": "current lifecycle edition",
    },
}
SCENARIO_REST_SCOPE = {
    "board_id": "resolved from the authorized Spec",
    "spec_id": "path.spec_id",
    "scenario_id": "path.scenario_id",
}
BUG_REPAIR_REST_SCOPE = {field: f"path.{field}" for field in ("board_id", "spec_id", "bug_id")}
SCENARIO_REST_FIELDS = {
    "execute_test_scenario_evidence": {
        **SCENARIO_REST_SCOPE,
        "status": "body.status",
        "manifest_ref": "body.manifest_ref when using an installed manifest",
        "replay": "body.replay as the original JSON string. Omit for installed manifests.",
    },
    "admit_test_verification_report": {**SCENARIO_REST_SCOPE, "report": "body.report"},
    "update_test_scenario_status": {
        **SCENARIO_REST_SCOPE,
        "status": "body.status",
        "evidence": "body.evidence as decoded JSON. Omit the empty legacy string.",
    },
    "preview_bug_allocation_repair": BUG_REPAIR_REST_SCOPE,
    "apply_bug_allocation_repair": {
        **BUG_REPAIR_REST_SCOPE,
        **{field: f"body.{field}" for field in (
            "expected_spec_version", "expected_scope_digest", "selected_link_ids", "idempotency_key",
        )},
    },
}

REST_FIELD_VERIFICATION = {
    "list_blockers": (BOARD_BLOCKERS_TRANSPORT_TEST, {
        "board_id": "path.board_id", "stale_hours": "query.stale_hours", "filter_type": "query.filter_type",
    }),
    **{name: (SCENARIO_TRANSPORT_TEST, fields) for name, fields in SCENARIO_REST_FIELDS.items()},
    **{name: (VALIDATION_TRANSPORT_TEST, fields) for name, fields in VALIDATION_REST_FIELDS.items()},
    **{name: (LIFECYCLE_TRANSPORT_TEST, fields) for name, fields in LIFECYCLE_REST_FIELDS.items()},
    **{
        name: (DELIVERY_REST_TRANSPORT_TEST, {"board_id": "path.board_id", "spec_id": "path.spec_id", **fields})
        for name, fields in DELIVERY_REST_FIELDS.items()
    },
    **{
        name: (KNOWLEDGE_LIST_TRANSPORT_TEST, {
            "board_id": "resolved from the authorized Card",
            "card_id": "path.card_id",
            **({"request": "entire request body with the native defaults and revision"} if not route.startswith("GET:") else {}),
        })
        for name, route in CARD_KNOWLEDGE_ASSIGNMENTS_ROUTES.items()
    },
    **{
        f"get_{kind}_snapshot": (PLANNING_HISTORY_TRANSPORT_TEST, {
            "board_id": "authorized parent Board of the requested entity",
            f"{kind}_id": f"path.{kind}_id", "version": "path.version as an integer",
        })
        for kind in PLANNING_SNAPSHOT_KINDS
    },
    "list_spec_evaluations": (SPEC_EVALUATION_TRANSPORT_TEST, {
        "board_id": "resolved from the authorized Spec", "spec_id": "path.spec_id",
        "view": "query.view", "offset": "query.offset", "limit": "query.limit",
    }),
    "submit_spec_evaluation": (SPEC_EVALUATION_TRANSPORT_TEST, {
        "board_id": "resolved from the authorized Spec", "spec_id": "path.spec_id",
        **{field: f"body.{field}" for field in SPEC_EVALUATION_INPUT_FIELDS},
    }),
    "list_attachments": (NATIVE_DELETION_TRANSPORT_TEST, {
        "board_id": "resolved from the authorized Card in REST; required in Lite pulse_read",
        "card_id": "path.card_id in REST or Lite target_id with a matching Card subtype and profile=full",
    }),
    "delete_attachment": (NATIVE_DELETION_TRANSPORT_TEST, {
        "board_id": "path.board_id", "attachment_id": "path.attachment_id within the path.card_id parent",
    }),
    **{
        f"delete_{kind}": (NATIVE_DELETION_TRANSPORT_TEST, {
            "board_id": f"resolved from the authorized {kind}", f"{kind}_id": f"path.{kind}_id",
        })
        for kind in ("card", "ideation", "refinement", "spec")
    },
    **{
        f"delete_{kind}_knowledge": (NATIVE_DELETION_TRANSPORT_TEST, {
            "board_id": f"resolved from the authorized {kind}", f"{kind}_id": f"path.{kind}_id",
            "knowledge_id": "path.knowledge_id within the selected parent",
        })
        for kind in ("ideation", "refinement", "spec")
    },
    "create_topic": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "path.board_id", "name": "body.name", "description": "body.description",
    }),
    "update_topic": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the authorized Topic", "topic_id": "path.topic_id",
        "name": "optional body.name", "description": "optional body.description",
    }),
    "delete_topic": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the authorized Topic", "topic_id": "path.topic_id",
    }),
    "merge_topics": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the source and target Topics in the authorized Board",
        "source_topic_id": "path.source_topic_id", "target_topic_id": "body.target_topic_id",
    }),
    "update_comment": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the Card in REST; required in Lite pulse_message_post",
        "comment_id": "path.comment_id or Lite comment_id with message_type=comment_edit",
        "content": "body.content in REST or Lite body",
    }),
    "delete_comment": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the Card in REST; required in Lite pulse_message_post",
        "comment_id": "path.comment_id or Lite comment_id with message_type=comment_delete",
    }),
    "delete_question": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
        "board_id": "resolved from the Card and question in the authorized Board", "qa_id": "path.qa_id",
    }),
    **{
        f"delete_{kind}_question": (TOPIC_DISCUSSION_TRANSPORT_TEST, {
            "board_id": f"resolved from the authorized {kind} and question",
            f"{kind}_id": f"path.{kind}_id", "qa_id": "path.qa_id within the named parent",
        })
        for kind in ("ideation", "refinement", "spec")
    },
    "create_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "body.board_id for inline entries; the global catalog uses the local operator principal",
        "title": "body.title", "scope": "body.scope, defaults to global",
        "payload": "body.payload, retains the native structured object or null",
        "status": "body.status, defaults to active",
    }),
    "list_design_systems": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "query.board_id selects the authorized Board for inline entries",
        "scope": "query.scope, defaults to global", "limit": "query.limit, defaults to 50",
        "cursor": "query.cursor, omitted for the first page", "profile": "query.profile accepts summary",
    }),
    "get_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "query.board_id for the authorized Board; Lite requires board_id",
        "design_system_id": "path.design_system_id; Lite pulse_read uses target_id with target_type=design_system",
        "profile": "query.profile or Lite profile, defaults to full; summary omits payload",
    }),
    "update_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "query.board_id for Board-scoped authorization",
        "design_system_id": "path.design_system_id", "title": "body.title", "payload": "body.payload",
        "status": "body.status",
    }),
    "delete_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "query.board_id for Board-scoped authorization", "design_system_id": "path.design_system_id",
    }),
    "link_board_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "path.board_id or Lite board_id",
        "design_system_id": "body.design_system_id or Lite pulse_project_save patch.design_system",
    }),
    "unlink_board_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "path.board_id or Lite board_id with patch.design_system=null",
    }),
    "get_board_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": "path.board_id or Lite board_id with target_type=context",
    }),
    "set_default_design_system": (DESIGN_SYSTEM_TRANSPORT_TEST, {
        "board_id": DEFAULT_BOARD_AUTH_CONTEXT,
        "template_id": "path.template_id", "design_system_id": "body.design_system_id",
        "gate_mode": "body.gate_mode, defaults to off", "version": "optional body.version",
        "snapshot": "optional body.snapshot",
    }),
    **{
        f"get_{kind}": (DISCOVERY_DETAIL_EVIDENCE, {
            "board_id": "the Board resolved and authorized from the subject entity",
            f"{kind}_id": f"path.{kind}_id for the native detail; Lite pulse_read uses target_id and profile=full",
        })
        for kind in ("ideation", "refinement")
    },
    **{
        f"add_{kind}_knowledge": (KNOWLEDGE_RESOURCES_EVIDENCE, {
            "board_id": "the Board associated with the parent in its authenticated scope",
            f"{kind}_id": f"path.{kind}_id within the accessible Board",
            "title": "body.title",
            "content": "body.content, the authored Knowledge text",
            "description": "body.description, with empty native descriptions projected as null",
            "mime_type": "body.mime_type, defaults to text/markdown",
            "content_reference": "resolve the native ingestion reference and send its text as body.content",
            "governance_metadata": "body.governance_metadata, validated by the native Knowledge governance policy",
        })
        for kind in ("ideation", "refinement", "spec")
    },
    "upload_attachment": (KNOWLEDGE_RESOURCES_EVIDENCE, {
        "board_id": "path.board_id, the Board that owns the Card",
        "card_id": "path.card_id, resolved under the Board",
        "filename": "multipart file part filename, validated by the attachment writer",
        "mime_type": "multipart file part Content-Type, defaulting to application/octet-stream",
        "content_base64": "decode base64 and send the binary bytes as the multipart file part",
        "content_reference": "resolve an external reference before sending its bytes as the multipart file part. The retained native ingestion resolver supports reference reads internally",
    }),
    "get_card_dependencies": (CARD_DEPENDENCY_READ_EVIDENCE, {
        "board_id": "path.board_id, bound to an assigned Board credential",
        "card_id": "path.card_id, resolved inside that Board",
    }),
    "add_spec_dependency": (SPEC_DEPENDENCY_REST_EVIDENCE, {
        **SPEC_DEPENDENCY_SCOPE,
        **SPEC_DEPENDENCY_MUTATION_FIELDS,
        "prerequisite_spec_id": "body.prerequisite_spec_id on the same Board",
    }),
    "list_spec_dependencies": (SPEC_DEPENDENCY_REST_EVIDENCE, {
        **SPEC_DEPENDENCY_SCOPE,
        "direction": "query.direction, defaults to depends_on and accepts required_by",
        "cursor": "query.cursor, the preceding response's opaque next_cursor",
        "limit": "query.limit, defaults to 25 and accepts 1 to 100",
        "active_state": "query.active_state, defaults to active and accepts removed or all",
        "satisfaction": "query.satisfaction, defaults to all and accepts satisfied or unmet",
        "retrospective": "query.retrospective, optional boolean",
        "related_statuses": "repeat query.related_status for native related Spec statuses",
        "lineage": "query.lineage, defaults to all and accepts same_ideation or cross_ideation",
    }),
    "remove_spec_dependency": (SPEC_DEPENDENCY_REST_EVIDENCE, {
        **SPEC_DEPENDENCY_SCOPE,
        **SPEC_DEPENDENCY_MUTATION_FIELDS,
        "dependency_id": "path.dependency_id under the dependent Spec",
        "reason": "body.reason, the reason retained in dependency history",
    }),
    "kg_get_learning_capture_context": (KG_LEARNING_AND_READINESS_LIST_EVIDENCE, {
        **LEARNING_CAPTURE_READ_SCOPE,
        "candidate_query": "optional query.candidate_query for the native source-qualified suggestions",
    }),
    "kg_create_learning_capture": (KG_LEARNING_AND_READINESS_LIST_EVIDENCE, {
        "bug_id": "path.bug_id with the native Bug and Board binding",
        "board_id": "body.board_id within the authorized Board",
        "capture_id": "body.capture_id, the authenticated author's replay key on the Board",
        "expected_source_digest": "body.expected_source_digest from the context response",
        "expected_source_version": "body.expected_source_version from source_policy_version",
        "content": "body.content, authored Learning content",
        "context": "body.context, authored source context",
        "applicability": "body.applicability, authored applicability",
        "scenario_ids": "body.scenario_ids, native authenticated scenario references",
        "intent": "body.intent, native create, reuse or source_bug supersede union",
    }),
    "kg_list_learning_captures": (KG_LEARNING_AND_READINESS_LIST_EVIDENCE, {
        **LEARNING_CAPTURE_READ_SCOPE,
        "cursor": "query.cursor from the preceding response's next_cursor",
        "limit": "query.limit defaults to 20 and accepts 1 to 50",
    }),
    "kg_list_cognitive_pending_items": (KG_COGNITIVE_PENDING_LIST_EVIDENCE, {
        "board_id": "path.board_id within the authenticated agent's assigned Boards",
        "kg_generation_id": "query.kg_generation_id. Omission or empty selects the latest generation",
        "status": "query.status, filtered by the native ledger status. Takes precedence over status_filter",
        "limit": "query.limit accepts 1 to 200 and defaults to 100. Counts describe the returned page",
        "offset": "query.offset is nonnegative and applies after filtering",
        "status_filter": "query.status_filter is the compatibility alias when status is omitted",
    }),
    "kg_list_cognitive_readiness_items": (KG_LEARNING_AND_READINESS_LIST_EVIDENCE, {
        "board_id": "path.board_id within the accessible Board",
        "signal": "query.signal, defaults to all and uses the native signal taxonomy",
        "artifact_id": "query.artifact_id, resolved with native artifact aliases",
        "source_ref": "query.source_ref, selects the original source reference",
        "reason_code": "query.reason_code, filters the cognitive reason code",
        "status": "query.status, filters the native signal status",
        "search": "query.search, native case-insensitive matching",
        "limit": "query.limit, 1 to 200, defaults to 50",
        "offset": "query.offset, bounded nonnegative REST offset after filtering",
        "kg_generation_id": "query.kg_generation_id. Omission or an empty value selects the latest generation",
    }),
    "kg_health": (KG_HEALTH_PROFILE_EVIDENCE, {
        "board_id": "required query.board_id within the accessible Board",
        "profile": "query.profile accepts summary, detail or full. Omission or empty selects summary",
    }),
    "kg_health_readiness": (KG_HEALTH_PROFILE_EVIDENCE, {
        "board_id": "required query.board_id within the accessible Board",
        "profile": "query.profile accepts summary or full. The existing legacy selector produces the summary view",
    }),
    "kg_find_contradictions": (KG_CONTRADICTIONS_AND_SCHEMA_EVIDENCE, {
        "board_id": "path.board_id within the accessible Board",
        "node_id": "query.node_id. Omission or an empty value returns pairs across the Board",
        "max_rows": "query.max_rows overrides the legacy REST limit. With neither parameter the limit is 50. Explicit zero uses the native service default",
    }),
    "kg_schema_info": (KG_CONTRADICTIONS_AND_SCHEMA_EVIDENCE, {
        "board_id": "query.board_id within the accessible Board. Omission or empty selects static public contract metadata",
    }),
    "kg_evaluate_cognitive_readiness": (KG_COGNITIVE_READINESS_EVIDENCE, {
        "board_id": "path.board_id within the authenticated agent's assigned boards",
        "source_ref": "required query.source_ref. The native verdict handles artifact aliases and Task or Test advisory behavior",
        "kg_generation_id": "query.kg_generation_id. Omission or an empty value selects the latest generation",
    }),
    "list_architecture_candidates": (ARCHITECTURE_CONTRACT_EVIDENCE, {
        **SPEC_READ_SCOPE, **ARCHITECTURE_CANDIDATE_DETAIL_FIELDS,
    }),
    "list_architecture_classifications": (ARCHITECTURE_CONTRACT_EVIDENCE, {
        **SPEC_READ_SCOPE, **ARCHITECTURE_CANDIDATE_DETAIL_FIELDS,
        "state": "query.state filters the page by the native classification state and retains global counts",
    }),
    "classify_architecture_candidates": (ARCHITECTURE_CONTRACT_EVIDENCE, {
        "board_id": SPEC_READ_SCOPE["board_id"],
        "spec_id": SPEC_READ_SCOPE["spec_id"],
        "batch": "request body is ArchitectureClassificationBatch with native decisions, guards and replay key",
    }),
    "get_requirement_verification": (ARCHITECTURE_CONTRACT_EVIDENCE, {
        **SPEC_READ_SCOPE,
        "requirement_type": "query.requirement_type, one of the native requirement types",
        "requirement_id": "query.requirement_id selects one requirement with requirement_type",
        "paths_offset": "query.paths_offset defaults to 0 for the selected requirement's paths",
    }),
    "kg_get_related_context": (KG_RELATED_CONTEXT_EVIDENCE, {
        "board_id": "path.board_id within the active agent's assigned boards",
        "artifact_id": "required query.artifact_id. Raw historical references and typed Spec or Card references follow the native contract",
        "min_confidence": "query.min_confidence, defaults to 0.5",
        "max_rows": "query.max_rows, defaults to 100",
        "rel_types": "query.rel_types uses the native comma- or pipe-delimited first-hop relationship names",
        "direction": "query.direction, defaults to both and filters the first hop",
        "max_depth": "query.max_depth accepts 1 or 2 and defaults to 2",
        "graph_layer": "query.graph_layer accepts canonical, working or all. The response reports the applied layer",
    }),
    "kg_export_jsonld": (KG_JSONLD_EXPORT_EVIDENCE, {
        "board_id": "path.board_id within the authenticated agent's assigned boards",
        "cursor": "query.cursor from the previous page's next_cursor. Omission starts at the first page",
        "page_size": "query.page_size defaults to 200 and clamps to the native 1 to 1000 bounds",
    }),
    "copy_architecture_to_card": (ARCHITECTURE_COPY_EVIDENCE, {
        "board_id": "query.board_id verifies source and destination board when supplied. REST also resolves board access from the Card",
        "spec_id": "path.spec_id",
        "card_id": "path.card_id within the source Spec",
        "design_ids": "body.design_ids selects current IDs, root IDs or provenance tokens",
        "architecture_warning_acknowledgement": "body.architecture_warning_acknowledgement with the existing warning acknowledgement schema",
        "profile": "query.profile accepts summary or full. The existing unprofiled REST response is the design array",
    }),
    "get_active_default_board_config": (DEFAULT_BOARD_CONFIG_EVIDENCE, {
        "board_id": DEFAULT_BOARD_AUTH_CONTEXT,
        "scope": "query.scope, defaults to global",
    }),
    "get_board_default_config_diff": (DEFAULT_BOARD_CONFIG_EVIDENCE, {
        "board_id": "path.board_id, scoped to the accessible Board",
    }),
    "create_default_board_config_version": (DEFAULT_BOARD_CONFIG_EVIDENCE, {
        "board_id": DEFAULT_BOARD_AUTH_CONTEXT,
        "scope": "body.scope, defaults to global",
        "settings_payload": "body.settings_payload, validated as BoardSettings. Set operator-owned gate defaults explicitly when carrying them forward",
        "guideline_default_refs": "body.guideline_default_refs with exact immutable global revision pins and optional priority",
        "design_system_default_ref": "body.design_system_default_ref with Design System identity, version, snapshot and gate mode",
        "activate": "body.activate, defaults to false",
    }),
    "activate_default_board_config_version": (DEFAULT_BOARD_CONFIG_EVIDENCE, {
        "board_id": DEFAULT_BOARD_AUTH_CONTEXT,
        "template_id": "path.template_id. Activation updates the single active version for its scope",
    }),
    "deactivate_default_board_config_version": (DEFAULT_BOARD_CONFIG_EVIDENCE, {
        "board_id": DEFAULT_BOARD_AUTH_CONTEXT,
        "template_id": "path.template_id. Deactivation retains the version record",
    }),
    "get_resource_gate_summary": (RESOURCE_GATE_EVIDENCE, RESOURCE_GATE_SCOPE_FIELDS),
    "mark_resource_not_applicable": (RESOURCE_GATE_EVIDENCE, {
        **RESOURCE_GATE_SCOPE_FIELDS,
        "resource_type": "body.resource_type",
        "justification": "body.justification. Use body.source_channel=mcp to record native provenance and apply its mandatory-justification rule",
    }),
    "clear_resource_not_applicable": (RESOURCE_GATE_EVIDENCE, {
        **RESOURCE_GATE_SCOPE_FIELDS,
        "resource_type": "path.resource_type",
        "reason": "optional body.reason. The internal clear reason defaults to cleared",
    }),
}

IDENTIFIER = {"type": "string", "minLength": 1, "maxLength": 255}
TEXT = {"type": "string", "minLength": 1}
REVISION = {"type": "integer", "minimum": 0}
DESIGN_SYSTEM_PROFILES = ("summary", "detail", "full", "legacy")
SHA256 = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
CURSOR = {"type": "string", "minLength": 1, "maxLength": 2048}
LIMIT = {"type": "integer", "minimum": 1, "maximum": 100, "default": 25}
BOOLEAN = {"type": "boolean"}
THREAD_REVISION = {"type": "integer", "minimum": 1, "maximum": 2**52}
CARD_SCOPE_TYPES = ("card", "task", "test", "bug")
QUESTION_SCOPE_TYPES = ("ideation", "refinement", "spec", *CARD_SCOPE_TYPES)
KNOWLEDGE_SCOPE_TYPES = ("board", "story", *QUESTION_SCOPE_TYPES)
KNOWLEDGE_SOURCE_TYPES = (*KNOWLEDGE_SCOPE_TYPES, "knowledge_base", "architecture", "mockup", "decision", "kg_node")
LIFECYCLE_SCOPE_TYPES = ("story", *QUESTION_SCOPE_TYPES)
ALLOWED_TRANSITION_TARGETS = ("story", "ideation", "refinement", "spec", "card", "test_scenario")
RESOURCE_PARENT_TYPES = {
    "knowledge": ("ideation", "refinement", "spec"),
    "diagram": ("ideation", "refinement", "spec"),
    "mockup": ("story", "ideation", "refinement", "spec"),
    "attachment": CARD_SCOPE_TYPES,
}


def ref(name: str) -> dict:
    return {"$ref": DEFINITION_REF + name}


def closed(properties: dict, *required: str, **constraints: object) -> dict:
    schema = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = list(required)
    return schema | constraints


def array(items: dict, **constraints: object) -> dict:
    return {"type": "array", "items": items, **constraints}


def choices(*values: str) -> dict:
    return {"type": "string", "enum": list(values)}


def constant(value: str) -> dict:
    return {"const": value}


def nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def convert_refs(item):
    if isinstance(item, dict):
        return {
            key: value.replace(COMPONENT_REF, DEFINITION_REF, 1)
            if key == "$ref" and value.startswith(COMPONENT_REF) else convert_refs(value)
            for key, value in item.items()
        }
    if isinstance(item, list):
        return [convert_refs(value) for value in item]
    return item


def save_variant(
    discriminator: str,
    value: str,
    identity: str,
    create: dict,
    patch: dict,
    **scope: dict,
) -> tuple[dict, dict]:
    shared = {"board_id": IDENTIFIER, discriminator: constant(value), **scope}
    required = tuple(shared)
    return (
        closed({**shared, "request_id": IDENTIFIER, "patch": create}, *required, "request_id", "patch"),
        closed(
            {**shared, identity: IDENTIFIER, "expected_revision": REVISION, "request_id": IDENTIFIER, "patch": patch},
            *required, identity, "expected_revision", "request_id", "patch",
        ),
    )


def save(identity: str, create: dict, patch: dict, **scope: dict) -> dict:
    return {"oneOf": [
        closed({**scope, "request_id": IDENTIFIER, "patch": create}, *scope, "request_id", "patch"),
        closed(
            {**scope, identity: IDENTIFIER, "expected_revision": REVISION, "request_id": IDENTIFIER, "patch": patch},
            *scope, identity, "expected_revision", "request_id", "patch",
        ),
    ]}


def versioned_spec_child(identity: str, create: dict, patch: dict, **scope: dict) -> dict:
    shared = {
        "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
        **(scope or {"spec_id": IDENTIFIER}),
        "request_id": IDENTIFIER | {"pattern": r"\S"},
        "expected_revision": {"type": "integer", "minimum": 1},
    }
    return {"oneOf": [
        closed({**shared, "patch": create}, *shared, "patch"),
        closed({**shared, identity: IDENTIFIER, "patch": patch}, *shared, identity, "patch"),
    ]}


def research_decision_fields() -> dict:
    text = TEXT | {"pattern": r"\S"}
    return {
        "unknown": text,
        "status": choices("open", "investigating", "resolved", "deferred"),
        "anchor": closed({
            "anchor_type": choices("refinement", "qa", "functional_requirement", "acceptance_criterion", "technical_requirement"),
            "anchor_ref": IDENTIFIER,
        }, "anchor_type", "anchor_ref"),
        "evidence_refs": array(text),
        "alternatives": array(text),
        "decision": nullable(text),
        "rationale": nullable(text),
        "confidence": nullable({"type": "number", "minimum": 0, "maximum": 1}),
        "evidence_absence_justification": nullable(text),
    }


def research_decision_arguments() -> dict:
    fields = {
        "board_id": IDENTIFIER,
        "scope_ref": closed({"type": constant("refinement"), "id": IDENTIFIER}, "type", "id"),
        "expected_revision": {"type": "integer", "minimum": 1},
    }
    return closed({**fields, "decision_id": IDENTIFIER}, *fields)


def message_input() -> dict:
    card = closed({"type": choices(*CARD_SCOPE_TYPES), "id": IDENTIFIER}, "type", "id")
    target = closed({"type": choices(*QUESTION_SCOPE_TYPES), "id": IDENTIFIER}, "type", "id")
    text = TEXT | {"pattern": r"\S"}
    shared = {
        "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
        "request_id": IDENTIFIER | {"pattern": r"\S"},
    }
    required = (*shared, "scope_ref", "message_type")
    answer = {
        **shared, "message_type": constant("answer"), "reply_to": IDENTIFIER,
        "expected_revision": THREAD_REVISION, "body": text,
        "selected": array(IDENTIFIER, minItems=1, uniqueItems=True),
    }
    answer_required = (*required, "reply_to", "expected_revision")
    comment_mutation = {**shared, "scope_ref": card, "comment_id": IDENTIFIER, "expected_revision": THREAD_REVISION}
    comment_mutation_required = (*required, "comment_id", "expected_revision")
    return {"type": "object", "oneOf": [
        closed({**shared, "scope_ref": card, "message_type": constant("comment"), "body": text}, *required, "body"),
        closed({**comment_mutation, "message_type": constant("comment_edit"), "body": text},
               *comment_mutation_required, "body"),
        closed({**comment_mutation, "message_type": constant("comment_delete")}, *comment_mutation_required),
        closed({**shared, "scope_ref": target, "message_type": constant("question"), "body": text}, *required, "body"),
        closed({
            **shared, "scope_ref": target, "message_type": constant("choice"), "body": text,
            "choices": array(ref("LiteChoice"), minItems=1),
            "choice_mode": choices("choice", "single_choice", "multi_choice"), "allow_free_text": BOOLEAN,
        }, *required, "body", "choices", allOf=[{
            "if": {"properties": {"scope_ref": card}},
            "then": {"properties": {"choice_mode": choices("choice", "multi_choice")}},
        }]),
        closed({
            **answer, "scope_ref": target, "reply_kind": constant("question"),
        }, *answer_required, allOf=[
            {"anyOf": [{"required": ["body"]}, {"required": ["selected"]}]},
            {
                "if": {"properties": {"scope_ref": card}},
                "then": {"required": ["body"], "not": {"required": ["selected"]}},
            },
        ]),
        closed({
            **answer, "scope_ref": card, "reply_kind": constant("choice_comment"),
        }, *answer_required, "reply_kind", anyOf=[{"required": ["body"]}, {"required": ["selected"]}]),
    ]}


def project_save_input(models: dict) -> dict:
    guideline = IDENTIFIER | {"maxLength": GUIDELINE_ID_MAX_LENGTH}
    initial = closed({
        "action": constant("bind"), "guideline_id": guideline,
        "revision_id": IDENTIFIER | {"maxLength": GUIDELINE_REVISION_ID_MAX_LENGTH},
        "priority": {"type": "integer", "minimum": 0, "maximum": 2**31 - 1},
        "enforcement": choices("advisory", "blocking"),
        "minimum_confidence": {"type": "integer", "minimum": 0, "maximum": 100},
    }, "action", "guideline_id", "revision_id", "priority", "enforcement", "minimum_confidence")
    adoption = closed({
        "action": constant("adopt"), "guideline_id": guideline, "impact_digest": SHA256,
        "impact_receipt_id": IDENTIFIER | {"maxLength": POLICY_IMPACT_RECEIPT_ID_MAX_LENGTH},
    }, "action", "guideline_id", "impact_digest", "impact_receipt_id")
    unlink = closed({"action": constant("unlink"), "guideline_id": guideline}, "action", "guideline_id")
    gate_policy = closed(models["BoardSettings"]["properties"], minProperties=1)
    common = {
        "name": models["BoardCreate"]["properties"]["name"] | {"pattern": r"\S"},
        "description": nullable({"type": "string"}),
        "gate_policy": ref("LiteBoardGatePolicy"),
        "design_system": nullable(IDENTIFIER),
    }
    request_id = IDENTIFIER | {"pattern": r"\S"}
    return {"type": "object", "$defs": {"LiteBoardGatePolicy": gate_policy}, "oneOf": [
        closed({"request_id": request_id, "patch": closed({
            **common, "guidelines": array(initial, minItems=1, maxItems=20, uniqueItems=True),
        }, "name")}, "request_id", "patch"),
        closed({
            "request_id": request_id,
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "expected_revision": SHA256,
            "patch": closed({
                **common, "guidelines": array({"oneOf": [adoption, unlink]}, minItems=1, maxItems=1),
            }, minProperties=1),
        }, "request_id", "board_id", "expected_revision", "patch"),
    ]}


def resource_scope(*kinds: str) -> dict:
    return closed({"type": choices(*kinds), "id": IDENTIFIER}, "type", "id")


def resource_content_ref(kind: dict, scope: dict) -> dict:
    return closed({
        "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
        "scope_ref": scope, "type": kind, "id": IDENTIFIER, "revision": SHA256,
    }, "board_id", "scope_ref", "type", "id", "revision")


def resource_save_input(models: dict) -> dict:
    from core.services.architecture import SUPPORTED_ARCHITECTURE_DIAGRAM_FORMAT
    from core.services.architecture_mermaid import MERMAID_FORMAT, MERMAID_MAX_SOURCE_LENGTH
    from pulse_lite.inbound.lite_mcp_resources import MAX_ATTACHMENT_BYTES

    nonblank = TEXT | {"pattern": r"\S"}
    title = nonblank | {"maxLength": 500}
    mime = IDENTIFIER | {"pattern": r"^[\w.+-]+/[\w.+-]+$"}
    knowledge = {
        "title": title, "description": nullable({"type": "string"}), "mime_type": mime, "governance_metadata": {},
    }
    architecture = {
        key: field for key, field in models["ArchitectureDesignUpdate"]["properties"].items()
        if key in {"entities", "interfaces", "change_summary", "architecture_warning_acknowledgement"}
    } | {"title": title, "global_description": nonblank}
    diagram_fields = models["ArchitectureDiagram"]["properties"]
    diagram = closed({
        **{key: diagram_fields[key] for key in (
            "id", "title", "diagram_type", "format", "is_conceptual", "connectivity_justifications",
            "adapter_payload", "description", "order_index",
        )},
        "format": {"enum": [MERMAID_FORMAT, SUPPORTED_ARCHITECTURE_DIAGRAM_FORMAT]},
        "adapter_payload": {},
    }, "title", "format", "adapter_payload", allOf=[{
        "if": {"properties": {"format": constant(MERMAID_FORMAT)}, "required": ["format"]},
        "then": {"properties": {"adapter_payload": nonblank | {
            "minLength": 1,
            "maxLength": MERMAID_MAX_SOURCE_LENGTH,
            "description": "Editable Mermaid source.",
        }}},
        "else": {"properties": {"adapter_payload": {
            "type": "object",
            "required": ["elements"],
            "properties": {"elements": array({"type": "object"})},
        }}},
    }])
    mockup = {
        "title": title, "description": nonblank, "screen_type": IDENTIFIER,
        "design_system_ref": IDENTIFIER, "design_system_version": {"type": "integer", "minimum": 1},
        "design_system_evidence": {},
    }
    families = {
        "knowledge": (knowledge, ("title",), nonblank | {"maxLength": 262144}),
        "diagram": (architecture, ("title", "global_description"),
                    array(ref("ArchitectureDiagramSource"), maxItems=25)),
        "mockup": (mockup, ("title",), {"type": "string", "maxLength": 262144}),
        "attachment": ({"filename": nonblank, "mime_type": mime}, ("filename", "mime_type"),
                       TEXT | {"maxLength": 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3)}),
    }
    variants = []
    definitions = {"ArchitectureDiagramSource": diagram}
    for kind, (fields, required, content) in families.items():
        name = f"Lite{kind.title()}Resource"
        scope = ref(f"{name}Scope")
        definitions[f"{name}Scope"] = resource_scope(*RESOURCE_PARENT_TYPES[kind])
        definitions[f"{name}ContentRef"] = resource_content_ref(constant(kind), scope)
        shared = {
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "scope_ref": scope, "resource_type": constant(kind), "request_id": IDENTIFIER | {"pattern": r"\S"},
        }
        choices_of_content = {"content": content, "content_ref": ref(f"{name}ContentRef")}
        create_fields = {key: value for key, value in fields.items() if key != "change_summary"}
        definitions[f"{name}CreatePatch"] = closed(create_fields, *required)
        for contents_name, contents in choices_of_content.items():
            variants.append(closed({
                **shared, contents_name: contents, "patch": ref(f"{name}CreatePatch"),
            }, *shared, contents_name, "patch"))
        if kind == "attachment":
            continue
        edit = {**shared, "resource_id": IDENTIFIER, "expected_revision": SHA256}
        definitions[f"{name}EditPatch"] = closed(fields, minProperties=1)
        partial = ref(f"{name}EditPatch")
        variants.append(closed({**edit, "patch": partial}, *edit, "patch"))
        for contents_name, contents in choices_of_content.items():
            variants.append(closed({**edit, contents_name: contents, "patch": partial}, *edit, contents_name))
    return {"type": "object", "oneOf": variants, "$defs": definitions}


def resource_save_output() -> dict:
    kind = choices(*RESOURCE_PARENT_TYPES)
    scope = resource_scope("story", *QUESTION_SCOPE_TYPES)
    return {
        "resource": closed({
            "type": kind, "id": IDENTIFIER, "scope_ref": scope, "title": IDENTIFIER | {"maxLength": 500},
            "description": nullable({"type": "string"}),
        }, "type", "id", "scope_ref", "title", "description"),
        "revision": SHA256,
        "preview": closed({
            "content_ref": resource_content_ref(kind, scope), "mime_type": IDENTIFIER, "hash": SHA256,
        }, "content_ref", "mime_type", "hash"),
    }


def traceability_report_selector() -> dict:
    return closed({
        "view": constant("sdlc"),
        "ideation_id": IDENTIFIER,
        "spec_id": IDENTIFIER,
        "include_artifacts": BOOLEAN | {"default": False},
    }, "view")


def code_evidence_link_fields() -> dict:
    return {
        "evidence_id": IDENTIFIER,
        "entity_type": choices(*(kind.value for kind in SpecEntityType)),
        "entity_id": IDENTIFIER,
        "relation_type": choices(*(kind.value for kind in CodeEvidenceSpecRelationType)),
        "rationale": IDENTIFIER | {"pattern": r"\S"},
    }


def code_evidence_matrix_result() -> dict:
    coverage = {
        **dict.fromkeys(("total", "linked", "dispositioned", "pending"), REVISION),
        "pending_ids": array(IDENTIFIER),
        "coverage_pct": nullable({"type": "number"}),
        "projection_complete": BOOLEAN, "skipped": BOOLEAN,
    }
    link = {"type": code_evidence_link_fields()["entity_type"], "id": IDENTIFIER,
            "relation": code_evidence_link_fields()["relation_type"]}
    item = {
        "id": IDENTIFIER, "source_ref": IDENTIFIER, "path": nullable(TEXT),
        "symbol": nullable(TEXT), "claim": TEXT, "pending": BOOLEAN,
        "links": array(closed(link, *link)),
        "disposition": nullable(choices(*(kind.value for kind in CodeEvidenceDispositionKind))),
    }
    return closed({
        "spec_id": IDENTIFIER, "coverage": closed(coverage, *coverage),
        "items": array(closed(item, *item)), "next_cursor": nullable(CURSOR),
    }, "spec_id", "coverage", "items", "next_cursor")


def refinement_scope_fields():
    return {
        "delivery_context": {
            "enum": ["brownfield", "greenfield", "hybrid", None],
            "description": "Choose brownfield for existing code, greenfield for new code, or hybrid for both. Required on creation.",
        },
        "in_scope": {
            "anyOf": [array({"type": "string"}, contains={"type": "string", "pattern": r"\S"}), {"type": "null"}],
            "description": "Items to deliver. Save at least one non-blank item before Evaluate.",
        },
        "out_of_scope": {
            "anyOf": [array(TEXT), {"type": "null"}],
            "description": "Items explicitly excluded from this refinement.",
        },
    }


def input_for(models: dict, tools: dict) -> dict:
    from core.mcp.kg_query_safety import NATURAL_QUERY_MAX_CHARS
    from pulse_lite.inbound.lite_mcp_task_links import TASK_LINK_TARGETS
    from pulse_lite.inbound.lite_mcp_traceability import TRACEABILITY_REQUESTS
    from pulse_lite.inbound.lite_mcp_transition import LITE_TRANSITION_DESTINATIONS

    def dto(name: str, *, patch: bool = False) -> dict:
        schema = models[name]
        constraints = {"minProperties": 1} if patch else {}
        return closed(deepcopy(schema["properties"]), *schema.get("required", []), **constraints)

    def previous_fields(operation: str, *excluded: str, patch: bool = False) -> dict:
        schema = tools[f"okto_pulse_{operation}"]["published_input_schema"]
        properties = {name: field for name, field in schema["properties"].items() if name not in excluded}
        required = [] if patch else [name for name in schema.get("required", []) if name in properties]
        metadata = {"$defs": schema["$defs"]} if "$defs" in schema else {}
        if patch:
            metadata["minProperties"] = 1
        return closed(properties, *required, **metadata)

    board = {"board_id": IDENTIFIER}
    request = {"request_id": IDENTIFIER}
    concurrent = {**request, "expected_revision": REVISION}
    paging = {"cursor": CURSOR, "limit": LIMIT}
    targets = choices("board", "story", "ideation", "refinement", "spec", "task", "test", "bug")
    discovery_scope = {
        "board_id": IDENTIFIER | {
            "maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH,
            "description": "Copy the selected Board ID from the request or project context to this top-level field.",
        },
        "kind": choices("story", "ideation", "refinement"),
        "request_id": IDENTIFIER | {"pattern": r"\S", "description": "Use the same request ID when retrying an unchanged write."},
        "patch": {
            "type": "object",
            "description": (
                "A new Story requires title, description and topic_id. A new Ideation requires title. "
                "A new Refinement requires ideation_id, title and delivery_context. "
                "Give at least one non-blank in_scope item before Evaluate. "
                "For edits, include only the entity fields being changed."
            ),
            "properties": refinement_scope_fields(),
        },
    }
    discovery_edits = {
        "entity_id": IDENTIFIER | {"description": "ID of an existing entity. Supply only when editing."},
        "expected_revision": {
            "type": "integer", "minimum": 1, "maximum": 2**52,
            "description": "Current transition_revision from pulse_next. Required with entity_id.",
        },
    }
    discovery_conditions = [{
        "if": {"required": ["entity_id"]},
        "then": {"required": ["expected_revision"]},
        "else": {"not": {"required": ["expected_revision"]}},
    }]
    for model in ("Story", "Ideation", "Refinement"):
        create = dto(f"{model}Create")
        patch = dto(f"{model}Update", patch=True)
        for field in ("title", "description", "topic_id") if model == "Story" else ("title",):
            patch["properties"][field] = create["properties"][field]
        if model == "Story":
            create["properties"]["status"] = constant("draft")
        discovery_conditions.append({
            "if": {"properties": {"kind": constant(model.lower())}},
            "then": {
                "if": {"required": ["entity_id"]},
                "then": {"properties": {"patch": patch}},
                "else": {"properties": {"patch": create}},
            },
        })

    spec_create = dto("SpecCreate")
    spec_patch = dto("SpecUpdate", patch=True)
    spec_create["properties"]["status"] = constant("draft")
    spec_create["allOf"] = [{
        "if": {"properties": {"refinement_id": {"type": "null"}}},
        "then": {
            "required": ["delivery_context"],
            "properties": {"delivery_context": {"not": {"type": "null"}}},
        },
    }]
    spec_patch["properties"].pop("project_structure")
    spec_patch["properties"].pop("expected_spec_version")
    spec_patch["allOf"] = []
    for collection, fence in (
        ("test_scenarios", "expected_scenario_snapshot"), ("screen_mockups", "expected_mockup_snapshot"),
    ):
        spec_patch["properties"][collection]["not"] = {"type": "null"}
        spec_patch["properties"][fence]["not"] = {"type": "null"}
        spec_patch["allOf"].append({
            "if": {"required": [collection]},
            "then": {"required": [fence]},
            "else": {"not": {"required": [fence]}},
        })
    for model in (spec_create, spec_patch):
        model["properties"]["title"]["not"] = {"type": "null"}
        for parent in ("ideation_id", "refinement_id"):
            model["properties"][parent] = nullable(IDENTIFIER)
    spec_authoring = {
        "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
        "request_id": IDENTIFIER | {"pattern": r"\S"},
    }
    spec_edit = {**spec_authoring, "spec_id": IDENTIFIER,
                 "expected_revision": {"type": "integer", "minimum": 1}}
    evidence_link_fields = code_evidence_link_fields()

    card_variants = []
    knowledge_selection = dto("KnowledgePropagationEnvelopeV2")
    for field in ("idempotency_key", "expected_revision"):
        knowledge_selection["properties"].pop(field)
    knowledge_selection["required"].remove("idempotency_key")
    native_card = models["CardCreate"]["properties"]
    card_fields = {
        "title": ("LiteCardTitle", native_card["title"]),
        "priority": ("LiteCardPriority", native_card["priority"]),
        "depends_on": ("LiteCardDependencies", array(IDENTIFIER, uniqueItems=True)),
    }
    card_definitions = {name: definition for name, definition in card_fields.values()}
    card_definitions["LiteCardKnowledgeSelection"] = knowledge_selection
    bug_fields = ("severity", "expected_behavior", "observed_behavior", "steps_to_reproduce", "action_plan")
    for kind in ("task", "test", "bug"):
        create = dto("CardCreate")
        patch = dto("CardUpdate", patch=True)
        for schema in (create, patch):
            for field in ("board_id", "spec_id", "card_type", "screen_mockups", "skip_task_requirement_link_gate"):
                schema["properties"].pop(field, None)
                if field in schema.get("required", []):
                    schema["required"].remove(field)
            for field, (name, _) in card_fields.items():
                schema["properties"][field] = ref(name)
            if kind != "bug":
                for field in (*bug_fields, "origin_task_id", "linked_test_task_ids"):
                    schema["properties"].pop(field, None)
        create["properties"]["knowledge_propagation"] = ref("LiteCardKnowledgeSelection")
        patch["properties"].pop("position")
        if kind == "test":
            scenarios = array(IDENTIFIER, minItems=1)
            create["properties"]["test_scenario_ids"] = scenarios
            patch["properties"]["test_scenario_ids"] = scenarios
            create["required"].append("test_scenario_ids")
        if kind == "bug":
            create["properties"].update({
                "origin_task_id": IDENTIFIER,
                "severity": choices("critical", "major", "minor"),
                "expected_behavior": TEXT, "observed_behavior": TEXT,
            })
            patch["properties"]["severity"] = create["properties"]["severity"]
            create["required"].extend(("origin_task_id", "severity", "expected_behavior", "observed_behavior"))
        variants = save_variant(
            "card_type", kind, "card_id", create, patch, board_id=spec_authoring["board_id"], spec_id=IDENTIFIER,
        )
        for variant in variants:
            variant["properties"]["request_id"] = spec_authoring["request_id"]
        card_variants.extend(variants)

    requirement_variants = []
    requirement_definitions = {}
    for kind, model in (
        ("functional", "LiteTextRequirement"), ("technical", "LiteTextRequirement"),
        ("business_rule", "BusinessRule"), ("api_contract", "ApiContract"),
        ("integration", "IntegrationRequirement"), ("observability", "ObservabilityRequirement"),
    ):
        fields = {key: value for key, value in models[model]["properties"].items() if key not in {"id", "status"}}
        required = [key for key in models[model].get("required", []) if key in fields]
        if model == "LiteTextRequirement":
            fields["text"] = TEXT | {"pattern": r"\S"}
        definition = f"Lite{model.removeprefix('Lite')}Patch"
        requirement_definitions[definition] = closed(fields)
        patch = ref(definition)
        requirement_variants.extend(versioned_spec_child(
            "requirement_id", {**patch, "required": required} if required else patch,
            {**patch, "minProperties": 1},
            spec_id=IDENTIFIER, kind=constant(kind),
        )["oneOf"])

    decision_fields = {key: value for key, value in models["Decision"]["properties"].items() if key not in {"id", "status"}}
    for key in ("title", "rationale"):
        decision_fields[key] = TEXT | {"pattern": r"\S"}
    decision_fields["supersedes_decision_id"] = IDENTIFIER

    scenario_create = previous_fields("add_test_scenario", "board_id", "spec_id")
    scenario_patch = previous_fields(
        "update_test_scenario", "board_id", "spec_id", "scenario_id", "expected_spec_version", patch=True,
    )
    cards = array(IDENTIFIER, uniqueItems=True, maxItems=100)
    for fields in (scenario_create["properties"], scenario_patch["properties"]):
        for key in ("title", "given", "when", "then"):
            fields[key] = TEXT | {"pattern": r"\S"}
    scenario_create["properties"]["linked_task_ids"] = nullable(cards)
    scenario_patch["properties"]["clear"] = array(
        choices("notes", "linked_criteria", "verification_method"), uniqueItems=True, minItems=1,
    )
    criterion = closed({
        **{key: field for key, field in models["LiteCriterion"]["properties"].items()
           if key not in {"id", "status"}},
        "text": TEXT | {"pattern": r"\S"},
        "linked_task_ids": nullable(cards),
    }, "text")
    relation = closed({
        **board, "source": ref("LiteEntityReference"), "target": ref("LiteEntityReference"),
        "relation_type": IDENTIFIER, "operation": choices("add", "remove"), **concurrent,
        "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
        "request_id": IDENTIFIER | {"pattern": r"\S"},
        "expected_edition": {"type": "integer", "minimum": 1},
        "spec_id": IDENTIFIER,
        "expected_card_revision": {"type": "integer", "minimum": 1},
        "reason": TEXT | {"maxLength": SPEC_DEPENDENCY_REMOVAL_REASON_MAX_LENGTH, "pattern": r"\S"},
        "criterion_ids": array(IDENTIFIER, minItems=1, maxItems=100, uniqueItems=True),
        "scenario_ids": array(IDENTIFIER, minItems=1, maxItems=100, uniqueItems=True),
    }, "board_id", "source", "target", "relation_type", "operation", "request_id", "expected_revision", allOf=[
        {
            "if": {"properties": {"relation_type": constant("link_task")}},
            "then": {
                "required": ["expected_edition", "expected_card_revision"],
                "properties": {
                    "source": {"properties": {"type": choices(*CARD_SCOPE_TYPES)}},
                    "target": {"properties": {
                        "type": choices(*TASK_LINK_TARGETS),
                        "id": {"pattern": r"^\S(?:.*\S)?$"},
                    }},
                    "operation": constant("add"),
                    "expected_revision": {"minimum": 1},
                },
                "not": {"required": ["reason"]},
                "if": {"properties": {"target": {"properties": {"type": constant("spec")}}}},
                "then": {"not": {"required": ["spec_id"]}},
                "else": {"required": ["spec_id"]},
            },
            "else": {"not": {"anyOf": [{"required": ["spec_id"]}, {"required": ["expected_card_revision"]}]}},
        },
        {
            "if": {"properties": {"relation_type": constant("feeds_ideation")}},
            "then": {
                "properties": {
                    "source": {"properties": {"type": constant("story")}},
                    "target": {"properties": {"type": constant("ideation")}},
                    "operation": constant("add"),
                    "expected_revision": {"minimum": 1, "maximum": 2**52},
                },
                "not": {"anyOf": [{"required": ["expected_edition"]}, {"required": ["reason"]}]},
            },
        },
        {
            "if": {"properties": {
                "relation_type": constant("precedes"),
                "source": {"properties": {"type": constant("spec")}},
                "target": {"properties": {"type": constant("spec")}},
            }},
            "then": {
                "required": ["expected_edition"],
                "properties": {"expected_revision": {"minimum": 1}},
                "if": {"properties": {"operation": constant("remove")}},
                "then": {"required": ["reason"]},
                "else": {"not": {"required": ["reason"]}},
            },
        },
        {
            "if": {"properties": {
                "relation_type": constant("precedes"),
                "source": {"properties": {"type": choices(*CARD_SCOPE_TYPES)}},
                "target": {"properties": {"type": choices(*CARD_SCOPE_TYPES)}},
            }},
            "then": {
                "properties": {"expected_revision": {"minimum": 1}},
                "not": {"anyOf": [{"required": ["expected_edition"]}, {"required": ["reason"]}]},
            },
        },
        {
            "if": {"properties": {"relation_type": constant("corrects")}},
            "then": {
                "properties": {
                    "source": {"properties": {"type": constant("bug")}},
                    "target": {"properties": {"type": choices("card", "task", "test", "bug")}},
                    "expected_revision": {"minimum": 1},
                },
                "not": {"required": ["expected_edition"]},
                "if": {"properties": {"operation": constant("remove")}},
                "then": {
                    "required": ["reason"],
                    "not": {"anyOf": [{"required": ["criterion_ids"]}, {"required": ["scenario_ids"]}]},
                },
                "else": {"not": {"required": ["reason"]}},
            },
            "else": {"not": {"anyOf": [{"required": ["criterion_ids"]}, {"required": ["scenario_ids"]}]}},
        },
    ])
    retire_variants = []
    for entity_types, actions in (
        (("story",), ("archive", "retire", "restore")),
        (("ideation", "refinement", "spec"), ("archive", "retire", "restore", "cancel")),
        (CARD_SCOPE_TYPES, ("archive", "retire", "restore", "cancel")),
    ):
        fields = {
            **spec_authoring,
            "entity_ref": closed({"type": choices(*entity_types), "id": IDENTIFIER}, "type", "id"),
            "expected_revision": {"type": "integer", "minimum": 1, "maximum": 2**52},
            "action": choices(*actions),
        }
        required = tuple(fields)
        fields["reason"] = TEXT | {"pattern": r"\S"}
        reason_actions = ("cancel", "retire") if entity_types == CARD_SCOPE_TYPES else ("cancel",)
        retire_variants.append(closed(fields, *required, allOf=[{
            "if": {"properties": {"action": choices(*reason_actions)}},
            "then": {"required": ["reason"]},
        }]))
    report_fields = ("conclusion", "completeness", "completeness_justification", "drift", "drift_justification")
    report = closed({
        field: models["CardMove"]["properties"][field]
        for field in (*report_fields, "impact_evidence", "delivery_selection", "learning_submission")
    }, *report_fields)
    transition_variants = []
    for family in LITE_TRANSITION_DESTINATIONS:
        actions = tuple(LITE_TRANSITION_DESTINATIONS[family])
        entity_type = choices("task", "test", "bug", "card") if family == "card" else constant(family)
        fields = {
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "entity_ref": closed({"type": entity_type, "id": IDENTIFIER}, "type", "id"),
            "request_id": IDENTIFIER | {"pattern": r"\S"},
            "expected_revision": {"type": "integer", "minimum": 1, "maximum": 2**52},
        }
        required = tuple(fields)
        rules = []
        if family != "story":
            actions += ("cancel",)
            fields["reason"] = TEXT | {"pattern": r"\S"}
            rules.append({
                "if": {"properties": {"action": constant("cancel")}},
                "then": {"required": ["reason"]},
                "else": {"not": {"required": ["reason"]}},
            })
        if family == "card":
            fields["report"] = report
            rules.append({
                "if": {"required": ["report"]},
                "then": {"properties": {"action": choices("validate", "complete")}},
            })
        if family == "spec":
            fields["spec_validation"] = ref("SpecValidationSubmit")
            rules.append({
                "if": {"required": ["spec_validation"]},
                "then": {"properties": {"action": constant("validate")}},
            })
        transition_variants.append(closed(
            {**fields, "action": choices(*actions)}, *required, "action",
            **({"allOf": rules} if rules else {}),
        ))
    evaluation_scope = {
        **spec_authoring,
        "entity_ref": closed({"type": constant("spec"), "id": IDENTIFIER}, "type", "id"),
        "expected_revision": THREAD_REVISION,
    }
    transition_variants.extend([
        closed({**evaluation_scope, "action": constant("submit_evaluation"), "evaluation": ref("SpecEvaluationInput")},
               *evaluation_scope, "action", "evaluation"),
        closed({**evaluation_scope, "action": constant("delete_evaluation"), "evaluation_id": IDENTIFIER},
               *evaluation_scope, "action", "evaluation_id"),
    ])
    board_filter_status = {
        "spec": SpecStatus, "ideation": IdeationStatus, "refinement": RefinementStatus, "story": StoryStatus,
    }
    board_filter_aliases = {"ideation_id": "parent_id", "topic_id": "parent_id"}
    board_label_filter = {"anyOf": [IDENTIFIER, array(IDENTIFIER)]}
    board_list_variants = []
    for kind, keys in ALLOWED_FILTERS_BY_BOARD.items():
        fields = {
            "labels": board_label_filter, "assignee_id": IDENTIFIER, "include_archived": BOOLEAN,
            "ideation_id": IDENTIFIER, "topic_id": IDENTIFIER, "derivation_pending": BOOLEAN,
            "linked": BOOLEAN, "converted": BOOLEAN,
        }
        if kind in board_filter_status:
            fields["status"] = choices(*(entry.value for entry in board_filter_status[kind]))
        required = ["filter"] if kind == "refinement" else []
        parent = ("parent_id",) if kind == "refinement" else ()
        board_list_variants.append({
            "required": required,
            "properties": {
                "entity_type": constant(kind), "limit": {"default": 100},
                "filter": closed({board_filter_aliases.get(key, key): fields[key] for key in keys}, *parent),
            },
            "not": {"required": ["cursor", "offset"]},
        })
    return {
        "pulse_project_save": project_save_input(models),
        "pulse_list": closed({
            **board,
            "board_id": IDENTIFIER | {
                "maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH,
                "description": "Copy items[].id from pulse_list with entity_type=board using the same connection.",
            },
            "entity_type": choices(*targets["enum"], "card", "topic", "requirement", "criterion", "scenario", "resource", "decision"),
            "filter": ref("LiteFilter"), "projection": choices("summary", "full", "native"), **paging,
            "limit": LIMIT | {"maximum": 200}, "offset": {"type": "integer", "minimum": 0, "maximum": PAGE_OFFSET_MAX},
        }, "entity_type", allOf=[
            {
                "if": {
                    "properties": {"entity_type": constant("board")},
                    "anyOf": [
                        {"properties": {"projection": constant("native")}, "required": ["projection"]},
                        {"properties": {"projection": constant("summary")}, "not": {"required": ["board_id"]}},
                    ],
                },
                "then": {"not": {"anyOf": [{"required": ["board_id"]}, {"required": ["filter"]}]}},
                "else": {"required": ["board_id"]},
            },
            {
                "if": {"properties": {"projection": constant("native")}, "required": ["projection"]},
                "then": {
                    "oneOf": [
                        {
                            "required": ["filter"],
                            "properties": {
                                "entity_type": constant("requirement"),
                                "filter": closed({
                                    "parent_id": IDENTIFIER, "kind": choices(*NATIVE_SPEC_REQUIREMENT_LISTS.values()),
                                    "include_inactive": BOOLEAN,
                                }, "parent_id", "kind"),
                                "limit": {"maximum": 100},
                            },
                            "not": {"required": ["offset"]},
                        },
                        {
                            "required": ["filter"],
                            "properties": {
                                "entity_type": constant("scenario"), "limit": {"default": 50},
                                "filter": closed({
                                    "parent_id": IDENTIFIER, "status": IDENTIFIER,
                                    "scenario_type": choices(*VALID_SCENARIO_TYPES), "linked": choices("linked", "unlinked"),
                                }, "parent_id"),
                            },
                            "not": {"required": ["cursor", "offset"]},
                        },
                        {
                            "properties": {
                                "entity_type": constant("card"), "limit": {"default": 50},
                                "filter": closed({
                                    "parent_id": IDENTIFIER, "assignee_id": IDENTIFIER,
                                    "status": choices("open", *(item.value for item in CardStatus if item is not CardStatus.STARTED)),
                                    "priority": choices(*(item.value for item in CardPriority)),
                                    "include_archived": BOOLEAN,
                                }),
                            },
                            "not": {"required": ["cursor", "offset"]},
                        },
                        {
                            "properties": {"entity_type": constant("board"), "limit": LIMIT},
                            "not": {"required": ["cursor", "offset"]},
                        },
                        {
                            "required": ["filter"],
                            "properties": {
                                "entity_type": constant("resource"), "limit": LIMIT,
                                "filter": closed({
                                    "parent_id": IDENTIFIER,
                                    "parent_type": choices(*RESOURCE_PARENT_TYPES["knowledge"], "card"),
                                    "resource_type": constant("knowledge_base"),
                                    "mime_type": {"type": "string"},
                                }, "parent_id", "parent_type"),
                            },
                            "not": {"required": ["cursor", "offset"]},
                        },
                        {
                            "required": ["filter"],
                            "properties": {
                                "entity_type": constant("resource"), "limit": {"default": 50},
                                "filter": closed({
                                    "parent_id": IDENTIFIER,
                                    "parent_type": choices(*RESOURCE_PARENT_TYPES["mockup"], "card"),
                                    "resource_type": constant("mockup"),
                                    "screen_type": {"type": "string"}, "include_content": BOOLEAN,
                                }, "parent_id", "parent_type", "resource_type"),
                            },
                            "not": {"required": ["cursor"]},
                        },
                        *board_list_variants,
                    ],
                },
                "else": {
                    "properties": {
                        "limit": {"maximum": 100},
                        "entity_type": {"not": constant("card")},
                        "filter": {"not": {"anyOf": [
                            {"required": [field]} for field in (
                                "include_inactive", "scenario_type", "linked", "priority", "labels", "derivation_pending",
                                "converted", "mime_type", "screen_type", "include_content",
                            )
                        ]}, "properties": {"parent_type": {"not": constant("story")}}},
                    },
                    "not": {"required": ["offset"]},
                },
            },
            {
                "if": {"properties": {"projection": constant("full")}, "required": ["projection"]},
                "then": {"properties": {"limit": {"maximum": 25}}},
            },
            {
                "if": {
                    "properties": {"entity_type": choices("requirement", "criterion", "scenario", "decision")},
                    "required": ["entity_type"],
                },
                "then": {"required": ["filter"], "properties": {"filter": {"required": ["parent_id"]}}},
            },
            {
                "if": {"properties": {"entity_type": constant("resource")}, "required": ["entity_type"]},
                "then": {"required": ["filter"], "properties": {"filter": {"required": ["parent_id", "parent_type"]}}},
            },
        ]),
        "pulse_read": closed({
            **board, "target_id": IDENTIFIER, **paging,
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "target_type": choices(*targets["enum"], "card", "context", "lineage", "resource", "knowledge_proposal", "design_system", "test_scenario", "traceability", "choice_comment"),
            "profile": choices(*DESIGN_SYSTEM_PROFILES, "effective", "dependencies", "questions", "discussion", "lifecycle", "project", "native", "knowledge", "evaluations", "context", "allowed_transitions", "history", "overview", "choice_responses", "research_decisions", "code_evidence_matrix"),
            "qa_filter": closed({"asked_by": IDENTIFIER, "status": choices(*sorted(QA_STATUS_VALUES))}),
            "include": array(choices(*BOARD_OVERVIEW_COLLECTIONS), minItems=1, maxItems=4, uniqueItems=True),
            "limit": LIMIT | {"maximum": PAGE_LIMIT_MAX},
            "current_status": IDENTIFIER,
            "scope_ref": resource_scope("story", *QUESTION_SCOPE_TYPES),
            "resource_type": choices(*RESOURCE_PARENT_TYPES),
            "evaluation_id": IDENTIFIER, "view": choices("all", "current", "previous"), "offset": REVISION,
            "traceability": {"oneOf": [
                traceability_report_selector(),
                *(model.model_json_schema() for model in TRACEABILITY_REQUESTS),
            ]},
            "context": closed({
                "profile": choices("summary", "detail", "full"), "include_knowledge": BOOLEAN,
                "include_mockups": BOOLEAN, "include_qa": BOOLEAN, "include_architecture": BOOLEAN,
                "include_superseded": BOOLEAN, "include_comments": BOOLEAN, "context_scope": choices("all", "gate"),
            }, allOf=[{
                "if": {"properties": {"context_scope": constant("gate")}, "required": ["context_scope"]},
                "then": {"properties": {"profile": constant("full")}, "required": ["profile"]},
            }]),
        }, "board_id", "target_type", allOf=[
            {
                "if": {"properties": {"profile": constant("research_decisions")}, "required": ["profile"]},
                "then": {"properties": {"target_type": choices("refinement", "spec")}, "required": ["target_id"]},
            },
            {
                "if": {"properties": {"profile": constant("code_evidence_matrix")}, "required": ["profile"]},
                "then": {"properties": {"target_type": constant("spec")}, "required": ["target_id"]},
            },
            {
                "if": {"required": ["qa_filter"]},
                "then": {
                    "required": ["profile"],
                    "properties": {"profile": constant("questions"), "target_type": choices("ideation", "refinement", "spec")},
                },
            },
            {
                "if": {"properties": {"profile": constant("choice_responses")}, "required": ["profile"]},
                "then": {
                    "required": ["target_id"], "properties": {"target_type": constant("choice_comment")},
                    "not": {"anyOf": [{"required": [field]} for field in ("cursor", "limit")]},
                },
                "else": {"properties": {"target_type": {"not": constant("choice_comment")}}},
            },
            {
                "if": {"properties": {"target_type": constant("traceability")}},
                "then": {
                    "required": ["traceability"],
                    "not": {"anyOf": [{"required": [field]} for field in ("target_id", "profile", "cursor", "limit")]},
                },
                "else": {"not": {"required": ["traceability"]}},
            },
            {
                "if": {"properties": {"profile": constant("context")}, "required": ["profile"]},
                "then": {
                    "properties": {"target_type": choices("ideation", "refinement", "spec", "card")},
                    "required": ["target_id"],
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                    "allOf": [
                        {
                            "if": {"properties": {"target_type": choices("ideation", "refinement")}},
                            "then": {"properties": {"context": {"not": {"required": ["include_superseded"]}}}},
                        },
                        {
                            "if": {"properties": {"target_type": choices("ideation", "refinement", "spec")}},
                            "then": {"properties": {"context": {"not": {"anyOf": [
                                {"required": ["include_comments"]}, {"required": ["context_scope"]},
                            ]}}}},
                        },
                    ],
                },
                "else": {"not": {"required": ["context"]}},
            },
            {
                "if": {"properties": {"profile": constant("evaluations")}, "required": ["profile"]},
                "then": {
                    "properties": {"target_type": constant("spec")},
                    "required": ["target_id"], "not": {"required": ["cursor"]},
                    "if": {"required": ["evaluation_id"]},
                    "then": {"not": {"anyOf": [{"required": [field]} for field in ("view", "offset", "limit")]}},
                },
                "else": {"not": {"anyOf": [{"required": [field]} for field in ("evaluation_id", "view")]}},
            },
            {
                "if": {"properties": {"profile": constant("history")}, "required": ["profile"]},
                "then": {
                    "properties": {
                        "target_type": choices(*PLANNING_HISTORY_TOOLS.values()),
                        "offset": {"maximum": PAGE_OFFSET_MAX}, "limit": {"default": 30},
                    },
                    "required": ["target_id"], "not": {"required": ["cursor"]},
                },
                "else": {
                    "properties": {"limit": {"maximum": LIMIT["maximum"]}},
                    "if": {"properties": {"profile": choices("evaluations", "overview")}, "required": ["profile"]},
                    "else": {"not": {"required": ["offset"]}},
                },
            },
            {
                "if": {"properties": {"profile": constant("native")}, "required": ["profile"]},
                "then": {
                    "properties": {"target_type": constant("resource")},
                    "required": ["scope_ref", "resource_type"],
                },
                "else": {
                    "not": {"required": ["resource_type"]},
                    "if": {"properties": {"profile": constant("knowledge")}, "required": ["profile"]},
                    "then": {
                        "properties": {
                            "target_type": constant("resource"),
                            "scope_ref": resource_scope(*RESOURCE_PARENT_TYPES["knowledge"], "card"),
                        },
                        "required": ["scope_ref"],
                    },
                    "else": {"not": {"required": ["scope_ref"]}},
                },
            },
            {
                "if": {"properties": {"profile": constant("project")}, "required": ["profile"]},
                "then": {"properties": {"target_type": constant("board")}},
            },
            {
                "if": {"properties": {"profile": constant("overview")}, "required": ["profile"]},
                "then": {
                    "properties": {"target_type": constant("board"), "offset": {"maximum": PAGE_OFFSET_MAX}},
                    "if": {"anyOf": [{"required": ["limit"]}, {"required": ["offset"]}]},
                    "then": {"required": ["include"]},
                },
                "else": {"not": {"required": ["include"]}},
            },
            {
                "if": {"properties": {"profile": constant("lifecycle")}, "required": ["profile"]},
                "then": {
                    "required": ["target_id"],
                    "properties": {"target_type": choices(*LIFECYCLE_SCOPE_TYPES)},
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
            },
            {
                "if": {"properties": {"profile": constant("allowed_transitions")}, "required": ["profile"]},
                "then": {
                    "properties": {"target_type": choices(*ALLOWED_TRANSITION_TARGETS)},
                    "anyOf": [{"required": ["target_id"]}, {"required": ["current_status"]}],
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
                "else": {"not": {"required": ["current_status"]}},
            },
            {
                "if": {"properties": {"target_type": constant("test_scenario")}},
                "then": {"required": ["profile"], "properties": {"profile": constant("allowed_transitions")}},
            },
            {
                "if": {"properties": {"target_type": constant("card")}},
                "then": {
                    "required": ["profile"],
                    "properties": {"profile": choices("lifecycle", "context", "allowed_transitions", "detail", "questions", "discussion")},
                    "allOf": [
                        {
                            "if": {"properties": {"profile": choices("questions", "discussion")}},
                            "then": {"required": ["target_id"]},
                        },
                        {
                            "if": {"properties": {"profile": constant("detail")}},
                            "then": {"required": ["target_id"], "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]}},
                        },
                    ],
                },
            },
            {
                "if": {"properties": {"target_type": constant("lineage")}, "required": ["target_type"]},
                "then": {
                    "required": ["target_id"],
                    "properties": {
                        "profile": choices("summary", "dependencies"),
                        "target_id": {"pattern": r"^(spec|card|ideation|refinement|story|amendment_hotfix_revision):[^:\s]+$"},
                        "cursor": {"maxLength": 256},
                    },
                },
            },
            {
                "if": {
                    "properties": {"target_type": constant("lineage"), "profile": constant("dependencies")},
                    "required": ["target_type", "profile"],
                },
                "then": {
                    "properties": {
                        "target_id": {"pattern": r"^(spec|card|ideation|refinement|story):[^:\s]+$"},
                    },
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
            },
            {
                "if": {"properties": {"target_type": constant("resource")}, "required": ["target_type"]},
                "then": {
                    "required": ["target_id"], "properties": {"profile": choices("full", "native", "knowledge")},
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
            },
            {
                "if": {"properties": {"target_type": constant("knowledge_proposal")}, "required": ["target_type"]},
                "then": {
                    "required": ["target_id"], "properties": {"profile": constant("full")},
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
            },
            {
                "if": {"properties": {"target_type": constant("design_system")}},
                "then": {
                    "required": ["target_id"], "properties": {"profile": choices(*DESIGN_SYSTEM_PROFILES)},
                    "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                },
            },
            {
                "if": {"properties": {"target_type": constant("context")}, "required": ["target_type"]},
                "then": {"properties": {"profile": constant("effective")}},
            },
            {
                "if": {"properties": {"target_type": constant("board")}, "required": ["target_type"]},
                "then": {
                    "properties": {"profile": choices("summary", "full", "project", "overview")},
                    "not": {"required": ["cursor"]},
                    "if": {"properties": {"profile": constant("overview")}, "required": ["profile"]},
                    "else": {"not": {"required": ["limit"]}},
                },
            },
            {
                "if": {
                    "properties": {
                        "target_type": choices("story", "ideation", "refinement", "spec", "task", "test", "bug"),
                    },
                    "required": ["target_type"],
                    "not": {"properties": {"profile": choices("evaluations", "context", "allowed_transitions", "history", "research_decisions", "code_evidence_matrix")}, "required": ["profile"]},
                },
                "then": {
                    "required": ["target_id"],
                    "if": {
                        "properties": {"profile": choices("questions", "discussion")}, "required": ["profile"],
                    },
                    "then": {
                        "properties": {"target_type": choices(*(kind for kind in QUESTION_SCOPE_TYPES if kind != "card"))},
                        "if": {"properties": {"profile": constant("discussion")}},
                        "then": {"properties": {"target_type": choices("task", "test", "bug")}},
                    },
                    "else": {
                        "properties": {"profile": choices("summary", "full", "lifecycle", "detail")},
                        "if": {"properties": {"profile": constant("detail")}, "required": ["profile"]},
                        "then": {"properties": {"target_type": constant("spec")}},
                        "not": {"anyOf": [{"required": ["cursor"]}, {"required": ["limit"]}]},
                    },
                },
            },
        ]),
        "pulse_next": closed({
            **board, "target_type": targets, "target_id": IDENTIFIER, **paging,
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "validation_cycle": closed({
                "include_previous": {"type": "boolean", "default": False},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                "include_planning": {"type": "boolean", "default": False},
            }),
            "validation_id": IDENTIFIER,
            "board_blockers": closed({
                "stale_hours": {"type": "integer", "minimum": 1, "default": 72},
                "filter_type": {"type": "string", "default": ""},
            }),
        }, "board_id", "target_type", "target_id", allOf=[
            {
                "if": {"required": ["board_blockers"]},
                "then": {"properties": {"target_type": constant("board")}},
            },
            {
                "if": {"required": ["validation_cycle"]},
                "then": {"properties": {"target_type": constant("spec")}},
            },
            {
                "if": {"required": ["validation_id"]},
                "then": {"properties": {"target_type": choices("task", "test", "bug")}},
            },
        ]),
        "pulse_discovery_save": closed(
            {**discovery_scope, **discovery_edits}, *discovery_scope, allOf=discovery_conditions,
        ),
        "pulse_spec_save": {"type": "object", "oneOf": [
            closed({**spec_authoring, "patch": spec_create}, *spec_authoring, "patch"),
            closed({**spec_edit, "patch": spec_patch}, *spec_edit, "patch"),
            closed({**spec_edit, "project_structure_batch": closed({
                "expected_structure_revision": REVISION,
                "operations": array(ref("ProjectStructureMutation"), minItems=1, maxItems=500),
            }, "expected_structure_revision", "operations")}, *spec_edit, "project_structure_batch"),
            closed({**spec_edit, "code_evidence_link": closed(evidence_link_fields, *evidence_link_fields)},
                   *spec_edit, "code_evidence_link"),
        ]},
        "pulse_requirement_save": {"oneOf": requirement_variants, "$defs": requirement_definitions},
        "pulse_criterion_save": versioned_spec_child(
            "criterion_id", criterion, closed(criterion["properties"], minProperties=1),
        ),
        "pulse_scenario_save": versioned_spec_child("scenario_id", scenario_create, scenario_patch),
        "pulse_card_save": {"type": "object", "oneOf": card_variants, "$defs": card_definitions},
        "pulse_report_progress": closed({
            **board, "card_id": IDENTIFIER, **concurrent, "summary": TEXT,
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "request_id": IDENTIFIER | {"pattern": r"\S"},
            "expected_revision": {"type": "integer", "minimum": 1},
            "expected_spec_revision": {"type": "integer", "minimum": 1},
            "criterion_results": array(ref("LiteCriterionResult"), minItems=1, maxItems=100),
            "scenario_results": array(ref("LiteScenarioResult"), minItems=1, maxItems=100),
        }, "board_id", "card_id", "request_id", "expected_revision", "expected_spec_revision",
            anyOf=[{"required": [field]} for field in ("criterion_results", "scenario_results", "summary")]),
        "pulse_resource_save": resource_save_input(models),
        "pulse_relation_save": relation,
        "pulse_decision_save": {"oneOf": [
            *versioned_spec_child(
                "decision_id", closed(decision_fields, "title", "rationale"),
                closed({key: value for key, value in decision_fields.items() if key != "supersedes_decision_id"},
                       minProperties=1),
                scope_ref=closed({"type": constant("spec"), "id": IDENTIFIER}, "type", "id"),
            )["oneOf"],
            *versioned_spec_child(
                "decision_id", closed(research_decision_fields(), "unknown", "status"),
                closed(research_decision_fields(), minProperties=1),
                scope_ref=research_decision_arguments()["properties"]["scope_ref"],
            )["oneOf"],
        ]},
        "pulse_message_post": message_input(),
        "pulse_transition": {"type": "object", "oneOf": transition_variants},
        "pulse_retire": {"type": "object", "oneOf": retire_variants},
        "pulse_knowledge_search": closed({
            "board_id": spec_authoring["board_id"],
            "query": TEXT | {"pattern": r"\S", "maxLength": NATURAL_QUERY_MAX_CHARS},
            "scope": closed({
                "type": choices("board", "ideation", "refinement", "spec", *CARD_SCOPE_TYPES), "id": IDENTIFIER,
            }, "type", "id"),
            **paging,
        }, "query"),
        "pulse_knowledge_cypher": closed({
            "board_id": spec_authoring["board_id"],
            "cypher": TEXT | {
                "pattern": r"\S", "maxLength": 4000,
                "description": "A read-only Cypher query. Give every node an alias and use named endpoints for each hop.",
            },
            "params": {
                "type": "object", "maxProperties": 32,
                "description": "Values for parameters such as $term in the Cypher query.",
            },
            "max_rows": {
                "type": "integer", "minimum": 1, "maximum": 100, "default": 25,
                "description": "Maximum rows to return. Narrow the query if truncated is true.",
            },
        }, "board_id", "cypher"),
        "pulse_knowledge_propose": closed({
            **spec_authoring, "scope_ref": ref("LiteKnowledgeScope"),
            "proposal": ref("LiteKnowledgeProposalDraft"),
            "source_refs": array(ref("LiteKnowledgeSource"), minItems=1, maxItems=25, uniqueItems=True),
        }, "board_id", "scope_ref", "request_id", "proposal", "source_refs"),
    }


def lite_gate_result_schema() -> dict:
    configurations = {
        "lite_scope_progress": {
            "implementation_results_required": BOOLEAN,
            "criterion_links_required": BOOLEAN,
            "scenario_results_required": BOOLEAN,
        },
        "core_sdlc_registry_v1": {
            "registry_gate": TEXT,
            "preconditions": array({"type": "string"}),
            "policy_compliance": BOOLEAN,
        },
        "relational_source": {"mode": {"enum": ["advisory", "blocking"]}},
        "core_ambiguity_gate_v1": {
            "maximum_score": {"type": "integer", "minimum": 1, "maximum": 5},
            "reason_code": choices(*(reason.value for reason in AmbiguityGateReason)),
        },
    }
    return closed({
        "id": IDENTIFIER, "enabled": BOOLEAN, "severity": choices("advisory", "blocking"),
        "scope": ref("LiteEntityReference"), "revision": REVISION,
        "evaluation_reason": TEXT, "result": choices("pass", "fail", "skipped"),
        "origin": choices(*configurations), "configuration": {"type": "object"},
    }, "id", "enabled", "scope", "revision", "evaluation_reason", "result",
        dependentRequired={"origin": ["configuration"], "configuration": ["origin"]},
        allOf=[{
            "if": {"required": ["origin"], "properties": {"origin": constant(origin)}},
            "then": {"properties": {"configuration": {
                "type": "object", "properties": fields,
                "required": list(fields), "additionalProperties": False,
            }}},
        } for origin, fields in configurations.items()])


def lite_models() -> dict:
    pending_fields = {
        "id": IDENTIFIER, "kind": IDENTIFIER, "source_ref": ref("LiteEntityReference"),
        "blocking": BOOLEAN, "reason": TEXT, "next_action": IDENTIFIER,
    }
    research_fields = research_decision_fields()
    text_requirement = {
        "text": TEXT,
        "status": choices("active", "superseded", "revoked"),
        "linked_task_ids": nullable(array(IDENTIFIER, uniqueItems=True)),
    }
    proposal_text = {
        "title": TEXT | {"pattern": r"\S", "maxLength": 200},
        "body": TEXT | {"pattern": r"\S", "maxLength": 20000},
        "supersedes": array(IDENTIFIER, maxItems=25, uniqueItems=True),
    }
    citation = {
        "type": choices(*KNOWLEDGE_SOURCE_TYPES), "id": IDENTIFIER,
        "scope_ref": closed({"type": choices(*QUESTION_SCOPE_TYPES), "id": IDENTIFIER}, "type", "id"),
        "revision": {"anyOf": [REVISION, IDENTIFIER]},
    }
    knowledge_fields = {
        "id": IDENTIFIER, "title": nullable({"type": "string"}), "description": nullable({"type": "string"}),
        "mime_type": TEXT, "content": nullable({"type": "string"}), "content_hash": SHA256,
        "governance": closed({
            "authority": constant("advisory"), "metadata_status": choices("complete", "omitted"),
            "missing_fields": array(TEXT), "metadata": nullable({"type": "object"}),
        }, "authority", "metadata_status", "missing_fields", "metadata"),
    }
    knowledge_assignment = {
        "assignment_id": IDENTIFIER, "mode": nullable(TEXT), "state": nullable(TEXT),
        "stale": BOOLEAN, "origin_class": nullable(TEXT),
    }
    knowledge_metadata = {
        **knowledge_fields,
        **dict.fromkeys((
            "ideation_id", "refinement_id", "spec_id", "card_id", "story_id", "source",
            "source_type", "source_id", "source_title", "source_kb_id", "root_source_kb_id",
            "immediate_parent_kb_id", "created_by", "created_at", "updated_at",
        ), {"type": "string"}),
        "source_version": {"type": ["string", "integer"]},
        "knowledge_assignment": closed(knowledge_assignment, *knowledge_assignment),
    }
    stored_text = {"type": "string"}
    stored_children = {"type": "object"}
    requirement_items = array({"anyOf": [stored_children, stored_text]})
    spec_detail_fields = {
        "id": IDENTIFIER, "board_id": IDENTIFIER, "title": stored_text,
        "description": nullable(stored_text), "context": nullable(stored_text),
        "functional_requirements": nullable(requirement_items),
        "technical_requirements": nullable(requirement_items),
        "acceptance_criteria": nullable(requirement_items),
        "project_structure": nullable(array(stored_children)), "project_structure_revision": REVISION,
        "project_structure_digest": nullable(SHA256),
        "test_scenarios": array(stored_children), "business_rules": array(stored_children),
        "api_contracts": array(ref("ApiContract")), "decisions": array(stored_children),
        **dict.fromkeys((
            "skip_test_coverage", "skip_rules_coverage", "skip_trs_coverage", "skip_contract_coverage",
            "skip_decisions_coverage", "skip_ir_coverage", "skip_or_coverage", "skip_code_evidence_coverage",
            "skip_code_evidence_coverage_global", "skip_code_evidence_coverage_effective",
        ), BOOLEAN),
        "status": choices(*(status.value for status in SpecStatus)),
        "cancellation_reason": nullable(stored_text), "cancelled_by": nullable(stored_text),
        "cancelled_at": nullable(stored_text), "edition": REVISION, "version": REVISION,
        "assignee_id": nullable(stored_text), "created_by": stored_text, "created_at": stored_text,
        "updated_at": stored_text, "labels": nullable(array(stored_text)), "ideation_id": nullable(IDENTIFIER),
        "refinement_id": nullable(IDENTIFIER), "archived": BOOLEAN, "pre_archive_status": nullable(stored_text),
    }
    spec_card = {
        "id": IDENTIFIER, "title": stored_text, "status": choices(*(status.value for status in CardStatus)),
        "priority": choices(*(priority.value for priority in CardPriority)), "assignee_id": nullable(stored_text),
    }
    spec_detail_fields["cards"] = array(closed(spec_card, *spec_card))
    return {
        # SpecCreate exposes free-form objects for these rows. Use the typed
        # fields from SpecTextRequirement and TechnicalRequirement in the UI.
        "FunctionalRequirement": closed({
            **text_requirement, "title": nullable(TEXT),
        }, "text"),
        "TechnicalRequirement": closed({
            **text_requirement, "notes": nullable(TEXT),
            "verification": nullable(ref("RequirementVerification")),
        }, "text"),
        "LiteEntityReference": closed({"type": IDENTIFIER, "id": IDENTIFIER}, "type", "id"),
        "LiteSpecDetail": closed({
            **spec_detail_fields,
            "integration_requirements": array(stored_children),
            "observability_requirements": array(stored_children),
        }, *spec_detail_fields),
        "LiteKnowledgeListItem": closed(
            {key: schema for key, schema in knowledge_metadata.items() if key != "content"},
            *(key for key in knowledge_fields if key != "content"),
        ),
        "LiteKnowledgeDetail": closed(knowledge_metadata, *knowledge_fields),
        "LiteTraceabilityResolvedKnowledge": closed({
            **{key: value for key, value in knowledge_metadata.items() if key != "content"},
            "source_id": nullable(IDENTIFIER), "source_title": nullable(stored_text),
            "reference_type": choices("direct", "parent_spec"),
        }, *(key for key in knowledge_fields if key != "content"),
            "source_id", "source_title", "source_type", "reference_type"),
        "LiteDesignSystemItem": closed({
            "id": IDENTIFIER, "scope": choices("global", "inline"), "board_id": nullable(IDENTIFIER),
            "title": TEXT, "version": {"type": "integer", "minimum": 1},
            "status": choices("active", "draft", "archived"), "owner_id": IDENTIFIER,
            "created_at": nullable(TEXT), "updated_at": nullable(TEXT),
            "profile": choices(*DESIGN_SYSTEM_PROFILES),
            "payload": nullable({"type": "object"}), "payload_available": {"type": "boolean"},
        }, "id", "scope", "board_id", "title", "version", "status", "owner_id", "created_at", "updated_at", "profile", allOf=[{
            "if": {"properties": {"profile": constant("summary")}},
            "then": {"required": ["payload_available"], "not": {"required": ["payload"]}},
            "else": {"required": ["payload"], "not": {"required": ["payload_available"]}},
        }]),
        "LiteDependencyGraph": closed({
            "board_id": IDENTIFIER, "view": constant("dependency"), "dependency_scope": constant("lineage"),
            "selected": ref("LiteGraphSelection"),
            "root_entity": closed({
                "type": IDENTIFIER, "id": IDENTIFIER, "title": TEXT, "status": nullable(IDENTIFIER),
            }, "type", "id", "title", "status"),
            "resolution_path": array(ref("LiteEntityReference")),
            "lineage_node_ids": array(IDENTIFIER), "lineage_entities": array(ref("LiteGraphSelection")),
            "nodes": array(ref("LiteDependencyNode")),
            "edges": array(closed({
                "id": IDENTIFIER, "source": IDENTIFIER, "target": IDENTIFIER,
                "relationship": constant("precedes"), "dependency_id": IDENTIFIER,
            }, "id", "source", "target", "relationship", "dependency_id")),
            "summary": {"type": "object", "additionalProperties": REVISION},
            "warnings": array(TEXT),
        }, "board_id", "view", "dependency_scope", "selected", "root_entity", "resolution_path",
            "lineage_node_ids", "lineage_entities", "nodes", "edges", "summary", "warnings"),
        "LiteGraphSelection": closed({
            "entity_type": IDENTIFIER, "entity_id": IDENTIFIER,
        }, "entity_type", "entity_id"),
        "LiteDependencyNode": closed({
            "id": IDENTIFIER, "entity_type": IDENTIFIER, "entity_id": IDENTIFIER,
            "title": TEXT, "label": TEXT, "status": nullable(IDENTIFIER),
            "stage": {"type": "integer"}, "card_type": choices("normal", "test", "bug"),
            "summary": {"oneOf": [
                closed({"archived": BOOLEAN, "edition": REVISION, "version": REVISION}, "archived", "edition", "version"),
                closed({"archived": BOOLEAN, "spec_id": nullable(IDENTIFIER)}, "archived", "spec_id"),
            ]},
        }, "id", "entity_type", "entity_id", "title", "label", "status", "stage", "summary"),
        "LiteFilter": closed({
            "status": IDENTIFIER, "query": TEXT | {"maxLength": 500},
            "parent_id": IDENTIFIER, "assignee_id": IDENTIFIER,
            "include_archived": BOOLEAN | {"default": False},
            "kind": choices("functional", "technical", "business_rule", "api_contract", "integration", "observability"),
            "parent_type": choices("story", "ideation", "refinement", "spec", "card"),
            "resource_type": choices("knowledge_base", "architecture", "mockup"),
            "mime_type": {"type": "string"},
            "screen_type": {"type": "string"}, "include_content": BOOLEAN,
            "include_inactive": BOOLEAN, "scenario_type": choices(*VALID_SCENARIO_TYPES),
            "linked": {"anyOf": [choices("linked", "unlinked"), BOOLEAN]},
            "priority": choices(*(item.value for item in CardPriority)),
            "labels": {"anyOf": [IDENTIFIER, array(IDENTIFIER)]},
            "derivation_pending": BOOLEAN, "converted": BOOLEAN,
        }),
        "LiteEffectiveResourceItem": closed({
            "resource_type": choices("knowledge_base", "architecture", "mockup"),
            "canonical_unique_resource_id": TEXT, "versioned_projection_id": TEXT, "root_id": TEXT,
            "resource_version": nullable(TEXT), "representative_resource_id": nullable(TEXT),
            "title": nullable(TEXT), "attachment_kind": nullable(TEXT), "inherited": BOOLEAN,
            "provenance": closed({
                name: nullable(TEXT) for name in (
                    "source_entity_type", "source_entity_id", "source_entity_title",
                    "origin_class", "source_revision", "source_content_sha256",
                )
            }, "source_entity_type", "source_entity_id", "source_entity_title",
               "origin_class", "source_revision", "source_content_sha256"),
            "stale": BOOLEAN, "superseded": BOOLEAN,
            "relevance_links": array(ref("KnowledgeRelevanceLinkRequest")),
            "body": {"type": ["object", "array", "string"]},
            "body_ref": closed({
                "resource_type": choices("knowledge_base", "architecture", "mockup"), "resource_id": nullable(TEXT),
            }, "resource_type", "resource_id"),
            "body_omitted_reason": IDENTIFIER,
        }, "resource_type", "canonical_unique_resource_id", "versioned_projection_id", "root_id",
           "resource_version", "representative_resource_id", "title", "attachment_kind", "inherited",
           "provenance", "stale", "superseded", "relevance_links"),
        "LiteSpecListItem": closed({
            "id": IDENTIFIER, "spec_id": IDENTIFIER,
            "entity_type": choices("requirement", "criterion", "scenario", "decision"),
            "kind": choices("functional", "technical", "business_rule", "api_contract", "integration",
                            "observability", "acceptance_criterion", "test_scenario", "decision"),
            "title": {"type": "string"}, "status": nullable(IDENTIFIER),
            "detail": {"type": "object"},
        }, "id", "spec_id", "entity_type", "kind", "title", "status", allOf=[
            {
                "if": {"properties": {"kind": constant(kind)}, "required": ["kind"]},
                "then": {"properties": {"entity_type": constant(entity_type), "detail": ref(dto)}},
            }
            for kind, entity_type, dto in (
                ("functional", "requirement", "FunctionalRequirement"),
                ("technical", "requirement", "TechnicalRequirement"),
                ("business_rule", "requirement", "BusinessRule"),
                ("api_contract", "requirement", "ApiContract"),
                ("integration", "requirement", "IntegrationRequirement"),
                ("observability", "requirement", "ObservabilityRequirement"),
                ("acceptance_criterion", "criterion", "LiteCriterionDetail"),
                ("test_scenario", "scenario", "TestScenario"),
                ("decision", "decision", "Decision"),
            )
        ]),
        "LiteCriterionDetail": {
            "type": "object",
            "required": ["id", "text"],
            "properties": {
                "id": IDENTIFIER, "text": TEXT, "title": nullable(TEXT), "locale": nullable(IDENTIFIER),
                "status": nullable(IDENTIFIER), "notes": nullable({"type": "string"}),
                "linked_task_ids": nullable(array(IDENTIFIER)),
                "verification_profile": nullable(choices("functional", "integration", "technical", "operational")),
                "requirement_links": nullable(array(ref("CriterionRequirementLink"))),
            },
        },
        "LiteCriterionResult": closed({
            "criterion_id": IDENTIFIER, "status": choices("done", "pending", "blocked"), "summary": TEXT,
        }, "criterion_id", "status"),
        "LiteScenarioResult": closed({
            "scenario_id": IDENTIFIER, "status": choices("passed", "failed", "blocked", "not_run", "stale"),
            "validated_revision": REVISION, "notes": TEXT, "evidence": ref("TestScenarioEvidence"),
        }, "scenario_id", "status", "validated_revision"),
        "LiteChoice": closed({
            "id": IDENTIFIER | {"pattern": r"\S"}, "label": TEXT | {"pattern": r"\S"},
            "recommended": BOOLEAN, "tradeoff": nullable({"type": "string"}),
        }, "id", "label"),
        "LiteKnowledgeScope": closed({"type": choices(*KNOWLEDGE_SCOPE_TYPES), "id": IDENTIFIER}, "type", "id"),
        "LiteLifecycleState": closed({
            "entity_ref": closed({"type": choices(*LIFECYCLE_SCOPE_TYPES), "id": IDENTIFIER}, "type", "id"),
            "status": IDENTIFIER, "archived": BOOLEAN,
        }, "entity_ref", "status", "archived"),
        "LiteKnowledgeSource": closed(citation, "type", "id", allOf=[{
            "if": {"properties": {"type": choices(*KNOWLEDGE_SCOPE_TYPES, "kg_node")}},
            "then": {"not": {"required": ["scope_ref"]}},
        }]),
        "LiteKnowledgeProposalDraft": closed(proposal_text, "title", "body"),
        "LiteKnowledgeProposal": closed({
            **proposal_text, "id": IDENTIFIER, "board_id": IDENTIFIER, "scope_ref": ref("LiteKnowledgeScope"),
            "source_refs": array(closed({
                **citation, "digest_revision": IDENTIFIER,
            }, "type", "id", "revision"), minItems=1, maxItems=25),
            "revision": constant(1), "status": constant("pending"),
            "created_by": IDENTIFIER, "created_at": {"type": "string", "format": "date-time"},
        }, "id", "board_id", "scope_ref", "source_refs", "title", "body", "supersedes",
            "revision", "status", "created_by", "created_at"),
        "LiteError": closed({
            "code": choices("VALIDATION_ERROR", "CONFLICT", "POLICY_BLOCKED", "NOT_FOUND", "UNSUPPORTED_ACTION", "STORE_INCOMPATIBLE"),
            "message": TEXT, "details": {"type": "object"}, "retryable": BOOLEAN,
        }, "code", "message", "details", "retryable"),
        "LiteMetric": closed({
            "completed": {"type": "integer", "minimum": 0},
            "total": {"type": "integer", "minimum": 0},
            "percent": {"oneOf": [{"type": "integer", "minimum": 0, "maximum": 100}, constant("unknown")]},
        }, "completed", "total", "percent"),
        "LitePending": closed(pending_fields, *pending_fields),
        "LiteResearchPending": closed({
            **pending_fields, "kind": constant("research_decision"), "blocking": constant(False),
            "command": closed({"tool": constant("pulse_decision_save"), "arguments": research_decision_arguments()},
                              "tool", "arguments"),
        }, *pending_fields, "command"),
        "LiteResearchDecision": closed({
            "decision_id": IDENTIFIER, "entry_id": IDENTIFIER, "head_revision": REVISION,
            "content": closed(research_fields, *research_fields),
        }, "decision_id", "entry_id", "head_revision", "content"),
        "LiteGateResult": lite_gate_result_schema(),
        "LiteBoardBlockers": board_blockers_schema(),
    }


def traceability_report_schema() -> dict:
    from core.models.spec_coverage_query import CoverageSummary
    from core.ports.traceability import CodeTraceabilityReportSummary

    text = {"type": "string"}
    identity = {"id": IDENTIFIER, "title": text, "status": IDENTIFIER}
    stored_ref = nullable(IDENTIFIER)

    def typed(fields: dict) -> dict:
        return closed(fields, *fields)

    def counts(*names: str) -> dict:
        return typed(dict.fromkeys(names, REVISION))

    drilldown = typed({
        "available": BOOLEAN, "include_artifacts": constant(True), "tool_name": constant("pulse_read"),
        "entity_type": choices("ideation", "refinement", "spec", "card"), "entity_id": IDENTIFIER,
        "arguments": typed({
            "board_id": IDENTIFIER, "target_type": constant("traceability"),
            "traceability": traceability_report_selector() | {"required": ["view", "include_artifacts"]},
        }),
    })
    summary = typed({
        **dict.fromkeys(("mockups_count", "knowledge_bases_count", "architecture_designs_count"), REVISION),
        "artifact_ids": typed(dict.fromkeys(
            ("mockups", "knowledge_bases", "architecture_designs"), array(stored_ref),
        )),
        "artifact_drilldown": drilldown,
    })
    mockup = {"id": stored_ref, "title": nullable(text), "origin_id": stored_ref}
    architecture = {
        "id": IDENTIFIER, "title": text, "parent_type": text,
        "source_design_id": stored_ref, "version": REVISION,
    }
    artifacts = typed({
        "mockups": array(typed(mockup)), "knowledge_bases": array(ref("LiteKnowledgeListItem")),
        "architecture_designs": array(typed(architecture)),
    })
    source = {
        "source_type": choices("card", "spec"), "source_id": stored_ref,
        "source_title": nullable(text), "reference_type": choices("direct", "parent_spec"),
    }
    resolved_mockup = {
        **mockup, **source, "description": nullable(text), "screen_type": nullable(text),
        "source": text, "html_content": text, "annotations": array(ref("MockupAnnotation")), "order": REVISION,
    }
    resolved_architecture = {
        **architecture, **source, "parent_id": stored_ref, "source_ref": stored_ref,
        "source_version": nullable(REVISION),
    }
    resolved = typed({
        "knowledge_bases": array(ref("LiteTraceabilityResolvedKnowledge")),
        "screen_mockups": array(closed(resolved_mockup, *mockup, *source, "description", "screen_type")),
        "architecture_designs": array(typed(resolved_architecture)),
    })

    def node(fields: dict, *, card: bool = False, optional: tuple = ()) -> dict:
        full_fields = {"artifacts": ref("LiteTraceabilityArtifacts")}
        if card:
            full_fields["resolved_artifacts"] = ref("LiteTraceabilityResolvedArtifacts")
        return closed(
            {**identity, **fields, "artifact_summary": ref("LiteTraceabilityArtifactSummary"), **full_fields},
            *identity, *(key for key in fields if key not in optional),
            oneOf=[
                {"required": ["artifact_summary"], "not": {"anyOf": [{"required": [key]} for key in full_fields]}},
                {"required": list(full_fields), "not": {"required": ["artifact_summary"]}},
            ],
        )

    bug = typed({
        "severity": nullable(text), "expected_behavior": nullable(text), "observed_behavior": nullable(text),
        "linked_test_task_ids": array(IDENTIFIER),
    })
    card = node({
        "card_type": choices("normal", "test", "bug"), "test_scenario_ids": array(IDENTIFIER),
        "origin_task_id": stored_ref, "conclusions_count": REVISION, "validations_count": REVISION, "bug": bug,
    }, card=True, optional=("bug",))
    dependency = typed({
        "dependency_id": IDENTIFIER, "prerequisite_spec_id": IDENTIFIER, "title": text, "status": IDENTIFIER,
        "archived": BOOLEAN, "edition": REVISION, "version": REVISION, "satisfied": BOOLEAN,
    })
    coverage = CoverageSummary.model_json_schema()
    aliases = {
        **dict.fromkeys((
            "acceptance_criteria_total", "acceptance_criteria_covered", "test_scenarios_total",
            "business_rules_total", "api_contracts_total", "integration_requirements_total",
            "observability_requirements_total",
        ), REVISION),
        "uncovered_indices": array(REVISION),
    }
    spec = node({
        "ideation_id": stored_ref, "refinement_id": stored_ref,
        "dependency_readiness": typed({
            "can_start": BOOLEAN, "active_dependency_count": REVISION, "unmet_count": REVISION,
            "dependencies": array(dependency), "blockers": array(dependency),
        }),
        "coverage_summary": typed({**coverage["properties"], **aliases}),
        "cards": array(card),
        "tests": array(typed({
            "id": stored_ref, "title": nullable(text), "status": nullable(text),
            "linked_criteria": array({"anyOf": [text, REVISION]}), "linked_task_ids": array(IDENTIFIER),
        })),
        "bugs": array(typed({**identity, "origin_task_id": stored_ref, "bug": bug})),
        "card_counts": counts("total", "normal", "test", "bug", "done"),
    })
    return typed({
        "board_id": IDENTIFIER, "filters": typed({"ideation_id": stored_ref, "spec_id": stored_ref}),
        "summary": counts(
            "stories", "ideations", "refinements", "specs", "orphan_specs", "cards",
            "specs_blocked_by_dependencies", "spec_dependency_blockers",
        ),
        "ideations": array(node({
            "stories": array(typed({**identity, "topic_id": stored_ref, "mockups_count": REVISION})),
            "refinements": array(node({"specs": array(ref("LiteTraceabilitySpec"))})),
            "direct_specs": array(ref("LiteTraceabilitySpec")),
        })),
        "orphan_specs": array(ref("LiteTraceabilitySpec")),
        "code_traceability": counts(*CodeTraceabilityReportSummary.__annotations__),
    }) | {"$defs": {
        "LiteTraceabilitySpec": spec,
        "LiteTraceabilityArtifactSummary": summary,
        "LiteTraceabilityArtifacts": artifacts,
        "LiteTraceabilityResolvedArtifacts": resolved,
    }}


def output_for() -> dict:
    from pulse_lite.inbound.lite_mcp_traceability import TRACEABILITY_RESPONSES

    traceability_models = [("sdlc", "LiteTraceabilityReport", traceability_report_schema())]
    for model in TRACEABILITY_RESPONSES:
        schema = model.model_json_schema(mode="serialization", ref_template="#/$defs/LiteTraceability{model}")
        schema["$defs"] = {f"LiteTraceability{name}": body for name, body in schema.get("$defs", {}).items()}
        traceability_models.append((model.model_fields["view"].annotation.__args__[0],
                                    f"LiteTraceability{model.__name__}", schema))
    traceability_results = [(view, ref(name)) for view, name, _ in traceability_models]
    discovery = {"anyOf": [ref(model) for model in ("StoryResponse", "IdeationResponse", "RefinementResponse")]}
    discovery_relation = closed({
        "source_ref": TEXT, "target_ref": TEXT, "provenance_ref": TEXT,
        "relation": choices("derived_from", "feeds_ideation"),
    }, "source_ref", "target_ref", "provenance_ref", "relation")
    resource = {"anyOf": [
        ref(model) for model in (
            "SpecKnowledgeResponse", "IdeationKnowledgeResponse", "RefinementKnowledgeResponse",
            "ArchitectureDesignResponse", "ScreenMockup", "AttachmentResponse",
        )
    ]}
    typed_requirements = ("BusinessRule", "ApiContract", "IntegrationRequirement", "ObservabilityRequirement")
    requirement = {"anyOf": [
        ref(model) for model in ("FunctionalRequirement", "TechnicalRequirement", *typed_requirements)
    ]}
    criterion_entry = {"anyOf": [{"type": "string"}, {"type": "object"}]}
    history_entry = {
        "id": IDENTIFIER, "action": IDENTIFIER, "actor_type": IDENTIFIER,
        "actor_id": {"type": "string"}, "actor_name": {"type": "string"},
        "changes": nullable(array(ref("SpecHistoryChange"))), "summary": nullable({"type": "string"}),
        "version": nullable({"type": "integer"}), "created_at": {"type": "string"},
    }
    history_page = {
        "count": REVISION, "total": REVISION,
        "offset": REVISION | {"maximum": PAGE_OFFSET_MAX},
        "limit": {"type": "integer", "minimum": 1, "maximum": PAGE_LIMIT_MAX},
        "next_offset": nullable(REVISION | {"maximum": PAGE_OFFSET_MAX}),
        "has_more": BOOLEAN, "truncated": BOOLEAN,
        "history": array(closed(history_entry, *history_entry)),
    }
    compact_card_fields = {
        "id": IDENTIFIER, "title": TEXT, "description": TEXT,
        "status": choices(*(item.value for item in CardStatus)),
        "priority": choices(*(item.value for item in CardPriority)),
        "position": {"type": "integer"}, "assignee_id": IDENTIFIER, "spec_id": IDENTIFIER,
        "due_date": TEXT, "labels": array(TEXT), "archived": BOOLEAN,
    }
    compact_card_required = ("id", "status", "priority", "position", "archived")
    compact_card_list_item = closed({
        **compact_card_fields, "test_scenario_ids": array(IDENTIFIER),
    }, *compact_card_required)
    compact_card_detail = closed({
        **compact_card_fields, "board_id": IDENTIFIER, "details": TEXT, "subject_version": REVISION,
        "created_by": IDENTIFIER, "created_at": TEXT, "updated_at": TEXT,
        "pre_archive_status": choices(*(item.value for item in CardStatus)),
        "cancellation_reason": TEXT, "cancelled_by": IDENTIFIER, "cancelled_at": TEXT,
        "attachments": array(closed({
            "id": IDENTIFIER, "filename": TEXT, "mime_type": TEXT, "size": REVISION, "uploaded_by": IDENTIFIER,
        }, "id")),
        "qa_items": array(closed({
            "id": IDENTIFIER, "question": TEXT, "answer": TEXT, "asked_by": IDENTIFIER, "answered_by": IDENTIFIER,
        }, "id")),
        "comments": array(closed({"id": IDENTIFIER, "content": TEXT, "author_id": IDENTIFIER, "created_at": TEXT}, "id")),
    }, *compact_card_required, "board_id", "subject_version")
    card_page = {
        "total_all": REVISION, "filtered_count": REVISION,
        "offset": REVISION | {"maximum": PAGE_OFFSET_MAX},
        "limit": {"type": "integer", "minimum": 1, "maximum": PAGE_LIMIT_MAX},
        "include_archived": BOOLEAN,
    }
    board_overview_entity = {
        "id": IDENTIFIER, "title": {"type": "string"}, "status": IDENTIFIER,
        "labels": nullable(array({"type": "string"})), "edition": REVISION, "version": REVISION,
    }
    board_overview_collections = {
        "ideations": {**board_overview_entity, "complexity": nullable(IDENTIFIER)},
        "specs": board_overview_entity,
        "cards": {
            "id": IDENTIFIER, "title": {"type": "string"}, "description": nullable({"type": "string"}),
            "status": IDENTIFIER, "position": {"type": "integer"}, "assignee_id": nullable(IDENTIFIER),
            "spec_id": nullable(IDENTIFIER), "due_date": nullable(TEXT), "labels": nullable(array({"type": "string"})),
        },
        "agents": {
            "id": IDENTIFIER, "name": {"type": "string"}, "description": nullable({"type": "string"}), "is_active": BOOLEAN,
        },
    }
    design_version = nullable({"anyOf": [REVISION, {"type": "string", "pattern": "^[0-9]+$"}]})
    design_flags = {"configured": BOOLEAN, "resolvable": BOOLEAN, "mandate": BOOLEAN, "gate_mode": TEXT}
    overview_design_ref = {
        **design_flags, "source": choices("board_link", "default_snapshot"),
        "design_system_id": nullable(IDENTIFIER), "title": nullable({"type": "string"}),
        "status": nullable(IDENTIFIER), "scope": nullable(IDENTIFIER),
        "version": design_version, "pinned_version": design_version, "catalog_version": nullable(REVISION),
        "version_is_current": BOOLEAN, "exists": BOOLEAN,
    }
    overview_design = {
        **design_flags, "effective": nullable(closed(overview_design_ref, *overview_design_ref)),
    }
    board_overview = {
        "id": IDENTIFIER, "name": {"type": "string"}, "description": nullable({"type": "string"}),
        "owner_id": IDENTIFIER, "settings": {"type": "object"}, "created_at": TEXT, "updated_at": TEXT,
        "design_system": closed(overview_design, *overview_design),
        "counts": closed(dict.fromkeys(BOARD_OVERVIEW_COLLECTIONS, REVISION), *BOARD_OVERVIEW_COLLECTIONS),
    }
    board_overview_result = closed({
        **board_overview,
        **{key: array(closed(fields, *fields)) for key, fields in board_overview_collections.items()},
        "collection_page": closed({
            "offset": REVISION | {"maximum": PAGE_OFFSET_MAX}, "limit": LIMIT,
            "next_offset": nullable(REVISION | {"maximum": PAGE_OFFSET_MAX}),
        }, "offset", "limit", "next_offset"),
    }, *board_overview, allOf=[{
        "if": {"anyOf": [{"required": [kind]} for kind in BOARD_OVERVIEW_COLLECTIONS]},
        "then": {"required": ["collection_page"]},
        "else": {"not": {"required": ["collection_page"]}},
    }])
    board_row = {
        "id": IDENTIFIER, "description": nullable({"type": "string"}),
        "archived": BOOLEAN, "created_at": TEXT, "updated_at": TEXT,
    }
    board_work = {
        **board_row, "title": {"type": "string"}, "status": IDENTIFIER,
        "labels": nullable(array({"type": "string"})), "assignee_id": nullable(IDENTIFIER),
    }
    board_versioned_work = {
        **board_work, "edition": REVISION, "version": REVISION, "pre_archive_status": nullable(IDENTIFIER),
    }
    native_board_items = {
        "spec": board_versioned_work,
        "ideation": {
            **board_versioned_work, "problem_statement": nullable({"type": "string"}),
            "complexity": nullable(IDENTIFIER), "active_refinement_count": REVISION,
            "active_spec_count": REVISION, "derivation_pending": BOOLEAN,
        },
        "refinement": {
            **board_versioned_work, "in_scope": nullable(array({"type": "string"})),
            "out_of_scope": nullable(array({"type": "string"})),
            "active_spec_count": REVISION, "derivation_pending": BOOLEAN,
        },
        "story": {
            **board_work, "board_id": IDENTIFIER, "topic_id": nullable(IDENTIFIER),
            "actor": nullable({"type": "string"}), "goal": nullable({"type": "string"}),
            "benefit": nullable({"type": "string"}), "screen_mockups_count": REVISION, "ideation_links_count": REVISION,
        },
        "topic": {
            **board_row, "board_id": IDENTIFIER, "name": {"type": "string"}, "created_by": IDENTIFIER,
            "story_count": REVISION, "active_count": REVISION, "archived_count": REVISION, "total_associated_count": REVISION,
        },
    }
    board_page_fields = {
        "board_id": IDENTIFIER, "total": REVISION, "total_overall": REVISION,
        "offset": REVISION | {"maximum": PAGE_OFFSET_MAX},
        "limit": {"type": "integer", "minimum": 1, "maximum": PAGE_LIMIT_MAX}, "include_archived": BOOLEAN,
    }
    scenario_coverage_fields = {
        "spec_id": IDENTIFIER, "total_scenarios": REVISION, "filtered_count": REVISION,
        "offset": {"type": "integer", "minimum": 0, "maximum": PAGE_OFFSET_MAX},
        "limit": {"type": "integer", "minimum": 1, "maximum": 200},
        "acceptance_criteria": array(closed({"index": REVISION, "text": criterion_entry}, "index", "text")),
        "coverage": closed({
            "total_criteria": REVISION, "covered": REVISION, "uncovered_indices": array(REVISION),
            "uncovered": array(criterion_entry), "details": {"type": "object", "additionalProperties": array(IDENTIFIER)},
        }, "total_criteria", "covered", "uncovered_indices", "uncovered", "details"),
        "summary": closed({
            "by_status": {"type": "object", "additionalProperties": REVISION},
            "by_type": {"type": "object", "additionalProperties": REVISION},
            "linked": REVISION, "unlinked": REVISION,
        }, "by_status", "by_type", "linked", "unlinked"),
    }
    entity = {"anyOf": [
        discovery, resource, requirement, ref("BoardResponse"), ref("CardResponse"),
        ref("SpecResponse"), ref("Decision"), ref("TestScenario"),
    ]}
    message = {"anyOf": [ref(model) for model in (
        "CommentResponse", "QAResponse", "SpecQAResponse", "IdeationQAResponse", "RefinementQAResponse",
    )]}
    thread = closed({
        "thread": choices("questions", "discussion"), "items": array(message, maxItems=100),
        "total_hint": REVISION, "next_cursor": nullable(CURSOR),
    }, "thread", "items", "total_hint", "next_cursor")
    score = {"type": "integer", "minimum": 0, "maximum": 100}
    dimension = closed({"score": score, "justification": TEXT}, "score", "justification")
    dimensions = ("breakdown_completeness", "granularity", "dependency_coherence", "test_coverage_quality")
    evaluation_fields = {
        "id": IDENTIFIER, "spec_id": IDENTIFIER, "spec_edition": REVISION, "spec_version": REVISION,
        "evaluator_id": IDENTIFIER, "evaluator_name": TEXT, "evaluator_type": IDENTIFIER,
        "dimensions": closed(dict.fromkeys(dimensions, dimension), *dimensions),
        "overall_score": score, "overall_justification": TEXT,
        "recommendation": choices("approve", "request_changes", "reject"),
        "stale": BOOLEAN, "created_at": {"type": "string", "format": "date-time"},
    }
    evaluation_history_item = closed({
        **evaluation_fields, "is_current": BOOLEAN, "lifecycle_state": choices("current", "previous"),
        "stale_reason": TEXT, "stale_in_edition": REVISION,
    }, "id") | {"additionalProperties": True}
    evaluation_page = {
        "spec_id": IDENTIFIER, "spec_status": IDENTIFIER, "current_edition": REVISION,
        "evaluations": array(evaluation_history_item, maxItems=100), "total": REVISION, "offset": REVISION,
        "limit": {"type": "integer", "minimum": 1, "maximum": 100}, "view": choices("all", "current", "previous"),
        "active_count": REVISION, "previous_count": REVISION,
    }
    projection_metadata = {
        "profile": choices("summary", "detail", "full"), "outcome": constant("ok"),
        "payload_bytes": REVISION, "truncated": BOOLEAN, "omitted_count": REVISION, "deduped_count": REVISION,
        "follow_up": array(closed({"rel": IDENTIFIER, "target_ref": TEXT}, "rel", "target_ref")),
    }
    planning_context = closed({
        "id": IDENTIFIER, "board_id": IDENTIFIER, "title": TEXT, "status": IDENTIFIER,
        "edition": REVISION, "version": REVISION,
        "projection": closed(projection_metadata, *projection_metadata),
        "resolved_references": {"type": "object"}, "gate_readiness": {"type": "object"},
    }, "id") | {"additionalProperties": True}
    card_context = closed({
        "card": closed({"id": IDENTIFIER, "card_type": choices("normal", "test", "bug")}, "id") | {"additionalProperties": True},
        "context_scope": choices("all", "gate"),
        "projection": closed({
            **projection_metadata, "context_scope": choices("all", "gate"), "budget_bytes": REVISION,
            "content_omitted": BOOLEAN, "truncation_reason": IDENTIFIER,
        }, *projection_metadata),
        "gate_readiness": {"type": "object"}, "content_manifest": {"type": "object"},
    }, "card") | {"additionalProperties": True}
    outcomes = array(ref("LiteGateResult"))
    next_guide = closed({
        "target": ref("LiteEntityReference"), "revision": REVISION, "lifecycle": IDENTIFIER,
        "policy": ref("BoardSettings"), "gates": outcomes,
        "policy_revision": IDENTIFIER, "spec_revision": REVISION, "transition_revision": REVISION,
        "resources": array(closed({
            "uri": IDENTIFIER, "revision": REVISION, "sha256": IDENTIFIER,
        }, "uri", "revision", "sha256")),
        "metrics": closed({
            "implementation": ref("LiteMetric"), "validation": ref("LiteMetric"),
        }, "implementation", "validation"),
        "pending": array(ref("LitePending")), "total_pending": REVISION,
        "next_cursor": nullable(CURSOR), "next_actions": array(IDENTIFIER, maxItems=3),
        "related_bug": ref("LiteEntityReference"),
    }, "target", "revision", "lifecycle", "policy", "policy_revision", "gates", "metrics",
       "pending", "total_pending", "next_cursor", "next_actions", "resources")
    fields = {
        "pulse_project_save": {
            "board": ref("BoardSummary"), "revision": SHA256,
            "changed_fields": array(IDENTIFIER), "effective_policy": ref("BoardSettings"),
        },
        "pulse_list": {
            "items": array({"anyOf": [
                entity, ref("BoardSummary"), ref("TopicResponse"),
                ref("LiteWorkListItem"), ref("LiteSpecListItem"), ref("LiteEffectiveResourceItem"),
            ]}),
            "next_cursor": nullable(CURSOR), "total_hint": nullable(REVISION),
        },
        "pulse_read": {
            "result": {"anyOf": [
                entity, thread, ref("LineageResponse"), ref("LiteDependencyGraph"), ref("LiteBoardContext"), ref("LiteOperationalResource"),
                ref("LiteKnowledgeProposal"), ref("LiteLifecycleState"), ref("LiteDesignSystemItem"),
                planning_context, card_context, compact_card_detail, board_overview_result, ref("LiteKnowledgeDetail"),
                ref("AllowedTransitionsResponse"), ref("LiteSpecDetail"),
                *(closed({**history_page, f"{kind}_id": IDENTIFIER}, *history_page, f"{kind}_id")
                  for kind in PLANNING_HISTORY_TOOLS.values()),
                closed({"evaluation": evaluation_history_item}, "evaluation"), closed(evaluation_page, *evaluation_page),
                closed({
                    "refinement_id": nullable(IDENTIFIER), "refinement_version": nullable(REVISION),
                    "items": array(ref("LiteResearchDecision")), "next_cursor": nullable(CURSOR),
                }, "refinement_id", "refinement_version", "items", "next_cursor"),
                closed(resource_save_output(), "resource", "revision", "preview"),
                closed({"board": ref("BoardSummary"), "effective_policy": ref("BoardSettings")}, "board", "effective_policy"),
                *(ref(name) for name in (
                    "BoardSummary", "StorySummary", "IdeationSummary", "RefinementSummary", "SpecSummary", "CardSummary",
                )),
            ]},
            "revision": {"anyOf": [REVISION, IDENTIFIER]},
            "provenance": array(ref("LiteEntityReference")),
        },
        "pulse_next": next_guide["properties"],
        "pulse_discovery_save": {
            "entity": discovery, "revision": {"type": "integer", "minimum": 1, "maximum": 2**52},
            "relations": array(discovery_relation),
        },
        "pulse_spec_save": {
            "spec": ref("SpecResponse"), "revision": REVISION,
            "validation_summary": ref("SpecValidationSummaryResponse"),
        },
        "pulse_requirement_save": {
            "requirement": {"anyOf": [ref(model) for model in ("LiteTextRequirement", *typed_requirements)]},
            "revision": REVISION,
        },
        "pulse_criterion_save": {
            "criterion": ref("LiteCriterion"),
            "revision": REVISION, "ownership": array(ref("LiteEntityReference")),
        },
        "pulse_scenario_save": {"scenario": ref("TestScenario"), "revision": REVISION, "linked_cards": array(IDENTIFIER)},
        "pulse_card_save": {"card": ref("CardResponse"), "revision": REVISION, "blockers": array(ref("LitePending"))},
        "pulse_report_progress": {
            "committed_results": closed({
                "criteria": array(ref("LiteCriterionResult")), "scenarios": array(ref("LiteScenarioResult")),
                "summary": TEXT,
            }, "criteria", "scenarios"),
            "card_revision": REVISION, "next": next_guide,
        },
        "pulse_resource_save": resource_save_output(),
        "pulse_relation_save": {
            "relation": closed({
                "id": IDENTIFIER,
                "source": ref("LiteEntityReference"), "target": ref("LiteEntityReference"),
                "type": IDENTIFIER, "operation": choices("add", "remove"),
                "criterion_ids": array(IDENTIFIER), "scenario_ids": array(IDENTIFIER),
            }, "source", "target", "type", "operation"),
            "revision": REVISION, "graph_impacts": array(ref("LiteEntityReference")),
        },
        "pulse_decision_save": {"decision": ref("Decision"), "revision": REVISION, "supersedes": nullable(IDENTIFIER)},
        "pulse_message_post": {"message": message, "thread_revision": THREAD_REVISION},
        "pulse_transition": {"state": IDENTIFIER, "revision": REVISION, "gates": outcomes},
        "pulse_retire": {
            "lifecycle_result": choices("archived", "restored", "cancelled"),
            "status": IDENTIFIER, "archived": BOOLEAN,
            "revision": {"type": "integer", "minimum": 1, "maximum": 2**52},
            "impacts": array(ref("LiteEntityReference")),
        },
        "pulse_knowledge_search": {
            "hits": array(closed({
                "board_id": IDENTIFIER,
                "title": TEXT | {"maxLength": 160},
                "excerpt": TEXT | {"maxLength": 400},
                "source_ref": ref("LiteEntityReference"),
                "scope_ref": ref("LiteEntityReference"),
                "revision": IDENTIFIER,
            }, "board_id", "title", "excerpt", "source_ref", "revision"), maxItems=100),
            "next_cursor": nullable(CURSOR),
        },
        "pulse_knowledge_cypher": {
            "board_id": IDENTIFIER, "graph_layer": constant("canonical"),
            "columns": array({"type": "string"}),
            "rows": array(array({}), maxItems=100),
            "max_rows": {"type": "integer", "minimum": 1, "maximum": 100},
            "truncated": BOOLEAN, "sanitized_fields": REVISION,
        },
        "pulse_knowledge_propose": {
            "proposal": ref("LiteKnowledgeProposal"), "revision": constant(1), "status": constant("pending"),
        },
    }
    success = {name: closed(properties, *properties) for name, properties in fields.items()}
    card_fields = fields["pulse_card_save"]
    success["pulse_card_save"] = closed({
        **card_fields,
        "knowledge_propagation": ref("KnowledgeMutationResponse") | {
            "properties": {"target_type": constant("card")},
        },
    }, *card_fields)
    resource_fields = fields["pulse_resource_save"]
    design_system_gate = closed({
        "mode": choices("off", "advisory", "blocking"),
        "outcome": choices("not_applicable", "pass", "warning"),
        "reason": IDENTIFIER,
        "expected_design_system_id": nullable(IDENTIFIER),
        "expected_design_system_version": nullable(REVISION),
    }, "outcome")
    success["pulse_resource_save"] = closed(
        {**resource_fields, "design_system_gate": design_system_gate}, *resource_fields,
        allOf=[{
            "if": {"required": ["design_system_gate"]},
            "then": {"properties": {"resource": {"properties": {"type": constant("mockup")}}}},
        }],
    )
    saturation = closed({
        "pct": {"type": "number", "minimum": 0, "maximum": 100},
        "blocking": array(IDENTIFIER),
    }, "pct", "blocking")
    requirement_fields = fields["pulse_requirement_save"]
    success["pulse_requirement_save"] = closed(
        {**requirement_fields, "saturation": saturation, "changed_fields": array(IDENTIFIER)},
        *requirement_fields,
    )
    scenario_fields = fields["pulse_scenario_save"]
    success["pulse_scenario_save"] = closed(
        {**scenario_fields, "saturation": saturation, "updated_fields": array(IDENTIFIER), "evidence_invalidated": BOOLEAN},
        *scenario_fields,
        dependentRequired={"updated_fields": ["evidence_invalidated"], "evidence_invalidated": ["updated_fields"]},
        **{"not": {"required": ["saturation", "updated_fields"]}},
    )
    decision_fields = fields["pulse_decision_save"]
    success["pulse_decision_save"] = {"oneOf": [
        closed({**decision_fields, "decisions_total": REVISION}, *decision_fields),
        closed({"research_decision": ref("LiteResearchDecision"), "revision": REVISION}, "research_decision", "revision"),
    ]}

    relation_fields = fields["pulse_relation_save"]
    task_link = closed({
        "card_revision": REVISION,
        "link_changed": BOOLEAN,
        "traceability_only": BOOLEAN,
        "linked_task_ids": array(IDENTIFIER, minItems=1),
        "saturation": saturation,
        "coverage_note": TEXT,
    }, "card_revision", "link_changed", "traceability_only", "linked_task_ids")
    success["pulse_relation_save"] = closed(
        {**relation_fields, "task_link": task_link}, *relation_fields,
        allOf=[{
            "if": {"properties": {"relation": {"properties": {"type": constant("link_task")}}}},
            "then": {"required": ["task_link"]},
            "else": {"not": {"required": ["task_link"]}},
        }],
    )
    read_fields = fields["pulse_read"]
    choice_responses = closed({"message": ref("CommentResponse"), "response_count": REVISION}, "message", "response_count")
    success["pulse_read"] = closed(
        {**read_fields, "result": {}, "profile": choices("knowledge", "detail", "traceability", "choice_responses", "code_evidence_matrix"),
         "view": choices(*(view for view, _ in traceability_results))}, *read_fields,
        allOf=[{
            "if": {"required": ["profile"], "properties": {"profile": constant("knowledge")}},
            "then": {"properties": {
                "result": ref("LiteKnowledgeDetail"), "revision": SHA256,
                "provenance": array(resource_scope(*RESOURCE_PARENT_TYPES["knowledge"], "card"), minItems=1, maxItems=1),
            }},
        }, {
            "if": {"required": ["profile"], "properties": {"profile": constant("choice_responses")}},
            "then": {"properties": {
                "result": choice_responses, "revision": THREAD_REVISION,
                "provenance": array(resource_scope("card"), minItems=1, maxItems=1),
            }},
        }, {
            "if": {"required": ["profile"], "properties": {"profile": constant("code_evidence_matrix")}},
            "then": {"properties": {"result": code_evidence_matrix_result(), "revision": REVISION,
                                    "provenance": array(resource_scope("spec"), minItems=1, maxItems=1)}},
        }, {
            "if": {"required": ["profile"], "properties": {"profile": constant("detail")}},
            "then": {"properties": {
                "result": ref("LiteSpecDetail"), "revision": SHA256,
                "provenance": array(resource_scope("spec"), minItems=1, maxItems=1),
            }},
        }, {
            "if": {"required": ["profile"], "properties": {"profile": constant("traceability")}},
            "then": {
                "required": ["view"], "properties": {"revision": SHA256},
                "allOf": [
                    {"if": {"properties": {"view": constant(view)}}, "then": {"properties": {"result": schema}}}
                    for view, schema in traceability_results
                ],
            },
            "else": {"not": {"required": ["view"]}},
        }, {
            "if": {"required": ["profile"], "properties": {"profile": choices("traceability", "choice_responses", "code_evidence_matrix")}},
            "else": {"properties": {"result": read_fields["result"]}},
        }],
        **{"$defs": {name: schema for _, name, schema in traceability_models}},
    )
    list_fields = fields["pulse_list"]
    native_board_pages = []
    for kind, item in native_board_items.items():
        metadata = {**board_page_fields, "entity_type": constant(kind)}
        if kind == "refinement":
            metadata["ideation_id"] = IDENTIFIER
        native_board_pages.append(closed({
            **list_fields, "items": array(closed(item, *item)), "board_page": closed(metadata, *metadata),
        }, *list_fields, "board_page"))
    success["pulse_list"] = {"oneOf": [
        closed({**list_fields, "scenario_coverage": closed(scenario_coverage_fields, *scenario_coverage_fields)}, *list_fields),
        closed({**list_fields, "items": array(compact_card_list_item), "card_page": closed(card_page, *card_page)},
               *list_fields, "card_page"),
        closed({
            **list_fields,
            "items": array(closed({
                "id": IDENTIFIER, "name": {"type": "string"}, "description": nullable({"type": "string"}),
            }, "id", "name", "description")),
            "agent_id": IDENTIFIER, "agent_name": nullable({"type": "string"}),
        }, *list_fields, "agent_id", "agent_name"),
        closed({
            **list_fields,
            "items": array(ref("LiteKnowledgeListItem")), "total_hint": REVISION,
            "knowledge_page": closed({
                "entity_type": choices(*RESOURCE_PARENT_TYPES["knowledge"], "card"), "entity_id": IDENTIFIER,
            }, "entity_type", "entity_id"),
        }, *list_fields, "knowledge_page"),
        closed({
            **list_fields,
            "items": array({"allOf": [ref("ScreenMockup"), {
                "properties": {
                    "has_html_content": BOOLEAN, "html_content_bytes": REVISION, "html_content_sha256": SHA256,
                },
                "required": ["has_html_content", "html_content_bytes", "html_content_sha256"],
            }]}, maxItems=200),
            "total_hint": REVISION, "next_cursor": constant(None),
            "mockup_page": closed({
                "entity_type": choices(*RESOURCE_PARENT_TYPES["mockup"], "card"), "entity_id": IDENTIFIER,
                "offset": REVISION | {"maximum": PAGE_OFFSET_MAX}, "limit": LIMIT | {"maximum": 200},
            }, "entity_type", "entity_id", "offset", "limit"),
        }, *list_fields, "mockup_page"),
        *native_board_pages,
    ]}
    transition = fields["pulse_transition"]
    submission = {
        "success": constant(True), "evaluation": closed(evaluation_fields, *evaluation_fields),
        "state_changed": BOOLEAN, "status_before": IDENTIFIER, "status_after": IDENTIFIER,
        "next_action": closed({
            "tool": constant("pulse_next"), "hint": TEXT,
            "params": closed({"board_id": IDENTIFIER, "target_type": constant("spec"), "target_id": IDENTIFIER},
                             "board_id", "target_type", "target_id"),
        }, "tool", "hint", "params"),
    }
    evaluation_result = {"state": IDENTIFIER, "revision": THREAD_REVISION}
    success["pulse_transition"] = {"oneOf": [
        closed({**transition, "spec_validation": ref("SpecValidationConclusionResponse")}, *transition),
        closed({**evaluation_result, "spec_evaluation": closed(submission, *submission)}, *evaluation_result, "spec_evaluation"),
        closed({**evaluation_result, "deleted_evaluation_id": IDENTIFIER}, *evaluation_result, "deleted_evaluation_id"),
    ]}
    discovery_fields = fields["pulse_discovery_save"]
    success["pulse_discovery_save"] = closed({
        **discovery_fields, "resource_propagation": refinement_resource_propagation(),
    }, *discovery_fields, allOf=[{
        "if": {"required": ["resource_propagation"]},
        "then": {"properties": {"entity": ref("RefinementResponse")}},
    }])
    spec_fields = fields["pulse_spec_save"]
    evidence_link = {"id": IDENTIFIER, **code_evidence_link_fields()}
    success["pulse_spec_save"] = {"oneOf": [
        closed({**spec_fields, "resource_propagation": spec_resource_propagation()}, *spec_fields),
        closed({"revision": REVISION, "project_structure": closed({
            "revision": REVISION, "nodes": array(ref("ProjectStructureNode")),
        }, "revision", "nodes")}, "revision", "project_structure"),
        closed({"revision": REVISION, "code_evidence_link": closed(evidence_link, *evidence_link)},
               "revision", "code_evidence_link"),
    ]}
    success["pulse_message_post"] = {"oneOf": [success["pulse_message_post"], closed({
        "deleted_comment_id": IDENTIFIER, "thread_revision": THREAD_REVISION,
    }, "deleted_comment_id", "thread_revision")]}
    success["pulse_next"] = {**next_guide, "properties": {
        **next_guide["properties"],
        "pending": array({"oneOf": [ref("LitePending"), ref("LiteResearchPending")]}),
        "research_decisions": closed({
            "open_count": REVISION,
            "read": closed({"tool": constant("pulse_read"), "arguments": closed({
                "board_id": IDENTIFIER, "target_type": constant("refinement"),
                "target_id": IDENTIFIER, "profile": constant("research_decisions"),
            }, "board_id", "target_type", "target_id", "profile")}, "tool", "arguments"),
            "save": closed({"tool": constant("pulse_decision_save"), "arguments": research_decision_arguments()},
                           "tool", "arguments"),
        }, "open_count", "read"),
        "board_blockers": ref("LiteBoardBlockers"),
        "validation_cycle": ref("SpecValidationCycleResponse"),
        "task_validation": ref("TaskValidationResponse"),
    }}
    error = closed({"error": ref("LiteError")}, "error")
    return {name: {"oneOf": [payload, error]} for name, payload in success.items()}


def board_blockers_schema() -> dict:
    count = {"type": "integer", "minimum": 0}
    text = {"type": "string"}
    card = {"card_id": IDENTIFIER, "card_title": text, "card_status": IDENTIFIER}
    spec = {"spec_id": IDENTIFIER, "spec_title": text}
    blocking_card = {"id": IDENTIFIER, "title": nullable(text), "status": nullable(text)}
    blocking_spec = {
        "dependency_id": IDENTIFIER, "id": IDENTIFIER, "title": text, "status": IDENTIFIER,
        "archived": BOOLEAN, "edition": REVISION, "version": REVISION,
    }
    spec_dependencies = {
        **dict.fromkeys(("active_dependency_count", "blocking_count", "archived_blocking_count",
                         "unfinished_blocking_count"), count),
        "blockers_truncated": BOOLEAN,
        "blocking_specs": array(closed(blocking_spec, *blocking_spec)),
    }
    variants = {
        "dependency_blocked": (card, closed({"blocking_cards": array(closed(blocking_card, *blocking_card))}, "blocking_cards")),
        "on_hold": (card, closed({"updated_at": nullable(TEXT)}, "updated_at")),
        "rework_required": (card, {"oneOf": [
            closed({"cause_kind": nullable(text), "cause_code": nullable(text)}, "cause_kind", "cause_code"),
            closed({}),
        ]}),
        "stale": (card, closed({"last_updated": TEXT, "age_hours": {"type": "number"}}, "last_updated", "age_hours")),
        "spec_pending_validation": (spec, closed({"total_evaluations": count}, "total_evaluations")),
        "spec_no_cards": (spec, closed({"status": IDENTIFIER}, "status")),
        "spec_dependency_blocked": ({**spec, "spec_status": IDENTIFIER}, closed(spec_dependencies, *spec_dependencies)),
        "uncovered_scenario": (
            {**spec, "scenario_id": IDENTIFIER, "scenario_title": nullable(text)},
            closed({"scenario_status": nullable(text)}, "scenario_status"),
        ),
    }
    fields = {
        "board_id": IDENTIFIER,
        "summary": closed(dict.fromkeys(variants, count)),
        "total": count,
        "stale_hours_threshold": {"type": "integer", "minimum": 1},
        "filter_type": nullable(text),
        "blockers": array({"oneOf": [
            closed({"type": constant(kind), **subject, "reason": TEXT, "evidence": evidence},
                   "type", *subject, "reason", "evidence")
            for kind, (subject, evidence) in variants.items()
        ]}),
    }
    return closed(fields, *fields)


def refinement_resource_propagation() -> dict:
    copied = {"type": "integer", "minimum": 0}
    copy_statuses = ("created_with_resources", "created_without_required_resources")
    artifact = closed({"status": choices(*copy_statuses), "copied": copied}, "status", "copied")
    architecture = {
        "status": choices(*copy_statuses, "inherited_reference"),
        "mode": choices("copy", "derive", "reference_only", "none"),
        "requested_ids": array(IDENTIFIER),
        "copied": copied,
        "snapshot_ids": array(IDENTIFIER),
        "source_design_ids": array(IDENTIFIER),
    }
    return closed({
        "status": choices(*copy_statuses, "created_with_inherited_references"),
        "source": closed({
            "entity_type": constant("ideation"), "entity_id": IDENTIFIER,
        }, "entity_type", "entity_id"),
        "target": closed({
            "entity_type": constant("refinement"), "entity_id": IDENTIFIER,
        }, "entity_type", "entity_id"),
        "counts": closed({"mockup": copied, "knowledge_base": copied, "architecture": copied},
                         "mockup", "knowledge_base", "architecture"),
        "by_type": closed({
            "mockup": artifact, "knowledge_base": artifact, "architecture": closed(architecture, *architecture),
        }, "mockup", "knowledge_base", "architecture"),
    }, "status", "source", "target", "counts", "by_type",
        description="Native propagation result returned when creating a Refinement.")


def spec_resource_propagation() -> dict:
    resource_types = ("mockup", "knowledge_base", "architecture")
    direct = "created_with_resources"
    inherited = "created_with_effective_fallback"
    missing = "created_without_required_resources"
    copied = {"type": "integer", "minimum": 0}
    by_source = []
    for status, source, entity_type in (
        (direct, "direct", "refinement"), (inherited, "effective_fallback", "ideation"),
    ):
        fields = {
            "status": constant(status), "source": constant(source), "copied": copied,
            "source_entity_type": constant(entity_type), "source_entity_id": IDENTIFIER,
        }
        by_source.append(closed(fields, *fields))
    absent = closed({
        "status": choices(missing, "not_applicable"), "source": {"type": "null"}, "copied": {"const": 0},
    }, "status", "source", "copied")
    return closed({
        "status": choices(direct, inherited, missing),
        "by_type": closed({name: {"oneOf": [*by_source, absent]} for name in resource_types}, *resource_types),
        "counts": closed(dict.fromkeys(resource_types, copied), *resource_types),
    }, "status", "by_type", "counts",
        description="Effective resource propagation result returned for a Spec created from a Refinement.")


def hoist_defs(schema: object) -> tuple[object, dict]:
    """Move per-operation legacy definitions to the draft document root."""
    definitions = {}

    def visit(node):
        if isinstance(node, dict):
            for name, value in node.get("$defs", {}).items():
                put_definition(name, visit(value))
            return {key: visit(value) for key, value in node.items() if key != "$defs"}
        if isinstance(node, list):
            return [visit(value) for value in node]
        return node

    def put_definition(name, value):
        if name in definitions and definitions[name] != value:
            raise ValueError(f"Conflicting baseline definitions for {name}")
        definitions[name] = value

    return visit(schema), definitions


def bundle(name: str, schema: dict, models: dict) -> dict:
    body, local_models = hoist_defs(schema)
    available = models | local_models
    used = {}

    def visit(node):
        if isinstance(node, dict):
            reference = node.get("$ref", "")
            if reference.startswith(DEFINITION_REF):
                key = reference.removeprefix(DEFINITION_REF)
                if key not in used:
                    used[key] = available[key]
                    visit(used[key])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(body)
    return {
        "$schema": DRAFT, "$id": f"urn:okto:pulse-lite:r5:draft:{name}",
        "$comment": "Migration draft. Verify against the final Lite transport before release.",
        **body, **({"$defs": dict(sorted(used.items()))} if used else {}),
    }


def draft_examples() -> dict:
    board = {"board_id": "board-1"}
    request = {"request_id": "request-1"}
    spec = {**board, **request, "spec_id": "spec-1"}
    card = {**board, **request, "expected_revision": 2, "card_id": "card-1"}
    target = {"type": "spec", "id": "spec-1"}
    return {
        "pulse_project_save": {**request, "patch": {"name": "Demo"}},
        "pulse_list": {**board, "entity_type": "story"},
        "pulse_read": {**board, "target_type": "lineage", "target_id": "spec:spec-1"},
        "pulse_next": {**board, "target_type": "spec", "target_id": "spec-1"},
        "pulse_discovery_save": {
            **board, **request, "kind": "story",
            "patch": {"title": "Example story", "description": "Show delivery status", "topic_id": "topic-1"},
        },
        "pulse_spec_save": {**board, **request, "patch": {"title": "Example spec", "delivery_context": "greenfield"}},
        "pulse_requirement_save": {
            **spec, "expected_revision": 3, "kind": "functional", "patch": {"text": "Show a delivery summary"},
        },
        "pulse_criterion_save": {**spec, "expected_revision": 3, "patch": {"text": "Lists current validation outcomes"}},
        "pulse_scenario_save": {
            **spec, "expected_revision": 3,
            "patch": {"title": "Delivery summary", "given": "A board", "when": "I open it", "then": "I see status"},
        },
        "pulse_card_save": {**spec, "card_type": "task", "patch": {"title": "Show the delivery summary"}},
        "pulse_report_progress": {
            **card, "expected_spec_revision": 3, "criterion_results": [{"criterion_id": "criterion-1", "status": "done"}],
        },
        "pulse_resource_save": {
            **board, **request, "scope_ref": target, "resource_type": "knowledge", "content": "Project notes",
            "patch": {"title": "Notes"},
        },
        "pulse_relation_save": {
            **board, **request, "expected_revision": 2, "source": target, "target": {"type": "spec", "id": "spec-2"},
            "relation_type": "precedes", "operation": "add", "expected_edition": 1,
        },
        "pulse_decision_save": {
            **board, **request, "expected_revision": 3, "scope_ref": target,
            "patch": {"title": "Use SQLite", "rationale": "Local persistence"},
        },
        "pulse_message_post": {**board, **request, "scope_ref": target, "message_type": "question", "body": "Which board?"},
        "pulse_transition": {**board, **request, "entity_ref": target, "action": "start", "expected_revision": 2},
        "pulse_retire": {**board, **request, "entity_ref": target, "action": "archive", "expected_revision": 2},
        "pulse_knowledge_search": {"query": "Delivery summary"},
        "pulse_knowledge_cypher": {
            "board_id": "board-1",
            "cypher": "MATCH (d:Decision) WHERE d.title CONTAINS $term RETURN d.id AS id, d.title AS title",
            "params": {"term": "Delivery"}, "max_rows": 10,
        },
        "pulse_knowledge_propose": {
            **board, **request, "scope_ref": target,
            "proposal": {"title": "Delivery summary", "body": "Record its supported metrics"},
            "source_refs": [target],
        },
    }


_DISCOVERY_AUTHORING_FIELDS = {
    "story": ("topic_id", "title", "description", "actor", "goal", "benefit", "labels"),
    "ideation": ("title", "description", "problem_statement", "proposed_approach", "assignee_id", "labels"),
    "refinement": ("title", "description", "in_scope", "out_of_scope", "analysis", "decisions",
                   "delivery_context", "assignee_id", "labels"),
    "spec": ("title", "description", "context", "functional_requirements", "technical_requirements",
             "acceptance_criteria", "delivery_context", "delivery_context_override_reason", "assignee_id", "labels"),
}
_AUTHORING_CREATE_FIELDS = {
    "story": ("status",),
    "ideation": (),
    "refinement": ("ideation_id", "mockup_ids", "kb_ids", "architecture_design_ids", "architecture_propagation_mode"),
    "spec": ("status", "ideation_id", "refinement_id"),
}


def authoring_retirement_mapping(name: str, before: set[str]) -> dict:
    action, kind = name.split("_", 1)
    fields = {"board_id": "board_id"}
    required = {"request_id": "Reuse the same key and body for exact retry."}
    result = {"success": "Successful operation envelope"}
    transport_rules = []
    if action in {"create", "update"}:
        patch = _DISCOVERY_AUTHORING_FIELDS[kind]
        selectors = {} if kind == "spec" else {"kind": kind}
        if action == "create":
            patch += _AUTHORING_CREATE_FIELDS[kind]
        else:
            fields[f"{kind}_id"] = "spec_id" if kind == "spec" else "entity_id"
            required["expected_revision"] = (
                "Current Spec version from pulse_read." if kind == "spec"
                else "Current transition_revision from pulse_next."
            )
        fields.update({field: f"patch.{field}" for field in patch})
        if "status" in patch:
            fields["status"] = "patch.status accepts draft. Use native REST body.status for other initial states."
        if kind == "spec":
            result["spec"] = "spec"
            if action == "update":
                result["missing_link_context"] = "spec.missing_link_context"
        else:
            result[kind] = "entity"
        if kind in {"spec", "refinement"} and action == "create":
            result["resource_propagation"] = "resource_propagation when native resource propagation applies"
        if kind == "refinement" and action == "create":
            transport_rules.append(
                "delivery_context is explicitly required. Omit resource filters for native defaults. "
                "To migrate a legacy empty filter, omit it because the legacy wrapper treated it as absent."
            )
        if kind == "spec" and action == "create":
            transport_rules.append("A direct Spec requires patch.delivery_context. A completed Refinement can supply it.")
        if action == "create":
            transport_rules.append("Omit legacy empty optional strings. Translate literal backslash-n into JSON newlines.")
        else:
            transport_rules.append(
                "Omit fields the legacy wrapper skipped. Explicit null and empty lists follow the native update DTO. "
                "Translate literal backslash-n into JSON newlines."
            )
    elif name == "link_story_to_ideation":
        fields.update(story_id="source.id", ideation_id="target.id")
        selectors = {"source.type": "story", "target.type": "ideation", "relation_type": "feeds_ideation", "operation": "add"}
        required["expected_revision"] = "Story transition_revision from pulse_next."
        result.update({"link.id": "relation.id", "link.story_id": "relation.source.id", "link.ideation_id": "relation.target.id",
                       "story": "Read the converted Story with pulse_read target_type=story and profile=full."})
    else:
        selectors = {"action": action}
        required["expected_revision"] = "Current revision from pulse_read profile=lifecycle."
        if kind == "story":
            fields["story_id"] = "entity_ref.id"
            selectors["entity_ref.type"] = "story"
            result.update({"story.status": "status", "story.archived": "archived",
                           "story": "Full Story from pulse_read target_type=story and profile=full."})
        else:
            fields.update(entity_type="entity_ref.type", entity_id="entity_ref.id")
            result[f"{action}d_count"] = "Count impacts by type. Unrepresented families have count zero."
        if action == "restore":
            transport_rules.append(
                "Lite restore reopens an unarchived cancelled root. Use native REST for archive-only restoration of "
                "a cancelled root. A planning root that is already active can restore archived descendants."
            )

    if before != fields.keys():
        raise ValueError(f"Incomplete authoring or retirement mapping for {name}: {sorted(before ^ fields.keys())}")
    method, path = AUTHORING_RETIREMENT_ROUTES[name].split(":", 1)
    return {
        "old_envelope_names_requiring_field_mapping": [], "lite_field_mapping": fields,
        "lite_selectors": selectors, "lite_added_required_fields": required, "lite_result_mapping": result,
        "transport_rules": transport_rules,
        "retained_rest_operation": {"method": method, "path": path},
        "verification": AUTHORING_RETIREMENT_EVIDENCE,
    }


_STRUCTURED_REQUIREMENT_CREATES = {
    "add_business_rule": ("business_rule", "business_rule", "title rule when then linked_requirements notes", {}),
    "add_api_contract": (
        "api_contract", "api_contract", "method path description request_body_json response_success_json "
        "response_errors_json linked_requirements linked_rules notes contract_type",
        {"request_body_json": "request_body", "response_success_json": "response_success", "response_errors_json": "response_errors"},
    ),
    "add_integration_requirement": (
        "integration", "integration_requirement", "title integration_type description provider consumer "
        "contract_ref endpoint method data_contract_json linked_requirements linked_api_contracts notes",
        {"data_contract_json": "data_contract"},
    ),
    "add_observability_requirement": (
        "observability", "observability_requirement", "title signal_type description target metric_name "
        "threshold severity owner linked_requirements linked_integration_requirements notes", {},
    ),
}
_TYPED_REQUIREMENT_DEFAULTS = {
    "api_contract": "Omit contract_type for http. Send uppercase HTTP methods.",
    "integration": "Omit integration_type for api.",
    "observability": "Omit signal_type for metric.",
}
_SCENARIO_AUTHORING_FIELDS = "title given when then scenario_type linked_criteria notes verification_method".split()
_STRUCTURED_API_CONTRACT_PATH = "/api/v1/specs/{spec_id}/structured-entities/api_contract/{entity_id}"


def spec_child_authoring_mapping(name: str, before: set[str]) -> dict:
    fields = {"board_id": "board_id", "spec_id": "spec_id"}
    required = {
        "expected_revision": "Current Spec version from pulse_read with the full Spec profile.",
        "request_id": "Reuse the same key and body for exact retry.",
    }
    selectors = {}
    result = {"success": "Successful operation envelope"}
    rules = ["Omit legacy empty optional strings. Translate literal backslash-n into JSON newlines when the legacy wrapper did so."]
    retained = {}
    if name in _STRUCTURED_REQUIREMENT_CREATES:
        kind, child, patch_fields, aliases = _STRUCTURED_REQUIREMENT_CREATES[name]
        fields.update({field: f"patch.{aliases.get(field, field)}" for field in patch_fields.split()})
        selectors["kind"] = kind
        result.update({child: "requirement", "saturation": "saturation"})
        rules.append("Resolve legacy requirement tokens to stable Spec-local IDs before submitting typed links.")
        if kind in _TYPED_REQUIREMENT_DEFAULTS:
            rules.append(_TYPED_REQUIREMENT_DEFAULTS[kind])
    elif name == "update_spec_api_contract":
        selectors["kind"] = "api_contract"
        fields.update(
            contract_id="requirement_id, or REST path.entity_id",
            operation="Ordinary update is selected by requirement_id. Use REST body.operation for other actions.",
            payload_json="patch for ordinary typed field edits, or REST body.payload for the native structured command",
            expected_spec_version="expected_revision as an integer, or REST body.expected_spec_version",
            task_id="REST body.task_id",
            ack_token="REST body.ack_token",
        )
        result.update({"entity_id": "requirement.id", "spec_version": "revision", "changed_fields": "changed_fields",
                       "native structured outcome": "Retained REST body, including impact and acknowledgement fields."})
        rules = [
            "Use retained REST to request the full native structured outcome and to apply native payload fields outside the Lite patch.",
            "The native REST route resolves Board authority from the Spec and the authenticated principal.",
            "The native service rejects batch, link_test, unlink_test, link_evidence and unlink_evidence for api_contract.",
        ]
        retained = {"retained_rest_operations": [
            {"method": "POST", "path": _STRUCTURED_API_CONTRACT_PATH.rsplit("/", 1)[0], "operations": ["create"]},
            {"method": "PATCH", "path": _STRUCTURED_API_CONTRACT_PATH, "operations": ["update"]},
            {"method": "POST", "path": _STRUCTURED_API_CONTRACT_PATH,
             "operations": ["revoke", "supersede", "restore", "reorder", "link_task", "unlink_task"]},
            {"method": "POST", "path": f"{_STRUCTURED_API_CONTRACT_PATH}/impact-preview",
             "operations": ["revoke", "supersede", "reorder"]},
        ]}
    elif name.endswith("test_scenario"):
        fields.update({field: f"patch.{field}" for field in _SCENARIO_AUTHORING_FIELDS})
        if name == "add_test_scenario":
            result.update({"scenario": "scenario", "saturation": "saturation"})
            rules.append("Omit scenario_type for integration. Criterion aliases resolve to stable IDs in the current Spec.")
        else:
            fields.update(scenario_id="scenario_id", clear="patch.clear", expected_spec_version="expected_revision")
            result.update({"scenario_id": "scenario.id", "updated_fields": "updated_fields",
                           "evidence_invalidated": "evidence_invalidated"})
            rules.append(
                "Omit unchanged fields. Use patch.clear for notes, linked_criteria or verification_method. "
                "Omit a legacy empty linked_criteria list to preserve existing links."
            )
    else:
        fields["spec_id"] = "scope_ref.id"
        selectors["scope_ref.type"] = "spec"
        fields.update({field: f"patch.{field}" for field in (
            "title", "rationale", "context", "alternatives_considered", "supersedes_decision_id",
            "linked_requirements", "notes", "verification",
        )})
        result.update({"decision": "decision", "decisions_total": "decisions_total"})
        rules.append("Resolve legacy requirement tokens to stable Spec-local IDs. Set patch.supersedes_decision_id to append a successor.")

    if before != fields.keys():
        raise ValueError(f"Incomplete Spec child mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [], "lite_field_mapping": fields,
        "lite_selectors": selectors, "lite_added_required_fields": required, "lite_result_mapping": result,
        "transport_rules": rules, "verification": SPEC_CHILD_AUTHORING_EVIDENCE, **retained,
    }


def conversation_mapping(name: str, before: set[str]) -> dict:
    fields = {"board_id": "board_id"}
    selectors, required, result = {}, {}, {}
    rules = []
    if name == "list_qa":
        fields.update(entity_type="target_type", entity_id="target_id",
                      filters="qa_filter. Move filters.asked_by and filters.status under qa_filter.")
        selectors["profile"] = "questions"
        result.update(entity_type="provenance[0].type", entity_id="provenance[0].id",
                      count="result.total_hint", qa_items="result.items")
        rules += [
            "Trim and lowercase legacy status. Omit an empty asked_by or null status. "
            "answered uses answered_at, including choice answers with no text. open and unanswered are aliases.",
            "Use result.next_cursor with the same filter. The revision represents the full thread and fences answers.",
        ]
    elif name == "list_comments":
        fields["card_id"] = "target_id"
        selectors.update(target_type="card", profile="discussion")
        result["comments array"] = "result.items"
        rules.append("Pass result.next_cursor to read more comments. Null responses on a choice comment represent an empty list.")
    elif name == "get_choice_responses":
        fields["comment_id"] = "target_id"
        selectors.update(target_type="choice_comment", profile="choice_responses")
        result.update({field: f"result.message.{field}" for field in ("id", "comment_type", "choices", "allow_free_text")})
        result.update(question="result.message.content", responses="result.message.responses or []",
                      response_count="result.response_count")
        rules.append("The Card is resolved under Board scope. The returned revision also fences a response to the poll.")
    else:
        required["request_id"] = "Reuse the same key and body for exact retry."
        result["success"] = "Successful operation envelope"
        is_choice = name == "add_choice_comment" or name.endswith("_choice_question")
        is_answer = name.startswith("answer_") or name == "respond_to_choice"
        if name == "ask":
            fields.update(target_type="scope_ref.type", parent_id="scope_ref.id", question="body")
            selectors["message_type"] = "question"
            result["qa"] = "message"
        elif name in {"add_comment", "add_choice_comment", "respond_to_choice"}:
            selectors["scope_ref.type"] = "card"
            result["comment"] = "message"
            if name == "respond_to_choice":
                selectors["reply_kind"] = "choice_comment"
                fields.update(comment_id="reply_to", selected="selected", free_text="body")
                required["scope_ref.id"] = "Card ID from pulse_read on the choice comment."
            else:
                fields["card_id"] = "scope_ref.id"
                if is_choice:
                    fields["comment_type"] = "choice_mode"
                else:
                    selectors["message_type"] = "comment"
                    fields["content"] = "body"
        else:
            kind = name.split("_")[1] if name != "answer_question" else "card"
            selectors["scope_ref.type"] = kind
            result["qa"] = "message"
            if kind == "card":
                required["scope_ref.id"] = "Parent Card ID from the question's Card thread."
            else:
                fields[f"{kind}_id"] = "scope_ref.id"
            if is_choice:
                fields["question_type"] = "choice_mode"
            else:
                fields.update(qa_id="reply_to", answer="body")
                if kind != "card":
                    fields["selected"] = "selected"
        if is_choice:
            selectors["message_type"] = "choice"
            fields.update(question="body", options="choices", allow_free_text="allow_free_text")
            rules.append(
                "Trim each label and assign opt_0, opt_1 and so on in the original order to reproduce legacy option IDs. "
                "Omit mode for choice. Legacy unrecognized modes fall back to choice. Planning also accepts single_choice."
            )
        if is_answer:
            selectors["message_type"] = "answer"
            required["expected_revision"] = (
                "Current discussion revision from the Card or choice comment."
                if name == "respond_to_choice" else "Current questions revision from pulse_read for the parent."
            )
            rules.append("Trim option IDs, drop blanks and omit an empty optional answer string.")

    if before != fields.keys():
        raise ValueError(f"Incomplete conversation mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [], "lite_field_mapping": fields,
        "lite_selectors": selectors, "lite_added_required_fields": required, "lite_result_mapping": result,
        "transport_rules": rules, "verification": CONVERSATION_EVIDENCE,
    }


_ARCHITECTURE_AUTHOR_FIELDS = ("title", "global_description", "entities", "interfaces", "diagrams",
                               "architecture_warning_acknowledgement")
_MOCKUP_AUTHOR_FIELDS = ("title", "description", "screen_type", "html_content", "design_system_ref",
                         "design_system_version", "design_system_evidence")
_REST_RESOURCE_BOARD = "Authenticated Board scope resolved from the path resource."


def architecture_mockup_mapping(name: str, before: set[str]) -> dict:
    rest_fields = {"board_id": _REST_RESOURCE_BOARD}
    lite = {}
    rules = []
    if name in {"add_architecture_design", "update_architecture_design", "add_screen_mockup", "update_screen_mockup"}:
        architecture = name.endswith("_architecture_design")
        edit = name.startswith("update_")
        patch_fields = _ARCHITECTURE_AUTHOR_FIELDS if architecture else _MOCKUP_AUTHOR_FIELDS
        content_field = "diagrams" if architecture else "html_content"
        id_field = "design_id" if architecture else "screen_id"
        lite_fields = dict(board_id="board_id", **{
            field: "content" if field == content_field else f"patch.{field}" for field in patch_fields
        })
        rest_fields.update({field: f"body.{field}" for field in patch_fields})
        required = {"request_id": "Stable identity for exact replay."}
        if architecture and edit:
            lite_fields.update(change_summary="patch.change_summary", expected_version="expected_revision from the scoped resource read")
            rest_fields.update(change_summary="body.change_summary", expected_version="body.expected_version")
            required["scope_ref"] = "The design parent from the retained REST design read."
        else:
            prefix = "parent" if architecture else "entity"
            lite_fields.update({f"{prefix}_type": "scope_ref.type", f"{prefix}_id": "scope_ref.id"})
            rest_fields[f"{prefix}_type"] = "Select the parent collection in the path."
            rest_fields[f"{prefix}_id"] = "Parent ID in the path."
        if edit:
            lite_fields[id_field] = "resource_id"
            rest_fields[id_field] = f"path.{id_field}"
            required["expected_revision"] = "Current revision from the scoped resource read."
        data_key = "architecture_design" if architecture else "screen"
        result = {"success": "Successful operation envelope",
                  data_key: "Lite returns resource and preview metadata. Read the native record for authored fields."}
        if architecture:
            rules.append("Send an empty diagram array for a design without diagrams; omit content to keep existing diagrams on edit.")
        else:
            result["design_system_gate"] = "design_system_gate on saves, including advisory warnings."
            rules += [
                "Legacy entity_type defaults to spec. Use empty HTML to create a placeholder and omit legacy empty edit fields.",
                "For a full native screen use the direct mockup page with include_content. Version-only changes use the native ref rules.",
            ]
        lite = {
            "lite_field_mapping": lite_fields, "lite_added_required_fields": required,
            "lite_selectors": {"resource_type": "diagram" if architecture else "mockup"},
            "lite_result_mapping": result,
        }
    elif name == "list_screen_mockups":
        rest_fields = {}
        lite = {
            "lite_field_mapping": {
                "board_id": "board_id", "entity_type": "filter.parent_type", "entity_id": "filter.parent_id",
                "screen_type": "filter.screen_type", "offset": "offset", "limit": "limit", "include_content": "filter.include_content",
            },
            "lite_selectors": {"entity_type": "resource", "projection": "native", "filter.resource_type": "mockup"},
            "lite_result_mapping": {
                "screens": "items", "total": "total_hint", "entity_type": "mockup_page.entity_type",
                "entity_id": "mockup_page.entity_id", "offset": "mockup_page.offset", "limit": "mockup_page.limit",
            },
        }
        rules += [
            "Select spec explicitly for the legacy default. Offset defaults to 0 and limit to 50. Clamp a legacy limit above 200 to 200.",
            "include_content defaults to false. The native response retains HTML availability, byte count and SHA-256.",
        ]
    elif name == "get_architecture_design":
        rest_fields.update(design_id="path.design_id", include_payloads="query.include_payloads, defaults to false")
        rules.append("Read the full native design by ID through REST. The scoped Lite read provides revision and preview metadata.")
    elif name == "list_architecture_designs":
        rest_fields.update(parent_type="Select the parent collection in the path.", parent_id="Parent ID in the path.",
                           include_payloads="For true, hydrate each listed design with query.include_payloads=true on its detail route.")
        rules.append("Read direct summaries from the native parent collection. Lite also provides the effective resource catalogue.")
    elif name == "validate_architecture_design_payload":
        rest_fields.update({field: f"body.{field}" for field in _ARCHITECTURE_AUTHOR_FIELDS})
        rest_fields.update(
            design_id="body.design_id for the update critique; write uses path.design_id",
            parent_type="Select the parent collection in the create write path.",
            parent_id="Parent ID in the create write path.",
            architecture_warning_acknowledgement="Write body only, when required by the critique.",
            commit="Validate first. For valid input, use the gated create or update route when commit is requested.",
            include_design="The write returns the full native design. Keep it when include_design was requested.",
        )
        rules.append("The validation response contains the critique. The write returns the committed ID and version; warning counts are derived from the critique.")
    elif name == "get_architecture_design_schema":
        rest_fields["board_id"] = "path.board_id; response keeps success and schema."
    elif name == "list_architecture_propagation_report":
        rest_fields = {field: f"query.{field}" for field in ("board_id", "limit", "offset", "include_clean", "parent_type_filter")}
        rules.append("The native report is the REST response body. The legacy MCP success wrapper is implicit in HTTP 200.")
    elif name == "import_excalidraw_architecture_diagram":
        rest_fields["design_id"] = "path.design_id"
        rest_fields.update({field: f"body.{field}" for field in (
            "title", "diagram_type", "description", "order_index", "replace_diagram_id", "change_summary", "expected_version",
        )})
        rest_fields["payload_json"] = "body.payload"
        rules.append("Omit optional empty legacy IDs and descriptions. The body is the updated native design.")
    elif name == "dump_architecture_diagram":
        rest_fields.update(design_id="path.design_id", diagram_id="path.diagram_id")
        rules.append("REST returns the typed payload, format, byte count and hash. The legacy dump string was the adapter serialization of that payload.")
    elif name == "delete_architecture_design":
        rest_fields.update(design_id="path.design_id", expected_version="query.expected_version")
        rules.append("HTTP 204 records success. A mismatched version returns the native conflict.")
    elif name == "delete_screen_mockup":
        rest_fields.update(entity_type="Select the source entity path (legacy default is spec).", entity_id="Source ID in the path.",
                           screen_id="Remove this ID from body.screen_mockups, retaining the other stored screens.")
        rules.append(
            "Read the source collection first. Spec updates also require expected_spec_version and expected_mockup_snapshot. "
            "Card snapshots remain read-only."
        )
    elif name == "annotate_mockup":
        rest_fields = {field: f"path.{field}" for field in ("board_id", "entity_type", "entity_id", "screen_id")}
        rest_fields["text"] = "body.text"
        rules.append("The response retains the native annotation. Choose spec for the legacy default entity type.")
    elif name == "copy_mockups_to_card":
        rest_fields = {field: f"path.{field}" for field in ("board_id", "spec_id", "card_id")}
        rest_fields["screen_ids"] = "body.screen_ids; omit for native effective selection"
        rules.append("The response retains native counts and fallback reasons. Repeating a copy preserves the governed Card snapshots.")

    if before != (lite.get("lite_field_mapping") or rest_fields).keys() or rest_fields and before != rest_fields.keys():
        raise ValueError(f"Incomplete Architecture or mockup mapping for {name}")
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    retained = {
        "rest_operations": [
            {"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)
        ],
        "rest_field_mapping": rest_fields,
    } if rest_fields else {}
    return {
        "old_envelope_names_requiring_field_mapping": [], "transport_rules": rules,
        "verification": ARCHITECTURE_MOCKUP_FIELD_EVIDENCE, **lite, **retained,
    }


# Board-scoped routes keep the Board ID in the path. The remaining entries
# specify the native route's path, query and body fields.
_GUIDELINE_HTTP_FIELDS = {
    "create_guideline": ("", "", "title content tags scope"),
    "list_guidelines": ("", "offset limit tag", ""),
    "get_board_guidelines": ("board_id", "", ""),
    "create_guideline_revision": ("board_id guideline_id", "", "idempotency_key patch declared_semantic_version"),
    "list_guideline_revisions": ("board_id guideline_id", "limit cursor profile", ""),
    "get_guideline_revision": ("board_id guideline_id revision_id", "", ""),
    "preview_guideline_impact": (
        "board_id guideline_id", "",
        "proposed_priority proposed_enforcement proposed_minimum_confidence idempotency_key to_revision_id",
    ),
    "get_guideline_impact": ("board_id guideline_id impact_receipt_id", "", ""),
    "list_guideline_impact_items": (
        "board_id guideline_id impact_receipt_id", "limit cursor entity_type item_kind profile", "",
    ),
    "adopt_guideline_revision": ("board_id guideline_id", "", "impact_receipt_id impact_digest idempotency_key"),
    "retire_guideline": ("board_id guideline_id", "", "status reason idempotency_key superseded_by_guideline_id"),
    "unlink_guideline_from_board": ("board_id guideline_id", "", ""),
    "list_default_guideline_candidates": ("", "scope template_id", ""),
    "update_default_guideline_refs": ("template_id", "", "guideline_default_refs"),
    "record_semantic_guideline_assessment_v2": (
        "board_id", "", "contract_version subject_type subject_id expected_subject_version binding_id "
        "expected_binding_revision guideline_revision_id idempotency_key confidence metric_results model_id expected_subject_edition",
    ),
    "list_semantic_guideline_assessments": (
        "board_id", "limit cursor entity_type subject_id guideline_id binding_id outcome currentness profile", "",
    ),
    "get_current_semantic_guideline_assessment": ("board_id", "entity_type subject_id binding_id profile", ""),
    "get_semantic_guideline_assessment": ("board_id receipt_id", "profile", ""),
    "list_semantic_guideline_findings": (
        "board_id", "limit cursor receipt_id guideline_id binding_id metric_id entity_type subject_id outcome profile", "",
    ),
    "list_semantic_guideline_waivers": (
        "board_id", "evaluated_at limit cursor finding_id metric_result_id receipt_id guideline_id binding_id "
        "metric_id entity_type subject_id status profile", "",
    ),
    "get_semantic_guideline_waiver": ("board_id waiver_id", "evaluated_at profile", ""),
    "list_semantic_guideline_waiver_events": ("board_id waiver_id", "", ""),
    "request_semantic_guideline_waiver": (
        "board_id", "", "metric_result_id finding_id receipt_id justification evidence_refs idempotency_key expires_at",
    ),
    "review_semantic_guideline_waiver": (
        "board_id waiver_id", "", "decision reason evidence_refs expected_waiver_revision idempotency_key",
    ),
    "revalidate_semantic_guideline_waiver": (
        "board_id waiver_id", "", "expected_waiver_revision evaluated_at idempotency_key",
    ),
    "revoke_semantic_guideline_waiver": (
        "board_id waiver_id", "", "reason evidence_refs expected_waiver_revision idempotency_key",
    ),
}
_GUIDELINE_HTTP_RULES = {
    "create_guideline": [
        "Omit body.board_id for the global catalog. For inline scope, send the Board ID and scope=inline. Trim tags and drop empty entries.",
        "The response contains the persisted native record and immutable initial revision identity.",
    ],
    "list_guidelines": [
        "Pass offset, limit and optional tag. The native response is an array; derive the legacy count from its length.",
    ],
    "get_board_guidelines": [
        "The ordered REST response is the native binding array; derive the legacy count from its length.",
        "The Lite context page gives priority, selection reason and the immutable content reference for each active binding.",
    ],
    "create_guideline_revision": [
        "Publish partial title, content and tags fields. Omit patch.metrics under A1-13; existing definitions carry forward.",
        "Keep the idempotency key across retries. The response contains native version classification and the immutable revision.",
    ],
    "preview_guideline_impact": [
        "Existing historical overrides carry forward into the sealed receipt. A1-13 removes new override input.",
        "The output receipt retains the digest and effective threshold map. Reuse the idempotency key for exact replay.",
    ],
    "adopt_guideline_revision": [
        "Pass the immutable impact receipt ID and digest. Reuse the key for exact replay. REST returns the receipt and applied binding.",
        "The Lite project adopt action uses the same receipt and takes the current project revision and a stable request ID.",
    ],
    "retire_guideline": [
        "Omit retirement_id to use the native deterministic identity from the Board and idempotency key.",
        "An explicit retirement_id remains supported. A superseded record requires a valid successor. Historical revision reads remain available.",
    ],
    "unlink_guideline_from_board": [
        "HTTP 204 removes the active link and the catalog identity and revisions remain readable.",
        "The Lite project unlink action takes the current project revision and a stable request ID.",
    ],
    "list_default_guideline_candidates": [
        "Use scope=global by default. Omit template_id to resolve the active template. The output separates head and pinned revision.",
    ],
    "update_default_guideline_refs": [
        "Send exact immutable global pins. Each requires guideline_id, revision_id, revision_number, semantic_version and revision_digest.",
        "Priority defaults to zero. Preserve a template ID on draft edits; the active template uses copy-on-write and returns the effective version.",
    ],
    "record_semantic_guideline_assessment_v2": [
        "Keep the v2 metric, pinpoint and evidence shapes. The server derives assessor, receipt identity and currentness.",
        "Lifecycle subjects require the current expected_subject_edition as well as expected_subject_version and binding revision.",
    ],
    "get_semantic_guideline_assessment": [
        "The historical REST receipt projection uses assessment.validation_edition for the native subject_edition.",
    ],
    "list_semantic_guideline_assessments": [
        "The REST history projection uses items[].validation_edition for the native subject_edition when present.",
    ],
    "request_semantic_guideline_waiver": [
        "Send expires_at in the REST body. Use explicit null when the legacy MCP call omits expiry. Pass the exact finding, metric result and receipt IDs and native evidence references.",
        "REST returns the waiver ID, status and scope digest. Read the waiver and its events for the mutation records.",
        "The requested exception preserves its native identity on exact retry.",
    ],
}


def guideline_field_mapping(name: str, before: set[str]) -> dict:
    path_fields, query_fields, body_fields = _GUIDELINE_HTTP_FIELDS[name]
    fields = {
        field: f"{place}.{field}"
        for place, names in (("path", path_fields), ("query", query_fields), ("body", body_fields))
        for field in names.split()
    }
    if "board_id" not in fields:
        fields["board_id"] = (
            "body.board_id for inline scope; REST authenticates the global catalog independently."
            if name == "create_guideline" else "Legacy Board authentication context; the REST catalog uses the local principal."
        )
    if "profile" in fields:
        fields["profile"] = "query.projection"
    if name in {"get_guideline_impact", "list_guideline_impact_items"}:
        fields["impact_receipt_id"] = "path.receipt_id"
    if "semantic_guideline" in name and "entity_type" in fields:
        fields["entity_type"] = "query.subject_type"
    if name == "preview_guideline_impact":
        fields["proposed_metric_threshold_overrides"] = "A1-13 removes new overrides; native REST inherits the active historical values."
    if before != fields.keys():
        raise ValueError(f"Incomplete Guideline mapping for {name}: {sorted(before ^ fields.keys())}")

    lite = {}
    if name == "get_board_guidelines":
        lite = {
            "lite_field_mapping": {"board_id": "board_id"},
            "lite_selectors": {"target_type": "context"},
            "lite_result_mapping": {
                "board_id": "result.board_id", "count": "Count all pages of result.effective_guidelines.",
                "guidelines": "result.effective_guidelines with immutable revision references; REST returns full records",
            },
        }
    elif name == "unlink_guideline_from_board":
        lite = {
            "lite_field_mapping": {"board_id": "board_id", "guideline_id": "patch.guidelines[0].guideline_id"},
            "lite_selectors": {"patch.guidelines[0].action": "unlink"},
            "lite_added_required_fields": {
                "expected_revision": "Current Board revision from pulse_read with profile=project.",
                "request_id": "Stable identity for exact replay.",
            },
        }
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    rules = list(_GUIDELINE_HTTP_RULES.get(name, []))
    if name in {"list_semantic_guideline_assessments", "list_semantic_guideline_findings", "list_semantic_guideline_waivers"}:
        rules.append("The REST page returns records, has_more and next_cursor. Keep the applied request limit for the legacy limit field.")
    if name in {"review_semantic_guideline_waiver", "revoke_semantic_guideline_waiver"}:
        rules.append("REST returns the current waiver ID, revision, status and replay flag. Read the waiver and its events for the mutation records.")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)],
        "rest_field_mapping": fields, "transport_rules": rules,
        "verification": WAIVER_REST_CONTRACT_EVIDENCE if name == "request_semantic_guideline_waiver" else GUIDELINE_FIELD_EVIDENCE,
        **lite,
    }


def card_authoring_mapping(name: str, before: set[str]) -> dict:
    fields = {"board_id": "board_id"}
    required = {"request_id": "Stable identity for exact replay."}
    rules = []
    if name in {"create_card", "update_card"}:
        create = name == "create_card"
        patch_fields = (
            "title", "description", "details", "priority", "assignee_id", "labels", "test_scenario_ids",
            "severity", "expected_behavior", "observed_behavior", "steps_to_reproduce", "action_plan",
        )
        fields.update({field: f"patch.{field}" for field in patch_fields})
        rules.append("For legacy callers, decode escaped newlines in long text and trim and filter multi-value entries before submission.")
        if create:
            fields.update({
                "spec_id": "spec_id",
                "card_type": "card_type; convert normal (the legacy default) to task",
                **{field: f"patch.{field}" for field in (
                    "status", "functional_requirement_ids", "business_rule_ids", "origin_task_id",
                )},
                "knowledge_propagation": "patch.knowledge_propagation; promote idempotency_key to request_id",
            })
            rules.extend([
                "Omit patch.knowledge_propagation for omitted selection. The selection state, mode, IDs, justification and relevance links keep their native fields.",
                "Creation resolves the Knowledge expected_revision at zero. The returned Knowledge revision is separate from the Card revision.",
                "For a Bug, supply origin_task_id and the required Bug fields. For a Test, supply test_scenario_ids.",
            ])
        else:
            fields.update(card_id="card_id", linked_test_task_ids="patch.linked_test_task_ids")
            required.update({
                "spec_id": "Current parent from the Card read.",
                "card_type": "Current Card kind from the Card read; convert normal to task.",
                "expected_revision": "Current Card revision from pulse_next or pulse_read.",
            })
            rules.append("Omit fields that the legacy tool treated as no-ops; explicit empty arrays in Lite may clear values.")
        selectors = {}
        result = {"success": "Successful tool response", "card": "card"}
        if create:
            result.update({
                field: f"knowledge_propagation.{field}"
                for field in ("contract_version", "operation_id", "revision", "replayed", "selection_state", "assignments")
            })
            rules.append("An exact replay returns the original Lite response, including the creation-time Knowledge replay flag.")
    else:
        add = name == "add_card_dependency"
        fields.update(card_id="target.id", depends_on_id="source.id")
        selectors = {"relation_type": "precedes", "operation": "add" if add else "remove"}
        required.update({
            "source.type": "The prerequisite's actual Card kind.",
            "target.type": "The dependent's actual Card kind.",
            "expected_revision": "Current revision of the dependent Card.",
        })
        result = {"success": "Successful tool response"}
        if add:
            result.update(card_id="relation.target.id", depends_on_id="relation.source.id", dependency_id="relation.id")
        else:
            rules.append("A missing edge maps to a typed NOT_FOUND. An exact replay of the removal returns the original success.")
    if before != fields.keys():
        raise ValueError(f"Incomplete Card authoring mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "lite_field_mapping": fields, "lite_selectors": selectors,
        "lite_added_required_fields": required, "lite_result_mapping": result,
        "transport_rules": rules, "verification": CARD_AUTHORING_EVIDENCE,
    }


_SPEC_VALIDATION_INPUT_FIELDS = (
    "idempotency_key", "expected_validation_edition", "expected_spec_version", "expected_head_revision",
    "expected_planning_manifest", "confidence", "confidence_justification", "clarity", "clarity_justification",
    "assertiveness", "assertiveness_justification", "decidability", "decidability_justification",
    "ambiguity", "ambiguity_justification", "recommendation", "pinpoints", "decomposition",
)


def execution_field_mapping(name: str, before: set[str]) -> dict:
    fields = {"board_id": _REST_RESOURCE_BOARD}
    rules = []
    lite = {}
    result = {}
    if name == "submit_spec_validation":
        fields.update(spec_id="path.spec_id", **{field: f"body.{field}" for field in _SPEC_VALIDATION_INPUT_FIELDS})
        routes = ("POST:/api/v1/specs/{spec_id}/validation",)
        lite = {
            "lite_field_mapping": {
                "board_id": "board_id", "spec_id": "entity_ref.id",
                **{field: f"spec_validation.{field}" for field in _SPEC_VALIDATION_INPUT_FIELDS},
            },
            "lite_selectors": {"entity_ref.type": "spec", "action": "validate"},
            "lite_added_required_fields": {
                "request_id": "Stable Lite mutation identity. Reuse the native idempotency_key as the request_id.",
                "expected_revision": "transition_revision from the same pulse_next validation-cycle read.",
            },
            "lite_result_mapping": {"native_conclusion": "spec_validation", "spec_status": "state"},
        }
        rules.append("Read the manifest and three native fence values from pulse_next with validation_cycle={} and keep them together.")
        result = {"native_conclusion": "REST body"}
    else:
        routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
        if name == "get_task_conclusions":
            fields["card_id"] = "path.card_id"
            result = {"conclusions": "body.conclusions", "bug_context": "body severity and expected, observed, reproduction and action-plan fields"}
            rules.append("An empty conclusions array represents the legacy no-conclusions note.")
        elif name == "delete_test_scenario":
            fields.update(spec_id="path.spec_id", scenario_id="remove the record with this id from body.test_scenarios")
            result = {"success": "HTTP 200", "updated_scope": "body.test_scenarios and linked Cards after the atomic cascade"}
            rules.append("Fetch the current Spec and send its version and scenario_snapshot as expected_spec_version and expected_scenario_snapshot.")
        elif name == "resolve_bug_regression_scenarios":
            fields.update({
                "board_id": "query.board_id", "bug_id": "path.card_id",
                "affected_task_ids": "repeated query.affected_task_ids",
                "candidate_scenario_ids": "repeated query.candidate_scenario_ids",
            })
            result = {"preview": "REST body"}
            rules.append("Omit candidate_scenario_ids for discovery. Send one empty value to classify an explicit empty selection.")
        else:
            fields.update({
                "subject_type": "select the Ideation, Refinement or Spec route",
                "subject_id": "path.ideation_id, path.refinement_id or path.spec_id",
                "assessment_kind": "query.assessment_kind",
            })
            result = {"data": "REST body"}
            if name != "get_current_quality_assessment":
                fields.update({field: f"query.{field}" for field in ("limit", "offset", "cursor")})
                rules.extend([
                    "Use a subject route with cursor= for the first native-shaped page and send the returned next_cursor on continuations.",
                    "Send limit=50 for the legacy default. Use offset=0 with a nonempty cursor.",
                    "Omit empty optional filters.",
                ])
                if name == "list_quality_assessments":
                    fields["state"] = "query.state"
                    rules.append("Current is supported. The baseline rejects stale and superseded. REST also reads previous editions.")
                else:
                    fields.update({field: f"query.{field}" for field in ("receipt_id", "category_code", "severity")})
                    rules.append("Use the subject route for cursor and assessment-kind filters, including when receipt_id is present.")
    if before != fields.keys():
        raise ValueError(f"Incomplete execution or quality mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)],
        "rest_field_mapping": fields, "rest_result_mapping": result,
        "transport_rules": rules, "verification": EXECUTION_FIELD_EVIDENCE, **lite,
    }


def code_traceability_field_mapping(name: str, before: set[str], operation: dict) -> dict:
    route = operation["rest"]
    if before != set(operation["native_inputs"]):
        raise ValueError(f"Code Traceability inventory differs from the frozen fields for {name}")
    fields = {key: f"path.{key}" for key in operation["path_owned"] if key in before}
    fields.update({key: f"body.{key}" for key in operation["body_fields"] if key in before})
    fields.update(operation["native_input_mapping"])
    if route["method"] in {"GET", "DELETE"}:
        fields.update({key: f"query.{key}" for key in before - fields.keys()})
    if before != fields.keys():
        raise ValueError(f"Incomplete Code Traceability mapping for {name}: {sorted(before ^ fields.keys())}")

    rules = ["Supply Board and resource identities in the path and use the route's existing principal and revision checks."]
    if "cursor" in before:
        rules.append("Start the REST list without a cursor and use its returned next_cursor with the same Board and filters.")
    if "body.selector.kind" in fields.values():
        rules.append("Put the selector fields inside the selector object. The other evidence fields remain alongside it.")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{key: route[key] for key in ("method", "path")}],
        "rest_field_mapping": dict(sorted(fields.items())),
        "rest_result_mapping": {"outcome": "HTTP status", "data": "Successful REST response body"},
        "transport_rules": rules,
        "verification": CODE_TRACEABILITY_FIELD_EVIDENCE,
    }


def planning_field_mapping(name: str, before: set[str]) -> dict:
    fields = {"board_id": _REST_RESOURCE_BOARD}
    rules = []
    result = {"data": "REST response body"}
    required = {}
    if "amendment" in name:
        fields = {field: f"path.{field}" for field in ("board_id", "bug_id", "amendment_id") if field in before}
        fields.update({field: f"body.{field}" for field in before - fields.keys()})
        if name == "create_amendment_revision":
            rules.append("Omit initial_status to create a draft, as in the legacy tool.")
        elif name == "confirm_amendment_coverage":
            rules.append("The server resolves the validator from the authenticated principal and verifies the bound regression evidence.")
        elif name == "transition_amendment_revision":
            rules.append("Use the dedicated coverage confirmation route to record bound coverage evidence.")
    elif name.startswith("derive_spec_from_"):
        parent = name.removeprefix("derive_spec_from_")
        fields[f"{parent}_id"] = f"path.{parent}_id"
        fields.update({field: f"body.{field}" for field in (
            "mockup_ids", "architecture_design_ids", "architecture_propagation_mode", "knowledge_propagation",
        )})
        if parent == "ideation":
            fields["delivery_context"] = "body.delivery_context"
        result = {"success": "HTTP 200", "creation_receipt": "REST response body"}
        rules.extend([
            "Omit default resource selections and use copy for the legacy propagation default.",
            "For an explicitly empty list, omit it to reproduce the legacy MCP default selection.",
            "Replay a submission with the same Knowledge idempotency key and resource selection.",
        ])
    elif name == "append_research_decision":
        fields["refinement_id"] = "path.refinement_id"
        fields.update({field: f"body.{field}" for field in (
            "expected_refinement_version", "expected_head_revision", "idempotency_key", "ledger_id", "supersedes_entry_id",
        )})
        fields.update({field: f"body.entry.{field}" for field in (
            "alternatives", "confidence", "decision", "evidence_absence_justification", "evidence_refs",
            "rationale", "status", "unknown",
        )})
        fields.update(anchor_ref="body.entry.anchor.anchor_ref", anchor_type="body.entry.anchor.anchor_type")
        required["body.operation"] = "Send supersede when supersedes_entry_id is present. Append is the default."
        rules.append("Send the original Refinement version to preserve its explicit concurrency fence. Replays use the same payload.")
    else:
        fields["refinement_id"] = "path.refinement_id"
        fields.update({field: f"query.{field}" for field in ("cursor", "ledger_id", "limit", "status")})
        rules.extend([
            "Send cursor= to start the native keyset page, followed by next_cursor for subsequent pages.",
            "Send limit=50 for the legacy default. Omit empty optional filters.",
        ])
    if before != fields.keys():
        raise ValueError(f"Incomplete planning field mapping for {name}: {sorted(before ^ fields.keys())}")
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)],
        "rest_field_mapping": dict(sorted(fields.items())), "rest_result_mapping": result,
        "transport_rules": rules, "verification": PLANNING_FIELD_EVIDENCE,
        **({"rest_required_fields": required} if required else {}),
    }


def agent_activity_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    method, path = routes[0].split(":", 1)
    fields = {}
    rules = []
    result = {"data": "REST response body"}
    if name in {"get_my_profile", "update_my_profile"}:
        rules.append("The active local bearer key supplies the global agent identity. No Board or agent ID is required.")
        if name == "get_my_profile":
            result = {
                "data": "REST response body with identity, profile, active state and timestamps",
                "permissions_and_role_summary": "Legacy role metadata retired under M14/R04.",
            }
        else:
            fields = {"description": "body.description", "objective": "body.objective"}
            rules.append("Omit either field or pass null to keep its value. Pass an empty string to clear it.")
            result = {"success": "body.success", "profile": "body.profile"}
    else:
        fields["board_id"] = "path.board_id"
        rules.append("The active local bearer key must belong to an agent assigned to the Board.")
        if name == "list_my_mentions":
            fields["include_seen"] = "query.include_seen"
            rules.append("Omit include_seen for the unseen-only default.")
        elif name == "mark_as_seen":
            fields["item_ids"] = "body.item_ids"
            rules.append("Blank IDs are discarded. Replays and duplicate IDs do not create duplicate seen records.")
        elif name == "get_activity_log":
            fields.update({
                field: f"query.{field}"
                for field in ("action", "card_id", "cursor", "envelope", "include_details", "limit", "offset")
            })
            result = {"data": "Raw list by default; {items, next_cursor} when query.envelope is true"}
            rules.extend([
                "Limit defaults to 50 and clamps to 200. Offset applies only before keyset pagination.",
                "Continue with the opaque next_cursor and the same Board, Card and action. HTTP 400 carries invalid cursor details.",
                "Use include_details for the sanitized native detail fields.",
            ])
    if before != fields.keys():
        raise ValueError(f"Incomplete agent activity field mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path}],
        "rest_field_mapping": dict(sorted(fields.items())),
        "rest_result_mapping": result,
        "transport_rules": rules,
        "verification": AGENT_ACTIVITY_FIELD_EVIDENCE,
    }


def collaboration_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    fields = {"board_id": "path.board_id"}
    result = {"data": "REST response body"}
    rules = []
    fixed = {}
    if name in {"archive_topic", "restore_topic"}:
        fields = {
            "topic_id": "path.topic_id",
            "board_id": "Immutable parent Board. Verify the Topic in GET /api/v1/boards/{board_id}/topics?include_archived=true.",
        }
        fixed["body.archived"] = name == "archive_topic"
        result = {
            "success": "HTTP 200", "topic": "REST response body",
            "impact": "Use body.id as topic_id and copy the four Story count fields.",
            "message": "Legacy informational prose from the archived state and body.name.",
        }
        rules.append("The local operator must have write access to the Topic's Board. The Topic write preserves its Stories.")
    elif name == "convert_stories_to_ideation":
        fields.update({field: f"body.{field}" for field in (
            "story_ids", "ideation_id", "title", "description", "problem_statement", "proposed_approach", "mockup_ids",
        )})
        fixed["body.mark_converted"] = True
        result = {
            "success": "body.success", "ideation": "body.ideation.id, title and status",
            "links": "body.links projected to id, story_id and ideation_id",
            "propagated_mockups": "body.propagated_mockups",
        }
        rules.extend([
            "Trim Story and mockup IDs and discard blank items. Send at least one Story ID.",
            "Omit an empty raw mockup array to keep the legacy all-mockups default. Send an empty normalized array for an explicit list reduced to zero items.",
            "Omit empty optional strings and convert literal backslash-n sequences in the three text fields to newlines.",
            "Omit ideation_id to create a new Ideation. Supply it to link the Stories to an existing editable Ideation in the Board.",
            "The native service limits each Story to one Ideation and rejects a link to a different one.",
        ])
    elif name == "copy_qa_to_card":
        fields.update(spec_id="path.spec_id", card_id="path.card_id")
        rules.append("Both parents must belong to the selected Board. Answered items become one Card comment per successful copy.")
        result = {
            "success": "body.success", "copied": "body.copied",
            "reason": "body.reason when no answered Q&A exists",
        }
    elif name == "list_snapshots":
        fields = {
            "entity_type": "Select the ideations or refinements route.",
            "entity_id": "path.ideation_id or path.refinement_id",
            "board_id": "Immutable parent Board. Verify board_id using the corresponding parent detail route.",
        }
        result = {
            "entity_type": "Selected route family", "entity_id": "Parent path ID",
            "count": "Length of the REST snapshot array", "snapshots": "REST snapshot array",
        }
    elif name == "list_agents":
        result = {
            "agents": "REST response array with identity, description, objective, active state and timestamps.",
            "role_summary": "Legacy effective role summary retired under M14/R04.",
        }
        rules.append("Use the local operator's Board access for the existing administration list.")
    elif name == "list_board_members":
        result = {
            "owner": "body.owner_id and type=user",
            "agents": "body.agents projected to id, name, description, objective, is_active and type=agent",
        }
        rules.append("Use the local operator's Board access for the existing Board detail.")
    elif name == "get_analytics":
        fields.update(metric_type="query.metric_type", from_date="query.from_date", to_date="query.to_date")
        rules.extend([
            "An active local bearer key must be assigned to the selected Board.",
            "Overview is the default. Projections use the native dispatcher for all eleven metric types.",
            "Date-only upper bounds include the selected UTC day. Timestamp upper bounds are exclusive. Empty or unparseable dates retain native optional bounds.",
            "Unknown metrics and inverted canonical windows return HTTP 400. Inaccessible Boards return the missing-Board HTTP 404.",
        ])
    if before != fields.keys():
        raise ValueError(f"Incomplete collaboration field mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)],
        "rest_field_mapping": dict(sorted(fields.items())),
        "rest_result_mapping": result,
        "transport_rules": rules,
        "verification": COLLABORATION_FIELD_EVIDENCE,
        **({"rest_required_fields": fixed} if fixed else {}),
    }


def structured_spec_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    fixed = {}
    result = {"data": "REST response body"}
    if name == "record_ambiguity_assessment":
        fields = {
            "board_id": "The server resolves the immutable Board from the parent; confirm board_id using its detail route.",
            "subject_type": "Select the ideations or refinements route.",
            "subject_id": "path.ideation_id or path.refinement_id",
            **{field: f"body.{field}" for field in (
                "idempotency_key", "expected_subject_version", "expected_subject_edition", "expected_head_revision",
            )},
            **{field: f"body.assessment.{field}" for field in ("score", "summary", "findings", "proposed_questions")},
        }
        fixed["body.assessment_kind"] = "ambiguity"
        result["outcome"] = "HTTP 201, including exact accepted replay"
        rules = [
            "Omit null arrays to use empty findings or proposed_questions.",
            "Submit the original version, edition and head revision. Exact retries return the original receipt ID.",
            "Proposed questions are recorded in the receipt and materialized in native Q&A with its existing deduplication. Exact replay preserves the original question identities.",
        ]
    elif name == "remove_spec_entity":
        fields = {field: f"path.{field}" for field in ("board_id", "spec_id", "target_type", "entity_id")}
        result = {
            "hard_removal": "Business Rule or API Contract response with success, removed, remaining and saturation.",
            "decision": "Revocation response with success, revoked and the retained Decision record.",
        }
        rules = [
            "Authenticate as an active agent assigned to the Board.",
            "The server removes only the requested ID in its write transaction. Decision revocation keeps the record.",
            "The native Spec Draft and linked-reference checks apply. Missing IDs return HTTP 404.",
        ]
    else:
        fields = {
            "board_id": "The server resolves the immutable Board from the Spec; confirm board_id using GET /api/v1/specs/{spec_id}.",
            "spec_id": "path.spec_id",
            "entity_type": "path.entity_type",
            "operation": "Use collection POST for create, member PATCH for update, or body.operation on member POST.",
            "entity_id": "path.entity_id when the operation targets a child; use __collection__ for the collection itself.",
            "payload_json": "body.payload",
            **{field: f"body.{field}" for field in (
                "expected_spec_version", "expected_structure_revision", "task_id", "task_role",
                "test_id", "test_role", "evidence_id", "idempotency_key", "ack_token",
            )},
        }
        rules = [
            "Send a JSON object for payload and send numeric revision strings as integers. Omit empty optional IDs, roles and tokens.",
            "Project structure batch and reorder use __collection__ when no node ID is supplied. The native replay binds the missing node ID.",
            "Supply the Spec and Project structure revisions plus the idempotency key for tree writes.",
            "For impacted semantic operations, use impact-preview or the HTTP 409 result to obtain the version-bound ack_token.",
            "API Contracts use their separately mapped contract operation.",
        ]
    if before != fields.keys():
        raise ValueError(f"Incomplete structured Spec field mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path} for method, path in (route.split(":", 1) for route in routes)],
        "rest_field_mapping": dict(sorted(fields.items())),
        "rest_result_mapping": result,
        "transport_rules": rules,
        "verification": STRUCTURED_SPEC_FIELD_EVIDENCE,
        **({"rest_required_fields": fixed} if fixed else {}),
    }


def consolidation_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    method, path = routes[0].split(":", 1)
    if name == "kg_begin_consolidation":
        fields = {
            "board_id": "path.board_id",
            **{field: f"body.{field}" for field in (
                "artifact_type", "artifact_id", "raw_content", "deterministic_candidates",
            )},
        }
        fixed = {}
        rules = [
            "Omit deterministic_candidates or pass null to start with an empty list.",
            "The native writer hashes the full content with the Board and artifact IDs and reports an unchanged prior commit.",
        ]
    else:
        fields = {"session_id": "path.session_id"}
        fixed = {"path.board_id": "Use the Board returned when the session opened."}
        rules = ["The active local bearer key must own the session and be assigned to the Board."]
        if name in {"kg_add_node_candidate", "kg_add_edge_candidate"}:
            fields["candidate"] = "body.candidate"
            rules.append("The native candidate schema and session-level candidate ID uniqueness apply.")
        elif name == "kg_get_similar_nodes":
            fields.update(candidate_id="path.candidate_id", top_k="query.top_k", min_similarity="query.min_similarity")
            rules.append("top_k defaults to 5 and accepts 1 through 50. min_similarity defaults to 0.3 and accepts 0 through 1.")
        elif name == "kg_commit_consolidation":
            fields.update(summary_text="body.summary_text", agent_overrides="body.agent_overrides")
            rules.append("Omit the empty summary or pass null. Overrides are keyed by candidate ID and use the native hint model.")
        elif name == "kg_abort_consolidation":
            fields["reason"] = "body.reason"
            rules.append("Omit the reason or pass null for the legacy empty default.")
    if before != fields.keys():
        raise ValueError(f"Incomplete consolidation field mapping for {name}: {sorted(before ^ fields.keys())}")
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path}],
        "rest_field_mapping": dict(sorted(fields.items())),
        "rest_result_mapping": {"data": "Native success DTO in the REST response body"},
        "transport_rules": rules,
        "verification": CONSOLIDATION_FIELD_EVIDENCE,
        **({"rest_required_fields": fixed} if fixed else {}),
    }


def kg_query_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    method, path = routes[0].split(":", 1)
    rules = ["Board access and the existing operation-level read policy apply."]
    aliases = {}
    result = {"data": "Native result in the REST response body"}
    if name == "kg_find_similar_decisions":
        result = {"decisions": "results", "count": "total"}
        rules.append("Pass topic explicitly, even when empty. top_k defaults to 10 and accepts any positive integer.")
    elif name == "kg_get_supersedence_chain":
        rules.append("node_type defaults to Decision. Unknown types return HTTP 400 with invalid_node_type before graph access.")
    elif name == "kg_get_decision_history":
        rules.append("use_semantic defaults to true. Pinned Grafx preserves the native title-match fallback when semantic topic search is unavailable.")
    elif name == "kg_takedown_status":
        rules.append("Pass exactly one nonblank selector. Missing timelines return HTTP 404 and invalid selectors return HTTP 422.")
    elif name == "kg_verify_grounding":
        aliases = {"retrieved_rows_json": "retrieved_rows", "pre_extracted_entities_json": "pre_extracted_entities"}
        rules.append("Decode rows into a JSON array of objects. For explicit entities, pass truthy entries as strings; omit the array for native inference.")
    binding = "body" if method == "POST" else "query"
    fields = {field: f"{binding}.{aliases.get(field, field)}" for field in sorted(before)}
    fields.update({field: f"path.{field}" for field in before if f"{{{field}}}" in path})
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path}],
        "rest_field_mapping": fields,
        "rest_result_mapping": result,
        "transport_rules": rules,
        "verification": KG_QUERY_FIELD_EVIDENCE,
    }


def kg_cognitive_field_mapping(name: str, before: set[str]) -> dict:
    routes, _, _ = VERIFIED_REST_DESTINATIONS[name]
    method, path = routes[0].split(":", 1)
    rules = {
        "kg_clear_cognitive_skip": [
            "Omit the generation selector to use the current generation. A supplied generation scopes the reopen.",
            "Use the existing human REST control. The native MCP call returns human_control_required without changing state.",
        ],
        "kg_evaluate_bug_cognitive_closure": [
            "Supply board_id to require a match with the Bug's Board. Omitting it uses the Board resolved from the Bug.",
            "Omitted or null evidence goes through the same native validation. The existing human REST control handles skip or no_action.",
        ],
        "kg_query_reflective": [
            "Use an active local credential assigned to the Board. The deadline may narrow the configured Board timeout.",
            "The native retrieval and critic budget apply. Wall-clock and cache observations depend on the execution.",
        ],
        "kg_record_cognitive_skip": [
            "Use the existing human REST control. The native MCP call returns human_control_required without changing state.",
            "The native ledger retains reason, justification, evidence and revisit metadata. Technical debt prevents a skip.",
        ],
        "kg_update_cognitive_pending_item": [
            "Bind the Board, generation and item in the path. The authorized agent updates one item and receives the generation counts.",
            "The native service validates summary_text for unsafe input and persists the structured outcome fields. Protected holds remain unchanged.",
        ],
    }
    fields = {field: f"body.{field}" for field in sorted(before)}
    fields.update({field: f"path.{field}" for field in before if f"{{{field}}}" in path})
    if name == "kg_evaluate_bug_cognitive_closure":
        fields["board_id"] = "query.board_id"
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path}],
        "rest_field_mapping": fields,
        "rest_result_mapping": {"data": "Native verdict or ledger result in the REST response body"},
        "transport_rules": rules[name],
        "verification": KG_COGNITIVE_FIELD_EVIDENCE,
    }


def kg_native_query_field_mapping(name: str, before: set[str]) -> dict:
    operation, _, _, _ = KG_NATIVE_QUERY_REST[name]
    method, path = operation.split(":", 1)
    fields = {key: f"body.{key}" for key in sorted(before)}
    if "{board_id}" in path:
        fields["board_id"] = "path.board_id"
    rules = {
        "kg_query_cypher": [
            "Use the assigned Board's read-only query. Bind values through params rather than the query text.",
            "The native default returns a bounded 200-row agent page. Positive windows up to 1000 are accepted.",
            "The native projection strips embeddings, reports the row bounds and rounds numeric scores.",
        ],
        "kg_query_global": [
            "An empty Board ID searches all assigned Boards. A supplied ID scopes the query to that assigned Board.",
            "The native requested graph layer, result count and digest ordering apply.",
        ],
        "kg_query_natural": [
            "Use since and until as latest source-update bounds. The native result includes the applied layer and audit.",
            "The Board deadline, natural-query length limit and serialized response budget continue to apply.",
        ],
    }
    return {
        "old_envelope_names_requiring_field_mapping": [],
        "rest_operations": [{"method": method, "path": path}],
        "rest_field_mapping": fields,
        "rest_result_mapping": {"data": "Native query result in the REST response body"},
        "transport_rules": rules[name],
        "verification": KG_NATIVE_QUERY_FIELD_EVIDENCE,
    }


def apply_operational_contracts(inputs: dict, outputs: dict, models: dict) -> None:
    """Compose the Lite workflow contract over the baseline field mappings."""
    from core.domain.delivery_progress import DeliveryProgress
    from core.domain.spec_qualitative_assessment import SpecQualitativeAssessment
    from core.models.lite_scope_progress import LiteRequirementProgress
    from core.models.quality_assessment import QualityFindingInput

    operational = read_json(CONTRACTS / "lite-operational-projections.json")
    for model in (DeliveryProgress, SpecQualitativeAssessment, QualityFindingInput, LiteRequirementProgress):
        schema = model.model_json_schema()
        models.update(schema.pop("$defs", {}))
        models[model.__name__] = schema
    models.update(operational["definitions"])
    models["LiteWork"]["properties"]["requirement_progress"] = ref("LiteRequirementProgress")
    models["LiteWork"]["properties"]["reporting"]["properties"]["implementation"] = TEXT
    models["LiteNextStep"] = closed({
        "state": choices("actionable", "blocked", "confirmed", "no_action"),
        "instruction": TEXT,
        "tool": IDENTIFIER,
        "arguments": {"type": "object"},
        "required_fields": array(IDENTIFIER, uniqueItems=True),
        "example_fields": {"type": "object", "description": "Illustrative values. Replace the placeholders and supply the actual assessment or test result."},
    }, "state", "instruction")
    models["LiteVerificationSetup"] = closed({
        "automated_scenario_count": {"type": "integer", "minimum": 1},
        "scenarios_to_check": array(IDENTIFIER, maxItems=25, uniqueItems=True),
        "runner_lookup": choices("checked", "partial", "unavailable"),
        "truncated": {"type": "boolean"},
        "instruction": TEXT,
    }, "automated_scenario_count", "scenarios_to_check", "runner_lookup", "truncated", "instruction")
    models["LiteWork"]["properties"]["next_step"] = ref("LiteNextStep")
    models["LiteWork"]["properties"]["verification_setup"] = ref("LiteVerificationSetup")
    models["RefinementStatus"]["enum"] = [status.value for status in RefinementStatus]
    models["LitePending"]["properties"]["repair"] = ref("LitePendingRepair")
    models["CardResponse"]["properties"]["spec_links"] = ref("LiteSpecLinks")

    card = inputs["pulse_card_save"]
    card["oneOf"] = [item for item in card["oneOf"] if item["properties"]["card_type"].get("const") != "test"]
    for variant in card["oneOf"]:
        variant["properties"]["patch"]["properties"].pop("linked_test_task_ids", None)
    relation = inputs["pulse_relation_save"]["properties"]
    for key, description in {
        "operation": "Use add to create a link and remove to delete it.",
        "expected_revision": "For link_task, copy result.spec_links.spec_revision from the Task detail.",
        "expected_edition": "For link_task, copy result.spec_links.spec_edition from the same Task detail.",
        "expected_card_revision": "For link_task, copy result.spec_links.card_revision from the same Task detail.",
    }.items():
        relation[key] = relation[key] | {"description": description}

    progress = inputs["pulse_report_progress"]
    progress["properties"].update({
        "checkpoint": ref("DeliveryProgress") | {"description": "Save recovery details, changed files and remaining work with summary."},
        "summary": TEXT | {"description": "Summarize what changed and why."},
        "expected_revision": {"type": "integer", "minimum": 1, "description": "Copy work.reporting.arguments.expected_revision from pulse_next."},
        "expected_spec_revision": {"type": "integer", "minimum": 1, "description": "Copy work.reporting.arguments.expected_spec_revision from pulse_next."},
    })
    progress["dependentRequired"] = {"checkpoint": ["summary"]}
    scenario = models["LiteScenarioResult"]
    scenario["properties"].update({
        "verification": operational["scenario_proof_input"],
        "validated_revision": REVISION | {"description": "Copy expected_spec_revision from this request."},
    })
    scenario["allOf"] = [
        {"not": {"required": ["evidence", "verification"]}},
        {"if": {"anyOf": [{"required": ["evidence"]}, {"required": ["verification"]}]},
         "then": {"properties": {"status": {"enum": ["passed", "failed"]}}}},
    ]
    models["LiteCommittedScenario"] = {**scenario, "properties": {
        **{key: value for key, value in scenario["properties"].items() if key != "verification"},
        "verification_id": IDENTIFIER,
    }, "allOf": [rule for rule in scenario["allOf"] if "not" not in rule]}

    transitions = inputs["pulse_transition"]["oneOf"]
    spec = next(item for item in transitions if "spec_validation" in item["properties"])
    spec["properties"]["validation"] = operational["validation_input"]
    spec["required"] = [key for key in spec["required"] if key not in {"expected_revision", "request_id"}]
    for rule in spec["allOf"]:
        if rule["if"].get("required") == ["spec_validation"]:
            rule["then"]["required"] = ["expected_revision", "request_id"]
    spec["allOf"].extend((
        {"if": {"required": ["validation"]}, "then": {
            "properties": {"action": constant("validate")}, "not": {"required": ["spec_validation"]},
            "required": ["expected_revision", "request_id"],
        }},
        {"if": {"properties": {"action": {"not": constant("validate")}}},
         "then": {"required": ["expected_revision", "request_id"]}},
    ))
    for kind in ("ideation", "refinement"):
        assessment = deepcopy(operational["ambiguity_input"])
        if kind == "ideation":
            assessment["required"].append("scope")
            assessment["description"] = "Ideation evaluation requires score, summary, and scope with Domains and Dependencies."
        else:
            assessment["properties"].pop("scope")
            assessment["description"] = "Refinement evaluation uses score and summary, with findings required for a positive score. Omit scope."
        transitions.append(closed({
            "board_id": IDENTIFIER | {"maxLength": COMMUNITY_BOARD_ID_MAX_LENGTH},
            "entity_ref": closed({"type": constant(kind), "id": IDENTIFIER}, "type", "id"),
            "request_id": IDENTIFIER | {"pattern": r"\S"}, "expected_revision": THREAD_REVISION,
            "action": constant("record_ambiguity"), "ambiguity_assessment": assessment,
        }, "board_id", "entity_ref", "request_id", "expected_revision", "action", "ambiguity_assessment"))

    next_fields = {
        "spec_id": IDENTIFIER, "spec_edition": {"type": "integer", "minimum": 1},
        "phase": choices("planning", "execution", "closed"),
        "completion": closed({"state": choices("pending", "ready", "confirmed", "cancelled")}, "state"),
        "work": ref("LiteWork"),
        "next_step": ref("LiteNextStep"),
    }
    next_guide = outputs["pulse_next"]["oneOf"][0]["properties"]
    next_guide.update({
        **next_fields, "validation_report": ref("SpecValidationReport"),
        "next_transition": closed({
            "tool": constant("pulse_transition"),
            "arguments": closed({
                "board_id": IDENTIFIER, "entity_ref": ref("LiteEntityReference"),
                "action": choices("evaluate", "record_ambiguity", "complete"), "expected_revision": THREAD_REVISION,
            }, "board_id", "entity_ref", "action", "expected_revision"),
            "required_fields": array(choices("request_id", "ambiguity_assessment"), minItems=1, uniqueItems=True),
        }, "tool", "arguments", "required_fields"),
        "start_execution": closed({
            "tool": constant("pulse_transition"),
            "arguments": closed({
                "board_id": IDENTIFIER, "entity_ref": ref("LiteEntityReference"),
                "action": constant("start"), "expected_revision": THREAD_REVISION,
            }, "board_id", "entity_ref", "action", "expected_revision"),
        }, "tool", "arguments"),
        "next_work": {"allOf": [ref("LiteWork"), {"required": ["target", "action", "revision", "transition_revision"]}]},
        "work_blockers": array(ref("LitePending"), maxItems=10),
        "verification_setup": ref("LiteVerificationSetup"),
    })
    recorded = outputs["pulse_report_progress"]["oneOf"][0]["properties"]
    recorded["next"]["properties"].update(next_fields)
    for properties in (next_guide, recorded["next"]["properties"]):
        properties["metrics"]["properties"]["verified"] = ref("LiteMetric")
    recorded["committed_results"]["properties"].update({
        "checkpoint_id": IDENTIFIER, "scenarios": array(ref("LiteCommittedScenario")),
    })
    outputs["pulse_transition"]["oneOf"][0]["oneOf"][0]["properties"].update({
        "validation_report": ref("SpecValidationReport"),
        "ambiguity_assessment": closed({"result_id": {"type": "string", "minLength": 1},
                                        "subject_edition": {"type": "integer", "minimum": 1},
                                        "status": constant("accepted")}, "result_id", "subject_edition", "status"),
    })


def compact_output_schema(schema):
    """Omit display titles without changing keys or validation constraints."""
    if not isinstance(schema, dict):
        return schema
    result = {key: value for key, value in schema.items() if key != "title"}
    for key in ("properties", "$defs", "patternProperties", "dependentSchemas"):
        if key in result:
            result[key] = {name: compact_output_schema(value) for name, value in result[key].items()}
    for key in ("items", "if", "then", "else", "not", "contains", "additionalProperties", "propertyNames"):
        if key in result:
            result[key] = compact_output_schema(result[key])
    for key in ("oneOf", "anyOf", "allOf", "prefixItems"):
        if key in result:
            result[key] = [compact_output_schema(value) for value in result[key]]
    return result


def generate(folder: Path) -> None:
    from jsonschema import Draft202012Validator
    from core.domain.criterion_verification import CriterionRequirementLink
    from core.domain.project_structure import ProjectStructureMutation
    from core.domain.spec_evaluation import SpecEvaluationInput
    from core.models.knowledge_propagation import KnowledgeRelevanceLinkRequest
    from core.models.lineage_query import LineagePathStep
    from core.models.schemas import BoardSettings, IdeationSummary, SpecValidationConclusionResponse, SpecValidationSubmit
    from pulse_lite.inbound.lite_mcp_context import LiteBoardContext
    from pulse_lite.inbound.lite_mcp_list import LiteWorkListItem
    from pulse_lite.inbound.lite_mcp_spec_children import LiteCriterion, LiteTextRequirement

    baseline = read_json(INVENTORY / "baseline-openapi.json")["components"]["schemas"]
    models = convert_refs(baseline) | lite_models()
    completeness_key = "min_spec_planning_completeness"
    models["BoardSettings"]["properties"][completeness_key] = BoardSettings.model_json_schema()["properties"][completeness_key]
    spec_response = models["SpecResponse"]
    spec_properties = spec_response["properties"]
    read_spec_response = {
        **spec_response, "properties": {
            **spec_properties, "execution_contract": nullable(spec_properties["execution_contract"]),
        },
    }
    for model in (LiteBoardContext, IdeationSummary, LiteWorkListItem, CriterionRequirementLink,
                  KnowledgeRelevanceLinkRequest, LiteCriterion, LiteTextRequirement, ProjectStructureMutation):
        projected = model.model_json_schema(mode="serialization")
        for name, definition in projected.pop("$defs", {}).items():
            models.setdefault(name, definition)
        models.setdefault(model.__name__, projected)
    models["LineagePathStep"] = LineagePathStep.model_json_schema(mode="serialization")
    for model in (SpecValidationSubmit, SpecValidationConclusionResponse, SpecEvaluationInput):
        schema = model.model_json_schema()
        models.update(schema.pop("$defs", {}))
        models[model.__name__] = schema
    resource_schema = read_json(CONTRACTS / "operational-resource.schema.json")
    models["LiteOperationalResource"] = {
        key: value for key, value in resource_schema.items() if key not in {"$schema", "$id"}
    }
    tools = read_json(INVENTORY / "baseline-mcp-schemas.json")
    code_traceability = read_json(ROOT / CODE_TRACEABILITY_TRANSPORT_EVIDENCE)["operations"]
    inputs = input_for(models, tools)
    outputs = output_for()
    if inputs.keys() != MCP_GROUPS.keys() or inputs.keys() != outputs.keys():
        raise ValueError("The operation contracts and the crosswalk targets differ")
    folder.mkdir(parents=True, exist_ok=True)
    examples = draft_examples()
    standard_error = {
        "error": {"code": "NOT_FOUND", "message": "Entity not found", "details": {}, "retryable": False},
    }
    cases = {}
    wire_inputs = deepcopy(inputs)
    apply_operational_contracts(wire_inputs, outputs, models)
    for name, schema in wire_inputs.items():
        published_input = bundle(name + ":input", schema, models)
        output_models = models | {"SpecResponse": read_spec_response} if name == "pulse_read" else models
        published_output = compact_output_schema(bundle(name + ":output", outputs[name], output_models))
        Draft202012Validator.check_schema(published_input)
        Draft202012Validator.check_schema(published_output)
        valid = examples[name]
        invalid = {**valid, "unexpected_field": True}
        validator = Draft202012Validator(published_input)
        if error := next(validator.iter_errors(valid), None):
            detail = "; ".join(item.message for item in error.context[:4]) or error.message
            raise ValueError(f"{name} has an invalid draft example: {detail}")
        if validator.is_valid(invalid):
            raise ValueError(f"{name} accepted unknown envelope fields")
        Draft202012Validator(published_output).validate(standard_error)
        cases[name] = {"valid_input": valid, "invalid_input": invalid, "valid_error_output": standard_error}
        write_json(folder / f"{name}.input.schema.json", published_input)
        write_json(folder / f"{name}.output.schema.json", published_output)
    write_json(folder / "validated-examples.json", cases)

    rows = read_csv(ROOT / "MCP_TOOL_CROSSWALK.csv")
    diffs = {}
    for row in rows:
        name, target = row["old_tool"], row["destination"]
        original = tools[name]
        before = set(original["published_input_schema"].get("properties", {}))
        candidates = inputs.get(target)
        variants = candidates.get("oneOf", [candidates]) if candidates else []
        after = {field for variant in variants for field in variant.get("properties", {})}
        if target == "pulse_relation_save" and name != "okto_pulse_link_task":
            after -= {"spec_id", "expected_card_revision"}
        if target == "pulse_read" and name != "okto_pulse_get_traceability_report":
            after.discard("traceability")
        if target == "pulse_read" and name != "okto_pulse_list_qa":
            after.discard("qa_filter")
        diffs[name] = {
            "destination": target, "authority": row["authority"],
            "input_before": original["published_input_schema"],
            "output_before": original["published_output_schema"],
            "candidate_input_schema": f"{target}.input.schema.json" if candidates else None,
            "candidate_output_schema": f"{target}.output.schema.json" if candidates else None,
            "same_envelope_names": sorted(before & after),
            "old_envelope_names_requiring_field_mapping": sorted(before - after),
            "new_envelope_names": sorted(after - before),
            "verification": "pending field-level mapping and binding",
        }
        if name == "okto_pulse_list_default_board_config_versions":
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                rest_method="GET",
                rest_path="/api/v1/default-board-config/versions",
                rest_field_mapping={
                    "board_id": "Native MCP authentication context. The global REST catalogue uses the local operator principal.",
                    "scope": "query.scope, defaults to global",
                    "offset": "query.offset, defaults to 0 when paging",
                    "limit": "query.limit, defaults to 20 when paging and clamps at 200",
                },
                rest_page_envelope=[
                    "scope", "active_id", "versions", "total_count", "returned_count",
                    "offset", "limit", "has_more", "next_offset", "truncated",
                ],
                verification="inventory/r5-default-board-version-pages.json",
            )
        short_name = name.removeprefix("okto_pulse_")
        if short_name in AUTHORING_RETIREMENT_ROUTES:
            diffs[name].update(authoring_retirement_mapping(short_name, before))
        if short_name in SPEC_CHILD_AUTHORING_TOOLS:
            diffs[name].update(spec_child_authoring_mapping(short_name, before))
        if short_name in CONVERSATION_TOOLS:
            diffs[name].update(conversation_mapping(short_name, before))
        if short_name in ARCHITECTURE_MOCKUP_FIELD_TOOLS:
            diffs[name].update(architecture_mockup_mapping(short_name, before))
        if short_name in GUIDELINE_FIELD_TOOLS:
            diffs[name].update(guideline_field_mapping(short_name, before))
        if short_name in CARD_AUTHORING_TOOLS:
            diffs[name].update(card_authoring_mapping(short_name, before))
        if short_name in EXECUTION_FIELD_TOOLS:
            diffs[name].update(execution_field_mapping(short_name, before))
        if name in code_traceability and not code_traceability[name]["formal_receipt_operation"]:
            diffs[name].update(code_traceability_field_mapping(name, before, code_traceability[name]))
        if short_name in PLANNING_FIELD_TOOLS:
            diffs[name].update(planning_field_mapping(short_name, before))
        if short_name in AGENT_ACTIVITY_FIELD_TOOLS:
            diffs[name].update(agent_activity_field_mapping(short_name, before))
        if short_name in COLLABORATION_FIELD_TOOLS:
            diffs[name].update(collaboration_field_mapping(short_name, before))
        if short_name in STRUCTURED_SPEC_FIELD_TOOLS:
            diffs[name].update(structured_spec_field_mapping(short_name, before))
        if short_name in CONSOLIDATION_REST:
            diffs[name].update(consolidation_field_mapping(short_name, before))
        if short_name in KG_QUERY_FIELD_TOOLS:
            diffs[name].update(kg_query_field_mapping(short_name, before))
        if short_name in KG_COGNITIVE_FIELD_TOOLS:
            diffs[name].update(kg_cognitive_field_mapping(short_name, before))
        if short_name in KG_NATIVE_QUERY_REST:
            diffs[name].update(kg_native_query_field_mapping(short_name, before))
        if short_name in VERIFIED_FORMAL_REMOVALS:
            if target != "FORMAL_REMOVAL":
                raise ValueError(f"Invalid formal removal verification for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                removed_public_input_fields=sorted(before),
                verification=FORMAL_RECEIPT_REMOVAL_EVIDENCE,
            )
        if short_name in CHECKLIST_REST_FIELDS:
            fields = CHECKLIST_REST_FIELDS[short_name]
            routes, _, _ = VERIFIED_REST_DESTINATIONS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete REST field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                rest_operations=[
                    {"method": method, "path": path}
                    for method, path in (route.split(":", 1) for route in routes)
                ],
                rest_field_mapping=fields,
                verification=CHECKLIST_TRANSPORT_EVIDENCE,
            )
        if short_name in QUALITY_REST_FIELDS:
            fields = QUALITY_REST_FIELDS[short_name]
            operations, _, _ = VERIFIED_REST_DESTINATIONS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete quality REST field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                rest_operations=[
                    {"method": method, "path": path}
                    for method, path in (route.split(":", 1) for route in operations)
                ],
                rest_field_mapping=fields,
                verification=QUALITY_TRANSPORT_TEST,
            )
            if short_name in QUALITY_REQUIRED_REST_FIELDS:
                diffs[name]["rest_required_fields"] = QUALITY_REQUIRED_REST_FIELDS[short_name]
        if short_name in REST_FIELD_VERIFICATION:
            report, fields = REST_FIELD_VERIFICATION[short_name]
            (operation,), _, _ = VERIFIED_REST_DESTINATIONS[short_name]
            method, path = operation.split(":", 1)
            if before != fields.keys():
                raise ValueError(f"Incomplete REST field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                rest_method=method,
                rest_path=path,
                rest_field_mapping=fields,
                verification=report,
            )
        if short_name in SPEC_EVALUATION_LITE_FIELDS:
            fields = SPEC_EVALUATION_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                verification=SPEC_EVALUATION_TRANSPORT_TEST,
            )
        if short_name in LIFECYCLE_LITE_FIELDS:
            fields = LIFECYCLE_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite lifecycle field mapping for {name}")
            diffs[name].update(
                lite_field_mapping=fields,
                lite_added_required_fields={
                    "request_id": "idempotency key",
                    "expected_revision": "transition_revision from pulse_next",
                },
            )
            if short_name == "move_card":
                diffs[name]["lite_report_rule"] = (
                    "Omit report when no execution report is authored. A Lite report requires all five core fields. "
                    "Use native REST for partial reports and placement."
                )
        if short_name == "evaluate_ideation":
            diffs[name]["transport_rule"] = (
                "pulse_transition evaluate enters the evaluating state. "
                "The native REST evaluate operation records scores without moving the Ideation."
            )
        if short_name in VALIDATION_LITE_FIELDS:
            fields = VALIDATION_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite validation field mapping for {name}")
            diffs[name].update(
                lite_field_mapping=fields,
                lite_result_mapping={"$": "task_validation"} if short_name == "get_task_validation" else {
                    "data": "validation_cycle",
                },
            )
        if short_name == "update_test_scenario_status":
            diffs[name].update(
                lite_field_mapping={
                    "board_id": "board_id",
                    "spec_id": "resolved from the selected Card",
                    "scenario_id": "scenario_results[].scenario_id",
                    "status": "scenario_results[].status for declared outcomes. Use REST for authored lifecycle states.",
                    "evidence": "Use REST for authenticated status publication with the issued evidence.",
                },
                lite_added_required_fields={
                    "card_id": "active Card linked to the scenario",
                    "expected_revision": "Card progress revision from pulse_next",
                    "expected_spec_revision": "Spec revision from pulse_next. Use for validated_revision too.",
                    "request_id": "idempotency key",
                },
            )
        if short_name == "list_blockers":
            fields = {
                "board_id": "board_id and target_id with target_type=board",
                "stale_hours": "board_blockers.stale_hours",
                "filter_type": "board_blockers.filter_type",
            }
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite Board blockers field mapping for {name}")
            diffs[name].update(
                lite_field_mapping=fields,
                lite_result_mapping={"$": "board_blockers"},
            )
        if short_name == "link_task":
            fields = {
                "board_id": "board_id",
                "card_id": "source.id (source.type=card or the actual Card type)",
                "target_id": "target.id",
                "target_type": "target.type (map the legacy aliases to canonical target types)",
                "spec_id": "spec_id for Spec children. For target.type=spec, use target.id.",
            }
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite task-link field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                lite_field_mapping=fields,
                lite_selectors={"relation_type": "link_task", "operation": "add"},
                lite_target_aliases={
                    "scenario": "test_scenario", "fr": "functional_requirement", "rule": "business_rule",
                    "tr": "technical_requirement", "contract": "api_contract",
                    "ir": "integration_requirement", "or": "observability_requirement",
                },
                lite_added_required_fields={
                    "request_id": "Idempotency key",
                    "expected_revision": "Spec version",
                    "expected_edition": "Spec edition",
                    "expected_card_revision": "Card progress revision from pulse_next",
                },
                lite_result_mapping={
                    "success": "Successful relation envelope",
                    "linked_tasks": "task_link.linked_task_ids",
                    "link_changed": "task_link.link_changed",
                    "idempotent": "Inverse of task_link.link_changed for the original execution",
                    "traceability_only": "task_link.traceability_only",
                    "saturation": "task_link.saturation",
                    "coverage_note": "task_link.coverage_note",
                    "card_id": "relation.source.id",
                    "target-specific id": "relation.target.id",
                },
                rest_operations=[
                    {"method": method, "path": path}
                    for method, path in (route.split(":", 1) for route in TASK_LINK_REST_ROUTES)
                ],
                verification=TASK_LINK_TRANSPORT_TEST,
            )
        if short_name == "get_traceability_report":
            fields = {
                "board_id": "board_id",
                "ideation_id": "traceability.ideation_id in view=sdlc. Omit the empty legacy default.",
                "spec_id": "traceability.spec_id in view=sdlc. Omit the empty legacy default.",
                "include_artifacts": "traceability.include_artifacts in view=sdlc, default false",
                "query": "traceability with the same bugs, coverage, impact or lineage discriminator and selectors",
            }
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite traceability field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[],
                lite_field_mapping=fields,
                lite_selectors={"target_type": "traceability", "default_report": {"traceability": {"view": "sdlc"}}},
                lite_result_mapping={
                    "$": "result",
                    "artifact_summary.artifact_drilldown": "pulse_read and executable arguments, with native entity context",
                    "typed_errors": "error.code and error.details.reason",
                },
                rest_operations=[
                    {"view": view, "method": method, "path": path}
                    for view, route in TRACEABILITY_REST_ROUTES.items()
                    for method, path in (route.split(":", 1),)
                ],
                rest_field_mapping={
                    "bugs": {"date_from": "query.from", "date_to": "query.to", "status": "query.status",
                             "group_by": "query.group_by", "severity": "query.severity"},
                    "coverage": {"subject_ref": "path.spec_id from spec:<id>", "graph_mode": "query.graph_mode"},
                    "impact": {"subject_ref": "path.spec_id and path.decision_id from spec:<id>:decision:<id>",
                               "max_depth": "query.max_depth"},
                    "lineage": {"subject_ref": "query.subject_ref", "max_depth": "query.max_depth"},
                    "shared": {"board_id": "path.board_id", "limit": "query.limit",
                               "cursor": "query.cursor within the same transport", "timeout_ms": "query.timeout_ms"},
                },
                verification=TRACEABILITY_TRANSPORT_TEST,
            )
        if short_name in PLANNING_CONTEXT_LITE_FIELDS:
            fields = PLANNING_CONTEXT_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                verification=PLANNING_CONTEXT_TRANSPORT_TEST,
            )
        if short_name == "get_task_context":
            if before != CARD_CONTEXT_LITE_FIELDS.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=CARD_CONTEXT_LITE_FIELDS,
                verification=CARD_CONTEXT_TRANSPORT_TEST,
            )
        if short_name == "get_allowed_transitions":
            if before != ALLOWED_TRANSITIONS_LITE_FIELDS.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=ALLOWED_TRANSITIONS_LITE_FIELDS,
                verification=ALLOWED_TRANSITIONS_TRANSPORT_TEST,
            )
        if short_name in SPEC_COLLECTION_LITE_FIELDS:
            fields = SPEC_COLLECTION_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                verification=SPEC_COLLECTION_TRANSPORT_TEST,
            )
        if short_name in PLANNING_HISTORY_TOOLS:
            kind = PLANNING_HISTORY_TOOLS[short_name]
            fields = {"board_id": "board_id", f"{kind}_id": "target_id", "limit": "limit", "offset": "offset"}
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                verification=PLANNING_HISTORY_TRANSPORT_TEST,
            )
        if short_name in CARD_READ_LITE_FIELDS:
            fields = CARD_READ_LITE_FIELDS[short_name]
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                verification=CARD_READ_TRANSPORT_TEST,
            )
        if short_name == "get_spec":
            fields = {"board_id": "board_id", "spec_id": "target_id"}
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                lite_selectors={"target_type": "spec", "profile": "detail"},
                lite_result_mapping={"$": "result"}, verification=SPEC_DETAIL_TRANSPORT_TEST,
            )
        if short_name == "list_by_board":
            if before != BOARD_ENTITY_LIST_FIELDS.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=BOARD_ENTITY_LIST_FIELDS,
                lite_filter_aliases={"ideation_id": "filter.parent_id", "topic_id": "filter.parent_id"},
                verification=BOARD_ENTITY_LIST_TRANSPORT_TEST,
            )
        if short_name == "get_board":
            if before != BOARD_OVERVIEW_FIELDS.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=BOARD_OVERVIEW_FIELDS,
                lite_include_encoding="array of known collections. Expand legacy '*' to all four values.",
                verification=BOARD_OVERVIEW_TRANSPORT_TEST,
            )
        if short_name == "list_my_boards":
            if before:
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping={},
                lite_selectors={"entity_type": "board", "projection": "native"},
                verification=BOARD_DIRECTORY_TRANSPORT_TEST,
            )
        if short_name in KNOWLEDGE_DETAIL_TOOLS:
            kind = KNOWLEDGE_DETAIL_TOOLS[short_name]
            fields = {"board_id": "board_id", f"{kind}_id": "scope_ref.id", "knowledge_id": "target_id"}
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                lite_selectors={"target_type": "resource", "profile": "knowledge", "scope_ref.type": kind},
                lite_result_mapping={"knowledge" if kind == "card" else "$": "result"},
                verification=KNOWLEDGE_DETAIL_TRANSPORT_TEST,
            )
        if short_name == "list_knowledge":
            fields = {
                "board_id": "board_id", "entity_type": "filter.parent_type",
                "entity_id": "filter.parent_id", "filters": "filter.mime_type for the legacy MIME filter",
            }
            if before != fields.keys():
                raise ValueError(f"Incomplete Lite field mapping for {name}")
            diffs[name].update(
                old_envelope_names_requiring_field_mapping=[], lite_field_mapping=fields,
                lite_selectors={"entity_type": "resource", "projection": "native"},
                lite_result_mapping={
                    "knowledge_bases": "items", "count": "total_hint",
                    "entity_type": "knowledge_page.entity_type", "entity_id": "knowledge_page.entity_id",
                },
                verification=KNOWLEDGE_LIST_TRANSPORT_TEST,
            )
    write_json(folder / "baseline-schema-diffs.json", diffs)
    print(json.dumps({"draft_inputs": len(inputs), "draft_outputs": len(outputs), "baseline_diffs": len(diffs)}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the committed contracts without rewriting them.")
    args = parser.parse_args()
    contracts = CONTRACTS / "migration"
    if not args.check:
        generate(contracts)
        return
    with TemporaryDirectory(prefix="pulse-lite-contracts-") as temporary:
        regenerated = Path(temporary)
        generate(regenerated)
        expected = {path.name: path.read_text(encoding="utf-8") for path in regenerated.glob("*.json")}
        committed = {path.name: path.read_text(encoding="utf-8") for path in contracts.glob("*.json")}
        differences = sorted(name for name in expected.keys() | committed.keys()
                             if expected.get(name) != committed.get(name))
        if differences:
            raise SystemExit(f"Regenerated contracts differ: {', '.join(differences)}")
        print(f"Verified {len(expected)} regenerated contract files")


if __name__ == "__main__":
    main()
