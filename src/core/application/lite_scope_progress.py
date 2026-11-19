"""Resolve progress against authored Spec scope and explicit result heads."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.domain.delivery_inventory import acceptance_criterion_obligations
from core.domain.scope_progress import CriterionProgress, ScenarioProgress, ScopeProgress, project_scope_progress
from core.services.test_scenario_lifecycle import compute_test_scenario_semantic_sha256


@dataclass(frozen=True, slots=True)
class ProgressSubject:
    card_ids: frozenset[str]
    digest: str | None


@dataclass(frozen=True, slots=True)
class ProgressObservation:
    card_id: str | None
    digest: str
    status: str


@dataclass(frozen=True, slots=True)
class AuthoredProgressScope:
    card_ids: frozenset[str]
    criteria: Mapping[str, ProgressSubject]
    scenarios: Mapping[str, ProgressSubject]
    implementation_card_ids: frozenset[str] | None = None

    def project(
        self, observations: Mapping[tuple[str, str], ProgressObservation], *, card_id: str | None = None,
    ) -> ScopeProgress:
        criteria = []
        for identity, item in self.criteria.items():
            observation = observations.get(("criterion", identity))
            current = (
                observation.status
                if observation and observation.digest == item.digest
                and item.card_ids == frozenset({observation.card_id})
                else None
            )
            criteria.append(CriterionProgress(identity, item.card_ids, current == "done", blocked=current == "blocked"))

        scenarios = []
        for identity, item in self.scenarios.items():
            observation = observations.get(("scenario", identity))
            scenarios.append(ScenarioProgress(
                identity, item.card_ids, observation.status if observation else "not_run",
                item.digest, observation.digest if observation else None,
            ))

        return project_scope_progress(
            criteria=criteria, scenarios=scenarios, active_card_ids=self.card_ids, card_id=card_id,
            implementation_card_ids=self.implementation_card_ids,
        )


def resolve_authored_progress_scope(
    *, board_id: str, spec_id: str, criteria: Sequence[dict], scenarios: Sequence[dict],
    card_scenarios: Mapping[str, Sequence[str]],
    implementation_card_ids: frozenset[str] | None = None,
) -> AuthoredProgressScope:
    """Use the authored criterion links and both native directions of scenario links."""
    card_ids = frozenset(card_scenarios)
    active_criteria = acceptance_criterion_obligations(list(criteria))
    criterion_rows = {row["id"]: row for row in criteria}
    if len(criterion_rows) != len(criteria):
        raise ValueError("progress_criterion_identity_ambiguous")
    criterion_subjects = {}
    for obligation in active_criteria:
        identity = obligation.binding.obligation_ref.removeprefix("ac:")
        links = criterion_rows[identity].get("linked_task_ids") or ()
        criterion_subjects[identity] = ProgressSubject(
            card_ids.intersection(links), obligation.binding.semantic_sha256,
        )

    scenario_cards = {}
    for card_id, scenario_ids in card_scenarios.items():
        for identity in scenario_ids:
            scenario_cards.setdefault(identity, set()).add(card_id)

    scenario_subjects = {}
    for row in scenarios:
        identity = row.get("id")
        if not isinstance(identity, str) or not identity or identity in scenario_subjects:
            raise ValueError("progress_scenario_identity_invalid")
        try:
            digest = compute_test_scenario_semantic_sha256(
                board_id=board_id, spec_id=spec_id, scenario=row, acceptance_criteria=tuple(criteria),
            )
        except (TypeError, ValueError):
            # An unresolved authored reference cannot authorize a fresh result.
            digest = None
        links = card_ids.intersection(row.get("linked_task_ids") or ())
        scenario_subjects[identity] = ProgressSubject(links.union(scenario_cards.get(identity, ())), digest)

    return AuthoredProgressScope(card_ids, criterion_subjects, scenario_subjects, implementation_card_ids)
