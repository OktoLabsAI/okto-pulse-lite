"""Copy-tool response projection (spec R2, card R2.3, FR9 / api_c163fb7d).

Compacts the default response of ``okto_pulse_copy_architecture_to_card`` so the
frequently-called card-execution pre-flight stops echoing full Architecture
Design bodies (HTML/Excalidraw payloads, adapter payloads, diagram bodies). It
reuses the R5.1 envelope primitives + canonical R5 projection metadata and aligns
with the sibling copy tools (``copy_mockups_to_card`` / ``copy_knowledge_to_card``
already return ``{success, copied, total_on_card}``).

Profiles for the copy tools are a 2-value set — there is no ``detail`` middle
ground: either copy metadata (``summary``) or the full copied bodies
(``full``):

- ``summary`` (DEFAULT) — ``success`` + ``copied`` + ``design_ids`` +
  ``total_on_card`` + the canonical ``projection`` metadata. NO
  ``architecture_designs`` body.
- ``full`` — the prior payload exactly: ``{success, copied,
  architecture_designs:[full bodies]}`` (FR-2 back-compat, no envelope injected).
- unsupported profile (including ``detail``) → structured ``unsupported_projection``
  error with ``supported_profiles=[summary, full]``; never a silent
  fallback.

It is PURE response shaping — it never touches the copy persistence (that already
ran) or authorization; ``total_on_card`` is computed by the caller after the copy.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from core.mcp.payload_budget import (
    METRIC_COPY_ARCHITECTURE_BYTES,
    METRIC_COPY_ARCHITECTURE_USAGE,
)
from core.mcp.projection_envelope import (
    OUTCOME_ERROR,
    OUTCOME_OK,
    UNSUPPORTED_PROFILE_CODE,
    _stable_payload_bytes,
)

_LOG = logging.getLogger("okto_pulse.mcp.copy_projection")

TOOL_NAME = "okto_pulse_copy_architecture_to_card"

# The copy tools support a 2-value profile set (no ``detail``).
COPY_SUPPORTED_PROFILES: tuple[str, ...] = ("summary", "full")
COPY_DEFAULT_PROFILE = "summary"
_COPY_PASSTHROUGH = frozenset({"full"})


def resolve_copy_profile(profile: str | None) -> str | None:
    """Canonical copy profile, ``summary`` for empty input, or ``None`` if the
    requested profile is unsupported for the copy tools (``detail`` is unsupported
    here, unlike the context tools)."""
    if profile is None or profile == "":
        return COPY_DEFAULT_PROFILE
    value = str(profile)
    return value if value in COPY_SUPPORTED_PROFILES else None


def unsupported_copy_profile_error(profile: str | None) -> dict[str, Any]:
    """Structured error for an unsupported copy profile (no silent fallback)."""
    return {
        "outcome": OUTCOME_ERROR,
        "error": f"Unsupported projection profile: {profile!r}",
        "error_code": UNSUPPORTED_PROFILE_CODE,
        "supported_profiles": list(COPY_SUPPORTED_PROFILES),
    }


def _emit_copy_architecture_metric(
    *, profile: str, payload_bytes: int, copied: int
) -> dict[str, Any]:
    """Emit the SAFE copy-architecture diagnostics (R2.3, or_a51c51b4) under
    ``mcp_copy_architecture_response_total`` + ``mcp_copy_architecture_response_bytes``.
    Counts + identifiers only — never a body."""
    labels = {
        "tool_name": TOOL_NAME,
        "profile": profile,
        "payload_bytes": int(payload_bytes),
        "copied": int(copied),
    }
    _LOG.info(METRIC_COPY_ARCHITECTURE_USAGE, extra={"copy_architecture": labels})
    _LOG.info(METRIC_COPY_ARCHITECTURE_BYTES, extra={"copy_architecture": labels})
    return labels


def _set_final_payload_bytes(response: dict[str, Any], projection: dict[str, Any]) -> int:
    """Set ``projection['payload_bytes']`` to the byte size of the FINAL projected
    ``response`` — measured AFTER projection, including the envelope (card R2.3).

    The counter lives inside the payload it measures, so the size is the fixpoint of
    ``n -> len(serialize(response | payload_bytes=n))``. It converges in a couple of
    steps because only the decimal width of the counter changes between iterations.
    After this returns, ``projection['payload_bytes'] == _stable_payload_bytes(response)``.
    """
    size = 0
    for _ in range(8):
        projection["payload_bytes"] = size
        new_size = _stable_payload_bytes(response)
        if new_size == size:
            return size
        size = new_size
    projection["payload_bytes"] = size
    return size


def build_copy_architecture_response(
    designs: Sequence[Mapping[str, Any]],
    *,
    total_on_card: int | None,
    profile: str,
    full_lookup_ref: str,
) -> dict[str, Any]:
    """Shape copied designs for a validated profile and a transport-specific read target."""
    copied = len(designs)
    if profile in _COPY_PASSTHROUGH:
        return {
            "success": True,
            "copied": copied,
            "architecture_designs": list(designs),
        }

    if total_on_card is None:
        raise ValueError("summary projection requires total_on_card")
    projection: dict[str, Any] = {
        "profile": profile,
        "outcome": OUTCOME_OK,
        "payload_bytes": 0,
        "truncated": False,
        "omitted_count": 0,
        "deduped_count": copied,
        "follow_up": [{"rel": "read_full_architecture", "target_ref": full_lookup_ref}],
    }
    response = {
        "success": True,
        "copied": copied,
        "design_ids": [design.get("id") for design in designs if isinstance(design, Mapping)],
        "total_on_card": int(total_on_card),
        "projection": projection,
    }
    _set_final_payload_bytes(response, projection)
    return response


def project_copy_architecture_response(
    designs: Sequence[Mapping[str, Any]],
    *,
    total_on_card: int | None,
    profile: str | None,
) -> dict[str, Any]:
    """Build the native MCP response and emit the existing copy payload metrics."""
    resolved = resolve_copy_profile(profile)
    if resolved is None:
        return unsupported_copy_profile_error(profile)
    response = build_copy_architecture_response(
        designs, total_on_card=total_on_card, profile=resolved, full_lookup_ref=TOOL_NAME,
    )
    projection = response.get("projection")
    _emit_copy_architecture_metric(
        profile=resolved,
        payload_bytes=projection["payload_bytes"] if projection else _stable_payload_bytes(response),
        copied=response["copied"],
    )
    return response
