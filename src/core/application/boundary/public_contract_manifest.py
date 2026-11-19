"""Stable, edition-neutral manifest of supported Core import surfaces.

Downstream editions import this manifest from the installed Core distribution and
gate every static or dynamic Core dependency against it.  Keeping the declaration
in Core prevents Community/SaaS allowlists from silently drifting apart.
"""

from __future__ import annotations

import hashlib

PUBLIC_CORE_CONTRACT_MANIFEST_VERSION = "1.0"

PUBLIC_CORE_CONTRACT_SURFACES: tuple[str, ...] = tuple(
    sorted(
        (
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
            "core.application",
            "core.composition",
            "core.composition.isolated_runtime_provider_scope",
            "core.configure_auth",
            "core.configure_settings",
            "core.configure_storage",
            "core.discovery_intent_catalog",
            "core.domain",
            "core.events",
            "core.events.types.QualityAssessmentRecorded",
            "core.events.types.QualityClarificationChanged",
            "core.get_auth_provider",
            "core.get_settings",
            "core.get_storage_provider",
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
            "core.kg.config_guard",
            "core.kg.cypher_templates",
            "core.kg.cursor_codec",
            "core.kg.data_provider_ownership_gate",
            "core.kg.embedding",
            "core.kg.global_discovery.schema",
            "core.kg.graph_availability",
            "core.kg.health",
            "core.kg.health_state",
            "core.kg.hybrid_search.hybrid",
            "core.kg.interfaces",
            "core.kg.kg_service",
            "core.kg.logical_transfer",
            "core.kg.orphan_integrity",
            "core.kg.primitives",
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
            "core.kg.write_barrier",
            "core.mcp",
            "core.models",
            "core.ports",
            "core.register_package_version_provider",
            "core.resolve_package_version",
            "core.__version__",
            "core.register_relational_schema_lifecycle_orchestrator",
            "core.repositories",
            "core.repositories.interfaces",
            "core.reset_auth_for_tests",
            "core.reset_package_version_provider_for_tests",
            "core.reset_relational_schema_lifecycle_orchestrator",
            "core.resolve_relational_schema_lifecycle_orchestrator",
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
            "core.services.flow_health",
            "core.services.policy_resource_readiness",
            "core.services.application_agents",
            "core.services.application_kg",
            "core.services.ambiguity_assessment",
            "core.services.architecture",
            "core.services.architecture_observability",
            "core.services.bug_regression_preview",
            "core.services.bug_allocation_repair.BugAllocationRepairError",
            "core.services.cancellation",
            "core.services.checklist",
            "core.services.cognitive_effectiveness_service",
            "core.services.code_evidence",
            "core.services.code_evidence_rebase",
            "core.services.code_investigation",
            "core.services.code_traceability_gate",
            "core.services.default_board_config_api",
            "core.services.default_board_configuration",
            "core.services.design_system",
            "core.services.delivery_summary.build_delivery_summary_population",
            "core.services.discovery_executor",
            "core.services.discovery_selector_catalog",
            "core.services.effective_resource_propagation",
            "core.services.gate_contracts",
            "core.services.governance_observability",
            "core.services.kg_health_readiness_service",
            "core.services.knowledge_propagation",
            "core.services.implementation_targets",
            "core.services.quality_assessment",
            "core.services.quality_assessment_lifecycle",
            "core.services.quality_projection_currentness",
            "core.services.persisted_delivery_readiness",
            "core.services.reference_resolution",
            "core.services.research_decision_ledger",
            "core.services.resource_gate",
            "core.services.resource_gate_contracts",
            "core.services.spec_entity_canonicalization",
            "core.services.spec_readiness",
            "core.services.spec_planning_readiness.count_effective_planning_exceptions",
            "core.services.resource_lineage",
            "core.services.ska_observability",
            "core.services.spec_structured_entities",
            "core.services.test_scenario_lifecycle",
            "core.services.task_delivery_summary.present_task_delivery_summary",
            "core.services.task_requirement_decision.TaskRequirementDecisionState",
            "core.services.task_requirement_decision.prepare_task_requirement_decision",
            "core.services.task_requirement_decision.task_requirement_preview",
            "core.services.task_requirement_decision.task_requirement_scenario_digest",
            "core.services.traceability",
            "core.telemetry",
        )
    )
)

PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST = hashlib.sha256(
    "\n".join(PUBLIC_CORE_CONTRACT_SURFACES).encode("utf-8")
).hexdigest()

_PRIVATE_CORE_IMPLEMENTATION_PREFIXES: tuple[str, ...] = (
    "core.infra.database",
    "core.kg.governance",
    "core.kg.interfaces.registry",
    "core.kg.workers",
    "core.mcp.server",
    "core.models.db",
    "core.repositories.sqlalchemy",
    "core.services.main",
    "core.services.settings_service",
)


def is_public_core_contract(reference: str) -> bool:
    """Return whether a fully-qualified reference is covered by the manifest."""

    if any(
        reference == private or reference.startswith(private + ".")
        for private in _PRIVATE_CORE_IMPLEMENTATION_PREFIXES
    ):
        return False
    return any(
        reference == allowed or reference.startswith(allowed + ".")
        for allowed in PUBLIC_CORE_CONTRACT_SURFACES
    )


__all__ = [
    "PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST",
    "PUBLIC_CORE_CONTRACT_MANIFEST_VERSION",
    "PUBLIC_CORE_CONTRACT_SURFACES",
    "is_public_core_contract",
]
