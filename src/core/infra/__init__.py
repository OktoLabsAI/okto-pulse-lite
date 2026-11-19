"""Core infrastructure compatibility facade with lazy public exports.

Importing a pure policy helper must not initialize the relational runtime just
because it lives next to infrastructure modules.  Concrete modules remain
available through the historical ``core.infra`` names on first use.
"""

from __future__ import annotations

import importlib


_LAZY_EXPORTS: dict[str, str] = {
    "AuthProvider": "core.infra.auth",
    "AuthenticationPort": "core.infra.auth",
    "configure_auth": "core.infra.auth",
    "get_auth_provider": "core.infra.auth",
    "reset_auth_for_tests": "core.infra.auth",
    "CoreSettings": "core.infra.config",
    "configure_settings": "core.infra.config",
    "get_settings": "core.infra.config",
    "close_db": "core.infra.database",
    "configure_database_runtime": "core.infra.database",
    "create_database": "core.infra.database",
    "get_db": "core.infra.database",
    "get_db_session": "core.infra.database",
    "get_engine": "core.infra.database",
    "get_session_factory": "core.infra.database",
    "init_db": "core.infra.database",
    "is_database_runtime_configured": "core.infra.database",
    "reset_database_runtime_for_tests": "core.infra.database",
    "StorageProvider": "core.infra.storage",
    "configure_storage": "core.infra.storage",
    "get_storage_provider": "core.infra.storage",
}

__all__ = [*_LAZY_EXPORTS]


def __getattr__(name: str):
    """Resolve a historical infrastructure export only when it is requested."""

    module = _LAZY_EXPORTS.get(name)
    if module is not None:
        value = getattr(importlib.import_module(module), name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY_EXPORTS})
