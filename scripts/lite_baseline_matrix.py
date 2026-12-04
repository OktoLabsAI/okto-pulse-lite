"""Classify the frozen catalog and board settings using the R5 authority."""

from __future__ import annotations

import ast
import csv
from collections import defaultdict
import json
from pathlib import Path
import re

from lite_baseline_inventory import BASELINES, ROOT, write_csv, write_json
from lite_baseline_rest_handlers import (
    REPORT as REST_HANDLER_BINDINGS, frontend_consumers_by_operation, handler_inventory_fields,
)
from audit_lite_declarations import DECLARATION_RESULTS, declaration_evidence_ids
from lite_gate_source_inventory import PLANNING_GATE_PREFIX, planning_native_rules, planning_test_references
from lite_grafx_schema_inventory import OBJECTS as GRAFX_SCHEMA_OBJECTS, PREFIX as GRAFX_SCHEMA_PREFIX
from lite_grafx_schema_inventory import REPORT as GRAFX_SCHEMA_REPORT, grafx_matrix_rows
from lite_sqlite_schema_inventory import OBJECTS as SQLITE_SCHEMA_OBJECTS, PREFIX as SQLITE_SCHEMA_PREFIX
from lite_sqlite_schema_inventory import REPORT as SQLITE_SCHEMA_REPORT, sqlite_matrix_rows
from verify_lite_file_delta import SOURCE_PROOFS, source_evidence_ids
from lite_native_gate_inventory import EVIDENCE as NATIVE_GATE_BINDINGS_EVIDENCE, board_policy_default, native_gate_rows
from lite_operational_gate_inventory import (
    ATTESTOR_POLICY, CARD_EXECUTION_RECEIPT_POLICY, CARD_MISSING_LINK_POLICY, CARD_OVERLAP_POLICY, CARD_TARGET_RECEIPT_POLICY,
    CARD_OBSERVED_STATE_POLICY,
    RECEIPT_CONTENT_PAIRED_EVIDENCE,
    REFINEMENT_RECEIPT_FIELDS, REFINEMENT_RECEIPT_MODES, REFINEMENT_RECEIPT_POLICY,
    CORE as OPERATIONAL_GATE_CORE, SCENARIO_BOARD_POLICIES, SPEC_DISPOSITION_POLICY, SPEC_MISSING_LINK_POLICY,
    SourceDeclarations,
    operational_gate_rows,
)
from lite_sdlc_transition_census import CENSUS as SDLC_TRANSITION_CENSUS
from lite_sdlc_transition_census import (
    CARD_COGNITIVE_POLICY, ENUM_SOURCE, REFINEMENT_COGNITIVE_POLICY, REGISTRY_SOURCE, SPEC_COGNITIVE_POLICY,
    SPEC_COMPLETION_COVERAGE, TASK_VALIDATION_SWITCH, read_registry, rest_transition_bindings,
    transition_gate_rows,
)


INVENTORY = ROOT / "inventory"
ADDENDUM_GATE_AUTHORITIES = {
    "spec_validation": "A1-06",
    "spec_checklist": "A1-06",
    "spec_qualitative_evaluation": "A1-06",
    "test_card_completion": "A1-07",
    "resource_gate": "A1-06/A1-07",
    "cognitive_readiness": "A1-06/A1-07",
    "state_transition": "A1-06/A1-07",
    "spec_dependencies": "A1-06/A1-07",
    "human_control_required": "A1-06/A1-07",
}
GATE_POLICY_VERIFICATION = "inventory/r5-gate-policy-verification.json"
AMBIGUITY_GATE_VERIFICATION = "inventory/r5-ambiguity-gate-settings-verification.json"
AMBIGUITY_GATE_VISIBILITY_EVIDENCE = "inventory/r5-ambiguity-gate-visibility-verification.json"
AMBIGUITY_PROGRESS_GATE_EVIDENCE = "inventory/r5-public-ambiguity-gate-verification.json"
LITE_FRONTEND_ADDITIONS = {
    "frontend/playwright.root-smoke.config.ts": (
        "M01/K14",
        "Run the three retained root browser suites against an explicit disposable local runtime.",
    ),
    "frontend/tests/e2e/installed-kanban-preservation.spec.ts": (
        "K11/K14/K15/K16/K17",
        "Exercise native Kanban and Stories plus Spec and Card Activity across archive and restore on the exact tags and installed Lite wheel.",
    ),
    "frontend/tests/fixtures/installed-kg-graph.ts": (
        "K01/K09/K14/K17",
        "Select the requested Board and open its shipped graph on an explicit disposable runtime.",
    ),
    "frontend/tests/fixtures/sigma-canvas.ts": (
        "K01/K09/K14/K17",
        "Read native Sigma positions for real pointer input and share the repeatable graph data with the visual suite.",
    ),
    "frontend/tests/visual/graph-canvas.spec.ts-snapshots/kg-canvas-dark-visual-regression-win32.png": (
        "K01/K09/A59",
        "Reference capture of the pinned Community Sigma canvas in dark mode.",
    ),
    "frontend/tests/visual/graph-canvas.spec.ts-snapshots/kg-canvas-light-visual-regression-win32.png": (
        "K01/K09/A59",
        "Reference capture of the pinned Community Sigma canvas in light mode.",
    ),
    "frontend/tests/e2e/installed-analytics-preservation.spec.ts": (
        "K01/A59/A60/A62", "Verify the installed Analytics date controls, keyboard access, CSV export and mobile and desktop layout.",
    ),
    "frontend/tests/e2e/installed-guidelines-parity.spec.ts": (
        "K01/A18/A59/A60/A62", "Verify the installed Guidelines catalog and board workflows, including narrow layout and keyboard access.",
    ),
    "frontend/tests/e2e/installed-design-resources.spec.ts": (
        "K01/K08/A1-14/A60/A62/A91", "Verify native Design System and mockup preservation, including catalog and board actions at 320 px.",
    ),
    "frontend/tests/visual/r5-preservation.spec.ts": (
        "K01/A59/A60/A62", "Compare desktop and mobile flows in both themes, verify About scrolling, keyboard access and Global Default action fit, and exercise Design System search on narrow screens.",
    ),
    "frontend/src/components/architecture/ArchitectureMermaidPreview.tsx": (
        "A1-10", "Preview authored Mermaid source in the original architecture editor.",
    ),
    "frontend/src/components/code-traceability/ScopeProgressPanel.tsx": (
        "M05/M07/M09/A1-05/A16/A62", "Show recorded implementation, validation, and the effective completion gate in native detail views. Keep keyboard focus within the panel during pagination.",
    ),
    "frontend/src/components/code-traceability/__tests__/ScopeProgressPanel.test.tsx": (
        "M09/A16/A62", "Verify the evaluated, blocked, and disabled completion gate and keyboard focus when changing progress pages.",
    ),
    "frontend/src/components/help/__tests__/HelpPanel.lite.test.tsx": (
        "M13/A62", "Verify the Lite Quickstart, native Board default and responsive keyboard navigation in Help.",
    ),
    "frontend/src/components/shared/__tests__/ContextSelector.keyboard.test.tsx": (
        "K01/A62", "Verify initial focus, Tab wrapping and reopening focus for the two native context selector modes.",
    ),
    "frontend/src/services/__tests__/api.guidelineUnlink.test.ts": (
        "K07", "Verify the original guideline unlink route and HTTP 204 response.",
    ),
    "frontend/src/types/scope-progress.ts": (
        "M05/M07/M09/A1-05/A16", "Type the scoped progress and effective completion gate displayed in the existing views.",
    ),
}
SPEC_VALIDATION_TEST_EVIDENCE = (
    "tests/test_lite_completion.py; tests/test_spec_planning_lint_parity.py; "
    "tests/test_spec_planning_policy_parity.py"
)
SPEC_VALIDATION_REPLAY_EVIDENCE = "inventory/r5-native-spec-validation-replay.json"
NATIVE_GATE_OUTCOMES_EVIDENCE = "inventory/r5-native-gate-outcomes-verification.json"
SPEC_PLANNING_STRUCTURAL_GATE_EVIDENCE = "inventory/r5-spec-planning-structural-gate-verification.json"
BOARD_GATE_EFFECT_EVIDENCE = "inventory/r5-board-gate-effect-verification.json"
BOARD_GATE_EXPLANATIONS = "inventory/r5-board-gate-explanations-verification.json"
QUALITATIVE_THRESHOLD_EVIDENCE = "inventory/r5-legacy-qualitative-threshold-verification.json"
COMPACT_BOARD_SETTINGS_EVIDENCE = "inventory/r5-compact-board-settings-verification.json"
SPEC_COVERAGE_EXCEPTION_EVIDENCE = "inventory/r5-planning-exception-precedence-verification.json"
SPEC_PLANNING_BOARD_READ_EVIDENCE = "inventory/r5-mcp-planning-board-read-verification.json"
SPEC_RESOURCE_STATUS_EVIDENCE = "inventory/r5-spec-planning-resource-status-verification.json"
CHECKLIST_BOARD_EVIDENCE = "inventory/r5-checklist-gate-board-settings-verification.json"
SPEC_THRESHOLD_EVIDENCE = "inventory/r5-spec-validation-thresholds-verification.json"
TASK_THRESHOLD_EVIDENCE = "inventory/r5-task-validation-thresholds-verification.json"
DECLARED_SCENARIO_EVIDENCE = "inventory/r5-lite-declared-scenario-authority.json"
BOARD_POLICY_READBACK_EVIDENCE = "inventory/r5-board-policy-controls-verification.json"
KG_QUERY_TIMEOUT_EVIDENCE = "inventory/r5-kg-query-timeout-verification.json"
RESOURCE_COVERAGE_BOARD_EVIDENCE = "inventory/r5-resource-coverage-board-verification.json"
BOARD_COVERAGE_OVERRIDE_EVIDENCE = "inventory/r5-board-coverage-override-verification.json"
BOARD_SCENARIO_EVIDENCE = "inventory/r5-board-scenario-evidence-verification.json"
BUG_REGRESSION_SEVERITY_EVIDENCE = "inventory/r5-bug-regression-severity-verification.json"
BUG_REGRESSION_SETTINGS_EVIDENCE = "inventory/r5-bug-regression-settings-ui-verification.json"
A16_BOARD_POLICY_EVIDENCE = "inventory/r5-a16-gate-policy-coverage.json"
BUG_REGRESSION_BOARD_AUTHORITY = "M07/M08/R06/K06/A1-07/A16"
BUG_REGRESSION_BOARD_FIELDS = ("require_test_task_for_bug", "bug_test_gate_min_severity")
COGNITIVE_CLOSEOUT_BOARD_EVIDENCE = "inventory/r5-cognitive-closeout-board-verification.json"
BUG_LEARNING_BOARD_REPLAY = "inventory/r5-bug-learning-board-restart-verification.json"
SCENARIO_LIMIT_BOARD_EVIDENCE = "inventory/r5-scenario-limit-board-verification.json"
IMPACT_EVIDENCE_BOARD_EVIDENCE = "inventory/r5-impact-evidence-board-verification.json"
CRITICAL_CONTEXT_DENIAL_EVIDENCE = "inventory/r5-lite-critical-context-denial-verification.json"
CRITICAL_CONTEXT_POLICY_RESTART_EVIDENCE = "inventory/r5-critical-context-policy-restart.json"
LINT_LANGUAGE_BOARD_EVIDENCE = "inventory/r5-lint-language-board-verification.json"
BOARD_SETTINGS_RUNTIME_EVIDENCE = "inventory/r5-board-settings-runtime-verification.json"
MISSING_REFERENCE_CLOSEOUT_EVIDENCE = "inventory/r5-missing-reference-closeout-verification.json"
RELATIONAL_REFERENCE_GATE_EVIDENCE = "inventory/r5-relational-reference-gate-verification.json"
DECISION_COVERAGE_TRANSPORT_EVIDENCE = "inventory/r5-decision-coverage-transport-verification.json"
PUBLIC_GATE_METADATA_EVIDENCE = "inventory/r5-public-gate-metadata-verification.json"
TRACEABILITY_MODE_BOARD_EVIDENCE = "inventory/r5-board-traceability-mode-verification.json"
CODE_EVIDENCE_SKIP_RESTART = "inventory/r5-code-evidence-skip-restart-verification.json"
TRACEABILITY_PHASE_INVENTORY_EVIDENCE = "inventory/r5-code-traceability-phase-inventory.json"
BOARD_QA_POLICY_EVIDENCE = "inventory/r5-board-qa-policy-verification.json"
EVIDENCE_V2_CURRENTNESS = "inventory/r5-evidence-v2-currentness-verification.json"
TEST_CARD_COVERAGE_POLICY_EVIDENCE = "inventory/r5-test-card-coverage-policy-verification.json"
GATE_TEST_EVIDENCE = {
    "board_setting:allow_agent_self_answering": BOARD_QA_POLICY_EVIDENCE,
    "board_setting:reviewer_separation_mode": BOARD_QA_POLICY_EVIDENCE,
    **{
        f"board_setting:{field}": TASK_THRESHOLD_EVIDENCE
        for field in ("min_confidence", "min_completeness", "max_drift")
    },
    **{
        f"board_setting:{field}": SPEC_THRESHOLD_EVIDENCE
        for field in (
            "min_spec_confidence", "min_spec_clarity", "min_spec_assertiveness",
            "min_spec_decidability", "max_spec_ambiguity",
        )
    },
    "board_setting:missing_link_gate": (
        f"{BOARD_POLICY_READBACK_EVIDENCE}; {MISSING_REFERENCE_CLOSEOUT_EVIDENCE}; "
        f"{PUBLIC_GATE_METADATA_EVIDENCE}; {RELATIONAL_REFERENCE_GATE_EVIDENCE}; {SPEC_MISSING_LINK_POLICY}; "
        f"{CARD_MISSING_LINK_POLICY}"
    ),
    "board_setting:skip_decisions_coverage_global": (
        f"{DECISION_COVERAGE_TRANSPORT_EVIDENCE}; {TRACEABILITY_MODE_BOARD_EVIDENCE}"
    ),
    "board_setting:code_traceability": TRACEABILITY_MODE_BOARD_EVIDENCE,
    "board_setting:code_traceability.mode": f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {CARD_EXECUTION_RECEIPT_POLICY}",
    "board_setting:code_traceability.evidence_attestation": TRACEABILITY_MODE_BOARD_EVIDENCE,
    "board_setting:code_traceability.receipt_content": TRACEABILITY_MODE_BOARD_EVIDENCE,
    "board_setting:code_traceability.overlap_policy": f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {CARD_OVERLAP_POLICY}",
    "board_setting:code_traceability.observed_state_policy": (
        f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {CARD_OBSERVED_STATE_POLICY}"
    ),
    **{
        f"board_setting:code_traceability.{field}": f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {CARD_TARGET_RECEIPT_POLICY}"
        for field in ("target_resolution", "preflight_freshness_seconds")
    },
    "board_setting:code_traceability.minimum_trust": (
        f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {CARD_TARGET_RECEIPT_POLICY}; {CARD_EXECUTION_RECEIPT_POLICY}"
    ),
    "board_setting:code_traceability.accepted_attestor_policy": f"{TRACEABILITY_MODE_BOARD_EVIDENCE}; {ATTESTOR_POLICY}",
    "board_setting:bug_learning_closeout": (
        f"{BOARD_POLICY_READBACK_EVIDENCE}; {COGNITIVE_CLOSEOUT_BOARD_EVIDENCE}; {BUG_LEARNING_BOARD_REPLAY}"
    ),
    "board_setting:kg_query_timeout_ms": f"{BOARD_POLICY_READBACK_EVIDENCE}; {KG_QUERY_TIMEOUT_EVIDENCE}",
    "board_setting:skip_task_requirement_link_gate_global": (
        f"{BOARD_POLICY_READBACK_EVIDENCE}; {BOARD_GATE_EFFECT_EVIDENCE}"
    ),
    "board_setting:skip_test_evidence_global": f"{BOARD_SCENARIO_EVIDENCE}; {SCENARIO_BOARD_POLICIES}",
    "board_setting:max_scenarios_per_card": f"{SCENARIO_LIMIT_BOARD_EVIDENCE}; {SCENARIO_BOARD_POLICIES}",
    "board_setting:impact_evidence_mode": IMPACT_EVIDENCE_BOARD_EVIDENCE,
    "board_setting:require_full_context_for_critical_actions": CRITICAL_CONTEXT_DENIAL_EVIDENCE,
    "board_setting:lint_languages": LINT_LANGUAGE_BOARD_EVIDENCE,
    "board_setting:skip_cognitive_consolidation": "; ".join(
        (COGNITIVE_CLOSEOUT_BOARD_EVIDENCE, REFINEMENT_COGNITIVE_POLICY, SPEC_COGNITIVE_POLICY, CARD_COGNITIVE_POLICY)
    ),
    "board_setting:bug_test_gate_min_severity": BUG_REGRESSION_SEVERITY_EVIDENCE,
    **{
        f"board_setting:{field}": RESOURCE_COVERAGE_BOARD_EVIDENCE
        for field in (
            "require_spec_resource_task_coverage",
            "auto_derive_spec_resources_enabled",
            "auto_derive_spec_resource_types",
        )
    },
    **{
        f"board_setting:{field}": f"{BOARD_COVERAGE_OVERRIDE_EVIDENCE}; {BOARD_GATE_EFFECT_EVIDENCE}"
        for field in (
            "skip_rules_coverage_global", "skip_trs_coverage_global",
            "skip_contract_coverage_global", "skip_ir_coverage_global", "skip_or_coverage_global",
        )
    },
    "board_setting:skip_test_coverage_global": (
        f"{BOARD_COVERAGE_OVERRIDE_EVIDENCE}; {BOARD_GATE_EFFECT_EVIDENCE}; {SPEC_COVERAGE_EXCEPTION_EVIDENCE}; "
        f"{TEST_CARD_COVERAGE_POLICY_EVIDENCE}; {SPEC_COMPLETION_COVERAGE}"
    ),
    "board_setting:skip_code_evidence_coverage_global": BOARD_COVERAGE_OVERRIDE_EVIDENCE,
    "board_setting:design_system_gate_mode": (
        "inventory/r5-design-system-gate-settings-verification.json; "
        "inventory/r5-design-system-gate-restart-parity.json"
    ),
    "board_setting:delivery_evidence_gate": (
        f"tests/test_lite_completion.py; {GATE_POLICY_VERIFICATION}; {DECLARED_SCENARIO_EVIDENCE}; "
        f"{PUBLIC_GATE_METADATA_EVIDENCE}; {EVIDENCE_V2_CURRENTNESS}; {TEST_CARD_COVERAGE_POLICY_EVIDENCE}"
    ),
    "board_setting:require_task_validation": (
        f"tests/test_lite_completion.py; {GATE_POLICY_VERIFICATION}; {TASK_THRESHOLD_EVIDENCE}; "
        f"{PUBLIC_GATE_METADATA_EVIDENCE}; {TASK_VALIDATION_SWITCH}"
    ),
    "board_setting:require_spec_validation": (
        f"{SPEC_VALIDATION_TEST_EVIDENCE}; {GATE_POLICY_VERIFICATION}; {CHECKLIST_BOARD_EVIDENCE}; "
        f"{SPEC_THRESHOLD_EVIDENCE}"
    ),
    "board_setting:require_test_task_for_bug": (
        f"{GATE_POLICY_VERIFICATION}; inventory/r5-native-scenario-scope-progress-verification.json; "
        f"{DECLARED_SCENARIO_EVIDENCE}; {BUG_REGRESSION_SEVERITY_EVIDENCE}"
    ),
    **dict.fromkeys((
        "board_setting:require_ideation_ambiguity_gate", "board_setting:max_ideation_ambiguity",
        "board_setting:require_refinement_ambiguity_gate", "board_setting:max_refinement_ambiguity",
    ), f"{AMBIGUITY_GATE_VERIFICATION}; {AMBIGUITY_GATE_VISIBILITY_EVIDENCE}; {AMBIGUITY_PROGRESS_GATE_EVIDENCE}"),
    "gate_contract:spec_validation": (
        f"{SPEC_VALIDATION_TEST_EVIDENCE}; {GATE_POLICY_VERIFICATION}; {CHECKLIST_BOARD_EVIDENCE}; "
        f"{SPEC_THRESHOLD_EVIDENCE}; {BOARD_COVERAGE_OVERRIDE_EVIDENCE}; {SPEC_VALIDATION_REPLAY_EVIDENCE}"
    ),
    "gate_contract:spec_checklist": CHECKLIST_BOARD_EVIDENCE,
    "gate_contract:spec_dependencies": (
        "inventory/r5-spec-dependency-rest.json; inventory/r5-installed-spec-dependency-gate-verification.json"
    ),
    "gate_contract:spec_qualitative_evaluation": (
        f"{NATIVE_GATE_OUTCOMES_EVIDENCE}; inventory/r5-decomposition-policy-origin-verification.json; "
        f"{QUALITATIVE_THRESHOLD_EVIDENCE}; {COMPACT_BOARD_SETTINGS_EVIDENCE}"
    ),
    "gate_contract:state_transition": (
        f"{NATIVE_GATE_OUTCOMES_EVIDENCE}; {PUBLIC_GATE_METADATA_EVIDENCE}; {SDLC_TRANSITION_CENSUS}"
    ),
    "gate_contract:human_control_required": NATIVE_GATE_OUTCOMES_EVIDENCE,
    "gate_contract:test_card_completion": f"{GATE_POLICY_VERIFICATION}; {TEST_CARD_COVERAGE_POLICY_EVIDENCE}",
    "gate_contract:cognitive_readiness": (
        f"{COGNITIVE_CLOSEOUT_BOARD_EVIDENCE}; "
        f"inventory/r5-cognitive-readiness-rollout-verification.json; {CARD_COGNITIVE_POLICY}"
    ),
    "gate_contract:resource_gate": (
        f"inventory/r5-a1-resource-gate-verification.json; {GATE_POLICY_VERIFICATION}; {RESOURCE_COVERAGE_BOARD_EVIDENCE}"
    ),
}
UI_DELTA_SYMBOLS = {
    "frontend/src/hooks/useBoardRuntimeActivation.ts": {"<module>", "useBoardRuntimeActivation"},
    "frontend/src/hooks/useBoardRuntimeActivation.test.tsx": {"<module>"},
    "frontend/src/components/shared/ActivityHistoryList.tsx": {"<module>", "ActivityHistoryList"},
    "frontend/src/components/specs/ContractsTab.tsx": {"ContractsTabEditor"},
    "frontend/src/components/specs/DecisionsTab.tsx": {"DecisionsTabEditor"},
    "frontend/src/components/specs/IntegrationRequirementsTab.tsx": {"IntegrationRequirementsTabEditor"},
    "frontend/src/components/specs/ObservabilityRequirementsTab.tsx": {"ObservabilityRequirementsTabEditor"},
    "frontend/src/components/specs/RulesTab.tsx": {"RulesTabEditor"},
    "frontend/src/components/code-traceability/DeliveryReadinessIssues.tsx": {"Action"},
    "frontend/src/components/code-traceability/readinessDiagnostic.ts": {"readinessDiagnostic"},
    "frontend/src/types/delivery-readiness.ts": {"<module>", "ReadinessAction"},
    "frontend/src/App.tsx": {"<module>", "GuidedHelpRoot", "GuidedHelpRootProps"},
    "frontend/src/components/layout/MetricsSettingsPanel.tsx": {"<module>", "MetricsSettingsPanel", "MetricsSettingsPanelProps"},
    "frontend/src/components/layout/MetricsSettingsPanel.test.tsx": {"<module>"},
    "frontend/src/components/onboarding/OnboardingModal.tsx": {"<module>", "OnboardingModal", "OnboardingModalProps"},
    "frontend/src/components/onboarding/__tests__/OnboardingModal.test.tsx": {"<module>"},
    "frontend/src/components/ideations/CreateIdeationModal.tsx": {"<module>", "CreateIdeationModal"},
    "frontend/src/components/refinements/CreateRefinementModal.tsx": {"<module>", "CreateRefinementModal", "ListEditor"},
    "frontend/src/components/specs/CreateSpecModal.tsx": {"<module>", "CreateSpecModal", "ListEditor"},
    "frontend/src/components/specs/__tests__/CreateSpecModal.test.tsx": {"<module>"},
    "frontend/src/components/guided-help/GuidedHelpProvider.tsx": {"GuidedHelpProvider"},
    "frontend/src/components/guided-help/GuidedHelpPopover.tsx": {"GuidedHelpPopover"},
    "frontend/src/components/guided-help/types.ts": {"GuidedHelpProviderProps", "GuidedHelpPopoverProps"},
    "frontend/src/components/guided-help/__tests__/GuidedHelpProvider.test.tsx": {"<module>"},
    "frontend/src/components/knowledge/EmptyState.tsx": {"<module>", "EmptyState"},
    "frontend/src/components/knowledge/KnowledgeGraphPage.tsx": {"<module>", "KnowledgeGraphPage"},
    "frontend/src/components/knowledge/__tests__/KnowledgeGraphPage.diagnostics.test.tsx": {"<module>"},
    "frontend/src/components/knowledge/NodeDetailModal.tsx": {"<module>", "NodeDetailModal", "Props", "ScopedNodeDetail"},
    "frontend/src/components/knowledge/GlobalSearchView.tsx": {"<module>", "BoardDiscoveryView"},
    "frontend/src/components/knowledge/__tests__/GlobalSearchView.test.tsx": {"<module>"},
    "frontend/src/components/knowledge/KGHelpModal.tsx": {"<module>", "KGHelpModal"},
    "frontend/src/components/knowledge/__tests__/KGHelpModal.schema.test.tsx": {"<module>"},
    "frontend/src/components/modals/ModalStackRenderer.tsx": {"ModalStackRenderer"},
    "frontend/src/components/modals/__tests__/ModalStackRenderer.test.tsx": {"<module>"},
    "frontend/src/components/shared/AccessibleTabs.tsx": {
        "<module>", "AccessibleTabItem", "AccessibleTabList", "AccessibleTabListProps",
        "PRIMARY_IDLE", "PRIMARY_SELECTED", "SECONDARY_IDLE", "SECONDARY_SELECTED",
    },
    "frontend/src/components/code-traceability/DeliveryReadinessView.tsx": {
        "<module>", "DeliveryReadinessState", "DeliveryReadinessView",
    },
    "frontend/src/components/code-traceability/TaskDeliveryMatrix.tsx": {
        "<module>", "Metric", "TaskDeliveryMatrix",
    },
    "frontend/src/components/code-traceability/useBoardDeliveryReadiness.ts": {
        "<module>", "useBoardDeliveryReadiness",
    },
    "frontend/src/components/kanban/KanbanBoard.tsx": {"<module>", "KanbanBoard"},
    "frontend/src/components/kanban/KanbanCard.tsx": {"<module>", "KanbanCard"},
    "frontend/src/components/kanban/__tests__/KanbanCard.rejected.test.tsx": {"<module>", "renderCard"},
    "frontend/src/components/ideations/IdeationModal.tsx": {"<module>", "HistoryTab", "IdeationModal", "VersionsTab"},
    "frontend/src/components/ideations/IdeationsPanel.tsx": {"<module>", "IdeationsPanel"},
    "frontend/src/components/ideations/__tests__/IdeationModal.test.tsx": {"<module>"},
    "frontend/src/components/ideations/__tests__/IdeationModal.ambiguity-gate.test.tsx": {"<module>"},
    "frontend/src/components/refinements/RefinementModal.tsx": {"<module>", "HistoryTab", "RefinementModal", "VersionsTab"},
    "frontend/src/components/refinements/RefinementsPanel.tsx": {"<module>", "RefinementsPanel"},
    "frontend/src/components/refinements/__tests__/RefinementModal.test.tsx": {"<module>"},
    "frontend/src/components/refinements/__tests__/RefinementModal.ambiguity-gate.test.tsx": {"<module>"},
    "frontend/src/components/quality/QualityPanel.tsx": {"<module>", "QualityPanel", "QualityPanelProps"},
    "frontend/src/components/quality/__tests__/QualityPanel.test.tsx": {"<module>"},
    "frontend/src/components/help/__tests__/HelpPanel.ambiguityAssessment.test.tsx": {"<module>"},
    "frontend/src/components/guided-help/registry.ts": {"<module>"},
    "frontend/src/components/traceability/LineageGraphModal.tsx": {"<module>", "LineageGraphModal"},
    "frontend/src/components/traceability/__tests__/LineageGraphModal.test.tsx": {"<module>"},
    "frontend/src/components/board/DefaultBoardConfigPanel.tsx": {
        "<module>", "DEFAULT_TEMPLATE_SETTINGS", "toBoardSettings", "DefaultBoardConfigPanel",
    },
    "frontend/src/components/board/BoardSettingsForm.tsx": {"<module>", "BoardSettingsForm"},
    "frontend/src/components/architecture/ExcalidrawImportDialog.tsx": {
        "<module>", "ExcalidrawImportDialog", "ExcalidrawImportDialogProps",
    },
    "frontend/src/components/architecture/__tests__/ExcalidrawImportDialog.test.tsx": {"<module>"},
    "frontend/src/components/architecture/__tests__/ArchitectureTab.test.tsx": {"<module>"},
    "frontend/src/components/code-traceability/SubmissionGuideDialog.tsx": {"<module>", "SubmissionGuideDialog"},
    "frontend/src/components/code-traceability/__tests__/CodeTraceabilityPanels.test.tsx": {"<module>"},
    "frontend/src/components/help/HelpPanel.tsx": {"<module>", "HelpPanel", "MCP_URL_EXAMPLE_KEY"},
    "frontend/src/components/help/__tests__/HelpPanel.maintenanceCli.test.tsx": {"<module>"},
    "frontend/src/components/help/__tests__/HelpPanel.policyGovernance.test.tsx": {"<module>"},
    "frontend/src/components/kanban/CardModal.tsx": {
        "<module>", "ActivityTab", "CardLineagePanel", "CardModal", "CommentsTab",
        "DependenciesSection", "QATab", "TestScenariosSection", "ValidationsTab",
    },
    "frontend/src/components/kanban/CreateCardModal.tsx": {"<module>", "CreateCardModal"},
    "frontend/src/components/kanban/__tests__/CreateCardModal.knowledgePropagation.test.tsx": {"<module>"},
    "frontend/src/components/kanban/PathBRemediationPanel.tsx": {"<module>", "PathBRemediationPanel"},
    "frontend/src/components/kanban/__tests__/CardModal.test.tsx": {"<module>"},
    "frontend/src/components/kanban/__tests__/PathBRemediationPanel.test.tsx": {"<module>"},
    "frontend/src/components/layout/AgentsModal.tsx": {"<module>", "AgentsModal", "PermissionBaseReviewNotice"},
    "frontend/src/components/layout/CreateBoardModal.tsx": {"<module>", "CreateBoardModal"},
    "frontend/src/components/layout/Sidebar.tsx": {"Sidebar", "BoardList"},
    "frontend/src/components/layout/__tests__/CreateBoardModal.test.tsx": {"<module>"},
    "frontend/src/components/specs/SpecModal.tsx": {"<module>", "SpecModal", "TestScenariosTab"},
    "frontend/src/components/specs/SubmitSpecValidationModal.tsx": {"<module>", "SubmitSpecValidationModal", "SubmitSpecValidationModalProps"},
    "frontend/src/components/specs/__tests__/SpecChecklistPanel.test.tsx": {"<module>", "renderPlanningReview"},
    "frontend/src/components/stories/StoriesPanel.tsx": {"<module>", "StoriesPanel"},
    "frontend/src/components/stories/StoryModal.tsx": {"<module>", "StoryModal"},
    "frontend/src/components/stories/__tests__/StoriesPanel.test.tsx": {"<module>"},
    "frontend/src/components/specs/SpecsPanel.tsx": {"<module>", "SpecsPanel"},
    "frontend/src/components/specs/__tests__/SpecModal.activity.test.tsx": {"<module>"},
    "frontend/src/components/specs/__tests__/SpecsPanel.grouping.test.tsx": {"<module>"},
    "frontend/src/components/specs/specValidationAvailability.ts": {"<module>"},
    "frontend/src/hooks/useDialogFocusTrap.ts": {"<module>", "useDialogFocusTrap"},
    "frontend/src/hooks/__tests__/useDialogFocusTrap.test.tsx": {"<module>", "TrappedDialog"},
    "frontend/src/components/onboarding/TermsAcceptanceModal.tsx": {"<module>", "TermsAcceptanceModal"},
    "frontend/src/components/onboarding/__tests__/TermsAcceptanceModal.test.tsx": {"<module>"},
    "frontend/src/components/shared/ContextSelector.tsx": {"<module>", "ContextSelector"},
    "frontend/src/components/shared/CancellationReasonDialog.tsx": {"<module>", "CancellationReasonDialog"},
    "frontend/src/components/shared/__tests__/CancellationReasonDialog.test.tsx": {"<module>"},
    "frontend/src/components/traceability/lineageQueryTypes.ts": {"<module>", "LineagePathStep"},
    "frontend/src/components/analytics/BoardDashboard.tsx": {"<module>", "BoardDashboard"},
    "frontend/src/components/analytics/AnalyticsPage.tsx": {"<module>", "AnalyticsPage"},
    "frontend/src/components/analytics/DateFilter.tsx": {"<module>", "DateFilter"},
    "frontend/src/components/specs/SpecCoveragePanel.tsx": {"<module>", "SpecCoveragePanel", "CoverageContent"},
    "frontend/src/components/specs/SpecValidationPanel.tsx": {"<module>", "SpecValidationPanel"},
    "frontend/src/components/specs/SpecPlanningSummary.tsx": {"<module>", "SpecPlanningSummary"},
    "frontend/src/types/index.ts": {
        "<module>", "SpecValidationConclusionResponse", "SpecValidationSubmitResponse", "RequirementLintPreflight",
    },
    "frontend/src/services/api.ts": {"<module>", "createDashboardApi"},
    "frontend/src/components/board/DesignSystemPanel.tsx": {"<module>", "DesignSystemPanel"},
    "frontend/src/components/architecture/ArchitectureTab.tsx": {
        "<module>", "makeBlankDiagram", "ArchitectureTab",
    },
    "frontend/src/components/architecture/ArchitectureDiagramEditor.tsx": {
        "<module>", "parseRawPayload", "ArchitectureDiagramEditor",
    },
    "frontend/src/types/policy-governance.ts": {
        "<module>", "CreateGuidelineRevisionRequest", "GuidelineMetric", "GuidelineMetricInput",
        "PreviewGuidelineImpactRequest",
    },
    "frontend/src/components/guidelines/GuidelineImpactDialog.tsx": {
        "<module>", "GuidelineImpactDialogProps", "MetricOverrideCard", "GuidelineImpactDialog",
    },
    "frontend/src/components/guidelines/GuidelinesPanel.tsx": {
        "<module>", "RevisionEditorSelection", "GuidelinesPanel",
    },
    "frontend/src/components/guidelines/GuidelineRevisionEditor.tsx": {
        "<module>", "GuidelineRevisionEditor", "GuidelineRevisionEditorProps",
        "PolicyTargetIcon", "SemanticMetricCard", "SystemConfidenceCard",
    },
    "frontend/src/components/guidelines/GuidelinePolicyTransfer.tsx": {
        "<module>", "parseEnvelope", "GuidelinePolicyTransfer",
    },
    "frontend/src/services/policy-governance-api.ts": {
        "<module>", "PolicyGovernanceApi",
    },
    "frontend/src/components/guidelines/guidelineEditorShared.ts": {
        "<module>", "GUIDELINE_ENTITY_TYPES",
    },
    "frontend/src/components/guidelines/semanticMetricEditorModel.ts": {
        "<module>", "SEMANTIC_SCORE_MIN", "SEMANTIC_SCORE_MAX", "DEFAULT_CUSTOM_METRIC_THRESHOLD",
        "SemanticMetricDraft", "suggestMetricCode", "newSemanticMetricDraft", "semanticMetricToDraft",
        "semanticMetricDraftToInput", "validateSemanticMetricDraft", "validateSemanticMetricDrafts",
        "canonicalSemanticMetrics",
    },
}

CORE_RELOCATED_SOURCE_TESTS = {
    "tests/test_f01_repository_domain_ports.py": {
        "test_f01_core_production_tree_has_zero_orm_ownership",
        "test_f01_repository_contracts_import_without_sqlalchemy_runtime",
        "test_f01_repository_ports_use_pure_domain_entities",
    },
    "tests/test_f02_fake_saas_uow.py": {"test_f02_fake_uow_has_no_orm_or_local_first_dependency"},
    "tests/test_f06_rebuild_processor.py": {"test_f06_processor_has_no_local_runtime_primitives"},
    "tests/test_fcc01b2_amendment_revision_api_port.py": {"test_amendment_revision_api_service_has_no_direct_relational_imports"},
    "tests/test_ir_or_contract_not_applicable.py": {"test_ac6_machinery_unchanged"},
    "tests/test_kg_decay_tick_resilience.py": {
        "test_ac7_events_types_docstring_no_cron_utc",
        "test_ac7_module_docstring_no_cron_utc",
    },
    "tests/test_kg_health.py": {
        "test_agent_instructions_documents_kg_health_subsection",
        "test_cypher_templates_order_by_relevance_score_unchanged",
    },
    "tests/test_mcp_consolidated_list_handlers.py": {"test_agent_instructions_do_not_reference_legacy_list_tools"},
    "tests/test_mcp_gap_core_authorization.py": {"test_migrated_mcp_handlers_have_no_coarse_adapter_precheck"},
    "tests/test_mcp_payload_budget.py": {"test_agent_guidance_references_projection_and_keeps_full_context_rule"},
    "tests/test_permission_policy_port_contract.py": {
        "test_all_core_ports_are_free_of_infra_imports",
        "test_permission_domain_module_has_only_stdlib_and_canonical_domain_imports",
        "test_retired_permission_facade_and_constants_are_absent",
    },
    "tests/test_r01c_imp2_relational_lifecycle_decomposition.py": {
        "test_parity_catches_concrete_runtime_reintroduction",
        "test_parity_catches_missing_startup_api",
    },
    "tests/test_r3a_schema_honesty.py": {"test_ac8_scope_guard_no_sweep_strict_mode_intact"},
    "tests/test_r3b_canonical_id.py": {"test_no_requirement_migration_in_write_surfaces"},
    "tests/test_r5_imp4_human_only_remediation_text.py": {"test_ideation_tool_doc_skip_section_is_human_only"},
    "tests/test_s02_rest_uow_boundary.py": {
        "test_s02_generic_events_hub_has_no_sqlalchemy_or_database_factory",
        "test_s02_uow_context_bridge_is_absent",
    },
    "tests/test_s04_mcp_uow_session_boundary.py": {
        "test_mcp_catalog_has_no_direct_database_scope_openers",
        "test_mcp_host_calls_are_absent_from_the_core_catalog",
    },
    "tests/test_s05_cursor_codec_boundary.py": {
        "test_cursor_codec_has_no_framework_or_persistence_imports",
        "test_kg_service_never_imports_api_adapter_for_cursor",
    },
    "tests/test_skb3_semantic_guideline_assessment_domain.py": {"test_domain_vertical_has_no_transport_persistence_or_model_provider_import"},
    "tests/test_skb_guideline_domain_contract.py": {"test_domain_module_is_stdlib_only_and_active_public_surface_is_v2"},
    "tests/test_skb_guideline_policy_port_contract.py": {"test_port_is_runtime_checkable_and_framework_free"},
    "tests/test_telemetry_event_contract.py": {"test_wired_types_have_real_emitter_and_live_aggregate"},
}


TEST_DELTA_SYMBOLS = {
    "tests/test_spec_planning_resource_parity.py": {"test_native_resource_readiness_matches_public_promotions"},
    "tests/test_grafx_global_recovery_batch.py": {"test_materializer_uses_bounded_batches_instead_of_per_digest_commits"},
    "tests/test_global_discovery_recovery_installed_e2e.py": {
        "test_final_wheel_mode_reuses_pair_and_authenticates_grafx_before_install",
        "test_installed_grafx_candidate_materializes_board_and_global_routes",
        "test_installed_internal_recovery_and_public_dlq_retirement",
        "test_installed_wheels_serve_exact_frozen_resource_manifest_over_real_http",
    },
    "tests/test_kgd01_close_guard_failclosed.py": {"test_s10_run_kg_tick_once_refuses_live_serve_lock"},
    "tests/test_r01a_specs_structured_validation_uow.py": {
        "test_submit_validation_missing_spec_404",
        "test_validation_read_and_submit_foreign_board_fail_closed_without_audit",
    },
    "tests/test_task_rejected_lifecycle_core.py": {
        "test_bug_completion_rechecks_missing_regression_evidence",
        "test_card_create_schema_exposes_only_lifecycle_entry_states",
        "test_mcp_create_rejects_consequence_only_initial_status_before_uow",
    },
    "tests/test_transition_core_authorization.py": {
        "test_canonical_permission_authorizes_same_status_scenario_evidence",
        "test_test_scenario_same_status_evidence_uses_execute_permission",
    },
    **CORE_RELOCATED_SOURCE_TESTS,
    "tests/test_kg_health.py": CORE_RELOCATED_SOURCE_TESTS["tests/test_kg_health.py"] | {
        "test_each_blocking_health_probe_respects_endpoint_budget",
    },
    "tests/test_kg_spec_draft_canonical_leak.py": {
        "test_done_spec_materializes_canonical_positive_control",
        "test_non_final_spec_never_materializes_canonical",
    },
    "tests/test_r1_tool_compaction.py": {
        "test_tool_docs_resources_registered_and_nonempty",
        "test_tool_names_stable_after_compaction",
    },
    "tests/test_scenario_type_fail_closed.py": {
        "test_add_invalid_scenario_type_fails_closed_no_mutation",
        "test_add_omitted_scenario_type_defaults_integration",
        "test_add_refuses_invalid_existing_type_without_mutation",
        "test_add_valid_scenario_type_persists_exactly",
        "test_real_fastmcp_transport_rejects_invalid_value_and_type_alias",
        "test_update_body_refuses_invalid_existing_type",
        "test_update_invalid_scenario_type_fails_closed",
        "test_update_valid_scenario_type_persists",
    },
    "tests/test_bug_workflow_remediation.py": {
        "test_builder_formats_path_b_coverage_pending_without_path_a_guidance",
    },
    "tests/test_cognitive_action_center_rest_s3_3.py": {
        "test_rest_clear_reopen", "test_rest_mcp_skip_parity", "test_rest_skip_400_revisit_required",
    },
    "tests/test_grafx_composed_store_reads.py": {
        "test_rest_supersedence_uses_real_core_routed_store_and_native_engine",
    },
    "tests/test_research_decision_ledger_route.py": {
        "test_api04_body_omits_client_refinement_version",
    },
    "tests/test_r4_imp4_gate_readiness.py": {
        "test_spec_validation_gate_absent_when_not_approved",
        "test_get_spec_context_counts_checklist_readiness_in_summary_payload",
        "test_get_spec_context_exposes_spec_validation_gate",
        "test_get_spec_context_omits_checklist_readiness_without_leaf_permission",
    },
    "tests/test_r01a_mcp_spec_uow.py": {"test_spec_parent_operations_fail_closed_cross_board_without_audit"},
    "tests/test_spec_evaluation_rest_parity.py": {
        "test_evaluation_rejected_in_draft", "test_mcp_tool_shares_service_write_path",
    },
    "tests/test_r01a_specs_knowledge_qa_eval_uow.py": {"test_answer_self_answer_403_with_reason"},
    "tests/test_r01a_mcp_ideation_uow.py": {"test_qa_ask_and_answer"},
    "tests/test_r01a_mcp_refinement_uow.py": {
        "test_qa_ask_and_answer", "test_refinement_context_projects_traceability_and_refuses_retired_profile",
        "test_move_to_draft_projects_new_refinement_edition",
    },
    "tests/test_mcp_context_projection.py": {
        "test_get_task_context_default_summary_and_full_passthrough",
        "test_task_context_current_rejection_requires_validation_read",
        "test_full_gate_uses_lean_application_queries_and_skips_omitted_bodies",
        "test_get_spec_context_default_summary_full_and_unsupported",
    },
    "tests/test_mcp_current_validation_context.py": {"test_spec_policy_is_identical_in_every_task_context"},
    "tests/test_story_refinement_rest_regressions.py": {"test_story_conversion_endpoint_returns_success_after_persisting"},
    "tests/test_scenario_readiness_currentness.py": {
        "test_scenario_status_writer_invalidates_passing_rollup_without_spec_version_bump",
    },
    "tests/test_scenario_verification_method.py": {
        "test_real_http_replay_receipt_binds_method_and_rejects_reinterpretation",
    },
    "tests/test_release_credential_handoff.py": {
        "test_init_preflight_rejects_existing_handoff_before_database_init",
    },
    "tests/test_retired_public_rebuild.py": {
        "test_removed_modules_and_console_entrypoint_are_not_distributed",
    },
    "tests/test_spec_takedown_ts17_ts27.py": {
        "test_ts21_second_serve_instance_fails_before_worker_or_queue_touch",
    },
    "tests/test_lifespan_replay_boundary_03b.py": {
        "test_runtime_worker_boundary_gate_real_core_tree_passes",
        "test_runtime_worker_boundary_gate_blocks_private_tick_import",
    },
    "tests/test_r05b_community_adapters.py": {
        "test_ts_2b099962_deferred_adapters_not_physically_moved",
    },
    "tests/test_r08c_worker_registry.py": {
        "test_r08c_worker_boundary_real_core_and_community_trees_pass",
    },
    "tests/test_ska_permission_lineage_adapter.py": {
        "test_ska_tests_import_core_from_the_active_sibling_checkout",
    },
    "tests/test_skb3_semantic_guideline_persistence.py": {
        "test_canonical_resource_agent_journey_reassesses_same_edition_subject",
    },
    "tests/test_readiness_diagnostic_scenarios.py": {
        "CommunityReadinessDiagnosticScenarios.test_sc25_instrumentation_samples_and_parity",
        "CommunityReadinessDiagnosticScenarios.test_sc26_overload_and_resource_isolation",
        "CommunityReadinessDiagnosticScenarios.test_sc27_safe_diagnostics",
    },
    "tests/test_native_verification_context.py": {
        "test_inherited_br_promoted_ir_and_partial_work_remain_distinct",
    },
    "tests/test_installed_delivery_browser.py": {
        "test_installed_spa_preserves_native_partial_delivery",
    },
    "tests/test_native_verification_applicability.py": {
        "test_commit_b_requires_applicable_scope_despite_recent_receipt_in_same_edition",
    },
    "tests/test_package_version_adapter.py": {
        "test_installed_identity_and_unknown_distribution",
    },
    "tests/test_native_mixed_verification.py": {
        "test_mixed_authenticated_report_current_credit",
    },
    "tests/test_native_operational_partial_failure.py": {
        "test_operational_partial_failure_never_becomes_coverage",
    },
    "tests/test_kg_03a_3_outcome_validator.py": {
        "test_only_one_update_tool_definition_exists",
    },
    "tests/test_af09_mcp_trace_sink_adapter.py": {
        "test_community_main_injects_env_built_trace_sink",
    },
    "tests/test_af41_serving_boundary.py": {
        "test_af41_cmd_serve_sets_api_and_mcp_ports_before_runtime_import",
        "test_af41_serve_dual_builds_two_uvicorn_servers_with_community_trace",
    },
    "tests/test_amendment_storage_upgrade.py": {
        "test_existing406_conversion_keeps_frozen407_destination",
        "test_failed_verification_never_publishes_partial_copy",
        "test_verified_copy_preserves_all_authoritative_rows_and_invalidates_readiness",
    },
    "tests/test_cli_storage_guidance.py": {
        "test_incompatible_storage_guidance",
    },
    "tests/test_code_traceability_persistence.py": {
        "test_adapter_source_has_no_local_code_acquisition_capability",
    },
    "tests/test_community_cold_start_atomic_publication.py": {
        "test_failed_community_cold_start_publishes_nothing_atomically",
    },
    "tests/test_f16_saas_closure.py": {
        "test_f16_real_core_community_closure_is_terminal",
    },
    "tests/test_kg_power_rest_authorization.py": {
        "test_retired_board_read_is_denied",
    },
    "tests/test_lineage_dependency_graph.py": {
        "test_lineage_scope_batches_every_lineage_seed_and_external_closure",
    },
    "tests/test_r08a_mcp_auth_adapter.py": {
        "test_ts_75846b3a_valid_key_authenticates_without_touching_last_used",
    },
    "tests/test_readiness_schema_upgrade.py": {
        "test_legacy_upgrade_retains405_and_runtime043_requires_explicit_copy",
    },
    "tests/test_reflective_query_adapters.py": {
        "test_community_registry_mcp_real_retrieval_reaches_rejected_terminal",
    },
    "tests/test_skm_spec_dependency_schema.py": {
        "test_global_revision_census_includes_dependency_authority_once",
    },
    "tests/test_storage_upgrade_v043.py": {
        "test_verified_copy_preserves_all_business_rows_and_never_opens_old_database_at_startup",
    },
    "tests/test_test_card_creation_surfaces.py": {
        "test_public_create_enters_planning_once",
    },
    "tests/test_single_agent_spec_execution.py": {
        "test_one_agent_preserves_assessments_and_evidence_through_spec_done",
    },
    "tests/test_native_br_verification_reuse.py": {
        "test_blocking_condition_reuses_one_test_card_and_authenticated_run",
    },
    "tests/test_recovery_materialization_observation.py": {
        "test_recovery_still_discards_observation_after_its_original_deadline",
    },
    "tests/test_skb_b13_policy_governance_use_cases.py": {
        "test_import_export_capabilities_fail_before_uow_access",
    },
    "tests/test_m4_non_public_vector_measurement_driver.py": {
        "test_driver_dependency_check_is_independent_of_cwd_and_pythonpath",
    },
    "tests/test_mcp_host_adapter.py": {
        "test_community_main_builds_mcp_listener_from_community_adapter",
    },
    "tests/test_kg_events_adapter.py": {
        "test_local_reader_does_not_reach_into_core_database_infrastructure",
    },
    "tests/test_kg_events_hub_wiring.py": {
        "test_combined_lifespan_registers_and_shutdowns_kg_events_hub",
    },
    "tests/test_kgd01_wal_only_recovery.py": {
        "test_s6_static_no_new_destructive_main_call_sites",
    },
    "tests/test_hnd2_credential_surface_gate.py": {
        "test_hnd2_credential_surface_gate_blocks_printing_agent_api_key",
        "test_hnd2_credential_surface_gate_real_tree_allows_only_governed_surfaces",
        "test_hnd2_init_requires_primary_delivery_without_recovering_returned_key",
    },
    "tests/test_issue_84_88_regressions.py": {
        "test_acceptance_uses_settings_data_home",
    },
    "tests/test_grafx_projection_active_set.py": {
        "test_the_provider_under_test_is_this_worktree",
    },
    "tests/test_verification_currentness_invalidation.py": {
        "test_edit_restore_identical_semantics_never_revives_proof",
        "test_new_outcomes_preserve_other_bases_including_incomplete_ready_summary",
        "test_spec_delete_recreate_and_edition_return_cannot_restore_old_authority",
    },
    "tests/test_global_discovery_recovery_runtime_composition.py": {
        "test_source_revision_installs_the_exact_closed_trigger_manifest",
    },
    "tests/test_governed_artifact_deletion_persistence.py": {
        "test_deletion_tombstone_participates_in_schema_and_revision_manifests",
    },
    "tests/test_f09_graph_adapters.py": {
        "test_f09_community_owns_graph_ddl_pool_and_concrete_search_adapter",
    },
    "tests/test_frontend_release_version.py": {
        "test_about_version_is_injected_from_authoritative_pyproject",
    },
    "tests/test_global_discovery_recovery_lifespan.py": {
        "test_combined_lifespan_orders_recovery_before_graph_and_database_close",
    },
    "tests/test_execution_contract_integration.py": {
        "test_scopes_persist_and_signed_test_completes_shared_rollup",
    },
    "tests/test_f01_community_orm_ownership.py": {
        "test_community_metadata_matches_complete_current_schema_contract",
    },
    "tests/test_test_scenario_lifecycle.py": {
        "test_done_spec_test_card_can_record_evidence_then_move_done",
        "test_rest_status_endpoint_gate_and_scoped",
        "test_status_allowed_in_progress_blocked_validated_done",
        "test_status_allowed_on_locked_spec_when_scenario_has_executable_test_card",
        "test_status_path_does_not_call_update_spec",
        "test_status_path_preserves_non_target_scenarios",
    },
    "tests/test_evidence_v2_gate_integration.py": {
        "test_failed_test_execution_can_finish_without_claiming_product_passed",
        "test_status_and_whole_spec_paths_reject_same_runtime_false",
    },
    "tests/test_delivery_readiness_rejections.py": {
        "test_selected_test_preserves_unresolved_or_ambiguous_scenario",
    },
    "tests/test_delivery_selection.py": {
        "test_known_scope_change_preserves_history_and_keeps_rollup_readable",
        "test_real_card_report_and_delivery_store_share_manifest_and_gate",
        "test_reopened_spec_projects_old_done_card_as_zero_current_proof",
    },
    "tests/test_delivery_contributions.py": {
        "test_mixed_declarations_persist_and_gate_matches_rollup",
    },
    "tests/test_delivery_readiness_authorization.py": {
        "test_authority_batch_query_count_is_independent_of_card_count",
    },
    "tests/test_delivery_batch.py": {
        "test_native_rest_mcp_batch_replay_and_entry_errors",
    },
    "tests/test_delivery_progress.py": {
        "test_dirty_progress_durable_replay_no_credit_or_version_change",
        "test_rest_and_mcp_share_progress_writer_and_replay",
    },
    "tests/test_native_projection_preparation.py": {
        "test_declared_requirement_links_reach_live_admission",
        "test_live_admission_preserves_source_dates_and_root_metadata",
    },
    "tests/test_task_requirement_link_gate.py": {
        "test_card_start_requires_direct_requirement_link",
        "test_card_start_allows_structured_fr_link",
        "test_card_start_allows_human_card_skip",
        "test_card_start_allows_board_skip",
        "test_missing_gate_key_uses_current_default_and_requires_link",
        "test_card_without_spec_id_is_out_of_scope_for_requirement_gate",
        "test_cross_spec_requirement_link_does_not_satisfy_card_gate",
    },
    "tests/test_validation_gates_unchanged.py": {
        "TestValidationGatesUnchanged.test_submit_spec_validation_has_marker_strings",
        "TestValidationGatesUnchanged.test_versioned_baseline_hashes_are_unchanged",
    },
    "tests/test_completion_authenticated_delivery.py": {
        "test_signed_test_closeout_separates_product_proof_from_projection",
    },
    "tests/test_r5_impl3_qa_role_separation.py": {
        "test_ac8_qa_service_flag_off_same_principal_accepted",
        "test_ac8_spec_qa_service_flag_off_same_principal_accepted",
        "test_ac9_qa_service_flag_on_same_principal_rejected",
        "test_ac9_spec_qa_service_flag_on_same_principal_rejected",
        "test_ac9_ideation_qa_service_flag_on_same_principal_rejected",
        "test_ac9_refinement_qa_service_flag_on_same_principal_rejected",
        "test_ac11_all_active_handlers_reject_same_principal",
        "test_fr8_error_message_contains_remediation",
        "test_rest_card_qa_answer_returns_typed_self_answering_denial",
        "test_mcp_card_qa_answer_returns_typed_self_answering_denial",
    },
    "tests/test_spec_coverage_cancelled_filter.py": {
        "test_execution_readiness_uses_only_effective_test_cards",
    },
    "tests/test_evidence_v2_mcp_boundary.py": {
        "test_execution_use_case_binds_receipt_to_full_scope",
        "test_status_use_case_delegates_to_central_service_write_gate",
        "test_mcp_evidence_adapter_routes_inline_replay_without_filesystem_input",
    },
    "tests/test_card_cross_board_hardening.py": {
        "test_delete_bug_has_no_retired_lane_lookup",
    },
    "tests/test_r01a_mcp_card_uow.py": {
        "test_card_reads_expose_same_subject_version",
        "test_move_tool_forwards_typed_delivery_selection_to_report_writer",
    },
    "tests/test_spec_dependencies_core.py": {
        "test_only_validated_to_in_progress_starts_spec_execution",
    },
    "tests/test_skm_spec_dependency_rest.py": {
        "test_add_remove_and_list_project_closed_dependency_contract",
    },
    "tests/test_kg_mcp_list_cognitive_pending_items.py": {
        "test_exact_permission_denial_short_circuits_before_storage_read",
    },
    "tests/test_kg_query_contract_v1.py": {
        "test_resource_documents_the_same_contract_and_real_reflective_loop",
    },
    "tests/test_routed_board_graph_composition.py": {
        "test_first_reader_join_checkpoints_transparently_when_wal_is_ahead",
    },
    "tests/test_commit_coordinator.py": {
        "test_instructions_drop_manual_serialisation_line", "test_version_pinned_in_pyproject",
    },
    "tests/test_cli_removed_maintenance.py": {
        "test_retired_command_rejected_before_settings_or_dispatch",
        "test_help_retains_product_setup_and_observation",
        "test_installed_launcher_rejects_without_touching_data",
        "test_current_guides_do_not_offer_retired_commands",
    },
    "tests/test_cli_init_lock_capability.py": {"test_init_refuses_live_runtime_before_composition"},
    "tests/test_consolidation_enqueuer_race.py": {"test_legacy_select_then_insert_idiom_is_gone"},
    "tests/test_contextual_code_evidence_guidance.py": {
        "test_canonical_guidance_separates_as_is_evidence_from_to_be_intent",
        "test_greenfield_absence_is_complete_and_earlier_formats_are_rejected",
        "test_removed_classification_is_not_an_operational_instruction",
        "test_effective_projection_and_frozen_spec_rebase_are_explicit",
        "test_workflows_and_tool_docs_carry_the_contextual_contract",
        "test_agent_bootstrap_contains_the_clean_context_safety_summary",
        "test_operational_examples_do_not_teach_legacy_accessible_writes",
    },
    "tests/test_contextual_code_traceability_mcp.py": {"test_mcp_inventory_has_no_legacy_classification_mutation"},
    "tests/test_code_traceability_transport_parity.py": {
        "test_projection_output_parity_covers_every_subject_profile_and_scope",
        "test_ts_comm_10_greenfield_absence_has_real_rest_mcp_parity",
        "test_agent_start_has_rest_mcp_mutation_event_activity_and_error_parity",
        "test_local_rest_keeps_agent_only_start_human_and_returns_typed_403",
        "test_local_rest_rejects_every_other_agent_submission_family",
    },
    "tests/test_degraded_kg_fallback.py": {
        "test_ts_dcf3aadd_kg_rule_exists_graph_state_keyed_kg_health_first",
        "test_ts_47cc9fc7_ac1_check_is_negative_wired",
        "test_ts_13ab47d1_degrade_with_warning_not_a_violation",
        "test_ts_be456c60_ordered_forward_path_and_graph_unavailable_expected",
        "test_ts_bfb501d5_ideations_references_without_duplication",
        "test_ts_f3966e10_non_goal_fences",
        "test_ts_dc56000c_files_remain_valid_resources",
    },
    "tests/test_decision_review.py": {
        "test_independence_unknown_or_same_author", "test_scope_executor_cannot_review_with_enforced_separation",
    },
    "tests/test_default_board_configuration.py": {
        "test_create_board_without_template_uses_defaults_no_snapshot",
        "test_ts_3312f7bd_bootstrap_fallback_no_template_no_error",
    },
    "tests/test_delivery_protocol_guidance.py": {
        "test_documented_composed_handoff_uses_the_native_closed_report_contract",
        "test_documented_test_batch_preserves_independent_associations",
        "test_documented_test_batch_cannot_assert_its_own_verification",
    },
    "tests/test_doc_multivalue_drift_guard.py": {
        "test_ac1_strict_coercion_lines_reconciled", "test_ac2_create_story_has_canonical_footer",
        "test_ac3_link_task_prose_annotated", "test_ac4_legitimate_usages_preserved",
        "test_ac5_guard_is_load_bearing", "test_ac6_production_code_byte_unchanged",
    },
    "tests/test_cli_version.py": {"test_global_version_flag_outputs_version_and_exits_cleanly"},
    "tests/test_mcp_installed_inventory_smoke.py": {
        "test_live_catalog_initialize_tools_list_and_manifest_agree",
        "test_initial_public_footprint_under_unchanged_budget",
    },
    "tests/test_r1_budget_gate.py": {"test_callable_names_and_schema_keys_stable"},
    "tests/test_default_board_config_api.py": {
        "test_mcp_twin_active_versions_and_diff",
        "test_mcp_twin_create_and_activate_version",
        "test_mcp_version_history_uses_bounded_adjacent_pages",
    },
    "tests/test_resource_gate_mcp.py": {"test_resource_gate_mcp_summary_mark_and_clear_na"},
    "tests/test_mcp_copy_architecture_projection.py": {"test_copy_architecture_handler_summary_full_and_unsupported"},
    "tests/test_mcp_rest_parity.py": {"TestDelegationContract.test_architecture_rest_and_mcp_share_core_services"},
    "tests/test_kg_graph_export.py": {"test_s7_surfaces_contract"},
    "tests/test_kg_r1_imp2.py": {
        "test_health_surfaces_mismatch_with_fields_then_clears",
        "test_mismatch_does_not_override_canonical_debt",
    },
    "tests/test_skb_b12_guideline_import_export_use_case.py": {
        "test_metric_import_requires_author_capability_before_adapter_access",
        "test_same_id_changed_import_appends_a_new_revision_without_overwrite",
    },
    "tests/test_kg_relevance_dynamic.py": {
        "test_ts35_response_model_defaults_when_fields_missing",
        "test_ts35_response_model_accepts_populated_new_fields",
        "test_kg_hit_flushed_event_class_registered",
        "test_impl_d_kg_daily_tick_event_class_registered",
    },
    "tests/test_r1_degraded_kg_fallback_gate.py": {
        "test_ts_dd9452a5_spec_done_uses_authoritative_absence_without_health",
    },
    "tests/local_readiness_previous_binary.py": {
        "test_previous_community_binary_refuses_upgraded_copy",
    },
    "tests/test_readiness_projection_worker.py": {
        "test_backfill_after_v401_upgrade_completes_all_scopes_and_three_restarts",
        "test_real_community_lifespan_serves_pending_then_current_on_upgraded_copy",
    },
    "tests/test_r01a_stories_uow.py": {"test_topic_create_list_update_delete"},
    "tests/test_learning_materialization_writer.py": {
        "test_authored_materialization_keeps_birth_and_replays_literal_revision",
        "test_curated_projection_is_preserved_on_replay",
        "test_materializer_preserves_unique_active_bug_identity",
        "test_target_eligibility_is_rechecked_under_writer_fence",
        "test_distinct_authored_create_never_supersedes_same_bug_learning",
        "test_reopened_source_cannot_materialize_old_capture",
        "test_conditional_append_failure_compensates_new_graph_node",
    },
    "tests/test_bug01_a2_confirm_consumability.py": {"test_a2_same_spec_inert_confirmation_rejected_before_persist"},
    "tests/test_card5_worker_snapshot_lifecycle.py": {"test_cancelled_graph_scan_drains_before_lifecycle_and_reraise"},
    "tests/test_c11_mcp_pagination_goldens.py": {
        "test_list_cards_by_status_modes_preserve_semantics_and_total_all",
        "test_list_cards_by_status_include_archived_is_explicit_and_projected",
        "test_list_cards_by_status_rejects_invalid_enum_filters",
    },
    "tests/test_board_governance_critical_context_wiring.py": {
        "test_card_move_resolves_full_context_before_status_mutation",
        "test_guard_disabled_records_decision_without_context_fingerprint",
        "test_full_context_failure_blocks_card_move_before_mutation",
        "test_mcp_spec_evaluation_resolves_full_context_and_appends_evaluation",
        "test_mcp_spec_evaluation_failure_does_not_append_evaluation",
    },
    "tests/test_board_governance_observability.py": {"test_board_setting_change_records_safe_metric_sample"},
    "tests/test_af23_allowed_transitions.py": {"test_mcp_board_context_allows_authorized_non_owner_agent"},
    "tests/test_af24_rest_mcp_parity.py": {"test_af24_residual_inventory_documents_metrics_and_summary_ownership"},
    "tests/test_af33_capstone_conformance.py": {"test_af33_real_tree_capstone_conformance_is_green"},
    "tests/test_af35_s1_service_facades.py": {
        "test_af35_s1_service_facades_have_no_direct_relational_symbols",
        "test_af35_s1_relational_bodies_are_explicit_repository_adapters",
    },
    "tests/test_af41_mcp_runner_ownership.py": {
        "test_af41_core_mcp_server_does_not_import_uvicorn_at_module_load",
        "test_af41_core_mcp_runtime_ownership_gate_passes_real_repo",
        "test_af41_core_manifest_and_lock_do_not_directly_declare_server_runtime",
        "test_af41_boundary_cli_exposes_mcp_runtime_ownership_gate",
    },
    "tests/test_architecture_mcp.py": {
        "test_mcp_add_architecture_rejects_non_excalidraw_diagram_format",
        "test_mcp_get_architecture_schema_exposes_authoring_contract",
        "test_mcp_validate_architecture_payload_rejects_non_excalidraw_diagram_format",
    },
    "tests/test_architecture_repository.py": {"test_create_rejects_non_excalidraw_diagram_format"},
    "tests/test_architecture_rest.py": {"test_rest_rejects_non_excalidraw_diagram_format"},
    "tests/test_bug_flow_doc_reconciliation.py": {"test_bug03_no_rest_twin_of_confirm_coverage"},
    "tests/test_f14_distribution_dependency_ownership.py": {
        "test_core_wheel_imports_in_clean_environment_without_edition_runtimes",
    },
    "tests/test_data_home_identity.py": {
        "test_default_uninitialized_home_fails_before_creating_any_path",
        "test_existing_default_serve_prints_warning_and_identity_before_urls",
        "test_cmd_serve_default_preflight_exits_two_without_lock_or_directory",
        "test_main_run_default_preflight_returns_two_before_lock_or_directory",
    },
    "tests/test_distribution_compatibility.py": {
        "test_mismatched_core_refuses_before_creating_runtime_state",
        "test_matching_installed_pair_is_admitted",
        "test_direct_application_factory_cannot_bypass_pair_check",
    },
    "tests/test_f14_distribution_packaging.py": {
        "test_community_declares_every_runtime_dependency_directly",
        "test_build_script_bootstraps_build_frontend_before_wheels",
        "test_community_wheel_builds_the_local_app_from_declared_metadata",
    },
    "tests/test_release_artifact_gate.py": {"test_ts24_release_harness_freezes_installed_inventory_and_provenance"},
    "tests/test_skb3_semantic_policy_governance_rest.py": {
        "test_rest_metric_code_accepts_exact_core_alphabet_across_inputs",
        "test_rest_metric_code_rejects_values_outside_core_alphabet",
    },
    "tests/test_skb_b13_policy_governance_rest.py": {
        "test_metric_and_priority_storage_boundaries_are_closed_at_rest",
    },
    "tests/test_af16_rebuild_audit_generation.py": {
        "test_af16_kg_health_current_generation_does_not_recreate_tempdir",
        "test_af16_rest_mcp_health_wire_generation_through_artifact_store",
    },
    "tests/test_af21_public_facades.py": {
        "test_ts_72c34282_public_service_facades_import_internals_lazily_only",
    },
    "tests/test_af22_actor_query_scope.py": {
        "test_scope_contract_is_transport_and_persistence_free",
        "test_query_scope_policy_gate_accepts_current_tree",
    },
    "tests/test_f09_graph_neutral_ports.py": {
        "test_f09_public_core_graph_signatures_are_backend_neutral",
        "test_f09_concrete_core_wrappers_are_physically_removed",
        "test_f09_core_schema_contract_contains_no_ddl",
    },
    "tests/test_af41_runtime_dependency_ownership.py": {
        "test_af41_community_lock_tracks_mcp_serving_runtime_as_direct_deps",
        "test_fastmcp2_authlib_contract_excludes_vulnerable_versions",
    },
    "tests/test_architecture_start_transition.py": {
        "test_removing_only_test_card_invalidates_previously_complete_approved_plan",
    },
    "tests/test_permission_namespace_introductions.py": {"test_new_namespace_manifests_are_ordered_and_registered"},
    "tests/test_code_traceability_settings_permissions.py": {"test_code_traceability_permission_generation_is_fail_closed"},
    "tests/test_spec_planning_lint_parity.py": {"test_native_lint_readiness_and_public_promotions"},
    "tests/test_spec_validation_lifecycle_gate.py": {
        "TestStateGuard.test_review_status_rejects_submit", "test_review_status_rejects_submit",
        "test_multiple_submissions_append",
    },
    "tests/test_af04_core_test_suite_import_gate.py": {
        "test_af04_checked_out_core_and_community_modules_win_over_site_packages",
        "test_af04_boundary_gate_import_smoke_does_not_load_community_package",
    },
    "tests/test_af13_kg_scope_auth.py": {
        "test_core_kg_surfaces_do_not_hardcode_local_user",
        "test_mcp_kg_inventory_uses_scope_and_admin_gates",
    },
    "tests/test_native_semantic_admission.py": {
        "test_native_admissibility_preserves_confidence_and_blocking_separation",
        "test_native_admission_refuses_invalid_assessment_before_evidence",
    },
    "tests/test_r02_imp2_storage_bypass_gate_and_ledger.py": {
        "test_occurrence_allowlist_survives_line_shift",
    },
    "tests/test_skb3_semantic_policy_transition_gate.py": {
        "test_registry_preserves_thirteen_live_gate_edges_after_sprint_retirement",
    },
    "tests/test_af03_llm_provider_bridge_cache.py": {
        "test_af03_inventoried_bridges_have_no_local_cache_and_keep_reset_wrapper",
    },
    "tests/test_af33_capstone_community_readiness.py": {
        "test_af33_community_readme_matches_core_capstone_matrix",
        "test_af33_community_readme_mismatch_fails_closed",
        "test_af33_community_adapters_cover_capstone_swap_surfaces",
    },
    "tests/test_conformance_suite_15.py": {"test_anti_singleton_clean_tree_passes"},
    "tests/test_task_reviewer_separation.py": {
        "test_enforce_allows_an_independent_task_reviewer",
        "test_enforce_fails_closed_before_validation_or_status_mutation",
        "test_full_task_context_projects_current_default_decision",
        "test_mcp_enforce_response_projects_action_required_and_remediation",
        "test_mcp_resources_describe_task_reviewer_separation_contract",
        "test_native_executor_alone_cannot_review_and_invalid_history_never_writes",
        "test_new_boards_and_default_template_versions_keep_enforce_default",
        "test_settings_patch_uses_current_creation_default",
        "test_task_decision_evaluates_creator_assignee_and_executor_conflicts",
    },
    "tests/test_task_review_currentness.py": {
        "test_review_rechecks_human_policy_changed_after_board_read",
    },
    "tests/test_executor_reviewer_handoff.py": {
        "test_executor_and_reviewer_handoff_preserves_report_and_grant_boundaries",
    },
    "tests/test_analytics_a3_a4_transport.py": {
        "test_canonical_a3_a4_dtos_keep_every_public_core_field",
    },
    "tests/test_decision_reviews.py": {
        "test_forgery_and_stale_fences_rejected_before_insert",
    },
    "tests/test_af25_docs_truthfulness.py": {
        "test_dockerfile_uses_community_mcp_host_without_patching_core",
    },
    "tests/test_add_business_rule_structured_fr.py": {
        "test_update_api_contract_tr_id_structured_requirement",
        "test_update_decision_tr_id_structured_requirement",
    },
}

MCP_GROUPS = {
    "pulse_project_save": ("link_board_design_system", "unlink_board_design_system", "unlink_guideline_from_board"),
    "pulse_list": (
        "list_my_boards", "list_by_board", "list_cards_by_status", "list_api_contracts",
        "list_test_scenarios", "list_integration_requirements", "list_observability_requirements",
        "list_business_rules", "list_architecture_designs", "list_screen_mockups",
        "list_knowledge",
    ),
    "pulse_read": (
        "get_board", "get_card", "get_ideation", "get_refinement", "get_spec", "list_attachments",
        "get_ideation_context", "get_refinement_context", "get_spec_context", "get_task_context",
        "get_ideation_history", "get_refinement_history", "get_spec_history",
        "get_board_design_system", "get_board_guidelines", "get_card_dependencies",
        "get_design_system", "get_ideation_knowledge", "get_refinement_knowledge",
        "get_spec_knowledge", "get_card_knowledge", "get_architecture_design",
        "get_traceability_report", "get_choice_responses", "list_comments", "list_qa", "get_allowed_transitions",
        "list_spec_dependencies", "get_spec_evaluation", "list_spec_evaluations",
    ),
    "pulse_next": (
        "list_blockers", "get_resource_gate_summary", "get_task_validation",
        "get_spec_validation_cycle",
    ),
    "pulse_discovery_save": (
        "create_story", "update_story", "create_ideation", "update_ideation",
        "create_refinement", "update_refinement",
    ),
    "pulse_spec_save": ("create_spec", "update_spec"),
    "pulse_requirement_save": (
        "add_business_rule", "add_api_contract", "update_spec_api_contract",
        "add_integration_requirement", "add_observability_requirement",
    ),
    "pulse_criterion_save": (),
    "pulse_scenario_save": ("add_test_scenario", "update_test_scenario"),
    "pulse_card_save": ("create_card", "update_card"),
    "pulse_report_progress": ("update_test_scenario_status",),
    "pulse_resource_save": (
        "add_ideation_knowledge", "add_refinement_knowledge", "add_spec_knowledge",
        "add_architecture_design", "update_architecture_design", "add_screen_mockup",
        "update_screen_mockup", "upload_attachment",
    ),
    "pulse_relation_save": (
        "add_card_dependency", "remove_card_dependency", "add_spec_dependency",
        "remove_spec_dependency", "link_story_to_ideation", "link_task",
    ),
    "pulse_decision_save": ("add_decision",),
    "pulse_message_post": (
        "ask", "ask_ideation_choice_question", "ask_refinement_choice_question",
        "ask_spec_choice_question", "answer_question", "answer_ideation_question",
        "answer_refinement_question", "answer_spec_question", "add_comment",
        "add_choice_comment", "respond_to_choice", "update_comment", "delete_comment",
    ),
    "pulse_transition": (
        "move_card", "move_ideation", "move_refinement", "move_spec", "move_story",
        "evaluate_ideation", "submit_spec_evaluation", "submit_spec_validation", "delete_spec_evaluation",
    ),
    "pulse_retire": ("archive_story", "restore_story", "archive_tree", "restore_tree"),
    "pulse_knowledge_search": (),
    "pulse_knowledge_cypher": (),
    "pulse_knowledge_propose": (),
}

# Each removal below is scoped to the command that creates a formal receipt.
# Reads, historic receipts, integrity checks and optional result recording stay.
FORMAL_REMOVALS = {
    "submit_code_investigation_receipt": "R03",
    "submit_implementation_target_execution_receipt": "R03",
}
FORMAL_RECEIPT_REMOVAL_EVIDENCE = "inventory/r5-removal-release-verification.json"
VERIFIED_FORMAL_REMOVALS = frozenset({
    "submit_code_investigation_receipt",
    "submit_implementation_target_execution_receipt",
})

VERIFIED_UI_ONLY_TOOLS = frozenset({
    "get_analytics",
    "create_guideline",
    "create_guideline_revision",
    "list_default_guideline_candidates",
    "update_default_guideline_refs",
})

AMENDMENT_COVERAGE_REST = "POST:/api/v1/boards/{board_id}/amendment-revisions/{amendment_id}/coverage-confirmation"
AMENDMENT_COVERAGE_DELTA = (
    "M02/M07/R08/K17",
    "Expose the existing bound-evidence coverage confirmation in the native Amendment workflow.",
)
RESOURCE_ACTIONS_DELTA = (
    "M02/R08/K09/K17/A1-09",
    "Expose the native source annotation and governed Spec-to-Card resource copy.",
)
ANNOTATE_MOCKUP_REST = "POST:/api/v1/boards/{board_id}/{entity_type}/{entity_id}/screen-mockups/{screen_id}/annotations"
COPY_MOCKUPS_REST = "POST:/api/v1/boards/{board_id}/specs/{spec_id}/cards/{card_id}/copy-mockups"
COPY_ANSWERED_QA_REST = "POST:/api/v1/boards/{board_id}/specs/{spec_id}/cards/{card_id}/copy-answered-qa"
ARCHITECTURE_SCHEMA_REST = "GET:/api/v1/boards/{board_id}/architecture/schema"
KG_DECISION_HISTORY_REST = "GET:/api/v1/kg/boards/{board_id}/decisions/history"
KG_CONSTRAINT_CONTEXT_REST = "GET:/api/v1/kg/boards/{board_id}/constraints/{constraint_id}/context"
KG_ALTERNATIVES_REST = "GET:/api/v1/kg/boards/{board_id}/decisions/{decision_id}/alternatives"
KG_BUG_LEARNINGS_REST = "GET:/api/v1/kg/boards/{board_id}/bug-learnings"
KG_SIMILAR_DECISIONS_REST = "GET:/api/v1/kg/boards/{board_id}/similar"
KG_SUPERSEDENCE_REST = "GET:/api/v1/kg/boards/{board_id}/supersedence/{decision_id}"
KG_TAKEDOWN_REST = "GET:/api/v1/kg/boards/{board_id}/audit/takedown"
KG_GROUNDING_REST = "POST:/api/v1/kg/boards/{board_id}/grounding"
KG_QUERY_FIELD_EVIDENCE = "inventory/r5-knowledge-query-field-parity.json"
KG_QUERY_FIELD_TOOLS = frozenset({
    "kg_explain_constraint", "kg_find_similar_decisions", "kg_get_decision_history",
    "kg_get_learning_from_bugs", "kg_get_supersedence_chain", "kg_list_alternatives",
    "kg_takedown_status", "kg_verify_grounding",
})
KG_QUERY_COMPAT_REST_DELTAS = {
    f"api_routes:community:{KG_SIMILAR_DECISIONS_REST}": (
        "M02/M11/R08/K17",
        "Preserve the original UI response and bind the native positive ranking window and explicitly supplied topic.",
    ),
    f"api_routes:community:{KG_SUPERSEDENCE_REST}": (
        "M02/M11/R08/K17/A1-04",
        "Keep the Decision default and pass the requested graph node type through the native allowlist and traversal.",
    ),
}
KG_JSONLD_EXPORT_REST = "GET:/api/v1/kg/boards/{board_id}/export/jsonld"
KG_RELATED_CONTEXT_REST = "GET:/api/v1/kg/boards/{board_id}/related-context"
KG_REFLECTIVE_REST = "POST:/api/v1/kg/boards/{board_id}/query/reflective"
KG_COGNITIVE_UPDATE_REST = (
    "PATCH:/api/v1/kg/boards/{board_id}/cognitive-pending/generations/{kg_generation_id}/items/{item_id}"
)
KG_AGENT_WORKFLOW_AUTHORITY = "M02/M11/M14/R08/K15/K17"
KG_NATIVE_QUERY_FIELD_EVIDENCE = "inventory/r5-kg-native-query-field-parity.json"
KG_NATIVE_QUERY_REST = {
    "kg_query_natural": (
        "POST:/api/v1/kg/boards/{board_id}/query/natural", "query_natural",
        "Retain the native time window, graph layer, confidence, deadline and response budget.",
        "test_agent_natural_query_preserves_source_time_and_layer",
    ),
    "kg_query_global": (
        "POST:/api/v1/kg/query/global", "query_agent_global",
        "Retain native global digest selection with explicit or all assigned Board scopes and the requested graph layer.",
        "test_agent_global_query_preserves_native_scope_and_layers",
    ),
    "kg_query_cypher": (
        "POST:/api/v1/kg/boards/{board_id}/query/cypher", "query_agent_cypher",
        "Retain the native read-only agent projection, row and payload budgets, and query hit accounting.",
        "test_agent_cypher_preserves_projection_and_read_only_bounds",
    ),
}
KG_COGNITIVE_FIELD_EVIDENCE = "inventory/r5-kg-cognitive-field-parity.json"
KG_COGNITIVE_FIELD_TOOLS = frozenset({
    "kg_clear_cognitive_skip", "kg_evaluate_bug_cognitive_closure", "kg_query_reflective",
    "kg_record_cognitive_skip", "kg_update_cognitive_pending_item",
})
KG_BUG_COGNITIVE_REST = "POST:/api/v1/bugs/{bug_id}/cognitive-closure/evaluate"
KG_BUG_COGNITIVE_DELTA = (
    "M02/M11/M14/R08/K17",
    "Bind the optional native Board selector to the Bug's actual Board and accept nullable evidence before native validation.",
)
AGENT_MENTIONS_REST = "GET:/api/v1/boards/{board_id}/me/mentions"
AGENT_MENTIONS_SEEN_REST = "POST:/api/v1/boards/{board_id}/me/mentions/seen"
AGENT_MENTIONS_SUMMARY_REST = "GET:/api/v1/boards/{board_id}/me/mentions/summary"
AGENT_SELF_PROFILE_READ_REST = "GET:/api/v1/me/agent-profile"
AGENT_SELF_PROFILE_UPDATE_REST = "PATCH:/api/v1/me/agent-profile"
BOARD_ACTIVITY_REST = "GET:/api/v1/boards/{board_id}/activity"
BOARD_METRICS_REST = "GET:/api/v1/boards/{board_id}/analytics/metrics"
BOARD_METRICS_AUTHORITY = "M02/M10/M14/R08/K17"
SPEC_CHILD_REMOVE_REST = "DELETE:/api/v1/boards/{board_id}/specs/{spec_id}/structured-entities/{target_type}/{entity_id}"
SPEC_CHILD_REMOVE_AUTHORITY = "M02/M14/R08/K12/K15/K17"
PROJECT_STRUCTURE_COLLECTION_DELTA = (
    "M02/R08/K12/K15/K17",
    "Bind the REST collection path to the native Project structure operation and replay receipt.",
)
PROJECT_STRUCTURE_COLLECTION_REST_DELTAS = {
    f"api_routes:community:{method}:/api/v1/specs/{{spec_id}}/structured-entities/{{entity_type}}/{{entity_id}}":
        PROJECT_STRUCTURE_COLLECTION_DELTA
    for method in ("PATCH", "POST")
}
AMBIGUITY_ASSESSMENT_REPLAY_DELTA = (
    "M02/R08/K15/K17",
    "Compare exact ambiguity retries with the original receipt input after materializing questions.",
)
AMBIGUITY_ASSESSMENT_REST_DELTAS = {
    f"api_routes:community:POST:/api/v1/{kind}s/{{{kind}_id}}/quality-assessments":
        AMBIGUITY_ASSESSMENT_REPLAY_DELTA
    for kind in ("ideation", "refinement")
}
STRUCTURED_SPEC_FIELD_EVIDENCE = "inventory/r5-structured-spec-assessment-field-parity.json"
STRUCTURED_SPEC_FIELD_TOOLS = frozenset({"record_ambiguity_assessment", "remove_spec_entity", "update_spec_entity"})
COLLABORATION_FIELD_EVIDENCE = "inventory/r5-collaboration-analytics-field-parity.json"
COLLABORATION_FIELD_TOOLS = frozenset({
    "archive_topic", "restore_topic", "convert_stories_to_ideation", "copy_qa_to_card",
    "get_analytics", "list_agents", "list_board_members", "list_snapshots",
})
AGENT_MENTIONS_AUTHORITY = "M02/M14/R08/K15/K17"
AGENT_SELF_PROFILE_AUTHORITY = "M02/M14/R04/R08/K17"
AGENT_ACTIVITY_FIELD_EVIDENCE = "inventory/r5-agent-activity-field-parity.json"
AGENT_ACTIVITY_FIELD_TOOLS = frozenset({
    "get_activity_log", "get_my_profile", "update_my_profile",
    "get_unseen_summary", "list_my_mentions", "mark_as_seen",
})
CONSOLIDATION_AUTHORITY = "M02/M11/M14/R08/K15/K17"
CONSOLIDATION_BASE = "/api/v1/kg/boards/{board_id}/consolidation/sessions"
CONSOLIDATION_FIELD_EVIDENCE = "inventory/r5-consolidation-field-parity.json"
CONSOLIDATION_REST_TEST = (
    "upstream/core/tests/test_r01a_mcp_consolidation_uow.py::"
    "test_rest_consolidation_session_persists_and_hides_foreign_sessions"
)
CONSOLIDATION_REST = {
    "kg_begin_consolidation": (
        "POST", "", "begin_session", "Open an agent-owned session with the native artifact and content hash.",
    ),
    "kg_add_node_candidate": (
        "POST", "/{session_id}/nodes", "add_session_node", "Stage a node with the original candidate rules.",
    ),
    "kg_add_edge_candidate": (
        "POST", "/{session_id}/edges", "add_session_edge", "Stage a public cognitive edge under the native provenance and endpoint rules.",
    ),
    "kg_get_similar_nodes": (
        "GET", "/{session_id}/nodes/{candidate_id}/similar", "get_session_similar_nodes",
        "Preserve candidate-ID-based similarity within a native session.",
    ),
    "kg_propose_reconciliation": (
        "POST", "/{session_id}/reconciliation", "reconcile_session", "Compute and retain the native per-candidate reconciliation hints.",
    ),
    "kg_commit_consolidation": (
        "POST", "/{session_id}/commit", "commit_session", "Commit the graph and relational audit under the native writer fence and compensation.",
    ),
    "kg_abort_consolidation": (
        "POST", "/{session_id}/abort", "abort_session", "Abort an open session before applying its candidates.",
    ),
}
KG_QUERY_AUTHORITY = "M02/M11/R08/K17/A1-04"
KG_COGNITIVE_READINESS_REST = "GET:/api/v1/kg/boards/{board_id}/cognitive-readiness/evaluate"
KG_HEALTH_PROFILE_REST = "GET:/api/v1/kg/health/profile"
KG_COGNITIVE_PENDING_LIST_REST = "GET:/api/v1/kg/boards/{board_id}/cognitive-pending/items"
KG_COGNITIVE_PENDING_LIST_SOURCE = "src/core/kg/cognitive_pending_list.py"
KG_COGNITIVE_PENDING_LIST_DELTA = (
    "M01/M02/M11/R08/K15/K17",
    "Share the native pending-ledger page, validation, safe projection and telemetry with REST.",
)
SPEC_DEPENDENCY_PATH = "/api/v1/boards/{board_id}/specs/{spec_id}/dependencies"
SPEC_DEPENDENCY_REST_TEST = (
    "tests/test_skm_spec_dependency_persistence.py::test_rest_spec_dependency_ledger_matches_native"
)
SPEC_DEPENDENCY_REST_ROUTES = {
    "add_spec_dependency": f"POST:{SPEC_DEPENDENCY_PATH}",
    "list_spec_dependencies": f"GET:{SPEC_DEPENDENCY_PATH}",
    "remove_spec_dependency": f"DELETE:{SPEC_DEPENDENCY_PATH}/{{dependency_id}}",
}
SPEC_DEPENDENCY_REST_ROUTE_IDS = {
    f"api_routes:community:{route}" for route in SPEC_DEPENDENCY_REST_ROUTES.values()
}
CARD_DEPENDENCY_READ_REST = "GET:/api/v1/boards/{board_id}/cards/{card_id}/dependencies"
CARD_DEPENDENCY_READ_TEST = (
    "tests/test_agent_card_dependencies_rest.py::test_agent_card_dependencies_match_native_and_stay_on_assigned_board"
)
ATTACHMENT_UPLOAD_REST = "POST:/api/v1/attachments/{board_id}/{card_id}"
ATTACHMENT_UPLOAD_TEST = (
    "tests/test_r02_imp1_attachment_storage_provider.py::test_attachment_upload_preserves_native_bytes_and_multipart_metadata"
)
KNOWLEDGE_CREATION_REST = {
    f"add_{kind}_knowledge": f"POST:/api/v1/{kind}s/{{{kind}_id}}/knowledge"
    for kind in ("ideation", "refinement", "spec")
}
KNOWLEDGE_CREATION_TEST = (
    "tests/test_lite_mcp_resources.py::test_native_lite_and_rest_preserve_entity_knowledge_and_governance"
)
KNOWLEDGE_DETAIL_TOOLS = {
    f"get_{kind}_knowledge": kind for kind in ("ideation", "refinement", "spec", "card")
}
KNOWLEDGE_DETAIL_TRANSPORT_TEST = "inventory/r5-knowledge-detail-transport-parity.json"
KNOWLEDGE_LIST_TRANSPORT_TEST = "inventory/r5-knowledge-list-and-assignments-transport-parity.json"
CARD_KNOWLEDGE_ASSIGNMENTS_PATH = "/api/v1/cards/{card_id}/knowledge-assignments"
CARD_KNOWLEDGE_ASSIGNMENTS_ROUTES = {
    "get_card_knowledge_propagation": f"GET:{CARD_KNOWLEDGE_ASSIGNMENTS_PATH}",
    "replace_card_knowledge_assignments": f"PUT:{CARD_KNOWLEDGE_ASSIGNMENTS_PATH}",
    "drop_card_knowledge_assignments": f"POST:{CARD_KNOWLEDGE_ASSIGNMENTS_PATH}/drop",
    "refresh_card_knowledge_assignments": f"POST:{CARD_KNOWLEDGE_ASSIGNMENTS_PATH}/refresh",
}
DELIVERY_REST_TRANSPORT_TEST = "inventory/r5-delivery-and-decision-review-transport-parity.json"
DELIVERY_SPEC_PATH = "/api/v1/boards/{board_id}/specs/{spec_id}"
EVIDENCE_ERROR_REST_DELTA = (
    "M02/R08/K17",
    "Point Decision review and Delivery evidence error remediation to the retained Board and Spec scoped REST reads.",
)
DELIVERY_CLOSEOUT_REST_GUIDANCE = (
    "Direct typed Delivery closeout refusals to the retained scoped REST readiness or Card read."
)
DELIVERY_READINESS_RETRY_GUIDANCE = (
    "Use the retained scoped REST read for readiness error recovery, preserving valid filters and dropping stale paging state."
)
DELIVERY_RESUME_REST_GUIDANCE = (
    "Project Card resume follow-up actions to retained REST reads and public pulse_read within the native response budget."
)
DELIVERY_READINESS_REST_ACTIONS = (
    "M02/R08/K17",
    "Expose retained REST actions in the readiness summary and issue detail without changing native admission or paging.",
)
DELIVERY_REST_ROUTES = {
    "get_delivery_evidence": f"GET:{DELIVERY_SPEC_PATH}/delivery-evidence",
    "record_delivery_evidence": "POST:/api/v1/boards/{board_id}/cards/{card_id}/specs/{spec_id}/delivery-evidence",
    "get_delivery_readiness_summary": f"GET:{DELIVERY_SPEC_PATH}/delivery-readiness-summary",
    "get_persisted_delivery_readiness": f"GET:{DELIVERY_SPEC_PATH}/delivery-readiness-projection",
    "requeue_persisted_delivery_readiness": f"POST:{DELIVERY_SPEC_PATH}/readiness/requeue",
    "get_decision_reviews": f"GET:{DELIVERY_SPEC_PATH}/decision-reviews",
    "record_decision_reviews": f"POST:{DELIVERY_SPEC_PATH}/decision-reviews",
}
DISCOVERY_DETAIL_REST = {
    f"get_{kind}": f"GET:/api/v1/{kind}s/{{{kind}_id}}"
    for kind in ("ideation", "refinement")
}
DISCOVERY_DETAIL_TEST = "tests/test_lite_mcp_discovery.py::test_discovery_authoring_uses_native_records_scope_and_revisions"
AUTHORING_RETIREMENT_EVIDENCE = "inventory/r5-authoring-retirement-transport-parity.json"
AUTHORING_RETIREMENT_ROUTES = {
    "create_story": "POST:/api/v1/boards/{board_id}/stories",
    "update_story": "PATCH:/api/v1/stories/{story_id}",
    "create_ideation": "POST:/api/v1/boards/{board_id}/ideations",
    "update_ideation": "PATCH:/api/v1/ideations/{ideation_id}",
    "create_refinement": "POST:/api/v1/ideations/{ideation_id}/refinements",
    "update_refinement": "PATCH:/api/v1/refinements/{refinement_id}",
    "create_spec": "POST:/api/v1/boards/{board_id}/specs",
    "update_spec": "PATCH:/api/v1/specs/{spec_id}",
    "link_story_to_ideation": "POST:/api/v1/stories/{story_id}/ideations",
    "archive_story": "DELETE:/api/v1/stories/{story_id}",
    "restore_story": "POST:/api/v1/stories/{story_id}/restore",
    "archive_tree": "POST:/api/v1/boards/{board_id}/archive/{entity_type}/{entity_id}",
    "restore_tree": "POST:/api/v1/boards/{board_id}/restore/{entity_type}/{entity_id}",
}
SPEC_CHILD_AUTHORING_EVIDENCE = "inventory/r5-spec-child-authoring-transport-parity.json"
SPEC_CHILD_AUTHORING_TOOLS = {
    "add_business_rule", "add_api_contract", "update_spec_api_contract",
    "add_integration_requirement", "add_observability_requirement",
    "add_test_scenario", "update_test_scenario", "add_decision",
}
CONVERSATION_EVIDENCE = "inventory/r5-conversation-transport-parity.json"
CONVERSATION_TOOLS = {
    "ask", "ask_ideation_choice_question", "ask_refinement_choice_question", "ask_spec_choice_question",
    "answer_question", "answer_ideation_question", "answer_refinement_question", "answer_spec_question",
    "add_comment", "add_choice_comment", "respond_to_choice", "get_choice_responses", "list_comments", "list_qa",
}
ARCHITECTURE_MOCKUP_FIELD_EVIDENCE = "inventory/r5-architecture-mockup-field-parity.json"
ARCHITECTURE_MOCKUP_FIELD_TOOLS = {
    "add_architecture_design", "update_architecture_design", "delete_architecture_design",
    "get_architecture_design", "list_architecture_designs", "get_architecture_design_schema",
    "validate_architecture_design_payload", "list_architecture_propagation_report",
    "import_excalidraw_architecture_diagram", "dump_architecture_diagram",
    "add_screen_mockup", "update_screen_mockup", "list_screen_mockups", "delete_screen_mockup",
    "annotate_mockup", "copy_mockups_to_card",
}
GUIDELINE_FIELD_EVIDENCE = "inventory/r5-guideline-field-parity.json"
WAIVER_REST_CONTRACT_EVIDENCE = "inventory/r5-waiver-rest-contract-verification.json"
GUIDELINE_FIELD_TOOLS = {
    "create_guideline", "list_guidelines", "get_board_guidelines", "create_guideline_revision",
    "list_guideline_revisions", "get_guideline_revision", "preview_guideline_impact", "get_guideline_impact",
    "list_guideline_impact_items", "adopt_guideline_revision", "retire_guideline", "unlink_guideline_from_board",
    "list_default_guideline_candidates", "update_default_guideline_refs", "record_semantic_guideline_assessment_v2",
    "list_semantic_guideline_assessments", "get_current_semantic_guideline_assessment",
    "get_semantic_guideline_assessment", "list_semantic_guideline_findings", "list_semantic_guideline_waivers",
    "get_semantic_guideline_waiver", "list_semantic_guideline_waiver_events", "request_semantic_guideline_waiver",
    "review_semantic_guideline_waiver", "revalidate_semantic_guideline_waiver", "revoke_semantic_guideline_waiver",
}
CARD_AUTHORING_EVIDENCE = "inventory/r5-card-authoring-field-parity.json"
CARD_AUTHORING_TOOLS = {"create_card", "update_card", "add_card_dependency", "remove_card_dependency"}
EXECUTION_FIELD_EVIDENCE = "inventory/r5-execution-and-quality-field-parity.json"
EXECUTION_FIELD_TOOLS = {
    "submit_spec_validation", "get_task_conclusions", "delete_test_scenario", "resolve_bug_regression_scenarios",
    "get_current_quality_assessment", "list_quality_assessments", "list_quality_findings",
}
CODE_TRACEABILITY_TRANSPORT_EVIDENCE = "inventory/r5-code-traceability-transport-crosswalk.json"
CODE_TRACEABILITY_FIELD_EVIDENCE = "inventory/r5-code-traceability-field-parity.json"
PLANNING_FIELD_EVIDENCE = "inventory/r5-planning-derivation-field-parity.json"
PLANNING_FIELD_TOOLS = {
    "create_amendment_revision", "list_amendment_revisions", "get_amendment_revision",
    "associate_amendment_revision_artifacts", "transition_amendment_revision", "confirm_amendment_coverage",
    "append_research_decision", "list_research_decisions", "derive_spec_from_ideation", "derive_spec_from_refinement",
}
PLANNING_COMPAT_REST_DELTAS = {
    "api_routes:community:GET:/api/v1/refinements/{refinement_id}/research-decisions": (
        "M02/R08/K17/A1-04", "Retain native cursor pagination as an opt-in read of the immutable decision ledger.",
    ),
    "api_routes:community:POST:/api/v1/refinements/{refinement_id}/research-decisions": (
        "M02/R08/K17/A1-04", "Accept the explicit native Refinement version fence on append and supersedence.",
    ),
    **{
        f"api_routes:community:POST:/api/v1/{parent}s/{{{parent}_id}}/derive-spec": (
            "M02/R08/K09/K17/A1-10", "Expose the native mockup and architecture selection and propagation mode.",
        )
        for parent in ("ideation", "refinement")
    },
}
GUIDELINE_COMPAT_REST_DELTAS = {
    "api_routes:community:POST:/api/v1/boards/{board_id}/guidelines/{guideline_id}/retire": (
        "M02/R08/A1-12", "Allow omission of retirement_id and issue the original deterministic MCP identity.",
    ),
}
LITE_FILE_DELTAS = {
    "frontend/scripts/build-mermaid-assets.mjs": (
        "", "M01/A1-10/A65", "Build the packaged Mermaid parser and preview before producing the frontend wheel assets.",
    ),
    "frontend/scripts/mermaid-parser-encoding.mjs": (
        "", "M01/A1-10", "Encode the embedded Mermaid parser for syntax validation in the installed distribution.",
    ),
    "frontend/scripts/mermaid-parser-entry.mjs": (
        "", "M01/A1-10", "Expose authored Mermaid syntax validation in the generated parser bundle.",
    ),
    "frontend/scripts/mermaid-preview-entry.mjs": (
        "", "M01/A1-10", "Bundle the Mermaid preview used by the retained architecture Resources interface.",
    ),
    "frontend/tests/canvas/architecture-keyboard.spec.ts": (
        "", "K01/A1-10/A62", "Verify keyboard navigation on the retained architecture canvas.",
    ),
    "frontend/tests/e2e/installed-code-evidence.spec.ts": (
        "", "M02/R08/K17/A1-04", "Exercise retained code evidence authoring and linking on the installed frontend and REST API.",
    ),
    "frontend/tests/e2e/installed-delivery-gates.spec.ts": (
        "", "M05/M08/A1-05/A1-07/A16", "Exercise effective delivery gates and their reasons on the installed frontend.",
    ),
    "frontend/tests/e2e/installed-knowledge-resources.spec.ts": (
        "", "M11/A1-08", "Exercise the retained Knowledge and attachment workflows on the installed frontend.",
    ),
    "frontend/tests/e2e/installed-scope-progress.spec.ts": (
        "", "M05/A1-05", "Exercise installation-time delivery progress displays for retained Spec and Card views.",
    ),
    "src/core/application/board_policy.py": (
        "resolve_board_governance", "M01/M08/K06/K15",
        "Share native Board settings normalization and effective governance at the application boundary.",
    ),
    "src/core/domain/scope_progress.py": (
        "project_scope_progress", "M05/M06/M07/A1-05/A1-07",
        "Project independent implementation and validation from active scope, authored criteria and current scenario results.",
    ),
    "src/core/domain/story_permissions.py": (
        "story_move_permission, story_update_permissions, topic_update_permissions", "M01/M14/K15/K17",
        "Place native Story and Topic state and field permission rules in the shared domain boundary.",
    ),
    "src/core/kg/cognitive_pending_update.py": (
        "update_agent_cognitive_pending_item", "M01/M02/M11/R08/K15/K17",
        "Share native validation and persistence for cognitive pending updates with the retained REST destination.",
    ),
    "src/core/kg/consolidation_transaction.py": (
        "commit_consolidation_transaction", "M01/M02/M11/R08/K15/K17",
        "Share native consolidation commit, hold and compensation across the retained transports.",
    ),
    "src/core/kg/reflective_query.py": (
        "execute_reflective_query", "M01/M02/M11/R08/K17",
        "Share bounded native reflective graph queries with the REST destination for the retired MCP tool.",
    ),
    "src/core/mcp/history_projection.py": (
        "project_history_page", "M01/M02/M09/K15",
        "Project native revision pages for aggregate MCP reads while retaining history ordering and pagination.",
    ),
    "src/core/services/architecture_mermaid.py": (
        "require_mermaid_text, mermaid_syntax_issues", "M01/A1-10/A65",
        "Validate newly authored Mermaid diagram text using the embedded parser.",
    ),
    "src/core/services/lite_completion.py": (
        "require_lite_completion, lite_bug_regression_ready", "M05/M07/M08/A1-05/A1-07",
        "Resolve completion and Bug regression from current authored scope and persisted result heads.",
    ),
    "src/core/services/mermaid_parser.js": (
        "", "M01/A1-10/A65", "Ship the generated Mermaid parser used by the installed syntax validator.",
    ),
    **{
        f"src/pulse_lite/adapters/format{version}_schema.json.gz": (
            "", "M12/A66", f"Fingerprint SQLite format {version} before an explicit upgrade on a disposable copy.",
        )
        for version in (408, 409, 410)
    },
    "src/pulse_lite/adapters/lite_home_backup.py": (
        "create_home_backup, restore_home_backup", "M12/A64/A66/A67",
        "Capture and restore stopped Lite homes with verified file digests and explicit destinations.",
    ),
    "src/pulse_lite/adapters/lite_operational_resources.py": (
        "operational_resources, read_operational_resource, register_operational_resources", "M02/M13/A43",
        "Register the eight versioned MCP resources and expose the matching read fallback.",
    ),
    "src/pulse_lite/adapters/lite_progress_storage_upgrade.py": (
        "upgrade_lite_progress_copy", "M05/M07/M12/A66",
        "Upgrade supported SQLite formats for progress and corrective work on an explicit copy.",
    ),
    "src/pulse_lite/adapters/sqlalchemy_board_overview.py": (
        "CommunityBoardOverviewStore", "M01/M02/M09/K15/K17",
        "Read native Board counts and bounded entity previews for aggregate MCP context.",
    ),
    "src/pulse_lite/adapters/sqlalchemy_lite_knowledge.py": (
        "CommunityLiteKnowledgeStore", "M02/M11/K15/A1-08",
        "Persist Lite Knowledge proposals through native Board-scoped proposal records.",
    ),
    "src/pulse_lite/api/board_activity.py": (
        "get_board_activity", "M02/M14/R08/K15/K17",
        "Expose the native Board activity history and its filters to permitted REST callers.",
    ),
    "src/pulse_lite/api/kg_agent_workflows.py": (
        "", "M02/M11/M14/R08/K17",
        "Keep native Knowledge Graph queries and cognitive pending actions reachable through assigned-Board REST routes.",
    ),
    "src/pulse_lite/api/kg_consolidation.py": (
        "begin_session, commit_session", "M02/M11/M14/R08/K15/K17",
        "Expose the original agent consolidation session lifecycle through assigned-Board REST routes.",
    ),
    "src/pulse_lite/api/resource_actions.py": (
        "append_screen_mockup_annotation, copy_spec_mockups_to_card, copy_answered_spec_qa_to_card",
        "M02/R08/K12/K17/A1-08/A1-09",
        "Expose native mockup annotations and Spec context copies through retained REST workflows.",
    ),
    "src/pulse_lite/api/scope_progress.py": (
        "get_board_scope_progress, get_scope_progress", "M05/M09/A1-05/A16",
        "Expose current Board and Spec progress and gate diagnostics to the retained frontend.",
    ),
    "src/pulse_lite/inbound/code_evidence_remediation.py": (
        "spec_evidence_remediation, project_spec_code_traceability_error", "M02/M08/R08/K17/A1-04",
        "Point native Code Evidence refusals to callable Lite actions while preserving the original gate reasons.",
    ),
    "src/pulse_lite/inbound/lite_mcp_context.py": (
        "effective_board_policy, read_board_context", "M02/M09/K06",
        "Read effective Board settings, Guideline revisions and Design System references from a bounded native snapshot.",
    ),
    "src/pulse_lite/inbound/lite_mcp_corrections.py": (
        "save_correction", "M02/M07/K11/K15",
        "Create explicit corrective work and its relation while preserving the original Bug history and ownership.",
    ),
    "src/pulse_lite/inbound/lite_mcp_knowledge.py": (
        "search_knowledge", "M02/M11/R08/A1-08",
        "Search native graph and resource representations through the Lite MCP catalog.",
    ),
    "src/pulse_lite/inbound/lite_mcp_knowledge_proposals.py": (
        "propose_knowledge, read_knowledge_proposal", "M02/M11/K15/A1-08",
        "Author and read versioned Knowledge proposals with checked Board-local source references.",
    ),
    "src/pulse_lite/inbound/lite_mcp_projects.py": (
        "read_project, save_project", "M02/M09/M14/K06/K15/K16",
        "Run project administration through native Board settings and the Lite mutation boundary.",
    ),
    **{
        f"src/pulse_lite/resources/lite/{filename}": ("", "M02/M13/A43", description)
        for filename, description in {
            "bootstrap.md": "Document the initial Lite session, catalog discovery and required context reads.",
            "discovery.md": "Document Lite Story, Ideation, Refinement and discovery actions.",
            "execution.md": "Document task execution, explicit results and validation in the Lite workflow.",
            "knowledge.md": "Document native Knowledge searches and Board-scoped proposals.",
            "manifest.json": "Declare the eight operational resource IDs, versions, URI mappings and hashes.",
            "progress.md": "Document progress measurements, pending work and explicit validation.",
            "project-resources.md": "Document native project resources, context and authoring destinations.",
            "recovery.md": "Document Lite error recovery and retry guidance for the public MCP actions.",
            "specification.md": "Document the Spec lifecycle, authoring and validation operations.",
        }.items()
    },
    "src/pulse_lite/inbound/readiness_rest_actions.py": (
        "project_readiness_actions", *DELIVERY_READINESS_REST_ACTIONS,
    ),
    "src/pulse_lite/delivery_resume_budget.py": (
        "bound_card_resume", "M01/M02/R08/K15/K17",
        "Reuse the native manifest truncation before and after REST follow-up projection without shortening progress pages.",
    ),
    "scripts/lite_plan_contracts.py": (
        "generate, lite_gate_result_schema", "M02/A03/A43/A92",
        "Regenerate published tool contracts with typed gate origins and verify the versioned schemas without rewriting them.",
    ),
    "src/core/application/lite_scope_progress.py": (
        "evaluate_completion", "M05/M08/K15/A1-05/A1-07",
        "Let advisory delivery accept completion of a Test Card with a current failed result while keeping that result pending in validation progress.",
    ),
    "src/core/mcp/entity_context.py": (
        "read_native_card_context, read_native_ideation_context, read_native_refinement_context, read_native_spec_context",
        "M01/M02/M09/K11/K12/K17",
        "Share the native entity context and gate projections through the Core MCP package without importing its private server.",
    ),
    "src/core/mcp/entity_projection.py": (
        "native_board_page_command, project_native_board_page, project_native_card_detail, project_native_spec_detail",
        "M01/M02/K11/K12/K17",
        "Share the existing Board, Card and Spec list and detail projections across transports.",
    ),
    "src/pulse_lite/inbound/lite_mcp_list.py": (
        "list_native_cards, list_native_board_entities, list_native_spec_children", "M01/M02/K11/K12/K17",
        "Use the public Core projections for retained Board, Card and Spec collection reads.",
    ),
    "src/pulse_lite/inbound/lite_mcp_read.py": (
        "read_board_overview, read_card_detail, read_spec_detail, read_allowed_transitions", "M01/M02/M09/K11/K12/K17",
        "Use the public Core projections for retained reads and direct agents to the Lite Spec gate operations.",
    ),
    "src/pulse_lite/inbound/lite_mcp_planning_context.py": (
        "read_entity_context", "M01/M02/M09/K11/K12/K17",
        "Call the shared native entity context projections over the existing Lite read transaction.",
    ),
    "src/pulse_lite/inbound/lite_mcp_discovery.py": (
        "save_discovery", "M02/M14/K15/A46/A47",
        "Check current discovery and parent read access before replaying a saved response.",
    ),
    "tests/test_lite_mcp_projects.py": (
        "test_project_save_is_atomic_and_shares_native_board_state", "M02/M14/K15/A46/A47",
        "Verify that distinct edits at the same Board revision produce one committed receipt and one conflict.",
    ),
    "tests/test_lite_mcp_discovery.py": (
        "test_discovery_authoring_uses_native_records_scope_and_revisions", "M02/M14/K15/A46/A47",
        "Verify discovery and Story link replay visibility and the single committed edit at a shared revision.",
    ),
    "src/pulse_lite/inbound/lite_mcp_relation.py": (
        "save_relation, _link_discovery", "M01/M02/M14/K04/K15/A46",
        "Preserve native dependency audit identity and check Story and Ideation read access on link replay.",
    ),
    "frontend/tests/e2e/installed-lineage.spec.ts": (
        "expectDialogControlReachable, expectNoOverlap", "K03/K13/A1-11/A13/A62",
        "Verify narrow graph controls, unobstructed legends, and keyboard navigation in both dialog layouts.",
    ),
    "scripts/run_lite_lineage_pair.py": (
        "verify", "K03/K13/A1-11/A13/A62",
        "Run the responsive lineage regression on the installed Lite bundle alongside the paired native lineage suite.",
    ),
    "scripts/lite_baseline_matrix.py": (
        "build_matrix, write_matrix", "M01/A03/A04/A68/A92",
        "Generate authoritative classifications and preserve declared addendum evidence when rebuilding the coverage index.",
    ),
    "scripts/verify_lite_file_delta.py": (
        "verify, main", "M01/A04/A92",
        "Audit pinned Git modes and blobs and fail CI on unreviewed KEEP changes, namespace changes, missing MODIFY files, unreviewed Analytics changes or stale reviews.",
    ),
    "scripts/audit_lite_declarations.py": (
        "audit, main", "M01/A03/A04/A68/A92",
        "Replay pinned domain and gate declarations and reject changes on KEEP entries.",
    ),
    "scripts/lite_baseline_ui.mjs": (
        "", "M01/A02/A03/A04/A68/A92",
        "Inventory the pinned frontend declarations with verified SPA routes and SDLC tab entry points.",
    ),
    "scripts/lite_ui_navigation.mjs": (
        "navigationEntries", "M01/A02/A03/A04/A68/A92",
        "Derive the SPA route paths, history bindings and SDLC tab destinations from tagged frontend syntax.",
    ),
    "scripts/lite_ui_symbols.mjs": (
        "topLevelSymbols, declarationSignature", "M01/A02/A03/A04/A68/A92",
        "Share frontend declaration identities and compare declaration syntax, exports and binding kinds.",
    ),
    "scripts/verify_lite_ui_declarations.mjs": (
        "", "M01/A03/A04/A68/A92",
        "Reject changes to named KEEP declarations and pinned route or SDLC tab bindings.",
    ),
    "scripts/verify_lite_frontend_resources.mjs": (
        "", "M01/A03/A04/A68/A92",
        "Verify packaged KEEP diagram modules after resolving generated chunk names and compare the committed evidence.",
    ),
    "scripts/verify_lite_frontend_inventory.py": (
        "verify_frontend_inventory", "M01/A02/A03/A04/A68/A92",
        "Regenerate the tagged frontend catalogs and reject missing or changed declarations, tests, or API references in CI.",
    ),
    "scripts/measure_lite_ui_bundle.mjs": (
        "", "M01/A02/A03/A04/A68/A92",
        "Measure source module membership, rendered exports and final asset hashes in the Vite production bundle.",
    ),
    "scripts/compare_lite_rest_contracts.py": (
        "compare", "M01/A02/A03/A04/A68/A92",
        "Compare dereferenced wire contracts from the tagged and installed OpenAPI documents against the route matrix.",
    ),
    "scripts/run_lite_pinned_acceptance.py": (
        "main, ScenarioRuns", "M01/A03/A68/A92",
        "Run the pinned acceptance selectors against the monorepo and retain per-scenario test reports.",
    ),
    "scripts/verify_lite_inventory.py": (
        "verify", "M01/A03/A04/A68/A92",
        "Verify matrix and inventory consistency, including required addendum and gate evidence links.",
    ),
    "scripts/verify_lite_standard_qualification.py": (
        "reconcile, main", "M01/A03/A68/A92",
        "Match terminal JUnit observations to the frozen standard test collection and verify replay provenance.",
    ),
    "scripts/lite_sdlc_transition_census.py": (
        "transition_census", "M03/M04/M08/A02/A03/A04/A68/A92",
        "Compare the pinned SDLC registry to the Lite transition contracts and verify authorized additions.",
    ),
    "scripts/lite_operational_gate_inventory.py": (
        "operational_gate_rows, operational_gate_sources", "M08/A02/A03/A04/A16/A68/A92",
        "Bind native operational gate declarations to the pinned Board defaults, UI and test evidence.",
    ),
    "scripts/lite_native_gate_inventory.py": (
        "native_gate_rows", "M08/A02/A03/A16/A68/A92",
        "Replay normalized gate names against the tagged policy, service, UI and test declarations.",
    ),
    "scripts/verify_lite_offline_install.py": (
        "verify, main", "M01/R07/M12/A03/A67/A68/A92",
        "Qualify the unified wheel and its locked runtime in an isolated offline install.",
    ),
    "scripts/verify_lite_board_settings_runtime.py": (
        "exercise", "K06/M08/A15/A16/A68",
        "Verify that all pinned Board Settings fields survive REST writes and restart in the installed application.",
    ),
    "scripts/verify_lite_receipt_revocation_keyboard.py": (
        "verify_receipt_revocation_keyboard", "M01/A03/A62/A68",
        "Check paired installed evidence for receipt keyboard navigation and retain the inherited focus gap.",
    ),
    "scripts/verify_lite_release_config.py": (
        "verify_release_config", "M01/R07/A04/A68/A92",
        "Check the pinned runtime lock, container smoke failure propagation, and Compose storage isolation.",
    ),
    "scripts/verify_lite_overlap_policy_restart.py": (
        "main", "K06/M08/A16/A68/A1-07",
        "Verify the persisted parallel-overlap decision and its release after a peer is paused on the installed wheel.",
    ),
    "src/pulse_lite/adapters/sqlalchemy_lite_progress.py": (
        "thread_records, recall_progress", "M02/M05/R08/K12/K15/K17",
        "Read stored timestamps for conversation revisions and recover the original Spec binding of a committed progress receipt.",
    ),
    "src/pulse_lite/inbound/lite_mcp_messages.py": (
        "read_thread, read_choice_comment, post_message", "M02/M14/R08/K12/K15/K17",
        "Bind native Q&A filters and choice comments to Lite reads and apply thread access checks to receipt replay.",
    ),
    "tests/test_lite_mcp_messages.py": (
        "test_native_message_threads_across_rest_and_lite_mcp", "M02/M14/K15/A46/A47",
        "Verify exact conversation replay with current read access and reject a competing edit at the same thread revision.",
    ),
    "src/pulse_lite/inbound/lite_mcp_retire.py": (
        "retire_work", "M02/M03/M14/R08/K05/K15/K17",
        "Dispatch native archive restoration and check current target visibility before returning a receipt.",
    ),
    "src/pulse_lite/inbound/lite_mcp_cards.py": (
        "save_card, save_card_dependency", "M02/M14/K15/A46/A47",
        "Check current Card, Spec and diagnostic read access before replaying saved responses. "
        "Preserve native Test Card scenario-limit facts on rejected creates and edits.",
    ),
    "src/pulse_lite/inbound/lite_mcp_specs.py": (
        "save_spec", "M02/M14/K15/A46/A47",
        "Check current Spec, source and diagnostic access before replaying a saved Spec and validation summary. Return a typed scenario identity conflict from the native writer.",
    ),
    "tests/test_lite_mcp_cards.py": (
        "test_card_save_uses_native_cards_dependencies_and_revisions", "M02/M14/K15/A46/A47",
        "Verify replay visibility, the single committed Card edit at a shared revision and typed scenario-limit rejection.",
    ),
    "tests/test_lite_mcp_specs.py": (
        "test_spec_save_preserves_native_authoring_and_snapshot_fences", "M02/M14/K15/A46/A47",
        "Verify replay visibility, the single committed Spec response for edits sharing a revision and atomic scenario identity conflicts across REST and MCP.",
    ),
    "tests/test_lite_mcp_retire.py": (
        "test_retire_uses_native_archives_revisions_and_move_gates", "M02/M14/K15/A46/A47",
        "Verify current target visibility on archive retry and a single winner between archive writes sharing a revision.",
    ),
    "src/pulse_lite/inbound/lite_mcp_traceability.py": (
        "read_traceability", "M02/R08/K05/K15/K17/A1-11",
        "Expose the native SDLC report and four bounded traceability queries under the same Lite read operation.",
    ),
    "src/pulse_lite/inbound/lite_mcp_access.py": (
        "_BOARD_OPERATIONS", "M02/M09/M14/R08/K05/K17/A16",
        "Bind native related-context, Bug learning, amendment, Guideline assessment and waiver reads to the local Board grant.",
    ),
    "tests/test_lite_task_link_transport.py": (
        "test_task_spec_link_version_permissions_and_single_receipt, test_task_scenario_link_cap_keeps_native_error_details",
        "M02/M14/R08/K15/A46/A47",
        "Verify retained task link permissions, exact replay, one committed receipt and REST/MCP scenario-limit errors.",
    ),
    "src/pulse_lite/inbound/lite_mcp_task_links.py": (
        "link_task", "M02/M14/R08/K15/K17/A46",
        "Bind nine native Card traceability targets and check current read access on replay. "
        "Preserve native Test Card scenario-limit facts on rejected links.",
    ),
    "src/pulse_lite/inbound/lite_mcp_spec_children.py": (
        "_requirement, _scenario, _decision", "M02/R08/K05/K15/K17/A1-04",
        "Preserve native saturation, structured changes, scenario evidence invalidation and Decision totals in Lite receipts.",
    ),
    "src/pulse_lite/inbound/lite_mcp_transition.py": (
        "save_transition, _apply_move, _submit_validation", "M02/M08/M09/M14/R08/K15/K17",
        "Recover lifecycle receipts with current access to the saved reference gate, classify reused native validation keys, preserve the full-context denial audit and retain the native Checklist cause on Spec rejection. Reauthorize validation and decomposition read access through the native receipt rule.",
    ),
    "src/pulse_lite/inbound/lite_mcp_spec_evaluations.py": (
        "save_spec_evaluation", "M08/K15",
        "Record a native full-context denial after rolling back the evaluation transaction.",
    ),
    "tests/test_lite_lifecycle_transition_transport.py": (
        "test_lite_lifecycle_moves_share_current_rest_state", "M08/K15/A03/A04/A16",
        "Verify durable typed context denial, rollback, and authorized retry with the same request.",
    ),
    "tests/test_lite_mcp_spec_evaluations.py": (
        "test_public_spec_evaluations_preserve_authorship_and_native_history", "M02/M14/K15/A46/A47",
        "Verify read-authorized evaluation replay and a single committed response for simultaneous writes on the same revision.",
    ),
    "tests/test_lite_completion.py": (
        "test_lite_completion_uses_current_scope_for_rest_and_mcp", "M02/M08/M09/M14/K15/A16/A46/A47",
        "Verify unavailable Draft transitions, Spec gate remediation through the public operations, admission by the authorized author, exact lifecycle retries and current read permission for any returned decomposition.",
    ),
    "tests/test_lite_mcp_allowed_transitions.py": (
        "test_lite_transition_discovery_preserves_registry_scope_and_policy", "M02/M09/K15/K17",
        "Verify Lite guidance is added to the Spec validation explanation while preserving the native transition result and access rules.",
    ),
    "src/pulse_lite/inbound/lite_mcp_progress.py": (
        "next_progress, _guide, report_progress, read_scope_progress", "M02/M05/M09/R08/K15/K17/A16",
        "Project native gate explanations, origins and effective requirements with Lite operations and the scoped REST read. "
        "Show authorized relational reference gate metadata. Preserve planning revisions and replay progress with the original Spec and reference context read fences. Recommend an admitted Done edge first.",
    ),
    "tests/test_lite_mcp_progress.py": (
        "test_report_commits_the_same_guide_as_next_and_preserves_scope", "M05/K15/A46/A47",
        "Exercise exact progress replay after native REST unlink and relink, including typed collisions and current permissions.",
    ),
    "src/pulse_lite/inbound/lite_mcp_errors.py": (
        "LiteToolError, full_context_denial, spec_gate_remediation, public_transition_blocker, card_policy_rejection, spec_checklist_rejection",
        "M02/M08/M09/K09/K15/K17/A1-08/A46",
        "Preserve native Knowledge, critical-context, Test Card scenario-limit and Spec Checklist errors and share actionable Spec gate guidance.",
    ),
    "src/pulse_lite/adapters/lite_mcp_host.py": (
        "_LiteTool, _read, _list, build_lite_mcp_host", "M02/M09/R08/K08/K09/K12/K15/K17/A1-08/A1-14",
        "Preserve the native Knowledge governance rejection and field issues in Lite MCP. "
        "Dispatch scoped Design System catalog, Spec evaluations, allowed transitions and native Card and planning contexts through pulse_read. "
        "Expose bounded native change history in pulse_read. "
        "Expose native Board overview counts and bounded collection previews in pulse_read. "
        "Expose native Knowledge detail for Ideations, Refinements, Specs and Cards in pulse_read. "
        "Expose native Spec detail and its effective coverage policy through pulse_read. "
        "Dispatch native Board entities, Cards and Spec collections through the paginated Lite list. "
        "Page the native metadata-only Knowledge projection through pulse_list. "
        "Expose the authenticated credential's Board directory through pulse_list. "
        "Advertise author-owned comment and Spec evaluation mutations and native Card traceability links. "
        "Dispatch the native consolidated SDLC report and four specialist traceability queries. "
        "Dispatch scoped Q&A filters and choice-comment lookup under pulse_read. "
        "Dispatch the native direct screen mockup page under pulse_list. "
        "Project unavailable Spec planning revisions as the same non-retryable error for reads and writes.",
    ),
}
LITE_RESOURCE_SAVE_FILE = "src/pulse_lite/inbound/lite_mcp_resources.py"
LITE_RESOURCE_SAVE_AUTHORITY = "M02/K09/K15/K17/A1-08/A1-09/A1-10"
LITE_RESOURCE_SAVE_DESCRIPTION = (
    "Preserve native Design System outcomes and direct filtered mockup pages. "
    "Preserve native Knowledge governance errors and replay committed resource writes after checking scope access. "
    "Read governed architecture and mockup snapshots on Cards through the scoped native resource profile. "
    "Read native Knowledge bodies and governance for Ideations, Refinements, Specs and Cards. "
    "Share the scoped Knowledge read policy with native metadata lists."
)
LITE_REST_DESTINATIONS = {
    **{
        f"{method}:{CONSOLIDATION_BASE}{suffix}": (
            "src/pulse_lite/api/kg_consolidation.py", handler,
            (CONSOLIDATION_AUTHORITY, explanation + " Return request-validation issues with field locations and safe messages."),
        )
        for method, suffix, handler, explanation in CONSOLIDATION_REST.values()
    },
    BOARD_ACTIVITY_REST: (
        "src/pulse_lite/api/board_activity.py", "get_board_activity",
        ("M02/M14/R08/K15/K17", "Expose the native filtered activity feed to assigned Board agents."),
    ),
    CARD_DEPENDENCY_READ_REST: (
        "src/pulse_lite/api/boards.py", "get_card_dependency_read",
        ("M02/M14/R08/K15/K17", "Preserve the native combined dependency and readiness read for assigned Board agents."),
    ),
    KG_REFLECTIVE_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "query_reflective",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Expose the native critic loop with Board policy and bounded retrieval."),
    ),
    **{
        route: ("src/pulse_lite/api/kg_agent_workflows.py", handler, (KG_AGENT_WORKFLOW_AUTHORITY, explanation))
        for route, handler, explanation, _test in KG_NATIVE_QUERY_REST.values()
    },
    KG_JSONLD_EXPORT_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "export_jsonld",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Export the assigned Board graph with native cursor pagination and PROV-O provenance."),
    ),
    KG_RELATED_CONTEXT_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "get_related_context",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Read the assigned Board graph around an artifact with native direction, depth, layer and relationship filters."),
    ),
    KG_COGNITIVE_PENDING_LIST_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "get_cognitive_pending_page",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Read the native pending-ledger page through an assigned Board credential."),
    ),
    KG_COGNITIVE_UPDATE_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "update_cognitive_pending_item",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Expose the native single-item agent update and its protected hold rules."),
    ),
    KG_HEALTH_PROFILE_REST: (
        "src/pulse_lite/api/kg_health.py", "get_kg_health_profile",
        ("M02/M11/R08/K17", "Expose native health profiles and Code Traceability visibility through a Board-scoped read."),
    ),
    KG_COGNITIVE_READINESS_REST: (
        "src/pulse_lite/api/kg_agent_workflows.py", "evaluate_cognitive_readiness",
        (KG_AGENT_WORKFLOW_AUTHORITY, "Evaluate one tracked or untracked artifact through the native Board-scoped readiness service."),
    ),
    AMENDMENT_COVERAGE_REST: (
        "src/pulse_lite/api/amendment_revisions.py", "confirm_amendment_coverage", AMENDMENT_COVERAGE_DELTA,
    ),
    ANNOTATE_MOCKUP_REST: (
        "src/pulse_lite/api/resource_actions.py", "append_screen_mockup_annotation", RESOURCE_ACTIONS_DELTA,
    ),
    COPY_MOCKUPS_REST: (
        "src/pulse_lite/api/resource_actions.py", "copy_spec_mockups_to_card", RESOURCE_ACTIONS_DELTA,
    ),
    COPY_ANSWERED_QA_REST: (
        "src/pulse_lite/api/resource_actions.py", "copy_answered_spec_qa_to_card", RESOURCE_ACTIONS_DELTA,
    ),
    ARCHITECTURE_SCHEMA_REST: (
        "src/pulse_lite/api/architecture.py", "get_architecture_authoring_schema",
        ("M02/R08/K09/K17/A1-10", "Expose the native architecture authoring schema for an accessible Board."),
    ),
    KG_DECISION_HISTORY_REST: (
        "src/pulse_lite/api/kg_routes.py", "get_decision_history",
        (KG_QUERY_AUTHORITY, "Read decisions by topic with native history filters and ordering."),
    ),
    KG_CONSTRAINT_CONTEXT_REST: (
        "src/pulse_lite/api/kg_routes.py", "explain_constraint",
        (KG_QUERY_AUTHORITY, "Read graph constraints and recorded Bug associations with provenance."),
    ),
    KG_ALTERNATIVES_REST: (
        "src/pulse_lite/api/kg_routes.py", "list_alternatives",
        (KG_QUERY_AUTHORITY, "Read recorded alternatives and rationale for a decision."),
    ),
    KG_BUG_LEARNINGS_REST: (
        "src/pulse_lite/api/kg_routes.py", "get_learning_from_bugs",
        ("M02/M11/R08/K17", "Read graph Learnings associated with Bugs in a requested area."),
    ),
    KG_TAKEDOWN_REST: (
        "src/pulse_lite/api/kg_routes.py", "get_takedown_status",
        ("M02/M11/R08/K15/K17", "Read the governed deletion timeline and independent parity outcome for one Board."),
    ),
    KG_GROUNDING_REST: (
        "src/pulse_lite/api/kg_routes.py", "verify_answer_grounding",
        ("M02/M11/R08/K17", "Check answer entities against caller-supplied Knowledge Graph rows."),
    ),
    AGENT_MENTIONS_REST: (
        "src/pulse_lite/api/me.py", "list_my_mentions",
        (AGENT_MENTIONS_AUTHORITY, "Read comments and Q&A mentioning the authenticated agent on an assigned Board."),
    ),
    AGENT_MENTIONS_SEEN_REST: (
        "src/pulse_lite/api/me.py", "mark_my_mentions_seen",
        (AGENT_MENTIONS_AUTHORITY, "Record the authenticated agent's seen items through the native transaction."),
    ),
    AGENT_MENTIONS_SUMMARY_REST: (
        "src/pulse_lite/api/me.py", "get_my_unseen_mentions",
        (AGENT_MENTIONS_AUTHORITY, "Read the agent's native mention counts and recent Board activity."),
    ),
    AGENT_SELF_PROFILE_READ_REST: (
        "src/pulse_lite/api/me.py", "get_my_agent_profile",
        (AGENT_SELF_PROFILE_AUTHORITY, "Read the global profile of the authenticated local agent."),
    ),
    AGENT_SELF_PROFILE_UPDATE_REST: (
        "src/pulse_lite/api/me.py", "update_my_agent_profile",
        (AGENT_SELF_PROFILE_AUTHORITY, "Update the authenticated agent's own description and objective."),
    ),
    BOARD_METRICS_REST: (
        "src/pulse_lite/api/analytics.py", "board_metrics",
        (BOARD_METRICS_AUTHORITY, "Preserve native analytics variants and date filters for an agent assigned to the Board."),
    ),
    SPEC_CHILD_REMOVE_REST: (
        "src/pulse_lite/api/specs.py", "remove_spec_child",
        (SPEC_CHILD_REMOVE_AUTHORITY, "Remove one native Spec child in the assigned Board's transaction and preserve revoked Decisions."),
    ),
}


def rest_destination_id(method_route: str) -> str:
    edition = "lite" if method_route in LITE_REST_DESTINATIONS else "community"
    return f"api_routes:{edition}:{method_route}"


AGENT_PROFILE_REST_TEST = (
    "upstream/core/tests/test_r01a_agents_crud_uow.py::"
    "test_native_rest_preserves_agent_profile_and_board_members"
)
AGENT_SELF_PROFILE_REST_TEST = (
    "tests/test_agent_self_profile_rest.py::test_agent_self_profile_preserves_native_fields_and_authentication"
)

KG_QUERY_REST_TEST = (
    "tests/test_grafx_composed_store_reads.py::test_rest_preserves_native_knowledge_query_payloads; "
    "tests/test_kg_power_rest_authorization.py"
)

AGENT_MENTIONS_REST_TEST = (
    "tests/test_agent_mentions_rest.py::test_agent_mentions_rest_matches_native_and_serializes_seen_replay"
)
DEFAULT_BOARD_CONFIG_API_TEST = "upstream/core/tests/test_default_board_config_api.py"
RESOURCE_GATE_REST_TEST = (
    "upstream/core/tests/test_resource_gate_mcp.py::test_resource_gate_mcp_summary_mark_and_clear_na"
)

CHECKLIST_TRANSPORT_EVIDENCE = "inventory/r5-checklist-transport-parity.json"
CHECKLIST_TRANSPORT_TEST = (
    "tests/test_sqlalchemy_checklist.py::test_checklist_retained_rest_matches_native_mcp_over_sqlite"
    f"; {CHECKLIST_TRANSPORT_EVIDENCE}"
)
AMENDMENT_REVISION_COLLECTION = "/api/v1/boards/{board_id}/bugs/{bug_id}/amendment-revisions"
AMENDMENT_REVISION_ITEM = f"{AMENDMENT_REVISION_COLLECTION}/{{amendment_id}}"
AMENDMENT_REVISION_TRANSPORT_TEST = (
    "tests/test_amendment_revision_rest.py::test_rest_preserves_amendment_revision_lifecycle_and_scope; "
    "inventory/r5-amendment-revision-transport-parity.json"
)
ARCHITECTURE_RESOURCE_TEST = "inventory/r5-architecture-resource-transport.json"
ARCHITECTURE_PARENT_ROUTES = tuple(
    f"/api/v1/{parent}s/{{{parent}_id}}/architecture"
    for parent in ("ideation", "refinement", "spec", "card")
)
ARCHITECTURE_DESIGN_PATH = "/api/v1/architecture/{design_id}"
SCREEN_MOCKUP_PATH = "/api/v1/{entity_type}/{entity_id}/screen-mockups"
EFFECTIVE_RESOURCE_LIST = "GET:/api/v1/resource-gate/{entity_type}/{entity_id}/effective-resources"
BOARD_GUIDELINES_PATH = "/api/v1/boards/{board_id}/guidelines"
GUIDELINE_POLICY_PATH = f"{BOARD_GUIDELINES_PATH}/{{guideline_id}}"
GUIDELINE_IMPACT_PATH = f"{GUIDELINE_POLICY_PATH}/impact-previews"
SEMANTIC_ASSESSMENT_PATH = "/api/v1/boards/{board_id}/semantic-guideline-assessments"
GUIDELINE_TRANSPORT_TEST = "inventory/r5-guideline-transport-parity.json"
DESIGN_SYSTEM_TRANSPORT_TEST = "inventory/r5-design-system-transport-parity.json"
DESIGN_SYSTEM_CATALOG = "/api/v1/design-systems"
DESIGN_SYSTEM_DETAIL = f"{DESIGN_SYSTEM_CATALOG}/{{design_system_id}}"
DESIGN_SYSTEM_BOARD = "/api/v1/boards/{board_id}/design-system"
TOPIC_DISCUSSION_TRANSPORT_TEST = "inventory/r5-topic-discussion-transport-parity.json"
NATIVE_DELETION_TRANSPORT_TEST = "inventory/r5-native-deletion-transport-parity.json"
SPEC_EVALUATION_TRANSPORT_TEST = "inventory/r5-spec-evaluation-transport-parity.json"
PLANNING_CONTEXT_TRANSPORT_TEST = "inventory/r5-planning-context-transport-parity.json"
CARD_CONTEXT_TRANSPORT_TEST = "inventory/r5-card-context-transport-parity.json"
CARD_READ_TRANSPORT_TEST = "inventory/r5-card-read-transport-parity.json"
SPEC_DETAIL_TRANSPORT_TEST = "inventory/r5-spec-detail-transport-parity.json"
BOARD_ENTITY_LIST_TRANSPORT_TEST = "inventory/r5-board-entity-list-transport-parity.json"
BOARD_OVERVIEW_TRANSPORT_TEST = "inventory/r5-board-overview-transport-parity.json"
BOARD_DIRECTORY_TRANSPORT_TEST = "inventory/r5-board-directory-transport-parity.json"
ALLOWED_TRANSITIONS_TRANSPORT_TEST = "inventory/r5-allowed-transitions-transport-parity.json"
SPEC_COLLECTION_TRANSPORT_TEST = "inventory/r5-spec-collection-transport-parity.json"
PLANNING_HISTORY_TRANSPORT_TEST = "inventory/r5-planning-history-transport-parity.json"
LIFECYCLE_TRANSPORT_TEST = "inventory/r5-lifecycle-transition-transport-parity.json"
LIFECYCLE_MOVE_KINDS = ("card", "story", "ideation", "refinement", "spec")
LIFECYCLE_REST_ROUTES = {
    "move_story": "POST:/api/v1/stories/{story_id}/move",
    **{f"move_{kind}": f"POST:/api/v1/{kind}s/{{{kind}_id}}/move"
       for kind in LIFECYCLE_MOVE_KINDS if kind != "story"},
    "evaluate_ideation": "POST:/api/v1/ideations/{ideation_id}/evaluate",
}
VALIDATION_TRANSPORT_TEST = "inventory/r5-validation-transport-parity.json"
VALIDATION_REST_ROUTES = {
    "get_spec_validation_cycle": "GET:/api/v1/specs/{subject_id}/validation-cycle",
    "list_spec_validations": "GET:/api/v1/specs/{spec_id}/validations",
    "get_task_validation": "GET:/api/v1/cards/{card_id}/validations/{validation_id}",
    "list_task_validations": "GET:/api/v1/cards/{card_id}/validations",
    "submit_task_validation": "POST:/api/v1/cards/{card_id}/validate",
}
QUALITY_TRANSPORT_TEST = "inventory/r5-quality-and-publish-health-transport-parity.json"
QUALITY_REST_ROUTES = {
    "get_requirement_lint_preflight": (
        "GET:/api/v1/specs/{spec_id}/requirement-lint/preflight",
        "GET:/api/v1/specs/{spec_id}/quality-assessments/preflight",
    ),
    "record_requirement_lint": (
        "POST:/api/v1/specs/{spec_id}/requirement-lint",
        "POST:/api/v1/specs/{spec_id}/quality-assessments",
    ),
    "get_quality_assessment_receipt": ("GET:/api/v1/quality-assessment-receipts/{receipt_id}",),
    "set_ideation_ambiguity_gate_skip": ("PATCH:/api/v1/ideations/{ideation_id}/ambiguity-gate-skip",),
    "get_publish_health": ("GET:/api/v1/metrics/publish-health",),
}
REQUIREMENT_LINT_WRITE_ROUTE_IDS = {
    f"api_routes:community:{route}" for route in QUALITY_REST_ROUTES["record_requirement_lint"]
}
REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS = {
    f"api_routes:community:{route}" for route in QUALITY_REST_ROUTES["get_requirement_lint_preflight"]
}
REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY = "M02/K17"
REQUIREMENT_LINT_ADMISSION_AUTHORITY = "M04"
SPEC_VALIDATION_CYCLE_ROUTE = "api_routes:community:GET:/api/v1/specs/{subject_id}/validation-cycle"
QUALITY_KEYSET_ROUTE_IDS = {
    f"api_routes:community:GET:/api/v1/{kind}s/{{{kind}_id}}/{collection}"
    for kind in ("ideation", "refinement", "spec")
    for collection in ("quality-assessments", "quality-findings")
}
BUG_REGRESSION_PREVIEW_ROUTE_ID = "api_routes:community:GET:/api/v1/cards/{card_id}/regression-scenario-candidates"
EXECUTION_COMPAT_REST_DELTAS = {
    **dict.fromkeys(QUALITY_KEYSET_ROUTE_IDS, (
        "M02/R08/K17", "Keep the native MCP keyset cursor and full page projection as an opt-in REST read.",
    )),
    BUG_REGRESSION_PREVIEW_ROUTE_ID: (
        "M02/M07/R08/K17", "Keep explicit empty regression selection distinct from automatic discovery.",
    ),
}
QUALITY_REST_DETAILS = {
    "get_requirement_lint_preflight": "edition-pinned Requirement Lint preflight and its alias",
    "record_requirement_lint": "Requirement Lint submission, evaluated rule count, and cross-transport replay",
    "get_quality_assessment_receipt": "quality receipt, findings and currentness",
    "set_ideation_ambiguity_gate_skip": "human Ideation ambiguity control with edition and version fences",
    "get_publish_health": "edition-mounted local publishing health and redacted projection",
}
SCENARIO_TRANSPORT_TEST = "inventory/r5-scenario-and-bug-repair-transport-parity.json"
SCENARIO_REST_ROUTES = {
    "execute_test_scenario_evidence": "POST:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/evidence/execute",
    "admit_test_verification_report": "POST:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/evidence/reports",
    "update_test_scenario_status": "PATCH:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/status",
    "preview_bug_allocation_repair": "GET:/api/v1/boards/{board_id}/specs/{spec_id}/bugs/{bug_id}/allocation-repair",
    "apply_bug_allocation_repair": "POST:/api/v1/boards/{board_id}/specs/{spec_id}/bugs/{bug_id}/allocation-repair",
}
SCENARIO_EXECUTION_ROUTE_ID = f"api_routes:community:{SCENARIO_REST_ROUTES['execute_test_scenario_evidence']}"
BOARD_BLOCKERS_TRANSPORT_TEST = "inventory/r5-board-blockers-transport-parity.json"
BOARD_BLOCKERS_REST = "GET:/api/v1/boards/{board_id}/analytics/blockers"
TASK_LINK_TRANSPORT_TEST = "inventory/r5-task-link-transport-parity.json"
TASK_LINK_REST_ROUTES = (
    "POST:/api/v1/specs/{spec_id}/link-card/{card_id}",
    "POST:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/link-task/{card_id}",
    "POST:/api/v1/specs/{spec_id}/integration-requirements/{requirement_id}/link-task/{card_id}",
    "POST:/api/v1/specs/{spec_id}/observability-requirements/{requirement_id}/link-task/{card_id}",
)
TRACEABILITY_TRANSPORT_TEST = "inventory/r5-traceability-report-transport-parity.json"
TRACEABILITY_REST_ROUTES = {
    "bugs": "GET:/api/v1/boards/{board_id}/analytics/bug-clusters",
    "coverage": "GET:/api/v1/boards/{board_id}/specs/{spec_id}/coverage",
    "impact": "GET:/api/v1/boards/{board_id}/specs/{spec_id}/decisions/{decision_id}/impact",
    "lineage": "GET:/api/v1/boards/{board_id}/lineage",
}
SCENARIO_REPLAY_DELTA = (
    "M02/R08/K17", "Accept the legacy inline local replay through the existing authenticated evidence execution route.",
)
PLANNING_HISTORY_TOOLS = {f"get_{kind}_history": kind for kind in ("ideation", "refinement", "spec")}
PLANNING_SNAPSHOT_KINDS = ("ideation", "refinement")
NATIVE_SPEC_REQUIREMENT_LISTS = {
    "list_api_contracts": "api_contract",
    "list_business_rules": "business_rule",
    "list_integration_requirements": "integration",
    "list_observability_requirements": "observability",
}
TOPIC_PATH = "/api/v1/topics/{topic_id}"
COMMENT_PATH = "/api/v1/comments/{comment_id}"


VERIFIED_REST_DESTINATIONS = {
    "get_traceability_report": (
        tuple(TRACEABILITY_REST_ROUTES.values()),
        "Bug clusters, Spec coverage, Decision impact and lineage; Lite MCP also carries the consolidated SDLC report",
        TRACEABILITY_TRANSPORT_TEST,
    ),
    "link_task": (
        TASK_LINK_REST_ROUTES,
        "Spec, scenario, integration and observability links; Lite MCP covers all nine native targets",
        TASK_LINK_TRANSPORT_TEST,
    ),
    "list_blockers": (
        (BOARD_BLOCKERS_REST,), "Board triage categories, filters and validation redaction",
        BOARD_BLOCKERS_TRANSPORT_TEST,
    ),
    **{
        name: ((route,), "scenario evidence and native Bug allocation repair", SCENARIO_TRANSPORT_TEST)
        for name, route in SCENARIO_REST_ROUTES.items()
    },
    **{
        name: (routes, QUALITY_REST_DETAILS[name], QUALITY_TRANSPORT_TEST)
        for name, routes in QUALITY_REST_ROUTES.items()
    },
    **{
        name: ((route,), "validation projections, submission and history", VALIDATION_TRANSPORT_TEST)
        for name, route in VALIDATION_REST_ROUTES.items()
    },
    **{
        name: ((route,), "explicit lifecycle status and native move fields", LIFECYCLE_TRANSPORT_TEST)
        for name, route in LIFECYCLE_REST_ROUTES.items() if name != "evaluate_ideation"
    },
    "evaluate_ideation": (
        (LIFECYCLE_REST_ROUTES["evaluate_ideation"],),
        "authored scope scores and justifications during evaluation", LIFECYCLE_TRANSPORT_TEST,
    ),
    **{
        name: ((route,), "Delivery and Decision review contracts, scope and state", DELIVERY_REST_TRANSPORT_TEST)
        for name, route in DELIVERY_REST_ROUTES.items()
    },
    **{
        name: ((route,), "Card Knowledge assignments, scope, revision and replay", KNOWLEDGE_LIST_TRANSPORT_TEST)
        for name, route in CARD_KNOWLEDGE_ASSIGNMENTS_ROUTES.items()
    },
    **{
        f"get_{kind}_snapshot": (
            (f"GET:/api/v1/{kind}s/{{{kind}_id}}/snapshots/{{version}}",),
            "immutable planning snapshot, stored Q&A and author attribution",
            PLANNING_HISTORY_TRANSPORT_TEST,
        )
        for kind in PLANNING_SNAPSHOT_KINDS
    },
    "list_spec_evaluations": (
        ("GET:/api/v1/specs/{spec_id}/evaluations",),
        "native Current and Previous evaluation projections, paging and attribution",
        SPEC_EVALUATION_TRANSPORT_TEST,
    ),
    "submit_spec_evaluation": (
        ("POST:/api/v1/specs/{spec_id}/evaluations",),
        "native decomposition input, attribution and append without status change",
        SPEC_EVALUATION_TRANSPORT_TEST,
    ),
    "list_attachments": (
        ("GET:/api/v1/cards/{card_id}",),
        "full native Card attachments projection in REST and Lite pulse_read",
        NATIVE_DELETION_TRANSPORT_TEST,
    ),
    "delete_attachment": (
        ("DELETE:/api/v1/attachments/{board_id}/{card_id}/{attachment_id}",),
        "Board- and Card-scoped native attachment removal with storage compensation",
        NATIVE_DELETION_TRANSPORT_TEST,
    ),
    **{
        f"delete_{kind}": (
            (f"DELETE:/api/v1/{kind}s/{{{kind}_id}}",),
            "native deletion under the entity's Board authority and existing cascade rules",
            NATIVE_DELETION_TRANSPORT_TEST,
        )
        for kind in ("card", "ideation", "refinement", "spec")
    },
    **{
        f"delete_{kind}_knowledge": (
            (f"DELETE:/api/v1/{kind}s/{{{kind}_id}}/knowledge/{{knowledge_id}}",),
            "native Knowledge removal scoped to the parent and preserving other entries",
            NATIVE_DELETION_TRANSPORT_TEST,
        )
        for kind in ("ideation", "refinement", "spec")
    },
    "create_topic": (
        ("POST:/api/v1/boards/{board_id}/topics",),
        "Board-scoped creation with native Topic identity and counts",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "update_topic": (
        (f"PATCH:{TOPIC_PATH}",),
        "partial Topic rename and description edit with existing fields carried forward",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "delete_topic": (
        (f"DELETE:{TOPIC_PATH}",),
        "native empty-Topic deletion and conflict when Stories remain",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "merge_topics": (
        ("POST:/api/v1/topics/{source_topic_id}/merge",),
        "Board-contained Story moves, source archival, counts and preserved Story-Ideation links",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "update_comment": (
        (f"PATCH:{COMMENT_PATH}",),
        "native author-owned edit; Lite returns the updated message and discussion revision",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "delete_comment": (
        (f"DELETE:{COMMENT_PATH}",),
        "native author-owned removal; Lite returns the deleted ID and discussion revision",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    "delete_question": (
        ("DELETE:/api/v1/qa/{qa_id}",),
        "Card question removal from the native thread with a scoped missing response",
        TOPIC_DISCUSSION_TRANSPORT_TEST,
    ),
    **{
        f"delete_{kind}_question": (
            (f"DELETE:/api/v1/{kind}s/{{{kind}_id}}/qa/{{qa_id}}",),
            "subject-scoped native question removal and preservation of neighboring answers",
            TOPIC_DISCUSSION_TRANSPORT_TEST,
        )
        for kind in ("ideation", "refinement", "spec")
    },
    "create_design_system": (
        (f"POST:{DESIGN_SYSTEM_CATALOG}",),
        "native structured payload, global or inline scope and initial catalog version",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "list_design_systems": (
        (f"GET:{DESIGN_SYSTEM_CATALOG}",),
        "summary-only owner- or Board-scoped catalog with bounded cursor pages",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "get_design_system": (
        (f"GET:{DESIGN_SYSTEM_DETAIL}",),
        "scoped summary and payload-bearing catalog profiles with the native version; Lite reads the same catalog record",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "update_design_system": (
        (f"PATCH:{DESIGN_SYSTEM_DETAIL}",),
        "partial catalog edits and native version increments for payload or title changes",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "delete_design_system": (
        (f"DELETE:{DESIGN_SYSTEM_DETAIL}",),
        "native scoped catalog deletion and indistinguishable missing or foreign records",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "link_board_design_system": (
        (f"POST:{DESIGN_SYSTEM_BOARD}",),
        "one explicit active Board link pinned to the saved catalog version",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "unlink_board_design_system": (
        (f"DELETE:{DESIGN_SYSTEM_BOARD}",),
        "explicit link removal with the native default snapshot fallback",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "get_board_design_system": (
        (f"GET:{DESIGN_SYSTEM_BOARD}",),
        "effective link or snapshot with distinct pinned and catalog versions, gate and resolvability",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "set_default_design_system": (
        ("POST:/api/v1/default-board-configurations/{template_id}/design-system",),
        "global active default and canonical gate with copy-on-write on an active template",
        DESIGN_SYSTEM_TRANSPORT_TEST,
    ),
    "list_guidelines": (
        ("GET:/api/v1/guidelines",),
        "global catalog with offset, limit and tag; REST returns the native list",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "create_guideline": (
        ("POST:/api/v1/guidelines",),
        "native global and inline creation with the immutable initial revision",
        GUIDELINE_FIELD_EVIDENCE,
    ),
    "get_board_guidelines": (
        (f"GET:{BOARD_GUIDELINES_PATH}",),
        "ordered exact-revision global and inline bindings; the Lite context carries each pinned ID, digest and selection reason",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "list_guideline_revisions": (
        (f"GET:{GUIDELINE_POLICY_PATH}/revisions",),
        "immutable revision keyset with summary and detail projections",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "create_guideline_revision": (
        (f"POST:{GUIDELINE_POLICY_PATH}/revisions",),
        "native semantic revision publishing with replay; metric definitions are read-only under A1-13",
        GUIDELINE_FIELD_EVIDENCE,
    ),
    "get_guideline_revision": (
        (f"GET:{GUIDELINE_POLICY_PATH}/revisions/{{revision_id}}",),
        "exact revision, distinct head and retirement authority; the Lite context reference names the pinned revision",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "preview_guideline_impact": (
        (f"POST:{GUIDELINE_IMPACT_PATH}",),
        "sealed impact, enforcement and confidence; effective threshold authoring is omitted under A1-13",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "get_guideline_impact": (
        (f"GET:{GUIDELINE_IMPACT_PATH}/{{receipt_id}}",),
        "scoped immutable impact receipt and digest",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "list_guideline_impact_items": (
        (f"GET:{GUIDELINE_IMPACT_PATH}/{{receipt_id}}/items",),
        "receipt-bound keyset pages, entity and item kind filters, and summary or detail projection",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "adopt_guideline_revision": (
        (f"POST:{GUIDELINE_POLICY_PATH}/adoptions",),
        "digest-bound revision adoption and exact replay, including a REST preview consumed by the Lite project writer",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "retire_guideline": (
        (f"POST:{GUIDELINE_POLICY_PATH}/retire",),
        "terminal retirement with replay and retained revision history",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "unlink_guideline_from_board": (
        (f"DELETE:{GUIDELINE_POLICY_PATH}",),
        "native unlink, with the same active binding removal through Lite project save and continued historical revision reads",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "list_default_guideline_candidates": (
        ("GET:/api/v1/guidelines/default-candidates",),
        "native defaults eligibility, head and exact pinned revision",
        GUIDELINE_FIELD_EVIDENCE,
    ),
    "update_default_guideline_refs": (
        ("POST:/api/v1/default-board-configurations/{template_id}/guidelines",),
        "native exact default pins and active-template copy-on-write",
        GUIDELINE_FIELD_EVIDENCE,
    ),
    "record_semantic_guideline_assessment_v2": (
        (f"POST:{SEMANTIC_ASSESSMENT_PATH}/v2",),
        "v2 closed submission with subject version and edition, binding revision, metric results and idempotency",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "list_semantic_guideline_assessments": (
        (f"GET:{SEMANTIC_ASSESSMENT_PATH}",),
        "versioned assessment history with cursor, native filters and bounded profile projections",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "get_current_semantic_guideline_assessment": (
        (f"GET:{SEMANTIC_ASSESSMENT_PATH}/current",),
        "current assessment by subject and binding with native v2 projection",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "get_semantic_guideline_assessment": (
        (f"GET:{SEMANTIC_ASSESSMENT_PATH}/{{receipt_id}}",),
        "scoped receipt lookup with its requested projection",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "list_semantic_guideline_findings": (
        ("GET:/api/v1/boards/{board_id}/semantic-guideline-findings",),
        "receipt, binding, guideline, subject, metric and outcome filters with cursor pagination",
        GUIDELINE_TRANSPORT_TEST,
    ),
    "create_amendment_revision": (
        (f"POST:{AMENDMENT_REVISION_COLLECTION}",),
        "native draft creation, authenticated author and typed rejection of bypass and ineligible initial status",
        AMENDMENT_REVISION_TRANSPORT_TEST,
    ),
    "list_amendment_revisions": (
        (f"GET:{AMENDMENT_REVISION_COLLECTION}",),
        "Bug-scoped revision list with the native Path B resolution",
        AMENDMENT_REVISION_TRANSPORT_TEST,
    ),
    "get_amendment_revision": (
        (f"GET:{AMENDMENT_REVISION_ITEM}",),
        "persisted revision and typed not-found for wrong Board or inaccessible scope",
        AMENDMENT_REVISION_TRANSPORT_TEST,
    ),
    "associate_amendment_revision_artifacts": (
        (f"POST:{AMENDMENT_REVISION_ITEM}/associate",),
        "additive deduplicated artifacts and a typed conflict for terminal amendments",
        AMENDMENT_REVISION_TRANSPORT_TEST,
    ),
    "transition_amendment_revision": (
        (f"POST:{AMENDMENT_REVISION_ITEM}/lifecycle",),
        "terminal status replay with unchanged timestamp and closed coverage fields",
        AMENDMENT_REVISION_TRANSPORT_TEST,
    ),
    "get_checklist_binding": (
        (
            "GET:/api/v1/boards/{board_id}/checklist-bindings/{target_type}/{phase}",
            "GET:/api/v1/boards/{board_id}/specs/{spec_id}/checklist-state",
        ),
        "active Board binding and frozen Spec binding with the revision alias",
        CHECKLIST_TRANSPORT_TEST,
    ),
    "start_checklist_execution": (
        ("POST:/api/v1/boards/{board_id}/specs/{spec_id}/checklist-executions",),
        "native execution identity, cross-transport replay and stale binding conflict",
        CHECKLIST_TRANSPORT_TEST,
    ),
    "submit_checklist_execution": (
        ("POST:/api/v1/boards/{board_id}/specs/{spec_id}/checklist-executions/{execution_id}/submit",),
        "native ten-item submission and cross-transport replay",
        CHECKLIST_TRANSPORT_TEST,
    ),
    "get_checklist_receipt": (
        ("GET:/api/v1/boards/{board_id}/checklist-receipts/{receipt_id}",),
        "immutable receipt contents and foreign Board denial",
        CHECKLIST_TRANSPORT_TEST,
    ),
    **{
        name: ((route,), "native entity details, ancestry and Board-scoped foreign lookup", DISCOVERY_DETAIL_TEST)
        for name, route in DISCOVERY_DETAIL_REST.items()
    },
    **{
        name: ((route,), "native Knowledge content, entity scope, governance metadata and typed validation", KNOWLEDGE_CREATION_TEST)
        for name, route in KNOWLEDGE_CREATION_REST.items()
    },
    "add_spec_dependency": (
        (SPEC_DEPENDENCY_REST_ROUTES["add_spec_dependency"],),
        "versioned prerequisite addition, actor-qualified replay and creation snapshots",
        SPEC_DEPENDENCY_REST_TEST,
    ),
    "list_spec_dependencies": (
        (SPEC_DEPENDENCY_REST_ROUTES["list_spec_dependencies"],),
        "filtered dependency pages in both directions, native readiness and audit snapshots",
        SPEC_DEPENDENCY_REST_TEST,
    ),
    "remove_spec_dependency": (
        (SPEC_DEPENDENCY_REST_ROUTES["remove_spec_dependency"],),
        "versioned prerequisite removal, actor-qualified replay and retained audit snapshots",
        SPEC_DEPENDENCY_REST_TEST,
    ),
    "get_card_dependencies": (
        (CARD_DEPENDENCY_READ_REST,),
        "Board-scoped prerequisite and dependent rows with native advance-readiness and scoped visibility",
        CARD_DEPENDENCY_READ_TEST,
    ),
    "upload_attachment": (
        (ATTACHMENT_UPLOAD_REST,),
        "native filename, MIME type and binary payload through multipart upload, plus native Lite resource writes",
        f"{ATTACHMENT_UPLOAD_TEST}; tests/test_lite_mcp_resources.py",
    ),
    "list_architecture_candidates": (
        ("GET:/api/v1/boards/{board_id}/specs/{spec_id}/architecture-candidates",),
        "adopted contract pages, digest-bound detail, provenance and stale-source rejection",
        "tests/test_architecture_classification_transports.py::test_architecture_candidate_pages_and_detail_match_native",
    ),
    "list_architecture_classifications": (
        ("GET:/api/v1/boards/{board_id}/specs/{spec_id}/architecture-classifications",),
        "classification currentness, state-filtered pages, complete counts and digest-bound history",
        "tests/test_architecture_classification_review.py::test_native_rest_and_mcp_review_detail_and_safe_conflict_parity",
    ),
    "classify_architecture_candidates": (
        ("POST:/api/v1/boards/{board_id}/specs/{spec_id}/architecture-classifications",),
        "native decision batches, exact replay and typed conflicts without partial writes",
        "tests/test_architecture_classification_transports.py",
    ),
    "get_requirement_verification": (
        ("GET:/api/v1/boards/{board_id}/specs/{spec_id}/requirement-verification",),
        "requirement qualification, bound path pagination, global pending counts and read permissions",
        "tests/test_requirement_verification_read.py::test_native_transport_parity_global_pending_and_no_read_writes",
    ),
    "kg_get_related_context": (
        (KG_RELATED_CONTEXT_REST,),
        "native artifact anchors, filtered neighborhoods, applied graph layer and validation within an assigned Board",
        "tests/test_kg_agent_workflows_rest.py::test_related_context_rest_preserves_native_filters",
    ),
    "kg_export_jsonld": (
        (KG_JSONLD_EXPORT_REST,),
        "deterministic JSON-LD export with native page boundaries and protected provenance within an assigned Board",
        "tests/test_kg_agent_workflows_rest.py::test_jsonld_export_rest_matches_native_pages_and_provenance",
    ),
    "copy_architecture_to_card": (
        ("POST:/api/v1/cards/{card_id}/copy-architecture-from-spec/{spec_id}",),
        "native effective Architecture snapshots with selection, warning acknowledgement and explicit summary or full response profiles",
        "upstream/core/tests/test_mcp_copy_architecture_projection.py::test_copy_architecture_handler_summary_full_and_unsupported",
    ),
    "add_architecture_design": (
        tuple(f"POST:{path}" for path in ARCHITECTURE_PARENT_ROUTES if "/cards/" not in path),
        "native authoring and warning gates on Ideation, Refinement and Spec; the Lite writer returns a resource revision and preview reference",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "update_architecture_design": (
        (f"PATCH:{ARCHITECTURE_DESIGN_PATH}",),
        "native partial edit with authored version and warning checks; the Lite writer uses an opaque revision",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "delete_architecture_design": (
        (f"DELETE:{ARCHITECTURE_DESIGN_PATH}",),
        "native versioned deletion with the authoring and snapshot gates",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "get_architecture_design": (
        (f"GET:{ARCHITECTURE_DESIGN_PATH}",),
        "full native design and optional payloads; Lite scoped metadata and revision also support the governed Card copy",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "list_architecture_designs": (
        tuple(f"GET:{path}" for path in ARCHITECTURE_PARENT_ROUTES) + (f"GET:{ARCHITECTURE_DESIGN_PATH}",),
        "direct parent results and design payload reads; Lite lists effective resources with provenance",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "list_architecture_propagation_report": (
        ("GET:/api/v1/architecture/propagation-report",),
        "read-only native source eligibility, bounds and remediation",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "dump_architecture_diagram": (
        (f"GET:{ARCHITECTURE_DESIGN_PATH}/diagrams/{{diagram_id}}/payload",),
        "native typed diagram payload with format and hash; the old MCP also serialized the adapter payload as text",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "import_excalidraw_architecture_diagram": (
        (f"POST:{ARCHITECTURE_DESIGN_PATH}/diagrams/import-excalidraw",),
        "native import uses payload for legacy payload_json and keeps replacement and version checks",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "validate_architecture_design_payload": (
        ("POST:/api/v1/architecture/validate", f"PATCH:{ARCHITECTURE_DESIGN_PATH}")
        + tuple(f"POST:{path}" for path in ARCHITECTURE_PARENT_ROUTES if "/cards/" not in path),
        "dry-run critique on the full candidate and native gated writes for the legacy commit intent",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "add_screen_mockup": (
        (f"POST:{SCREEN_MOCKUP_PATH}",),
        "native HTML sanitization and Design System gate; Lite writes the same resource with replay and revision",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "update_screen_mockup": (
        (f"PATCH:{SCREEN_MOCKUP_PATH}/{{screen_id}}",),
        "native partial screen update and Design System check on affected fields",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "list_screen_mockups": (
        (EFFECTIVE_RESOURCE_LIST, "GET:/api/v1/stories/{story_id}"),
        "effective mockup pages and source provenance on supported parents; Story detail contains its direct screen collection",
        ARCHITECTURE_RESOURCE_TEST,
    ),
    "list_default_board_config_versions": (
        ("GET:/api/v1/default-board-config/versions",),
        "scope maps to the REST query. Send offset or limit for the native page envelope, order, counts and clamp. REST uses local authentication for the global catalogue",
        "upstream/core/tests/test_default_board_config_api.py::test_mcp_version_history_uses_bounded_adjacent_pages",
    ),
    "get_active_default_board_config": (
        ("GET:/api/v1/default-board-config/active",),
        "global active version, configuration presence and the absent state",
        f"{DEFAULT_BOARD_CONFIG_API_TEST}::test_mcp_twin_active_versions_and_diff",
    ),
    "get_board_default_config_diff": (
        ("GET:/api/v1/boards/{board_id}/default-config-diff",),
        "native applied snapshot and field-level Board overrides with the missing-Board error",
        f"{DEFAULT_BOARD_CONFIG_API_TEST}::test_mcp_twin_active_versions_and_diff",
    ),
    "create_default_board_config_version": (
        ("POST:/api/v1/default-board-config/versions",),
        "operator template creation with BoardSettings, immutable global Guideline pins, Design System defaults and optional activation",
        f"{DEFAULT_BOARD_CONFIG_API_TEST}::test_mcp_twin_create_and_activate_version",
    ),
    "activate_default_board_config_version": (
        ("POST:/api/v1/default-board-config/versions/{template_id}/activate",),
        "operator activation with one active template per scope and typed template-not-found errors",
        f"{DEFAULT_BOARD_CONFIG_API_TEST}::test_mcp_twin_create_and_activate_version",
    ),
    "deactivate_default_board_config_version": (
        ("POST:/api/v1/default-board-config/versions/{template_id}/deactivate",),
        "operator deactivation, retained version history and typed template-not-found errors",
        f"{DEFAULT_BOARD_CONFIG_API_TEST}::test_mcp_twin_create_and_activate_version",
    ),
    "get_resource_gate_summary": (
        ("GET:/api/v1/resource-gate/{entity_type}/{entity_id}",),
        "full native resource states and evidence beyond the Lite next-action projection",
        RESOURCE_GATE_REST_TEST,
    ),
    "mark_resource_not_applicable": (
        ("POST:/api/v1/resource-gate/{entity_type}/{entity_id}/not-applicable",),
        "native reason validation, warnings and attributed effective markers. Set source_channel to mcp to preserve its recorded provenance",
        RESOURCE_GATE_REST_TEST,
    ),
    "clear_resource_not_applicable": (
        ("DELETE:/api/v1/resource-gate/{entity_type}/{entity_id}/not-applicable/{resource_type}",),
        "native marker clearing, reason history and updated gate summary",
        RESOURCE_GATE_REST_TEST,
    ),
    **{
        tool: (
            (f"{method}:{CONSOLIDATION_BASE}{suffix}",),
            explanation,
            CONSOLIDATION_REST_TEST,
        )
        for tool, (method, suffix, _handler, explanation) in CONSOLIDATION_REST.items()
    },
    "list_my_mentions": (
        (AGENT_MENTIONS_REST,),
        "native per-agent comment and Q&A projection with the unseen-only default and optional seen history",
        AGENT_MENTIONS_REST_TEST,
    ),
    "mark_as_seen": (
        (AGENT_MENTIONS_SEEN_REST,),
        "native mention selection, deduplication, and seen audit. REST authenticates an active key and opens a serialized write transaction",
        AGENT_MENTIONS_REST_TEST,
    ),
    "get_unseen_summary": (
        (AGENT_MENTIONS_SUMMARY_REST,),
        "native Board and agent-scoped mention counts and recent activity",
        AGENT_MENTIONS_REST_TEST,
    ),
    "get_architecture_design_schema": (
        (ARCHITECTURE_SCHEMA_REST,),
        "Board-scoped read of the native Mermaid, Excalidraw and semantic registry authoring contract",
        "upstream/core/tests/test_architecture_mcp.py::test_rest_reads_native_architecture_schema_with_board_scope",
    ),
    "remove_spec_entity": (
        (SPEC_CHILD_REMOVE_REST,),
        "per-ID hard removal of Business Rules and API Contracts and record-preserving Decision revocation",
        "tests/test_structured_spec_transport.py::test_agent_removes_one_spec_child_in_a_scoped_transaction",
    ),
    "annotate_mockup": (
        (ANNOTATE_MOCKUP_REST,),
        "append a note on a draft Spec, Story, Ideation or Refinement screen in its Board",
        "upstream/core/tests/test_mcp_mockups_copy_lists_board_scope.py::test_native_rest_appends_annotation_on_its_source",
    ),
    "copy_mockups_to_card": (
        (COPY_MOCKUPS_REST,),
        "copy direct and effective inherited snapshots with explicit selection and identity deduplication",
        "upstream/core/tests/test_mcp_mockups_copy_lists_board_scope.py::test_native_rest_copies_effective_mockups_and_answered_qa",
    ),
    "copy_qa_to_card": (
        (COPY_ANSWERED_QA_REST,),
        "copy answered Spec Q&A into one Card comment within the same Board",
        "upstream/core/tests/test_mcp_mockups_copy_lists_board_scope.py::test_native_rest_copies_effective_mockups_and_answered_qa",
    ),
    "confirm_amendment_coverage": (
        (AMENDMENT_COVERAGE_REST,),
        "authorized confirmation of the bound Test Card and scenario with native gate-consumability checks",
        "upstream/core/tests/test_bug_regression_locked_spec.py::test_rest_confirms_bound_amendment_coverage_and_preserves_gate",
    ),
    "kg_get_learning_capture_context": (
        ("GET:/api/v1/bugs/{bug_id}/learning-capture-context",),
        "source digest, policy version, authenticated scenario choices and optional candidate query",
        "tests/test_learning_capture_rest.py::test_learning_capture_rest_and_native_mcp_share_source_write_and_history",
    ),
    "kg_create_learning_capture": (
        ("POST:/api/v1/bugs/{bug_id}/learning-captures",),
        "standalone capture with the native closed body, scoped intent, idempotent reply and authored provenance",
        "tests/test_learning_capture_rest.py::test_learning_capture_rest_and_native_mcp_share_source_write_and_history",
    ),
    "kg_list_learning_captures": (
        ("GET:/api/v1/bugs/{bug_id}/learning-captures",),
        "paginated authored history, native cursor, durable fingerprints and source provenance",
        "tests/test_learning_capture_rest.py::test_learning_capture_rest_and_native_mcp_share_source_write_and_history",
    ),
    "kg_list_cognitive_pending_items": (
        (KG_COGNITIVE_PENDING_LIST_REST,),
        "native generation selection, filtered page counts, 200-item limit and strict safe item projection",
        "tests/test_kg_agent_workflows_rest.py::test_cognitive_pending_page_rest_matches_native_and_keeps_ledger_read_only",
    ),
    "kg_list_cognitive_readiness_items": (
        ("GET:/api/v1/kg/{board_id}/cognitive-readiness/items",),
        "the selected generation, bounded filters, central verdict and enforcement; REST Board ID is in the path",
        "upstream/core/tests/test_cognitive_action_center_rest_s3_3.py::test_rest_and_native_mcp_list_same_cognitive_signals",
    ),
    "kg_health": (
        (KG_HEALTH_PROFILE_REST,),
        "summary, detail and full native operational projections with Code Traceability masking",
        "upstream/core/tests/test_rkg05_health_readiness.py::test_rest_health_profiles_and_readiness_match_native_mcp",
    ),
    "kg_health_readiness": (
        ("GET:/api/v1/kg/health-readiness",),
        "summary and full Board diagnostics, separate technical counts and the existing completion semantics",
        "upstream/core/tests/test_rkg05_health_readiness.py::test_rest_health_profiles_and_readiness_match_native_mcp",
    ),
    "kg_find_contradictions": (
        ("GET:/api/v1/kg/boards/{board_id}/contradictions",),
        "native contradiction pairs, node filtering and max_rows; REST retains the contradictions and total envelope",
        "tests/test_grafx_composed_store_reads.py::test_rest_contradictions_matches_native_with_warm_limits",
    ),
    "kg_schema_info": (
        ("GET:/api/v1/kg/schema",),
        "public graph metadata for the global contract or an authorized Board, with storage internals excluded",
        "tests/test_grafx_composed_store_reads.py::test_rest_kg_schema_matches_public_native_global_and_board",
    ),
    "kg_find_similar_decisions": (
        (KG_SIMILAR_DECISIONS_REST,),
        "canonical Decision ranking with native topic, positive top_k and minimum similarity in the original REST list envelope",
        "tests/test_grafx_composed_store_reads.py::test_rest_similar_decisions_keep_canonical_ranking",
    ),
    "kg_get_decision_history": (
        (KG_DECISION_HISTORY_REST,),
        "native topic history, filters and timestamps. The pinned Grafx adapter uses title matching when semantic enrichment is unavailable",
        KG_QUERY_REST_TEST,
    ),
    "list_research_decisions": (
        ("GET:/api/v1/refinements/{refinement_id}/research-decisions",),
        "immutable Refinement entries, order and filters, with the native REST offset and MCP keyset envelopes",
        "tests/test_sqlalchemy_research_decision_ledger.py::test_research_decision_list_retains_native_entries_in_rest",
    ),
    "append_research_decision": (
        ("POST:/api/v1/refinements/{refinement_id}/research-decisions",),
        "immutable append and supersedence, exact REST replay and stale head conflict against the native ledger",
        "tests/test_sqlalchemy_research_decision_ledger.py::test_research_decision_list_retains_native_entries_in_rest; "
        "inventory/r5-research-decision-rest-writer.json",
    ),
    "kg_explain_constraint": (
        (KG_CONSTRAINT_CONTEXT_REST,),
        "native graph Constraint ID and recorded Bug associations with attribution. Pinned Grafx returns an empty origins set",
        KG_QUERY_REST_TEST,
    ),
    "kg_list_alternatives": (
        (KG_ALTERNATIVES_REST,),
        "native Decision ID, alternative provenance, rationale and row limit",
        KG_QUERY_REST_TEST,
    ),
    "kg_get_learning_from_bugs": (
        (KG_BUG_LEARNINGS_REST,),
        "native Bug area filter, Learning confidence, limit and origin Bug",
        KG_QUERY_REST_TEST,
    ),
    "kg_takedown_status": (
        (KG_TAKEDOWN_REST,),
        "native audit timeline by deletion event ID or delivery key. HTTP 404 for a missing timeline and 422 for invalid selectors",
        "tests/test_card9_takedown_telemetry.py::test_rest_takedown_matches_native_mcp_and_scopes_both_selectors",
    ),
    "kg_verify_grounding": (
        (KG_GROUNDING_REST,),
        "native deterministic entity verdict. REST accepts JSON arrays in place of JSON-encoded strings",
        "tests/test_card9_takedown_telemetry.py::test_rest_grounding_matches_native_explicit_and_inferred_entities",
    ),
    "kg_get_supersedence_chain": (
        (KG_SUPERSEDENCE_REST,),
        "native graph node type, Decision default, bounded chain, depth and current active identifier",
        "tests/test_grafx_composed_store_reads.py::test_rest_supersedence_preserves_native_learning_type",
    ),
    **{
        name: ((route,), explanation, f"tests/test_kg_agent_workflows_rest.py::{test}")
        for name, (route, _handler, explanation, test) in KG_NATIVE_QUERY_REST.items()
    },
    "kg_query_reflective": (
        (KG_REFLECTIVE_REST,),
        "native retrieval and critic terminal decisions, Board deadline, iteration and query budget, and Code Traceability access",
        "tests/test_kg_agent_workflows_rest.py::test_reflective_rest_matches_native_graph_loop",
    ),
    "kg_update_cognitive_pending_item": (
        (KG_COGNITIVE_UPDATE_REST,),
        "native generation and item IDs, outcome and evidence metadata, sensitive payload validation, and human-only hold protection",
        "tests/test_kg_agent_workflows_rest.py::test_cognitive_pending_rest_matches_native_validation_and_persists_one_item",
    ),
    "kg_evaluate_bug_cognitive_closure": (
        (KG_BUG_COGNITIVE_REST,),
        "Bug evaluation through the shared verdict service with a native Board scope check and nullable evidence",
        "upstream/core/tests/test_bug_evaluate_s2.py::test_rest_bug_evaluation_matches_native_mcp_verdict",
    ),
    "kg_evaluate_cognitive_readiness": (
        (KG_COGNITIVE_READINESS_REST,),
        "direct native readiness for tracked and untracked artifact references, with generation and enforcement flags",
        "tests/test_kg_agent_workflows_rest.py::test_cognitive_readiness_rest_matches_native_for_tracked_and_untracked_refs",
    ),
    "kg_record_cognitive_skip": (
        ("POST:/api/v1/kg/{board_id}/cognitive-readiness/skip",),
        "human skip workflow and technical debt veto; the legacy MCP entry refuses mutation",
        "upstream/core/tests/test_cognitive_action_center_rest_s3_3.py::test_rest_skip_happy_terminal, test_rest_skip_409_by_dlq_no_write, test_rest_mcp_skip_parity",
    ),
    "kg_clear_cognitive_skip": (
        ("POST:/api/v1/kg/{board_id}/cognitive-readiness/clear",),
        "human reopening of a skipped item with native ledger transition; the legacy MCP entry refuses mutation",
        "upstream/core/tests/test_cognitive_action_center_rest_s3_3.py::test_rest_clear_reopen, test_rest_clear_409_not_skipped",
    ),
    "get_task_conclusions": (
        ("GET:/api/v1/cards/{card_id}",),
        "full Card conclusions with Bug context and tolerant stored impact evidence",
        "upstream/core/tests/test_card_cross_board_hardening.py::test_native_rest_preserves_bug_conclusion_details",
    ),
    "get_activity_log": (
        (BOARD_ACTIVITY_REST, "GET:/api/v1/cards/{card_id}/activity"),
        "Board-wide and Card-scoped views, action and Card filters, compact or sanitized detail, and native signed cursor and offset pagination",
        "upstream/core/tests/test_activity_log_cursor_pagination.py::test_board_activity_rest_matches_native_filters_and_cursor; upstream/core/tests/test_card_cross_board_hardening.py::test_native_rest_preserves_card_scoped_activity",
    ),
    "get_my_profile": (
        (AGENT_SELF_PROFILE_READ_REST,),
        "the bearer key selects the active agent's global profile without caller-supplied IDs or role metadata",
        AGENT_SELF_PROFILE_REST_TEST,
    ),
    "update_my_profile": (
        (AGENT_SELF_PROFILE_UPDATE_REST,),
        "the active agent can edit or clear its own description and objective through the native profile writer",
        AGENT_SELF_PROFILE_REST_TEST,
    ),
    "list_agents": (
        ("GET:/api/v1/agents/board/{board_id}",),
        "assigned agent identity, description, objective and active state for the local operator",
        AGENT_PROFILE_REST_TEST,
    ),
    "list_board_members": (
        ("GET:/api/v1/boards/{board_id}",),
        "full Board response with owner_id and assigned agents for the local operator",
        AGENT_PROFILE_REST_TEST,
    ),
    "list_snapshots": (
        ("GET:/api/v1/ideations/{ideation_id}/snapshots",
         "GET:/api/v1/refinements/{refinement_id}/snapshots"),
        "Ideation and Refinement snapshot fields in REST list responses",
        "upstream/core/tests/test_mcp_mockups_copy_lists_board_scope.py::test_native_rest_snapshots_preserve_legacy_list",
    ),
    "resolve_bug_regression_scenarios": (
        ("GET:/api/v1/cards/{card_id}/regression-scenario-candidates",),
        "read-only candidate preview with affected Task and candidate ID query filters",
        "upstream/core/tests/test_bug_regression_preview.py::test_rest_preview_route_uses_same_candidate_payload",
    ),
    "delete_test_scenario": (
        ("PATCH:/api/v1/specs/{spec_id}",),
        "versioned scenario collection removal with atomic Card unlink and Rejected handoff",
        "upstream/core/tests/test_r01a_spec_crud_uow.py::test_scenario_collection_remove_preserves_native_card_cascade",
    ),
    "delete_screen_mockup": (
        ("PATCH:/api/v1/stories/{story_id}",)
        + tuple(f"PATCH:/api/v1/{kind}s/{{{kind}_id}}" for kind in ("ideation", "refinement", "spec")),
        "Source entity UI removes the selected screen through its existing screen_mockups collection",
        "inventory/r5-a1-design-resources-verification.json",
    ),
    "get_analytics": (
        (BOARD_METRICS_REST,),
        "Board-scoped analytics for the assigned agent, with all eleven native metric variants and the original UTC windows",
        "tests/test_board_metrics_rest.py::test_assigned_board_metrics_match_native_analytics_and_date_windows",
    ),
    "update_spec_entity": (
        ("POST:/api/v1/specs/{spec_id}/structured-entities/{entity_type}",
         "PATCH:/api/v1/specs/{spec_id}/structured-entities/{entity_type}/{entity_id}",
         "POST:/api/v1/specs/{spec_id}/structured-entities/{entity_type}/{entity_id}",
         "POST:/api/v1/specs/{spec_id}/structured-entities/{entity_type}/{entity_id}/impact-preview"),
        "structured child operations, impact acknowledgement and exact Project structure replay across transports",
        "tests/test_structured_spec_transport.py::test_project_structure_collection_replays_across_transports; upstream/core/tests/test_spec_structured_entities.py",
    ),
    "archive_topic": (
        ("PATCH:/api/v1/topics/{topic_id}",), "archived=true",
        "upstream/core/tests/test_r01a_stories_uow.py::test_topic_create_list_update_delete",
    ),
    "restore_topic": (
        ("PATCH:/api/v1/topics/{topic_id}",), "archived=false",
        "upstream/core/tests/test_r01a_stories_uow.py::test_topic_create_list_update_delete",
    ),
    "convert_stories_to_ideation": (
        ("POST:/api/v1/boards/{board_id}/stories/convert-to-ideation",), "Story IDs, links and selected mockups",
        "upstream/core/tests/test_story_refinement_rest_regressions.py::test_story_conversion_endpoint_returns_success_after_persisting",
    ),
    "derive_spec_from_ideation": (
        ("POST:/api/v1/ideations/{ideation_id}/derive-spec",), "Ideation and native Knowledge selection",
        "tests/test_knowledge_propagation_rest_routes.py::test_ideation_derive_uses_native_receipt_and_preserves_delivery_context",
    ),
    "derive_spec_from_refinement": (
        ("POST:/api/v1/refinements/{refinement_id}/derive-spec",), "Refinement and native Knowledge selection",
        "tests/test_knowledge_propagation_rest_routes.py::test_refinement_derive_v2_uses_bounded_retry_and_receipt_projection",
    ),
    "record_ambiguity_assessment": (
        ("POST:/api/v1/ideations/{ideation_id}/quality-assessments",
         "POST:/api/v1/refinements/{refinement_id}/quality-assessments"),
        "closed assessment payload and exact replay of the accepted receipt across REST and native MCP",
        "tests/test_structured_spec_transport.py::test_ambiguity_assessment_replays_and_materializes_questions_once",
    ),
    "get_current_quality_assessment": (
        ("GET:/api/v1/ideations/{ideation_id}/quality-assessments/current",
         "GET:/api/v1/refinements/{refinement_id}/quality-assessments/current",
         "GET:/api/v1/specs/{spec_id}/quality-assessments/current"),
        "subject-specific current assessment and gate projection",
        "tests/test_quality_assessment_routes_contract.py::test_api14_uses_the_shared_current_gate_projection",
    ),
    "list_quality_assessments": (
        ("GET:/api/v1/ideations/{ideation_id}/quality-assessments",
         "GET:/api/v1/refinements/{refinement_id}/quality-assessments",
         "GET:/api/v1/specs/{spec_id}/quality-assessments"),
        "subject-specific assessment lists and typed filters",
        "tests/test_quality_assessment_routes_contract.py::test_quality_rest_optional_kind_filter_obeys_subject_matrix",
    ),
    "list_quality_findings": (
        ("GET:/api/v1/ideations/{ideation_id}/quality-findings",
         "GET:/api/v1/refinements/{refinement_id}/quality-findings",
         "GET:/api/v1/specs/{spec_id}/quality-findings",
         "GET:/api/v1/quality-assessment-receipts/{receipt_id}/findings"),
        "subject and receipt finding pages",
        "tests/test_quality_assessment_routes_contract.py::test_quality_rest_pagination_is_typed_400",
    ),
    **{
        f"{operation}_semantic_guideline_waiver{suffix}": (
            (f"{method}:/api/v1/boards/{{board_id}}/policy-waivers{route}",),
            f"{operation} with the native policy waiver use case",
            "tests/test_skb_b13_policy_governance_rest.py; tests/test_native_semantic_waiver_use_cases.py",
        )
        for operation, suffix, method, route in (
            ("list", "s", "GET", ""),
            ("request", "", "POST", ""),
            ("get", "", "GET", "/{waiver_id}"),
            ("list", "_events", "GET", "/{waiver_id}/events"),
            ("review", "", "POST", "/{waiver_id}/review"),
            ("revalidate", "", "POST", "/{waiver_id}/revalidate"),
            ("revoke", "", "POST", "/{waiver_id}/revoke"),
        )
    },
}


POLICY_DELTAS = {
    "allow_agent_self_answering": (
        "M03/R02", "Allow the same local actor to ask and answer. Retain historical values and authorship.",
    ),
    "reviewer_separation_mode": (
        "M04/M08/R02", "Remove mandatory reviewer separation. Preserve previous policy and audit events.",
    ),
    "require_refinement_ambiguity_gate": (
        "M03/M04/M08/R01/R03/A1-06", "Apply the configured threshold to the current result when completing from Review or Approved.",
    ),
    "delivery_evidence_gate": (
        "M05/M08/R03/R05", "Enforce current scope results in blocking mode. Keep advisory results visible and formal evidence optional.",
    ),
    "require_task_validation": (
        "M08/R01", "Require current passing scenario results when configured. Keep review thresholds for optional execution reviews.",
    ),
    "require_test_task_for_bug": (
        BUG_REGRESSION_BOARD_AUTHORITY,
        "Expose the native Bug regression policy in Board Settings. Accept eligible direct scenarios as well as retained Test Cards.",
    ),
    "bug_test_gate_min_severity": (
        BUG_REGRESSION_BOARD_AUTHORITY,
        "Expose the persisted minimum severity for Bug regression coverage. Apply the native minor, major and critical ordering.",
    ),
    "skip_test_evidence_global": (
        "M08/R05", "Keep checks on explicit validation results and remove any requirement for a formal collector.",
    ),
    "code_traceability.evidence_attestation": (
        "M08/R03", "Preserve configured technical evidence admission and provenance. Remove mandatory formal signed receipts from the Lite workflow.",
    ),
    "code_traceability.target_resolution": (
        "M08/R03", "Preserve configured target resolution and technical receipt currentness. Remove mandatory formal receipts from the Lite workflow.",
    ),
}

CODE_ATTESTATION_ROUTES = frozenset({
    "POST:/code-investigations",
    "POST:/code-investigations/{request_id}/receipts",
    "GET:/code-investigation-receipts",
    "GET:/code-investigation-receipts/{receipt_id}",
    "POST:/code-evidence",
    "GET:/code-evidence",
    "GET:/code-evidence/{evidence_id}",
    "POST:/code-evidence/{evidence_id}/supersede",
    "POST:/specs/{spec_id}/code-evidence-links",
    "GET:/code-traceability-projection",
    "POST:/cards/{card_id}/implementation-targets/{target_id}/resolution-receipts",
    "POST:/cards/{card_id}/implementation-targets/{target_id}/execution-receipts",
})
CODE_ATTESTATION_ROUTE_IDS = frozenset(
    f"api_routes:community:{method}:/api/v1/boards/{{board_id}}{path}"
    for method, path in (route.split(":", 1) for route in CODE_ATTESTATION_ROUTES)
)
CODE_ATTESTATION_DELTA = (
    "M02/M14/A1-01/A1-02",
    "Authenticate active local agent keys for Code Evidence REST operations on assigned boards.",
)

SCOPED_DELIVERY_PROGRESS_DELTA = (
    "M05/A1-05",
    "Show current criterion and scenario progress next to the native delivery proof.",
)

SPEC_VALIDATION_DELTA = (
    "M03/M04/M08/R01/A1-06",
    "Accept native Spec validation from Review with the configured evidence and permissions. Retain Approved as an optional path.",
)
REFINEMENT_AMBIGUITY_DELTA = (
    "M03/M04/M08/R01/A1-06",
    "Accept a Refinement's ambiguity assessment in Review or Approved and retain the configured completion gate.",
)
AMBIGUITY_GATE_VISIBILITY_DELTA = (
    "K06/M08/A1-06/A16",
    "Show the disabled ambiguity gate in the authorized assessment panel using its own Board policy.",
)
QUALITY_REVIEW_DELTA = (
    "M03/M04/M08/R01/A1-06",
    "Accept native Spec validation and Refinement ambiguity assessment from Review. Retain Approved as an optional path.",
)
REFINEMENT_AMBIGUITY_DOCS = {
    "src/okto_pulse/core/mcp/resources/reference/quality-assessments.md": REFINEMENT_AMBIGUITY_DELTA,
    "src/okto_pulse/core/mcp/resources/reference/tool-docs/quality.md": QUALITY_REVIEW_DELTA,
    "src/okto_pulse/core/mcp/resources/workflows/refinements.md": REFINEMENT_AMBIGUITY_DELTA,
}

SPEC_RESOURCE_STATUS_DELTA = (
    "M08/K06/A16/A1-06",
    "Distinguish checks disabled by Board policy from native inapplicability in Spec planning diagnostics. "
    "Explain whether a Board policy or a Spec exception disables Task decomposition.",
)
SPEC_PLANNING_READINESS_DELTA = (
    "M01/M08/K06/A16/A1-06",
    "Show Off and its policy source for planning coverage checks, including the Board-wide Task requirement-link override. "
    "Report the native Architecture N/A mark independently from disabled policy. "
    "Preserve native predicates, per-Task exceptions and Code Evidence integrity checks. "
    "Count Spec coverage exceptions only when they determine an effective gate result. "
    "Report the effective Board or Spec origin when Task decomposition is Off.",
)
LINK_GUIDANCE_DELTA = "Point retained Card and Spec diagnostics to the Lite Task link and Card update tools."

FILE_DELTAS = {
    ("community", "frontend/src/hooks/useBoardRuntimeActivation.ts"): (
        "K01/M11/A62", "Allow the explicit Board switch to outlast temporary graph contention with a bounded backoff for typed busy responses.",
    ),
    ("community", "frontend/src/hooks/useBoardRuntimeActivation.test.tsx"): (
        "K01/M11/A62", "Verify bounded retries, automatic recovery and one terminal busy notification.",
    ),
    ("community", "frontend/src/App.tsx"): (
        "K01/K06/K10/A62", "Pause the active guided tour while the Board settings dialog takes focus. Restore keyboard focus after onboarding and the initial metrics prompt.",
    ),
    ("community", "frontend/src/components/guided-help/GuidedHelpProvider.tsx"): (
        "K01/K10/A62", "Suspend interaction and tracking during a pause. Retain the requested tour step for resumption.",
    ),
    ("community", "frontend/src/components/guided-help/GuidedHelpPopover.tsx"): (
        "K01/K10/A62", "Hide the paused popover and preserve the dialog opener's restored keyboard focus on resume.",
    ),
    ("community", "frontend/src/components/guided-help/types.ts"): (
        "K01/K10/A62", "Type the optional tour pause and hidden popover states.",
    ),
    ("community", "frontend/src/components/guided-help/__tests__/GuidedHelpProvider.test.tsx"): (
        "K01/K10/A62", "Verify guide pause, same-step resumption and focus restoration without dismissal.",
    ),
    ("core", "src/okto_pulse/core/services/spec_planning_readiness.py"): SPEC_PLANNING_READINESS_DELTA,
    ("community", "frontend/src/components/specs/SpecPlanningSummary.tsx"): SPEC_RESOURCE_STATUS_DELTA,
    ("community", "frontend/src/components/specs/__tests__/SpecValidationSummary.test.tsx"): SPEC_RESOURCE_STATUS_DELTA,
    ("community", "tests/test_spec_planning_resource_parity.py"): (
        SPEC_RESOURCE_STATUS_DELTA[0],
        "Verify the Board disablement reason and the native Architecture N/A mark before promotion through REST and MCP.",
    ),
    ("core", "tests/test_kg_global_discovery.py"): ("M01/M11/A39/A68", "Exercise the relocated Grafx router and verify that both orphan and paired legacy WAL bytes block reprovisioning without changes."),
    ("core", "tests/test_rkg04_connectivity_dlq_reprocess.py"): ("M01/M11/A39/A68", "Supply identified Spec children, the native decision reader and an empty architecture population to the retained DLQ replay."),
    ("core", "tests/test_rkg07_replay_regression.py"): ("M01/M11/A39/A68", "Supply the native decision reader and the fixture's empty architecture population to the retained graph and cognition replay."),
    ("core", "tests/test_presets.py"): ("M01", "Check the Reporter preset against the English Observer description already present in the pinned Core source."),
    ("core", "tests/test_mcp_permission_registry.py"): ("M03/M04/M08/R01/A1-06", "Require the exact approved Ideation evaluation, Refinement completion and Spec validation, start and reopen permission leaves."),
    ("community", "tests/test_digest_reconciliation_acceptance.py"): ("M01", "Run the pinned bounded operational-log stage from the single Lite checkout."),
    ("core", "tests/test_mcp_mutation_granular_permissions.py"): ("M01/A03/A68", "Supply the pinned planning manifest and idempotency key for the existing permission precheck."),
    ("core", "tests/test_skb_b14_policy_governance_mcp.py"): ("M01", "Read internal resources from the loaded Core package and verify the pinned termination and tombstone wording."),
    ("core", "tests/test_sdlc_sprint_authority_v2.py"): ("M08/R02", "Verify same-reviewer access, warning compatibility and retained authorship evidence per Board setting."),
    ("core", "tests/test_f05_service_ownership.py"): ("M01", "Run the pinned F05 AST inventory and boundary checks against the loaded Core package."),
    ("core", "tests/test_skm_read_snapshot_closure.py"): ("M01", "Verify the Spec snapshot starts before dependencies and the missing-link projection."),
    ("core", "tests/test_spec_lineage_graph_reconciliation.py"): ("M01/M11", "Provide the empty architecture source for the real KG lineage worker replay."),
    ("core", "tests/test_spec_takedown_ts17_ts27.py"): ("M01/M11", "Supply an empty Spec architecture projection within the pinned takedown race fixture."),
    ("core", "tests/test_ts_1aebc702_b8_resource_lineage_boundary_evidence.py"): ("M01", "Verify the canonical revision stamp and package boundary against the loaded Core source."),
    ("community", "src/okto_pulse/community/adapters/grafx_global_discovery_recovery.py"): ("M01/M11", "Materialize private Global Discovery Board summaries in bounded Grafx transactions with the existing writer fence and full generation validation."),
    ("community", "src/okto_pulse/community/adapters/grafx_global_discovery_runtime.py"): ("M01/M11", "Materialize private Global Discovery Board summaries in bounded Grafx transactions with the existing writer fence and full generation validation."),
    ("community", "src/okto_pulse/community/adapters/grafx_global_recovery_batch.py"): ("M01/M11", "Materialize private Global Discovery Board summaries in bounded Grafx transactions with the existing writer fence and full generation validation."),
    ("community", "tests/test_grafx_global_recovery_batch.py"): ("M01/M11", "Verify Board and digest batching, stable projections and failure atomicity on the native Grafx candidate."),
    ("core", "scripts/run_kg_tick_once.py"): (
        "M01/M11/M12/A66", "Run the native graph tick against initialized Lite storage and hold the serving lock through cleanup.",
    ),
    ("community", "tests/test_kgd01_close_guard_failclosed.py"): (
        "M01/M11/M12/A66", "Exercise the relocated tick command with a live lock, initialized Lite storage and an unowned database.",
    ),
    ("core", "tests/test_r01a_specs_structured_validation_uow.py"): (
        "M01/A03/A68",
        "Send a valid pinned validation request to verify missing and foreign Spec lookups and the absence of audit writes.",
    ),
    ("core", "tests/test_task_rejected_lifecycle_core.py"): (
        "M01/M07/A03/A68",
        "Supply the optional Bug origin in the fixture and verify the pinned Card creation status and pre-write rejection.",
    ),
    ("core", "tests/test_transition_core_authorization.py"): (
        "M01/A03/A68",
        "Verify both pinned permissions for scenario evidence and reject either missing permission before the writer.",
    ),
    **{
        ("core", path): (
            "M01/K17", "Resolve the relocated source through the paired checkout helper and retain the original assertions.",
        )
        for path in CORE_RELOCATED_SOURCE_TESTS
    },
    ("core", "tests/test_kg_health.py"): (
        "M01/K17", "Retain the relocated assertions and verify digest parity independently of unrelated metrics timeouts.",
    ),
    ("core", "src/okto_pulse/core/services/kg_health_service.py"): (
        "M01/M11/K17", "Preserve evaluated native digest parity when the separate graph metrics probe is unavailable.",
    ),
    ("core", "tests/test_kg_spec_draft_canonical_leak.py"): (
        "M01/K17", "Seed stable child IDs and an empty architecture source and history for the retained KG visibility checks.",
    ),
    ("core", "tests/test_r1_tool_compaction.py"): (
        "M01/K17", "Check the measured v0.4.3 native tool count and the exact retained versions of its lazy tool documents.",
    ),
    ("core", "tests/test_scenario_type_fail_closed.py"): (
        "M01/K17", "Run native scenario tests with their operation permissions and verify redaction of undeclared input fields.",
    ),
    ("core", "tests/test_scenario_type_rest_contract.py"): (
        "M02/K15/K17", "Verify an explicit Draft repair persists a valid legacy scenario type through the existing REST route.",
    ),
    ("core", "tests/test_scenario_verification_method.py"): (
        "M08/K15/K17", "Verify implicit Draft repair fences the raw scenario collection under the Spec lock.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/quality_assessment.py"): AMBIGUITY_ASSESSMENT_REPLAY_DELTA,
    ("core", "src/okto_pulse/core/domain/quality_assessment.py"): (
        AMBIGUITY_ASSESSMENT_REPLAY_DELTA[0], "Carry the immutable assessment input digest in a replay lookup result.",
    ),
    ("community", "src/okto_pulse/community/api/analytics.py"): (
        BOARD_METRICS_AUTHORITY,
        "Add the original Board metric projections through a Board-scoped agent REST endpoint. "
        "Serialize canonical coverage fields supplied by Core, including Decision verification.",
    ),
    ("community", "src/okto_pulse/community/api/analytics_transport.py"): (
        "M10/K17", "Declare the two optional Decision evidence fields already produced by Core for canonical coverage.",
    ),
    ("community", "tests/test_analytics_a3_a4_transport.py"): (
        "M10/K17", "Exercise the canonical coverage response model with its HTTP serialization options.",
    ),
    ("community", "src/okto_pulse/community/inbound/rest_adapter.py"): (
        BOARD_METRICS_AUTHORITY,
        "Allow a REST handler to carry a proven agent Board grant to the native analytics reader. "
        + DELIVERY_CLOSEOUT_REST_GUIDANCE,
    ),
    ("community", "tests/test_delivery_readiness_error_routes.py"): (
        "M02/R08/K17", "Verify followable REST readiness actions and the original native closure diagnostics.",
    ),
    ("community", "tests/test_delivery_report.py"): (
        "M02/R08/K17", "Verify the current Card recovery route on a rejected atomic Delivery report.",
    ),
    **{
        ("community", path): DELIVERY_READINESS_REST_ACTIONS
        for path in (
            "frontend/src/components/code-traceability/DeliveryReadinessIssues.tsx",
            "frontend/src/components/code-traceability/readinessDiagnostic.ts",
            "frontend/src/types/delivery-readiness.ts",
            "frontend/src/components/code-traceability/__tests__/DeliveryReadinessIssues.test.tsx",
            "tests/test_delivery_readiness_surfaces.py",
        )
    },
    **{
        ("core", path): ("M01/" + DELIVERY_READINESS_REST_ACTIONS[0], DELIVERY_READINESS_REST_ACTIONS[1])
        for path in ("src/okto_pulse/core/application/use_cases/delivery_evidence.py",
                     "src/okto_pulse/core/services/delivery_readiness.py")
    },
    ("community", "src/okto_pulse/community/adapters/delivery_resume_reader.py"): (
        "M01/M02/R08/K15/K17", "Share the retained native resume budget with the Lite REST projection.",
    ),
    ("community", "tests/test_delivery_progress_read.py"): (
        "M02/R08/K17", "Verify the current REST resume actions and all retained native history fields.",
    ),
    ("community", "tests/test_delivery_resume_limits.py"): (
        "M02/R08/K15/K17", "Verify that REST resume still bounds multibyte manifests and preserves the progress cursor.",
    ),
    ("community", "tests/test_delivery_resume_related_tests.py"): (
        "M02/R08/K17", "Verify that the REST resume action preserves the related Test Card ledger scope.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/base.py"): (
        BOARD_METRICS_AUTHORITY, "Record a verified Board grant in the use case actor context.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/board_access.py"): (
        BOARD_METRICS_AUTHORITY, "Accept the explicitly verified grant only for the bound agent and Board in the matching realm.",
    ),
    ("core", "tests/test_r01a_mcp_ideation_uow.py"): (
        "M03/R02/K12", "Verify same-agent Ideation answers, retained option validation and both audit actors.",
    ),
    ("core", "tests/test_r01a_mcp_refinement_uow.py"): (
        "M01/M03/R02/K12",
        "Verify same-agent Refinement answers, option validation, both audit actors and the shared context projection.",
    ),
    ("core", "tests/test_mcp_context_projection.py"): (
        "M01/M02/M09/K17",
        "Exercise the same context contracts after resolving projection fixture dependencies from the shared module.",
    ),
    ("core", "tests/test_mcp_current_validation_context.py"): (
        "M01/M02/M09/K17",
        "Exercise the unchanged validation policy projection through the shared context module.",
    ),
    ("core", "tests/test_story_refinement_rest_regressions.py"): (
        "M02/R08/K15/K17", "Exercise reversible Topic archive with linked Stories and both Story conversion branches.",
    ),
    ("community", "src/okto_pulse/community/adapters/test_evidence.py"): (
        "M02/R08/K17", "Describe the existing bounded replay used by both transports.",
    ),
    ("community", "tests/test_verification_issuance_rest_transactions.py"): (
        "M02/R08/K15/K17", "Exercise inline REST replay with the native authority and separate reservation transaction.",
    ),
    ("community", "src/okto_pulse/community/api/quality_assessments.py"): (
        "M02/R08/K17",
        "Accept the evaluated rule count on Requirement Lint writes and the native cursor on optional subject quality pages.",
    ),
    ("community", "src/okto_pulse/community/api/cards.py"): (
        "M02/M07/M08/R08/K17",
        "Apply native regression candidate selection and preserve the Code Traceability gate diagnosis on Card moves.",
    ),
    ("core", "tests/test_r4_imp4_gate_readiness.py"): (
        "M03/M08", "Assert Spec Validation gate admission from Review and Approved and exercise checklist projection with the native read permission.",
    ),
    ("core", "tests/test_r5_test2_context_skip_overrides_readonly.py"): (
        "K15/M11", "Seed the cognitive skip through the native ledger item with its required artifact identity.",
    ),
    ("community", "tests/test_c10_topic_group_counts.py"): (
        "M14/K05/K15", "Verify native Topic create, edit, deletion and Board-contained merge while preserving Story-Ideation links.",
    ),
    ("core", "tests/test_r01a_mcp_spec_uow.py"): (
        "K12/K15", "Supply native Spec edition and evaluation deletion permission for history and valid planning inputs for the cross-board write rejection.",
    ),
    ("core", "tests/test_spec_evaluation_rest_parity.py"): (
        "M01/M03/K12", "Read the installed Core writer and verify the native Review admission with Draft rejection.",
    ),
    ("core", "tests/test_r01a_specs_knowledge_qa_eval_uow.py"): (
        "M03/R02/K12", "Verify the authorized same-actor Spec answer while preserving both attribution fields.",
    ),
    ("core", "src/okto_pulse/core/domain/verification_currentness.py"): (
        "M01/M05/M08/K15/A1-05/A1-07",
        "Publish authenticated native HTTP replay with manifest identity while retaining exact source-based applicability for delivery credit.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_policy_subject_versioning.py"): (
        "M01/M05/M08/K15/A1-05/A1-07",
        "Fence scenario status and evidence with the scenario policy epoch while reserving the Spec revision for changes to authored content.",
    ),
    ("community", "tests/test_scenario_readiness_currentness.py"): (
        "M05/M08/K15/A1-07",
        "Refresh the post-adoption fixture through native verification and run the original invalidation assertions with an authenticated writer.",
    ),
    ("community", "tests/test_scenario_verification_method.py"): (
        "M05/M08/K15/K17/A1-07",
        "Exercise native HTTP issuance, publication and exact retry while checking that an operational observation grants no source-bound credit.",
    ),
    ("community", "scripts/r05e_community_preservation_smoke.py"): (
        "M01/M02/K17/R07/R08",
        "Run the offline preservation smoke against the active package roots and verify the Lite public catalog alongside the preserved native operations.",
    ),
    ("community", "scripts/release_runtime_matrix_probe.py"): (
        "M01/K17/R07",
        "Run the same SQLite and projection release matrix against the active Lite or legacy package roots.",
    ),
    ("community", "tests/test_release_credential_handoff.py"): (
        "M01/M12/K15",
        "Exercise credential-handoff rejection using a compatible local store identity before any database initialization.",
    ),
    ("community", "tests/test_retired_public_rebuild.py"): (
        "M01/R07",
        "Verify the Lite console entry and the absence of the retired public recovery command in the installed distribution.",
    ),
    ("community", "tests/test_spec_takedown_ts17_ts27.py"): (
        "M01/M12/K15",
        "Claim a disposable Lite home before asserting that a live-lock owner blocks the second serve command and preserves the queue.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/runtime_worker_gate.py"): (
        "M01/R07",
        "Scan the original processor boundary and both Lite application entry files after the package relocation.",
    ),
    ("core", "tests/test_lifespan_replay_boundary_03b.py"): (
        "M01/R07",
        "Verify the consolidated Core scan and retain private tick import rejection on both supported source layouts.",
    ),
    ("community", "tests/test_r05b_community_adapters.py"): (
        "M01/R07",
        "Check the original Community adapter ownership at the loaded Lite package path.",
    ),
    ("community", "tests/test_r08c_worker_registry.py"): (
        "M01/R07",
        "Require that the worker boundary scanner inspects both relocated application entry files and Core processors.",
    ),
    ("community", "tests/test_ska_permission_lineage_adapter.py"): (
        "M01/R07",
        "Check the active Core package against the resolved source tree.",
    ),
    ("community", "tests/test_skb3_semantic_guideline_persistence.py"): (
        "M01/K07",
        "Load the original policy guide from the active Core resource package.",
    ),
    ("community", "tests/test_readiness_diagnostic_scenarios.py"): (
        "M01/R07",
        "Dispatch the same diagnostic cases from the consolidated Core test tree and retain the paired checkout path.",
    ),
    ("community", "tests/test_native_verification_context.py"): (
        "K15/K17/A1-04/A1-05",
        "Reserve and publish native verification before checking inherited and promoted obligations. Publish the native readiness generation for the browser and verify association replay and partial coverage across REST and MCP.",
    ),
    ("community", "tests/test_installed_delivery_browser.py"): (
        "M01/K15/K17/A1-04/A1-05",
        "Verify the single installed wheel and its served frontend. Initialize a disposable Lite home and verify the native Delivery record through browser and persistence checks.",
    ),
    ("community", "tests/test_native_verification_applicability.py"): (
        "K15/K17/A1-05",
        "Reserve and publish native current proof while verifying that a fresh signature for an older scenario cannot satisfy the revised scope.",
    ),
    ("community", "tests/test_package_version_adapter.py"): (
        "M01/R07", "Verify unified installed metadata, unknown-distribution handling and the preserved Core composition override.",
    ),
    ("community", "tests/test_native_mixed_verification.py"): (
        "K15/K17/A1-05", "Reserve and publish the mixed native report before checking criterion-specific current proof.",
    ),
    ("community", "tests/test_native_operational_partial_failure.py"): (
        "K15/K17/A1-05", "Reserve and publish the operational report before checking that partial telemetry gives no proof.",
    ),
    ("core", "tests/conftest.py"): (
        "M01/K17",
        "Resolve the Core suite source directory from its retained upstream/core harness.",
    ),
    ("core", "tests/r2_scenario_helpers.py"): (
        "M01/K15/K17",
        "Materialize stable native requirement and criterion IDs in the retained scenario fixtures.",
    ),
    ("core", "tests/test_activity_log_cursor_pagination.py"): (
        "M02/M14/R08/K15/K17",
        "Compare Board activity REST filtering, cursor order and scope with native activity reads.",
    ),
    ("core", "tests/test_e2e043_contracts.py"): (
        "M01/K17",
        "Resolve the retained native MCP tool documentation from the monorepo source root.",
    ),
    ("core", "tests/test_kg_03a_3_outcome_validator.py"): (
        "M01/K17",
        "Scan the relocated Core service tree for the unique outcome update command.",
    ),
    ("core", "tests/test_project_structure_agent_protocol.py"): (
        "M01/K17",
        "Resolve the native project-structure tool and protocol files in the relocated Core.",
    ),
    ("core", "tests/test_r17_core_settings_defaults_gate.py"): (
        "M01/K17",
        "Read effective Core settings declarations from the consolidated source tree.",
    ),
    ("core", "tests/test_spec_takedown_ts1_ts8.py"): (
        "M01/K15/K17",
        "Use canonical structured criteria for the original Spec take-down fixtures and release cached Grafx participants between independent scenarios.",
    ),
    ("community", "tests/conftest.py"): (
        "M01/K17",
        "Default the Community suite to the merged source root and retain explicit Core checkout configuration.",
    ),
    ("community", "tests/test_af09_mcp_trace_sink_adapter.py"): (
        "M02/R08/K17",
        "Check that the Lite serving entry point still forwards its MCP trace sink.",
    ),
    ("community", "tests/test_af41_serving_boundary.py"): (
        "M01/M02/R08/K17",
        "Exercise dual listeners, claimed data home and trace admission through the Lite host.",
    ),
    ("community", "tests/test_amendment_storage_upgrade.py"): (
        "M01/M08/R07/K15/K17",
        "Keep the frozen SQLite conversion contracts and test the explicit Lite progress copy.",
    ),
    ("community", "tests/test_c5_list_routes_pagination.py"): (
        "M02/R08/K17",
        "Compare the Lite Story page to the native REST order, search and Board scope.",
    ),
    ("community", "tests/test_cli_storage_guidance.py"): (
        "M01/R07/K15/K17",
        "Check the Lite data-home guard and incompatibility guidance on disposable installations.",
    ),
    ("community", "tests/test_code_traceability_persistence.py"): (
        "M01/K09/K17/A1-01",
        "Scan the installed Code Traceability adapter for the unchanged local-acquisition boundary.",
    ),
    ("community", "tests/test_code_traceability_rest.py"): (
        "M08/M14/R08/K15/K17/A1-01",
        "Verify native Code Evidence and execution writes with Board membership, saved receipt policies and typed completion conflicts on Cards and Refinements.",
    ),
    ("community", "tests/test_community_cold_start_atomic_publication.py"): (
        "M01/M02/R08/K17",
        "Inject the Lite host startup failure at the retained atomic publication boundary.",
    ),
    ("community", "tests/test_f16_saas_closure.py"): (
        "M01/R07/K17",
        "Assert the distribution audit scans every source file in the relocated Core package.",
    ),
    ("community", "tests/test_joint_recovery_snapshot.py"): (
        "M01/R07/K15/K17",
        "Verify the complete backup carries Grafx generations, SQLite and attachment bytes.",
    ),
    ("community", "tests/test_kg_power_rest_authorization.py"): (
        "M02/M11/M14/R08/K15/K17",
        "Extend retired-Board denial coverage to the retained Knowledge power reads.",
    ),
    ("community", "tests/test_kg_query_policy_transports.py"): (
        "M11/K15/K17",
        "Verify rounded query budgets remain within the board-scoped deadline.",
    ),
    ("community", "tests/test_lineage_dependency_graph.py"): (
        "M02/R08/K03/K04/K17",
        "Verify Lite lineage batching through the same native relationship graph.",
    ),
    ("community", "tests/test_lineage_query_transport.py"): (
        "M02/R08/K03/K04/K09/K17",
        "Compare paged lineage, scoped reads and operational guides through native projections.",
    ),
    ("community", "tests/test_r08a_mcp_auth_adapter.py"): (
        "M14/R04/K15/K17",
        "Verify the local credential projection authenticates without changing key usage or returning role permissions.",
    ),
    ("community", "tests/test_readiness_schema_upgrade.py"): (
        "M01/M08/R07/K15",
        "Verify the explicit copy chain preserves the original database and only admits the current schema.",
    ),
    ("community", "tests/test_recovery_storage_references.py"): (
        "M01/R07/K09/K15",
        "Restore and rebase attachment references without changing the source home or verified backup.",
    ),
    ("community", "tests/test_reflective_query_adapters.py"): (
        "M11/K15/K17",
        "Exercise the declared reflective query deadline while retaining the rejected terminal result.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_spec_dependency.py"): (
        "M01/M08/K06/A1-06/A1-07",
        "Record the current semantic subject revision in the same transaction as each successful Spec dependency edit.",
    ),
    ("community", "tests/test_skm_spec_dependency_persistence.py"): (
        "M02/R08/K04/K15/K17/A1-06/A16",
        "Compare native and REST Spec dependency ledgers and verify Lite precedence uses native revisions and rejects request ID reuse across add and remove. Verify semantic editor attribution for each committed version.",
    ),
    ("community", "tests/test_skm_spec_dependency_schema.py"): (
        "M05/M08/K15",
        "Check the dependency census remains unique in the revised trigger manifest.",
    ),
    ("community", "tests/test_spec_evaluation_reopen_characterization.py"): (
        "M03/M05/M08/K15",
        "Exercise resuming a completed Spec while retaining its own review evidence.",
    ),
    ("community", "tests/test_spec_planning_policy_parity.py"): (
        "M03/M08/K07/K15",
        "Verify the optional Review transition freezes and enforces the native guideline scope.",
    ),
    ("community", "tests/test_sqlalchemy_checklist.py"): (
        "M02/R08/K15/K17",
        "Compare native checklist bindings, writes and receipts through the retained REST surface.",
    ),
    ("community", "tests/test_storage_upgrade_v043.py"): (
        "M01/M08/R07/K15",
        "Keep the frozen SQLite 405-to-406 conversion and require the explicit later upgrades.",
    ),
    ("community", "tests/test_test_card_creation_surfaces.py"): (
        "M03/M05/K11/K15",
        "Verify Test creation works under both Approved and execution states with one planning entry.",
    ),
    ("core", "pyproject.toml"): (
        "M01/R07", "Consolidate Core package metadata and dependencies into the sole root distribution.",
    ),
    ("core", "uv.lock"): (
        "M01/R07", "Consolidate the Core resolution into the root lock for the single distribution.",
    ),
    ("community", "frontend/package.json"): (
        "M01/R07/A1-10", "Generate and verify Mermaid preview assets with the existing frontend build and test commands.",
    ),
    ("community", "frontend/tests/e2e/lineage-without-sprints.spec.ts"): (
        "K03/K04/K17/A1-11", "Exercise the board activation and revision probes while retaining the lineage navigation and read-side assertions.",
    ),
    ("community", "frontend/tests/e2e/onboarding.spec.ts"): (
        "K01/A62", "Assert the accessible welcome heading, live announcement and all four onboarding slides before dismissal.",
    ),
    ("community", "frontend/src/components/code-traceability/TaskDeliveryMatrix.tsx"): (
        "K01/A62", "Group each delivery metric in its definition and make the overflowing requirement matrix keyboard-scrollable.",
    ),
    ("community", "frontend/src/components/code-traceability/DeliveryReadinessView.tsx"): (
        "K01/A62", "Keep the Kanban Delivery opener mounted and outside the tab order while its modal is open.",
    ),
    ("community", "frontend/src/components/code-traceability/useBoardDeliveryReadiness.ts"): (
        "K01/A62", "Pause the Board projection while the Card modal is open without dropping its authorized focus return target.",
    ),
    ("community", "frontend/src/components/kanban/KanbanBoard.tsx"): (
        "K01/A62", "Keep open-state focus management separate from authorization for Board delivery readiness reads. Enable keyboard drag through the same Board drop handler and reset the drag on cancellation.",
    ),
    ("community", "frontend/src/components/kanban/__tests__/KanbanBoard.impactEvidence.test.tsx"): (
        "K01/A62/A68", "Verify the Board delivery readiness hook keeps authorization and modal suspension separate across open and close.",
    ),
    ("community", "frontend/explore.spec.ts"): (
        "K01/K02/K14/K16",
        "Assert the selected Board, default Stories pane and all five stage entries in the shipped application.",
    ),
    ("community", "frontend/explore2.spec.ts"): (
        "K01/K09/K14/K17",
        "Verify the native Knowledge Graph entry and its four views, then return to the Board with Escape.",
    ),
    ("community", "frontend/test_kg.spec.ts"): (
        "K01/K09/K14/K17",
        "Verify the native English Knowledge Graph help, section alignment, and event-driven Spec and Card projection. Record the missing legacy route family separately.",
    ),
    ("community", "frontend/tests/e2e/delivery-readiness.spec.ts"): (
        "K01/A62", "Exercise persisted readiness, native evidence navigation and accessibility through the current Kanban and Coverage flows.",
    ),
    ("community", "frontend/tests/e2e/graph-empty-states.spec.ts"): (
        "K01/K09/K14/K17/A59/A60/A62",
        "Verify the native empty response, filtered-empty state, retry, mobile guidance and keyboard access to the graph controls.",
    ),
    ("community", "frontend/tests/e2e/graph-filters.spec.ts"): (
        "K01/K09/K14/K17",
        "Verify independent edge switches and live minimum relevance filtering on the retained Board graph.",
    ),
    ("community", "frontend/tests/e2e/graph-layout.spec.ts"): (
        "K01/K09/K14/K17/A59/A60",
        "Exercise ForceAtlas2 positions, rerun the retained layout and open in-viewport node details on a narrow Sigma canvas.",
    ),
    ("community", "frontend/tests/e2e/graph-pagination.spec.ts"): (
        "K01/K09/K14/K17",
        "Verify native node-limit refetch and cursor-driven append and deduplication with a reproducible second page.",
    ),
    ("community", "frontend/tests/e2e/graph-selection.spec.ts"): (
        "K01/K09/K14/K17",
        "Exercise Sigma selection, neighbor highlighting, clearing selection and the native detail panel with actual pointer input.",
    ),
    ("community", "frontend/tests/e2e/graph-tooltip.spec.ts"): (
        "K01/K09/K14/K17",
        "Exercise the pinned Sigma hover delay, tooltip removal and inline preview with actual pointer input.",
    ),
    ("community", "frontend/tests/e2e/kg-canvas-auto-update.spec.ts"): (
        "K01/K09/K14/K17",
        "Deliver a controlled commit frame to the real event consumer and verify refetch and the Apply indicator.",
    ),
    ("community", "frontend/tests/visual/graph-canvas.spec.ts"): (
        "K01/K09/K14/K17/A59",
        "Compare the shipped Sigma canvas in light and dark with matching inputs and fixed ForceAtlas2 iterations.",
    ),
    ("community", "frontend/tests/canvas/delivery-evidence.spec.ts"): (
        "K01/K15/K17/A1-04/A1-05",
        "Exercise the persisted projection and detailed rollup, record the signed association through the native Card route and read it back in the Card history panel.",
    ),
    ("community", "frontend/tests/e2e/installed-delivery.spec.ts"): (
        "M01/K01/K15/K17/A1-04/A1-05/A62",
        "Exercise the installed SPA's Spec Coverage and Test Card Delivery views. Associate native test evidence over REST and verify replay, UI readback and unchanged proof coverage. Verify keyboard disclosure and native readback in six Spec sections at desktop and mobile widths.",
    ),
    ("community", "scripts/benchmark_readiness_fixture.py"): (
        "M01/K17", "Resolve the retained readiness benchmark imports in the consolidated package layout.",
    ),
    ("community", "scripts/check_readiness_rollback.py"): (
        "M01/K17", "Run the original rollback assessment from the monorepo source root.",
    ),
    ("community", "scripts/stress_readiness_fixture.py"): (
        "M01/K17", "Resolve the retained readiness stress fixture imports in the consolidated package layout.",
    ),
    ("community", "tests/repo_layout.py"): (
        "M01/K17", "Allow fixture source resolution from the monorepo and retain the paired checkout fallback.",
    ),
    ("community", "tests/test_single_agent_spec_execution.py"): (
        "M01/K15/K17/A1-05", "Use the fixture database to reserve native verification while retaining the full MCP Draft-to-Done flow.",
    ),
    ("community", "tests/test_native_br_verification_reuse.py"): (
        "K15/K17/A1-05", "Exercise native reservation, authenticated publication and shared verification across the delivery obligations.",
    ),
    ("community", "scripts/measure_m4_non_public_vector_indexes.py"): (
        "M01/K09/K17",
        "Resolve the consolidated Core and Lite source trees when recording the native Grafx measurements.",
    ),
    ("community", "tests/test_m4_non_public_vector_measurement_driver.py"): (
        "M01/K09/K17",
        "Verify exact dependency source origins from an independent directory without PYTHONPATH.",
    ),
    ("community", "src/okto_pulse/community/adapters/materialization_health_observability.py"): (
        "M01/K09/K17",
        "Keep the mutation guard observation timeout within its native limit when the clock does not advance.",
    ),
    ("community", "tests/test_materialization_health_observability.py"): (
        "K09/K17",
        "Cover the mutation guard when consecutive monotonic readings return the same value.",
    ),
    ("community", "tests/test_recovery_materialization_observation.py"): (
        "K09/K17",
        "Verify the unchanged recovery deadline using the actual monotonic clock interval.",
    ),
    ("core", "tests/test_skb_b13_policy_governance_use_cases.py"): (
        "A1-13/K07",
        "Verify import and export authorization and the custom metric import denial before persistence access.",
    ),
    ("community", "tests/test_mcp_host_adapter.py"): (
        "M02/R08/K17",
        "Require the Lite-owned public MCP host and preserve the Core transport ownership boundary.",
    ),
    ("community", "src/okto_pulse/community/adapters/credential_surface_gate.py"): (
        "M01/M12/M14/K17",
        "Scan the relocated package and preserve the reveal-once authorization and legacy source audits.",
    ),
    ("community", "tests/test_hnd2_credential_surface_gate.py"): (
        "M01/M12/M14/K17",
        "Verify credential output guards and reveal-once initialization in the Lite package and local SQLite home.",
    ),
    ("community", "tests/test_issue_84_88_regressions.py"): (
        "M12/K15",
        "Check acceptance in the isolated Lite default home and preserve the legacy location.",
    ),
    ("community", "tests/test_grafx_projection_active_set.py"): (
        "M01/R07/K17", "Verify that the real Grafx provider is imported from this monorepo checkout.",
    ),
    ("community", "tests/test_verification_currentness_invalidation.py"): (
        "M05/M07/M08/K15/A1-05/A1-07",
        "Verify stale and inconclusive evidence in Lite progress and current signed evidence in Bug regression.",
    ),
    ("community", "tests/test_global_discovery_recovery_runtime_composition.py"): (
        "M01/K05/K17", "Verify installed trigger SQL against the preserved v0.4.3 revision manifest.",
    ),
    ("community", "tests/test_governed_artifact_deletion_persistence.py"): (
        "M01/K05/K17", "Verify tombstone participation under the pinned v10 trigger manifest.",
    ),
    ("community", "tests/test_f09_graph_adapters.py"): (
        "M01/R07/K17", "Resolve the monorepo packages when checking graph backend ownership and DDL.",
    ),
    ("community", "tests/test_global_discovery_recovery_lifespan.py"): (
        "M01/R07/K17", "Inspect the relocated app lifecycle and verify the native recovery shutdown order.",
    ),
    ("community", "tests/test_execution_contract_integration.py"): (
        "M01/K15/A1-05", "Publish verification for the adopted scope before selecting signed proof in the integration test.",
    ),
    ("community", "tests/test_f01_community_orm_ownership.py"): (
        "M01/M05/M07/K15", "Verify the exact inherited metadata and the four additions to the current Lite schema.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_schema_contract.py"): (
        "M01/M05/M07/K15", "Record the exact current ORM metadata digest alongside the inherited Community digest.",
    ),
    ("core", "tests/test_test_scenario_lifecycle.py"): (
        "M01/M05/M08/K15/A1-05/A1-07", "Exercise native scenario publication and scoped Lite progress with authenticated evidence.",
    ),
    ("core", "tests/test_evidence_v2_gate_integration.py"): (
        "M01/M05/M08/K15/A1-05/A1-07",
        "Publish authenticated scenario results and verify that failed Test Card execution follows the delivery policy without adding validation credit.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_verification_currentness.py"): (
        "M01/M05/M06/M07/M08/K15/A1-05/A1-07",
        "Project authenticated operational outcomes and stale history for shared progress and Bug regression.",
    ),
    ("community", "tests/test_delivery_execution_sets.py"): (
        "M01/K15/A1-05", "Provide native verification fixtures for scenarios seeded in the disposable Community test schema.",
    ),
    ("community", "tests/test_delivery_readiness_rejections.py"): (
        "K05/K15/A1-07", "Retain rejection of missing or conflicting run bindings and verify that exact duplicates add no credit.",
    ),
    ("community", "tests/test_delivery_selection.py"): (
        "M01/M06/K15/A1-05/A1-07", "Initialize native verification before checking current credit and selection history across scope changes.",
    ),
    ("community", "tests/test_delivery_contributions.py"): (
        "M01/M05/K15/A1-05", "Compose verification subject state for the retained contribution and maturity assertions.",
    ),
    ("community", "tests/test_delivery_readiness_authorization.py"): (
        "M01/M05/M08/K15/A1-07", "Pin bounded readiness reads including verification state and basis heads.",
    ),
    ("community", "tests/test_delivery_batch.py"): (
        "M01/M02/K15/A1-05", "Use the native transaction boundary in the retained REST and MCP batch parity test.",
    ),
    ("community", "tests/test_delivery_progress.py"): (
        "M01/M02/K15/A1-05", "Use native transaction admission and assert Spec version stability from the persisted fixture baseline.",
    ),
    ("core", "tests/test_native_projection_preparation.py"): (
        "M01/K15/K17", "Supply complete empty architecture inputs to the focused native source projection tests.",
    ),
    ("core", "tests/test_task_requirement_link_gate.py"): (
        "M08/K05/R07", "Exercise the existing requirement-link and Board scope rules on the canonical Card start transition.",
    ),
    ("core", "tests/test_validation_gates_unchanged.py"): (
        "M03/M04/M08/R01/R07/A1-06", "Pin the relocated Spec validation gate with its authorized Review and Approved sources.",
    ),
    ("community", "tests/test_completion_authenticated_delivery.py"): (
        "M01/K15/A1-05", "Publish the real health probe through native verification after its Card and Spec basis is finalized.",
    ),
    ("community", "tests/test_delivery_evidence_integration.py"): (
        "M01/K15/A1-05",
        "Allow the shared verification fixture to sign a real product observation and to reserve and publish proof for the caller's explicit Board and Spec.",
    ),
    ("core", "tests/test_r5_impl3_qa_role_separation.py"): (
        "M03/R02/K15", "Verify same-actor Q&A attribution, stored historical settings, Board scope and transport audit.",
    ),
    ("core", "tests/test_skb_b10_policy_transition_transport.py"): (
        "M01/R07", "Resolve the relocated native server for the existing policy rejection handler checks.",
    ),
    ("core", "tests/test_spec_coverage_cancelled_filter.py"): (
        "M07/R06/K05/A1-06", "Verify Spec linkage through active Tasks, Tests and Bugs and exclusion of archived or cancelled Cards.",
    ),
    ("core", "src/okto_pulse/core/application/processors/deterministic_kg.py"): (
        "M01/M11/K15/A1-04", "Validate native decision IDs before indexing explicit supersedence in KG projection.",
    ),
    ("community", "tests/test_sqlalchemy_research_decision_ledger.py"): (
        "M02/R08/K17/A1-04", "Compare native MCP and REST pagination over the same persisted decision entries. Verify REST append, replay and supersedence against the same ledger.",
    ),
    ("community", "tests/test_c7_rdl_erasure_contract.py"): (
        "M01/R07/K15", "Compose the native projection fence before testing relational Board erasure ordering.",
    ),
    ("community", "frontend/src/components/traceability/LineageGraphModal.tsx"): (
        "K03/K13/A1-11/A13/A27/A62",
        "Keep nested graph links reachable and give the existing controls and legends space on narrow viewports in both dialog layouts.",
    ),
    ("community", "frontend/src/components/traceability/__tests__/LineageGraphModal.test.tsx"): (
        "K03/A1-11/A27/A62", "Supply the entity modal stack to the existing lineage test harness.",
    ),
    ("core", "tests/test_kg_mcp_list_cognitive_pending_items.py"): (
        "M01/M02/R08/K17", "Gate access before opening storage through the shared cognitive pending page reader.",
    ),
    ("core", "tests/kg_schema_testing.py"): (
        "M01/K15/K17", "Release dedicated Grafx query participants when disposing a test graph composition.",
    ),
    ("core", "tests/test_kg_query_contract_v1.py"): (
        "M01/K17", "Resolve the relocated native Knowledge Graph tool documentation for the machine-readable contract checks.",
    ),
    ("community", "src/okto_pulse/community/adapters/grafx_database_pool.py"): (
        "M01/M11/K17/A39", "Let existing-only observers skip a contended pool without opening or changing a participant.",
    ),
    ("community", "src/okto_pulse/community/adapters/routed_board_graph_composition.py"): (
        "M01/M11/K15/K17/A39", "Prepare cold Grafx reader lanes through fenced checkpoint recovery and try alternate prepared lanes before waiting on a contended pool.",
    ),
    ("community", "tests/test_routed_board_graph_composition.py"): (
        "M01/M11/K15/K17/A39", "Verify fenced checkpoint recovery and existing-only admission during an unrelated Board open.",
    ),
    **{
        ("core", f"tests/{name}"): (
            "M01/K17/A1-01", "Resolve the actual Core source and preserve the original source-acquisition checks.",
        )
        for name in (
            "test_code_traceability_application.py", "test_code_traceability_contracts.py",
            "test_code_traceability_mcp_surface.py",
        )
    },
    ("core", "tests/test_code_traceability_events_kg.py"): (
        "M01/K17/A1-01", "Check the unmodified 64-name event registry from the pinned Core tag.",
    ),
    **{
        ("core", f"tests/{name}"): (
            "M01/K15/K17", "Seed cognitive records with the native persisted item serializer.",
        )
        for name in (
            "test_cognitive_action_center_s3_1.py",
            "test_cognitive_mcp_tools_s3_2.py",
            "test_r5_imp2_skip_overrides.py",
            "test_r5_test1_mcp_skip_fails_closed.py",
            "test_r5_test3_human_controls_and_blocker_visibility.py",
        )
    },
    ("core", "tests/test_cognitive_closeout_service_wiring.py"): (
        "M01/K15/K17", "Link the Task fixture to its Spec requirement before testing cognitive completion.",
    ),
    **{
        ("core", f"tests/{name}"): (
            "M01/K15", "Exercise public Card moves in the canonical active column while retaining legacy row coverage.",
        )
        for name in ("test_card_resequence.py", "test_card_resequence_contract.py")
    },
    **{
        ("community", f"tests/{name}"): (
            "M02/R08/K17/A1-04",
            "Compare the retained REST and native MCP contract under the same scoped fixture.",
        )
        for name in (
            "test_architecture_classification_review.py",
            "test_architecture_classification_transports.py",
            "test_requirement_verification_read.py",
        )
    },
    ("core", "src/okto_pulse/core/kg/primitives.py"): (
        "M01/M02/M11/R08/K15/K17",
        "Verify any explicit Board binding before checking the session owner or lifecycle.",
    ),
    ("core", "src/okto_pulse/core/mcp/kg_tools.py"): (
        "M01/M02/M11/R08/K15/K17",
        "Reuse the native guarded commit coordinator and cognitive pending page reader across MCP and REST.",
    ),
    ("core", "tests/test_r01a_mcp_consolidation_uow.py"): (
        f"M01/{CONSOLIDATION_AUTHORITY}",
        "Verify guarded consolidation, native field bindings, active key authentication and safe request errors over the shared transports.",
    ),
    **{
        ("core", f"tests/{file}"): (
            "M01/M02/M11/R08/K15/K17",
            "Verify the original guarded commit contract through the shared module and transport adapters.",
        )
        for file in (
            "test_e2e043_cognitive_transactions.py", "test_e2e043_kg_boundaries.py",
            "test_kg_mcp_acl_safe_write.py",
        )
    },
    ("community", "tests/test_distribution_compatibility.py"): (
        "M01/R07",
        "Verify the single installed wheel and its embedded Core mismatch before runtime initialization.",
    ),
    ("community", "tests/test_frontend_release_version.py"): (
        "M01/M13/R07",
        "Verify the About version, scenario labels and Help text in the packaged Lite frontend.",
    ),
    ("core", "src/okto_pulse/core/ports/application_persistence.py"): (
        "M01/M02/M14/R08/K17",
        "Support case-insensitive literal matching for agent mentions.",
    ),
    ("core", "tests/sqlalchemy_application_persistence.py"): (
        "M01/M02/M14/R08/K17",
        "Mirror literal mention lookup in the Core test adapter.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/gates.py"): (
        "M01/R07",
        "Audit the root manifest, resource directory mappings and the single Lite wheel package boundary.",
    ),
    ("core", "tests/test_boundary_audit_12.py"): (
        "M01/R07",
        "Exercise the root Lite manifest and retain a separate Core-wheel boundary fixture.",
    ),
    **{
        ("core", f"src/okto_pulse/core/{path}"): (
            "M01/M02/M11/R08/K17",
            "Reuse the deterministic entity grounding verdict across the native MCP and scoped REST transport.",
        )
        for path in ("kg/grounding/__init__.py", "kg/grounding/grounding.py", "kg/tool_schemas.py")
    },
    ("core", "src/okto_pulse/core/mcp/kg_power_tools.py"): (
        f"M01/{KG_AGENT_WORKFLOW_AUTHORITY}",
        "Reuse deterministic grounding and native Cypher query hit accounting across MCP and scoped REST.",
    ),
    ("community", "tests/test_card9_takedown_telemetry.py"): (
        "M02/M11/R08/K15/K17",
        "Compare native and REST audit timelines and entity verdicts on a disposable Board.",
    ),
    ("community", "src/okto_pulse/community/api/kg_routes.py"): (
        "M01/M02/M11/R08/K17/A1-04",
        "Bind native contradiction limits, Decision ranking inputs and per-type supersedence while preserving the existing UI responses.",
    ),
    ("community", "tests/test_grafx_composed_store_reads.py"): (
        "M02/M11/R08/K17/A1-04",
        "Compare native and REST graph reads, including typed supersedence, Decision ranking, contradictions, filters and schema introspection.",
    ),
    ("core", "src/okto_pulse/core/kg/kg_service.py"): (
        "M01/M02/M11/R08/K17",
        "Use the effective filters in native cache keys for Decision history, alternatives, Bug Learnings, related context and contradictions.",
    ),
    ("core", "tests/test_kg_decision_history_semantic.py"): (
        "M02/M11/R08/K17",
        "Verify that the native semantic cache distinguishes similarity and confidence filters.",
    ),
    ("community", "tests/test_evidence_recovery.py"): (
        "M01/K15",
        "Supply the existing verification reservation contract in the retained evidence recovery fixture.",
    ),
    **{
        ("community", f"tests/{name}"): (
            "M01", "Inspect the relocated Community package with the existing qualification assertions.",
        )
        for name in (
            "test_f15_sqlite_only_boundary.py",
            "test_runtime_composition_builder.py",
            "test_skb_b10_policy_transition_rest.py",
        )
    },
    ("community", "tests/test_native_delivery_authority.py"): (
        "M01/K15",
        "Use the edition's write-transaction boundary and current native batch envelope in the authority fixture.",
    ),
    ("community", "tests/test_learning_scope_history.py"): (
        "M01/K15",
        "Load scoped Learning history data from the preserved Core test tree in either checkout layout.",
    ),
    ("community", "tests/test_delivery_incremental_tests.py"): (
        "M01/K15/A1-07",
        "Publish signed runs through native verification authority and verify superseded records in the ledger.",
    ),
    **{
        ("community", f"tests/{name}"): (
            "M01/K15/A1-07", "Compose native SQLite verification currentness for the retained Delivery assertions.",
        )
        for name in ("test_delivery_progress_currentness.py", "test_delivery_reused_impact.py")
    },
    ("community", "tests/test_verification_storage_upgrade.py"): (
        "M01/K15",
        "Run the preserved replay and denial cases on a verified copy of the current SQLite format.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/mcp_mockups_copy_lists.py"): RESOURCE_ACTIONS_DELTA,
    ("community", "src/okto_pulse/community/api/amendment_revisions.py"): AMENDMENT_COVERAGE_DELTA,
    ("community", "frontend/src/components/kanban/PathBRemediationPanel.tsx"): AMENDMENT_COVERAGE_DELTA,
    ("community", "frontend/src/components/kanban/__tests__/PathBRemediationPanel.test.tsx"): AMENDMENT_COVERAGE_DELTA,
    ("core", "src/okto_pulse/core/services/bug_workflow_remediation.py"): AMENDMENT_COVERAGE_DELTA,
    ("core", "src/okto_pulse/core/services/card_errors.py"): AMENDMENT_COVERAGE_DELTA,
    ("core", "tests/test_bug_regression_locked_spec.py"): AMENDMENT_COVERAGE_DELTA,
    ("core", "tests/test_bug_workflow_remediation.py"): AMENDMENT_COVERAGE_DELTA,
    ("core", "tests/test_bug_flow_doc_reconciliation.py"): (
        "M01/M02/M07/R07/R08/K17",
        "Resolve native resources from the installed Core root and verify the closed REST confirmation contract.",
    ),
    **{
        ("core", f"tests/{name}"): ("M01/R07", "Inspect the actual checked-out package while preserving the original boundary assertions.")
        for name in (
            "repository_checkout_testing.py", "test_af16_rebuild_audit_generation.py",
            "test_af21_public_facades.py", "test_af22_actor_query_scope.py", "test_f09_graph_neutral_ports.py",
            "test_af23_guidelines_scope.py", "test_af24_rest_mcp_parity.py",
            "test_af29_durable_artifact_boundary.py", "test_af29_s2_kg_local_mechanics_boundary.py",
            "test_af31_s3_telemetry_effect_boundaries.py", "test_af31_s4_core_settings_defaults.py",
            "test_af33_capstone_conformance.py", "test_af35_s1_service_facades.py",
            "test_af35_s5_documentation_matrix.py", "test_af35_s5_relational_final_gate.py",
            "test_af41_mcp_runner_ownership.py", "test_agent_instructions_auto_copy.py",
            "test_amendment_revision_api.py", "test_analytics_card_type.py",
            "test_analytics_contract_v2.py", "test_analytics_coverage_boundary.py",
            "test_api_contract_doc_drift_guard.py", "test_architecture_negative_wiring.py",
            "test_architecture_propagation_report_and_gate.py",
            "test_commit_coordinator.py", "test_consolidation_enqueuer_race.py",
            "test_contextual_code_evidence_guidance.py", "test_delivery_protocol_guidance.py",
            "test_doc_multivalue_drift_guard.py",
        )
    },
    ("core", "tests/test_contextual_code_traceability_mcp.py"): (
        "M01/R07", "Verify the 26 published native tool declarations and retain the legacy mutation exclusion.",
    ),
    ("core", "tests/test_degraded_kg_fallback.py"): (
        "M01/R07", "Read the relocated registered workflows and verify each version published in the pinned Core.",
    ),
    ("core", "tests/test_decision_review.py"): (
        "M04/M08/R02", "Verify decision attributions and conflict warnings without the retired enforcement mode.",
    ),
    ("core", "tests/test_default_board_configuration.py"): (
        "M03/M08/R02", "Verify the advisory reviewer default and preserve versioned Board snapshots.",
    ),
    ("core", "tests/test_r01a_stories_uow.py"): (
        "M02/R08/K17", "Verify that the retained Topic REST action archives and restores the same persisted Topic.",
    ),
    ("core", "tests/test_r01a_agents_crud_uow.py"): (
        "M14/R04/R08/K17", "Verify profile edits and clear, Board ownership and assigned agents through the local REST routes.",
    ),
    ("core", "tests/test_card_scenario_invalidation.py"): (
        "M02/R08/K17", "Verify that both scoped deletion and the REST collection writer invalidate each Card traceability projection.",
    ),
    ("core", "tests/test_card_cross_board_hardening.py"): (
        "M01/M02/R08/K17", "Compose the current principal and Knowledge providers for Card conclusion, activity and deletion checks.",
    ),
    ("core", "tests/test_r01a_mcp_card_uow.py"): (
        "M01/M02/M08/K15/K17", "Compose the full Knowledge read and a requirement-linked Card to verify subject version and persisted delivery selection.",
    ),
    ("community", "tests/test_r02_imp1_attachment_storage_provider.py"): (
        "M02/R08/K09/K15/K17/A1-08", "Compare native inline and reference attachments with the retained multipart writer and downloader.",
    ),
    ("core", "tests/test_bug_evaluate_s2.py"): (
        KG_BUG_COGNITIVE_DELTA[0], "Compare the native Bug evaluation verdict, expected Board scope and omitted or null evidence.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/operational_rest.py"): (
        f"M01/{KG_BUG_COGNITIVE_DELTA[0]}", KG_BUG_COGNITIVE_DELTA[1],
    ),
    ("community", "src/okto_pulse/community/api/bug_cognitive_closure.py"): (
        f"M01/{KG_BUG_COGNITIVE_DELTA[0]}", KG_BUG_COGNITIVE_DELTA[1],
    ),
    ("community", "src/okto_pulse/community/adapters/health_route_observation.py"): (
        "M01/K15/K17", "Cap the remaining worker budget at the existing route observation deadline after clock rounding.",
    ),
    ("community", "src/okto_pulse/community/api/kg_health.py"): (
        "M01/M02/M11/R08/K17", "Expose the native diagnostic profiles alongside the retained dashboard health routes.",
    ),
    ("core", "tests/test_rkg05_health_readiness.py"): (
        "M02/M11/R08/K17", "Compare REST and MCP health and readiness profiles over the same Board observation.",
    ),
    ("community", "src/okto_pulse/community/api/cognitive_action_center.py"): (
        "M01/M02/M11/R08/K17", "Treat an empty generation query as the latest generation on the retained cognitive readiness list.",
    ),
    ("core", "src/okto_pulse/core/kg/cognitive_readiness.py"): (
        "M01/M02/M11/R08/K17", "Return the existing typed source-unavailable error when a diagnostic readiness reader fails.",
    ),
    ("community", "tests/test_learning_capture_rest.py"): (
        "M02/M11/R08/K15/K17", "Compare signed-source preview, standalone capture and durable history with the native MCP handlers.",
    ),
    ("core", "tests/test_cognitive_action_center_rest_s3_3.py"): (
        "M02/M11/R08/K17",
        "Verify skip and reopen on the selected generation, debt protection, native MCP mutation refusals and filtered verdicts.",
    ),
    ("core", "tests/test_mcp_mockups_copy_lists_board_scope.py"): (
        "M02/R08/K09/K17/A1-09", "Compare retained snapshot fields and verify source annotations and governed copies across Board boundaries. Register the test Resource Gate adapter with each seeded scope for mixed Core and Lite runs.",
    ),
    **{
        ("core", f"tests/{name}"): (
            "M01/R07", "Bind the REST fixture to the registered unit of work and retain the original CRUD assertions.",
        )
        for name in ("test_r01a_cards_crud_uow.py", "test_r01a_ideations_uow.py",
                     "test_r01a_refinements_uow.py")
    },
    ("core", "tests/test_r01a_spec_crud_uow.py"): (
        "M01/M02/R07/R08/K17", "Verify Spec-child hard removal, the scenario Card cascade and Rejected handoff through the registered REST unit of work.",
    ),
    ("core", "tests/test_spec_structured_entities.py"): (
        "M02/R08/K17", "Verify the REST impact acknowledgement and Decision revocation retain the original record.",
    ),
    ("core", "tests/test_af23_allowed_transitions.py"): (
        "M03/M04/M08/R01/A1-06", "Verify the ordered Review transitions for an authorized board agent.",
    ),
    **{
        ("core", f"tests/{name}"): (
            "A1-10", "Preserve the authoring format guard after adding Mermaid and keeping Excalidraw.",
        )
        for name in ("test_architecture_mcp.py", "test_architecture_repository.py", "test_architecture_rest.py")
    },
    ("core", "src/okto_pulse/core/application/boundary/core_settings_defaults_gate.py"): (
        "M01/R07", "Read the actual CoreSettings source in paired and single-distribution layouts.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/capstone_conformance.py"): (
        "M01/R07", "Find the Core and Community packages in the single distribution before running the preserved gates.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/scheduler_control_symbol_gate.py"): (
        "M01/R07", "Audit the actual Core scheduler boundary in both layouts and preserve its diagnostic paths.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/mcp_runtime_ownership_gate.py"): (
        "M01/R07", "Apply the single-distribution ownership ledger without granting server imports to Core.",
    ),
    ("core", "tests/test_board_governance_critical_context_wiring.py"): (
        "M03/M08/A1-06", "Exercise Card start and authorized Spec evaluation through the retained full-context guard, including a denied evaluation.",
    ),
    ("core", "tests/test_board_governance_observability.py"): (
        "M08/R02", "Verify safe metrics when an effective board context policy changes.",
    ),
    ("core", "tests/test_c11_mcp_pagination_goldens.py"): (
        "M03/M08", "Exercise active Card filters and retain explicit access to archived history.",
    ),
    ("core", "tests/test_bug01_a2_confirm_consumability.py"): (
        "M01/A1-07", "Use a real criterion identity so the preserved test reaches the native regression consumability gate.",
    ),
    ("core", "tests/test_card5_worker_snapshot_lifecycle.py"): (
        "M01/M11", "Verify the preserved off-loop durability step finishes under the writer fence before cancellation escapes.",
    ),
    ("community", "docs/ARCHITECTURE.md"): (
        "M01/R07", "Record the measured relocated Community-to-Core import inventory.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py"): (
        "M01/R07", "Scan the relocated Core package with the original rule set and fail the gate if no production files are found.",
    ),
    ("community", "tests/test_af41_runtime_dependency_ownership.py"): (
        "M01/R07", "Check direct dependencies and minimum versions against the renamed single distribution.",
    ),
    ("community", "tests/test_architecture_start_transition.py"): (
        "M08/A1-06/A1-07", "Check the native blocker for a scenario with no linked active delivery cards.",
    ),
    ("community", "tests/test_data_home_identity.py"): (
        "M12", "Isolate default database identity checks from the surrounding test runner configuration.",
    ),
    ("core", "tests/test_pulse_status_scenario_runner.py"): (
        "M01", "Run the retained Card status checks in isolated interpreters using the resolved Lite source tree.",
    ),
    ("core", "tests/test_readiness_native_scenarios.py"): (
        "M01", "Resolve the Community test and frontend sources from the Lite monorepo or an explicit paired checkout.",
    ),
    **{
        ("core", f"tests/{name}.py"): (
            "M01", "Resolve the relocated Core package before running the original source and documentation checks.",
        )
        for name in (
            "test_kg_transaction",
            "test_mcp_resources",
            "test_mcp_tools_catalog_drift",
            "test_preflight_design_system_doc",
            "test_preflight_resource_drift_guard",
            "test_r6_refinements_decoupled_mode",
            "test_resource_gate_na_inheritance",
        )
    },
    ("core", "tests/test_kg_relevance_dynamic.py"): (
        "M01", "Resolve the relocated Core docs and exercise the pinned KG Health wire field and event registry.",
    ),
    ("core", "tests/test_r1_budget_gate.py"): (
        "M01", "Inspect the relocated Core and pin native tool names to the measured 0.4.3 registry.",
    ),
    ("core", "tests/test_mcp_copy_architecture_projection.py"): (
        "M01/M02/R08/K17", "Verify the native document path and compare copy profiles, errors and persisted designs through REST.",
    ),
    ("core", "tests/test_mcp_rest_parity.py"): (
        "M01/M02/R08/K17", "Verify architecture delegation in the retained native MCP handlers and the shared REST and Lite MCP use cases.",
    ),
    ("core", "tests/test_kg_graph_export.py"): (
        "M02/M11/R08/K17", "Verify the native export contract and the assigned-agent REST destination.",
    ),
    ("core", "tests/test_kg_r1_imp2.py"): (
        "M01/K09/A68", "Wait for a fresh evaluated Health probe before asserting native mismatch, reconciliation and cause precedence.",
    ),
    ("core", "src/okto_pulse/core/kg/query_contract.py"): (
        "M01/M02/R08/K17", "Share the native related-context relationship filter parser across transports.",
    ),
    ("core", "src/okto_pulse/core/mcp/kg_query_tools.py"): (
        "M01/M02/R08/K17", "Use the shared related-context filter parser in the native MCP handler.",
    ),
    ("core", "tests/test_default_board_config_api.py"): (
        "M02/R08/K17", "Compare native default-board template administration and history to the existing REST destinations.",
    ),
    ("core", "tests/test_resource_gate_mcp.py"): (
        "M02/R08/K17", "Check native Resource Gate summary, marker and reason history through both transports.",
    ),
    ("core", "tests/test_skb_b12_guideline_import_export_use_case.py"): (
        "M01/A1-12/A1-13", "Verify context-only imports, transaction rollback, and read-only historical metric definitions.",
    ),
    ("core", "src/okto_pulse/core/services/default_board_config_api.py"): (
        "M01/M02/R08/K17", "Share the native default-board version history page projection with the REST destination.",
    ),
    ("community", "src/okto_pulse/community/api/default_board_config.py"): (
        "M01/M02/R08/K17", "Offer the native version history page when requested and retain the unpaged REST response.",
    ),
    ("core", "tests/test_r1_degraded_kg_fallback_gate.py"): (
        "M01", "Resolve relocated native docs and use the current domain evaluator with a known-empty scenario population.",
    ),
    ("community", "scripts/verify_readiness_previous_binary.py"): (
        "M01/M12", "Upgrade a disposable copy with Lite and verify the previous Community and Core binary versions.",
    ),
    ("community", "tests/local_readiness_previous_binary.py"): (
        "M01/M12", "Check the retained Community binary with its declared Core dependency in the previous storage generation.",
    ),
    ("community", "docs/READINESS_PERSISTED_UPGRADE_PLAN.md"): (
        "M01/M12", "Document how to pair the previous Community wheel with its isolated Core dependency.",
    ),
    ("community", "tests/test_readiness_projection_worker.py"): (
        "M12", "Publish disposable copies through each supported Lite schema version before exercising Readiness backfill.",
    ),
    ("community", "frontend/tests/fixtures/readiness-persisted.tsx"): (
        "M05", "Model the preserved Delivery Summary API alongside the persisted readiness projection in the browser fixture.",
    ),
    ("community", "frontend/tests/unit/frontendCredentialSurfaceGate.test.ts"): (
        "M01/A1-10", "Scan the generated Mermaid preview and recognize the exact vendored Lodash hash literal.",
    ),
    ("community", "frontend/tests/e2e/readiness-persisted.spec.ts"): (
        "M05", "Open persisted readiness through the existing Details control and verify scope denial at the Delivery summary.",
    ),
    **{
        ("core", f"src/okto_pulse/core/{path}"): SPEC_VALIDATION_DELTA
        for path in (
            "domain/spec_planning_readiness.py",
            "domain/spec_validation.py",
            "domain/validation_cycle.py",
        )
    },
    ("core", "src/okto_pulse/core/application/use_cases/submit_spec_validation.py"): (
        f"{SPEC_VALIDATION_DELTA[0]}/M02/K15",
        f"{SPEC_VALIDATION_DELTA[1]} Share the native receipt read requirements with the Lite replay path.",
    ),
    ("core", "src/okto_pulse/core/services/quality_assessment.py"): QUALITY_REVIEW_DELTA,
    **{("core", path): delta for path, delta in REFINEMENT_AMBIGUITY_DOCS.items()},
    ("community", "frontend/src/components/quality/QualityPanel.tsx"): (
        f"K06/{REFINEMENT_AMBIGUITY_DELTA[0]}/A16",
        f"{REFINEMENT_AMBIGUITY_DELTA[1]} {AMBIGUITY_GATE_VISIBILITY_DELTA[1]}",
    ),
    **{
        ("community", f"frontend/src/components/{folder}/{modal}.tsx"): (
            f"{AMBIGUITY_GATE_VISIBILITY_DELTA[0]}/K01/A60/A62",
            f"{AMBIGUITY_GATE_VISIBILITY_DELTA[1]} Give the loaded detail a dialog name and manage keyboard focus. Expose keyboard controls for historical changes and saved versions. Wrap Activity summaries and metadata in narrow panels.",
        )
        for folder, modal in (("ideations", "IdeationModal"), ("refinements", "RefinementModal"))
    },
    ("community", "frontend/src/components/shared/ActivityHistoryList.tsx"): (
        "K01/A60/A62", "Share the Activity heading layout across Discovery, Spec and Card. Wrap labels and metadata in narrow panels and make keyboard focus visible.",
    ),
    **{
        ("community", f"frontend/src/components/{folder}/{panel}.tsx"): (
            "K01/A62", "Open the retained detail from a native title button and make the title focus visible.",
        )
        for folder, panel in (("ideations", "IdeationsPanel"), ("refinements", "RefinementsPanel"), ("stories", "StoriesPanel"))
    },
    ("community", "frontend/src/components/stories/StoryModal.tsx"): (
        "K01/A62", "Name the Story dialog and creation fields and preserve focus during opening, navigation and dismissal.",
    ),
    ("community", "frontend/src/components/architecture/ExcalidrawImportDialog.tsx"): (
        "K13/A62", "Name the native Excalidraw import dialog and keep its controls keyboard accessible at desktop and mobile widths.",
    ),
    ("community", "frontend/src/components/architecture/__tests__/ExcalidrawImportDialog.test.tsx"): (
        "K13/A62", "Verify focus enters the native import dialog and returns to its launcher after Escape.",
    ),
    ("community", "frontend/src/components/architecture/__tests__/ArchitectureTab.test.tsx"): (
        "K13/A62", "Verify focus returns to the architecture toolbar after a confirmed import.",
    ),
    **{
        ("community", f"frontend/src/components/{folder}/__tests__/{test}.test.tsx"): (
            "K01/A62", "Verify the native detail dialog's name, initial focus and focus restoration."
            + (" Verify disclosures in Activity and Versions." if folder != "stories" else " Verify the New Story control labels and required fields."),
        )
        for folder, test in (("ideations", "IdeationModal"), ("refinements", "RefinementModal"), ("stories", "StoriesPanel"))
    },
    **{
        ("community", f"frontend/src/components/{folder}/__tests__/{modal}.ambiguity-gate.test.tsx"): (
            "K06/M08/A1-06/A16",
            "Verify visible disabled gate status and preserve assessment and override permissions.",
        )
        for folder, modal in (("ideations", "IdeationModal"), ("refinements", "RefinementModal"))
    },
    ("community", "frontend/src/components/quality/__tests__/QualityPanel.test.tsx"): REFINEMENT_AMBIGUITY_DELTA,
    ("community", "frontend/src/components/help/__tests__/HelpPanel.ambiguityAssessment.test.tsx"): (
        "M03/M08/M13/A1-06", "Verify Help describes manual Refinement assessment in Review and Approved.",
    ),
    **{
        ("community", path): SPEC_VALIDATION_DELTA
        for path in (
            "src/okto_pulse/community/api/specs.py",
            "frontend/src/components/specs/SpecValidationPanel.tsx",
            "frontend/src/components/specs/specValidationAvailability.ts",
            "frontend/src/components/specs/__tests__/SpecModal.validationTabs.test.tsx",
            "frontend/src/types/index.ts",
        )
    },
    **{
        (edition, path): SPEC_VALIDATION_DELTA
        for edition in ("core", "community")
        for path in ("tests/test_spec_planning_lint_parity.py", "tests/test_spec_validation_lifecycle_gate.py")
    },
    ("core", "tests/test_permission_namespace_introductions.py"): SPEC_VALIDATION_DELTA,
    ("core", "tests/test_code_traceability_settings_permissions.py"): SPEC_VALIDATION_DELTA,
    ("core", "src/okto_pulse/core/domain/guideline_semantic_assessment.py"): (
        "M03/M08/R02", "Admit semantic assessments from the subject editor while retaining the confidence requirement.",
    ),
    ("core", "src/okto_pulse/core/mcp/resources/reference/policy-compliance.md"): (
        "M03/M08/R02", "Describe same-editor assessment and the continuing confidence gate.",
    ),
    ("core", "tests/test_native_semantic_admission.py"): (
        "M03/M08/R02", "Verify minimum confidence with the subject editor or a different assessor.",
    ),
    ("community", "tests/test_native_semantic_admission.py"): (
        "M03/M08/R02", "Verify admission, assessor attribution, idempotency, and refusal before writing low-confidence evidence.",
    ),
    ("core", "tests/test_skb3_semantic_policy_transition_gate.py"): (
        "M03/M04/M08/R01/A1-06", "Verify the additional Refinement and Spec transitions use the native semantic policy.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/storage_bypass_gate.py"): (
        "M01/R07", "Preserve the pinned storage-occurrence fingerprints across both package layouts and supported Python versions.",
    ),
    ("core", "tests/test_r02_imp2_storage_bypass_gate_and_ledger.py"): (
        "M01/R07", "Verify the original storage ledger occurrence matches in both layouts.",
    ),
    ("core", "tests/test_af04_core_test_suite_import_gate.py"): (
        "M01/R07", "Verify the current physical source roots during tests and in the import subprocess.",
    ),
    ("core", "tests/test_af13_kg_scope_auth.py"): (
        "M01/R07", "Scan the relocated Core for the original KG scope authorization checks.",
    ),
    ("community", "frontend/src/components/analytics/BoardDashboard.tsx"): SCOPED_DELIVERY_PROGRESS_DELTA,
    ("community", "frontend/src/components/analytics/AnalyticsPage.tsx"): (
        "K01/A60/A62", "Wrap the existing Analytics date, export and Board actions within narrow viewports.",
    ),
    ("community", "frontend/src/components/analytics/DateFilter.tsx"): (
        "K01/A60/A62", "Keep the existing date range together on narrow screens and name both inputs for keyboard navigation.",
    ),
    ("community", "tests/test_delivery_readiness_batch.py"): (
        "A1-05", "Correct the copied query budget for the tagged, bounded amendment attribution lookup.",
    ),
    ("community", "src/okto_pulse/community/api/router.py"): (
        f"{SCOPED_DELIVERY_PROGRESS_DELTA[0]}/M02/R08/K09/K17/A1-09",
        f"{SCOPED_DELIVERY_PROGRESS_DELTA[1]} Mount the native resource actions.",
    ),
    ("community", "frontend/src/components/specs/SpecCoveragePanel.tsx"): SCOPED_DELIVERY_PROGRESS_DELTA,
    ("community", "frontend/src/services/api.ts"): (
        "M02/M05/M07/R08/K17/A1-05/A1-12",
        "Expose recorded progress, submit bound amendment coverage, and report the actual outcome of guideline unlink requests.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_guideline_policy.py"): (
        "A1-12", "Preserve a default binding's existing template proof when appending an unlink.",
    ),
    ("community", "tests/test_skb_b11_default_guideline_community.py"): (
        "A1-12", "Verify the default pin and its provenance remain in history after unlink.",
    ),
    ("community", "src/okto_pulse/community/api/auth_deps.py"): (
        CODE_ATTESTATION_DELTA[0] + "/R08/K17",
        CODE_ATTESTATION_DELTA[1] + " Share the agent-key authentication with the per-agent mention routes.",
    ),
    ("community", "src/okto_pulse/community/api/deps.py"): (
        CODE_ATTESTATION_DELTA[0] + "/R08/K15/K17",
        CODE_ATTESTATION_DELTA[1] + " Check the mention route's Board assignment and bind global self-profile requests to the active agent.",
    ),
    ("community", "src/okto_pulse/community/api/code_traceability.py"): CODE_ATTESTATION_DELTA,
    ("community", "frontend/src/components/board/DesignSystemPanel.tsx"): (
        "K01/A1-14/A60/A62",
        "Preserve mixed payload editing and keep native Design System search and actions reachable on narrow screens. "
        "Label the dialog and retain keyboard focus within it, including the global and Board forms.",
    ),
    ("community", "frontend/src/components/board/__tests__/DesignSystemPanel.test.tsx"): (
        "A1-14/A62",
        "Verify that editing prose preserves structured payload fields and cancelling a form restores keyboard focus.",
    ),
    ("core", "src/okto_pulse/core/services/architecture.py"): ("A1-10", "Validate native Mermaid source and preserve it in design revision snapshots. Keep Excalidraw scene authoring and validation."),
    ("core", "src/okto_pulse/core/application/use_cases/architecture_crud.py"): ("M02/R08/A1-10", "Preserve Mermaid source access and count the Card copy summary inside the copy transaction."),
    ("community", "src/okto_pulse/community/api/architecture.py"): ("M02/R08/A1-10", "Preserve Mermaid source access and offer the native copy profiles alongside the existing design array."),
    ("core", "src/okto_pulse/core/mcp/copy_projection.py"): ("M01/M02/R08", "Share exact copy result shaping between the REST and native MCP adapters while retaining native metrics."),
    ("community", "frontend/src/components/architecture/ArchitectureTab.tsx"): (
        "A1-10/K13/A62",
        "Preserve Excalidraw canvas, creation and imports alongside new Mermaid source. Restore focus after import readback.",
    ),
    ("community", "frontend/src/components/architecture/ArchitectureDiagramEditor.tsx"): ("A1-10", "Add a sandboxed Mermaid preview and keep exact source editing alongside the original visual editor."),
    ("community", "frontend/src/components/architecture/__tests__/ArchitectureDiagramEditor.test.tsx"): ("A1-10", "Verify isolated preview, syntax error display and exact Mermaid source editing alongside Excalidraw."),
    ("community", "pyproject.toml"): ("M01/R07", "Merge package metadata, dependencies, entry points and wheel contents."),
    ("community", "uv.lock"): ("M01/R07", "Resolve the single distribution and retain the pinned runtime dependency versions."),
    ("community", "build.sh"): ("M01/R07", "Build one wheel and verify the packaged frontend."),
    ("community", ".github/workflows/ci.yml"): ("M01/R07/A04/A43/A92", "Audit the census and both pinned Git trees, then verify regenerated contracts, installed native manifests and the Lite wheel."),
    ("community", ".github/workflows/release.yml"): ("M01/M02/M12/R07/R08", "Qualify the installed native manifests, F16, the Lite MCP contract and cold startup before publishing."),
    ("community", "tests/test_release_artifact_gate.py"): ("M01/R07", "Keep the historical paired probes under test and qualify the current distribution through the single-wheel workflow."),
    ("community", "tests/test_global_discovery_recovery_installed_e2e.py"): (
        "M01/M02/M11/R07/R08",
        "Qualify the single Lite wheel and the explicit Grafx artifact. Exercise native recovery and verify the 19 tools and eight guides over public MCP.",
    ),
    ("community", "tests/test_a1_cold_start_registry_injection.py"): ("M01/R07", "Check runtime registry injection in the relocated startup module and preserve the paired probe guard."),
    ("community", "tests/test_af21_core_import_boundary.py"): ("M01/R07", "Exercise both source layouts and retain deterministic private import diagnostics."),
    ("community", "src/okto_pulse/community/adapters/adapter_provenance.py"): (
        "M01/M02/R07/R08/K17",
        "Audit the relocated adapter and match the precise public contracts used by retained REST and Lite workflows.",
    ),
    ("community", "src/okto_pulse/community/adapters/core_import_boundary.py"): ("M01/R07", "Scan the actual adapter package, including in the monorepo."),
    ("community", "src/okto_pulse/community/saas_closure.py"): ("M01/R07", "Resolve the relocated audit checkout and accept its single wheel."),
    ("community", "tests/test_f14_distribution_packaging.py"): ("M01/R07", "Verify the merged manifest, lock, wheel, installed app and Core import restrictions."),
    ("core", "tests/test_f14_distribution_dependency_ownership.py"): ("M01/R07", "Run ownership and isolated Core import checks on the Lite wheel and preserve paired-wheel rejection probes."),
    ("core", "tests/test_boundary_wheel_metadata_input.py"): ("M01/R07", "Verify removed dependencies in Lite metadata and keep the paired archive CLI probes."),
    ("core", "tests/test_boundary_audit_12.py"): (
        "M01/R07",
        "Verify both package layouts, accurate import findings and rejection of incomplete source scans.",
    ),
    ("core", "tests/test_r05e_dependency_conformance.py"): ("M01/R07", "Verify the real Lite Core path and distribution metadata alongside legacy fixtures."),
    ("core", "src/okto_pulse/core/application/boundary/adapter_provenance.py"): ("M01/R07", "Audit the relocated adapter sources without scanning unrelated files."),
    ("core", "src/okto_pulse/core/application/boundary/public_contract_manifest.py"): (
        "M01/M02/R07/R08/K17",
        "Declare individual native graph, validation, Knowledge and Card contracts used by retained REST and Lite workflows.",
    ),
    ("core", "src/okto_pulse/core/application/errors.py"): (
        "M01/M02/K17", "Expose the existing amendment coverage error through the application error facade.",
    ),
    ("core", "src/okto_pulse/core/services/application_kg.py"): (
        "M01/M02/M14/R08/K17",
        "Expose the existing Board, agent and state check for an open consolidation session.",
    ),
    ("core", "src/okto_pulse/core/application/boundary/layer_resolver.py"): ("M01/R07", "Classify relocated Core files and modules by the original layer rules."),
    ("core", "src/okto_pulse/core/application/boundary/repository_checkout.py"): ("M01/R07", "Resolve package paths in monorepo and paired source trees."),
    ("core", "src/okto_pulse/core/application/boundary/saas_closure_report.py"): ("M01/R07", "Audit the source and the selected Lite wheel in both distribution ownership and Core conformance."),
    ("core", "src/okto_pulse/core/application/boundary/singleton_gate.py"): ("M01/R07", "Audit the relocated Core tree with stable finding keys and refuse incomplete scans."),
    ("core", "tests/test_af03_llm_provider_bridge_cache.py"): ("M01/R07", "Verify all registered bridge modules are scanned in the relocated Core package."),
    ("core", "tests/test_quality_resources_proposed_questions_doc.py"): (
        "M01/R07", "Resolve the relocated Core quality documentation before checking the original assertions.",
    ),
    ("core", "tests/test_evidence_v2_mcp_boundary.py"): (
        "M01/R07/K15", "Compose the native verification reservation and actor attribution in retained transport tests.",
    ),
    ("core", "tests/test_conformance_suite_15.py"): ("M01/R07", "Verify the singleton gate scans both Core layouts and refuses incomplete coverage."),
    ("core", "src/okto_pulse/core/application/boundary/distribution_dependency_ownership.py"): ("M01/R07/A1-10/R08", "Audit the merged distribution and verify the owning package for each dependency, including the Mermaid parser and Lite host validator."),
    ("core", "src/okto_pulse/core/application/boundary/dependency_conformance.py"): ("M01/R07", "Recognize the Lite manifest, lock and wheel while enforcing the same restrictions on Core imports."),
    ("core", "src/okto_pulse/core/application/boundary/conformance_matrix.py"): ("M01/R07", "Project the audited package ownership and the relocated Core layer findings."),
    ("core", "src/okto_pulse/core/application/boundary/gates.py"): (
        "M01/R07",
        "Scan both Core layouts, reject incomplete source scans and preserve the edition-import fence and unified wheel manifest checks.",
    ),
    ("core", "src/okto_pulse/core/application/kg_runtime_access.py"): ("M01/R08/A1-08", "Expose the typed discovery runtime and canonical bounded Knowledge search."),
    ("core", "src/okto_pulse/core/services/board_governance.py"): ("M01/R08", "Share the board normalization policy with the application interface and preserve the service entry points."),
    ("core", "tests/test_board_governance_settings.py"): ("M04/R01/R02", "Verify repeat authorship and preserve the historical setting and audit of effective board changes."),
    ("core", "tests/test_task_reviewer_separation.py"): ("M04/M08/R02", "Verify advisory attribution, legacy settings, and refusal of invalid executor history."),
    ("core", "tests/test_add_business_rule_structured_fr.py"): ("M14/R04", "Exercise structured requirement links with the current local operator permissions."),
    ("core", "src/okto_pulse/core/services/default_board_configuration.py"): ("M01/M08/R02", "Document the advisory default for board creation and versioned templates."),
    ("core", "src/okto_pulse/core/mcp/server.py"): ("M01/M02/M08/M09/M14/R02/R08/K08/K09/K11/K12/K15/K17", "Document advisory attribution and share native copy outcomes, default-board version pages, dependency reads, evaluation deletion, Board overview and lists, Card detail and lists, context, change history, and Spec detail and collection projections across transports. Keep Card context in one read snapshot and scope its dependencies to the Board."),
    ("core", "src/okto_pulse/core/mcp/agent_instructions.md"): (
        "M01/M09", "Meet the native bootstrap budget by condensing repeated instructions and retaining the directives and resource cross-links.",
    ),
    ("core", "src/okto_pulse/core/mcp/resources/reference/errors.md"): ("M08/R02", "Document current attribution integrity errors."),
    ("core", "src/okto_pulse/core/mcp/resources/reference/projection_profiles.md"): ("M08/R02", "Describe how to handle the remaining domain blockers."),
    ("core", "src/okto_pulse/core/mcp/resources/reference/spec_gates.md"): ("M08/R02", "Document task validation gates and advisory attribution."),
    ("core", "src/okto_pulse/core/mcp/resources/reference/tool-docs/board.md"): ("M08/R02", "Document advisory defaults for boards and templates."),
    ("core", "src/okto_pulse/core/mcp/resources/reference/tool-docs/code-traceability.md"): ("M08/R02", "Document Decision attribution and unchanged inspection and coverage checks."),
    ("core", "src/okto_pulse/core/mcp/resources/reference/tool-docs/misc.md"): ("M08/R02", "Document the retained task validation response and recorded attribution."),
    ("core", "src/okto_pulse/core/mcp/resources/workflows/cards.md"): ("M08/R02", "Document task validation and legacy reviewer policy resolution."),
    ("core", "src/okto_pulse/core/mcp/resources/workflows/preflight.md"): ("M08/R02", "Describe the validation preflight with reviewer attribution."),
    ("core", "src/okto_pulse/core/services/story_permissions.py"): ("M01/R08", "Reuse the domain permission rules and preserve existing imports."),
    ("core", "src/okto_pulse/core/services/critical_context_guard.py"): ("M08/K15", "Carry the detached native audit record on a typed critical-context denial for preservation across rollback."),
    ("core", "src/okto_pulse/core/services/main.py"): ("M01/M05/R08", "Expose execution-scope validation through SpecService in the existing write transaction."),
    ("community", "scripts/build-community-release.sh"): ("M01/R07", "Route the former release build command to the single Lite wheel builder."),
    ("community", ".dockerignore"): ("M01/R07", "Use the monorepo build context and exclude local runtime data and development dependencies."),
    ("community", "Dockerfile"): ("M01/M12/R07", "Build the unified distribution with the required MCP schemas and allow cold initialization before liveness enforcement."),
    ("community", "docker-compose.yml"): ("M01/M12", "Build from this repository and use a distinct Lite data volume."),
    ("community", "docker-compose.prod.yml"): ("M01/M12/R07", "Select the Lite distribution and a separate volume for PyPI-based containers."),
    ("community", ".gitattributes"): ("M01", "Keep packaged frontend bytes stable after the directory move."),
    ("community", ".gitignore"): ("M01", "Apply the frontend asset rules at the new package path."),
    ("community", "README.md"): ("M01", "Link to the Lite install instructions, preserve upstream reference material and publish the monorepo F16 projection."),
    ("community", "frontend/scripts/sync-frontend-dist.mjs"): ("M01", "Use the new embedded frontend path."),
    ("community", "frontend/scripts/write-frontend-contract.mjs"): ("M01", "Load compatibility metadata from the relocated package."),
    ("community", "src/okto_pulse/community/data_home.py"): ("M12", "Claim new Lite stores and refuse unmarked stores or shared SQLite files before mutations."),
    ("community", "src/okto_pulse/community/config.py"): ("M01/M12", "Resolve the new data home and bundled distribution version."),
    ("community", "src/okto_pulse/community/cli.py"): ("M01/M11/M12", "Add the Lite command, home selection and backup. Complete pending starter graph setup during init."),
    ("community", "src/okto_pulse/community/app.py"): ("M01", "Preserve published OpenAPI component IDs after internal module relocation."),
    ("community", "src/okto_pulse/community/main.py"): ("M11/M12/M14", "Bootstrap the initial Board and Global Discovery graphs under Lite data-home ownership and compose active-key authentication for local MCP and the bounded Code Evidence REST operations."),
    ("community", "src/okto_pulse/community/seed.py"): ("M11/M12", "Commit the initial graph bootstrap intent alongside the starter Board."),
    ("community", "tests/test_seed_demo.py"): ("M11/M12", "Verify that starter graph setup survives a restart or cancelled seed commit."),
    ("community", "tests/test_cli_init.py"): ("M01/M12", "Run the native graph bootstrap assertions against the relocated CLI and a valid isolated Lite home."),
    ("community", "src/okto_pulse/community/auth.py"): ("M14/R04", "Identify the authenticated local operator independently from enrolled agents."),
    ("community", "src/okto_pulse/community/adapters/mcp_auth.py"): ("M14/R04", "Use the active key lookup for Lite MCP and resolve board access separately."),
    ("community", "src/okto_pulse/community/adapters/relational_application.py"): ("M14/R04", "Resolve the local operator without inherited agent policy and retain preset records."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_application_persistence.py"): (
        "M08/M14/R04/R08/K15/K17/A16/A47",
        "Resolve authenticated local ownership and match agent mentions literally. "
        "Compare SQLite Board settings by their contents and retain the exact stored snapshot for the write fence.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_delivery_readiness.py"): ("M14/R04", "Resolve the local operator independently from enrolled agents while checking board membership."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_quality_assessment.py"): (
        f"M08/R01/M14/R04/A1-06/{AMBIGUITY_ASSESSMENT_REPLAY_DELTA[0]}",
        "Use local operator authority for assessment evidence while checking board membership. Accept Spec requirement lint during Review. Return the original receipt input digest to the replay validator.",
    ),
    ("community", "src/okto_pulse/community/api/me.py"): (
        AGENT_SELF_PROFILE_AUTHORITY + "/K15",
        "Preserve the operator capability response. Add agent-key routes for native mentions and global self-profile.",
    ),
    ("community", "src/okto_pulse/community/api/ideations.py"): (
        "M02/M08/R08/K09/K17/A1-06/A1-10",
        "Keep typed Resource Gate conflicts and project native derivation resource-selection errors.",
    ),
    ("community", "src/okto_pulse/community/api/refinements.py"): (
        "M02/M08/R08/K09/K17/A1-04/A1-06/A1-10",
        "Keep typed Resource and Code Traceability gate conflicts and expose native decision keyset, version fences and typed derivation selection.",
    ),
    ("community", "src/okto_pulse/community/api/policy_governance.py"): (
        "M02/R08/A1-12/A1-13",
        "Close revision, import and impact preview requests to metric authoring. Adopt inherited thresholds and retain "
        "historical response fields. Accept the native omission default for retirement identity and retain the required nullable waiver expiry.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/guideline_import_export.py"): ("A1-13", "Reject imports containing metric definitions and preserve local metrics on a same-identity text import."),
    ("core", "src/okto_pulse/core/application/use_cases/policy_governance.py"): (
        "M02/M03/M08/R01/R08/A1-06/A1-12/A1-13",
        "Allow transports to inherit active legacy thresholds and enforce them during adoption. "
        "Share the deterministic native retirement identity with REST. Admit scoped semantic assessments in Review for Refinement and Spec.",
    ),
    ("core", "src/okto_pulse/core/mcp/policy_governance_tools.py"): (
        "M01/M02/R08/A1-12", "Use the same deterministic retirement identity helper as REST.",
    ),
    ("community", "frontend/src/components/guidelines/GuidelinePolicyTransfer.tsx"): ("A1-13", "Restrict import to context-only v3 packages and retain export of legacy definitions."),
    ("community", "frontend/src/components/guidelines/__tests__/GuidelinesPanel.import-export.test.tsx"): ("A1-13", "Verify historical export and rejection of a mixed file selection before any import request."),
    ("community", "frontend/src/services/policy-governance-api.ts"): ("A1-13", "Use the context-only import request type and the full historical export response type."),
    ("community", "frontend/src/components/guidelines/GuidelineRevisionEditor.tsx"): ("A1-13", "Display legacy metric definitions as read-only and preserve guideline text revision authoring."),
    ("community", "frontend/src/components/guidelines/GuidelineImpactDialog.tsx"): ("A1-13", "Display inherited legacy thresholds as read-only and preserve enforcement, confidence, preview and adoption."),
    ("community", "frontend/src/components/guidelines/GuidelinesPanel.tsx"): (
        "A1-13/K01/A60/A62",
        "Omit metric authoring and pass stored thresholds to the read-only dialog. Keep the existing Guidelines controls reachable on narrow screens.",
    ),
    ("community", "frontend/src/components/knowledge/EmptyState.tsx"): (
        "K01/K09/A60/A62", "Keep the original empty graph guidance and action reachable on narrow screens.",
    ),
    ("community", "frontend/src/components/knowledge/KnowledgeGraphPage.tsx"): (
        "K01/K09/A60/A62", "Stack the graph and controls on narrow screens, transfer focus when the controls toggle, and provide keyboard resizing with the same stored width as dragging.",
    ),
    ("community", "frontend/src/components/knowledge/__tests__/KnowledgeGraphPage.diagnostics.test.tsx"): (
        "K01/K09/A62", "Verify the keyboard resize limits, reset, focus, and persisted width alongside the graph diagnostics.",
    ),
    ("community", "frontend/src/components/knowledge/NodeDetailModal.tsx"): (
        "K01/K09/K14/A62", "Keep keyboard focus within node details and restore the opener when the dialog closes.",
    ),
    ("community", "frontend/src/components/modals/ModalStackRenderer.tsx"): (
        "K01/K09/K14/A62", "Keep the existing Back action in the node details dialog's keyboard order.",
    ),
    ("community", "frontend/src/components/modals/__tests__/ModalStackRenderer.test.tsx"): (
        "K01/K09/K14/A62", "Exercise node details focus entry and restoration, Tab cycling and the existing Back action.",
    ),
    ("community", "frontend/src/components/guidelines/__tests__/GuidelineImpactDialog.test.tsx"): ("A1-13", "Verify read-only legacy thresholds, preview requests and the preserved adoption workflow."),
    ("community", "frontend/src/components/guidelines/guidelineEditorShared.ts"): ("A1-13", "Remove entity choices that were specific to editing custom metric definitions."),
    ("community", "frontend/src/components/guidelines/semanticMetricEditorModel.ts"): ("A1-13", "Remove metric draft helpers and keep confidence and legacy metric key validation."),
    ("community", "frontend/src/components/guidelines/__tests__/GuidelineRevisionEditor.test.tsx"): ("A1-13", "Verify read-only metrics and the preserved text revision workflow."),
    ("community", "frontend/src/types/policy-governance.ts"): ("A1-13", "Restrict authoring types for revisions, import and preview and retain the historical read model."),
    ("community", "frontend/src/services/policy-governance-api.test.ts"): ("A1-13", "Check text revisions, context-only import and server-owned thresholds in the preview wire contract."),
    ("community", "tests/fixtures/guideline_revision_editor_contract.json"): ("A1-13", "Exercise a text-only revision carrying forward legacy metrics."),
    ("community", "tests/test_skb_b04_guideline_lifecycle_persistence.py"): ("A1-13", "Verify REST revisions, adoption and replay retain legacy metrics across database reconnection."),
    ("community", "tests/test_skb_b12_guideline_import_export_persistence.py"): ("A1-13", "Check atomic text import and historical metric readback after SQLite reconnection."),
    ("community", "tests/test_skb_b13_policy_governance_rest.py"): ("A1-13", "Verify metric authoring restrictions and preservation of metric fields in impact and export responses."),
    ("community", "tests/test_skb3_semantic_policy_governance_rest.py"): ("A1-13", "Verify preview rejects threshold maps and historical metric codes retain the native alphabet."),
    ("core", "src/okto_pulse/core/services/reviewer_separation.py"): ("M04/M08/R02", "Keep attribution and use advisory warning modes."),
    ("core", "src/okto_pulse/core/services/board_governance.py"): (
        "M03/R02/K06/A16",
        "Allow repeat Q&A authorship and preserve stored cognitive and decomposition policies, including the qualitative threshold, across typed settings edits.",
    ),
    ("core", "tests/test_cognitive_policy_preservation.py"): (
        "K06/A16", "Verify that typed edits preserve existing legacy decomposition policy without authorizing a new patch field.",
    ),
    ("core", "src/okto_pulse/core/models/schemas.py"): ("M03/M08/R01/R02/A1-06", "Use Lite reviewer and Q&A defaults and decode legacy values. Report the actual Spec status after assessment in Review."),
    ("core", "src/okto_pulse/core/domain/sdlc_registry.py"): ("M03/M04/R01/A1-06", "Allow direct Ideation evaluation and governed Spec validation and start from Review."),
    ("core", "src/okto_pulse/core/domain/permissions.py"): ("M03/M04/R01/A1-06", "Introduce separately versioned Ideation and Spec lifecycle permissions while translating existing validator grants."),
    ("core", "src/okto_pulse/core/domain/quality_assessment_lifecycle.py"): SPEC_VALIDATION_DELTA,
    ("core", "src/okto_pulse/core/domain/spec_dependency.py"): ("M02/M03/M08/R08/K15/K17", "Apply the native dependency fence to Spec starts from review and share the dependency audit projection across transports."),
    ("core", "tests/test_spec_dependencies_core.py"): ("M03/M08", "Verify that the native dependency fence applies when execution starts from Review."),
    ("community", "tests/test_skm_spec_dependency_rest.py"): ("M02/K15/K17", "Verify legacy records without audit snapshots preserve their response shape."),
    ("core", "src/okto_pulse/core/domain/test_scenarios.py"): (
        "M01/M02/K15/A46", "Share the typed native conflict for duplicate Board-scoped test scenario identities.",
    ),
    ("core", "src/okto_pulse/core/services/main.py"): (
        "M02/M03/M05/M07/M08/M14/R01/R05/R06/R08/K05/K15/K17/A1-06/A1-09/A1-13/A46",
        "Apply current-scope gates and admit native Spec validation in Review. Preserve atomic scenario unlink from Cards, board-scoped amendment coverage, exact discussion timestamps, board archive boundaries, mockup provenance and inherited Guidelines thresholds. Treat agent names as literal text in mention searches. Fence Topic merges by both Board and Topic before moving Stories. Compare stored scenario JSON under the Spec fence when repairing a Draft collection without a public snapshot. Attach the already-staged audit record to critical-context denials. Preserve Board-scoped scenario identity validation and type its duplicate errors.",
    ),
    ("community", "src/okto_pulse/community/api/specs.py"): (
        f"{SPEC_VALIDATION_DELTA[0]}/M02/R08/K17",
        f"{SPEC_VALIDATION_DELTA[1]} Return the native Rejected handoff conflict for scenario removal and preserve native Spec dependency audit snapshots.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/boards_crud.py"): ("M02/M03", "Stage native archive and restore cascades with their Lite activity and replay receipt."),
    ("core", "src/okto_pulse/core/services/delivery_evidence.py"): ("M05/M08/R03/R05", "Use current scope results for Lite completion and keep evidence recording and projections."),
    ("core", "src/okto_pulse/core/services/delivery_readiness_lifecycle.py"): ("M05/M08", "Evaluate the same progress gate in native completion readiness."),
    ("core", "src/okto_pulse/core/services/bug_regression_scenarios.py"): ("M07/M08/R06", "Allow direct eligible regression scenarios while preserving fresh validation and scope."),
    ("core", "src/okto_pulse/core/services/code_traceability_gate.py"): ("M03/M08", "Apply the Spec evidence disposition to a direct start."),
    ("core", "src/okto_pulse/core/services/gate_contracts.py"): SPEC_VALIDATION_DELTA,
    ("core", "src/okto_pulse/core/application/use_cases/mcp_spec_crud.py"): ("M02/M03", "Keep native Spec create and update in the Lite writer's transaction."),
    ("core", "src/okto_pulse/core/application/use_cases/mcp_card_crud.py"): ("M02/M06/M07/R08/K17", "Keep native Card authoring in the Lite writer's transaction and share the native dependency response with REST."),
    ("community", "src/okto_pulse/community/api/boards.py"): ("M01/M02/M14/R08/K15/K17", "Preserve native Card dependency readiness for an assigned Board agent."),
    ("core", "src/okto_pulse/core/application/use_cases/card_crud.py"): ("M02/M06/K04", "Keep native Card dependency writes in the Lite writer's transaction."),
    ("core", "src/okto_pulse/core/application/use_cases/guidelines_crud.py"): (
        "M02/M09/R08/K07/K15",
        "Allow native Guideline unlink to participate in the aggregate project transaction while keeping the standalone commit as the default.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/knowledge_propagation.py"): ("M02/M06/K09", "Keep governed Card Knowledge creation in the Lite writer's transaction."),
    ("core", "src/okto_pulse/core/kg/tier_power.py"): ("M02/M11", "Read active source details for ranked hits and exact proposal citations."),
    ("core", "src/okto_pulse/core/kg/interfaces/graph_query_execution.py"): ("M02/M11", "Declare the existing-only query option used by Lite search."),
    ("core", "src/okto_pulse/core/mcp/__init__.py"): ("M02/M11/M14", "Expose request-scoped authentication for Lite board access and Knowledge search."),
    ("community", "src/okto_pulse/community/adapters/grafx_query_execution.py"): ("M08/M11", "Keep reported query time within the configured budget despite monotonic clock rounding."),
    ("core", "src/okto_pulse/core/application/use_cases/card_traceability.py"): ("M02/R08/K15/K17", "Stage native child traceability writes with the Lite relation request receipt."),
    ("core", "src/okto_pulse/core/application/use_cases/spec_crud.py"): ("M02/M03/M10/R08/K12/K15/K17", "Share Spec update permissions with Lite authoring. Stage native moves, author-owned evaluation writes and Card-to-Spec links with the aggregate request receipt."),
    ("core", "tests/test_delivery_readiness_authorization.py"): ("M02/M03", "Use the shared Spec update permission helper in the original readiness tests."),
    ("core", "tests/test_ir_or_requirements.py"): ("M02/M03", "Use the shared Spec update permission helper in the original requirement tests."),
    ("core", "src/okto_pulse/core/services/effective_resource_propagation.py"): ("M02/M03/K09", "Use native Knowledge assignments for the Lite Spec create path."),
    ("core", "src/okto_pulse/core/application/service_catalog.py"): ("M02/M03/K09", "Expose native Knowledge inheritance to the Spec create command."),
    ("core", "src/okto_pulse/core/ports/application_services.py"): ("M02/M03/K09", "Expose native Knowledge inheritance to the Spec create command."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py"): ("M02/M03/M04/M08/R01/A1-06", "Share the transaction-local summary and show the same frozen validation gates in Review and Approved."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_knowledge_propagation.py"): (
        "M02/M03/K09/K15/A1-08",
        "Resolve eligible ancestor Knowledge for a Refinement fallback. Revalidate an existing snapshot's bound ancestor during refresh after a direct resource is added.",
    ),
    ("community", "tests/test_knowledge_propagation_adapter.py"): (
        "K09/K15/A1-08",
        "Verify that bound ancestor snapshots can refresh without making ancestor Knowledge eligible for fresh selections.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/allowed_transitions.py"): ("M03/M05/M07/M08/R01/R06/A1-06/A1-07", "Project native Spec validation from Review and the configured start and progress gates. Reuse recorded Bug regression evidence and the native decomposition blocker code."),
    ("core", "src/okto_pulse/core/domain/spec_evaluation.py"): (
        "M02/M08/A1-06", "Expose the existing decomposition gate verdicts as typed errors for Lite transitions.",
    ),
    **{
        ("core", f"src/okto_pulse/core/application/use_cases/{module}.py"): (
            "M02/M03", "Let the Lite transport commit native discovery authoring with its request receipt.",
        )
        for module in ("mcp_ideation_crud", "mcp_refinement_crud", "mcp_resource_stories")
    },
    **{
        ("core", f"src/okto_pulse/core/application/use_cases/{module}.py"): (
            "M03/M10", "Allow the Lite transport to commit the native move with its request receipt.",
        )
        for module in ("card_crud", "move_ideation", "stories_crud")
    },
    ("core", "src/okto_pulse/core/application/use_cases/refinements_crud.py"): (
        "M02/M03/M10/R08/K09/K17/A1-10",
        "Keep the Lite move transaction and pass native resource selections to the shared derivation writer.",
    ),
    ("core", "src/okto_pulse/core/application/use_cases/ideations_crud.py"): (
        "M02/R08/K09/K17/A1-10", "Pass selected native resources and architecture mode to Spec derivation.",
    ),
    ("core", "src/okto_pulse/core/models/knowledge_propagation.py"): (
        "M02/R08/K09/K17/A1-10", "Describe native mockup and architecture selection on governed Spec derivation requests.",
    ),
    ("core", "src/okto_pulse/core/models/research_decision_ledger.py"): (
        "M02/R08/K17/A1-04", "Describe the native optional REST version fence without changing the omission default.",
    ),
    ("community", "tests/test_architecture_adoption_characterization.py"): (
        "M02/R08/K09/K17/A1-10/A92", "Verify selective derivation from both parents through REST and native replay.",
    ),
    ("community", "tests/test_spec_b_knowledge_propagation_e2e.py"): (
        "M02/R08/K09/K17/A1-10/A92", "Seed selected parent mockups in the existing derivation test fixture.",
    ),
    ("community", "tests/test_research_decision_ledger_route.py"): (
        "M02/R08/K17/A1-04/A92", "Check the new optional version fence and preserve the closed body and omission behavior.",
    ),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_checklist.py"): ("M03/M08", "Allow Checklist execution during the admitted review phase."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_quality_assessment_lifecycle.py"): ("M03/M04/M08/R01/A1-06", "Freeze Checklist configuration, lint and Guidelines scope at first admission into Spec Review."),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_unit_of_work.py"): ("M02/M03/M08/M10/M11/K15", "Materialize native revisions and stage Lite Knowledge proposals in the caller transaction. Give the Board overview adapter access to the current read snapshot. Preserve only the native denial audit after a critical action rolls back."),
    ("community", "frontend/src/components/board/BoardSettingsForm.tsx"): (
        "M03/M05/M08/R01/R02/R06/K01/K06/A1-06/A1-07/A16/A62",
        "Describe progress validation and Refinement ambiguity. Expose the Bug regression policy and minimum severity. "
        "Associate the Task Validation thresholds with their visible labels.",
    ),
    ("community", "frontend/src/components/kanban/CardModal.tsx"): ("M02/M05/M07/M08/R02/R05/R08/K01/K17/A1-05/A16/A62", "Use recorded progress for the native transition, show Delivery progress and validation access, submit bound coverage evidence, and identify the reference gate's scope and revision. Name the Card dialog and manage keyboard focus."),
    ("community", "frontend/src/components/kanban/KanbanCard.tsx"): ("K01/A62", "Expose separate native controls for opening the Card and starting the retained drag action."),
    ("community", "frontend/src/components/kanban/__tests__/CardModal.test.tsx"): ("M05/M08/R05/K01/A62", "Verify the native move using recorded progress in the existing Delivery panel and restore focus to the dialog opener."),
    ("community", "frontend/src/components/kanban/__tests__/KanbanCard.rejected.test.tsx"): ("K01/A62", "Check distinct drag and open controls, including archived cards."),
    ("community", "frontend/src/components/specs/SpecModal.tsx"): ("M08/R01/K01/A1-06/A16/A62", "Open native validation directly in Review, retain the start and reference gate explanations and Scenario actions, and restore focus across Spec and validation dialogs."),
    ("community", "frontend/src/components/specs/SubmitSpecValidationModal.tsx"): (
        "K01/A62", "Name the retained planning validation dialog, contain keyboard focus and restore the launcher or a stable Spec control.",
    ),
    ("community", "frontend/src/components/specs/__tests__/SpecChecklistPanel.test.tsx"): (
        "K01/A62", "Verify the native validation dialog's accessible name, focus cycling and dismissal when the launcher is replaced.",
    ),
    ("community", "frontend/src/components/specs/SpecsPanel.tsx"): ("K01/A62", "Open the retained Spec detail from an accessible title button and show the existing Spec actions when they receive keyboard focus."),
    ("community", "frontend/src/components/specs/IntegrationRequirementsTab.tsx"): (
        "K01/A62", "Expose a native keyboard disclosure for Integration Requirements and preserve separate authoring actions and native reference navigation.",
    ),
    ("community", "frontend/src/components/specs/ObservabilityRequirementsTab.tsx"): (
        "K01/A62", "Expose a native keyboard disclosure for Observability Requirements and preserve separate authoring actions and native reference navigation.",
    ),
    ("community", "frontend/src/components/specs/ContractsTab.tsx"): (
        "K01/A62", "Expose a native Contract disclosure and preserve separate edit and remove actions and native reference navigation.",
    ),
    ("community", "frontend/src/components/specs/DecisionsTab.tsx"): (
        "K01/A62", "Expose a native Decision disclosure and preserve separate edit and revoke actions, review status and native reference navigation.",
    ),
    ("community", "frontend/src/components/specs/RulesTab.tsx"): (
        "K01/A62", "Expose a native Business Rule disclosure and preserve separate edit and remove actions and native reference navigation.",
    ),
    ("community", "frontend/src/components/specs/__tests__/RequirementTabIdentity.test.tsx"): (
        "K01/A62", "Verify native disclosures in five structured requirement sections, separate authoring actions and preserved readiness selectors.",
    ),
    ("community", "frontend/src/components/shared/MissingLinkNotice.tsx"): (
        "M08/K17/A16", "Show the current native reference gate even with no unresolved references or with blocking disabled.",
    ),
    ("community", "frontend/src/components/shared/__tests__/MissingLinkNotice.test.tsx"): (
        "M08/A16", "Verify reference gate state, policy, reasons and the original authorization boundary.",
    ),
    ("community", "frontend/src/components/specs/__tests__/SpecModal.dependencies.test.tsx"): ("M08/A1-06", "Verify that the Spec start diagnostic uses the actual blocked gate."),
    ("community", "frontend/src/components/specs/__tests__/SpecModal.activity.test.tsx"): ("M06/K01/A62", "Verify the native Scenario disclosure, Scenario authoring and the Spec dialog's initial focus, keyboard cycle and focus restoration."),
    ("community", "frontend/src/components/specs/__tests__/SpecsPanel.grouping.test.tsx"): ("K01/A62", "Verify that the Spec title is a native button within the existing heading."),
    ("community", "frontend/src/hooks/useDialogFocusTrap.ts"): (
        "K01/A62",
        "Preserve deliberate focus and wrap Tab among visible controls. Allow a dialog to choose its fallback when the captured opener is gone.",
    ),
    ("community", "frontend/src/components/kanban/CreateCardModal.tsx"): ("K01/K06/M08/A16/A62", "Apply the current Board scenario limit in the retained creation form and expose labels, selection and keyboard focus."),
    ("community", "frontend/src/components/kanban/__tests__/CreateCardModal.knowledgePropagation.test.tsx"): ("K01/K06/M08/A16/A62", "Verify existing card creation alongside contextual scenario limits, field names and focus restoration."),
    ("community", "frontend/src/hooks/__tests__/useDialogFocusTrap.test.tsx"): ("K01/A62", "Verify intentional initial focus, wrapping past hidden controls and restoration to the opener."),
    ("community", "frontend/src/components/onboarding/TermsAcceptanceModal.tsx"): (
        "K01/A62", "Focus the scrollable terms and contain keyboard focus while preserving read-to-end acceptance.",
    ),
    ("community", "frontend/src/components/onboarding/__tests__/TermsAcceptanceModal.test.tsx"): (
        "K01/A62", "Verify initial focus on the terms and keyboard cycling around the guarded acceptance action.",
    ),
    ("community", "frontend/src/components/onboarding/OnboardingModal.tsx"): (
        "K01/A62", "Reuse the shared focus trap and restore focus when dismissing onboarding.",
    ),
    ("community", "frontend/src/components/onboarding/__tests__/OnboardingModal.test.tsx"): (
        "K01/A62", "Verify focus return to the Board when onboarding opens without a triggering control.",
    ),
    ("community", "frontend/src/components/layout/MetricsSettingsPanel.tsx"): (
        "K01/A62", "Name the metrics dialog and switch, contain keyboard navigation, and return focus on dismissal.",
    ),
    ("community", "frontend/src/components/layout/MetricsSettingsPanel.test.tsx"): (
        "K01/A62", "Verify dialog names, keyboard focus and dismissal without updating metrics consent.",
    ),
    ("community", "frontend/src/components/ideations/CreateIdeationModal.tsx"): (
        "K01/A62", "Name the existing Ideation form and inputs, contain Tab, and return focus on dismissal.",
    ),
    ("community", "frontend/src/components/refinements/CreateRefinementModal.tsx"): (
        "K01/A62", "Name the existing Refinement form and list actions, contain Tab, and restore focus after deletion or dismissal.",
    ),
    ("community", "frontend/src/components/specs/CreateSpecModal.tsx"): (
        "K01/A62", "Name the existing Spec form and list actions, contain Tab, and restore focus after deletion or dismissal.",
    ),
    ("community", "frontend/src/components/specs/__tests__/CreateSpecModal.test.tsx"): (
        "K01/A62", "Check Spec creation focus after list deletion and Escape without submitting the draft.",
    ),
    ("community", "frontend/src/components/shared/ContextSelector.tsx"): (
        "K01/A62", "Name the title field and contain keyboard navigation in existing refinement and Spec derivation dialogs.",
    ),
    ("community", "frontend/src/components/shared/CancellationReasonDialog.tsx"): (
        "K01/A62", "Keep keyboard navigation in the cancellation confirmation and restore the triggering control on dismissal.",
    ),
    ("community", "frontend/src/components/shared/__tests__/CancellationReasonDialog.test.tsx"): (
        "K01/A62", "Verify the cancellation confirmation's focus, keyboard cycle and dismissal without changing its reason validation.",
    ),
    ("community", "frontend/src/components/traceability/LineagePathsPanel.test.tsx"): ("M07", "Verify the corrective Bug edge and its declared source in the native lineage panel."),
    ("community", "frontend/src/components/traceability/lineageQueryTypes.ts"): ("M07", "Expose the native corrects relation in source lineage paths."),
    ("community", "frontend/src/components/code-traceability/CardDeliveryDoDPanel.tsx"): ("M05/M08/R05", "Keep the delivery report and offer a native transition using recorded progress."),
    ("community", "frontend/src/components/board/reviewerSeparationSettings.ts"): ("M08/R02", "Display the historical enforce setting as advisory."),
    ("community", "frontend/src/components/board/__tests__/BoardSettingsForm.test.tsx"): (
        "M08/R02/K01/K06/A1-07/A16/A62",
        "Exercise the updated review, Code Traceability and Bug regression controls. "
        "Verify the visible names and keyboard submission of all Task Validation thresholds.",
    ),
    ("community", "frontend/src/components/board/DefaultBoardConfigPanel.tsx"): (
        "M03/M08/R02/K01/K06/A1-07/A16/A62",
        "Use current authorship defaults, carry the stored Bug regression policy into the shared form, and allow actions to wrap.",
    ),
    ("community", "frontend/src/components/board/__tests__/DefaultBoardConfigPanel.test.tsx"): (
        "M03/M08/R02/K06/A1-07/A16", "Test current authorship defaults and versioned reviewer and Bug regression policies.",
    ),
    ("community", "frontend/src/components/layout/AgentsModal.tsx"): ("M14/R04/A62", "Keep agent profiles, credentials and board assignments. Remove agent preset and override editors. Name the retained dialog and preserve keyboard focus and return through the Header menu."),
    ("community", "frontend/src/components/layout/AgentsModal.reveal-once.test.tsx"): ("M14/R04", "Verify reveal-once credentials and binary board assignments without role controls."),
    ("community", "frontend/src/components/layout/CreateBoardModal.tsx"): (
        "K01/K06/A62", "Name the retained Board creation dialog and fields. Wrap Tab and restore focus to the opener or the persistent Board launcher.",
    ),
    ("community", "frontend/src/components/layout/Sidebar.tsx"): (
        "K01/K06/A62", "Name Board navigation and identify the current Board. Exclude collapsed controls from keyboard navigation "
        "and keep a focus return target when creating the first Board removes the empty-state launcher.",
    ),
    ("community", "frontend/src/components/layout/__tests__/CreateBoardModal.test.tsx"): (
        "K01/K06/A62", "Verify Board creation dialog labels and keyboard focus, including focus return when the launcher is removed.",
    ),
    ("community", "frontend/src/components/layout/Header.tsx"): (
        "M03/M08/M13/M14/R02/R04/K06/A1-06/A1-07/A16/A62",
        "Display stored Board policies including Bug regression, coordinate Board settings and its keyboard navigation with the app, fit About to short viewports and remove the agent preset menu item. "
        "Return focus to the menu button when New Dashboard opens the Board creation dialog. "
        "Use the menu button as the focus return target for Metrics and Design System. "
        "Expose the sidebar disclosure state and focus its button on collapse.",
    ),
    ("community", "frontend/src/components/shared/AccessibleTabs.tsx"): (
        "K01/A62",
        "Reuse manual keyboard activation and labelled panels for Board settings, preserving the existing tab styles and other consumers.",
    ),
    ("community", "tests/test_executor_reviewer_handoff.py"): ("M04/M08/R02", "Verify same-agent review and audit history while retaining capability and rework checks."),
    ("community", "tests/test_task_review_currentness.py"): ("M04/M08/R02", "Verify a concurrent policy update governs the persisted reviewer attribution."),
    ("community", "tests/test_decision_reviews.py"): ("M04/M08/R02", "Verify authors can record attributed Decision observations and keep the version and source fences."),
    ("community", "tests/test_cli_removed_maintenance.py"): ("M01/R07", "Exercise the Lite console entry point and retain all retired-command no-write guards."),
    ("community", "tests/test_cli_init_lock_capability.py"): ("M01/M12", "Test init admission against a complete Lite home identity and a live local lock."),
    ("community", "tests/test_cli_version.py"): ("M01/R07", "Verify the version flag reports the single installed Lite distribution."),
    ("community", "tests/test_mcp_installed_inventory_smoke.py"): (
        "M01/R07", "Validate the installed Lite version and the native catalog against the measured tag inventory.",
    ),
    ("community", "tests/test_code_traceability_transport_parity.py"): (
        "M01/R07/A1-02", "Use the retained REST dependencies, writer admission and the sealed Refinement snapshot for transport parity.",
    ),
    ("community", "tests/test_learning_materialization_writer.py"): ("M01/R07", "Resolve the Core graph test helpers from the unified and paired layouts."),
    ("community", "tests/test_kg_events_adapter.py"): (
        "M01", "Inspect the active Lite event reader and preserve the adapter boundary assertions.",
    ),
    ("community", "tests/test_kg_events_hub_wiring.py"): (
        "M01", "Inspect the active Lite lifespan and preserve the reader registration and shutdown assertions.",
    ),
    ("community", "tests/test_kgd01_wal_only_recovery.py"): (
        "M01", "Scan the imported Lite adapter package with the original graph WAL safety checks.",
    ),
    ("community", "tests/test_af25_docs_truthfulness.py"): ("M01/R07", "Verify the relocated MCP host and keep the Core image patch guard."),
    ("community", "tests/test_af33_capstone_community_readiness.py"): ("M01/R07", "Compare the preserved Core contract and resolve historical inventory paths against the Lite adapters."),
    ("community", "docs/ARCHITECTURE.md"): ("M01/R07", "Record the current unified package import audit."),
    ("community", "frontend/src/components/code-traceability/SubmissionGuideDialog.tsx"): (
        "M02/M13/R03/R08/A1-01",
        "Point Refinement and Task guidance to the Lite guides and callable tools. Document optional native Code Evidence through REST and remove the formal receipt requirement from the Lite instructions.",
    ),
    ("community", "frontend/src/components/code-traceability/__tests__/CodeTraceabilityPanels.test.tsx"): (
        "M02/M13/R03/R08/A1-01",
        "Verify both rendered and copied agent workflows against the current Lite tool, guide and REST boundaries.",
    ),
    ("community", "frontend/src/components/help/HelpPanel.tsx"): ("M02/M13/M14/R04/R08/A1-13/A62", "Document Lite operations, retained Knowledge Graph REST routes, local credentials, Board assignment, guideline metrics and the native scenario default. Keep keyboard focus in Help and restore the opener."),
    ("community", "frontend/src/components/help/__tests__/HelpPanel.maintenanceCli.test.tsx"): (
        "M02/M13/R08", "Verify that Knowledge Graph Help names the callable Lite tools and the retained REST paths.",
    ),
    ("community", "frontend/src/components/knowledge/GlobalSearchView.tsx"): (
        "M02/R08/K17/A62", "Describe Global Discovery's retained REST operation and distinguish it from canonical MCP knowledge search. Keep application operation provenance and provide keyboard access to the result details.",
    ),
    ("community", "frontend/src/components/knowledge/__tests__/GlobalSearchView.test.tsx"): (
        "M02/R08/K17/A62", "Verify retained search, saved-query provenance, Lite guidance and accessible controls that open result details on the originating board.",
    ),
    ("community", "frontend/src/components/knowledge/KGHelpModal.tsx"): (
        "M13/K10/A62", "Keep all graph help topics and the schema label, make the dialog usable on narrow screens and keep focus in the active help layer.",
    ),
    ("community", "frontend/src/components/knowledge/__tests__/KGHelpModal.schema.test.tsx"): (
        "M13/K10/A62", "Verify the help topic control, inactive graph, Escape ownership and focus restoration alongside the retained schema guidance.",
    ),
    ("community", "frontend/src/components/guided-help/registry.ts"): (
        "M04/M13/R02", "Describe execution evidence and self-review under the Board policy in the Tasks tour.",
    ),
    ("community", "frontend/src/components/layout/Header.board-settings.test.tsx"): (
        "M08/M13/M14/R04/K06/A1-06/A1-07/A16/A62",
        "Verify persisted Board policies including Bug regression, synchronized dialog state, narrow updates, About attribution and keyboard navigation. "
        "Check the sidebar disclosure and focused Board navigation before and after collapse.",
    ),
    ("community", "frontend/src/components/help/__tests__/HelpPanel.curatedSpecChecklist.test.tsx"): ("M14/R04", "Verify the checklist remains reachable through the local operator's board."),
    ("community", "frontend/src/components/help/__tests__/HelpPanel.policyGovernance.test.tsx"): ("M02/M13/M14/R04/A1-13", "Verify the published Lite guide, local board access guidance and read-only guideline metric definitions."),
}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def referenced_use_cases(snapshots: Path, rows: list[dict], *, edition: str) -> dict[str, set[str]]:
    directory = snapshots / ("okto-pulse-core" if edition == "core" else "okto-pulse")
    parsed = {}
    evidence = {}
    for row in rows:
        source = directory / row["path"]
        if source.suffix != ".py" or not source.is_file():
            continue
        if source not in parsed:
            module = ast.parse(source.read_bytes(), filename=row["path"])
            parsed[source] = [
                node for node in ast.walk(module) if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef))
            ]
        line = int(row["line"])
        symbol = row["handler"].split(".")[-1]
        for node in parsed[source]:
            first_line = min((item.lineno for item in node.decorator_list), default=node.lineno)
            if node.name != symbol or not first_line <= line <= node.lineno:
                continue
            evidence[row["id"]] = {
                item.id for item in ast.walk(node) if isinstance(item, ast.Name) and item.id.endswith("UseCase")
            } | {
                item.attr for item in ast.walk(node) if isinstance(item, ast.Attribute) and item.attr.endswith("UseCase")
            }
            break
    return evidence


def crosswalk(routes: list[dict], snapshots: Path) -> list[dict]:
    mcp_mapping = {}
    for destination, names in MCP_GROUPS.items():
        for name in names:
            if name in mcp_mapping:
                raise ValueError(f"Conflicting destinations for {name}")
            mcp_mapping[name] = destination
    if set(mcp_mapping) & FORMAL_REMOVALS.keys():
        raise ValueError("A removed operation cannot also be a Lite operation")
    tools = read_csv(INVENTORY / "mcp_tools.csv")
    used_by_tool = referenced_use_cases(snapshots, tools, edition="core")
    used_by_route = referenced_use_cases(snapshots, routes, edition="community")
    routes_by_use_case = defaultdict(list)
    for route_id, symbols in used_by_route.items():
        for symbol in symbols:
            routes_by_use_case[symbol].append(route_id)
    verified_rest = dict(VERIFIED_REST_DESTINATIONS)
    traceability_evidence = ROOT / CODE_TRACEABILITY_TRANSPORT_EVIDENCE
    traceability_tools = set()
    if traceability_evidence.is_file():
        for tool, item in read_json(traceability_evidence)["operations"].items():
            if item["formal_receipt_operation"]:
                continue
            route = item["rest"]
            name = tool.removeprefix("okto_pulse_")
            traceability_tools.add(name)
            verified_rest[name] = (
                (f"{route['method']}:{route['path']}",),
                "closed input, field ownership and shared Core dispatch",
                f"{item['test']}; inventory/{traceability_evidence.name}",
            )
    known = {row["name"].removeprefix("okto_pulse_") for row in tools}
    if unknown := (mcp_mapping.keys() | FORMAL_REMOVALS.keys() | verified_rest.keys()) - known:
        raise ValueError(f"Unknown baseline tools: {sorted(unknown)}")
    route_ids = {route["id"] for route in routes} | {
        rest_destination_id(route) for route in LITE_REST_DESTINATIONS
    }

    rows = []
    for row in tools:
        old_tool = row["name"]
        name = old_tool.removeprefix("okto_pulse_")
        if name in mcp_mapping:
            destination = mcp_mapping[name]
            authority = "M02/R08"
            justification = "Aggregate the selected MCP behavior; preserve each existing application entry point."
        elif name in FORMAL_REMOVALS:
            destination = "FORMAL_REMOVAL"
            authority = FORMAL_REMOVALS[name]
            justification = "Remove formal receipt emission; preserve historical records and deterministic validation."
            if name == "submit_code_investigation_receipt":
                authority += "/A1-01"
                justification = (
                    "Remove mandatory receipt emission from the Lite MCP workflow. Keep optional native REST "
                    "submission and lookup for the original workspace fingerprint and provenance."
                )
        else:
            destination = "REST/UI-only"
            authority = "M02/R08/K17"
            justification = "Retain the capability in the application and limit the delta to MCP exposure."
        matches = [
            route["id"] for route in routes
            if route["handler"] in {name, name.replace("kg_", "", 1)} or route["handler"] == row["handler"]
        ]
        use_cases = used_by_tool.get(row["id"], set())
        shared_routes = sorted({route for symbol in use_cases for route in routes_by_use_case[symbol]})
        verified_routes = []
        verification = "PENDING implementation and equivalence tests"
        if name in verified_rest:
            method_routes, mapping, test = verified_rest[name]
            verified_routes = [rest_destination_id(route) for route in method_routes]
            if destination == "FORMAL_REMOVAL" or not route_ids.issuperset(verified_routes):
                raise ValueError(f"Invalid verified REST destinations for {old_tool}: {verified_routes}")
            verification = f"CHECKPOINT native REST {mapping}; {test}"
            if name in VERIFIED_UI_ONLY_TOOLS:
                verification = f"PASS native UI and absent from Lite MCP; {verification}"
        elif name in VERIFIED_FORMAL_REMOVALS:
            verification = f"PASS absent from public MCP with retained receipt contracts; {FORMAL_RECEIPT_REMOVAL_EVIDENCE}"
        elif name in VERIFIED_UI_ONLY_TOOLS:
            verification = "PASS native UI and absent from Lite MCP; inventory/r5-mcp-rest-boundary-verification.json"
        elif name in {"get_spec_evaluation", "delete_spec_evaluation"}:
            verification = f"CHECKPOINT native scoped evaluation detail and author-owned deletion; {SPEC_EVALUATION_TRANSPORT_TEST}"
        elif name in {"get_ideation_context", "get_refinement_context", "get_spec_context"}:
            verification = f"CHECKPOINT native planning context profiles, include flags and board scope; {PLANNING_CONTEXT_TRANSPORT_TEST}"
        elif name == "get_task_context":
            verification = f"CHECKPOINT native Card context profiles, bounded gate view and one read snapshot; {CARD_CONTEXT_TRANSPORT_TEST}"
        elif name in {"get_card", "list_cards_by_status"}:
            verification = f"CHECKPOINT native compact Card reads, Board-scoped status filters and exact page totals; {CARD_READ_TRANSPORT_TEST}"
        elif name == "get_spec":
            verification = f"CHECKPOINT native Spec detail, archived records, coverage policy and scoped families; {SPEC_DETAIL_TRANSPORT_TEST}"
        elif name == "list_by_board":
            verification = f"CHECKPOINT native Board entity fields, filters, derivation and bounded pages; {BOARD_ENTITY_LIST_TRANSPORT_TEST}"
        elif name == "get_board":
            verification = f"CHECKPOINT native Board totals and effective Design System with paginated previews; {BOARD_OVERVIEW_TRANSPORT_TEST}"
        elif name == "list_my_boards":
            verification = f"CHECKPOINT native credential-scoped Board membership, identity and bounded pages; {BOARD_DIRECTORY_TRANSPORT_TEST}"
        elif name in KNOWLEDGE_DETAIL_TOOLS:
            verification = f"CHECKPOINT native scoped Knowledge body, fingerprint, governance and assignment; {KNOWLEDGE_DETAIL_TRANSPORT_TEST}"
        elif name == "list_knowledge":
            verification = f"CHECKPOINT native scoped Knowledge metadata, MIME filter and revisioned pages; {KNOWLEDGE_LIST_TRANSPORT_TEST}"
        elif name == "get_allowed_transitions":
            verification = f"CHECKPOINT canonical lifecycle discovery with scoped policy previews; {ALLOWED_TRANSITIONS_TRANSPORT_TEST}"
        elif name in NATIVE_SPEC_REQUIREMENT_LISTS or name == "list_test_scenarios":
            verification = f"CHECKPOINT native Spec collection fields, links and bounded pagination; {SPEC_COLLECTION_TRANSPORT_TEST}"
        elif name in PLANNING_HISTORY_TOOLS:
            verification = f"CHECKPOINT native planning change history and consistent page totals; {PLANNING_HISTORY_TRANSPORT_TEST}"
        elif destination == "pulse_discovery_save":
            verification = (
                "CHECKPOINT native writer and field mapping. "
                "contracts/schema_diff.md#story-ideation-and-refinement-authoring. tests/test_lite_mcp_discovery.py"
            )
        elif name == "link_story_to_ideation":
            verification = "CHECKPOINT native writer via Lite MCP; tests/test_lite_mcp_discovery.py"
        elif destination == "pulse_message_post" or name in {"list_comments", "list_qa", "get_choice_responses"}:
            verification = "CHECKPOINT native Card and planning conversations; tests/test_lite_mcp_messages.py"
        elif destination == "pulse_spec_save":
            verification = (
                "CHECKPOINT native Spec writer and field mapping. "
                "contracts/schema_diff.md#spec-authoring. tests/test_lite_mcp_specs.py"
            )
        elif destination in {"pulse_requirement_save", "pulse_scenario_save", "pulse_decision_save"}:
            verification = (
                "CHECKPOINT selected tagged and retained native writer tests passed; "
                "Lite exercises structured persistence and committed retries; "
                "inventory/r5-mcp-archive-receipt-verification.json"
            )
        elif destination == "pulse_card_save" or name in {"add_card_dependency", "remove_card_dependency"}:
            verification = "CHECKPOINT native Card authoring, dependencies and REST reads; tests/test_lite_mcp_cards.py"
        elif destination == "pulse_retire":
            verification = "CHECKPOINT native archive and restore impacts and replay; tests/test_lite_mcp_retire.py"
        elif name == "submit_spec_validation":
            verification = (
                "PASS native conclusion, currentness and replay; "
                f"tests/test_lite_completion.py; {SPEC_VALIDATION_REPLAY_EVIDENCE}"
            )
        if name in {
            "add_card_dependency", "remove_card_dependency", "add_spec_dependency",
            "remove_spec_dependency", "link_story_to_ideation",
        }:
            verification += "; inventory/r5-mcp-relation-idempotency-verification.json"
        if name in AUTHORING_RETIREMENT_ROUTES:
            verification += f"; {AUTHORING_RETIREMENT_EVIDENCE}"
        if name in SPEC_CHILD_AUTHORING_TOOLS:
            verification += f"; {SPEC_CHILD_AUTHORING_EVIDENCE}"
        if name in CONVERSATION_TOOLS:
            verification += f"; {CONVERSATION_EVIDENCE}"
        if name in ARCHITECTURE_MOCKUP_FIELD_TOOLS:
            verification += f"; {ARCHITECTURE_MOCKUP_FIELD_EVIDENCE}"
        if name in GUIDELINE_FIELD_TOOLS and GUIDELINE_FIELD_EVIDENCE not in verification:
            verification += f"; {GUIDELINE_FIELD_EVIDENCE}"
        if name == "request_semantic_guideline_waiver":
            verification += f"; {WAIVER_REST_CONTRACT_EVIDENCE}"
        if name in CARD_AUTHORING_TOOLS:
            verification += f"; {CARD_AUTHORING_EVIDENCE}"
        if name in EXECUTION_FIELD_TOOLS:
            verification += f"; {EXECUTION_FIELD_EVIDENCE}"
        if name in traceability_tools:
            verification += f"; {CODE_TRACEABILITY_FIELD_EVIDENCE}"
        if name in PLANNING_FIELD_TOOLS:
            verification += f"; {PLANNING_FIELD_EVIDENCE}"
        if name in AGENT_ACTIVITY_FIELD_TOOLS:
            verification += f"; {AGENT_ACTIVITY_FIELD_EVIDENCE}"
        if name in COLLABORATION_FIELD_TOOLS:
            verification += f"; {COLLABORATION_FIELD_EVIDENCE}"
        if name in STRUCTURED_SPEC_FIELD_TOOLS:
            verification += f"; {STRUCTURED_SPEC_FIELD_EVIDENCE}"
        if name in CONSOLIDATION_REST:
            verification += f"; {CONSOLIDATION_FIELD_EVIDENCE}"
        if name in KG_QUERY_FIELD_TOOLS:
            verification += f"; {KG_QUERY_FIELD_EVIDENCE}"
        if name in KG_COGNITIVE_FIELD_TOOLS:
            verification += f"; {KG_COGNITIVE_FIELD_EVIDENCE}"
        if name in KG_NATIVE_QUERY_REST:
            verification += f"; {KG_NATIVE_QUERY_FIELD_EVIDENCE}"
        rows.append({
            "id": row["id"], "old_tool": old_tool,
            "destination": destination, "authority": authority,
            "justification": justification, "origin_path": row["path"], "origin_line": row["line"],
            "schema_baseline": row["schema"], "rest_name_match_candidates": json.dumps(matches),
            "source_use_cases": json.dumps(sorted(use_cases)),
            "rest_shared_use_case_routes": json.dumps(shared_routes),
            "rest_verified_routes": json.dumps(verified_routes),
            "contract_verification": verification,
        })
    write_csv(ROOT / "MCP_TOOL_CROSSWALK.csv", " ".join(rows[0]), rows)
    return rows


PLANNING_REGISTRY_PATH = "src/okto_pulse/core/domain/spec_planning_readiness.py"
PLANNING_GATE_ALIASES = {
    "spec_validation": "gate_contract:spec_validation",
    "decomposition": "gate_contract:spec_qualitative_evaluation",
    "curated_checklist": "gate_contract:spec_checklist",
}
PLANNING_BOARD_FIELDS = {
    "requirement_lint": ("require_spec_validation",),
    "policy_compliance": (),
    "architecture": ("auto_derive_spec_resources_enabled", "auto_derive_spec_resource_types"),
    "resource_coverage": ("require_spec_validation", "require_spec_resource_task_coverage"),
}
INSTALLED_PLANNING_GATES_EVIDENCE = "inventory/r5-installed-planning-gate-census.json"
REQUIREMENT_LINT_RESTART = "inventory/r5-requirement-lint-edition-restart.json"
REQUIREMENT_LINT_CONTROLS = "inventory/r5-requirement-lint-board-controls.json"


def pinned_planning_components(source: bytes) -> dict[str, int]:
    declaration = next(
        node.value for node in ast.parse(source).body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "PLANNING_COMPONENTS"
            for target in node.targets
        )
    )
    components = {ast.literal_eval(entry): entry.lineno for entry in declaration.elts}
    if len(components) != len(declaration.elts):
        raise ValueError("Duplicate key in the pinned planning registry")
    return components


def spec_planning_gate_rows(core_snapshot: Path, board_settings: list[dict]) -> list[dict]:
    readiness_path = "src/okto_pulse/core/services/spec_planning_readiness.py"
    service_path = "src/okto_pulse/core/services/main.py"
    readiness = ast.parse((core_snapshot / readiness_path).read_bytes())
    declaration = next(
        node.value for node in readiness.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "PLANNING_COVERAGE_CHECKS"
            for target in node.targets
        )
    )
    service = ast.parse((core_snapshot / service_path).read_bytes())
    card_service = next(
        node for node in service.body if isinstance(node, ast.ClassDef) and node.name == "CardService"
    )
    methods = {node.name: node for node in card_service.body if isinstance(node, ast.AsyncFunctionDef)}
    settings_by_field = {setting["setting"]: setting for setting in board_settings}
    core_sources = SourceDeclarations(lambda path: (core_snapshot / path).read_bytes(), OPERATIONAL_GATE_CORE)
    _, board_model = core_sources.declaration("models/schemas.py", "BoardSettings")

    def board_default(field):
        schema = json.loads(settings_by_field[field]["baseline_contract"])
        return board_policy_default(schema, field, board_model)

    test_refs = planning_test_references({row["id"]: row for row in read_csv(INVENTORY / "test_baseline.csv")})
    native_rules = planning_native_rules(lambda path: (core_snapshot / path).read_bytes())
    purposes = {
        "acceptance_coverage": "Require scenario coverage for acceptance criteria.",
        "test_card_coverage": "Require an active linked Test Card for each scenario.",
        "business_coverage": "Require FR-to-BR coverage and direct or qualified inherited BR ownership.",
        "technical_coverage": "Require Task coverage for structured technical requirements.",
        "contract_coverage": "Require Task coverage for API contracts.",
        "integration_coverage": "Require Task coverage for active integration requirements.",
        "observability_coverage": "Require Task coverage for active observability requirements.",
        "task_requirement_links": "Require a direct FR, TR, BR, IR or OR link for active normal Tasks.",
        "decision_verification": "Require a complete verification plan for each active Decision.",
        "code_evidence": "Require applicable Code Evidence Matrix coverage and current projection integrity.",
    }
    evidence = {
        "task_requirement_links": SPEC_PLANNING_STRUCTURAL_GATE_EVIDENCE,
        "decision_verification": (
            f"{SPEC_PLANNING_STRUCTURAL_GATE_EVIDENCE}; {TRACEABILITY_MODE_BOARD_EVIDENCE}"
        ),
    }
    rows = []
    for entry in declaration.elts:
        key, method, skip, field = ast.literal_eval(entry)
        board_override = f"{skip}_global" if skip else None
        entity_override = {"entity": "Spec", "field": skip} if skip else None
        if key == "task_requirement_links":
            board_override = "skip_task_requirement_link_gate_global"
            entity_override = {"entity": "Task", "field": "skip_task_requirement_link_gate"}
        setting = settings_by_field[board_override] if board_override else None
        service_ref = f"core:{service_path}:{methods[method].lineno}"
        rows.append({
            "id": f"gate_contract:spec_planning_{key}",
            "setting": key,
            "schema": f"core:{readiness_path}:{entry.lineno}",
            "baseline_contract": json.dumps({
                "entity": "Spec",
                "stage": "technical validation" if key == "acceptance_coverage" else "planning and execution admission",
                "purpose": purposes[key],
                "scope": "Spec in Board scope",
                "native_rule": native_rules[key],
                "content_field": field,
                "board_override": board_override,
                "board_override_default": board_default(board_override) if board_override else None,
                "entity_override": entity_override,
                "preview": "Spec planning readiness",
                "lite_action": "pulse_transition validate" if key == "acceptance_coverage" else "pulse_transition validate or start",
            }, ensure_ascii=False, sort_keys=True),
            "ui_references": setting["ui_references"] if setting else "[]",
            "service_reference_candidates": json.dumps([service_ref]),
            "test_reference_candidates": json.dumps(test_refs[key]),
            "disposition": "KEEP",
            "authority": "DEFAULT KEEP/A1-06",
            "resulting_rule": purposes[key],
            "test_evidence": evidence.get(key, BOARD_COVERAGE_OVERRIDE_EVIDENCE),
        })
    scenario_gate = next(row for row in rows if row['setting'] == 'test_card_coverage')
    scenario_gate.update(
        disposition='MODIFY',
        authority='M05/M07/A1-06/A1-07',
        resulting_rule='Require each scenario to link to an active same-board Task, Test or Bug.',
        test_evidence=f'{BOARD_COVERAGE_OVERRIDE_EVIDENCE}; {SPEC_PLANNING_STRUCTURAL_GATE_EVIDENCE}',
    )
    for row in rows:
        key = row["setting"]
        if key == "decision_verification":
            continue
        if key != "code_evidence":
            row["test_evidence"] += f"; {BOARD_GATE_EFFECT_EVIDENCE}"
        row["test_evidence"] += f"; {BOARD_GATE_EXPLANATIONS}"
        if row["disposition"] == "KEEP":
            row.update(disposition="MODIFY", authority="K06/A16/A1-06")
        else:
            row["authority"] += "/K06/A16"
        row["resulting_rule"] += " Report the Board policy or Spec exception when disabled."
        if key in {"acceptance_coverage", "test_card_coverage"}:
            row["test_evidence"] += f"; {SPEC_COVERAGE_EXCEPTION_EVIDENCE}"
        if key == "task_requirement_links":
            row["resulting_rule"] = (
                f'{purposes[key]} Show Off for a Board-wide exception. '
                "Direct blocked callers to the Lite Task link action."
            )
        if key == "code_evidence":
            row["resulting_rule"] += " Report an exception after native projection integrity is verified."

    registry = pinned_planning_components((core_snapshot / PLANNING_REGISTRY_PATH).read_bytes())
    observations = {
        call.args[0].value: call.lineno
        for call in ast.walk(readiness)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "observe"
        and call.args and isinstance(call.args[0], ast.Constant)
    }
    additional = {
        "requirement_lint": (
            "Require accepted Requirement Lint for the current edition when technical validation is enabled.",
            ("tests/test_spec_planning_lint_parity.py", INSTALLED_PLANNING_GATES_EVIDENCE),
        ),
        "policy_compliance": (
            "Apply the native transition requirements from adopted Guideline metrics and current policy evidence.",
            ("tests/test_spec_planning_policy_parity.py", SPEC_PLANNING_BOARD_READ_EVIDENCE),
        ),
        "architecture": (
            "Require a provided or explicitly inapplicable Architecture resource when Board propagation requires it.",
            ("tests/test_spec_planning_resource_parity.py", INSTALLED_PLANNING_GATES_EVIDENCE),
        ),
        "resource_coverage": (
            "Require task coverage of effective Architecture and Mockups at configured technical validation.",
            ("tests/test_spec_planning_resource_parity.py", RESOURCE_COVERAGE_BOARD_EVIDENCE, INSTALLED_PLANNING_GATES_EVIDENCE),
        ),
    }
    diagnostics = {
        "policy_compliance": (
            "Show native inapplicability in the operator panel. "
            "Include the native assessment and waiver read projection in the assigned Board's MCP validation cycle."
        ),
        "architecture": "Report when Board policy disables Architecture and when the Spec has a native N/A mark.",
        "resource_coverage": "Identify whether Board policy disabled resource task coverage or Spec validation.",
    }
    for key, (purpose, evidence_paths) in additional.items():
        fields = PLANNING_BOARD_FIELDS[key]
        field_defaults = {field: board_default(field) for field in fields}
        ui_refs = sorted({ref for field in fields for ref in json.loads(settings_by_field[field]["ui_references"])})
        services = [f"core:{readiness_path}:{observations[key]}"]
        if key == "requirement_lint":
            services.extend(core_sources.reference("services/main.py", symbol) for symbol in (
                "SpecService.require_planning_lint", "SpecService._enforce_spec_requirement_lint_gate",
            ))
        row = {
            "id": PLANNING_GATE_PREFIX + key,
            "setting": key,
            "schema": f"core:{PLANNING_REGISTRY_PATH}:{registry[key]}",
            "baseline_contract": json.dumps({
                "entity": "Spec", "stage": "planning admission", "purpose": purpose, "board_settings": field_defaults,
                "scope": "Spec in Board scope", "native_rule": native_rules[key],
                "preview": "Spec planning readiness", "lite_action": "pulse_transition validate or start",
            }, ensure_ascii=False, sort_keys=True),
            "ui_references": json.dumps(ui_refs),
            "service_reference_candidates": json.dumps(services),
            "test_reference_candidates": json.dumps(test_refs[key]),
            "disposition": "KEEP",
            "authority": "DEFAULT KEEP/A1-06",
            "resulting_rule": purpose,
            "test_evidence": "; ".join(evidence_paths),
        }
        if key in diagnostics:
            row.update(disposition="MODIFY", authority=SPEC_RESOURCE_STATUS_DELTA[0],
                       resulting_rule=f"{purpose} {diagnostics[key]}")
            row["test_evidence"] += "; frontend/src/components/specs/__tests__/SpecValidationSummary.test.tsx"
            row["test_evidence"] += f"; {SPEC_RESOURCE_STATUS_EVIDENCE}"
        rows.append(row)
    if {row["setting"] for row in rows} | PLANNING_GATE_ALIASES.keys() != registry.keys():
        raise ValueError("Planning gate rows do not cover the pinned component registry")
    return rows


def code_traceability_scope_bindings(pinned_source) -> dict:
    native = SourceDeclarations(pinned_source, OPERATIONAL_GATE_CORE)
    path = "services/main.py"
    symbol = "evaluate_code_traceability_transition"
    source, evaluator = native.declaration(path, symbol)
    fields = {"settings", "board_id", "subject_id", "version_field", "subject_version"}
    assignments = {
        target.id: ast.get_source_segment(source, statement.value)
        for statement in evaluator.body if isinstance(statement, ast.Assign)
        for target in statement.targets if isinstance(target, ast.Name) and target.id in fields
    }
    if assignments.keys() != fields:
        raise ValueError("Missing a pinned Code Traceability scope field")
    fallback, = (
        node for node in evaluator.body if isinstance(node, ast.If)
        and any(isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "subject_version" for target in statement.targets
        ) for statement in node.body)
    )
    return {
        "source": native.reference(path, symbol),
        "selectors": assignments,
        "revision_fallback": ast.get_source_segment(source, fallback),
    }


def code_traceability_gate_rows(core_snapshot: Path, board_settings: list[dict]) -> list[dict]:
    """Classify each native Code Traceability phase against its pinned declaration."""
    service_path = "src/okto_pulse/core/services/code_traceability_gate.py"
    tests_path = "tests/test_code_traceability_gate.py"
    source = ast.parse((core_snapshot / service_path).read_bytes())
    classes = {node.name: node for node in source.body if isinstance(node, ast.ClassDef)}
    phase_lines = {
        ast.literal_eval(node.value): node.lineno
        for node in classes["CodeTraceabilityGatePhase"].body
        if isinstance(node, ast.Assign)
    }
    methods = {
        node.name: node.lineno
        for node in classes["CodeTraceabilityGateEvaluator"].body
        if isinstance(node, ast.FunctionDef)
    }
    phase_selector = next(
        node for node in source.body
        if isinstance(node, ast.FunctionDef) and node.name == "phases_for_transition"
    )
    tests = {
        node.name: node.lineno
        for node in ast.parse((core_snapshot / tests_path).read_bytes()).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    settings = {item["setting"]: item for item in board_settings}
    scope_bindings = code_traceability_scope_bindings(lambda path: (core_snapshot / path).read_bytes())
    receipt_fields = (
        "code_traceability.preflight_freshness_seconds",
        "code_traceability.minimum_trust",
        "code_traceability.observed_state_policy",
        "code_traceability.receipt_content",
    )
    contracts = {
        "refinement_evidence": {
            "entity": "Refinement",
            "baseline_transition": "review to approved or approved to done",
            "lite_transition": "Also review to done for direct completion.",
            "condition": "Check current applicable receipts for cited active Code Evidence and verify materiality. Preserve valid greenfield absence and scoped source-unavailable waivers.",
            "fields": ("code_traceability.evidence_attestation", *receipt_fields),
            "method": "_refinement_evidence_blockers",
            "test": "test_refinement_gate_rejects_unrelated_waiver_for_stale_receipt",
            "changed": True,
            "evidence": (TRACEABILITY_MODE_BOARD_EVIDENCE, REFINEMENT_RECEIPT_POLICY, REFINEMENT_RECEIPT_MODES),
        },
        "spec_evidence_disposition": {
            "entity": "Spec",
            "baseline_transition": "draft to review or review to approved",
            "lite_transition": "Also review to in_progress for direct start.",
            "condition": "Require a link or final disposition for every inherited active Evidence unless the Board or Spec coverage override applies.",
            "entity_override": "Spec.skip_code_evidence_coverage",
            "fields": ("skip_code_evidence_coverage_global",),
            "method": "_spec_disposition_blockers",
            "test": "test_spec_inheritance_includes_prior_active_evidence_from_snapshot",
            "changed": True,
            "evidence": (BOARD_COVERAGE_OVERRIDE_EVIDENCE, "tests/test_spec_validation_lifecycle_gate.py",
                         SPEC_DISPOSITION_POLICY),
        },
        "card_target": {
            "entity": "Card",
            "baseline_transition": "enter in_progress from a different state except done",
            "lite_transition": "Use the native predicate for forward execution admission and preserve the Done reopen recovery path.",
            "condition": "Check active targets, evidence-supported entity coverage, scoped waivers, configured target resolution and receipt freshness, and parallel overlap.",
            "fields": ("code_traceability.target_resolution", "code_traceability.overlap_policy", *receipt_fields),
            "method": "_card_target_blockers",
            "test": "test_card_gate_checks_current_resolution_overlap_and_advisory_mode",
            "changed": False,
            "evidence": (TRACEABILITY_MODE_BOARD_EVIDENCE, CARD_TARGET_RECEIPT_POLICY, CARD_OVERLAP_POLICY,
                         CARD_OBSERVED_STATE_POLICY),
        },
        "card_execution": {
            "entity": "Card",
            "baseline_transition": "enter validation or done from a different state",
            "lite_transition": "Use the native execution predicate on entry to validation or done.",
            "condition": "Require a matching execution record and current technical result receipt for each active target revision.",
            "fields": receipt_fields,
            "method": "_card_execution_blockers",
            "test": "test_card_execution_requires_current_agent_result_receipt",
            "changed": False,
            "evidence": ("upstream/core/tests/test_code_traceability_gate.py", TRACEABILITY_MODE_BOARD_EVIDENCE,
                         CARD_EXECUTION_RECEIPT_POLICY),
        },
    }
    if contracts.keys() != phase_lines.keys():
        raise ValueError("Code Traceability phase inventory differs from the pinned Core enum")
    rows = []
    for phase, contract in contracts.items():
        configured = [settings[field] for field in ("code_traceability.mode", *contract["fields"])]
        method, test = contract["method"], contract["test"]
        rows.append({
            "id": f"gate_contract:code_traceability_{phase}",
            "setting": f"code_traceability_{phase}",
            "schema": f"core:{service_path}:{phase_lines[phase]}",
            "baseline_contract": json.dumps({
                "entity": contract["entity"],
                "stage": phase,
                "scope": {"subject_type": contract["entity"].lower(), **scope_bindings},
                "transition": contract["baseline_transition"],
                "purpose": contract["condition"],
                "board_settings": {
                    row["setting"]: json.loads(row["baseline_contract"])["default"]
                    for row in configured
                },
                "entity_override": contract.get("entity_override"),
                "outcome": "Use native typed diagnostics and the saved enforcement mode.",
            }, sort_keys=True),
            "ui_references": json.dumps(sorted({
                ref for row in configured for ref in json.loads(row["ui_references"])
            })),
            "service_reference_candidates": json.dumps([
                f"core:{service_path}:{phase_selector.lineno}",
                f"core:{service_path}:{methods[method]}",
            ]),
            "test_reference_candidates": json.dumps([f"core:{tests_path}:{tests[test]}"]),
            "disposition": "MODIFY" if contract["changed"] else "KEEP",
            "authority": "M03/M08/A1-06" if contract["changed"] else "DEFAULT KEEP/A1-06",
            "resulting_rule": contract["lite_transition"],
            "test_evidence": "; ".join((TRACEABILITY_PHASE_INVENTORY_EVIDENCE, *contract["evidence"])),
        })
    return rows


def board_settings_matrix(schemas: dict, snapshots: Path) -> list[dict]:
    ui_path = "frontend/src/components/board/BoardSettingsForm.tsx"
    ui_files = [
        ui_path,
        "frontend/src/components/board/deliveryGateSettings.ts",
    ]
    community = snapshots / "okto-pulse"
    ui_sources = {
        path: (community / path).read_text(encoding="utf-8").splitlines()
        for path in ui_files
    }
    rows = []
    code_references = defaultdict(list)
    tests = defaultdict(list)
    setting_names = set(schemas["BoardSettings"]["properties"]) | set(
        schemas["CodeTraceabilitySettings"]["properties"]
    )
    settings_pattern = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, setting_names))) + r")\b")
    python_sources = (
        (edition, source, path)
        for edition, name in (("core", "okto-pulse-core"), ("community", "okto-pulse"))
        for source in (snapshots / name,)
        for directory in ("src", "tests")
        for path in sorted((source / directory).rglob("*.py"), key=Path.as_posix)
    )
    for edition, source, file in python_sources:
        relative = file.relative_to(source).as_posix()
        references = tests if relative.startswith("tests/") else code_references
        for line, text in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
            for name in set(settings_pattern.findall(text)):
                references[name].append(f"{edition}:{relative}:{line}")

    def visit(model: str, prefix: str = "", ancestors: tuple[str, ...] = ()) -> None:
        for name, schema in schemas[model]["properties"].items():
            field = prefix + name
            refs = [
                f"{path}:{line}" for path, source in ui_sources.items()
                for line, text in enumerate(source, 1)
                if re.search(r"\b" + re.escape(name) + r"\b", text)
            ]
            authority, resulting_rule = POLICY_DELTAS.get(
                field, ("DEFAULT KEEP", "Preserve the original typed policy and behavior."),
            )
            rows.append({
                "id": f"board_setting:{field}", "setting": field,
                "schema": f"inventory/baseline-openapi.json#/components/schemas/{model}/properties/{name}",
                "baseline_contract": json.dumps(schema, ensure_ascii=False, sort_keys=True),
                "ui_references": json.dumps(refs),
                "service_reference_candidates": json.dumps(code_references[name]),
                "test_reference_candidates": json.dumps(tests[name]),
                "disposition": "KEEP" if authority == "DEFAULT KEEP" else "MODIFY",
                "authority": authority, "resulting_rule": resulting_rule,
                "test_evidence": "; ".join(filter(None, (
                    GATE_TEST_EVIDENCE.get(f"board_setting:{field}"), BOARD_SETTINGS_RUNTIME_EVIDENCE,
                ))),
            })
            reference = schema.get("$ref", "").removeprefix("#/components/schemas/")
            if reference not in ancestors and schemas.get(reference, {}).get("properties"):
                visit(reference, field + ".", (*ancestors, model))

    visit("BoardSettings")
    if unknown := POLICY_DELTAS.keys() - {row["setting"] for row in rows}:
        raise ValueError(f"Settings not found in baseline schema: {sorted(unknown)}")
    for row in native_gate_rows(
        lambda path: (snapshots / "okto-pulse-core" / path).read_bytes(),
        lambda path: (community / path).read_bytes(),
        schemas["BoardSettings"]["properties"],
    ):
        is_human = row["setting"] == "human_control_required"
        rows.append({
            **row,
            "disposition": "MODIFY" if is_human else "KEEP",
            "authority": "M04/M08/R01/R02" if is_human else "DEFAULT KEEP",
            "resulting_rule": (
                "Remove mandatory human approval and actor separation on lifecycle admission. Preserve authored decisions and the operator controls for explicit policy overrides."
                if is_human else "Preserve the deterministic gate and decision contract."
            ),
            "test_evidence": "; ".join((GATE_TEST_EVIDENCE[row["id"]], NATIVE_GATE_BINDINGS_EVIDENCE)),
        })
    board_rows = [row for row in rows if row["id"].startswith("board_setting:")]
    bug_gate_path = "src/okto_pulse/core/domain/card_transition.py"
    bug_gate_tree = ast.parse((snapshots / "okto-pulse-core" / bug_gate_path).read_bytes())
    bug_gate_methods = {
        node.name: node.lineno for node in bug_gate_tree.body
        if isinstance(node, ast.FunctionDef)
    }
    bug_gate_settings = [row for row in board_rows if row["setting"] in BUG_REGRESSION_BOARD_FIELDS]
    assert len(bug_gate_settings) == len(BUG_REGRESSION_BOARD_FIELDS)
    for row in bug_gate_settings:
        row["ui_references"] = json.dumps([f"{ui_path}#BoardSettingsForm"])
        row["test_evidence"] += f"; {BUG_REGRESSION_SETTINGS_EVIDENCE}; {A16_BOARD_POLICY_EVIDENCE}"
    rows.append({
        "id": "gate_contract:bug_regression", "setting": "bug_regression",
        "schema": f"core:{bug_gate_path}:{bug_gate_methods['bug_regression_gate_applies']}",
        "baseline_contract": json.dumps({
            "entity": "Bug", "scope": "board", "stage": "execution advances",
            "board_settings": {row["setting"]: json.loads(row["baseline_contract"])["default"] for row in bug_gate_settings},
            "blocker": "missing_regression_test_task",
        }, sort_keys=True),
        "ui_references": json.dumps([f"{ui_path}#BoardSettingsForm"]),
        "service_reference_candidates": json.dumps([
            f"core:{bug_gate_path}:{bug_gate_methods[method]}"
            for method in ("bug_regression_gate_applies", "bug_regression_evidence_block")
        ]),
        "test_reference_candidates": json.dumps(sorted({
            ref for row in bug_gate_settings for ref in json.loads(row["test_reference_candidates"])
        })),
        "disposition": "MODIFY", "authority": BUG_REGRESSION_BOARD_AUTHORITY,
        "resulting_rule": "Apply the configured Board minimum severity on execution advances, with direct regression scenarios or linked Test evidence.",
        "test_evidence": "; ".join((BUG_REGRESSION_SEVERITY_EVIDENCE, BUG_REGRESSION_SETTINGS_EVIDENCE,
                                    A16_BOARD_POLICY_EVIDENCE)),
    })
    rows.extend(spec_planning_gate_rows(snapshots / "okto-pulse-core", board_rows))
    rows.extend(code_traceability_gate_rows(snapshots / "okto-pulse-core", board_rows))
    for row in rows:
        if row["id"] == "board_setting:require_full_context_for_critical_actions":
            row["test_evidence"] += f"; {CRITICAL_CONTEXT_POLICY_RESTART_EVIDENCE}"
        if row["id"] == "board_setting:code_traceability.receipt_content":
            row["test_evidence"] += f"; {RECEIPT_CONTENT_PAIRED_EVIDENCE}"
        if row["id"] == "gate_contract:spec_validation":
            row.update(disposition="MODIFY", authority="M03/M04/M08/R01/K06/A16",
                       resulting_rule="Allow assessment during Review. Require current technical validation before execution where configured. Identify the Board policy when technical validation is disabled.")
            row["test_evidence"] += f"; {BOARD_GATE_EXPLANATIONS}"
        if row["id"] == "board_setting:analytics" or row["id"].startswith((
            "board_setting:analytics.version", "board_setting:analytics.flow_health",
        )):
            row["test_evidence"] += "; inventory/r5-flow-health-policy-verification.json"
        if row["id"] == "board_setting:analytics.flow_health":
            row["test_evidence"] += f"; {COMPACT_BOARD_SETTINGS_EVIDENCE}"
        if row["id"] in {
            "gate_contract:spec_validation", "gate_contract:resource_gate", "gate_contract:spec_planning_code_evidence",
            "board_setting:require_spec_validation", "board_setting:require_spec_resource_task_coverage",
            "board_setting:auto_derive_spec_resources_enabled", "board_setting:auto_derive_spec_resource_types",
            "board_setting:skip_code_evidence_coverage_global",
        }:
            row["test_evidence"] += f"; {INSTALLED_PLANNING_GATES_EVIDENCE}"
        if row["id"] in {
            "board_setting:skip_code_evidence_coverage_global", "gate_contract:spec_planning_code_evidence",
            "gate_contract:code_traceability_spec_evidence_disposition",
        }:
            row["test_evidence"] += f"; {CODE_EVIDENCE_SKIP_RESTART}"
        if row["id"] in {
            "board_setting:require_spec_validation", "gate_contract:spec_validation", "gate_contract:spec_checklist",
        }:
            row["test_evidence"] += "; inventory/r5-native-spec-validation-policy-verification.json"
        if row["id"] in {"board_setting:require_spec_validation", "gate_contract:spec_planning_requirement_lint"}:
            row["test_evidence"] += f"; {REQUIREMENT_LINT_RESTART}"
        if row["id"] in {
            "board_setting:require_spec_validation", "board_setting:lint_languages",
            "gate_contract:spec_planning_requirement_lint",
        }:
            row["test_evidence"] += f"; {REQUIREMENT_LINT_CONTROLS}"
        if row["id"] in {f"board_setting:code_traceability.{field}" for field in REFINEMENT_RECEIPT_FIELDS}:
            row["test_evidence"] += f"; {REFINEMENT_RECEIPT_POLICY}"
        if row["id"] == "gate_contract:spec_planning_requirement_lint":
            row["resulting_rule"] += " Name the effective Board policy in the Lite Off diagnostic."
        if row["id"] == "gate_contract:spec_validation":
            row["test_evidence"] += "; inventory/r5-spec-validation-race-and-replay-verification.json"
        if row["id"] in {
            "board_setting:skip_decisions_coverage_global", "gate_contract:spec_planning_decision_verification",
        }:
            row["test_evidence"] += "; inventory/r5-current-decision-planning-policy-verification.json"
        if row["id"].startswith("gate_contract:") and row["setting"] in ADDENDUM_GATE_AUTHORITIES:
            row["authority"] += f'/{ADDENDUM_GATE_AUTHORITIES[row["setting"]]}'
    rows.extend(operational_gate_rows(
        lambda path: (snapshots / "okto-pulse-core" / path).read_bytes(),
        lambda path: (snapshots / "okto-pulse" / path).read_bytes(),
        board_rows,
    ))
    pinned_source = snapshots / "okto-pulse-core" / "src" / "okto_pulse"
    registry_source = (pinned_source / REGISTRY_SOURCE).read_bytes()
    _, pinned_edges = read_registry(registry_source, (pinned_source / ENUM_SOURCE).read_bytes())
    tests = {row["id"]: row for row in read_csv(INVENTORY / "test_baseline.csv")}
    rows.extend(transition_gate_rows(registry_source, pinned_edges, board_rows, tests,
                                    pinned_source=lambda path: (snapshots / "okto-pulse-core" / path).read_bytes()))
    write_csv(ROOT / "GATE_MATRIX.csv", " ".join(rows[0]), rows)
    return rows


def resource_inventory() -> list[dict]:
    files = read_csv(INVENTORY / "resource_candidates.csv")
    rows = [{
        "id": row["id"], "repository": row["repository"], "path": row["path"],
        "symbol": "", "kind": "file or application capability", "uri": "",
        "baseline_proof": row["git_blob"], "disposition": "KEEP", "authority": "DEFAULT KEEP",
    } for row in files]
    for row in rows:
        if delta := REVIEWED_SURFACE_DELTAS.get(row["id"]):
            row.update(disposition="MODIFY", authority=delta[0])
    resources = read_json(INVENTORY / "baseline-mcp-resources.json")
    for uri, item in resources.items():
        rows.append({
            "id": f"mcp_resource:community:{uri}", "repository": "community",
            "path": "src/okto_pulse/community/adapters/resources.py",
            "symbol": item["name"], "kind": "MCP documentation exposure", "uri": uri,
            "baseline_proof": f"baseline-mcp-resources.json#/{uri}",
            "disposition": "MODIFY", "authority": "M02",
        })
    write_csv(INVENTORY / "resources.csv", " ".join(rows[0]), rows)
    return [row for row in rows if row["kind"] == "MCP documentation exposure"]


def bind_api_clients(routes: list[dict]) -> None:
    def route_key(path: str) -> str:
        return re.sub(r"\{[^{}]*\}", "{}", path)

    clients = defaultdict(list)
    for row in read_csv(INVENTORY / "frontend_api_calls.csv"):
        clients[(row["method"], route_key(row["route"]))].append(
            f'{row["path"]}:{row["line"]}#{row["owner"]}'
        )
    tagged = read_json(INVENTORY / "r5-frontend-rest-consumer-bindings.json")["editions"]["tagged"]
    if tagged["source_commit"] != BASELINES["community"][1]:
        raise ValueError("Frontend REST bindings use a different tagged Community tree")
    confirmed_consumers = frontend_consumers_by_operation(tagged["ui_route_dependencies"])
    for route in routes:
        route["frontend_callsite_candidates"] = json.dumps(
            clients.get((route["method"], route_key(route["route"])), []),
        )
        operation = f'{route["method"]}:{route["openapi_path"]}'
        route["confirmed_frontend_declarations"] = json.dumps(confirmed_consumers.get(operation, []))


# Apply the reviewed delta to each affected surface. A file can carry
# additional changes beyond a particular endpoint or declaration.
OFFLINE_ARTIFACT_CASE_DELTAS = {
    "test_core_wheel_metadata_omits_removed_asyncpg":
        "Read the built Lite METADATA and audit the single artifact for the removed dependency.",
    "test_core_auditor_fails_closed_when_built_wheel_metadata_reintroduces_asyncpg":
        "Require a blocking diagnostic when a copy of the built Lite METADATA declares asyncpg.",
    "test_core_wheel_includes_cleanup_modules":
        "Verify the retained Core boundary and runtime-neutral modules in the unified wheel.",
    "test_community_wheel_metadata_entrypoint_and_content":
        "Verify the Lite console entrypoint, unified dependencies and retained Community adapter modules.",
    "test_core_wheel_clean_venv_reinstall_imports_without_asyncpg":
        "Import the packaged Core modules with the Lite runtime import fenced and asyncpg absent.",
    "test_community_wheel_artifact_installs_and_entrypoint_runs":
        "Install the Lite wheel without resolving dependencies again and exercise the retained console entrypoint.",
    "test_combined_core_community_wheels_clean_install_offline":
        "Install the unified wheel and the lock-pinned runtime, including the ML dependencies, offline in a fresh environment.",
    "test_offline_install_from_wheelhouse":
        "Install the runtime from the hash-pinned wheelhouse with the index and cache disabled, then start the unified wheel.",
}


REVIEWED_SURFACE_DELTAS = {
    "domain:community:src/okto_pulse/community/api/analytics_transport.py#CoverageObligationDTO": (
        "M10/K17", "Expose the two optional native Decision verification fields in canonical coverage.",
    ),
    "domain:community:src/okto_pulse/community/api/bug_cognitive_closure.py#BugCognitiveClosureEvaluateRequest": (
        "M02/M11/R08/K17", "Accept nullable evidence before native cognitive closeout validation.",
    ),
    "domain:community:src/okto_pulse/community/api/policy_governance.py#GuidelineRevisionPatchRequest": (
        "A1-13", "Close Guideline revision authoring to custom metric definitions and retain the validated content edits.",
    ),
    "domain:community:src/okto_pulse/community/api/policy_governance.py#PreviewGuidelineImpactRequest": (
        "A1-13", "Use inherited metric thresholds in impact previews without accepting new overrides.",
    ),
    "domain:community:src/okto_pulse/community/api/policy_governance.py#RetireGuidelineRequest": (
        "M02/R08/A1-12", "Accept an omitted retirement identity and use the original deterministic identity.",
    ),
    "domain:community:src/okto_pulse/community/api/quality_assessments.py#RequirementLintAssessmentInput": (
        "M02/K17", "Accept the optional native evaluated rule count with its strict lower bound.",
    ),
    "domain:community:src/okto_pulse/community/api/specs.py#SpecDependencyRecordResponse": (
        "M02/R08/K15/K17", "Return the six optional native create and remove audit snapshot fields.",
    ),
    "domain:community:src/okto_pulse/community/api/specs.py#ScenarioEvidenceExecutionRequest": SCENARIO_REPLAY_DELTA,
    "domain:community:src/okto_pulse/community/config.py#CommunitySettings": (
        "M01/M12", "Resolve the separate Lite home by default and retain the legacy KG path sentinel.",
    ),
    "test_baseline:core:tests/test_mcp_consolidated_list_handlers.py#test_list_by_board_spec_structure": (
        "M01/K17/A03",
        "Check the seeded Spec by identity while preserving the native list payload and edition assertions.",
    ),
    "files:community:tests/test_application_persistence_adapter.py": (
        "M08/K15/A16/A47",
        "Verify equivalent SQLite Board settings JSON and reject a real change while acquiring the write fence.",
    ),
    **dict.fromkeys((
        "api_routes:community:PATCH:/api/v1/boards/{board_id}/analytics/flow-health/settings",
        "api_routes:community:POST:/api/v1/boards/{board_id}/analytics/flow-health/settings/restore",
    ), (
        "M08/K06/K15/A16",
        "Preserve preexisting legacy lifecycle settings when saving or restoring Flow Health. "
        "Accept equivalent SQLite settings JSON and reject a changed snapshot or stale policy revision.",
    )),
    **dict.fromkeys((
        "files:core:tests/test_flow_health_settings.py",
        "test_baseline:core:tests/test_flow_health_settings.py#test_board_service_write_fences_the_full_settings_document",
    ), (
        "K06/K15/A16",
        "Verify that the revisioned Flow Health save preserves stored legacy lifecycle settings.",
    )),
    **dict.fromkeys((
        "api_routes:community:POST:/api/v1/boards/{board_id}/specs",
        "api_routes:community:PATCH:/api/v1/specs/{spec_id}",
    ), (
        "M02/K15/K17/A46",
        "Return a typed HTTP 409 for a duplicate scenario identity. Preserve the accepted request and response contracts.",
    )),
    **dict.fromkeys((
        "api_routes:community:GET:/api/v1/boards",
        "api_routes:community:GET:/api/v1/boards/{board_id}",
        "api_routes:community:POST:/api/v1/boards",
    ), (
        "M03/M08/R02/K06/A15",
        "Apply the Lite defaults for same-agent answering and advisory reviewer separation. Preserve typed Board Settings, "
        "explicit stored values and existing list, read and write contracts.",
    )),
    "api_routes:community:PATCH:/api/v1/boards/{board_id}": (
        "M03/M08/R02/K06/A15",
        "Apply Lite Board defaults and preserve stored cognitive and decomposition policy, including the legacy qualitative threshold, "
        "across typed settings edits.",
    ),
    "api_routes:community:GET:/api/v1/boards/{board_id}/lineage": (
        "M07/K03/A10/A55",
        "Add the explicitly saved corrects relation to lineage. Preserve precedes, the existing relation types and the response envelope.",
    ),
    **{
        f"api_routes:community:{operation}": EVIDENCE_ERROR_REST_DELTA
        for operation in (
            DELIVERY_REST_ROUTES["get_decision_reviews"],
            DELIVERY_REST_ROUTES["record_decision_reviews"],
            f"POST:{DELIVERY_SPEC_PATH}/delivery-evidence",
        )
    },
    f"api_routes:community:{DELIVERY_REST_ROUTES['get_delivery_evidence']}": (
        EVIDENCE_ERROR_REST_DELTA[0],
        f"{EVIDENCE_ERROR_REST_DELTA[1]} {DELIVERY_READINESS_RETRY_GUIDANCE} {DELIVERY_RESUME_REST_GUIDANCE} "
        + DELIVERY_READINESS_REST_ACTIONS[1],
    ),
    **{
        f"gate_candidates:core:src/okto_pulse/core/services/delivery_readiness.py#{symbol}": DELIVERY_READINESS_REST_ACTIONS
        for symbol in ("DeliveryReadinessService.read_persisted_detail", "PreparedDeliveryReadiness.__init__",
                       "PreparedDeliveryReadiness._fit")
    },
    **{
        f"test_baseline:community:tests/test_delivery_readiness_surfaces.py#{symbol}": DELIVERY_READINESS_REST_ACTIONS
        for symbol in ("test_S01_S02_S04_S11_composed_surfaces_share_metrics_details_and_significant_nulls",
                       "test_S06_S07_S09_pages_and_detail_keep_metrics_and_refuse_changed_snapshot")
    },
    "test_baseline:community:tests/test_delivery_progress_read.py#test_rest_mcp_read_parity_and_no_cache": (
        "M02/R08/K17", "Follow the REST history links and compare the resume facts with the retained native transport.",
    ),
    "test_baseline:community:tests/test_delivery_resume_limits.py#test_multibyte_manifest_is_capped_without_skipping_progress_cursor": (
        "M02/R08/K15/K17", "Check the original multibyte response cap and cursor after transport projection.",
    ),
    "test_baseline:community:tests/test_delivery_resume_related_tests.py#test_related_signed_tests_respect_split_contributions_and_inherited_rule": (
        "M02/R08/K17", "Preserve the linked Test Card identity in the public REST ledger action.",
    ),
    **{
        f"api_routes:community:{operation}": ("M02/R08/K17", DELIVERY_READINESS_RETRY_GUIDANCE)
        for operation in (
            DELIVERY_REST_ROUTES["get_delivery_readiness_summary"],
            DELIVERY_REST_ROUTES["get_persisted_delivery_readiness"],
            DELIVERY_REST_ROUTES["requeue_persisted_delivery_readiness"],
            f"GET:{DELIVERY_SPEC_PATH}/delivery-summary",
            f"POST:{DELIVERY_SPEC_PATH}/delivery-readiness-projection/requeue",
        )
    },
    **{
        f"gate_candidates:community:src/okto_pulse/community/api/code_traceability.py#{handler}": (
            "M02/R08/K17", DELIVERY_READINESS_RETRY_GUIDANCE,
        )
        for handler in ("get_delivery_readiness_summary", "get_persisted_delivery_readiness",
                        "requeue_persisted_delivery_readiness")
    },
    f"api_routes:community:{DELIVERY_REST_ROUTES['record_delivery_evidence']}": (
        EVIDENCE_ERROR_REST_DELTA[0], f"{EVIDENCE_ERROR_REST_DELTA[1]} {DELIVERY_CLOSEOUT_REST_GUIDANCE}",
    ),
    "test_baseline:community:tests/test_delivery_readiness_error_routes.py#test_existing_move_routes_and_tools_publish_compact_delivery_error": (
        "M02/R08/K17", "Verify REST closeout readiness reads and the original native error envelope.",
    ),
    "test_baseline:community:tests/test_delivery_report.py#test_canonical_transports_compose_and_preserve_report_gate": (
        "M02/R08/K17", "Verify the REST Card recovery action and atomic rollback after a rejected report.",
    ),
    "ui_components:community:frontend/src/App.tsx#App::154": FILE_DELTAS["community", "frontend/src/App.tsx"],
    "ui_components:community:frontend/src/types/index.ts#BoardSettings:BoardSettings:3252": (
        "M08/K06/A1-07/A16", "Type both retained Bug regression settings so the Board and template forms can edit them.",
    ),
    "files:community:frontend/src/types/index.ts": (
        f"{SPEC_VALIDATION_DELTA[0]}/K06/A1-07/A16",
        f"{SPEC_VALIDATION_DELTA[1]} Type both native Bug regression settings for the shared Board form.",
    ),
    "test_baseline:community:tests/test_release_artifact_gate.py#test_fresh_wheels_install_and_serve_from_isolated_venv": ("M01/M02/R07/R08", "Qualify one Lite wheel with native manifests, installed provenance, the retained runtime matrix and the exact public catalog. Keep the historical paired release contract."),
    "test_baseline:core:tests/test_kg_global_discovery.py#TestGlobalSchema.test_corrupt_global_discovery_wal_is_preserved_and_blocks_rebootstrap": ("M01/M11/A39/A68", "Exercise the relocated Grafx router and verify that both orphan and paired legacy WAL bytes block reprovisioning without changes."),
    "test_baseline:core:tests/test_rkg04_connectivity_dlq_reprocess.py#test_ts2_connectivity_dlq_drains_to_graph": ("M01/M11/A39/A68", "Supply identified Spec children, the native decision reader and an empty architecture population to the retained DLQ replay."),
    "test_baseline:core:tests/test_rkg07_replay_regression.py#test_ts3_dlq_reprocess_drains_to_graph_and_preserves_cognition": ("M01/M11/A39/A68", "Supply the native decision reader and the fixture's empty architecture population to the retained graph and cognition replay."),
    "test_baseline:core:tests/test_presets.py#test_reporter_preset_exists": ("M01", "Check the Reporter preset against the English Observer description already present in the pinned Core source."),
    "test_baseline:community:tests/test_global_discovery_recovery_installed_e2e.py#test_installed_hard_kill_at_building_is_adopted_charged_and_completes": ("M01/M11/A39/A68", "Warm the installed stale-token probe before the adoption lease is acquired. Preserve the native calls, durable snapshot comparisons and single-takeover assertions."),
    "test_baseline:core:tests/test_mcp_permission_registry.py#test_conditional_and_dynamic_tools_match_reviewed_semantic_contract": ("M03/M04/M08/R01/A1-06", "Require the exact approved Ideation evaluation, Refinement completion and Spec validation, start and reopen permission leaves."),
    "test_baseline:community:tests/test_digest_reconciliation_acceptance.py#R8ReproducibilityAcceptance.test_complete_results_and_bounded_operational_logs": ("M01", "Run the pinned bounded operational-log stage from the single Lite checkout."),
    "test_baseline:core:tests/test_mcp_mutation_granular_permissions.py#test_submit_spec_validation_precheck_accepts_canonical_permission": ("M01/A03/A68", "Supply the pinned planning manifest and idempotency key for the existing permission precheck."),
    "test_baseline:core:tests/test_skb_b14_policy_governance_mcp.py#test_policy_resource_contract_and_pointer_cardinality": ("M01", "Read internal resources from the loaded Core package and verify the pinned termination and tombstone wording."),
    "test_baseline:core:tests/test_sdlc_sprint_authority_v2.py#test_reviewer_separation_modes_are_explicit": ("M08/R02", "Verify same-reviewer access, warning compatibility and retained authorship evidence per Board setting."),
    "test_baseline:community:tests/test_release_artifact_gate.py#test_installed_recovery_e2e_inventory_matches_live_release_catalog": ("M01/M02/R08", "Run the shared installed-recovery inventory assertions against the live public Lite host before its opt-in release replay."),
    "test_baseline:core:tests/test_f05_service_ownership.py#test_f05_core_relational_service_gate_reaches_zero": ("M01", "Run the pinned F05 AST inventory and boundary checks against the loaded Core package."),
    "test_baseline:core:tests/test_f05_service_ownership.py#test_f05_classifies_every_function_in_mixed_files_before_migration": ("M01", "Run the pinned F05 AST inventory and boundary checks against the loaded Core package."),
    "test_baseline:core:tests/test_skm_read_snapshot_closure.py#test_get_spec_starts_snapshot_before_every_composite_projection_read": ("M01", "Verify the Spec snapshot starts before dependencies and the missing-link projection."),
    "test_baseline:core:tests/test_spec_lineage_graph_reconciliation.py#test_real_worker_lifecycle_explicit_clear_removes_only_spec_parent": ("M01/M11", "Provide the empty architecture source for the real KG lineage worker replay."),
    "test_baseline:core:tests/test_spec_takedown_ts17_ts27.py#test_ts24_post_recheck_stale_publication_is_observable_then_converges": ("M01/M11", "Supply an empty Spec architecture projection within the pinned takedown race fixture."),
    "test_baseline:core:tests/test_ts_1aebc702_b8_resource_lineage_boundary_evidence.py#test_ts_1aebc702_b8_reuses_resource_lineage_v2_and_keeps_core_pure": ("M01", "Verify the canonical revision stamp and package boundary against the loaded Core source."),
    **dict.fromkeys((
        "files:core:tests/test_open_qa_count_badges.py",
        "test_baseline:core:tests/test_open_qa_count_badges.py#test_inherited_answered_qa_does_not_inflate_open_qa_count",
    ), (
        "M01/K05/K15", "Check that the pinned propagation preserves the open question and both answered rows with their answer timestamps.",
    )),
    **{
        "test_baseline:core:tests/test_r05e_imp2_build_reinstall_smoke.py#"
        f"TestArtifactDistributionContract.{name}": ("M01/R07", reason)
        for name, reason in OFFLINE_ARTIFACT_CASE_DELTAS.items()
    },
    "test_baseline:community:tests/acceptance_v043.py#DeliveryAcceptance.test_delivery_contract_authority_cursor_and_legacy_copy_upgrade": (
        "M01/R07",
        "Run the single-distribution dependency check within the pinned delivery authority and storage scenario.",
    ),
    "domain:community:src/okto_pulse/community/adapters/sqlalchemy_models.py#KGCurationProposal": (
        "M11", "Document Board-scoped Lite proposals on the retained table with its existing historical records and schema.",
    ),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/kg/cognitive_readiness.py#CognitiveReadinessService",
        "gate_candidates:core:src/okto_pulse/core/kg/cognitive_readiness.py#CognitiveReadinessService.evaluate_artifact",
    ), (
        "M02/M11/K15", "Return a typed unavailable result when a readiness provider fails before composing the existing verdict.",
    )),
    "domain:core:src/okto_pulse/core/kg/interfaces/graph_query_execution.py#GraphQueryExecution": (
        "M02/M11/K15", "Support reads of existing graph storage without initialization and retain the authorized Board and query deadline.",
    ),
    "domain:core:src/okto_pulse/core/kg/kg_service.py#KGService": (
        "M02/M11/K15", "Separate cached results by the request filters, confidence and result limits while preserving native projections.",
    ),
    "domain:core:src/okto_pulse/core/kg/rebuild_audit.py#CognitiveUnsafePayloadSurface": (
        "M02/M11/R08", "Record the REST update surface in the retained unsafe-payload diagnostic.",
    ),
    "domain:core:src/okto_pulse/core/mcp/server.py#okto_pulse_list_cards_by_status": (
        "M02/R08/K11", "Reuse the native Card page projection for the retained status list, including its filters, totals and archived flag.",
    ),
    "domain:core:src/okto_pulse/core/models/knowledge_propagation.py#DeriveSpecKnowledgeRequest": (
        "M02/K09/K12/A1-08/A1-09", "Expose native optional Mockup and Architecture selection alongside the preserved Knowledge envelope.",
    ),
    "domain:core:src/okto_pulse/core/models/lineage_query.py#LineagePathStep": (
        "M07/K04/A1-11", "Include corrects through the shared relation type while retaining all pinned lineage relation values.",
    ),
    "domain:core:src/okto_pulse/core/models/research_decision_ledger.py#ResearchDecisionWriteRequest": (
        "M02/K15/A1-04", "Accept an optional expected Refinement revision for optimistic Decision writes with the retained head fence.",
    ),
    **dict.fromkeys((
        "gate_candidates:community:src/okto_pulse/community/api/code_traceability.py#get_code_investigation_receipt",
        "gate_candidates:community:src/okto_pulse/community/api/code_traceability.py#list_code_investigation_receipts",
        "gate_candidates:community:src/okto_pulse/community/api/code_traceability.py#submit_code_investigation_receipt",
    ), (
        "M02/M14/R08/A1-01/A1-02", "Route optional investigation receipt reads and submissions through authenticated, Board-scoped REST dependencies.",
    )),
    "gate_candidates:community:src/okto_pulse/community/api/cognitive_action_center.py#list_cognitive_readiness_items": (
        "M02/M11/R08", "Resolve an empty generation selector as the native implicit generation while preserving explicit filters and Board scope.",
    ),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/ports/application_services.py#ApplicationServiceCatalog",
        "gate_candidates:core:src/okto_pulse/core/application/service_catalog.py#CoreApplicationServiceCatalog.propagate_effective_resources_to_spec",
        "gate_candidates:core:src/okto_pulse/core/ports/application_services.py#ApplicationServiceCatalog.propagate_effective_resources_to_spec",
        "gate_candidates:core:src/okto_pulse/core/services/effective_resource_propagation.py#propagate_effective_resources_to_spec",
    ), (
        "M02/M11/K09/A1-08", "Snapshot direct or inherited effective Knowledge through the native assignment store during Lite Spec creation.",
    )),
    "gate_candidates:core:src/okto_pulse/core/mcp/server.py#okto_pulse_submit_task_validation": (
        "M03/M04/R02", "Document advisory reviewer attribution and the preserved validation thresholds on the internal submission operation.",
    ),
    "gate_candidates:core:src/okto_pulse/core/services/architecture.py#ArchitectureDesignRepository._diagrams_for_validation": (
        "A1-10", "Keep the structured topology loader for legacy diagrams and use the separate Mermaid text contract.",
    ),
    "domain:core:src/okto_pulse/core/services/architecture.py#ArchitecturePropagationEligibilityPolicy": (
        "A1-10", "Run the existing critique outside the event loop during propagation revalidation.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/operational_rest.py#EvaluateBugCognitiveClosureByBugIdCommand": (
        KG_BUG_COGNITIVE_DELTA[0], KG_BUG_COGNITIVE_DELTA[1],
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/policy_governance.py#PreviewGuidelineImpactCommand": (
        "A1-13", "Accept omitted threshold overrides for the preview that inherits the active revision's legacy thresholds.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/policy_governance.py#AdoptGuidelineRevisionCommand": (
        "A1-13", "Allow adoption to request preservation of the active legacy thresholds, with the original default for existing callers.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/spec_dependencies.py#RemoveSpecDependencyCommand": (
        "M02/K15/K17", "Accept the edge's target Spec for Lite callers while keeping the original dependency identity accepted.",
    ),
    "domain:core:src/okto_pulse/core/services/board_governance.py#BoardGovernanceSettings": (
        "M01/M03/R02", "Share the previously declared settings record with the application layer, retain the service import and resolve repeat Q&A authorship.",
    ),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/application/boundary/lifecycle_fallback_gate.py#LifecycleFallbackGate",
        "domain:core:src/okto_pulse/core/application/boundary/lifecycle_fallback_gate.py#LifecycleFallbackGate.run",
        "gate_candidates:core:src/okto_pulse/core/application/boundary/lifecycle_fallback_gate.py#LifecycleFallbackGate.run",
    ), (
        "M01", "Resolve the installed or relocated Core package and preserve the original lifecycle fallback scan paths and findings.",
    )),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/adapter_readiness_inventory.py#run_deferred_reconciliation_gate": (
        "M01", "Find deferred adapter markers beneath either package layout and retain their registered inventory paths.",
    ),
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/application/boundary/composition_gate.py#CompositionBoundaryGate._scan",
        "gate_candidates:core:src/okto_pulse/core/application/boundary/composition_gate.py#CompositionBoundaryGate.run",
    ), (
        "M01", "Scan composition in the installed or relocated package while preserving the owned-provider catalogue and finding keys.",
    )),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/gates.py#ImportBoundaryGate._is_forbidden_core_edition_import": (
        "M01/R07", "Use the shared dependency ownership prefixes for both adapter namespaces.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/gates.py#ImportBoundaryGate.run": (
        "M01/R07", "Resolve the Core package from a checkout, source directory or package path and block an empty or unreadable scan.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/gates.py#PackageManifestGate._unexpected_runtime_files": (
        "M01/R07", "Accept Core and Lite adapter packages within the unified wheel and retain rejection of unexpected Python files.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/gates.py#PackageManifestGate.run": (
        "M01/R07", "Expand declared resource directories and verify the unified wheel manifest and relocated edition-tool count.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/global_discovery_consumer_gate.py#GlobalDiscoveryConsumerGate.run": (
        "M01", "Resolve Global Discovery consumers from either Core layout and retain the existing audited path labels.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/mcp_runtime_ownership_gate.py#run_mcp_runtime_ownership_gate": (
        "M01/R07", "Verify the unified distribution's runtime ownership with the Lite ledger and preserve the explicit paired-edition checks.",
    ),
    "test_baseline:core:tests/test_af41_mcp_runner_ownership.py#test_af41_core_dist_wheel_metadata_does_not_require_server_runtime": (
        "M01/R07", "Audit the installed Lite wheel against the unified ownership ledger in CI. Retain the Core-only wheel assertion for the separate upstream distribution.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/persistence_edition_gate.py#PersistenceEditionNeutralityGate.run": (
        "M01", "Resolve the Core contracts after relocation and reject a missing persistence scan.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/scheduler_control_symbol_gate.py#SchedulerControlSymbolGate.run": (
        "M01", "Preserve stable path labels in the relocated scheduler control scan.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/singleton_gate.py#AntiSingletonGate.run": (
        "M01/R07", "Recognize both package layouts and stop on an empty, incomplete or unreadable singleton scan.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/source_read_consumer_gate.py#SourceReadConsumerGate.run": (
        "M01", "Resolve the Core source-reader consumers in either layout and preserve their finding keys.",
    ),
    "gate_candidates:community:src/okto_pulse/community/adapters/relational_application.py#CommunityAgentAuthenticationGateway.authenticate_agent_by_api_key": (
        "M14/R04", "Allow Lite to verify an active credential without loading legacy role facts. Preserve the default permission-bearing session.",
    ),
    "gate_candidates:community:src/okto_pulse/community/adapters/relational_application.py#CommunityPermissionPresetGateway.get_effective_permissions": (
        "M14/R04", "Resolve the local operator's explicit permission policy and retain the legacy agent and Board permission path.",
    ),
    **dict.fromkeys((
        "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_delivery_readiness.py#CommunityDeliveryReadinessReader._access",
        "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_delivery_readiness.py#CommunityDeliveryReadinessReader._access_persisted",
        "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_delivery_readiness.py#_resolve_readiness_policy",
    ), (
        "M14/R04/K15", "Resolve local operator readiness permissions independently of agent presets and keep Board membership checks on both read paths.",
    )),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/services/delivery_readiness_lifecycle.py#DeliveryReadinessLifecycleService",
        "domain:core:src/okto_pulse/core/services/delivery_readiness_lifecycle.py#DeliveryReadinessLifecycleService.evaluate",
        "gate_candidates:core:src/okto_pulse/core/services/delivery_readiness_lifecycle.py#DeliveryReadinessLifecycleService.evaluate",
    ), (
        "M05/M08", "Add the current-scope completion check to the native readiness preview once the existing lifecycle checks pass.",
    )),
    **dict.fromkeys((
        "test_baseline:core:tests/test_spec_planning_readiness.py#test_prevalidation_status_never_becomes_validated_from_green_components",
        "test_baseline:core:tests/test_spec_planning_readiness.py#test_ready_to_conclude_does_not_grant_action_permission",
    ), (
        "M03/M08/R01",
        "Check readiness and separate submission authorization from Review and Approved while preserving the prevalidation invariant.",
    )),
    "files:core:tests/test_spec_planning_readiness.py": (
        "M03/M08/R01/K06/A16/A1-06",
        "Check readiness, effective decomposition exceptions, coverage policy explanations and retained Code Evidence integrity. "
        "Verify that clearing the Board-wide Task-link override restores the native blocker.",
    ),
    "test_baseline:core:tests/test_spec_planning_readiness.py#test_code_evidence_summary_preserves_native_integrity_even_with_skip": (
        "K06/A16/A1-06", "Verify the projected policy reason only after the native Code Evidence projection passes integrity checks.",
    ),
    "test_baseline:core:tests/test_spec_planning_readiness.py#test_exception_count_counts_shared_skip_once_and_not_board_configuration": (
        "K06/A16/A1-06", "Check that a Board-wide bypass masks the matching Spec exception until the policy is restored.",
    ),
    "test_baseline:core:tests/test_e2e_contract_friction_repairs.py#test_active_api_contract_still_requires_a_task_and_names_public_tool": (
        "M02/R08/A1-06", "Keep the API contract coverage blocker and confirm that it names the Lite Task link operation.",
    ),
    "gate_candidates:core:src/okto_pulse/core/services/spec_planning_readiness.py#read_spec_planning_readiness": (
        "M08/K06/A16/A1-06", SPEC_PLANNING_READINESS_DELTA[1],
    ),
    "domain:core:src/okto_pulse/core/domain/spec_dependency.py#transition_starts_spec_execution": (
        "M03/M08/K05", "Treat direct Review starts and Done reopens as execution starts for the native dependency fence.",
    ),
    "domain:core:src/okto_pulse/core/models/schemas.py#SpecValidationConclusionResponse": (
        "M03/M08/R01", "Return Review for an unpromoted validation result while preserving the Approved and Validated status values.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/use_cases/submit_spec_validation.py#SubmitSpecValidationUseCase.execute": (
        "M02/K15", "Let the Lite transition writer commit validation and its replay outcome together. Preserve the default native commit and share the current receipt read requirements.",
    ),
    "gate_candidates:core:src/okto_pulse/core/domain/spec_planning_readiness.py#build_spec_validation_summary": (
        "M03/M08/R01", "Project Review as eligible for conclusion after the native prerequisites pass. Keep conclusion authorization explicit.",
    ),
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/services/gate_contracts.py#spec_gate_readiness",
        "gate_candidates:core:src/okto_pulse/core/services/gate_contracts.py#spec_validation_gate_error",
    ), (
        "M03/M08/R01", "Apply configured validation and Checklist readiness in Review and preserve the typed gate diagnosis for the requested transition.",
    )),
    "gate_candidates:core:src/okto_pulse/core/services/main.py#SpecService.submit_spec_validation": (
        "M03/M08/R01", "Admit native Spec Validation directly from Review with the existing revision checks and deterministic gates.",
    ),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/domain/quality_assessment_lifecycle.py#AssessmentLifecycleTransition",
        "domain:core:src/okto_pulse/core/domain/quality_assessment_lifecycle.py#AssessmentLifecycleTransition.__post_init__",
        "domain:community:src/okto_pulse/community/adapters/sqlalchemy_quality_assessment_lifecycle.py#CommunitySqlAlchemyQualityAssessmentLifecycle",
        "domain:community:src/okto_pulse/community/adapters/sqlalchemy_quality_assessment_lifecycle.py#CommunitySqlAlchemyQualityAssessmentLifecycle.apply_lifecycle_plan",
    ), (
        "M03/M08/R01/A1-06", "Freeze Guidelines scope at Refinement and Spec Review admission. Freeze native lint and Checklist at Spec Review with the same edition and version fences.",
    )),
    "domain:core:src/okto_pulse/core/application/use_cases/policy_governance.py#require_policy_assessment_lifecycle": (
        "M03/M08/R01/A1-06", "Admit version- and edition-fenced semantic guideline assessments on the authorized Refinement and Spec Review paths.",
    ),
    "domain:core:src/okto_pulse/core/domain/permissions.py#_VALIDATOR_TRANSITION_GRANTS@902": (
        "M03/M08/R01/R04", "Add Review to Validated to the retained Validator profile for the new native validation entry state.",
    ),
    "domain:core:src/okto_pulse/core/models/schemas.py#BoardSettings": (
        "M03/M04/M14/R02", "Default to same-author answers and advisory reviewer separation. Preserve the settings fields and the legacy stored values.",
    ),
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/services/reviewer_separation.py#evaluate_decision_reviewer_separation",
        "gate_candidates:core:src/okto_pulse/core/services/reviewer_separation.py#evaluate_reviewer_separation",
        "gate_candidates:core:src/okto_pulse/core/services/reviewer_separation.py#resolve_reviewer_separation_mode",
    ), (
        "M03/M04/R02", "Interpret legacy enforcement as advisory and retain conflict attribution, policy source and the off mode.",
    )),
    "domain:core:src/okto_pulse/core/models/schemas.py#CardMove": (
        "M05/M08/R05", "Document optional execution-report fields while preserving their types and native completion policies.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/allowed_transitions.py#ListAllowedTransitionsUseCase": (
        "M03/M05/M07/M08/R05/R06", "Preview native admission for direct Spec starts and apply current-scope completion and Bug regression evidence.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/allowed_transitions.py#ListAllowedTransitionsUseCase._bug_regression_blocked_reason": (
        "M07/M08/R06", "Preview severity-scoped Bug regression from current scenario results and retain the linked Test Card and amendment paths.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/allowed_transitions.py#ListAllowedTransitionsUseCase._card_blocked_reason": (
        "M05/M07/M08/R05/R06", "Preview Lite scope completion with the saved Board policy and preserve dependency, regression and Resource gates.",
    ),
    "domain:core:src/okto_pulse/core/services/code_traceability_gate.py#phases_for_transition": (
        "M03/M08/A1-07", "Run the original evidence phases on direct Refinement completion and Spec start. Preserve both Card phases.",
    ),
    "domain:core:src/okto_pulse/core/domain/validation_cycle.py#RequirementLintPreflight": (
        "M03/M08/R01/A1-06", "Admit Requirement Lint preflight in Review while preserving the ruleset, edition and digest constraints.",
    ),
    **dict.fromkeys((
        "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py#CommunitySqlAlchemyValidationCycleReader._get_validation_cycles_in_session",
        "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py#CommunitySqlAlchemyValidationCycleReader._spec_cycle",
    ), (
        "M02/M03/M08/R01", "Read validation progress and remaining actions from Review using the same persisted checks and fences as Approved.",
    )),
    "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py#CommunitySqlAlchemyValidationCycleReader._spec_checks": (
        "M01/M02", "Reuse the same persisted check projection in the authorized REST and Lite context reads.",
    ),
    "gate_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py#_ValidationCycleAccess.has": (
        "M02/M14", "Honor the caller's native permission predicate when projecting planning and validation fields.",
    ),
    "domain:community:src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py#_ValidationCycleAccess": (
        "M02/M14", "Honor the caller's native permission predicate when projecting planning and validation fields.",
    ),
    "domain:core:src/okto_pulse/core/services/story_permissions.py#status_value": (
        "M01",
        "Move the status serializer to Core domain and retain the original service import.",
    ),
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_build_cognitive_readiness_service",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_content_section_metadata",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_recent_validations",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_record_value",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_reviewer_executed_card",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_select_application_record",
    ), (
        "M01", "Move the unchanged context helper to the native Core context module.",
    )),
    "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_select_dependencies": (
        "M01/M02/K15",
        "Move the lean dependency projection to native Core context and scope the referenced cards to the selected Board.",
    ),
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py#GraphRuntimeSurfaceGate.run",
        "gate_candidates:core:src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py#GraphRuntimeSurfaceGate._scan_file",
        "gate_candidates:core:src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py#GraphRuntimeSurfaceGate._scan_targets",
    ), (
        "M01/R07", "Scan the relocated Core package with the pinned rule set, paths and exclusions. Reject an empty production source scan.",
    )),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py#GraphRuntimeSurfaceGate._source_root": (
        "M01/R07", "Resolve the installed Core package through _core_root for both layouts.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/graph_runtime_surface_gate.py#GraphRuntimeSurfaceGate._rel": (
        "M01/R07", "Build the original graph audit path labels from the package root in _scan_targets.",
    ),
    "api_routes:community:POST:/api/v1/cards/{card_id}/move": (
        "M08/A1-07/M02/R08/K17",
        "Return the native Code Traceability conflict envelope with the gate reason and remediation. "
        + DELIVERY_CLOSEOUT_REST_GUIDANCE,
    ),
    "architecture:core:src/okto_pulse/core/application/boundary/persistence_edition_gate.py": (
        "M01",
        "Resolve both Core layouts and block persistence conformance when no contracts can be scanned.",
    ),
    "files:core:src/okto_pulse/core/application/boundary/persistence_edition_gate.py": (
        "M01",
        "Resolve both Core layouts and block persistence conformance when no contracts can be scanned.",
    ),
    "files:core:tests/test_add_test_scenario_structured.py": (
        "M01",
        "Use the canonical Core permission in the retained structured scenario test fixture.",
    ),
    "files:core:tests/test_e2e_contract_friction_repairs.py": (
        "M01/R08",
        "Exercise the tagged Decision verification rule with complete legacy records in the transplanted test.",
    ),
    "files:core:tests/test_e2e_regression_hardening.py": (
        "M01/M03",
        "Use the current Bug execution state when testing the retained regression guard.",
    ),
    "files:core:tests/test_effective_knowledge_write_projection_order.py": (
        "M01/M03",
        "Use the current Card start edge and its authorization seam while preserving commit and read ordering.",
    ),
    "files:core:tests/test_f10_worker_processor_boundary.py": (
        "M01/R07",
        "Inspect the transplanted processors and verify their data file is included by the single wheel manifest.",
    ),
    "files:core:tests/test_f12_thin_inbound_boundaries.py": (
        "M01",
        "Scan the transplanted inbound modules and require at least one real file in the clean-scan oracle.",
    ),
    "files:core:tests/test_f15_persistence_edition_gate.py": (
        "M01",
        "Exercise the persistence gate against the real monorepo, both installed layouts and a missing source tree.",
    ),
    "files:core:tests/test_f16_saas_closure_report.py": (
        "M01/R07",
        "Use the single Core project root for the retained zero-budget graph violation oracle.",
    ),
    "files:core:tests/test_f3_done_spec_admission.py": (
        "M03/R02",
        "Verify Done Spec restrictions on current execution edges and retain independent and same-author collaboration.",
    ),
    "files:core:tests/test_f3_native_execution_admission.py": (
        "M03",
        "Exercise the native Card start without a Sprint on the direct execution edge under a supported Board policy.",
    ),
    "files:core:tests/test_fcc02a_rebuild_ledger_and_ports.py": (
        "M01",
        "Inspect the relocated pure Core rebuild ports and the edition-owned raw SQLite adapters.",
    ),
    "files:core:tests/test_governed_queue_worker_card4.py": (
        "M01",
        "Check the tagged Sprint distinction in exact membership and include architecture projection in the fence fixture.",
    ),
    "files:core:tests/test_inbound_adapters_09.py": (
        "M01",
        "Supply current native validation identity and planning inputs to exercise the preserved missing-Spec envelope.",
    ),
    "files:core:tests/test_kg_decisions.py": (
        "M01/K17",
        "Assert the tagged cold-rebuild output for authored Decision history and the absence of narrative Decision sources.",
    ),
    "files:core:tests/test_kg_dedup_nc8.py": (
        "M01/K17",
        "Exercise durable Decision history through the real SQLite ledger and pass the deterministic worker's declared Spec links to the graph commit.",
    ),
    "files:core:tests/test_kg_derived_draft_bootstrap.py": (
        "M01/K17",
        "Use the edition's structured Spec store and stable criteria IDs in the retained queue integration.",
    ),
    "files:core:tests/test_kg_global_discovery_recovery.py": (
        "M01/K17",
        "Read the retained Global Discovery guide from the packaged Core resources.",
    ),
    "files:core:tests/test_kg_memory_pressure_proxy.py": (
        "M01/K17",
        "Record three distinct footprint samples before the failure on a deterministic clock.",
    ),
    "files:core:tests/test_kg_r1_imp1.py": (
        "M01/K17",
        "Align graph fixtures with the tagged inbound inventory and distinguish repairable source duplicates from ambiguous primary keys.",
    ),
    "files:core:tests/test_kg_r2_imp3.py": (
        "M01/K17",
        "Give the real worker structured Spec children and the edition adapter, and verify queue acknowledgement and canonical debt replay.",
    ),
    "files:core:tests/test_kg_rest_api.py": (
        "M01/M02/R08/K17",
        "Check the exact tagged Knowledge Graph routes and the six approved REST destinations.",
    ),
    "test_baseline:core:tests/test_kg_rest_api.py#TestEndpointRegistration.test_endpoint_count": (
        "M02/R08/K17",
        "Check all tagged registrations and the six mapped REST additions by method path and handler.",
    ),
    "files:core:tests/test_kg_transaction.py": (
        "M01/M09/K17",
        "Check the retained bootstrap and all five pre-flight sections in their relocated resource files.",
    ),
    "files:core:tests/test_learning_closeout_characterization.py": (
        "M01/K17",
        "Use the supported Board policy to isolate cognitive closeout and verify the canonical proof scope.",
    ),
    "files:core:tests/test_link_task_dispatcher.py": (
        "M01/K17",
        "Use the tagged structured link permissions when exercising the relocated MCP dispatcher.",
    ),
    "files:core:tests/test_mcp_traceability_report.py": (
        "M01/K17",
        "Read Card and Spec Architecture with the tagged permissions after moving the context projection.",
    ),
    "files:core:tests/test_missing_link_context.py": (
        "M01/K17",
        "Compare REST and MCP Missing Link observations under the same scoped reader and the real context projection.",
    ),
    "files:core:src/okto_pulse/core/application/boundary/mcp_credential_usage_gate.py": (
        "M01/K17",
        "Scan either Core package layout with the original allowlist and reject a source tree without Python files.",
    ),
    "files:core:src/okto_pulse/core/application/boundary/repository_checkout.py": (
        "M01/R07",
        "Resolve installed and paired Core layouts without treating a checkout named core as the package.",
    ),
    "architecture:core:src/okto_pulse/core/application/boundary/repository_checkout.py": (
        "M01/R07",
        "Resolve installed and paired Core layouts without treating a checkout named core as the package.",
    ),
    **{
        f"{kind}:core:src/okto_pulse/core/application/boundary/uow_session_gate.py": (
            "M01/K17",
            "Scan the relocated application use cases and block a missing or empty source directory.",
        )
        for kind in ("files", "architecture")
    },
    "gate_candidates:core:src/okto_pulse/core/application/boundary/uow_session_gate.py#UowSessionBoundaryGate.run": (
        "M01/K17",
        "Require a nonempty scan of the existing typed UnitOfWork boundary.",
    ),
    **{
        f"{kind}:core:src/okto_pulse/core/application/use_cases/{name}.py": (
            "M01/K17",
            "Annotate the existing UnitOfWork parameters with the retained application port.",
        )
        for kind in ("files", "architecture")
        for name in (
            "bug_allocation_repair", "code_traceability", "decision_review",
            "missing_link_context", "task_requirement_decision",
        )
    },
    **{
        f"files:core:tests/{name}.py": (
            "M01/K17",
            "Serialize test ledger items with the native record shape and keep the original control, audit and readiness assertions.",
        )
        for name in (
            "test_r5_imp1_human_only_skip", "test_r5_imp3_human_skip_controls_audit",
            "test_r5_imp5_technical_blockers_and_metric",
        )
    },
    "files:community:docs/ARCHITECTURE.md": (
        "M01/R07",
        "Document all relocated adapter sources and the installed Lite host alongside the executable import audit.",
    ),
    "files:core:README.md": (
        "M01/R07",
        "Correct the mechanically measured Core service and catalog counts and identify the separate Lite transport.",
    ),
    "files:core:src/okto_pulse/core/testing/fake_saas_relational.py": (
        "M01/K17",
        "Conform the opaque SaaS test double to the existing protocol and refuse unsupported status and readiness operations.",
    ),
    "files:core:tests/test_readme_live_counters_guard.py": (
        "M01/R07/K17",
        "Measure the relocated Core sources, edition adapter map and actual Lite catalog against the current documentation.",
    ),
    "files:core:tests/test_s01_fake_saas_relational_adapter.py": (
        "M01/K17",
        "Inspect the real relocated adapter and retain the opaque port and fail-closed assertions.",
    ),
    "files:core:tests/test_s03_auth_boundary.py": (
        "M01/K17",
        "Inspect the relocated authentication source and require the child import to come from that source tree.",
    ),
    "architecture:core:src/okto_pulse/core/testing/fake_saas_relational.py": (
        "M01/K17",
        "Conform the opaque SaaS test double to the existing protocol and refuse unsupported status and readiness operations.",
    ),
    "files:core:tests/conftest.py": (
        "M01/K17",
        "Resolve the retained Core harness and reset its Resource Gate adapter before and after every case.",
    ),
    "files:core:tests/test_c11_repository_checkout_resolution.py": (
        "M01/K17",
        "Drain the spawned child result before joining its process and preserve paired-checkout path assertions.",
    ),
    "files:core:tests/test_r3_imp1_create_spec_effective.py": (
        "M01/K17",
        "Give the retained native MCP fixture the exact Spec creation and editing grants and exercise the original checker.",
    ),
    "files:core:tests/test_f02_uow_session_boundary.py": (
        "M01/K17",
        "Require a complete real scan and verify refusal of missing sources and forbidden session references.",
    ),
    "files:core:tests/test_r_p2_01_sqlite_raw_ledger.py": (
        "M01/K17",
        "Read the relocated rebuild adapter sources with the original ownership assertions.",
    ),
    "files:core:tests/test_r_p2_06b_scheduler_extraction.py": (
        "M01/K17",
        "Read the relocated settings facade with the original scheduler ownership assertions.",
    ),
    "architecture:core:src/okto_pulse/core/application/boundary/mcp_credential_usage_gate.py": (
        "M01/K17",
        "Scan either Core package layout with the original allowlist and reject a source tree without Python files.",
    ),
    "gate_candidates:core:src/okto_pulse/core/application/boundary/mcp_credential_usage_gate.py#run_mcp_credential_usage_gate": (
        "M01/K17",
        "Require actual Core sources before assessing credential usage against the retained allowlist.",
    ),
    "files:core:tests/test_r01c_imp1_ownership_contracts.py": (
        "M01/K17",
        "Resolve the relocated Core database module before the original ownership assertions.",
    ),
    "files:core:tests/test_r01c_imp2_core_orm_import_gate.py": (
        "M01/K17",
        "Resolve the Core package and exercise the original ORM gate against a relocated synthetic tree.",
    ),
    "files:core:tests/test_r01c_imp2_orm_consumer_split_inventory.py": (
        "M01/K17",
        "Match the staged ORM consumer path with the relocated inventory identity.",
    ),
    "files:core:tests/test_r08a_mcp_auth_port.py": (
        "M01/K17",
        "Verify that the credential gate rejects forbidden references in both package layouts and refuses a missing source tree.",
    ),
    "test_baseline:core:tests/test_r08a_mcp_auth_port.py#test_ts_5cdbfe80_port_imports_in_isolation": (
        "M01/K17/A03",
        "Use the relocated Core import root for the subprocess and retain the forbidden-import assertions.",
    ),
    "files:core:tests/test_r08c_facade_migration.py": (
        "M01/M14/K17",
        "Verify credential references remain inside the tagged shim and the approved public composition hooks.",
    ),
    "test_baseline:core:tests/test_r08c_facade_migration.py#test_ts_3e57f597_inventory_of_migrated_call_sites": (
        "M14/K17",
        "Require the exact Core credential shim and the approved public authentication hooks in the reference inventory.",
    ),
    "files:core:tests/test_r10b_rebuild_ingestion_port.py": (
        "M01/M12/K17",
        "Verify that both Lite startup paths configure the Community graph before seeding and materializing the Board.",
    ),
    "test_baseline:core:tests/test_r10b_rebuild_ingestion_port.py#test_community_entrypoints_share_configure_community_kg_registry": (
        "M12/K17",
        "Verify the startup order after moving initial seeding under the existing CLI and ASGI composition roots.",
    ),
    "files:core:tests/test_project_metadata.py": (
        "M01/R07/K17",
        "Check the single Lite project metadata and the retained contributor tools and persistence dependencies.",
    ),
    "test_baseline:core:tests/test_project_metadata.py#test_public_project_urls_point_to_expected_https_destinations": (
        "M01/R07",
        "Verify the Lite distribution identity and its retained Community project links.",
    ),
    "test_baseline:core:tests/test_project_metadata.py#test_dev_extra_contains_the_standard_contributor_tooling": (
        "M01/R07",
        "Verify contributor tooling and persistence dependencies for the consolidated distribution.",
    ),
    "test_baseline:core:tests/test_kg_r1_imp1.py#test_reconcile_repairs_duplicate_digest_identity_and_verifies_readback": (
        "M01/K17",
        "Verify repair and replay for distinct digest keys plus refusal before replacement for a duplicate physical primary key.",
    ),
    "test_baseline:core:tests/test_kg_decisions.py#test_ts9_process_spec_emits_formalized_decisions": (
        "M01/K17",
        "Verify that the tagged projection retains the revoked Decision with its authored reference.",
    ),
    "test_baseline:core:tests/test_kg_decisions.py#test_context_markdown_is_not_converted_into_decisions": (
        "M01/K17",
        "Verify exact authored references with mixed narrative and no nodes for narrative alone.",
    ),
    "test_baseline:core:tests/test_e2e_contract_friction_repairs.py#test_legacy_decision_gate_fallback_is_enforced_and_names_public_tool": (
        "M01/R08",
        "Require the tagged Decision verification plan on legacy data with and without historical coverage overrides.",
    ),
    "files:core:tests/test_architecture_propagation_enforcement.py": (
        "M01",
        "Use the canonical Core permission in the retained architecture copy gate test.",
    ),
    "files:core:tests/test_r05a_adapter_readiness_inventory.py": (
        "M01",
        "Resolve the relocated package paths in the retained adapter readiness tests.",
    ),
    "files:core:tests/test_r10a_board_source_reader.py": (
        "M01",
        "Run the retained source-read boundary case against the imported Core package.",
    ),
    "files:community:tests/test_spec_planning_code_evidence_parity.py": (
        "M01/M08",
        "Exercise persisted Board receipt policy across committed and worktree attestations through the native Card gate and REST/MCP transports.",
    ),
    "files:community:tests/test_spec_planning_lint_parity.py": (
        "M03/M04/M08/R01/A1-06",
        "Use the registered relational adapter in the shared REST fixture that exercises both native Spec validation paths and Card moves.",
    ),
    "files:community:tests/test_native_target_overlap_projection.py": (
        "M01/M08",
        "Verify the saved Board overlap policy across native Card-start evaluation and REST and public MCP transports.",
    ),
    "files:community:tests/test_code_traceability_kg_rebuild_e2e.py": (
        "M01/K17",
        "Seed committed and worktree traceability receipts with native capabilities, canonical profiles and content digests.",
    ),
    "test_baseline:core:tests/test_boundary_wheel_metadata_input.py#test_all_boundary_consumers_fail_closed_on_ambiguous_wheel": (
        "M01/R07",
        "Require the retained blocking diagnostic and source descriptor in the combined ownership report.",
    ),
    "api_routes:community:GET:/api/v1/boards/{board_id}/analytics/coverage/canonical": (
        "M10/K17", "Return Core's Decision verification status and proof references when available in the canonical coverage response.",
    ),
    "files:community:tests/test_decision_reviews.py": (
        "M04/M08/M10/R02/K17", "Verify attributed Decision observations, version and source fences, and the canonical REST and CSV responses.",
    ),
    "domain:core:src/okto_pulse/core/application/use_cases/allowed_transitions.py#ListAllowedTransitionsUseCase._spec_blocked_reason": (
        "M02/M08/A1-06", "Use the decomposition verdict's reason code in the transition preview.",
    ),
    "domain:core:src/okto_pulse/core/domain/spec_evaluation.py#SpecDecompositionVerdict": (
        "M02/M08/A1-06", "Publish stable codes for the existing rejection, missing approval and insufficient score conditions.",
    ),
    **dict.fromkeys((
        "api_routes:community:GET:/api/v1/architecture/{design_id}/diagrams/{diagram_id}/payload",
        "api_routes:community:PATCH:/api/v1/architecture/{design_id}",
        "api_routes:community:POST:/api/v1/architecture/validate",
        "api_routes:community:POST:/api/v1/ideations/{ideation_id}/architecture",
        "api_routes:community:POST:/api/v1/refinements/{refinement_id}/architecture",
        "api_routes:community:POST:/api/v1/specs/{spec_id}/architecture",
        "api_routes:community:PUT:/api/v1/architecture/{design_id}/diagrams/{diagram_id}/payload",
    ), ("A1-10", "Accept authored Mermaid and optionally read its source from a design version.")),
    **dict.fromkeys((
        "api_routes:community:POST:/api/v1/boards/{board_id}/guidelines/import",
        "api_routes:community:POST:/api/v1/boards/{board_id}/guidelines/{guideline_id}/adoptions",
        "api_routes:community:POST:/api/v1/boards/{board_id}/guidelines/{guideline_id}/impact-previews",
        "api_routes:community:POST:/api/v1/boards/{board_id}/guidelines/{guideline_id}/revisions",
    ), (
        "A1-13",
        "Close revision, import and impact preview requests to metric authoring. "
        "Adopt inherited thresholds and retain historical response fields.",
    )),
    "api_routes:community:POST:/api/v1/ideations/{ideation_id}/move": (
        "M08/A1-06", "Project native Resource Gate rejection as a typed conflict during Ideation transitions.",
    ),
    "api_routes:community:POST:/api/v1/refinements/{refinement_id}/move": (
        "M08/A1-06", "Project native Resource and Code Traceability gate rejections as typed conflicts during Refinement transitions.",
    ),
    "api_routes:community:POST:/api/v1/specs/{spec_id}/validation": (
        f"{SPEC_VALIDATION_DELTA[0]}/M02/R08/K17",
        f"{SPEC_VALIDATION_DELTA[1]} Return the native Rejected handoff conflict for scenario removal through the Spec collection writer.",
    ),
    "api_routes:community:POST:/api/v1/specs/{spec_id}/move": (
        f"{SPEC_VALIDATION_DELTA[0]}/M02/R08/K17",
        f"{SPEC_VALIDATION_DELTA[1]} Return the native Rejected handoff conflict for scenario removal through the Spec collection writer. "
        + DELIVERY_CLOSEOUT_REST_GUIDANCE
        + " Direct pending Code Evidence to the retained Matrix and the scoped REST link or disposition actions.",
    ),
    **dict.fromkeys(REQUIREMENT_LINT_PREFLIGHT_ROUTE_IDS, (
        REQUIREMENT_LINT_ADMISSION_AUTHORITY,
        "Resolve Requirement Lint preflight during Review or Approved with the native subject and edition.",
    )),
    SPEC_VALIDATION_CYCLE_ROUTE: (
        REQUIREMENT_LINT_ADMISSION_AUTHORITY,
        "Expose the native Spec validation cycle state and available actions in Review as well as Approved.",
    ),
    **dict.fromkeys(REQUIREMENT_LINT_WRITE_ROUTE_IDS, (
        f"{REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY}/{REQUIREMENT_LINT_ADMISSION_AUTHORITY}",
        "Accept Requirement Lint during Review or Approved while retaining the native submission fence "
        "and optional legacy evaluated rule count.",
    )),
    "api_routes:community:GET:/api/v1/kg/boards/{board_id}/contradictions": (
        "M01/M02/M11/R08/K17",
        "Accept native max_rows on the retained contradictions route and preserve the existing UI input and response.",
    ),
    "api_routes:community:GET:/api/v1/me/permissions": (
        "M14/R04", "Describe the local operator projection while retaining the REST response schema.",
    ),
    "architecture:community:src/okto_pulse/community/adapters/sqlalchemy_unit_of_work.py": (
        "M03/M10/M11", "Materialize native revisions and stage Lite Knowledge proposals in the caller transaction.",
    ),
    "architecture:core:src/okto_pulse/core/mcp/server.py": (
        "M01/M02/M08/R02/R08/K09/K17",
        "Document advisory attribution and share native copy outcomes, default-board version pages, Spec dependency audits and Card dependency reads across transports.",
    ),
    **dict.fromkeys((
        "domain:core:src/okto_pulse/core/services/main.py#SpecService.set_test_scenario_status",
    ), (
        "M02/M03/M05/M07/M08/M14/R01/R05/R06/R08/K17/A1-06/A1-09/A1-13",
        "Apply current-scope gates and admit native Spec validation in Review. Preserve atomic scenario unlink from Cards, "
        "board-scoped amendment coverage, exact discussion timestamps, board archive boundaries, mockup provenance and "
        "inherited Guidelines thresholds. Treat agent names as literal text in mention searches.",
    )),
    "architecture:core:src/okto_pulse/core/services/main.py": (
        "M02/M03/M05/M07/M08/M14/R01/R05/R06/R08/K17/A16/A1-06/A1-09/A1-13",
        "Apply current-scope gates and admit native Spec validation in Review. Preserve atomic scenario unlink from Cards, "
        "board-scoped amendment coverage, exact discussion timestamps, board archive boundaries, mockup provenance and "
        f"inherited Guidelines thresholds. Treat agent names as literal text in mention searches. {LINK_GUIDANCE_DELTA}",
    ),
    "test_baseline:core:tests/test_default_board_config_api.py#test_mcp_version_history_uses_bounded_adjacent_pages": (
        "M02/R08/K17",
        "Verify native history pagination through the REST destination while keeping the existing unpaged response.",
    ),
    "resource_candidates:community:frontend/src/components/guidelines/guidelineEditorShared.ts": (
        "A1-13", "Retain the Guideline client identity helper and remove the custom metric target picker list.",
    ),
    "resource_candidates:community:frontend/src/components/guidelines/semanticMetricEditorModel.ts": (
        "A1-13", "Remove custom metric authoring drafts and preserve system Confidence and historical metric code validation.",
    ),
    "resource_candidates:community:src/okto_pulse/community/adapters/sqlalchemy_knowledge_propagation.py": FILE_DELTAS[
        "community", "src/okto_pulse/community/adapters/sqlalchemy_knowledge_propagation.py"
    ],
    "resource_candidates:community:tests/test_knowledge_propagation_adapter.py": FILE_DELTAS[
        "community", "tests/test_knowledge_propagation_adapter.py"
    ],
    **{
        f"resource_candidates:{edition}:{path}": FILE_DELTAS[edition, path]
        for edition, path in (
            ("community", "src/okto_pulse/community/adapters/sqlalchemy_guideline_policy.py"),
            ("core", "src/okto_pulse/core/application/use_cases/guidelines_crud.py"),
            ("core", "src/okto_pulse/core/application/use_cases/knowledge_propagation.py"),
            ("core", "src/okto_pulse/core/application/use_cases/mcp_mockups_copy_lists.py"),
            ("core", "src/okto_pulse/core/application/use_cases/mcp_resource_stories.py"),
            ("core", "src/okto_pulse/core/domain/guideline_semantic_assessment.py"),
            ("core", "src/okto_pulse/core/services/effective_resource_propagation.py"),
        )
    },
    (
        "test_baseline:community:tests/test_knowledge_propagation_adapter.py"
        "#test_snapshot_refresh_and_global_drop_round_trip_temporal_history"
    ): FILE_DELTAS["community", "tests/test_knowledge_propagation_adapter.py"],
}


PACKAGE_RELOCATION_JUSTIFICATION = "Relocate the package and resolve names. Preserve the behavior, data and public contracts."


def apply_source_delta(entry: dict) -> None:
    if entry["disposition"] != "KEEP":
        return
    if entry["id"] == "domain:community:src/okto_pulse/community/api/policy_governance.py#GuidelineMetricRequest":
        entry.update(
            disposition="REMOVE", authority="A1-13",
            justification="Remove the DTO for authoring new custom metrics and retain persisted metric response types.",
        )
        return
    if delta := (
        REVIEWED_SURFACE_DELTAS.get(entry["id"])
        or GUIDELINE_COMPAT_REST_DELTAS.get(entry["id"])
        or EXECUTION_COMPAT_REST_DELTAS.get(entry["id"])
        or PLANNING_COMPAT_REST_DELTAS.get(entry["id"])
        or PROJECT_STRUCTURE_COLLECTION_REST_DELTAS.get(entry["id"])
        or AMBIGUITY_ASSESSMENT_REST_DELTAS.get(entry["id"])
        or KG_QUERY_COMPAT_REST_DELTAS.get(entry["id"])
    ):
        entry.update(disposition="MODIFY", authority=delta[0], justification=delta[1])
        return
    if entry["id"] == SCENARIO_EXECUTION_ROUTE_ID:
        entry.update(disposition="MODIFY", authority=SCENARIO_REPLAY_DELTA[0], justification=SCENARIO_REPLAY_DELTA[1])
        return
    if entry["id"] == f"api_routes:community:{KG_BUG_COGNITIVE_REST}":
        entry.update(disposition="MODIFY", authority=KG_BUG_COGNITIVE_DELTA[0], justification=KG_BUG_COGNITIVE_DELTA[1])
        return
    edition, path = entry["repository"], entry["path"]
    if entry["id"].startswith("ui_components:") and path in UI_DELTA_SYMBOLS:
        if entry["symbol"] not in UI_DELTA_SYMBOLS[path]:
            return
    semantic = FILE_DELTAS.get((edition, path))
    moved = (
        path.startswith("src/okto_pulse/core/") if edition == "core"
        else path.startswith("src/okto_pulse/community/")
    )
    if semantic and (
        entry["id"].startswith(("files:", "architecture:", "ui_components:", "frontend_test_files:"))
        or (entry["id"].startswith("test_baseline:") and entry["symbol"] in TEST_DELTA_SYMBOLS.get(path, ()))
        or (path in REFINEMENT_AMBIGUITY_DOCS and entry["id"].startswith("resource_candidates:"))
        or entry["id"] in {
            "domain:core:src/okto_pulse/core/domain/quality_assessment.py#AssessmentCommitResult",
            "domain:core:src/okto_pulse/core/domain/verification_currentness.py#AuthenticatedVerificationResult",
            "gate_candidates:core:src/okto_pulse/core/application/boundary/runtime_worker_gate.py#RuntimeWorkerBoundaryGate.run",
            "gate_candidates:community:src/okto_pulse/community/adapters/credential_surface_gate.py#run_community_credential_surface_gate",
            "domain:core:src/okto_pulse/core/mcp/kg_tools.py#_VALID_LIST_STATUS_FILTERS@141",
            "domain:core:src/okto_pulse/core/services/quality_assessment.py#QualityAssessmentService._validate_authority_and_status",
            "test_baseline:community:tests/test_verification_issuance_rest_transactions.py#test_real_rest_issuance_releases_writer_before_independent_reservation",
        }
        or entry["id"] in CODE_ATTESTATION_ROUTE_IDS
        or entry["id"] in SPEC_DEPENDENCY_REST_ROUTE_IDS
        or entry["id"] in {
            "api_routes:community:GET:/api/v1/kg/{board_id}/cognitive-readiness/items",
            "api_routes:community:GET:/api/v1/default-board-config/versions",
            "api_routes:community:POST:/api/v1/cards/{card_id}/copy-architecture-from-spec/{spec_id}",
        }
    ):
        entry.update(disposition="MODIFY", authority=semantic[0], justification=semantic[1])
        if path == "src/okto_pulse/core/services/main.py" and entry["id"].startswith("files:"):
            entry["authority"] += "/A16"
            entry["justification"] += f" {LINK_GUIDANCE_DELTA}"
        if path == "src/okto_pulse/core/services/main.py" and entry["id"].startswith(("files:", "architecture:")):
            entry["justification"] += " Keep stored lifecycle settings across revisioned Flow Health writes."
        if path == "src/okto_pulse/community/api/code_traceability.py" and entry["id"].startswith(("files:", "architecture:")):
            entry["authority"] += "/R08/K17"
            entry["justification"] += (
                f" {EVIDENCE_ERROR_REST_DELTA[1]} {DELIVERY_CLOSEOUT_REST_GUIDANCE} {DELIVERY_READINESS_RETRY_GUIDANCE}"
                f" {DELIVERY_RESUME_REST_GUIDANCE}"
                f" {DELIVERY_READINESS_REST_ACTIONS[1]}"
            )
        if path == "src/okto_pulse/community/api/specs.py" and entry["id"].startswith(("files:", "architecture:")):
            entry["authority"] += "/M14/K12/K15/A46"
            entry["justification"] += (
                f" {SCENARIO_REPLAY_DELTA[1]} "
                "Bind Project structure collection operations to their native receipts and expose per-ID removal for an assigned agent. "
                "Project native duplicate scenario identities as a typed HTTP conflict."
            )
    elif moved and entry["id"].startswith(("files:", "architecture:")):
        entry.update(
            disposition="MODIFY", authority="M01",
            justification=PACKAGE_RELOCATION_JUSTIFICATION,
        )


def build_matrix(
    inventory: Path, routes: list[dict], tools: list[dict], settings: list[dict], resources: list[dict],
) -> list[dict]:
    matrix = read_csv(inventory / "SOURCE_CHANGE_MATRIX.csv")
    groups = (
        (routes, "community", lambda row: "KEEP", lambda row: "DEFAULT KEEP",
         "Preserve the HTTP operation and its original consumers."),
        (read_csv(inventory / "ui_components.csv"), "community", lambda row: "KEEP",
         lambda row: "DEFAULT KEEP", "Preserve the Community UI surface."),
        (tools, "core", lambda row: "REMOVE" if row["destination"] == "FORMAL_REMOVAL" else "MODIFY",
         lambda row: row["authority"], "Apply the approved change to MCP exposure."),
        (settings, "core", lambda row: row["disposition"], lambda row: row["authority"],
         "Preserve or adapt the board setting as documented in GATE_MATRIX.csv."),
        (resources, "community", lambda row: row["disposition"], lambda row: row["authority"],
         "Retain source documentation with the approved MCP exposure change."),
    )
    for rows, edition, disposition, authority, justification in groups:
        for row in rows:
            matrix.append({
                "id": row["id"], "repository": row.get("repository", edition),
                "path": row.get("path") or row.get("origin_path")
                or (row["schema"].split(":")[1] if row["id"].startswith("gate_contract:")
                    else "src/okto_pulse/core/models/schemas.py"),
                "symbol": row.get("symbol") or row.get("handler") or row.get("old_tool") or row["setting"],
                "disposition": disposition(row), "authority": authority(row), "justification": justification,
            })
    review_path = inventory / "r5-m01-file-review.json"
    file_reviews = {
        row["id"]: row for row in read_json(review_path)["files"]
        if row["authority"] != "M01"
    } if review_path.is_file() else {}
    reviewed = file_reviews.copy()
    for row in matrix:
        apply_source_delta(row)
        review = reviewed.pop(row["id"], None)
        if review is not None:
            if row["disposition"] != "MODIFY" or not row["id"].startswith("files:"):
                raise ValueError(f"Reviewed file no longer has a matching MODIFY entry: {row['id']}")
            row.update(authority=review["authority"], justification=review["review"])
        elif row["id"].startswith("architecture:") and row["justification"] == PACKAGE_RELOCATION_JUSTIFICATION:
            # The architecture row and file row describe the same source module.
            if review := file_reviews.get(row["id"].replace("architecture:", "files:", 1)):
                row.update(authority=review["authority"], justification=review["review"])
    if reviewed:
        raise ValueError(f"Unknown IDs in file authority review: {sorted(reviewed)}")
    for row in read_csv(inventory / "r5-addendum-crosswalk.csv"):
        matrix.append({
            "id": row["id"], "repository": row["repository"], "path": row["path"],
            "symbol": row["baseline_symbol"], "disposition": row["disposition"],
            "authority": row["id"], "justification": row["justification"],
        })
    for path, handler in (
        ("{board_id}/specs/{spec_id}/scope-progress", "get_scope_progress"),
        ("{board_id}/scope-progress", "get_board_scope_progress"),
    ):
        authority, justification = SCOPED_DELIVERY_PROGRESS_DELTA
        if handler == "get_scope_progress":
            authority += "/M09/A16"
            justification += " Publish the same effective scope completion gate as pulse_next."
        matrix.append({
            "id": f"api_routes:lite:GET:/api/v1/boards/{path}",
            "repository": "lite", "path": "src/pulse_lite/api/scope_progress.py",
            "symbol": handler, "disposition": "MODIFY",
            "authority": authority,
            "justification": justification,
        })
    for operation, (path, symbol, delta) in LITE_REST_DESTINATIONS.items():
        matrix.append({
            "id": rest_destination_id(operation),
            "repository": "lite",
            "path": path,
            "symbol": symbol,
            "disposition": "MODIFY",
            "authority": delta[0],
            "justification": delta[1],
        })
    matrix.append({
        "id": f"files:lite:{KG_COGNITIVE_PENDING_LIST_SOURCE}",
        "repository": "lite",
        "path": KG_COGNITIVE_PENDING_LIST_SOURCE,
        "symbol": "list_cognitive_pending_page",
        "disposition": "MODIFY",
        "authority": KG_COGNITIVE_PENDING_LIST_DELTA[0],
        "justification": KG_COGNITIVE_PENDING_LIST_DELTA[1],
    })
    for path, (symbol, authority, justification) in LITE_FILE_DELTAS.items():
        matrix.append({
            "id": f"files:lite:{path}", "repository": "lite", "path": path, "symbol": symbol,
            "disposition": "MODIFY", "authority": authority, "justification": justification,
        })
    matrix.append({
        "id": f"files:lite:{LITE_RESOURCE_SAVE_FILE}", "repository": "lite", "path": LITE_RESOURCE_SAVE_FILE,
        "symbol": "_resource_error, save_resource, read_resource, read_knowledge_detail, list_native_mockups",
        "disposition": "MODIFY",
        "authority": LITE_RESOURCE_SAVE_AUTHORITY,
        "justification": LITE_RESOURCE_SAVE_DESCRIPTION,
    })
    for path, (authority, justification) in LITE_FRONTEND_ADDITIONS.items():
        matrix.append({
            "id": f"files:lite:{path}", "repository": "lite", "path": path, "symbol": "",
            "disposition": "MODIFY", "authority": authority, "justification": justification,
        })
    matrix.extend(sqlite_matrix_rows(inventory))
    matrix.extend(grafx_matrix_rows(inventory))
    ids = {row["id"] for row in matrix}
    if len(ids) != len(matrix):
        raise ValueError("Duplicate surface in change matrix")
    if unknown := REVIEWED_SURFACE_DELTAS.keys() - ids:
        raise ValueError(f"Unknown IDs in reviewed surface deltas: {sorted(unknown)}")
    return sorted(matrix, key=lambda row: row["id"])


def ui_inventory_classification(entry: dict) -> dict[str, str]:
    return {
        "disposition": entry["disposition"],
        "justification": "DEFAULT KEEP" if entry["disposition"] == "KEEP" else entry["justification"],
    }


def write_ui_classifications(path: Path, matrix: dict[str, dict]) -> None:
    components = read_csv(path)
    fields = list(components[0])
    for component in components:
        component.update(ui_inventory_classification(matrix[component["id"]]))
    with path.open("w", encoding="utf-8", newline="") as stream:
        stream.write(",".join(fields) + "\n")
        csv.DictWriter(stream, fields, lineterminator="\n", quoting=csv.QUOTE_ALL).writerows(components)


def write_domain_classifications(path: Path, matrix: dict[str, dict]) -> None:
    declarations = read_csv(path)
    for declaration in declarations:
        declaration["disposition"] = matrix[declaration["id"]]["disposition"]
    write_csv(path, " ".join(declarations[0]), declarations)


def write_matrix(routes: list[dict], tools: list[dict], settings: list[dict], resources: list[dict]) -> None:
    order = build_matrix(INVENTORY, routes, tools, settings, resources)
    write_csv(ROOT / "CHANGE_MATRIX.csv", " ".join(order[0]), order)
    matrix = {row["id"]: row for row in order}
    handlers = read_json(ROOT / REST_HANDLER_BINDINGS)
    if handlers["baseline_commit"] != BASELINES["community"][1] or handlers["routes"].keys() != {
        route["id"] for route in routes if route["repository"] == "community"
    }:
        raise ValueError("REST handler bindings do not match the tagged application routes")
    transitions = rest_transition_bindings(read_json(ROOT / SDLC_TRANSITION_CENSUS))
    for route in routes:
        route["disposition"] = matrix[route["id"]]["disposition"]
        route.update(handler_inventory_fields(route["id"], handlers))
        route["sdlc_registry_binding"] = json.dumps(transitions.get(route["id"]))
    write_csv(INVENTORY / "api_routes.csv", " ".join(routes[0]), routes)
    write_ui_classifications(INVENTORY / "ui_components.csv", matrix)
    write_domain_classifications(INVENTORY / "domain.csv", matrix)

    coverage_path = INVENTORY / "feature-preservation-coverage.json"
    recorded = read_json(coverage_path)["surfaces"] if coverage_path.is_file() else {}
    addendum_evidence = {
        row["id"]: row["evidence"].split("; ")
        for row in read_csv(INVENTORY / "r5-addendum-crosswalk.csv")
    }
    gate_evidence = {row["id"]: row["test_evidence"].split("; ") for row in settings if row["test_evidence"]}
    source_proof_path = INVENTORY / Path(SOURCE_PROOFS).name
    source_links = source_evidence_ids(order, {
        row["id"] for row in read_csv(source_proof_path)
    }) if source_proof_path.is_file() else set()
    declaration_path = ROOT / DECLARATION_RESULTS
    declaration_links = declaration_evidence_ids(
        read_csv(declaration_path), {row["id"]: row for row in order},
    ) if declaration_path.is_file() else set()
    coverage = {}
    for row in order:
        identity, disposition = row["id"], row["disposition"]
        previous = recorded.get(identity, {})
        evidence = previous.get("evidence", []) if previous.get("disposition") == disposition else []
        evidence = [path for path in evidence if path not in {SOURCE_PROOFS, DECLARATION_RESULTS}]
        if identity in source_links:
            evidence.append(SOURCE_PROOFS)
        if identity in declaration_links:
            evidence.append(DECLARATION_RESULTS)
        if identity.startswith(SQLITE_SCHEMA_PREFIX):
            evidence.extend((SQLITE_SCHEMA_OBJECTS, SQLITE_SCHEMA_REPORT))
        if identity.startswith(GRAFX_SCHEMA_PREFIX):
            evidence.extend((GRAFX_SCHEMA_OBJECTS, GRAFX_SCHEMA_REPORT))
        evidence = list(dict.fromkeys([*evidence, *addendum_evidence.get(identity, ()), *gate_evidence.get(identity, ())]))
        coverage[identity] = {"disposition": disposition, "evidence": evidence}
    write_json(coverage_path, {
        "total_inventory": len(order),
        "status": "PENDING acceptance evidence",
        "dispositions": {
            disposition: count
            for disposition in ("KEEP", "MODIFY", "REMOVE", "UNDECIDED_BLOCKING")
            if (count := sum(row["disposition"] == disposition for row in order))
        },
        "surfaces": coverage,
    })


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    args = parser.parse_args()
    routes = read_csv(INVENTORY / "api_routes.csv")
    bind_api_clients(routes)
    tools = crosswalk(routes, args.snapshots)
    schemas = read_json(INVENTORY / "baseline-openapi.json")["components"]["schemas"]
    settings = board_settings_matrix(schemas, args.snapshots)
    write_matrix(routes, tools, settings, resource_inventory())
    print(f"{len(tools)} MCP tools and {len(settings)} board settings and gate contracts classified")


if __name__ == "__main__":
    main()
