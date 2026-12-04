"""Local-first authentication adapter for the Community edition."""

from copy import deepcopy

from core.ports import (
    AuthenticationPort,
    Credential,
    Principal,
)
from core.domain.permissions import PERMISSION_REGISTRY, PermissionSet
from core.domain.realm import LOCAL_REALM_ID
from core.ports.permission_policy import registered_permission_flags


LOCAL_OPERATOR_ID = "local-user"
LOCAL_USER = {
    "sub": LOCAL_OPERATOR_ID,
    "email": "local@okto-pulse.dev",
    "name": "Local User",
    "roles": ["admin"],
    # Community is a single-user local edition. Its server-owned principal is
    # the canonical Full Control preset, including forward-propagated SK-B
    # leaves; transports must not invent or maintain a parallel capability list.
    "permissions": deepcopy(PERMISSION_REGISTRY),
}


def is_local_operator(subject: str, realm_id: str | None) -> bool:
    """Identify the local operator issued by the edition's authentication provider."""
    return subject == LOCAL_OPERATOR_ID and realm_id == LOCAL_REALM_ID


def local_operator_permissions() -> PermissionSet:
    """Resolve the operator's capabilities after the caller verifies its scope."""
    return PermissionSet(registered_permission_flags())


class LocalAuthProvider(AuthenticationPort):
    """Always resolves the Community single-user principal.

    The local-first policy intentionally accepts an absent credential; HTTP and
    MCP extraction are handled by their own inbound adapters.
    """

    async def authenticate(self, credential: Credential | None) -> Principal:
        del credential
        return Principal(
            subject=LOCAL_OPERATOR_ID,
            realm_id=LOCAL_REALM_ID,
            actor_kind="human",
            # A principal may be enriched by an inbound adapter.  Never expose
            # the process-global Full Control template by reference.
            claims=deepcopy(LOCAL_USER),
        )
