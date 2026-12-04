"""Read contract for Spec and Task requirements driven by Lite progress."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class LiteRequirementProgressItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    label: str
    criterion_ids: list[str]
    scenario_ids: list[str]
    implementation: Literal["pending", "partial", "reported", "blocked", "not_required"]
    verification: Literal["waiting", "pending", "verified", "blocked", "failed", "stale", "not_required"]
    next_step: str | None


class LiteRequirementProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[LiteRequirementProgressItem]
    truncated: bool = False
