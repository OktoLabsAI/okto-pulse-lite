"""Shared normalization and effective governance for authored board settings."""

from dataclasses import dataclass
from typing import Any

from core.models.schemas import BoardSettings


_INSTALLATION_DEFAULTS = {
    "max_scenarios_per_card": 2,
    "reviewer_separation_mode": "off",
    "lint_languages": ["pt-BR", "en-US"],
    "impact_evidence_mode": "require",
    "min_confidence": 90,
    "min_completeness": 90,
    "max_drift": 7,
    "min_spec_confidence": 90,
    "min_spec_clarity": 85,
    "min_spec_assertiveness": 90,
    "min_spec_decidability": 90,
    "min_spec_planning_completeness": 95,
    "max_spec_ambiguity": 7,
    "require_ideation_ambiguity_gate": True,
    "max_ideation_ambiguity": 2,
    "require_refinement_ambiguity_gate": True,
    "max_refinement_ambiguity": 2,
}


def new_board_settings(overrides: dict[str, Any] | BoardSettings | None = None) -> dict[str, Any]:
    """Resolve the built-in configuration for a new board without a template."""
    if not isinstance(overrides, BoardSettings):
        overrides = BoardSettings.model_validate(overrides or {})
    explicit = overrides.model_dump(mode="json", exclude_unset=True)
    return normalize_board_settings({**_INSTALLATION_DEFAULTS, **explicit})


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
