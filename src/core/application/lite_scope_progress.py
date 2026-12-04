"""Resolve progress against authored Spec scope and explicit result heads."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime

from core.domain.delivery_assessment import resolve_delivery_gate_policy
from core.domain.delivery_inventory import acceptance_criterion_obligations
from core.domain.enums import CardType
from core.domain.scope_progress import CriterionProgress, ProgressMetric, ScenarioProgress, ScopePending, ScopeProgress, project_scope_progress
from core.domain.task_validation_policy import resolve_task_validation_config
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
    observed_at: datetime | None = None
    reported_status: str | None = None
    reported_by: str | None = None
    reported_at: str | None = None
    summary: str | None = None
    verification_status: str | None = None
    verification_id: str | None = None
    verification_issue: str | None = None


@dataclass(frozen=True, slots=True)
class AuthoredProgressScope:
    card_ids: frozenset[str]
    criteria: Mapping[str, ProgressSubject]
    scenarios: Mapping[str, ProgressSubject]
    implementation_card_ids: frozenset[str] | None = None
    checkpoint_card_ids: frozenset[str] = frozenset()
    material_checkpoints: Mapping[str, tuple[datetime, str | None, str | None]] = field(default_factory=dict)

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

        projected = project_scope_progress(
            criteria=criteria, scenarios=scenarios, active_card_ids=self.card_ids, card_id=card_id,
            implementation_card_ids=self.implementation_card_ids,
        )
        items = []
        for item in projected.items:
            observed = observations.get((item.kind, item.id))
            if observed is None:
                items.append(item)
                continue
            items.append(replace(
                item, reported_status=observed.reported_status, reported_by=observed.reported_by,
                reported_at=observed.reported_at, summary=observed.summary,
                verification_status=observed.verification_status, verification_id=observed.verification_id,
                verification_issue=observed.verification_issue,
            ))
        verified = sum(item.verified for item in items)
        return replace(projected, items=tuple(items), verified=ProgressMetric(verified, projected.validation.total))


_STRUCTURAL_PENDING = frozenset({
    "criterion_unassigned", "criterion_ownership_ambiguous", "card_without_criteria",
})


@dataclass(frozen=True, slots=True)
class ScopeProgressRequirements:
    implementation_results_required: bool
    criterion_links_required: bool
    scenario_results_required: bool


@dataclass(frozen=True, slots=True)
class LiteCompletion:
    pending: tuple[ScopePending, ...]
    blockers: tuple[ScopePending, ...]
    requirements: ScopeProgressRequirements

    @property
    def enforced(self) -> bool:
        return (
            self.requirements.implementation_results_required
            or self.requirements.criterion_links_required
            or self.requirements.scenario_results_required
        )


def evaluate_completion(
    progress: ScopeProgress, scope: AuthoredProgressScope, *, spec, board, card=None,
) -> LiteCompletion:
    """Apply board completion policy to the current scope projection."""
    settings = getattr(board, "settings", None) or {}
    delivery = resolve_delivery_gate_policy(settings) == "blocking" and (
        card is not None or not getattr(spec, "skip_delivery_evidence", False)
    )
    structure = delivery or settings.get("missing_link_gate") == "blocking"
    test_card = card is not None and card.card_type == CardType.TEST
    task_validation = card is not None and not test_card and resolve_task_validation_config(spec, settings)["required"]
    test_links = test_card and (delivery or not settings.get("skip_test_coverage_global", False))
    validation = delivery or task_validation or test_links
    requirements = ScopeProgressRequirements(
        implementation_results_required=delivery,
        criterion_links_required=structure,
        scenario_results_required=validation,
    )

    pending = list(progress.pending)
    # With advisory delivery, a Test Card can report a current failure and
    # finish its execution. The failure remains pending in validation progress.
    execution_only = test_card and not delivery
    blockers = [
        item for item in pending
        if not (execution_only and item.kind == "scenario_failed") and (
            requirements.scenario_results_required if item.source_type == "scenario" else
            requirements.criterion_links_required if item.kind in _STRUCTURAL_PENDING else
            requirements.implementation_results_required
        )
    ]
    if delivery:
        for item in progress.items:
            if item.kind == "scenario" and item.status == "passed" and item.verification_status != "passed":
                blockers.append(ScopePending(
                    f"scenario:{item.id}:evidence", "scenario_evidence_required",
                    "scenario", item.id, "record_verification_evidence",
                    item.verification_issue,
                ))
        implementation_cards = scope.implementation_card_ids or frozenset()
        if card is not None:
            implementation_cards = implementation_cards.intersection({card.id})
        for identity in sorted(implementation_cards - scope.checkpoint_card_ids):
            blockers.append(ScopePending(
                f"card:{identity}:checkpoint", "card_checkpoint_required", "card", identity, "record_checkpoint",
            ))
    if card is None and delivery and not progress.implementation.total and not any(
        item.kind == "card_without_criteria" for item in blockers
    ):
        blockers.append(ScopePending(
            f"spec:{spec.id}:no_criteria", "spec_without_criteria", "spec", spec.id, "author_criterion",
        ))
    if (task_validation or test_links) and progress.validation.total == 0:
        blockers.append(ScopePending(
            f"card:{card.id}:no_scenarios", "card_without_scenarios", "card", card.id, "link_scenario",
        ))
    if test_links:
        for identity in sorted(set(card.test_scenario_ids or ()) - scope.scenarios.keys()):
            blockers.append(ScopePending(
                f"scenario:{identity}:missing", "scenario_link_missing", "scenario", identity, "link_scenario",
            ))
    return LiteCompletion(tuple(dict.fromkeys([*pending, *blockers])), tuple(blockers), requirements)


def resolve_authored_progress_scope(
    *, board_id: str, spec_id: str, criteria: Sequence[dict], scenarios: Sequence[dict],
    card_scenarios: Mapping[str, Sequence[str]],
    implementation_card_ids: frozenset[str] | None = None,
    inherited_criterion_owners: Mapping[str, frozenset[str]] | None = None,
) -> AuthoredProgressScope:
    """Resolve a single criterion owner and expose its planned scenarios to that Task."""
    card_ids = frozenset(card_scenarios)
    active_criteria = acceptance_criterion_obligations(list(criteria))
    criterion_rows = {row["id"]: row for row in criteria}
    if len(criterion_rows) != len(criteria):
        raise ValueError("progress_criterion_identity_ambiguous")
    criterion_subjects = {}
    for obligation in active_criteria:
        identity = obligation.binding.obligation_ref.removeprefix("ac:")
        authored = criterion_rows[identity].get("linked_task_ids") or ()
        links = card_ids.intersection(authored)
        if not authored and inherited_criterion_owners is not None:
            links = inherited_criterion_owners.get(identity, frozenset())
        criterion_subjects[identity] = ProgressSubject(links, obligation.binding.semantic_sha256)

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
        owners = links.union(scenario_cards.get(identity, ()))
        if inherited_criterion_owners is not None:
            for criterion_id in row.get("linked_criteria") or ():
                criterion = criterion_subjects.get(criterion_id)
                if criterion and len(criterion.card_ids) == 1:
                    owners |= criterion.card_ids
        scenario_subjects[identity] = ProgressSubject(owners, digest)

    return AuthoredProgressScope(card_ids, criterion_subjects, scenario_subjects, implementation_card_ids)
