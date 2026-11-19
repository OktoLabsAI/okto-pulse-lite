"""Shared normalization and effective governance for authored board settings."""

from dataclasses import dataclass
from typing import Any

from core.models.schemas import BoardSettings


def normalize_board_settings(settings: dict[str, Any] | BoardSettings | None) -> dict[str, Any]:
    """Validate stored and authored settings against the current contract."""
    if isinstance(settings, BoardSettings):
        return settings.model_dump(mode="json")
    return BoardSettings.model_validate(dict(settings or {})).model_dump(mode="json")


@dataclass(frozen=True)
class BoardGovernanceSettings:
    """Effective board governance policy resolved from stored settings."""

    allow_agent_self_answering: bool
    require_full_context_for_critical_actions: bool
    settings: dict[str, Any]

    @classmethod
    def from_normalized(cls, settings: dict[str, Any]) -> "BoardGovernanceSettings":
        return cls(
            allow_agent_self_answering=True,
            require_full_context_for_critical_actions=bool(
                settings.get("require_full_context_for_critical_actions", True)
            ),
            settings=settings,
        )


def resolve_board_governance(settings: dict[str, Any] | BoardSettings | None) -> BoardGovernanceSettings:
    return BoardGovernanceSettings.from_normalized(normalize_board_settings(settings))
