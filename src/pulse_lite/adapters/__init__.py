"""Lazy public adapter exports; importing the package does not compose a runtime."""

from importlib import import_module

_EXPORTS = {
    'CommunityCrossEncoderReranker': 'pulse_lite.adapters.rerank',
    'CommunityBoardSourceReader': 'pulse_lite.adapters.board_source_reader',
    'CommunityBoardRebuildIngestionAdapter': 'pulse_lite.adapters.board_rebuild_ingestion',
    'CommunityAgentAuthenticationGateway': 'pulse_lite.adapters.relational_application',
    'CommunityAmendmentRevisionApiBackend': 'pulse_lite.adapters.relational_application',
    'CommunityBoundaryCheckResult': 'pulse_lite.adapters.boundary_evidence',
    'CommunityContentIngestionResolver': 'pulse_lite.adapters.content_ingestion',
    'CommunityLocalLeaseProvider': 'pulse_lite.adapters.coordination',
    'CommunityLocalWriteLockPort': 'pulse_lite.adapters.coordination',
    'CommunitySqlAlchemyClaimRepository': 'pulse_lite.adapters.coordination',
    'CommunityFileSystemRebuildAuditArtifactStore': 'pulse_lite.adapters.rebuild_audit_storage',
    'CommunityRebuildAuditArtifactStoreResolver': 'pulse_lite.adapters.rebuild_audit_storage',
    'CommunityFileSystemStorage': 'pulse_lite.adapters.storage',
    'CommunityInMemoryCache': 'pulse_lite.adapters.memory',
    'CommunityInMemoryRateLimiter': 'pulse_lite.adapters.memory',
    'CommunityInMemorySessionStore': 'pulse_lite.adapters.memory',
    'CommunityKGEventsReader': 'pulse_lite.adapters.kg_events',
    'CommunityKGOperationalPorts': 'pulse_lite.adapters.kg_operational',
    'CommunityKgComposition': 'pulse_lite.adapters.composition',
    'CommunityMCPAuthContext': 'pulse_lite.adapters.mcp_auth',
    'CommunityApiKeySessionMiddleware': 'pulse_lite.adapters.mcp_host',
    'CommunityMcpHostProvider': 'pulse_lite.adapters.mcp_host',
    'CommunityMcpAuthenticator': 'pulse_lite.adapters.mcp_auth',
    'CommunityPermissionPresetGateway': 'pulse_lite.adapters.relational_application',
    'CommunityRelationalApplicationAdapter': 'pulse_lite.adapters.relational_application',
    'CommunityRelationalSchemaLifecycleOrchestrator': 'pulse_lite.adapters.relational_schema_lifecycle',
    'CommunitySentenceTransformerProvider': 'pulse_lite.adapters.embedding',
    'CommunitySqlAlchemyKGOperationalReadModel': 'pulse_lite.adapters.kg_operational',
    'CommunitySqlAlchemyKGWorkerAudit': 'pulse_lite.adapters.kg_operational',
    'CommunitySqlAlchemyKGWorkerQueue': 'pulse_lite.adapters.kg_operational',
    'CommunityStubEmbeddingProvider': 'pulse_lite.adapters.embedding',
    'CommunityTelemetryStateCarrier': 'pulse_lite.adapters.telemetry_state',
    'CommunityTestEvidenceError': 'pulse_lite.adapters.test_evidence',
    'MCPAuthContext': 'pulse_lite.adapters.mcp_auth',
    'ProductExecutionObservation': 'pulse_lite.adapters.test_evidence',
    'SingletonSchedulerControl': 'pulse_lite.adapters.scheduler',
    'auth_context_from_session': 'pulse_lite.adapters.mcp_auth',
    'build_community_boundary_evidence': 'pulse_lite.adapters.boundary_evidence',
    'build_community_runtime_smoke_evidence': 'pulse_lite.adapters.smoke_evidence',
    'build_community_mcp_asgi_app': 'pulse_lite.adapters.mcp_host',
    'build_community_kg_composition': 'pulse_lite.adapters.composition',
    'build_community_telemetry_state_carrier': 'pulse_lite.adapters.telemetry_state',
    'community_storage_provider': 'pulse_lite.adapters.composition',
    'configure_community_kg_registry': 'pulse_lite.adapters.composition',
    'create_mcp_auth_factory': 'pulse_lite.adapters.mcp_auth',
    'make_community_mcp_authenticator': 'pulse_lite.adapters.mcp_auth',
    'register_community_mcp_host': 'pulse_lite.adapters.mcp_host',
    'principal_from_auth_session': 'pulse_lite.adapters.mcp_auth',
    'make_community_relational_schema_lifecycle_orchestrator': 'pulse_lite.adapters.relational_schema_lifecycle',
    'register_community_relational_schema_lifecycle': 'pulse_lite.adapters.relational_schema_lifecycle',
    'register_community_content_ingestion_resolver': 'pulse_lite.adapters.content_ingestion',
    'register_community_coordination_providers': 'pulse_lite.adapters.coordination',
    'register_community_kg_events_reader': 'pulse_lite.adapters.kg_events',
    'register_community_kg_operational_ports': 'pulse_lite.adapters.kg_operational',
    'register_community_reranker': 'pulse_lite.adapters.rerank',
    'register_community_telemetry_state_carrier': 'pulse_lite.adapters.telemetry_state',
    'resolve_pulse_db_path': 'pulse_lite.adapters.board_source_reader',
    'run_manifest_and_build_evidence_v2': 'pulse_lite.adapters.test_evidence',
    'verify_community_evidence_v2': 'pulse_lite.adapters.test_evidence',
}

__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(_EXPORTS[name]), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
