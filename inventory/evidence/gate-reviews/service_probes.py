"""Observe the gate services with controlled provider and progress responses."""

import argparse
import asyncio
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
from sysconfig import get_path
from types import SimpleNamespace as Record
from unittest.mock import AsyncMock, Mock, patch


async def provider_cases(module):
    cases = {}
    for case in ("dead_letters", "canonical_debt", "ledger", "evaluate_artifact", "evaluate_completion"):
        reads = []

        def observe(name, value):
            reads.append(name)
            if name == case:
                raise RuntimeError(f"Probe failure reading {name}")
            return value

        async def dead_letters(*args, **kwargs):
            return observe("dead_letters", ())

        async def canonical_debt(*args, **kwargs):
            return observe("canonical_debt", ())

        provider = Record(list_dead_letter_signals=dead_letters, list_canonical_debt_signals=canonical_debt)
        store = Record(read_completion_snapshot=lambda *_: observe("ledger", (None, ())))
        service = module.CognitiveReadinessService(store)
        evaluate = service.evaluate_completion if case == "evaluate_completion" else service.evaluate_artifact
        with patch.object(module, "get_kg_operational_read_model_port", return_value=provider):
            try:
                verdict = await evaluate(None, board_id="probe-board", source_ref="spec:probe-spec")
            except module.CognitiveReadinessError as error:
                result = {"error": error.code, "status": error.http_status}
            else:
                result = {"ready": verdict.ready, "blocking": verdict.blocking, "tier": verdict.tier}
        cases[case] = {**result, "reads": reads}
    return cases


async def scope_cases(module):
    from core.domain.enums import CardType

    cases = {}
    for case in ("native_blocker", "no_store", "spec_progress_blocker", "spec_progress_pass", "card_progress_blocker"):
        board = Record(id="board")
        spec = Record(id="spec", board_id=board.id, edition=1, version=2, status=module.SpecStatus.IN_PROGRESS)
        card = Record(id="card", board_id=board.id, spec_id=spec.id, policy_version=3,
                      status=module.CardStatus.IN_PROGRESS, card_type=CardType.NORMAL)
        is_card = case == "card_progress_blocker"
        entity, subject = ("card", card) if is_card else ("spec", spec)
        access = Record(board_id=board.id, actor_id="actor", require=Mock(), spec_write_access=True,
                        completion_states={(entity, subject.status.value)})
        scope = Record(board_id=board.id, spec_id=spec.id, edition=spec.edition)
        batch = Record(facts=Record(scope=scope), access=access, spec_status=spec.status.value, spec_version=spec.version,
                       cards=[Record(id=card.id, status=card.status, card_type=card.card_type, version=card.policy_version)],
                       unavailable_reason_codes=())
        records = {"spec": spec, "board": board, "card": card}
        persistence = Record(get=AsyncMock(side_effect=lambda _, *, entity, record_id: records[entity]))
        specs = Record(validate_transition_source_context=Mock(), validate_completion_gates=AsyncMock())
        cards = Record(validate_completion_references=AsyncMock(), validate_completion_admission=AsyncMock(),
                       validate_dependency_admission=AsyncMock())
        if case == "native_blocker":
            specs.validate_completion_gates.side_effect = module.GovernedCompletionBlocked("cards_incomplete", "Probe")
        critical = module.CriticalContextDecision(
            board_id=board.id, actor_id=access.actor_id, entity_type=entity, entity_id=subject.id,
            critical_action=module.CriticalAction.CARD_CLOSEOUT if is_card else module.CriticalAction.SPEC_CLOSEOUT,
            surface="service", outcome="allow", reason="probe", context_profile="probe", context_fingerprint=None,
            context_resolved_at=None, latency_ms=0,
        )
        traceability = AsyncMock(return_value=None)
        services = Record(specs=specs, cards=cards)
        service = module.DeliveryReadinessLifecycleService(services, persistence=persistence, context=Record(),
                                                           traceability_evaluator=traceability,
                                                           critical_context_evaluator=AsyncMock(return_value=critical))
        store = None if case == "no_store" else Record()
        with patch.object(module, "completion_store", return_value=store) as store_provider, patch.object(
            module, "require_lite_completion", new_callable=AsyncMock
        ) as progress, patch.object(module, "transition_requires_policy_compliance", return_value=False):
            if case.endswith("progress_blocker"):
                progress.side_effect = module.GovernedCompletionBlocked("scope_progress_incomplete", "Probe")
            outcome = await service.evaluate(batch, card_id=card.id if is_card else None)
            if progress.await_count:
                progress.assert_awaited_once_with(store, spec=spec, board=board, card=card if is_card else None)
        cases[case] = {"status": outcome.check_status, "codes": list(outcome.blocking_codes),
                       "store_reads": store_provider.call_count, "progress_checks": progress.await_count,
                       "traceability_reads": traceability.await_count}
    return cases


PROBES = {
    "evidence": ("core.kg.cognitive_readiness", provider_cases),
    "projection": ("core.services.delivery_readiness_lifecycle", scope_cases),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", choices=PROBES)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    source = args.source_root.resolve(strict=True) if args.source_root else None
    if source:
        sys.path.insert(0, str(source / "src"))
    import_name, observe = PROBES[args.probe]
    module = import_module(import_name)
    path = Path(module.__file__).resolve(strict=True)
    if source is None and not path.is_relative_to(Path(get_path("purelib")).resolve()):
        raise ValueError(f"Expected an installed gate module: {path}")
    result = {"module": (path.relative_to(source) if source else path).as_posix(),
              "module_sha256": sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "cases": asyncio.run(observe(module))}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
