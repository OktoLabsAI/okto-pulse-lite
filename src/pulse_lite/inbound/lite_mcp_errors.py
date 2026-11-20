"""Public, bounded errors raised by the Lite operation adapters."""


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
