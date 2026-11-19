"""Deterministic projections of the active Spec or Card scope."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class CriterionProgress:
    id: str
    card_ids: frozenset[str]
    completed: bool
    active: bool = True
    blocked: bool = False


ScenarioState = Literal["passed", "failed", "blocked", "not_run", "stale"]


@dataclass(frozen=True, slots=True)
class ScenarioProgress:
    id: str
    card_ids: frozenset[str]
    status: ScenarioState
    current_revision: int | str | None
    validated_revision: int | str | None
    active: bool = True

    @property
    def effective_status(self) -> ScenarioState:
        if self.status in {"passed", "failed", "blocked"} and (
            self.current_revision is None or self.validated_revision != self.current_revision
        ):
            return "stale"
        return self.status


@dataclass(frozen=True, slots=True)
class ProgressMetric:
    completed: int
    total: int

    @property
    def percent(self) -> int | Literal["unknown"]:
        return 100 * self.completed // self.total if self.total else "unknown"


@dataclass(frozen=True, slots=True)
class ScopePending:
    id: str
    kind: str
    source_type: str
    source_id: str
    next_action: str


@dataclass(frozen=True, slots=True)
class ScopeProgress:
    implementation: ProgressMetric
    validation: ProgressMetric
    pending: tuple[ScopePending, ...]


def _unique_criteria(entries: Iterable[CriterionProgress]) -> tuple[CriterionProgress, ...]:
    by_id = {}
    for entry in entries:
        previous = by_id.setdefault(entry.id, entry)
        if previous != entry:
            raise ValueError(f"Inconsistent criterion progress: {entry.id}")
    return tuple(by_id[key] for key in sorted(by_id))


def _unique_scenarios(entries: Iterable[ScenarioProgress]) -> tuple[ScenarioProgress, ...]:
    by_id = {}
    for entry in entries:
        previous = by_id.get(entry.id)
        if previous is None:
            by_id[entry.id] = entry
            continue
        if (
            previous.status != entry.status or previous.active != entry.active
            or previous.current_revision != entry.current_revision
            or previous.validated_revision != entry.validated_revision
        ):
            raise ValueError(f"Inconsistent scenario progress: {entry.id}")
        by_id[entry.id] = ScenarioProgress(
            entry.id, previous.card_ids | entry.card_ids, entry.status,
            entry.current_revision, entry.validated_revision, entry.active,
        )
    return tuple(by_id[key] for key in sorted(by_id))


def project_scope_progress(
    *,
    criteria: Iterable[CriterionProgress],
    scenarios: Iterable[ScenarioProgress],
    active_card_ids: Iterable[str],
    card_id: str | None = None,
    implementation_card_ids: Iterable[str] | None = None,
) -> ScopeProgress:
    """Project explicit current results without changing the underlying scope."""
    active_cards = frozenset(active_card_ids)
    if card_id is not None and card_id not in active_cards:
        raise ValueError(f"Card is outside the active scope: {card_id}")
    selected_criteria = tuple(
        criterion for criterion in _unique_criteria(criteria)
        if criterion.active and (card_id is None or card_id in criterion.card_ids)
    )
    selected_scenarios = tuple(
        scenario for scenario in _unique_scenarios(scenarios)
        if scenario.active and (card_id is None or card_id in scenario.card_ids)
    )

    pending = []
    cards_with_criteria = set()
    completed = 0
    for criterion in selected_criteria:
        owners = active_cards & criterion.card_ids
        cards_with_criteria.update(owners)
        if not owners:
            pending.append(ScopePending(
                f"criterion:{criterion.id}:unassigned", "criterion_unassigned",
                "criterion", criterion.id, "link_criterion",
            ))
        elif len(owners) > 1:
            pending.append(ScopePending(
                f"criterion:{criterion.id}:ambiguous", "criterion_ownership_ambiguous",
                "criterion", criterion.id, "resolve_criterion_ownership",
            ))
        elif criterion.blocked:
            pending.append(ScopePending(
                f"criterion:{criterion.id}:blocked", "criterion_blocked",
                "criterion", criterion.id, "resolve_criterion_blocker",
            ))
        elif not criterion.completed:
            pending.append(ScopePending(
                f"criterion:{criterion.id}:pending", "criterion_pending",
                "criterion", criterion.id, "report_criterion_result",
            ))
        else:
            completed += 1
    selected_cards = active_cards if card_id is None else frozenset({card_id})
    if implementation_card_ids is not None:
        selected_cards = selected_cards.intersection(implementation_card_ids)
    for identifier in sorted(selected_cards - cards_with_criteria):
        pending.append(ScopePending(
            f"card:{identifier}:no_criteria", "card_without_criteria",
            "card", identifier, "link_criterion",
        ))
    passed = 0
    for scenario in selected_scenarios:
        status = scenario.effective_status
        if status == "passed":
            passed += 1
            continue
        pending.append(ScopePending(
            f"scenario:{scenario.id}:{status}", f"scenario_{status}",
            "scenario", scenario.id, "report_scenario_result",
        ))

    return ScopeProgress(
        implementation=ProgressMetric(completed, len(selected_criteria)),
        validation=ProgressMetric(passed, len(selected_scenarios)),
        pending=tuple(pending),
    )
