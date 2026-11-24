"""Public, bounded errors raised by the Lite operation adapters."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.services.critical_context_guard import FullContextGuardError
    from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork


class LiteToolError(ValueError):
    def __init__(
        self,
        code: str,
        reason: str,
        message: str,
        *,
        retryable: bool = False,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason
        self.retryable = retryable
        self.details = details or {}


async def full_context_denial(
    uow: CommunityUnitOfWork,
    exc: FullContextGuardError,
    *,
    message: str = "The native full-context check blocked this action.",
) -> LiteToolError:
    if exc.audit_record is not None:
        await uow.preserve_critical_context_denial(exc.audit_record)
    return LiteToolError(
        "POLICY_BLOCKED", exc.reason, message,
        details={"decision": exc.decision.audit_details()},
    )
