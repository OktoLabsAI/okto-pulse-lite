"""Public MCP composition facade."""

from __future__ import annotations

from typing import Any

from core.application.use_cases.base import ActorContext
from core.mcp.server import (
    build_mcp_asgi_app,
    freeze_instruction_providers,
    has_instruction_provider,
    mcp,
    mount_mcp,
    register_instruction_provider,
    register_mcp_authenticator,
    register_scheduler_control_for_mcp,
)
from core.ports.authentication import Principal
from core.ports.mcp_auth import principal_from_auth_session


async def get_authenticated_agent_for_mcp() -> Any:
    """Return the current MCP-authenticated agent through a public hook."""
    from core.mcp.server import _get_authenticated_agent

    return await _get_authenticated_agent()


async def get_authenticated_principal_for_mcp() -> Principal | None:
    """Resolve the request credential to an identity before applying edition policy."""
    from core.mcp.server import _authenticate_mcp_session, active_api_key_credential

    session = await _authenticate_mcp_session(active_api_key_credential())
    return principal_from_auth_session(session)


async def resolve_board_actor_for_mcp(board_id: str) -> ActorContext | None:
    """Resolve the current request's authenticated board actor."""
    from core.inbound.mcp_adapter import MCPAdapterContract
    from core.mcp.server import _get_agent_ctx

    context = await _get_agent_ctx(board_id)
    if context is None:
        return None
    return MCPAdapterContract.actor(context, board_id=board_id)


async def resolve_global_actor_for_mcp() -> ActorContext | None:
    """Resolve request identity and global flags, without a board grant."""
    from core.inbound.mcp_adapter import MCPAdapterContract
    from core.mcp.server import _get_global_agent_ctx

    context = await _get_global_agent_ctx()
    return None if context is None else MCPAdapterContract.actor(context)


def effective_resource_catalog() -> Any:
    """Return the effective MCP resource catalog through the public facade."""
    from core.mcp.server import effective_resource_catalog as _catalog

    return _catalog()


def effective_resource_manifest() -> Any:
    """Return the canonical manifest of the frozen resource projection."""

    from core.mcp.server import effective_resource_manifest as _manifest

    return _manifest()


def resource_catalog_is_frozen() -> bool:
    """Return whether resource composition has published its frozen snapshot."""

    from core.mcp.server import resource_catalog_is_frozen as _is_frozen

    return _is_frozen()


def register_resource_catalog(catalog: Any) -> None:
    """Register an edition MCP resource catalog through the public facade."""
    from core.mcp.server import register_resource_catalog as _register

    _register(catalog)


def freeze_resource_catalog() -> None:
    """Freeze the effective MCP resource catalog through the public facade."""
    from core.mcp.server import freeze_resource_catalog as _freeze

    _freeze()


def invalidate_agent_cache(agent_id: str) -> None:
    """Invalidate one agent through the public MCP composition facade."""

    from core.mcp.server import invalidate_agent_cache as _invalidate

    _invalidate(agent_id)


__all__ = [
    "build_mcp_asgi_app",
    "effective_resource_catalog",
    "effective_resource_manifest",
    "freeze_resource_catalog",
    "freeze_instruction_providers",
    "get_authenticated_agent_for_mcp",
    "get_authenticated_principal_for_mcp",
    "has_instruction_provider",
    "invalidate_agent_cache",
    "mcp",
    "mount_mcp",
    "register_instruction_provider",
    "register_mcp_authenticator",
    "register_scheduler_control_for_mcp",
    "register_resource_catalog",
    "resource_catalog_is_frozen",
    "resolve_board_actor_for_mcp",
    "resolve_global_actor_for_mcp",
]
