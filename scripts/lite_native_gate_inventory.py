"""Bind the tagged normalized gate names to their policy, UI and tests."""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
import json
import re

from lite_operational_gate_inventory import CORE, SourceDeclarations


EVIDENCE = "inventory/r5-native-gate-bindings-verification.json"
CONTRACTS = "services/gate_contracts.py"
MAIN = "services/main.py"
TRANSITIONS = "application/use_cases/allowed_transitions.py"
COMPONENTS = "frontend/src/components"
BOARD_FORM = ("board/BoardSettingsForm.tsx", "BoardSettingsForm")
SPEC_MODAL = ("specs/SpecModal.tsx", "SpecModal")
CARD_MODAL = ("kanban/CardModal.tsx", "CardModal")
VALIDATION_ERRORS = ("specs/ValidationErrorDisplay.tsx", "ValidationErrorDisplay")


@dataclass(frozen=True)
class GateBinding:
    entity: str
    stage: str
    condition: str
    scope: str
    configuration: str
    lite_action: str
    services: tuple[tuple[str, str], ...]
    ui: tuple[tuple[str, str], ...]
    tests: tuple[tuple[str, str], ...]
    board_fields: tuple[str, ...] = ()


BINDINGS = {
    "spec_validation": GateBinding(
        entity="Spec",
        stage="Approved to Validated in the tagged workflow",
        condition="When enabled, require native validation of the current Spec. A direct move does not supply the validation result.",
        scope="Board policy and current Spec",
        configuration="Board enables validation and sets minimum confidence, clarity, assertiveness and decidability and maximum ambiguity.",
        lite_action="pulse_transition validate and the retained REST validation submission",
        services=(
            (MAIN, "SpecService._resolve_spec_validation_config"),
            (MAIN, "SpecService.submit_spec_validation"),
            (CONTRACTS, "spec_validation_gate_error"),
        ),
        ui=(BOARD_FORM, ("specs/SubmitSpecValidationModal.tsx", "SubmitSpecValidationModal")),
        tests=(("test_r4_imp1_gate_contracts.py", "test_move_spec_validated_raises_gatecontracterror_at_service"),),
        board_fields=("require_spec_validation", "min_spec_confidence", "min_spec_clarity",
                      "min_spec_assertiveness", "min_spec_decidability", "max_spec_ambiguity"),
    ),
    "spec_checklist": GateBinding(
        entity="Spec",
        stage="Technical validation and its transition preview",
        condition="Blocking mode requires a current passing checklist. Missing binding is reported explicitly.",
        scope="Versioned Board binding and current Spec snapshot",
        configuration="The default Board template selects Advisory. The effective binding selects Off, Advisory or Blocking with a template revision.",
        lite_action="Checklist binding and execution through retained REST and UI. pulse_transition validate uses the native decision.",
        services=(
            (MAIN, "SpecService._enforce_spec_checklist_gate"),
            ("services/checklist.py", "ChecklistService.evaluate_spec_gate"),
            (CONTRACTS, "spec_checklist_snapshot_missing_error"),
        ),
        ui=(("board/ChecklistBindingSettings.tsx", "ChecklistBindingSettings"),
            ("specs/SpecChecklistPanel.tsx", "SpecChecklistPanel")),
        tests=(("test_checklist.py", "test_gate_modes_are_explicit_and_native_failure_blocks"),
               ("test_checklist.py", "test_allowed_transition_preview_uses_the_same_blocking_predicate")),
    ),
    "spec_qualitative_evaluation": GateBinding(
        entity="Spec",
        stage="Starting execution from Validated in the tagged workflow",
        condition="When required, use approvals from the current edition, refuse a current rejection, and compare the average approval score with the effective threshold.",
        scope="Stored legacy Board policy and current Spec edition",
        configuration="A Spec can explicitly skip qualitative validation or override the Board threshold. The persisted auto_validate flag makes it optional. These legacy Board controls are read from storage.",
        lite_action="pulse_transition evaluate and start, with read-only decisions from pulse_read and pulse_next",
        services=(
            (MAIN, "SpecService.spec_decomposition_verdict"),
            (MAIN, "SpecService._enforce_spec_evaluation_gate"),
            (TRANSITIONS, "ListAllowedTransitionsUseCase._spec_blocked_reason"),
        ),
        ui=(SPEC_MODAL, VALIDATION_ERRORS),
        tests=(("test_spec_evaluation_currentness.py", "test_decomposition_uses_only_current_approvals_and_preserves_native_average"),
               ("test_spec_evaluation_currentness.py", "test_current_rejection_is_not_superseded_by_later_approval")),
    ),
    "test_card_completion": GateBinding(
        entity="Test Card",
        stage="Moving to Done",
        condition="Require resolved linked scenarios with terminal results and the evidence required for each result. Failed results remain failed after completion.",
        scope="Test Card links and current parent Spec scenarios",
        configuration="Intrinsic completion predicate. The Board scenario evidence write override has its own gate contract.",
        lite_action="pulse_transition complete and its pulse_next diagnostics",
        services=(
            (MAIN, "CardService.move_card"),
            (CONTRACTS, "operational_flow_for_test_card"),
            (CONTRACTS, "incomplete_test_card_completion_error"),
        ),
        ui=(CARD_MODAL, ("specs/SpecModal.tsx", "TestScenariosTab")),
        tests=(("test_r4_imp1_gate_contracts.py", "test_move_card_done_test_card_with_draft_scenario_blocks_with_contract"),),
    ),
    "resource_gate": GateBinding(
        entity="Ideation, Refinement, Spec and Card",
        stage="Applicable completion and Spec validation",
        condition="Resolve effective direct and inherited resources and explicit not-applicable facts. Require configured architecture readiness and coverage of eligible Spec resources by active Tasks.",
        scope="Board policy and the subject's effective resource scope",
        configuration="Apply the Board resource coverage and auto-derivation controls and scope-specific not-applicable records.",
        lite_action="Native resource tools and views through REST and UI, with pulse_next diagnostics and the original completion checks",
        services=(
            ("services/resource_gate.py", "ResourceGateService.validate_or_raise_entity_completion"),
            ("services/resource_gate.py", "ResourceGateService.validate_or_raise_spec_architecture_validation_resource"),
            ("services/resource_gate.py", "ResourceGateService.validate_or_raise_spec_resource_task_coverage"),
        ),
        ui=(BOARD_FORM, ("resources/ResourceGateDisclosure.tsx", "ResourceGateDisclosure")),
        tests=(("test_resource_gate_service.py", "test_resource_gate_blocks_done_transition_until_resources_provided_or_na"),
               ("test_resource_gate_service.py", "test_resource_gate_validates_spec_resources_are_covered_by_non_cancelled_tasks")),
        board_fields=("require_spec_resource_task_coverage", "auto_derive_spec_resources_enabled",
                      "auto_derive_spec_resource_types"),
    ),
    "cognitive_readiness": GateBinding(
        entity="Ideation, Refinement, Spec and Card",
        stage="Evaluating completion",
        condition="For covered sources, only an active blocking policy can block completion on readiness tiers or unavailable authoritative facts.",
        scope="Global rollout flag, stored Board policy and current source references",
        configuration="Blocking requires both the global flag and the Board Blocking policy. The independent cognitive consolidation skip has separate authority.",
        lite_action="pulse_read allowed transitions and pulse_transition complete, with retained readiness views",
        services=(
            (MAIN, "_board_cognitive_readiness_policy"),
            (MAIN, "_cognitive_readiness_blocking_active"),
            (MAIN, "_evaluate_entity_cognitive_done_or_raise"),
            ("infra/config.py", "CoreSettings"),
        ),
        ui=(VALIDATION_ERRORS, CARD_MODAL),
        tests=(("test_projection_independent_cognitive_readiness.py", "test_cognitive_verdict_survives_coexisting_projection_debt"),
               ("test_projection_independent_cognitive_readiness.py", "test_task_advisory_does_not_hide_a_real_expired_obligation")),
    ),
    "state_transition": GateBinding(
        entity="Ideation, Refinement, Spec, Card and Test Scenario",
        stage="Lifecycle transition admission",
        condition="The native typed registry determines legal edges. The preview and writer then evaluate the applicable policies and subject state.",
        scope="Global lifecycle registry and resolved subject",
        configuration="Typed edges and their policies. Board controls affect their corresponding gate predicates.",
        lite_action="pulse_read allowed transitions and pulse_transition with the approved Lite edges",
        services=(
            ("domain/sdlc_registry.py", "transition_contracts"),
            ("domain/sdlc_registry.py", "is_transition_allowed"),
            (TRANSITIONS, "ListAllowedTransitionsUseCase.execute"),
        ),
        ui=(SPEC_MODAL, CARD_MODAL),
        tests=(("test_af23_allowed_transitions.py", "test_read_model_projects_the_same_runtime_transition_authority"),),
    ),
    "spec_dependencies": GateBinding(
        entity="Spec",
        stage="Starting execution",
        condition="An active prerequisite is satisfied only by a non-archived Done target. Preview reports incomplete dependencies and the write rechecks the native Board fence.",
        scope="Directed Spec prerequisites within the Board",
        configuration="Explicit, persisted dependency links.",
        lite_action="pulse_next or pulse_read for blockers and pulse_transition start. Dependency editing remains available through REST and UI.",
        services=(
            ("domain/spec_dependency.py", "spec_dependency_is_satisfied"),
            ("services/spec_dependency.py", "SpecDependencyService.require_ready_for_execution"),
            (CONTRACTS, "spec_gate_readiness"),
        ),
        ui=(("specs/SpecDependenciesTab.tsx", "SpecDependenciesTab"), SPEC_MODAL),
        tests=(("test_spec_dependencies_core.py", "test_done_is_the_only_satisfying_target_and_cycle_check_is_directed"),
               ("test_spec_dependencies_core.py", "test_spec_gate_readiness_surfaces_precedence_as_active_gate")),
    ),
    "human_control_required": GateBinding(
        entity="Ambiguity and cognitive review subjects",
        stage="Explicit operator skip or no-action override",
        condition="An agent request for a human-only override receives a typed refusal before any write. Native operator overrides keep attribution and audit.",
        scope="Authorization for explicit overrides on the current subject",
        configuration="Operator controls are explicit. Mandatory human workflow approval is removed by the Lite lifecycle changes.",
        lite_action="Use the existing operator controls for a deliberate override. The native agent refusal remains available.",
        services=(
            (CONTRACTS, "human_control_required_envelope"),
            (MAIN, "IdeationService.set_ambiguity_gate_skip"),
            (MAIN, "RefinementService.set_ambiguity_gate_skip"),
        ),
        ui=(("shared/AmbiguityGateSkipToggle.tsx", "AmbiguityGateSkipToggle"),
            ("knowledge/CognitiveActionCenterView.tsx", "CognitiveActionCenterView")),
        tests=(("test_r5_imp3_human_skip_controls_audit.py", "test_mcp_skip_surfaces_still_refuse_after_imp1"),
               ("test_r5_imp3_human_skip_controls_audit.py", "test_ambiguity_human_apply_and_remove_are_audited")),
    ),
}


def native_gate_vocabulary(source: bytes) -> dict[str, tuple[str, int]]:
    gates = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if (isinstance(target, ast.Name) and target.id.startswith("GATE_")
                    and target.id != "GATE_READINESS_SOURCE"):
                name = ast.literal_eval(node.value)
                if not isinstance(name, str) or name in gates:
                    raise ValueError(f"Invalid native gate constant {target.id}")
                gates[name] = target.id, node.lineno
    if gates.keys() != BINDINGS.keys():
        raise ValueError(f"Native gate vocabulary differs from its bindings: {sorted(gates.keys() ^ BINDINGS.keys())}")
    return gates


def stored_board_defaults(source: SourceDeclarations, symbol: str, *fields: str) -> dict[str, object]:
    module, node = source.declaration(MAIN, symbol)
    constants = {
        target.id: assignment.value.value
        for assignment in ast.parse(module).body if isinstance(assignment, ast.Assign)
        and isinstance(assignment.value, ast.Constant)
        for target in assignment.targets if isinstance(target, ast.Name)
    }
    defaults = {}
    for call in ast.walk(node):
        if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute)
                or call.func.attr != "get" or len(call.args) != 2
                or not isinstance(call.args[0], ast.Constant) or call.args[0].value not in fields):
            continue
        field, fallback = call.args
        if field.value in defaults:
            raise ValueError(f"Ambiguous stored Board default in {symbol}: {field.value}")
        defaults[field.value] = constants[fallback.id] if isinstance(fallback, ast.Name) else ast.literal_eval(fallback)
    if defaults.keys() != set(fields):
        raise ValueError(f"Missing stored Board defaults in {symbol}: {sorted(set(fields) - defaults.keys())}")
    return defaults


def named_value(node: ast.AST, name: str) -> ast.expr:
    for entry in node.body:
        targets = entry.targets if isinstance(entry, ast.Assign) else (
            [entry.target] if isinstance(entry, ast.AnnAssign) else []
        )
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            return entry.value
    raise ValueError(f"Missing gate configuration declaration {name}")


def board_policy_default(schema: dict, field: str, model: ast.AST):
    if "default" in schema:
        return schema["default"]
    value = named_value(model, field)
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "Field"
            and any(kw.arg == "default_factory" and isinstance(kw.value, ast.Name) and kw.value.id == "list"
                    for kw in value.keywords)):
        return []
    raise ValueError(f"Unrecognized supplemental Board default for {field}")


def configuration_defaults(services: SourceDeclarations, load_core: Callable[[str], bytes]) -> dict:
    _, settings = services.declaration("infra/config.py", "CoreSettings")
    rollout = named_value(settings, "cognitive_readiness_blocking_enabled")
    _, checklist_mode = services.declaration("domain/checklist.py", "ChecklistMode")
    template = ast.parse(load_core(f"{CORE}/services/default_board_configuration.py"))
    mode_expression = named_value(template, "DEFAULT_SPEC_CHECKLIST_MODE")
    if (not isinstance(rollout, ast.Call) or not isinstance(mode_expression, ast.Attribute)
            or not isinstance(mode_expression.value, ast.Attribute)
            or not isinstance(mode_expression.value.value, ast.Name)
            or mode_expression.value.value.id != "ChecklistMode" or mode_expression.attr != "value"):
        raise ValueError("Unrecognized native cognitive or checklist default")
    return {
        "cognitive_readiness": {"global_defaults": {
            "cognitive_readiness_blocking_enabled": ast.literal_eval(rollout.args[0]),
        }},
        "spec_checklist": {"template_default_mode": ast.literal_eval(
            named_value(checklist_mode, mode_expression.value.attr),
        )},
    }


def native_gate_rows(
    load_core: Callable[[str], bytes],
    load_community: Callable[[str], bytes],
    board_fields: Mapping[str, dict],
) -> list[dict[str, str]]:
    vocabulary = native_gate_vocabulary(load_core(f"{CORE}/{CONTRACTS}"))
    services = SourceDeclarations(load_core, CORE)
    tests = SourceDeclarations(load_core, "tests")
    read_ui = cache(load_community)

    def ui_reference(path: str, symbol: str) -> str:
        path = f"{COMPONENTS}/{path}"
        declaration = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?function\s+" + re.escape(symbol) + r"\b")
        matches = [line for line, text in enumerate(read_ui(path).decode("utf-8").splitlines(), 1)
                   if declaration.search(text)]
        if len(matches) != 1:
            raise ValueError(f"Missing or ambiguous gate UI declaration {path}#{symbol}")
        return f"{path}:{matches[0]}"

    legacy_defaults = {
        "spec_qualitative_evaluation": stored_board_defaults(
            services, "SpecService.spec_decomposition_verdict", "auto_validate", "validation_threshold_global",
        ),
        "cognitive_readiness": stored_board_defaults(
            services, "_board_cognitive_readiness_policy", "cognitive_readiness_policy",
        ),
    }
    configured = configuration_defaults(services, load_core)
    _, board_model = services.declaration("models/schemas.py", "BoardSettings")

    rows = []
    for name, (constant, line) in vocabulary.items():
        binding = BINDINGS[name]
        schema = f"core:{CORE}/{CONTRACTS}:{line}"
        contract = {
            "constant": constant, "entity": binding.entity, "stage": binding.stage,
            "condition": binding.condition, "scope": binding.scope,
            "configuration": binding.configuration, "lite_action": binding.lite_action,
            "board_settings": {field: board_policy_default(board_fields[field], field, board_model)
                               for field in binding.board_fields},
            **configured.get(name, {}),
        }
        if name in legacy_defaults:
            contract["stored_board_defaults"] = legacy_defaults[name]
        rows.append({
            "id": f"gate_contract:{name}", "setting": name, "schema": schema,
            "baseline_contract": json.dumps(contract, sort_keys=True),
            "ui_references": json.dumps([ui_reference(*entry) for entry in binding.ui]),
            "service_reference_candidates": json.dumps([schema, *(services.reference(*entry) for entry in binding.services)]),
            "test_reference_candidates": json.dumps([tests.reference(*entry) for entry in binding.tests]),
        })
    return rows
