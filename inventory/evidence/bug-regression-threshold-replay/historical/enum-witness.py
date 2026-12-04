import json
from pathlib import Path

from okto_pulse.core.domain import card_transition, enums


def checks(severity):
    common = {
        "card_id": "synthetic-bug", "old_status": enums.CardStatus.NOT_STARTED,
        "new_status": enums.CardStatus.IN_PROGRESS, "card_type": enums.CardType.BUG,
        "bug_test_gate_min_severity": severity.value,
    }
    return {
        "value": severity.value, "stringified": str(severity),
        "value_applies": card_transition.bug_regression_gate_applies(
            card_transition.CardTransitionFacts(**common, severity=severity.value)),
        "stringified_applies": card_transition.bug_regression_gate_applies(
            card_transition.CardTransitionFacts(**common, severity=str(severity))),
        "native_enum_applies": card_transition.bug_regression_gate_applies(
            card_transition.CardTransitionFacts(**common, severity=severity)),
    }


rows = {severity.value: checks(severity) for severity in enums.BugSeverity}
Path("enum-witness.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(rows)
