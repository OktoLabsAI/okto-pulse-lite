"""Replay independently configured gates outside the SDLC transition registry."""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import json


CORE = "src/okto_pulse/core"
EVIDENCE = "inventory/r5-operational-gate-verification.json"
SPEC_MISSING_LINK_POLICY = "inventory/r5-spec-missing-link-policy-restart.json"
CARD_MISSING_LINK_POLICY = "inventory/r5-card-missing-link-policy-restart.json"
ATTESTOR_POLICY = "inventory/r5-code-attestor-policy-restart.json"
CARD_TARGET_RECEIPT_POLICY = "inventory/r5-card-target-receipt-policy-restart.json"
CARD_OBSERVED_STATE_POLICY = "inventory/r5-card-observed-state-restart.json"
CARD_OVERLAP_POLICY = "inventory/r5-card-overlap-policy-restart.json"
CARD_EXECUTION_RECEIPT_POLICY = "inventory/r5-card-execution-policy-restart.json"
REFINEMENT_RECEIPT_POLICY = "inventory/r5-refinement-receipt-policy-restart.json"
REFINEMENT_RECEIPT_MODES = "inventory/r5-refinement-receipt-mode-restart.json"
RECEIPT_CONTENT_PAIRED_EVIDENCE = "inventory/r5-receipt-content-paired-restart.json"
SPEC_DISPOSITION_POLICY = "inventory/r5-spec-disposition-policy-restart.json"
REFINEMENT_RECEIPT_FIELDS = (
    "preflight_freshness_seconds", "minimum_trust", "observed_state_policy",
)
ARCHITECTURE_CLOSEOUT = "inventory/r5-architecture-closeout-gate-verification.json"
ARCHITECTURE_FIRST_START = "inventory/r5-architecture-first-start-gate-verification.json"
SCENARIO_BOARD_POLICIES = "inventory/r5-scenario-board-policies-restart.json"


@dataclass(frozen=True)
class Gate:
    entity: str
    stage: str
    condition: str
    fields: tuple[str, ...]
    declarations: tuple[tuple[str, str], ...]
    test: tuple[str, str]
    lite_action: str
    resulting_rule: str
    authority: str
    disposition: str = "KEEP"
    scope: str = "Board"
    spec_fields: tuple[str, ...] = ()
    configuration_ui: tuple[str, ...] = ()
    runtime_evidence: tuple[str, ...] = ()
    test_repository: str = "core"
    additional_tests: tuple[tuple[str, tuple[str, str]], ...] = ()


AMBIGUITY = "services/ambiguity_assessment.py"
AMBIGUITY_DECLARATIONS = (
    (AMBIGUITY, "resolve_ambiguity_gate_configuration"),
    (AMBIGUITY, "AmbiguityGateService.evaluate"),
)
AMBIGUITY_TEST = "tests/test_ambiguity_gate_enforcement.py"
MISSING_LINK = "services/missing_link_gate.py"
IMPACT = "services/impact_evidence.py"
DELIVERY = "services/delivery_evidence.py"
MAIN = "services/main.py"
TRACEABILITY = "application/use_cases/code_traceability.py"
RESOURCE_GATE = "services/resource_gate.py"

GATES = {
    "ideation_ambiguity": Gate(
        "Ideation", "evaluating to done",
        "Require the current ambiguity assessment at or below the configured maximum when enabled.",
        ("require_ideation_ambiguity_gate", "max_ideation_ambiguity"),
        (*AMBIGUITY_DECLARATIONS, (MAIN, "IdeationService._enforce_ambiguity_gate")),
        (AMBIGUITY_TEST, "test_above_threshold_blocks_with_score_and_max_in_error"),
        "pulse_next and pulse_transition complete",
        "Preserve the Board threshold, current-edition check and explicit edition-scoped skip.",
        "DEFAULT KEEP/A1-06",
    ),
    "refinement_ambiguity": Gate(
        "Refinement", "approved to done",
        "Resolve the current edition and Board threshold before resource and cognitive completion.",
        ("require_refinement_ambiguity_gate", "max_refinement_ambiguity"),
        (*AMBIGUITY_DECLARATIONS, (MAIN, "RefinementService._enforce_ambiguity_gate")),
        (AMBIGUITY_TEST, "test_refinement_done_runs_ambiguity_resource_cognitive_in_order"),
        "pulse_next and pulse_transition complete",
        "Use the same gate for the direct Review completion and the retained Approved path.",
        "M03/M04/M08/R01/A1-06", "MODIFY",
    ),
    "missing_link_gate": Gate(
        "Spec and Card", "closeout to done",
        "Resolve current declared references within the Board. Blocking mode refuses unresolved or unavailable source references.",
        ("missing_link_gate",),
        (("domain/missing_link_gate.py", "missing_link_mode"), (MISSING_LINK, "evaluate_missing_links"),
         (MISSING_LINK, "require_missing_links_closed"), (MAIN, "CardService.validate_completion_references")),
        ("tests/test_missing_link_gate_contract.py", "test_incomplete_source_is_unavailable_not_zero_findings"),
        "pulse_next and pulse_transition complete",
        "Preserve authoritative reference checks, advisory findings and typed blocking refusal.",
        "DEFAULT KEEP/A1-07",
    ),
    "impact_evidence": Gate(
        "Card", "execution-report admission and reuse at closeout",
        "Require populated impact evidence for applicable reports in Require mode. Verify currentness of reused impact.",
        ("impact_evidence_mode",),
        ((IMPACT, "resolve_impact_evidence_mode"), (IMPACT, "require_current_report_impact")),
        ("tests/test_impact_evidence_enforcement.py", "test_require_rejects_empty_sections_block"),
        "pulse_next and the native execution report route",
        "Preserve Require, Advisory and Off and the native execution-report scope.",
        "DEFAULT KEEP/A1-07",
    ),
    "critical_context": Gate(
        "Registered critical workflow subjects", "critical action admission",
        "Resolve complete authoritative context when enabled and refuse unavailable context or a missing resolver.",
        ("require_full_context_for_critical_actions",),
        (("services/critical_context_guard.py", "FullContextCriticalActionGuard.authorize_and_resolve"),),
        ("tests/test_board_governance_critical_context_guard.py", "test_enabled_guard_fails_closed_when_no_resolver_is_registered"),
        "pulse_transition with the original critical context check",
        "Preserve the Board policy, typed failure and current context requirement across transports.",
        "DEFAULT KEEP/A1-06/A1-07",
    ),
    "mockup_design_system": Gate(
        "Screen Mockup", "mockup creation, gate-relevant edit or propagation",
        "Resolve the persisted Board Design System and enforce its current identity, version and conformance evidence.",
        ("design_system_gate_mode",),
        tuple(("services/design_system.py", symbol) for symbol in (
            "MockupDesignSystemGate._gate_mode", "MockupDesignSystemGate._effective",
            "MockupDesignSystemGate.evaluate_screen", "MockupDesignSystemGate._violation_reason",
            "MockupDesignSystemGate.gate_delta", "gate_entity_screen_mockups",
        )),
        ("tests/test_mockup_design_system_gate.py", "test_rest_create_screen_mockup_gates_blocking_and_valid"),
        "Native screen mockup and entity write routes",
        "Preserve Off, Advisory and Blocking, the advisory audit and refusal before persistence.",
        "DEFAULT KEEP/K08/A1-09",
    ),
    "delivery_evidence": Gate(
        "Spec and Card", "closeout to done",
        "In Blocking mode, require current delivery evidence for the authored scope. Preserve the factual rollup in Advisory mode.",
        ("delivery_evidence_gate",),
        ((DELIVERY, "resolve_delivery_gate_mode"), (DELIVERY, "require_spec_delivery"),
         (DELIVERY, "require_card_delivery")),
        ("tests/test_delivery_evidence_lifecycle.py", "test_done_checks_readiness_then_rechecks_under_write_fence"),
        "pulse_next, pulse_report_progress and pulse_transition complete",
        "Evaluate Lite closeout from current scoped progress and keep the native delivery predicates for the retained path.",
        "M05/M08/R03/R05/A1-07", "MODIFY",
    ),
    "task_validation_thresholds": Gate(
        "Task", "validation submission",
        "Apply the effective confidence and completeness minimums and drift maximum. A rejected recommendation or any threshold violation yields a failed validation.",
        ("require_task_validation", "min_confidence", "min_completeness", "max_drift"),
        (("domain/task_validation_policy.py", "resolve_task_validation_config"),
         (MAIN, "CardService._resolve_validation_config"), (MAIN, "CardService.validation_config_for_card"),
         (MAIN, "CardService.submit_task_validation")),
        ("tests/test_task_validation_policy.py", "test_each_field_resolves_from_current_spec_then_board"),
        "Native Card validation configuration, submission and history routes",
        "Preserve field-by-field Spec precedence, inclusive thresholds, and the recorded outcome under the Board write fence.",
        "DEFAULT KEEP/A1-07",
        scope="Board and Spec",
        spec_fields=("require_task_validation", "validation_min_confidence", "validation_min_completeness", "validation_max_drift"),
    ),
    "test_scenario_evidence": Gate(
        "Spec Test Scenario", "scenario evidence write",
        "Require structured evidence for passed, automated and failed scenarios. A changed verification claim must match its authenticated actor and semantic scope.",
        ("skip_test_evidence_global",),
        ((MAIN, "SpecService._enforce_test_scenario_evidence_gate"),
         ("services/test_scenario_lifecycle.py", "validate_test_scenario_evidence")),
        ("tests/test_test_scenario_lifecycle.py", "test_unchanged_persisted_invalid_evidence_cannot_bypass_current_gate"),
        "Native scenario evidence writer and the scoped scenario transition",
        "Preserve missing-evidence refusal and audit the explicit Board bypass. A bypass does not publish verified delivery evidence.",
        "DEFAULT KEEP/A1-07",
    ),
    "test_card_scenario_limit": Gate(
        "Test Card", "creation or scenario-link update",
        "Refuse a Test Card write when the proposed scenario count exceeds the current Board limit.",
        ("max_scenarios_per_card",),
        ((MAIN, "CardService._max_scenarios_per_card"),
         (MAIN, "CardService._raise_max_scenarios_per_card_exceeded"),
         (MAIN, "CardService._validate_test_card_scenario_ids"),
         ("services/card_traceability.py", "link_card_traceability"),
         ("application/use_cases/spec_crud.py", "LinkTaskToScenarioUseCase.execute")),
        ("tests/test_af24_rest_mcp_parity.py", "test_rest_and_mcp_saturation_errors_are_equivalent_and_non_mutating"),
        "Native Test Card and scenario-link routes and pulse_card_save",
        "Preserve the Board-local limit, typed refusal before either side of a link changes, and existing links after a policy edit.",
        "DEFAULT KEEP/K06/A1-07",
    ),
    "bug_learning_closeout": Gate(
        "Bug Card", "closeout to done",
        "Blocking mode requires a valid durable Learning capture for a Bug. The transition preview exposes the required input.",
        ("bug_learning_closeout",),
        (("domain/bug_learning_policy.py", "requires_bug_learning_capture"),
         ("domain/bug_learning_policy.py", "bug_learning_closeout_mode"),
         ("application/use_cases/allowed_transitions.py", "ListAllowedTransitionsUseCase.execute")),
        ("tests/test_bug_learning_policy.py", "test_preview_keeps_required_learning_as_request_input_without_writing"),
        "Native Bug completion report and read-only allowed-transition preview",
        "Preserve Advisory and Blocking, the independent cognitive skip, and atomic persistence of the Learning binding with Bug closeout.",
        "DEFAULT KEEP/K11/A1-07",
    ),
    "guideline_semantic_transition": Gate(
        "Ideation, Refinement, Spec, Card and Test Scenario", "transitions with policy compliance",
        "Evaluate enforced Board guideline bindings against current subject evidence and exact-scope waivers.",
        (),
        (("domain/guideline_semantic_transition.py", "evaluate_policy_transition"),
         ("domain/guideline_semantic_transition.py", "raise_for_policy_transition"),
         (MAIN, "GuidelineService._evaluate_policy_transition"),
         (MAIN, "GuidelineService.enforce_policy_transition"),
         (MAIN, "GuidelineService.preview_policy_transition")),
        ("tests/test_skb3_semantic_policy_transition_gate.py", "test_threshold_failure_blocks_but_exact_current_waiver_unblocks"),
        "Native transition preview and mutation, including retained Lite transitions",
        "Preserve the assessment and waiver predicates and apply them on the additional authorized Refinement and Spec edges.",
        "M03/M04/M08/R01/K07/A1-06",
        disposition="MODIFY",
        scope="Effective Board guideline bindings and current subject edition",
        configuration_ui=(
            "frontend/src/components/guidelines/GuidelineImpactDialog.tsx:639",
            "frontend/src/components/guidelines/GuidelineImpactDialog.tsx:1082",
        ),
        runtime_evidence=(
            "inventory/r5-guideline-binding-policy-verification.json",
            "inventory/r5-guideline-review-admission-verification.json",
            "inventory/r5-native-spec-validation-policy-verification.json",
        ),
    ),
    "code_attestor_admission": Gate(
        "Code Investigation", "investigation and receipt admission, including replays",
        "The stricter Board policy also requires the authorized attestor to have a current Board assignment.",
        ("code_traceability.accepted_attestor_policy",),
        ((TRACEABILITY, "_require_attestor_policy"), (TRACEABILITY, "StartCodeInvestigationUseCase.execute"),
         (TRACEABILITY, "SubmitCodeInvestigationReceiptUseCase.execute")),
        ("tests/test_delivery_inline_execution.py", "test_replay_rechecks_current_attestor_allowlist"),
        "Native Board Code Investigation and receipt routes",
        "Recheck the saved attestor policy before reuse. The REST transport also requires agent Board assignment in both policy modes.",
        "DEFAULT KEEP/K06/K17/A1-01",
        test_repository="community",
    ),
    "code_evidence_receipt_content": Gate(
        "Code Evidence", "submission, idempotent replay and supersession",
        "Refuse submitted excerpts under metadata_only. Under safe_excerpt, require the receipt's safe-excerpt capability for excerpt submissions.",
        ("code_traceability.receipt_content",),
        tuple(("services/code_evidence.py", f"CodeEvidenceService.{symbol}") for symbol in (
            "_enforce_receipt_content_policy", "_required_capabilities", "submit", "supersede",
        )),
        ("tests/test_code_traceability_application.py", "test_evidence_is_server_owned_immutable_and_superseded_atomically"),
        "Native Board Code Traceability evidence submission and supersession routes",
        "Use the saved Board policy before replay or write. Reject disallowed excerpts and preserve existing evidence.",
        "DEFAULT KEEP/K06/K17/A1-01",
    ),
    "architecture_findings_closeout": Gate(
        "Ideation, Refinement, Spec and Card", "closeout to done",
        "Block completion with architecture_findings_block_done when the current architecture has open findings.",
        (),
        tuple((RESOURCE_GATE, f"ResourceGateService.{symbol}") for symbol in (
            "validate_or_raise_entity_completion", "validate_or_raise_architecture_findings",
            "_raise_architecture_findings_block",
        )),
        ("tests/test_architecture_finding_gate_fixes.py", "test_spec_done_architecture_findings_gate_blocks_and_releases"),
        "Native completion and Resource Gate summary",
        "Keep acknowledgements in the audit trail and release the gate after the current design has a clean findings run.",
        "DEFAULT KEEP/K08/A1-07",
        scope="Current architecture findings for the subject and its relevant lineage",
        configuration_ui=("frontend/src/components/resources/ResourceGateDisclosure.tsx:19",),
        runtime_evidence=(ARCHITECTURE_CLOSEOUT,),
    ),
    "architecture_propagation_closeout": Gate(
        "Ideation, Refinement, Spec and Card", "closeout to done",
        "Refuse completion with architecture_propagation_blocked when propagation is unresolved and the findings result is empty.",
        (),
        tuple((RESOURCE_GATE, f"ResourceGateService.{symbol}") for symbol in (
            "_architecture_propagation_block", "_architecture_propagation_block_metadata",
            "validate_entity_completion", "_raise_architecture_propagation_block",
            "validate_or_raise_entity_completion", "validate_or_raise_architecture_findings",
        )),
        ("tests/test_resource_gate_service.py", "test_completion_fails_closed_on_architecture_propagation_block_without_findings"),
        "Native completion and Resource Gate summary",
        "Keep the propagation refusal and its remediation metadata even when required resources are present.",
        "DEFAULT KEEP/K08/A1-07",
        scope="Current architecture propagation eligibility for the subject and its relevant lineage",
        configuration_ui=("frontend/src/components/resources/ResourceGateDisclosure.tsx:19",),
        runtime_evidence=(ARCHITECTURE_CLOSEOUT,),
    ),
    "spec_architecture_classification": Gate(
        "Spec", "validated to in_progress on first execution",
        "After the execution plan is complete, refuse first start until the full current architecture classification is complete.",
        (),
        ((MAIN, "SpecService.require_execution_contract_ready"),
         ("services/architecture_classification.py", "ArchitectureClassificationService.review")),
        ("tests/test_execution_contract_gate_diagnostics.py", "test_start_gate_returns_ids_and_remediation_without_changing_admission"),
        "Native Spec move, pulse_transition start and REST architecture classifications",
        "Preserve full-population diagnostics beyond the first page, retained Draft remediation and native first-start admission.",
        "DEFAULT KEEP/A1-04/A1-06",
        scope="Current Spec edition and full architecture candidate population",
        configuration_ui=("frontend/src/components/specs/ArchitectureClassificationsPanel.tsx:92",),
        runtime_evidence=(ARCHITECTURE_FIRST_START,),
        additional_tests=(("community", ("tests/test_architecture_start_transition.py",
                            "test_pending_architecture_blocks_actual_start_without_workflow_mutation")),),
    ),
}

# Each approved dispatch serves the Lite progress store and leaves the
# original native evaluator as the fallback for that declaration.
DELIVERY_DISPATCH = {
    "require_spec_delivery": """
lite = completion_store(session)
if lite is not None:
    await require_lite_completion(lite, spec=spec, board=board)
    return
""",
    "require_card_delivery": """
lite = completion_store(session)
if lite is not None and getattr(card, "spec_id", None) == getattr(spec, "id", None):
    await require_lite_completion(lite, spec=spec, board=board, card=card)
    return
""",
}


class SourceDeclarations:
    def __init__(self, load: Callable[[str], bytes], prefix: str) -> None:
        self.load = load
        self.prefix = prefix
        self.modules = {}

    def declaration(self, path: str, symbol: str) -> tuple[str, ast.AST]:
        full_path = f"{self.prefix}/{path}"
        if full_path not in self.modules:
            source = self.load(full_path).decode("utf-8").replace("\r\n", "\n")
            self.modules[full_path] = source, ast.parse(source, filename=full_path)
        source, node = self.modules[full_path]
        for part in symbol.split("."):
            matches = [item for item in node.body if getattr(item, "name", None) == part]
            if len(matches) != 1:
                raise ValueError(f"Missing or ambiguous gate declaration {full_path}#{symbol}")
            node, = matches
        return source, node

    def reference(self, path: str, symbol: str) -> str:
        _, node = self.declaration(path, symbol)
        return f"core:{self.prefix}/{path}:{node.lineno}"


def operational_gate_rows(
    load: Callable[[str], bytes], load_community: Callable[[str], bytes], board_rows: list[dict],
) -> list[dict]:
    core = SourceDeclarations(load, CORE)
    tests = {"core": SourceDeclarations(load, "tests"), "community": SourceDeclarations(load_community, "tests")}
    settings = {row["setting"]: row for row in board_rows}
    rows = []
    for name, gate in GATES.items():
        sources = [core.reference(*declaration) for declaration in gate.declarations]
        fields = [settings[field] for field in gate.fields]
        policy_refs = sorted(set(gate.configuration_ui).union(
            ref for field in fields for ref in json.loads(field["ui_references"])
        ))
        historical = dict.fromkeys(path for field in fields for path in field["test_evidence"].split("; "))
        references = []
        for repository, (test_file, test_name) in ((gate.test_repository, gate.test), *gate.additional_tests):
            _, test = tests[repository].declaration(test_file.removeprefix("tests/"), test_name)
            references.append(f"{repository}:{test_file}:{test.lineno}")
        contract = {
            "entity": gate.entity, "stage": gate.stage, "condition": gate.condition,
            "scope": gate.scope, "board_settings": {
                field["setting"]: json.loads(field["baseline_contract"])["default"] for field in fields
            },
            "declarations": [f"{CORE}/{path}#{symbol}" for path, symbol in gate.declarations],
            "lite_action": gate.lite_action,
        }
        if gate.spec_fields:
            contract["spec_overrides"] = gate.spec_fields
        rows.append({
            "id": f"gate_contract:{name}", "setting": name, "schema": sources[0],
            "baseline_contract": json.dumps(contract, sort_keys=True),
            "ui_references": json.dumps(policy_refs),
            "service_reference_candidates": json.dumps(sources),
            "test_reference_candidates": json.dumps(references),
            "disposition": gate.disposition, "authority": gate.authority,
            "resulting_rule": gate.resulting_rule,
            "test_evidence": "; ".join((*historical, EVIDENCE, *gate.runtime_evidence)),
        })
    return rows


def operational_gate_sources(load: Callable[[str], bytes], load_candidate: Callable[[str], bytes]) -> dict:
    baseline = SourceDeclarations(load, CORE)
    lite = SourceDeclarations(load_candidate, "src/core")
    evidence = {}
    for gate in GATES.values():
        for path, symbol in gate.declarations:
            key = f"{CORE}/{path}#{symbol}"
            if key in evidence:
                continue
            before_source, before_node = baseline.declaration(path, symbol)
            after_source, after_node = lite.declaration(path, symbol)
            before = ast.get_source_segment(before_source, before_node)
            after = ast.get_source_segment(after_source, after_node)
            original = ast.parse(before.replace("okto_pulse.core.", "core.")).body[0]
            current = ast.parse(after).body[0]
            dispatch = DELIVERY_DISPATCH.get(symbol) if path == DELIVERY else None
            if dispatch:
                prefix = ast.parse(dispatch).body
                actual = current.body[1:1 + len(prefix)]
                if [ast.dump(item) for item in actual] != [ast.dump(item) for item in prefix]:
                    raise ValueError(f"Unexpected Lite progress dispatch in {key}")
                del current.body[1:1 + len(prefix)]
            if ast.dump(original) != ast.dump(current):
                raise ValueError(f"Unexpected gate predicate change in {key}")
            evidence[key] = {
                "baseline_sha256": sha256(before.encode()).hexdigest(),
                "candidate_sha256": sha256(after.encode()).hexdigest(),
                "comparison": "approved_lite_progress_dispatch" if dispatch else "preserved_after_namespace_relocation",
            }
    return evidence
