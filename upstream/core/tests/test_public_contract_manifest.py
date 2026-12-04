from __future__ import annotations

import hashlib

from core.application.boundary.public_contract_manifest import (
    PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST,
    PUBLIC_CORE_CONTRACT_MANIFEST_VERSION,
    PUBLIC_CORE_CONTRACT_SURFACES,
    is_public_core_contract,
)


def test_public_contract_manifest_is_stable_unique_and_package_safe() -> None:
    assert PUBLIC_CORE_CONTRACT_MANIFEST_VERSION == "1.0"
    assert PUBLIC_CORE_CONTRACT_SURFACES == tuple(sorted(PUBLIC_CORE_CONTRACT_SURFACES))
    assert len(PUBLIC_CORE_CONTRACT_SURFACES) == len(set(PUBLIC_CORE_CONTRACT_SURFACES))
    assert PUBLIC_CORE_CONTRACT_MANIFEST_DIGEST == hashlib.sha256(
        "\n".join(PUBLIC_CORE_CONTRACT_SURFACES).encode("utf-8")
    ).hexdigest()

    forbidden = (
        "core.infra.database",
        "core.models.db",
        "core.repositories.sqlalchemy",
        "core.services.main",
        "core.mcp.server",
    )
    assert not any(
        item == prefix or item.startswith(prefix + ".")
        for item in PUBLIC_CORE_CONTRACT_SURFACES
        for prefix in forbidden
    )


def test_public_contract_resolution_is_exact_or_descendant_only() -> None:
    assert (
        "core.composition.isolated_runtime_provider_scope"
        in PUBLIC_CORE_CONTRACT_SURFACES
    )
    assert is_public_core_contract(
        "core.composition.isolated_runtime_provider_scope"
    )
    assert is_public_core_contract("core.ports.design_system")
    assert is_public_core_contract(
        "core.domain.knowledge_selection.KnowledgeSelection"
    )
    assert is_public_core_contract(
        "core.domain.resource_revision.ResourceRevisionStamp"
    )
    assert is_public_core_contract(
        "core.ports.knowledge_propagation.KnowledgePropagationPort"
    )
    assert is_public_core_contract(
        "core.ports.knowledge_propagation.KnowledgeMutationAuditSink"
    )
    assert is_public_core_contract(
        "core.ports.knowledge_propagation.KnowledgeMutationOutcome"
    )
    assert is_public_core_contract(
        "core.services.knowledge_propagation.KnowledgePropagationService"
    )
    assert is_public_core_contract(
        "core.services.resource_lineage.ResolvedResourceLineageService"
    )
    assert is_public_core_contract(
        "core.domain.knowledge_fingerprint."
        "resolve_knowledge_content_sha256"
    )
    assert not is_public_core_contract("core.services.main")
    assert not is_public_core_contract("core.models.db.Card")
    assert not is_public_core_contract("pulse_lite.app")


def test_logical_transfer_is_an_explicit_public_edition_contract() -> None:
    from core.kg import logical_transfer

    assert "core.kg.logical_transfer" in PUBLIC_CORE_CONTRACT_SURFACES
    assert is_public_core_contract(logical_transfer.__name__)
    assert not is_public_core_contract("core.kg.logical_transfer_private")


def test_classification_error_contract_exports_only_the_public_projection() -> None:
    from core.inbound import architecture_classification

    prefix = "core.inbound.architecture_classification"
    assert set(architecture_classification.__all__) == {
        "CLASSIFICATION_REQUEST_ERRORS", "ClassificationErrorProjection", "classification_error",
    }
    for name in architecture_classification.__all__:
        assert is_public_core_contract(f"{prefix}.{name}")
    assert not is_public_core_contract(prefix)
    assert not is_public_core_contract(f"{prefix}._ERRORS")
    assert not is_public_core_contract(f"{prefix}.ValidationError")


def test_blocking_graph_bridge_is_public_without_exporting_its_implementation_module() -> None:
    from core.kg.blocking_io import run_blocking_graph_io

    assert callable(run_blocking_graph_io)
    assert is_public_core_contract("core.kg.blocking_io.run_blocking_graph_io")
    assert not is_public_core_contract("core.kg.blocking_io")
