"""Public, bounded errors raised by the Lite operation adapters."""


class LiteToolError(ValueError):
    def __init__(self, code: str, reason: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason
        self.retryable = retryable
