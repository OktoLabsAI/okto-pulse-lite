from __future__ import annotations

import ast
import importlib
import inspect
from pathlib import Path
from typing import Any

from repository_checkout_testing import community_repo_for, core_source_for


CORE_ROOT = Path(__file__).resolve().parents[1]
COMMUNITY_ROOT = community_repo_for(CORE_ROOT)

PUBLIC_FACADE_SYMBOLS: dict[str, tuple[str, ...]] = {
    "core.services.application_agents": (
        "authenticate_agent_by_api_key",
        "credential_marker",
        "hash_api_key",
        "list_accessible_board_ids_for_agent",
    ),
    "core.mcp": (
        "build_mcp_asgi_app",
        "effective_resource_catalog",
        "freeze_resource_catalog",
        "get_authenticated_agent_for_mcp",
        "mount_mcp",
        "register_resource_catalog",
        "register_mcp_authenticator",
        "register_scheduler_control_for_mcp",
    ),
    "core.ports.runtime_workers": (
        "RuntimeWorkerRegistry",
        "RuntimeWorkerSpec",
    ),
    "core.ports.relational_runtime": (
        "close_db",
        "configure_database_runtime",
        "get_engine",
        "get_session_factory",
        "init_db",
        "is_database_runtime_configured",
        "resolve_sqlite_database_path",
    ),
    "core.ports.telemetry": (
        "TelemetryEventStore",
        "TelemetryPort",
        "TelemetrySink",
        "TelemetryStateStore",
    ),
    "core.services.application_kg": (
        "configure_provider_registry",
        "create_consolidation_processor",
        "create_deterministic_worker",
        "create_provider_registry",
        "drain_kg_health_probes",
        "get_current_provider_registry",
        "signal_consolidation_worker",
    ),
}

FORBIDDEN_SIGNATURE_TERMS = (
    "AsyncSession",
    "SQLAlchemy",
    "sqlalchemy",
    "core.infra.database",
    "core.models.db",
)


def _annotation_text(annotation: Any) -> str:
    if annotation is inspect.Signature.empty:
        return ""
    return str(annotation)


def test_ts_72c34282_public_facade_symbols_are_importable() -> None:
    for module_name, symbols in PUBLIC_FACADE_SYMBOLS.items():
        module = importlib.import_module(module_name)
        for symbol in symbols:
            assert hasattr(module, symbol), f"{module_name}.{symbol} is missing"


def test_af41_provider_seams_stay_public_while_legacy_runner_stays_private() -> None:
    import core as core
    import core.mcp as core_mcp
    import core.ports as core_ports

    public_provider_seams = {
        core_mcp: (
            "build_mcp_asgi_app",
            "mount_mcp",
            "register_instruction_provider",
            "register_resource_catalog",
            "freeze_resource_catalog",
        ),
        core: ("register_package_version_provider",),
        core_ports: ("McpAuthenticator", "McpTraceSink"),
    }

    for module, symbols in public_provider_seams.items():
        for symbol in symbols:
            assert hasattr(module, symbol), f"{module.__name__}.{symbol} is missing"

    assert "run_mcp_server" not in core_mcp.__all__
    assert not hasattr(core_mcp, "run_mcp_server")


def test_ts_72c34282_public_facade_signatures_do_not_expose_orm_internals() -> None:
    for module_name, symbols in PUBLIC_FACADE_SYMBOLS.items():
        module = importlib.import_module(module_name)
        for symbol in symbols:
            obj = getattr(module, symbol)
            try:
                signature = inspect.signature(obj)
            except (TypeError, ValueError):
                continue
            signature_text = " ".join(
                [
                    _annotation_text(signature.return_annotation),
                    *(
                        _annotation_text(param.annotation)
                        for param in signature.parameters.values()
                    ),
                ]
            )
            for forbidden in FORBIDDEN_SIGNATURE_TERMS:
                assert forbidden not in signature_text, (
                    f"{module_name}.{symbol} leaks {forbidden} in {signature}"
                )


def test_ts_72c34282_public_service_facades_import_internals_lazily_only() -> None:
    source = core_source_for(CORE_ROOT)
    for rel_path in (
        "services/application_kg.py",
        "services/application_agents.py",
        "mcp/__init__.py",
    ):
        tree = ast.parse((source / rel_path).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert module not in {
                    "core.infra.database",
                    "core.models.db",
                    "core.kg.interfaces.registry",
                    "core.kg.governance",
                }, f"{rel_path} imports {module} at module load"


def test_ts_a87cad8b_docs_do_not_bless_private_modules_as_public_api() -> None:
    docs = {
        "core README": CORE_ROOT / "README.md",
        "core CLAUDE": CORE_ROOT / "CLAUDE.md",
        "community README": COMMUNITY_ROOT / "README.md",
        "community CLAUDE": COMMUNITY_ROOT / "CLAUDE.md",
    }
    private_terms = (
        "from core.infra.database import",
        "from core.models.db import",
        "from core.kg.interfaces.registry import",
        "from core.mcp.server import",
    )

    offenders: list[str] = []
    for label, path in docs.items():
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for term in private_terms:
            if term in text:
                offenders.append(f"{label}: {term}")

    assert offenders == []


def test_ts_a87cad8b_docs_name_the_enforced_af21_boundary() -> None:
    core_architecture = (
        CORE_ROOT / "docs" / "ARCHITECTURE-OVERVIEW.md"
    ).read_text(encoding="utf-8")
    community_architecture = (
        COMMUNITY_ROOT / "docs" / "ARCHITECTURE.md"
    ).read_text(encoding="utf-8")

    assert "core.services.application_kg" in core_architecture
    assert "core.services.application_agents" in core_architecture
    assert "core.mcp.build_mcp_asgi_app" in core_architecture
    assert "core.ports.runtime_workers" in core_architecture
    assert "Community Core Reach-In Ledger" in community_architecture
    assert "audit_community_core_import_boundary" in community_architecture
