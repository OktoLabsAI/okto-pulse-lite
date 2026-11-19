"""R06 tombstone for the former embedded MCP AuthContext bridge.

R06 moved the concrete MCP auth context implementation to
``pulse_lite.adapters.mcp_auth``. Core keeps only the pure contracts:
``core.kg.interfaces.auth_context.AuthContext`` and
``core.ports.mcp_auth``. This module remains as an import-light marker
so static audits can prove the old embedded runtime bridge no longer carries any
relational ACL fallback.
"""

from __future__ import annotations

from core.kg.interfaces.auth_context import AuthContext
from core.ports.mcp_auth import AuthSession

__all__ = ["AuthContext", "AuthSession"]
