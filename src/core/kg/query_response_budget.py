"""Bounds and projections shared by public graph query transports."""
import json
from typing import Any

from core.kg.interfaces.graph_errors import GraphQueryResourceLimit


MAX_QUERY_PAYLOAD_BYTES = 4 * 1024 * 1024


def enforce_query_response_budget(payload: dict[str, Any]) -> dict[str, Any]:
    """Refuse oversized data without publishing incomplete aggregates.

    Count the UTF-8 JSON data envelope, including its query metadata. ASCII
    escaping and standard separators conservatively cover the MCP JSON form
    and compact REST form. Transport framing is separate. Streaming avoids
    allocating a second full serialized payload solely to check its size.
    ``observed`` is the count at refusal, not a claimed full-result size.
    """
    observed = 0
    for chunk in json.JSONEncoder(ensure_ascii=True, default=str).iterencode(payload):
        observed += len(chunk.encode('utf-8'))
        if observed > MAX_QUERY_PAYLOAD_BYTES:
            raise GraphQueryResourceLimit('Serialized query payload exceeds its resource limit.', details={
                'resource': 'serialized_payload_bytes', 'limit': MAX_QUERY_PAYLOAD_BYTES,
                'observed': observed,
            })
    return payload


# --- FR0: natural-query boundary -------------------------------------------
# Sentence-transformers (all-MiniLM-L6-v2) truncates at 256 word-pieces; far
# below that, a multi-thousand-char "query" is never a real search intent and
# only burns the embedding call. Reject before resolving the provider.
NATURAL_QUERY_MAX_CHARS = 2000

# --- FR3: numeric rounding -------------------------------------------------
NUMERIC_ROUND_DIGITS = 4


class KGNaturalQueryBoundaryGuard:
    """Reject an oversize natural-language query before any embedding call.

    Pure/deterministic: ``check`` returns ``None`` when the query is within
    bounds, or a structured rejection dict (``query_too_large``) when it is
    not. The MCP tool returns that dict directly so the embedding provider is
    never resolved — see scenario ts_27ecfd9d (the embedding spy records zero
    calls on rejection).
    """

    def __init__(self, max_chars: int = NATURAL_QUERY_MAX_CHARS) -> None:
        self.max_chars = max_chars

    def check(self, nl_query: str) -> dict | None:
        length = len(nl_query or "")
        if length <= self.max_chars:
            return None
        return {
            "error": "query_too_large",
            "detail": (
                f"natural query is {length} chars; max is {self.max_chars}. "
                "Shorten the query — embeddings are computed over a small "
                "window and oversize text only wastes the call."
            ),
            "rejection": {
                "reason": "query_too_large",
                "query_chars": length,
                "max_chars": self.max_chars,
                "embedding_invoked": False,
            },
        }


def round_kg_numbers(obj: Any, *, ndigits: int = NUMERIC_ROUND_DIGITS) -> Any:
    """Recursively round float values to ``ndigits`` for response JSON (FR3).

    Order-preserving by construction: this only rewrites scalar float values in
    place; it never reorders lists, so server-side ordering (already applied
    before serialization) is untouched. Ints and bools pass through unchanged;
    a bare embedding vector, if any survived sanitization, is left as-is (it is
    sanitized upstream, not rounded).
    """
    if isinstance(obj, float):
        return round(obj, ndigits)
    if isinstance(obj, dict):
        return {k: round_kg_numbers(v, ndigits=ndigits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [round_kg_numbers(v, ndigits=ndigits) for v in obj]
    if isinstance(obj, tuple):
        return [round_kg_numbers(v, ndigits=ndigits) for v in obj]
    return obj
