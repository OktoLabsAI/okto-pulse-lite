"""Executable F13 provenance registry for Community-owned adapters."""

from __future__ import annotations

from pathlib import Path

from core.application.boundary.adapter_provenance import (
    audit_adapter_provenance,
)
from core.application.boundary.public_contract_manifest import (
    PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST,
    PUBLIC_CORE_CONTRACT_MANIFEST_VERSION,
    PUBLIC_CORE_CONTRACT_SURFACES as CORE_PUBLIC_CORE_CONTRACT_SURFACES,
)
from core.ports.f13 import AdapterProvenanceRegistration


_CROSS_EDITION_CONTRACT_EXPECTATION: tuple[str, ...] = (
    "pulse_lite.api.auth_deps",
    "pulse_lite.app",
    "core.AuthProvider",
    "core.AuthenticationError",
    "core.AuthenticationPort",
    "core.AuthorizationDenied",
    "core.CoreSettings",
    "core.Credential",
    "core.DEFAULT_STREAM_CHUNK_SIZE",
    "core.InvalidCredential",
    "core.MissingCredential",
    "core.Principal",
    "core.RelationalSchemaLifecycleOrchestrator",
    "core.StorageObjectStat",
    "core.StorageProvider",
    "core.configure_auth",
    "core.configure_settings",
    "core.configure_storage",
    "core.get_auth_provider",
    "core.get_settings",
    "core.get_storage_provider",
    "core.register_package_version_provider",
    "core.resolve_package_version",
    "core.__version__",
    "core.register_relational_schema_lifecycle_orchestrator",
    "core.reset_auth_for_tests",
    "core.reset_package_version_provider_for_tests",
    "core.reset_relational_schema_lifecycle_orchestrator",
    "core.resolve_relational_schema_lifecycle_orchestrator",
    "core.application",
    "core.composition",
    "core.composition.isolated_runtime_provider_scope",
    "core.discovery_intent_catalog",
    "core.domain",
    "core.events",
    "core.events.types.QualityAssessmentRecorded",
    "core.events.types.QualityClarificationChanged",
    "core.inbound.architecture_classification.CLASSIFICATION_REQUEST_ERRORS",
    "core.inbound.architecture_classification.ClassificationErrorProjection",
    "core.inbound.architecture_classification.classification_error",
    "core.inbound.delivery_readiness_error.READINESS_ERRORS",
    "core.inbound.delivery_readiness_error.project_readiness_error",
    "core.inbound.enum_error_envelope",
    "core.inbound.guideline_policy_cursor.policy_cursor_codec_from_settings",
    "core.inbound.guideline_policy_error.guideline_policy_http_status",
    "core.inbound.guideline_policy_error.project_guideline_policy_error",
    "core.inbound.human_validation_cycle_error.project_subject_edit_requires_draft_error",
    "core.inbound.policy_transition_error.project_policy_transition_rejection",
    "core.inbound.quality_assessment_error",
    "core.inbound.ska_contract_error",
    "core.inbound.spec_dependency_error",
    "core.kg.async_bridge",
    "core.kg.board_rebuild_adapter",
    "core.kg.blocking_io.run_blocking_graph_io",
    "core.kg.board_source_store",
    "core.kg.canonical_cognitive_preservation",
    "core.kg.candidate_decision_store",
    "core.kg.cognitive_action_center",
    "core.kg.cognitive_badge_resolver",
    "core.kg.cognitive_readiness",
    "core.kg.cognitive_pending_list.CognitivePendingListError",
    "core.kg.cognitive_pending_list.list_cognitive_pending_page",
    "core.kg.cognitive_pending_update.CognitivePendingUpdateError",
    "core.kg.cognitive_pending_update.update_agent_cognitive_pending_item",
    "core.kg.config_guard",
    "core.kg.consolidation_transaction.commit_consolidation_transaction",
    "core.kg.consolidation_transaction.record_consolidation_hold",
    "core.kg.cypher_templates",
    "core.kg.cursor_codec",
    "core.kg.data_provider_ownership_gate",
    "core.kg.embedding",
    "core.kg.global_discovery.schema",
    "core.kg.graph_availability",
    "core.kg.graph_export.GraphExportError",
    "core.kg.graph_export.export_board_jsonld",
    "core.kg.grounding.check_answer_entities",
    "core.kg.health",
    "core.kg.health_state",
    "core.kg.hybrid_search.hybrid",
    "core.kg.interfaces",
    "core.kg.kg_service",
    "core.kg.logical_transfer",
    "core.kg.orphan_integrity",
    "core.kg.primitives",
    "core.kg.query_contract.GraphLayer",
    "core.kg.query_contract.parse_related_context_rel_types",
    "core.kg.query_contract.validate_related_context_artifact_ref",
    "core.kg.quarantine",
    "core.kg.recovery_execution",
    "core.kg.rebuild_audit",
    "core.kg.rebuild_confirmation",
    "core.kg.rebuild_deterministic",
    "core.kg.rebuild_generation",
    "core.kg.rebuild_preflight",
    "core.kg.rebuild_report",
    "core.kg.rebuild_service",
    "core.kg.rebuild_sources",
    "core.kg.relational_projection",
    "core.kg.reflective_query.ReflectiveQueryInputError",
    "core.kg.reflective_query.execute_reflective_query",
    "core.kg.reflective_query.validate_reflective_query",
    "core.kg.rerank.factory",
    "core.kg.rerank.token_overlap",
    "core.kg.safe_write_lifecycle",
    "core.kg.schema_contract",
    "core.kg.schemas",
    "core.kg.scoring",
    "core.kg.search",
    "core.kg.session_manager",
    "core.kg.single_writer_lock",
    "core.kg.stress_runner",
    "core.kg.tier_power",
    "core.kg.tool_schemas.AlternativeResult",
    "core.kg.tool_schemas.AlternativesResponse",
    "core.kg.tool_schemas.ConstraintExplanation",
    "core.kg.tool_schemas.ConstraintExplanationResponse",
    "core.kg.tool_schemas.ContextHop",
    "core.kg.tool_schemas.DecisionHistoryResponse",
    "core.kg.tool_schemas.EntityGroundingResponse",
    "core.kg.tool_schemas.KGNodeResult",
    "core.kg.tool_schemas.LearningResult",
    "core.kg.tool_schemas.LearningsResponse",
    "core.kg.tool_schemas.RelatedContextResponse",
    "core.kg.write_barrier",
    "core.kg.query_response_budget.KGNaturalQueryBoundaryGuard",
    "core.kg.query_response_budget.round_kg_numbers",
    "core.kg.reflective_query.run_budgeted_query",
    "core.kg.tool_schemas.GlobalQueryResponse",
    "core.kg.tool_schemas.GlobalResult",
    "core.mcp",
    "core.models",
    "core.ports",
    "core.repositories",
    "core.repositories.interfaces",
    "core.runtime_registry",
    "core.services.ProjectionOperationInFlight",
    "core.services.amendment_revision",
    "core.services.amendment_revision_api",
    "core.services.analytics_contract",
    "core.services.analytics_foundation",
    "core.services.analytics_service",
    "core.services.analytics_workspace",
    "core.services.board_kg_analytics",
    "core.services.coverage_traceability",
    "core.services.critical_context_guard.FullContextGuardError",
    "core.services.flow_health",
    "core.services.policy_resource_readiness",
    "core.services.application_agents",
    "core.services.application_kg",
    "core.services.ambiguity_assessment",
    "core.services.architecture",
    "core.services.architecture_observability",
    "core.services.bug_regression_preview",
    "core.services.bug_regression_scenarios.CoverageBasis",
    "core.services.cancellation",
    "core.services.card_errors.CardOperationError",
    "core.services.card_operational_freeze.require_card_operational_mutation_allowed",
    "core.services.card_traceability.TRACEABILITY_TARGET_FIELDS",
    "core.services.card_traceability.TraceabilityTargetNotFoundError",
    "core.services.checklist",
    "core.services.code_evidence",
    "core.services.code_evidence_rebase",
    "core.services.code_investigation",
    "core.services.code_traceability_gate",
    "core.services.cognitive_effectiveness_service",
    "core.services.default_board_config_api",
    "core.services.default_board_configuration",
    "core.services.design_system",
    "core.services.bug_allocation_repair.BugAllocationRepairError",
    "core.services.delivery_summary.build_delivery_summary_population",
    "core.services.spec_planning_readiness.COVERAGE_READ_PERMISSIONS",
    "core.services.spec_planning_readiness.count_effective_planning_exceptions",
    "core.services.spec_planning_readiness.read_planning_link_gaps",
    "core.services.task_delivery_summary.present_task_delivery_summary",
    "core.services.task_requirement_decision.TaskRequirementDecisionState",
    "core.services.task_requirement_decision.prepare_task_requirement_decision",
    "core.services.task_requirement_decision.task_requirement_preview",
    "core.services.task_requirement_decision.task_requirement_scenario_digest",
    "core.services.discovery_executor",
    "core.services.discovery_selector_catalog",
    "core.services.effective_resource_propagation",
    "core.services.gate_contracts",
    "core.services.governance_observability",
    "core.services.kg_health_readiness_service",
    "core.services.knowledge_propagation",
    "core.services.knowledge_governance_projection.serialize_knowledge_base",
    "core.services.implementation_targets",
    "core.services.impact_evidence.resolve_impact_evidence_mode",
    "core.services.lite_completion.LITE_FINAL_REPORT_FIELDS",
    "core.services.lite_completion.completion_store",
    "core.services.lite_completion.task_handoff_score_issues",
    "core.services.quality_assessment",
    "core.services.quality_assessment_lifecycle",
    "core.services.quality_projection_currentness",
    "core.services.persisted_delivery_readiness",
    "core.services.reference_resolution",
    "core.services.reviewer_separation.evaluate_task_reviewer_separation",
    "core.services.research_decision_ledger",
    "core.services.resource_gate_contracts",
    "core.services.resource_gate",
    "core.services.resource_lineage",
    "core.services.ska_observability",
    "core.services.spec_entity_canonicalization",
    "core.services.spec_readiness",
    "core.services.spec_structured_entities",
    "core.services.test_scenario_lifecycle",
    "core.services.traceability",
    "core.telemetry",
)

# Core owns the shipping manifest.  This expectation makes a Core/Community branch
# mismatch fail at import/CI time instead of silently widening or narrowing the
# allowlist; the effective Community allowlist is always built from the installed
# Core wheel plus the two edition-local surfaces below.
_COMMUNITY_LOCAL_CONTRACT_SURFACES = tuple(
    item
    for item in _CROSS_EDITION_CONTRACT_EXPECTATION
    if item.startswith("pulse_lite.")
)
_EXPECTED_CORE_CONTRACT_SURFACES = tuple(
    item
    for item in _CROSS_EDITION_CONTRACT_EXPECTATION
    if item.startswith("core.")
)
if len(_EXPECTED_CORE_CONTRACT_SURFACES) != len(
    CORE_PUBLIC_CORE_CONTRACT_SURFACES
) or set(_EXPECTED_CORE_CONTRACT_SURFACES) != set(CORE_PUBLIC_CORE_CONTRACT_SURFACES):
    raise RuntimeError(
        "public_core_contract_manifest_mismatch: Community was built against a "
        "different Core public-contract manifest "
        f"(core_version={PUBLIC_CORE_CONTRACT_MANIFEST_VERSION}, "
        f"core_digest={PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST})"
    )

PUBLIC_CORE_CONTRACT_SURFACES: tuple[str, ...] = (
    *_COMMUNITY_LOCAL_CONTRACT_SURFACES,
    *CORE_PUBLIC_CORE_CONTRACT_SURFACES,
)

PRIVATE_CORE_IMPLEMENTATION_SURFACES: tuple[str, ...] = (
    "core.infra.database",
    "core.kg.governance",
    "core.kg.interfaces.get_kg_registry",
    "core.kg.interfaces.registry",
    "core.kg.workers",
    "core.mcp.server",
    "core.models.db",
    "core.repositories.sqlalchemy",
    "core.services.main",
    "core.services.settings_service",
)


COMMUNITY_ADAPTER_PROVENANCE_REGISTRY: tuple[AdapterProvenanceRegistration, ...] = (
    AdapterProvenanceRegistration(
        adapter_key="community_sqlalchemy_uow",
        owner="okto-pulse-community/relational",
        implementation_module=("pulse_lite.adapters.sqlalchemy_unit_of_work"),
        implementation_symbol="CommunityUnitOfWork",
        port_module="core.repositories.interfaces.unit_of_work",
        port_symbol="PulseUnitOfWork",
        dependencies=("sqlalchemy", "aiosqlite"),
        contract_test="tests/test_r01b_unit_of_work_parity.py::test_ac2_unit_of_work_satisfies_ports",
    ),
    AdapterProvenanceRegistration(
        adapter_key="community_application_persistence",
        owner="okto-pulse-community/relational",
        implementation_module=(
            "pulse_lite.adapters.sqlalchemy_application_persistence"
        ),
        implementation_symbol="CommunitySqlAlchemyApplicationPersistence",
        port_module="core.ports.application_persistence",
        port_symbol="ApplicationPersistencePort",
        dependencies=("sqlalchemy", "aiosqlite"),
        contract_test="tests/test_application_persistence_adapter.py::test_application_persistence_round_trip_includes_and_rollback",
    ),
    AdapterProvenanceRegistration(
        adapter_key="community_realm_access",
        owner="okto-pulse-community/relational",
        implementation_module="pulse_lite.adapters.sqlalchemy_realm_access",
        implementation_symbol="CommunitySqlAlchemyRealmAccess",
        port_module="core.ports.realm_access",
        port_symbol="RealmAccessPort",
        dependencies=("sqlalchemy", "aiosqlite"),
        contract_test="tests/test_f03_realm_isolation.py::test_f03_two_realms_hide_known_ids_and_reject_cross_realm_writes",
    ),
    AdapterProvenanceRegistration(
        adapter_key="community_graph_transaction",
        owner="okto-pulse-community/graph",
        implementation_module="pulse_lite.adapters.routed_graph_transaction",
        implementation_symbol="CommunityRoutedGraphTransaction",
        port_module="core.kg.interfaces.graph_transaction",
        port_symbol="GraphTransaction",
        dependencies=("okto-grafx",),
        contract_test="tests/test_grafx_graph_transaction.py::test_begin_and_commit_publish_one_real_grafx_transaction",
    ),
)


def audit_community_adapter_provenance(
    source_root: str | Path | None = None,
) -> dict[str, object]:
    root = (
        Path(source_root)
        if source_root is not None
        else Path(__file__).resolve().parents[3]
    )
    return audit_adapter_provenance(
        root,
        public_core_surfaces=PUBLIC_CORE_CONTRACT_SURFACES,
        private_core_surfaces=PRIVATE_CORE_IMPLEMENTATION_SURFACES,
        registrations=COMMUNITY_ADAPTER_PROVENANCE_REGISTRY,
        bridge_ledger=(),
        bridge_budget=0,
    )


__all__ = [
    "COMMUNITY_ADAPTER_PROVENANCE_REGISTRY",
    "PRIVATE_CORE_IMPLEMENTATION_SURFACES",
    "PUBLIC_CORE_CONTRACT_SURFACES",
    "audit_community_adapter_provenance",
]
