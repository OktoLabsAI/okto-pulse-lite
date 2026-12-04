"""Syntax validation for authored Mermaid diagram sources."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from time import monotonic

from py_mini_racer import JSEvalException, JSFunction, JSPromise, MiniRacer


MERMAID_FORMAT = "mermaid"
MERMAID_MAX_SOURCE_LENGTH = 50_000
_MAX_MEMORY_BYTES = 128 * 1024 * 1024
_PARSER_TIMEOUT_SECONDS = 5


def require_mermaid_text(payload: object) -> str:
    if not isinstance(payload, str) or not payload.strip():
        raise ValueError("Provide Mermaid source as non-empty text.")
    if len(payload) > MERMAID_MAX_SOURCE_LENGTH:
        raise ValueError(f"Mermaid source exceeds {MERMAID_MAX_SOURCE_LENGTH:,} characters.")
    return payload


@lru_cache(maxsize=1)
def _parser_bundle() -> str:
    return files("core.services").joinpath("mermaid_parser.js").read_text(encoding="utf-8")


def mermaid_syntax_issues(sources: list[tuple[str, str]]) -> list[str]:
    """Run Mermaid's grammar in a bounded JavaScript isolate without rendering."""
    if not sources:
        return []

    issues: list[str] = []
    try:
        with MiniRacer() as runtime:
            runtime.set_hard_memory_limit(_MAX_MEMORY_BYTES)
            runtime.eval(_parser_bundle(), timeout_sec=_PARSER_TIMEOUT_SECONDS)
            parse = runtime.eval("validatePulseMermaid")
            if not isinstance(parse, JSFunction):
                raise RuntimeError("Packaged Mermaid parser entry point is missing")
            deadline = monotonic() + _PARSER_TIMEOUT_SECONDS
            for path, source in sources:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError
                result = parse(source, timeout_sec=remaining)
                if not isinstance(result, JSPromise):
                    raise RuntimeError("Packaged Mermaid parser did not return a promise")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError
                error = result.get(timeout=remaining)
                if isinstance(error, str):
                    issues.append(f"{path}: {error}")
                elif error is not None:
                    raise RuntimeError("Packaged Mermaid parser returned an unexpected result")
    except (JSEvalException, TimeoutError):
        issues.append("Mermaid syntax validation exceeded its execution limits.")
    return issues
