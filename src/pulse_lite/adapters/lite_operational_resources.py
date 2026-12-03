"""Versioned, lazy MCP documentation and the matching fallback payload."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import cache, partial
from hashlib import sha256
from importlib.resources import files
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastmcp import FastMCP


MIME_TYPE = "text/markdown"
URI_PREFIX = "pulse-lite://guides/"
RESOURCE_NAMES = (
    "bootstrap", "discovery", "specification", "execution", "progress",
    "project-resources", "knowledge", "recovery",
)


@dataclass(frozen=True, slots=True)
class OperationalResource:
    name: str
    uri: str
    version: int
    sha256: str
    content_bytes: int
    token_budget: int


def _files():
    return files("pulse_lite").joinpath("resources", "lite")


@cache
def operational_resources() -> tuple[OperationalResource, ...]:
    """List metadata without opening any guide body."""
    manifest = json.loads(_files().joinpath("manifest.json").read_text(encoding="utf-8"))
    entries = tuple(OperationalResource(**row) for row in manifest["resources"])
    if tuple(item.name for item in entries) != RESOURCE_NAMES:
        raise ValueError("Incomplete Pulse Lite operational resource manifest")
    for item in entries:
        if (
            item.uri != URI_PREFIX + item.name or item.version < 1
            or not 0 < item.content_bytes <= item.token_budget
        ):
            raise ValueError(f"Invalid Pulse Lite resource metadata: {item.name}")
    return entries


def read_operational_resource(uri: str) -> dict:
    """Return the same immutable body for resources/read and pulse_read."""
    resource = next((item for item in operational_resources() if item.uri == uri), None)
    if resource is None:
        raise KeyError(uri)
    content = _files().joinpath(resource.name + ".md").read_text(encoding="utf-8")
    payload = content.encode("utf-8")
    if len(payload) != resource.content_bytes or sha256(payload).hexdigest() != resource.sha256:
        raise ValueError(f"Pulse Lite resource differs from its manifest: {resource.name}")
    return {**asdict(resource), "mime_type": MIME_TYPE, "content": content}


def _read_guide_body(uri: str) -> str:
    return read_operational_resource(uri)["content"]


def register_operational_resources(host: FastMCP) -> None:
    """Expose only manifest metadata until the client reads a specific guide."""
    for guide in operational_resources():
        host.resource(
            guide.uri,
            name=guide.name,
            title=guide.name.replace("-", " ").title(),
            mime_type=MIME_TYPE,
            description=(
                "Create optional HTML mockups, Mermaid architecture diagrams and Markdown KB entries "
                "on an Ideation, Refinement or Spec."
                if guide.name == "project-resources" else None
            ),
            meta={"pulseLite": asdict(guide)},
        )(partial(_read_guide_body, guide.uri))
