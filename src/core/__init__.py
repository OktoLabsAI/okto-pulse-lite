"""Okto Pulse Core — shared logic for all editions."""

# ruff: noqa: F401  # TYPE_CHECKING re-exports are intentional (lazy public API)

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

__version__ = "0.4.6"

# Public names are resolved LAZILY (PEP 562 module ``__getattr__``) so importing
# ``core`` — or any submodule, which runs this ``__init__`` first —
# does NOT eagerly pull ``infra.database`` / SQLAlchemy / auth / storage. The
# the first access imports the owning module on demand. This keeps the
# pure ports (e.g. ``core.ports.relational_schema_migrator``, R16-A) importable
# without dragging the relational/ORM stack. Boundary fix only — it does NOT
# touch edition-owned schema metadata or runtime wiring.
_LAZY_EXPORTS: dict[str, str] = {
    # authentication port and registration seam
    "AuthProvider": "core.ports.authentication",
    "AuthenticationError": "core.ports.authentication",
    "AuthenticationPort": "core.ports.authentication",
    "AuthorizationDenied": "core.ports.authentication",
    "Credential": "core.ports.authentication",
    "InvalidCredential": "core.ports.authentication",
    "MissingCredential": "core.ports.authentication",
    "Principal": "core.ports.authentication",
    "configure_auth": "core.infra.auth",
    "get_auth_provider": "core.infra.auth",
    "reset_auth_for_tests": "core.infra.auth",
    # infra.config
    "CoreSettings": "core.infra.config",
    "get_settings": "core.infra.config",
    "configure_settings": "core.infra.config",
    "register_package_version_provider": "core.infra.config",
    "resolve_package_version": "core.infra.config",
    "reset_package_version_provider_for_tests": "core.infra.config",
    # relational runtime port
    "get_db": "core.ports.relational_runtime",
    "get_db_session": "core.ports.relational_runtime",
    "init_db": "core.ports.relational_runtime",
    "close_db": "core.ports.relational_runtime",
    # domain.permissions
    "check_permission": "core.domain.permissions",
    "has_permission": "core.domain.permissions",
    # infra.storage
    "DEFAULT_STREAM_CHUNK_SIZE": "core.infra.storage",
    "StorageProvider": "core.infra.storage",
    "StorageObjectStat": "core.infra.storage",
    "configure_storage": "core.infra.storage",
    "get_storage_provider": "core.infra.storage",
    # relational schema lifecycle port
    "RelationalSchemaLifecycleOrchestrator": "core.ports.schema_lifecycle",
    "register_relational_schema_lifecycle_orchestrator": "core.ports.schema_lifecycle",
    "resolve_relational_schema_lifecycle_orchestrator": "core.ports.schema_lifecycle",
    "reset_relational_schema_lifecycle_orchestrator": "core.ports.schema_lifecycle",
}

__all__ = ["__version__", *_LAZY_EXPORTS]

if TYPE_CHECKING:  # static type-checkers / import resolvers see the real symbols
    from core.infra.auth import (
        configure_auth,
        get_auth_provider,
        reset_auth_for_tests,
    )
    from core.ports.authentication import (
        AuthProvider,
        AuthenticationError,
        AuthenticationPort,
        AuthorizationDenied,
        Credential,
        InvalidCredential,
        MissingCredential,
        Principal,
    )
    from core.infra.config import (
        CoreSettings,
        configure_settings,
        get_settings,
        register_package_version_provider,
        resolve_package_version,
        reset_package_version_provider_for_tests,
    )
    from core.ports.relational_runtime import (
        close_db,
        get_db,
        get_db_session,
        init_db,
    )
    from core.domain.permissions import (
        check_permission,
        has_permission,
    )
    from core.infra.storage import (
        DEFAULT_STREAM_CHUNK_SIZE,
        StorageProvider,
        StorageObjectStat,
        configure_storage,
        get_storage_provider,
    )
    from core.ports.schema_lifecycle import (
        RelationalSchemaLifecycleOrchestrator,
        register_relational_schema_lifecycle_orchestrator,
        reset_relational_schema_lifecycle_orchestrator,
        resolve_relational_schema_lifecycle_orchestrator,
    )


def __getattr__(name: str):
    module = _LAZY_EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module), name)
    globals()[name] = value  # cache: subsequent access skips __getattr__
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY_EXPORTS})
