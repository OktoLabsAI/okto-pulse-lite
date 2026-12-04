from dataclasses import fields
from hashlib import file_digest
import json
from pathlib import Path
import sys

from core.application.board_policy import BoardGovernanceSettings
from core.services.board_governance import BoardGovernanceSettings as LegacySettings, BoardGovernanceService
from core.application.use_cases.operational_rest import EvaluateBugCognitiveClosureByBugIdCommand
from core.application.use_cases.policy_governance import AdoptGuidelineRevisionCommand
from core.application.use_cases.spec_dependencies import RemoveSpecDependencyCommand

wheel = Path(sys.argv[1])
root = Path(sys.prefix).resolve()
assert Path(sys.modules[BoardGovernanceSettings.__module__].__file__).resolve().is_relative_to(root)
assert BoardGovernanceSettings is LegacySettings
board_fields = [field.name for field in fields(LegacySettings)]
assert board_fields == ["allow_agent_self_answering", "require_full_context_for_critical_actions", "settings"]
resolved = BoardGovernanceService.from_settings({"allow_agent_self_answering": False, "require_full_context_for_critical_actions": False})
assert resolved.allow_agent_self_answering and not resolved.require_full_context_for_critical_actions
assert not resolved.settings["require_full_context_for_critical_actions"]
assert RemoveSpecDependencyCommand("source", "edge", "reason", 3, 2, "request").target_spec_id is None
assert EvaluateBugCognitiveClosureByBugIdCommand("bug", None, "close", None, None, None, None).expected_board_id is None
legacy = AdoptGuidelineRevisionCommand(
    board_id="board", guideline_id="guideline", impact_receipt_id="receipt",
    impact_digest="f" * 64, idempotency_key="request",
)
assert not legacy.preserve_metric_overrides
with wheel.open("rb") as stream:
    digest = file_digest(stream, "sha256").hexdigest()
result = {
    "wheel_sha256": digest,
    "legacy_board_import_retained": True,
    "board_fields": board_fields,
    "board_policy": {"repeat_authorship": True, "require_full_context": False},
    "native_command_defaults": {
        "target_spec_id": None, "expected_board_id": None, "preserve_metric_overrides": False,
    },
}
Path(sys.argv[2]).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print("Board governance import and three native command constructor defaults verified.")

