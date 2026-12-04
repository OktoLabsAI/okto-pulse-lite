"""Check that the frozen inventories, change matrix and coverage index agree."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from gzip import decompress
from hashlib import file_digest, sha256
from itertools import groupby
import json
from pathlib import Path
import re
from struct import unpack
from xml.etree import ElementTree
from zipfile import ZipFile

from audit_lite_declarations import (
    DECLARATION_FIELDS,
    DECLARATION_OUTCOMES,
    DECLARATION_REVIEW_TESTS,
    DECLARATION_RESULTS,
    DECLARATION_TABLES,
    REVIEW_RECONCILIATION,
    declaration_destination,
    declaration_evidence_ids,
    reconcile_declaration_reviews,
    source_declarations,
)
from lite_gate_source_inventory import planning_native_rules, verify_gate_source_inventory
from index_retained_pytest_results import (
    OUTCOMES,
    RECHECK_RESULTS_FILE,
    RECHECK_SUMMARY_FILE,
    RESULTS_FILE,
    SUMMARY_FILE,
)
from lite_baseline_inventory import (
    BASELINES, ROOT, collect_source_inventory, dataclass_declarations, dataclass_inventory_fields,
    enum_declarations, enum_inventory_fields, git, pydantic_inventory_fields, python_file_blobs, tree_files,
    typing_domain_symbol, typing_inventory_fields, write_json,
)
from lite_baseline_rest_handlers import (
    REPORT as REST_HANDLER_BINDINGS, build as build_rest_handler_bindings, handler_inventory_fields,
)
from lite_baseline_matrix import (
    BOARD_SETTINGS_RUNTIME_EVIDENCE,
    CRITICAL_CONTEXT_POLICY_RESTART_EVIDENCE,
    INSTALLED_PLANNING_GATES_EVIDENCE,
    PLANNING_BOARD_FIELDS,
    PLANNING_GATE_ALIASES,
    PLANNING_GATE_PREFIX,
    PLANNING_REGISTRY_PATH,
    TRACEABILITY_PHASE_INVENTORY_EVIDENCE,
    build_matrix,
    code_traceability_scope_bindings,
    pinned_planning_components,
    ui_inventory_classification,
)
from lite_relational_domain_inventory import verify_relational_domain, verify_relational_navigation
from verify_lite_ui_rest_entrypoints import (
    DIRECT_CONSUMERS as UI_REST_CONSUMERS, RENDERERS as UI_RENDERERS, REPORT as UI_REST_ENTRYPOINTS,
    verify_ui_rest_entrypoints,
)
from lite_grafx_schema_inventory import schema_rows as grafx_schema_rows, verify_grafx_schema_inventory
from lite_sqlite_constraint_inventory import verify_sqlite_constraints
from lite_sqlite_schema_inventory import (
    PREFIX as SQLITE_SCHEMA_PREFIX, read_storage_artifact, schema_descriptors, verify_sqlite_schema_inventory,
)
from lite_relocate_sources import transform
from lite_pydantic_inventory import compare_openapi_models, scan_pydantic_models
from lite_typing_inventory import OPTIONAL_PORT_PARAMETERS, TYPING_KINDS, optional_port_extension, scan_typing_contracts
from lite_native_gate_inventory import (
    CONTRACTS as NATIVE_GATE_CONTRACT_PATH, CORE as NATIVE_GATE_CORE,
    EVIDENCE as NATIVE_GATE_BINDINGS_EVIDENCE, board_policy_default, native_gate_rows,
)
from lite_operational_gate_inventory import (
    ARCHITECTURE_CLOSEOUT, EVIDENCE as OPERATIONAL_GATE_EVIDENCE,
    SourceDeclarations, operational_gate_rows, operational_gate_sources,
)
from lite_sdlc_transition_census import CENSUS as SDLC_TRANSITION_CENSUS, transition_census
from lite_sdlc_transition_census import (
    REGISTRY_SOURCE, TRANSITION_GATE_PREFIX, transition_gate_rows, verify_rest_transition_bindings,
)
from verify_lite_file_delta import (
    FILE_REVIEW,
    SOURCE_PROOF_FIELDS,
    SOURCE_PROOFS,
    destination,
    read_blobs,
    source_evidence_ids,
    source_preservation_scope,
)
from verify_lite_frontend_test_qualification import (
    frontend_blobs, passing_cases, reconcile_case_timeouts, verify_frontend_collection_replay, verify_reviews,
)
from verify_lite_agent_rest_replay import verify_agent_admin_rest, verify_cold_board_delete_fix
from verify_lite_catalog_gate_replay import verify_catalog_gate_replay
from verify_lite_exploration_rest_replay import verify_exploration_replay
from verify_lite_stage_validation_replay import verify_stage_validation_replay
from verify_lite_planning_authoring_replay import verify_planning_authoring_replay
from verify_lite_code_traceability_rest import (
    verify_code_traceability_rest, verify_receipt_content_restart, verify_target_execution_credential_replay,
)
from verify_lite_cognitive_rest import verify_cognitive_inventory_replay, verify_cognitive_rest
from verify_lite_added_rest_replay import verify_lite_added_rest_replay
from verify_lite_entity_export_browser import verify_entity_export_browser
from verify_lite_semantic_exceptions_rest import verify_semantic_exceptions_rest
from verify_lite_human_delivery_rebase_rest import verify_human_delivery_rebase_rest
from verify_lite_board_settings_help_keyboard import verify_board_settings_help_keyboard
from verify_lite_bug_learning_board_policy import verify_bug_learning_board_policy
from verify_lite_changed_standard_replay import verify_changed_standard_replay, verify_installed_delivery_replay
from verify_lite_kg_deadline_replay import verify_kg_deadline_replay
from verify_lite_kg_health_replay import verify_kg_health_replay
from verify_lite_design_system_gate_restart import verify_design_system_gate_restart
from verify_lite_stage_creation_visual_pair import verify_stage_creation_visual_pair
from verify_lite_story_form_accessibility import verify_story_form_accessibility
from verify_lite_receipt_revocation_keyboard import verify_receipt_revocation_keyboard
from verify_lite_release_config import verify_release_config
from verify_lite_generated_frontend import REPORT as GENERATED_FRONTEND_EVIDENCE, verify_generated_frontend
from verify_lite_product_file_authority import verify_product_file_authority
from verify_lite_core_test_paths import verify_core_test_paths
from verify_lite_core_test_deltas import verify_core_test_deltas
from verify_lite_distribution_boundaries import verify_distribution_boundaries
from verify_lite_board_stage_keyboard import verify_board_stage_keyboard
from verify_lite_community_distribution_tests import verify_community_distribution_tests
from verify_lite_retained_package_deltas import verify_retained_package_deltas
from verify_lite_guideline_metric_deltas import verify_guideline_metric_file_deltas
from verify_lite_file_review_index import verify_file_review_index
from verify_lite_workflow_file_deltas import verify_workflow_file_deltas
from verify_lite_replaced_test_selectors import verify_replaced_test_selectors
from verify_lite_uow_test_fixtures import verify_uow_test_fixtures
from replay_lite_architecture_closeout import installed_fixture
from verify_lite_task_threshold_labels import verify_task_threshold_labels
from verify_lite_analytics_review import verify_analytics_review_replay
from verify_lite_transplant import TRANSPLANT, verify as verify_transplant
from verify_lite_excalidraw_import_keyboard import verify_excalidraw_import_keyboard
from verify_lite_current_release_delta import (
    PROGRESS_PAGINATION,
    verify_current_installed_preservation, verify_current_release_delta, verify_installed_release_qualification, verify_lineage_release,
    verify_restored_graph_activation,
    verify_lineage_board_runtime,
    verify_frontend_rest_consumers,
)
from verify_lite_agent_guidance import verify_installed_agent_guidance, verify_submission_guide_clipboard
from verify_lite_architecture_boundaries import verify_architecture_boundaries
from verify_lite_card_impact_selection import verify_card_impact_selection
from verify_lite_lineage_keyboard import verify_lineage_keyboard, verify_lineage_node_keyboard
from verify_lite_rendered_baseline import (
    verify_dialog_analytics_captures,
    verify_kg_route_comparison,
    verify_metrics_panel_captures,
    verify_node_detail_captures,
    verify_rendered_baseline,
    verify_spec_dialog_captures,
    verify_spec_editor_captures,
    verify_standalone_editor_captures,
    verify_terms_and_guideline_captures,
)
from verify_lite_target_receipt_rest import verify_target_receipt_rest
from verify_lite_a16_gate_coverage import (
    verify_a16_gate_coverage, verify_requirement_lint_rest_admission, verify_spec_cycle_review,
)
from compare_lite_rest_contracts import rest_wire_authority
from verify_lite_spec_cancellation_keyboard import verify_spec_cancellation_keyboard
from verify_lite_rest_regressions import (
    current_contract_only_operations, installed_members, verify_rest_regressions, verify_spec_preset_manifest,
)
from verify_lite_planning_rest_replay import verify_planning_rest_replay
from verify_lite_standard_followups import verify_current_writer_pair, verify_file, verify_replay_source
from verify_lite_standard_qualification import junit_identity, observe_junit


INVENTORY = Path("inventory")
SOURCE_TABLES = (
    "architecture", "domain", "files", "frontend_test_files",
    "gate_candidates", "resource_candidates", "test_baseline",
)
DISPOSITIONS = {"KEEP", "MODIFY", "REMOVE", "UNDECIDED_BLOCKING"}
HTTP_METHODS = {"get", "head", "post", "put", "patch", "delete", "options", "trace"}
FRAMEWORK_HTTP_HANDLERS = {
    "/openapi.json": "openapi",
    "/docs": "swagger_ui_html",
    "/docs/oauth2-redirect": "swagger_ui_redirect",
    "/redoc": "redoc_html",
}
HIDDEN_APPLICATION_PATH = "/api/v1/boards/{board_id}/specs/{spec_id}/delivery-readiness-projection/requeue"
PINNED_ACCEPTANCE_EVIDENCE = INVENTORY / "r5-pinned-acceptance-execution.json"
HISTORICAL_FAILURE_REPLAY = INVENTORY / "r5-current-historical-failure-replay.json"
PINNED_ACCEPTANCE_SOURCE_FILES = {"tests/acceptance_v043.py", "tests/task_delivery_scenario_runner.py"}
PINNED_INSTALLED_ACCEPTANCE = "InstalledRequirementVerificationAcceptance.test_installed_my_board_two_basis_lifecycle"
UI_DECLARATION_EVIDENCE = INVENTORY / "r5-ui-declaration-source-evidence.json"
UI_ABSENCE_REVIEW = INVENTORY / "r5-ui-declaration-absences.json"
UI_NAVIGATION = "inventory/r5-ui-navigation-inventory.json"
UI_NAVIGATION_RUNTIME = "inventory/r5-installed-navigation-verification.json"
UI_NAVIGATION_EXTRACTOR = "inventory/r5-ui-navigation-extractor-replay.json"
NAVIGATION_EXTRACTOR = "scripts/lite_ui_navigation.mjs"
NAVIGATION_EXTRACTOR_SOURCES = (
    NAVIGATION_EXTRACTOR, "scripts/lite_ui_symbols.mjs", "scripts/verify_lite_ui_declarations.mjs",
)
FRONTEND_INVENTORY_REPLAY = "inventory/r5-tagged-frontend-inventory-replay.json"
FRAMEWORK_HTTP_EVIDENCE = INVENTORY / "r5-a92-installed-rest-contract.json"
PACKAGED_DIAGRAM_EVIDENCE = INVENTORY / "r5-packaged-diagram-resources.json"
DESIGN_SYSTEM_KEYBOARD_EVIDENCE = INVENTORY / "r5-design-system-keyboard-verification.json"
SPEC_VALIDATION_KEYBOARD_EVIDENCE = INVENTORY / "r5-spec-validation-keyboard-verification.json"
INSTALLED_WIRE_CONTRACTS = INVENTORY / "r5-current-rest-wire-contracts.json"
ANALYTICS_HTTP_EVIDENCE = INVENTORY / "r5-analytics-transport-replay.json"
ANALYTICS_FILE_EVIDENCE = INVENTORY / "r5-analytics-file-review.json"
STORAGE_MIGRATION_EVIDENCE = INVENTORY / "r5-installed-storage-migration-chain.json"
STAGE_REST_EVIDENCE = INVENTORY / "r5-stage-rest-knowledge-qa-replay.json"
BOARD_STAGE_PAGINATION_EVIDENCE = INVENTORY / "r5-board-stage-pagination-replay.json"
STAGE_QA_MUTATION_EVIDENCE = INVENTORY / "r5-stage-qa-mutation-history-replay.json"
STORY_INTAKE_EVIDENCE = INVENTORY / "r5-story-intake-rest-replay.json"
KG_WORKER_RECOVERY_EVIDENCE = INVENTORY / "r5-kg-worker-recovery-replay.json"
KG_WORKER_SOURCE_SUITE = {
    "core": {
        "upstream/core/tests/test_consolidation_queue_resilience_s1.py",
        "upstream/core/tests/test_consolidation_queue_resilience_s2.py",
        "upstream/core/tests/test_consolidation_queue_resilience_s3.py",
    },
    "community": {
        "tests/test_worker_runners.py",
        "tests/test_consolidation_worker_singleton_wiring.py",
        "tests/test_r08c_worker_registry.py",
    },
}
KG_HEALTH_PARITY_EVIDENCE = INVENTORY / "r5-kg-health-parity-probe-verification.json"
TRACEABILITY_POLICY_EVIDENCE = INVENTORY / "r5-board-traceability-mode-verification.json"
CODE_EVIDENCE_SKIP_RESTART = INVENTORY / "r5-code-evidence-skip-restart-verification.json"
CODE_EVIDENCE_REMEDIATION = INVENTORY / "r5-code-evidence-remediation-verification.json"
PYDANTIC_DOMAIN_EVIDENCE = INVENTORY / "r5-pydantic-domain-verification.json"
DATACLASS_DOMAIN_EVIDENCE = INVENTORY / "r5-dataclass-domain-verification.json"
TYPING_DOMAIN_EVIDENCE = INVENTORY / "r5-typing-domain-verification.json"
WHEEL_PRESERVATION_EVIDENCE = INVENTORY / "r5-current-wheel-preservation.json"
CHANGED_TEST_EVIDENCE = INVENTORY / "r5-current-changed-test-verification.json"
CURRENT_TEST_BLOB_RECHECK = INVENTORY / "r5-current-test-blob-recheck.json"
BASELINE_FRONTEND_DIST = "src/okto_pulse/community/frontend_dist/"


def indexed_csv(root: Path, path: Path) -> dict[str, dict]:
    with (root / path).open(encoding="utf-8", newline="") as stream:
        rows: dict[str, dict] = {}
        for row in csv.DictReader(stream):
            identity = row["id"]
            if not identity or identity in rows:
                raise ValueError(f"{path} has a missing or duplicate ID: {identity!r}")
            rows[identity] = row
    return rows


def same_ids(label: str, expected, actual) -> None:
    expected_ids, actual_ids = set(expected), set(actual)
    missing, extra = expected_ids - actual_ids, actual_ids - expected_ids
    if missing or extra:
        raise ValueError(f"{label}: missing {sorted(missing)[:10]}, extra {sorted(extra)[:10]}")


def require_fields(label: str, recorded: dict, expected: dict) -> None:
    if any(recorded.get(field) != value for field, value in expected.items()):
        raise ValueError(f"{label} disagrees with {expected}")


def compact_ast_dump(node: object) -> str:
    """Use the compact form recorded in the declaration evidence across Python versions."""
    if isinstance(node, ast.AST):
        node_type = type(node)
        fields = (
            f"{name}={compact_ast_dump(value)}"
            for name, value in ast.iter_fields(node)
            if (value is not None or getattr(node_type, name, ...) is not None)
            and (isinstance(node, (ast.Constant, ast.MatchSingleton)) or (value is not None and value != []))
        )
        return f"{node_type.__name__}({', '.join(fields)})"
    if isinstance(node, list):
        return f"[{', '.join(map(compact_ast_dump, node))}]"
    return repr(node)


def same_tagged_expression(column: str, row: dict, recorded: str | None) -> bool:
    # Python 3.12 and 3.13 can unparse the same f-string with different quotes.
    try:
        if column == "fields" and row.get("kind") == "assignment":
            original = json.loads(recorded)
            if not isinstance(original, dict) or set(original) != {"expression"}:
                return False
            before = [original["expression"]]
            after = [json.loads(row[column])["expression"]]
        elif column == "markers" and row["id"].startswith("test_baseline:"):
            before, after = json.loads(recorded), json.loads(row[column])
            if not isinstance(before, list):
                return False
        else:
            return False
        return [ast.dump(ast.parse(value, mode="eval")) for value in before] == [
            ast.dump(ast.parse(value, mode="eval")) for value in after
        ]
    except (SyntaxError, TypeError, ValueError):
        return False


def verify_frozen_source_inventory(snapshots: dict, source_matrix: dict, origins: dict) -> dict:
    source_blobs = python_file_blobs()
    blobs = read_blobs(set(source_blobs.values()))
    replayed, identities = collect_source_inventory({key: blobs[blob] for key, blob in source_blobs.items()})
    require_fields("Tagged source identity", origins, identities)
    same_ids("Tagged source inventory tables", replayed.surfaces, snapshots)
    for surface, rows in replayed.surfaces.items():
        tagged = {row["id"]: row for row in rows}
        if len(tagged) != len(rows):
            raise ValueError(f"Duplicate source identities generated for {surface}")
        same_ids(f"{surface}.csv from tagged source", tagged, snapshots[surface])
        for identity, row in tagged.items():
            recorded = snapshots[surface][identity]
            expected = {column: str(value) for column, value in row.items()}
            # The domain export carries the final classifications. The source
            # matrix retains the original default, independently of that export.
            if surface == "domain":
                expected["disposition"] = recorded["disposition"]
            for column in recorded.keys() | expected.keys():
                actual = recorded.get(column)
                if actual != expected.get(column) and not same_tagged_expression(column, row, actual):
                    raise ValueError(f"{surface}.csv differs from tagged source at {identity}, column {column}")
            require_fields(f"Frozen source classification for {identity}", source_matrix[identity], {
                "disposition": row["disposition"],
                "authority": "DEFAULT KEEP",
                "justification": "Baseline preservation",
            })
    return {
        "tables": {surface: len(rows) for surface, rows in sorted(replayed.surfaces.items())},
        "python_source_files": dict(sorted(Counter(repo for repo, _ in source_blobs).items())),
    }


def verify_wheel_preservation_report(root: Path, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / WHEEL_PRESERVATION_EVIDENCE).read_bytes())
    require_fields("Installed preservation tags", report, {
        "baseline": {edition: baseline[1] for edition, baseline in BASELINES.items()},
    })
    acceptance = indexed_csv(root, INVENTORY / "acceptance-cases.csv")["A68"]
    if acceptance["status"] != "PASS" or WHEEL_PRESERVATION_EVIDENCE.as_posix() not in acceptance["evidence"].split("; "):
        raise ValueError("A68 must point to the installed preservation report")
    same_ids("Preservation execution logs", report["terminals"], report["execution_logs"])
    same_ids("Preservation terminal checks", (
        "frontend", "ui", "registry", "live", "rest-complete-delta", "smoke", "storage", "pinned-source-delta",
    ), report["terminals"])
    inventory, frontend, rest, mcp, storage = (
        report[key] for key in ("inventory", "frontend", "rest", "mcp", "storage")
    )
    require_fields("Pinned preservation files", inventory, {"baseline_files_compared": 5338, "unreviewed_keep_files": 0})
    if inventory["classified_entries"] != inventory["entries_with_evidence_links"]:
        raise ValueError("The preservation report has entries without evidence links")
    require_fields("Preserved frontend", frontend, {"original_paths": 736, "removed_paths": 0})
    require_fields("Preserved REST", rest, {"removed_operations": [], "unclassified_wire_deltas": []})
    require_fields("Preserved MCP", mcp, {"native_tool_count": 290, "public_tool_count": 19,
                                        "public_resources_read_through_both_paths": 8})
    require_fields("Preserved storage", storage, {"removed_or_changed_objects": 0, "original_user_stores_used": False})
    unit_tests = frontend["unit_tests"]
    recheck = unit_tests.get("timeout_recheck")
    collection = unit_tests.get("collection_recheck")
    if verify_artifacts:
        if git("diff", "--name-only", report["wheel_source_commit"], report["reviewed_checkout"], "--",
               "src", "frontend", "tests", "contracts", "pyproject.toml", "uv.lock"):
            raise ValueError("The reviewed checkout differs from the wheel's product sources")
        for name, terminal in report["terminals"].items():
            verify_file(root, report["execution_logs"][name])
            expected_exit = "1" if name == "frontend" and (recheck or collection) else "0"
            if verify_file(root, terminal).read_text(encoding="utf-8-sig").strip() != expected_exit:
                raise ValueError(f"The preservation replay failed its {name} check")
        if collection:
            same_ids("Frontend collection replay editions", ("baseline", "lite"), collection)
            if recheck or any(report[key]["frontend"] != collection["lite"]["initial"][part] for key, part in (
                ("execution_logs", "log"), ("terminals", "terminal"),
            )):
                raise ValueError("Frontend collection replay disagrees with the preservation terminal evidence")
            test_files, cases = verify_frontend_collection_replay(root, collection["lite"], report["wheel_source_commit"])
            require_fields("Current frontend results", unit_tests, {
                "current_passes": cases.total(), "current_files": len(test_files),
            })
        elif recheck:
            test_files, cases, outcome = reconcile_case_timeouts(
                verify_file(root, unit_tests["current_evidence"]), verify_file(root, recheck["junit"]),
            )
            require_fields("Frontend timeout replay", recheck, outcome)
            require_fields("Frontend reconciled totals", unit_tests, {
                "current_passes": cases.total(), "current_files": len(test_files),
            })
            verify_file(root, recheck["log"])
            if verify_file(root, recheck["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
                raise ValueError("The frontend timeout replay did not pass")
        else:
            test_files, cases = passing_cases(verify_file(root, unit_tests["current_evidence"]))
            require_fields("Current frontend results", unit_tests, {
                "current_passes": cases.total(), "current_files": len(test_files),
            })
        if collection:
            baseline_files, baseline_cases = verify_frontend_collection_replay(
                root, collection["baseline"], report["baseline"]["community"],
            )
        else:
            baseline_files, baseline_cases = passing_cases(verify_file(root, unit_tests["baseline_evidence"]))
        reviewed = json.loads(verify_file(root, unit_tests["case_review"]).read_bytes())
        source_blobs = frontend_blobs(root, report["wheel_source_commit"])
        original_blobs = frontend_blobs(root, report["baseline"]["community"])
        spec_tests = "frontend/src/components/specs/__tests__/SpecModal.validationTabs.test.tsx"
        same_ids("Refreshed frontend test reviews", unit_tests["case_review_overrides"], (spec_tests,))
        override = unit_tests["case_review_overrides"][spec_tests]
        spec_case = reviewed["files"][spec_tests]
        require_fields("Spec test review provenance", override, {
            "before": spec_case["lite_test_blob"], "after": source_blobs[spec_tests],
        })
        before, after = (git("cat-file", "blob", override[step]) for step in ("before", "after"))
        inserted = after.index(b"  it('exposes only the cancellation dialog as modal until it closes'")
        next_test = after.index(b"  it('refreshes real Coverage in the Spec modal", inserted)
        if after[:inserted] + after[next_test:] != before:
            raise ValueError("The refreshed Spec test review changes an earlier test")
        spec_case["lite_test_blob"] = override["after"]
        reviews, unverified = verify_reviews(
            reviewed, indexed_csv(root, Path("CHANGE_MATRIX.csv")), original_blobs,
            source_blobs, baseline_cases - cases, cases,
        )
        require_fields("Paired frontend cases", unit_tests, {
            "baseline_passes": baseline_cases.total(), "baseline_files": len(baseline_files),
            "shared_cases": (baseline_cases & cases).total(),
            "new_case_titles": (cases - baseline_cases).total(),
            "reviewed_baseline_cases_by_outcome": dict(reviews),
        })
        if unverified:
            raise ValueError("The current frontend has unresolved pinned tests")
        wheel = report["wheel"]
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        for section, key in ((rest, "registrations"), (mcp, "installed_crosswalk")):
            observed = json.loads(verify_file(root, section[key]).read_bytes())
            require_fields(key, observed, {
                "wheel_source_commit": report["wheel_source_commit"], "wheel_sha256": wheel["wheel_sha256"],
            })
        sqlite = json.loads(verify_file(root, storage["sqlite_copy_comparison"]).read_bytes())
        require_fields("Installed SQLite catalog comparison", sqlite, {
            "wheel_source_commit": report["wheel_source_commit"],
            "wheel_sha256": wheel["wheel_sha256"],
            "baseline_objects_preserved": storage["baseline_objects_preserved"],
            "installed_objects": storage["installed_objects"],
            "removed_or_changed_baseline_objects": storage["removed_or_changed_objects"],
        })
        steps = sqlite["steps"]
        if ([[step["source_version"], step["target_version"]] for step in steps] != storage["copy_steps"]
                or [step["preserved_tables"] for step in steps] != storage["preserved_tables_per_step"]
                or any(step["source_database_unchanged"] is not True for step in steps)):
            raise ValueError("The SQLite copy chain differs from the preservation report")
        require_fields("Legacy SQLite startup refusal", sqlite["baseline_startup_refusal"],
                       {"reason": "STORE_INCOMPATIBLE", "exit_code": 2})
        graph = json.loads(verify_file(root, storage["grafx_comparison"]).read_bytes())
        require_fields("Installed Grafx catalog comparison", graph, {
            "baseline_community_commit": report["baseline"]["community"],
            "wheel_source_commit": report["wheel_source_commit"], "wheel_sha256": wheel["wheel_sha256"],
        })
        same_ids("Compared Grafx homes", graph["homes"], ("baseline", "installed", "initialized", "restored"))
        baseline_catalogs = graph["homes"]["baseline"]
        same_ids("Pinned Grafx schema scopes", baseline_catalogs, ("board", "global_discovery"))
        for name in ("installed", "initialized", "restored"):
            same_ids(f"{name} Grafx schema scopes", graph["homes"][name], baseline_catalogs)
            for scope, catalog in graph["homes"][name].items():
                require_fields(f"{name} Grafx {scope} schema", catalog, {
                    key: baseline_catalogs[scope][key]
                    for key in ("catalog_sha256", "logical_schema_sha256", "tables", "embedding_spaces")
                })
        verify_file(root, storage["grafx_log"])
        if verify_file(root, storage["grafx_terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
            raise ValueError("The installed Grafx preservation comparison failed")
        declarations = json.loads(verify_file(root, frontend["current_declarations"]).read_bytes())
        declaration_reference = frontend["declaration_reference_commit"]
        expected_declarations = json.loads(git(
            "show", f"{declaration_reference}:inventory/r5-ui-declaration-source-evidence.json",
        ))
        if declarations != expected_declarations or any(
            source_blobs[path] != entry["candidate_blob"] for path, entry in declarations["files"].items()
        ):
            raise ValueError("The installed frontend report does not match the wheel's source declarations")
        diagram = json.loads(verify_file(root, frontend["current_diagrams"]).read_bytes())
        live_assets = json.loads(verify_file(root, frontend["live_bundle_assets"]).read_bytes())
        require_fields("Packaged diagram tree", diagram, {
            "candidate_bundle_git_tree": git("rev-parse", f"{report['wheel_source_commit']}:src/pulse_lite/frontend_dist")
            .decode("ascii").strip(),
        })
        require_fields("Verified frontend package", live_assets["candidate_installed"], {"wheel_sha256": wheel["wheel_sha256"]})
        if (not len(diagram["resources"]) == frontend["diagram_modules_compared"] == 27
                or not len(live_assets["assets"]) == frontend["bundle_entries_served"] == 79
                or any(live_assets["assets"][row["candidate"]["path"]]["served_sha256"] != row["candidate"]["sha256"]
                       for row in diagram["resources"].values())):
            raise ValueError("The installed frontend observations disagree with the compiled diagrams")
        verify_file(root, report["wheel_comparison"]["prior_wheel"])
        smoke = json.loads(verify_file(root, storage["restart_and_restore"]).read_bytes())
        require_fields("Installed smoke", smoke, {
            "full_backup_restored": True, "restart": True, "backup_source_files": storage["restored_backup_files"],
        })
        require_fields("Installed smoke wheel", smoke["provenance"], {"wheel_sha256": wheel["wheel_sha256"]})
        for evidence in (rest["complete_wire_diff"], rest["served_openapi"], mcp["authenticated_transport"],
                         frontend["keyboard_replay"]):
            verify_file(root, evidence)
        if not collection:
            verify_file(root, unit_tests["current_evidence"])
    return {"wheel_sha256": report["wheel"]["wheel_sha256"], "terminal_checks": len(report["terminals"])}


def verify_gate_board_defaults(gates: dict[str, dict], schemas: dict, pinned_source) -> dict:
    sources = SourceDeclarations(pinned_source, NATIVE_GATE_CORE)
    _, board_model = sources.declaration("models/schemas.py", "BoardSettings")
    setting_schemas = {}
    for identity, row in gates.items():
        if not identity.startswith("board_setting:"):
            continue
        field = identity.removeprefix("board_setting:")
        model = "BoardSettings"
        schema = schemas[model]
        for name in field.split("."):
            if reference := schema.get("$ref"):
                model = reference.rsplit("/", 1)[-1]
                schema = schemas[model]
            schema = schema["properties"][name]
        require_fields(identity, row, {
            "setting": field,
            "schema": f"inventory/baseline-openapi.json#/components/schemas/{model}/properties/{name}",
        })
        if json.loads(row["baseline_contract"]) != schema:
            raise ValueError(f"Tagged Board settings schema differs for {identity}")
        setting_schemas[field] = schema

    bound_fields = set()
    source_defaults = set()
    gate_count = binding_count = 0
    for identity, row in gates.items():
        if not identity.startswith("gate_contract:"):
            continue
        contract = json.loads(row["baseline_contract"])
        values = contract.get("board_settings", {}) | contract.get("board_controls", {})
        if override := contract.get("board_override"):
            values[override] = contract["board_override_default"]
        if values:
            gate_count += 1
        for field, recorded in values.items():
            schema = setting_schemas[field]
            expected = board_policy_default(schema, field, board_model)
            if type(recorded) is not type(expected) or recorded != expected:
                raise ValueError(f"{identity} Board default for {field} differs from the tagged contract")
            binding_count += 1
            bound_fields.add(field)
            if "default" not in schema:
                source_defaults.add(field)
    return {
        "tagged_setting_schemas": len(setting_schemas),
        "gates_with_board_controls": gate_count,
        "board_control_bindings": binding_count,
        "bound_board_settings": len(bound_fields),
        "settings_with_source_defaults": sorted(source_defaults),
    }


def verify_transition_gate_inventory(
    gates: dict[str, dict], baseline_registry: bytes, census: dict, tests: dict[str, dict], *, pinned_source,
) -> int:
    rows = transition_gate_rows(
        baseline_registry, census["pinned_transitions"],
        [row for identity, row in gates.items() if identity.startswith("board_setting:")],
        tests, pinned_source=pinned_source,
    )
    same_ids("Pinned SDLC gate labels", (row["id"] for row in rows), (
        identity for identity in gates if identity.startswith(TRANSITION_GATE_PREFIX)
    ))
    for row in rows:
        require_fields(row["id"], gates[row["id"]], row)
    return len(rows)


def verify_planning_gate_inventory(gates: dict[str, dict], installed: dict, pinned_core: str) -> int:
    components = pinned_planning_components(git("show", f"{pinned_core}:{PLANNING_REGISTRY_PATH}"))
    bindings = {key: PLANNING_GATE_ALIASES.get(key, PLANNING_GATE_PREFIX + key) for key in components}
    same_ids("Pinned Spec planning gates", bindings.values(), (
        identity for identity in gates
        if identity.startswith(PLANNING_GATE_PREFIX) or identity in PLANNING_GATE_ALIASES.values()
    ))
    require_fields("Installed Spec planning gate census", installed, {
        "baseline_core": pinned_core, "component_bindings": bindings,
        "registry_keys": list(components),
    })
    require_fields("Installed Spec planning gate census after restart", installed, {
        "restart_registry_keys": {label: list(components) for label in ("edited", "control")},
    })
    require_fields("Spec planning transport boundary", installed["transport_checks"], {
        "shared_projection_components": len(components) - 1,
        "assigned_agent_policy_compliance": ["unavailable", None, None, ["read_access_required"]],
    })
    native_rules = planning_native_rules(lambda path: git("show", f"{pinned_core}:{path}"))
    same_ids("Pinned planning predicate records", bindings.keys() - PLANNING_GATE_ALIASES.keys(), native_rules)
    for key, identity in bindings.items():
        gate = gates[identity]
        setting = identity.removeprefix("gate_contract:") if key in PLANNING_GATE_ALIASES else key
        require_fields(identity, gate, {"setting": setting})
        if not json.loads(gate["service_reference_candidates"]) or not gate["test_evidence"]:
            raise ValueError(f"Missing planning gate evidence for {identity}")
        contract = json.loads(gate["baseline_contract"])
        if key in native_rules:
            if contract.get("native_rule") != native_rules[key] or contract.get("scope") != "Spec in Board scope":
                raise ValueError(f"Native planning predicate evidence differs for {identity}")
            if key in PLANNING_BOARD_FIELDS:
                same_ids(f"{identity} Board fields", PLANNING_BOARD_FIELDS[key], contract["board_settings"])
            else:
                skip = native_rules[key]["registry_arguments"]["entity_skip"]
                override = f"{skip}_global" if skip else None
                entity_override = {"entity": "Spec", "field": skip} if skip else None
                if key == "task_requirement_links":
                    override = "skip_task_requirement_link_gate_global"
                    entity_override = {"entity": "Task", "field": "skip_task_requirement_link_gate"}
                require_fields(identity, contract, {"board_override": override, "entity_override": entity_override})
                if override is None:
                    require_fields(identity, contract, {"board_override_default": None})
        if gate["schema"].startswith(f"core:{PLANNING_REGISTRY_PATH}:"):
            require_fields(identity, gate, {"schema": f"core:{PLANNING_REGISTRY_PATH}:{components[key]}"})
    return len(components)


def verify_traceability_scope_replay(root, gates, phase_report, report, *, verify_artifacts):
    contracts = {identity: json.loads(row["baseline_contract"]) for identity, row in gates.items()
                 if identity.startswith("gate_contract:")}
    scopes = {identity: contract["scope"] for identity, contract in contracts.items()
              if identity.startswith("gate_contract:code_traceability_")}
    release = json.loads((root / INVENTORY / "r5-f16-readme-wheel-verification.json").read_bytes())
    counts = {"refinement": 25, "spec": 49, "card": 64}
    require_fields("Installed traceability scope replay", report, {
        "pinned_core": BASELINES["core"][1], "lite_product_source": release["product_source_commit"],
        "original_stores_used": False, "normalized_gate_contracts_with_scope": len(contracts),
        "phase_scopes": scopes, "evaluated_status_pairs_per_edition": counts,
        "selector_changes": phase_report["selector_changes"], "passed": 17,
    })
    require_fields("Traceability final wheel", report["installed"], {
        "wheel_sha256": release["wheel"]["after_wheel_sha256"],
        "payload_sha256": release["wheel"]["identical_payload_sha256"],
    })
    sources = {"selector": "services/code_traceability_gate.py", "enums": "domain/enums.py", "service": "services/main.py"}
    if verify_artifacts:
        editions = {"baseline": (report["pinned_core"], "src/okto_pulse/core"),
                    "lite": (report["lite_product_source"], "src/core")}
        replay = {}
        for edition, (commit, prefix) in editions.items():
            digests = {key: sha256(git("show", f"{commit}:{prefix}/{path}").replace(b"\r\n", b"\n")).hexdigest()
                       for key, path in sources.items()}
            record = json.loads(verify_file(root, report["selector_artifacts"][edition]).read_bytes())
            if record["sources"] != digests or report["selector_sources"][edition] != digests:
                raise ValueError(f"Traceability phase source differs for {edition}")
            replay[edition] = record["results"]
            same_ids(f"Traceability subject types for {edition}", counts, record["results"])
            observed = {entity: len(pairs) for entity, pairs in record["results"].items()}
            require_fields(f"Traceability selection counts for {edition}", observed, counts)
        changes = []
        for entity, pairs in replay["baseline"].items():
            candidate = replay["lite"][entity]
            same_ids(f"Traceability status pairs for {entity}", pairs, candidate)
            for pair, before in pairs.items():
                after = candidate[pair]
                if before != after:
                    source, target = pair.split("->", 1)
                    changes.append({"subject": entity, "from": source, "to": target, "baseline": before, "lite": after})
        if changes != report["selector_changes"]:
            raise ValueError("Traceability phase changes differ from the installed observations")
        artifacts = report["artifacts"]
        if (verify_file(root, artifacts["exit.txt"]).read_text().strip() != "0"
                or json.loads(verify_file(root, artifacts["installation.json"]).read_bytes()) != report["installed"]
                or json.loads(verify_file(root, artifacts["selection.json"]).read_bytes())
                != ["upstream/core/tests/test_code_traceability_gate.py"]):
            raise ValueError("Traceability suite missed its final installation or successful exit")
        cases = observe_junit(verify_file(root, artifacts["junit.xml"]))
        if (len(cases) != report["passed"] or sorted(name for _, name in cases) != report["test_cases"]
                or any(owner != "upstream.core.tests.test_code_traceability_gate" or result != ["passed"]
                       for (owner, _), result in cases.items())):
            raise ValueError("Traceability suite outcomes differ from the final report")
        for reference in (report["selector_runner"], report["runner"], artifacts["pytest.log"]):
            verify_file(root, reference)
    return {"scope_records": len(scopes), "status_pairs_per_edition": sum(counts.values()),
            "selected_phase_changes": len(report["selector_changes"]), "passing_tests": report["passed"]}


def verify_rest_contracts(routes: dict[str, dict], openapi: dict) -> dict:
    operations = {
        (method.upper(), path): operation
        for path, item in openapi["paths"].items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    }
    hidden = {
        ("dependency", method, path): (handler, "")
        for path, handler in FRAMEWORK_HTTP_HANDLERS.items()
        for method in ("GET", "HEAD")
    }
    hidden["community", "POST", HIDDEN_APPLICATION_PATH] = ("requeue_persisted_delivery_readiness", "202")
    seen = set()
    seen_hidden = set()
    for identity, row in routes.items():
        edition, method, path = (row[field] for field in ("repository", "method", "route"))
        openapi_path = re.sub(r"\{([^}:]+):[^}]+\}", r"{\1}", path)
        if identity != f"api_routes:{edition}:{method}:{path}" or row["openapi_path"] != openapi_path:
            raise ValueError(f"REST identity or path disagrees with the inventory row: {identity}")
        dependencies = json.loads(row["registered_dependencies"])
        if not isinstance(dependencies, list) or not all(isinstance(name, str) and "." in name for name in dependencies):
            raise ValueError(f"Invalid registered dependencies for {identity}")
        if dependencies != sorted(set(dependencies)):
            raise ValueError(f"Noncanonical registered dependencies for {identity}")

        key = (method, openapi_path)
        if key not in operations:
            excluded = (edition, method, path)
            if excluded not in hidden:
                raise ValueError(f"Unclassified operation outside OpenAPI: {identity}")
            handler, status = hidden[excluded]
            require_fields(identity, row, {
                "include_in_schema": "false", "operation_id": "", "parameters": "",
                "request": "", "responses": "", "handler": handler, "status": status,
            })
            seen_hidden.add(excluded)
            continue
        if key in seen or edition != "community":
            raise ValueError(f"Conflicting OpenAPI operation binding for {identity}")
        operation = operations[key]
        require_fields(identity, row, {"include_in_schema": "true", "operation_id": operation["operationId"]})
        for field, schema_key, default in (
            ("parameters", "parameters", []), ("request", "requestBody", {}), ("responses", "responses", {}),
        ):
            if json.loads(row[field]) != operation.get(schema_key, default):
                raise ValueError(f"OpenAPI {field} disagrees with {identity}")
        if row["status"] and row["status"] not in operation["responses"]:
            raise ValueError(f"Explicit response status is missing from OpenAPI for {identity}")
        seen.add(key)
    same_ids("OpenAPI bindings", operations, seen)
    same_ids("Registered routes outside OpenAPI", hidden, seen_hidden)
    return {
        "rest_openapi_operations": len(seen),
        "rest_excluded_application_operations": ["POST:" + HIDDEN_APPLICATION_PATH],
    }


def verify_installed_wire_contracts(root: Path, routes: dict, matrix: dict, entries: dict) -> dict:
    report = json.loads((root / INSTALLED_WIRE_CONTRACTS).read_bytes())
    retained = {f"{row['method']}:{row['openapi_path']}": identity
                for identity, row in routes.items() if row["include_in_schema"] == "true"}
    require_fields("Installed OpenAPI coverage", report, {
        "baseline_commit": BASELINES["community"][1], "retained_operations": retained,
        "removed_operations": [], "missing_baseline_rows": [],
        "changed_security_schemes": [], "unclassified_deltas": [],
    })
    added = report["added_operations"]
    changed = report["changed_operations"]
    same_ids("Installed OpenAPI additions", (identity.removeprefix("api_routes:lite:") for identity in matrix
                                               if identity.startswith("api_routes:lite:")), added)
    for prefix, operations in (("lite", added), ("community", changed)):
        for operation, observation in operations.items():
            identity = retained[operation] if prefix == "community" else f"api_routes:lite:{operation}"
            require_fields(operation, observation, {"matrix_id": identity, "disposition": "MODIFY",
                                                     "authority": rest_wire_authority(identity, matrix[identity]["authority"])})
            require_fields(operation, matrix[identity], {"disposition": "MODIFY"})
    expected_links = set(retained.values()) | {item["matrix_id"] for item in added.values()}
    links = {identity for identity, row in entries.items() if identity.startswith("api_routes:")
             and INSTALLED_WIRE_CONTRACTS.as_posix() in row["evidence"]}
    same_ids("Installed OpenAPI evidence links", expected_links, links)
    expected = {"baseline": len(retained), "candidate": len(expected_links), "retained": len(retained),
                "wire_equal": len(retained) - len(changed), "wire_changed": len(changed)}
    require_fields("Installed OpenAPI counts", report["counts"], expected)
    return expected


def verify_framework_http_replay(root: Path, entries: dict) -> int:
    report = json.loads((root / FRAMEWORK_HTTP_EVIDENCE).read_bytes())
    replay = report["framework_http_replay"]
    expected = {
        f"{method}:{path}": handler for path, handler in FRAMEWORK_HTTP_HANDLERS.items()
        for method in ("GET", "HEAD")
    }
    require_fields("Installed framework registrations", report, {"framework_registrations": expected})
    same_ids("Framework HTTP replay editions", ("baseline", "lite"), replay["editions"])
    for edition, observation in replay["editions"].items():
        responses = observation["routes"]
        same_ids(f"Framework HTTP replay for {edition}", expected, responses)
        for path in FRAMEWORK_HTTP_HANDLERS:
            get, head = (responses[f"{method}:{path}"] for method in ("GET", "HEAD"))
            media = "application/json" if path == "/openapi.json" else "text/html"
            expected_response = {"handler": FRAMEWORK_HTTP_HANDLERS[path], "status": 200, "content_type": media}
            require_fields(f"{edition} GET {path}", get, expected_response)
            require_fields(f"{edition} HEAD {path}", head, {
                **expected_response, "content_length": get["body_size"], "body_size": 0,
                "body_sha256": sha256(b"").hexdigest(),
            })
            if get["content_length"] != get["body_size"] or get["body_size"] < 1:
                raise ValueError(f"Invalid GET body size for {edition} {path}")
    links = {
        identity for identity, entry in entries.items() if identity.startswith("api_routes:dependency:")
        and FRAMEWORK_HTTP_EVIDENCE.as_posix() in entry["evidence"]
    }
    same_ids("Framework HTTP replay links", (f"api_routes:dependency:{key}" for key in expected), links)
    return len(links)


def storage_upgrade_handlers(source: bytes, versions) -> dict[str, str]:
    entry, = [node for node in ast.parse(source).body
              if isinstance(node, ast.FunctionDef) and node.name == "cmd_storage_upgrade"]
    imports = {alias.asname or alias.name: f"{node.module.rsplit('.', 1)[-1]}:{alias.name}"
               for node in ast.walk(entry) if isinstance(node, ast.ImportFrom) and node.module
               for alias in node.names}
    branch, = [statement for block in entry.body if isinstance(block, ast.Try) for statement in block.body
               if isinstance(statement, ast.If) and isinstance(statement.test, ast.Compare)
               and isinstance(statement.test.left, ast.Name) and statement.test.left.id == "version"]

    def handler(statements):
        value, = [statement.value for statement in statements if isinstance(statement, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "result" for target in statement.targets)]
        return imports[value.func.id]

    handlers = {}
    while True:
        operation, = branch.test.ops
        argument, = branch.test.comparators
        selected = ast.literal_eval(argument)
        if isinstance(operation, ast.Eq):
            selected = [selected]
        elif not isinstance(operation, ast.In):
            raise ValueError("Unsupported storage version dispatch")
        handlers.update({str(version): handler(branch.body) for version in selected})
        if len(branch.orelse) == 1 and isinstance(branch.orelse[0], ast.If):
            branch = branch.orelse[0]
        else:
            fallback = handler(branch.orelse)
            return {str(version): handlers.get(str(version), fallback) for version in versions}


def verify_storage_migration_chain(root, matrix, entries, *, verify_artifacts):
    evidence = STORAGE_MIGRATION_EVIDENCE.as_posix()
    report = json.loads((root / evidence).read_bytes())
    replay = report["replay"]
    pinned = BASELINES["community"][1]
    release = json.loads((root / INVENTORY / "r5-task-threshold-labels-verification.json").read_bytes())
    require_fields("Storage migration wheel", report, {
        "tagged_community": pinned, "wheel": release["wheel"], "wheel_source_commit": release["source_commit"],
    })
    require_fields("Migration replay", replay, {"original_stores_used": False})
    ids = {row["id"] for row in report["source_files"]}
    same_ids("Storage migration evidence links", ids,
             (identity for identity, entry in entries.items() if evidence in entry["evidence"]))
    for row in report["source_files"]:
        classified = matrix[row["id"]]
        require_fields(row["id"], row, {"candidate_path": destination(classified["repository"], classified["path"])})
        if classified["repository"] == "community":
            require_fields(row["id"], row, {"pinned_blob": git("rev-parse", f"{pinned}:{classified['path']}").decode().strip()})
        require_fields(row["id"], row, {"candidate_blob": git("rev-parse", f"HEAD:{row['candidate_path']}").decode().strip()})
    fixture = replay["fixture_schema"]
    if sha256(git("show", f"{pinned}:{fixture['pinned_path']}")).hexdigest() != fixture["sha256"]:
        raise ValueError("The format 405 fixture is not the pinned Community schema")
    same_ids("SQLite migration formats", (str(version) for version in range(405, 412)), replay["contracts"])
    same_ids("Populated migration tables", ("boards", "specs", "cards", "app_settings"), replay["logical_rows"])
    for edition, ref, path, latest in (("tagged", pinned, "src/okto_pulse/community/cli.py", 408),
                                      ("lite", "HEAD", "src/pulse_lite/cli.py", 411)):
        versions = range(405, latest)
        handlers = storage_upgrade_handlers(git("show", f"{ref}:{path}"), versions)
        require_fields(edition, report["cli_handlers"], {edition: handlers})
        observed = replay["public_cli_runs"][edition]
        if [(row["from"], row["to"]) for row in observed["steps"]] != [(v, v + 1) for v in versions]:
            raise ValueError(f"Unexpected public migration chain for {edition}")
        require_fields(edition, observed, {"rows_verified": replay["logical_rows"]})
        for step in observed["steps"]:
            require_fields(edition, step, {"schema": replay["contracts"][str(step["to"])], "installation_switched": False})
            if step["from"] >= 408 and (step["delta"]["removed"] or step["delta"]["modified"]):
                raise ValueError("A Lite copy upgrade changed a predecessor SQLite object")
        reasons = {"existing-output": "unused_output_file_required", "same-file": "unused_output_file_required",
                   "current-format": "source_version"}
        same_ids(f"{edition} migration rejections", reasons, observed["rejections"])
        for case, reason in reasons.items():
            rejection = observed["rejections"][case]
            require_fields(case, rejection, {"exit": 2, "reason": reason})
    if verify_artifacts:
        verify_storage_migration_artifacts(root, report)
    paired = replay["paired_migrations"]
    if [row["from"] for row in paired] != [405, 406, 407]:
        raise ValueError("Missing a paired tagged storage migration")
    tagged, lite = (replay["public_cli_runs"][edition]["steps"] for edition in ("tagged", "lite"))
    for comparison, baseline, candidate in zip(paired, tagged, lite[:3], strict=True):
        require_fields("Tagged and Lite schema parity", candidate,
                       {key: baseline[key] for key in ("from", "to", "schema", "delta", "preserved_tables")})
        require_fields("Paired migration evidence", comparison, {"to": baseline["to"], "retained_tables": baseline["preserved_tables"]})
        if set(comparison["volatile_fence_fields"]) - {"mutation_nonce", "updated_at"} or set(
            comparison["varying_receipt_tables"]
        ) - {"global_discovery_source_revision"}:
            raise ValueError("Unexplained retained-row differences in the tagged and Lite migration chains")
    return {"formats": len(replay["contracts"]), "tagged_steps": 3, "lite_steps": 6,
            "rejected_writes": 6, "linked_source_files": len(ids)}


def verify_storage_migration_artifacts(root, report):
    replay = report["replay"]
    release = json.loads((root / PROGRESS_PAGINATION).read_bytes())
    require_fields("Installed migration replay", replay, {"wheel_source_commit": release["source_commit"]})
    require_fields("Installed migration wheel", replay["wheel"], {"sha256": release["wheel"]["sha256"]})
    for proof in (replay["wheel"], *replay["tagged_wheels"]):
        verify_file(root, proof)
    runner = (root / report["runner"]["path"]).read_text(encoding="utf-8")
    if sha256(runner.encode()).hexdigest() != report["runner"]["sha256_lf"]:
        raise ValueError("The native storage replay runner changed")
    with ZipFile(verify_file(root, report["artifact_bundle"])) as archive:
        if json.loads(read_storage_artifact(archive, report["runtime"])) != replay:
            raise ValueError("Raw storage migration chronology differs from the inventory")
        read_storage_artifact(archive, replay["fixture_database"])
        for edition, observed in replay["public_cli_runs"].items():
            prior = replay["fixture_database"]
            for step in observed["steps"]:
                log = json.loads(read_storage_artifact(archive, step["log"]))
                receipt = json.loads(log["stdout"])
                require_fields("Public storage CLI", log, {"exit": 0})
                require_fields("Migration receipt", receipt, {
                    "source_schema_version": step["from"], "target_schema_version": step["to"],
                    "target_schema_sha256": step["schema"]["sha256"],
                    "preserved_tables_sha256": step["preservation_sha256"],
                    "source_database_unchanged": True, "installation_switched": False,
                })
                if (len(receipt["preserved_tables"]) != step["preserved_tables"]
                        or prior["sha256"] != step["source_sha256_before_after"]):
                    raise ValueError("The native receipt differs from the predecessor or retained table census")
                prior = step["output_database"]
                read_storage_artifact(archive, prior)
            for case, rejection in observed["rejections"].items():
                log = json.loads(read_storage_artifact(archive, rejection["log"]))
                if log["exit"] != 2 or rejection["reason"] not in log["stderr"]:
                    raise ValueError(f"Unexpected CLI rejection for {edition} {case}")


def analytics_route_bindings(source: bytes) -> set[tuple[str, str, str]]:
    bindings = set()
    for function in (node for node in ast.parse(source).body if isinstance(node, ast.AsyncFunctionDef)):
        for decorator in function.decorator_list:
            if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                    and isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == "router"):
                bindings.add((decorator.func.attr.upper(), ast.literal_eval(decorator.args[0]), function.name))
    return bindings


def verify_analytics_file_review(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / ANALYTICS_FILE_EVIDENCE).read_bytes())
    evidence = ANALYTICS_FILE_EVIDENCE.as_posix()
    reviewed = {row["id"]: row for row in json.loads((root / FILE_REVIEW).read_bytes())["files"]}
    ids = {row["id"] for row in report["files"]}
    same_ids("Analytics file evidence links", ids,
             (identity for identity, entry in entries.items() if evidence in entry["evidence"]))
    pinned = BASELINES["community"][1]
    require_fields("Analytics source review", report, {"tagged_community": pinned})
    for row in report["files"]:
        original_path = matrix[row["id"]]["path"]
        path = row["candidate_path"]
        require_fields(row["id"], row, {"baseline_blob": git("rev-parse", f"{pinned}:{original_path}").decode().strip(),
                                      "candidate_blob": git("rev-parse", f"HEAD:{path}").decode().strip()})
        require_fields(row["id"], reviewed[row["id"]], row)

    original = git("show", f"{pinned}:src/okto_pulse/community/api/analytics.py")
    candidate = git("show", "HEAD:src/pulse_lite/api/analytics.py")
    before, after = analytics_route_bindings(original), analytics_route_bindings(candidate)
    if after - before != {("GET", "/boards/{board_id}/analytics/metrics", "board_metrics")} or before - after:
        raise ValueError("Analytics source has a removed or unexpected route binding")
    require_fields("Analytics router", report["route_bindings"], {"retained": len(before), "added": 1})
    release = json.loads((root / INVENTORY / "r5-task-threshold-labels-verification.json").read_bytes())
    require_fields("Analytics installed wheel", report, {"wheel": release["wheel"], "product_commit": release["source_commit"]})
    observations = report["observations"]
    require_fields("Analytics runtime", observations, {"operator_agent_rows_match": True,
                   "restricted_boards": {"unassigned": {"detail": "Board not found"}, "missing": {"detail": "Board not found"}}})
    windows = observations["windows"]
    require_fields("Analytics UTC windows", windows, {"calendar_day_tasks": 2, "exclusive_midnight_tasks": 0,
                   "legacy_invalid_date_tasks": 2})
    statuses = observations["metric_statuses"]
    metric_names = {
        "overview", "funnel", "quality", "velocity", "coverage", "agents", "board_kg", "canonical_coverage",
        "flow_health", "spec_readiness", "policy_resource_readiness",
    }
    if set(statuses) != metric_names or set(statuses.values()) != {200}:
        raise ValueError("Installed Analytics metric coverage differs from the native catalog")
    fields = set(observations["inherited_obligation_fields"])
    decision = observations["decision_row"]
    if set(observations["requirement_row"]) != fields or set(decision) != fields or decision["state"] != "unavailable":
        raise ValueError("The installed metrics or canonical requirement shape differ from the review")
    history = json.loads((root / INVENTORY / "r5-decision-coverage-transport-verification.json").read_bytes())
    for path, digest in history["build"]["runtime_source_files_lf_sha256"].items():
        if sha256(git("show", f"HEAD:{path}")).hexdigest() != digest:
            raise ValueError(f"Historical verified Decision coverage evidence is stale for {path}")
    frontend = report["frontend"]
    if verify_artifacts and "qualified_replay" in report:
        verify_analytics_review_replay(root, report, release)
    elif verify_artifacts:
        raw = json.loads(verify_file(root, report["runtime"]).read_bytes())
        require_fields("Installed Analytics replay", raw, {"original_stores_used": False, "observations": observations})
        if raw["wheel"]["wheel_sha256"] != report["wheel"]["sha256"]:
            raise ValueError("The Analytics replay used another wheel")
        suites = ElementTree.parse(verify_file(root, frontend["junit"])).findall(".//testsuite")
        cases = [case for suite in suites for case in suite.findall("testcase")]
        if len(suites) != frontend["files"] or len(cases) != frontend["passed"] or any(
            child.tag in {"failure", "error", "skipped"} for case in cases for child in case
        ):
            raise ValueError("Analytics frontend results differ from the qualified source tests")
        negative = json.loads(verify_file(root, report["before_review_failure"]).read_bytes())
        expected_rejections = {row["candidate_path"] for row in report["files"]}
        if negative["exit_code"] != 1 or set(negative["diagnostic"].splitlines()[1:]) != expected_rejections:
            raise ValueError("The pre-review Analytics guard did not reject the recorded paths")
        for proof in (report["wheel"], report["runner"], report["serve_log"], frontend["log"]):
            verify_file(root, proof)
    return {"reviewed_files": len(ids), "retained_route_bindings": len(before), "agent_metrics": len(statuses),
            "frontend_tests": frontend["passed"]}


def verify_analytics_http_replay(root: Path, routes: dict, entries: dict, *, verify_artifacts: bool = False) -> dict:
    report = json.loads((root / ANALYTICS_HTTP_EVIDENCE).read_bytes())
    release = json.loads((root / INVENTORY / "r5-release-cross-surface-replay.json").read_bytes())
    candidate = release["current_installed_comparison"]
    require_fields("Analytics HTTP replay", report, {
        "tags": {edition: baseline[1] for edition, baseline in BASELINES.items()},
        "lite_wheel": candidate["wheel"], "lite_wheel_build_commit": candidate["source_commit"],
    })
    cases = report["cases"]
    if len({case["name"] for case in cases}) != len(cases) or any(
        not re.fullmatch(r"[0-9a-f]{64}", case[key])
        for case in cases for key in ("tagged_sha256", "lite_sha256")
    ):
        raise ValueError("Invalid Analytics HTTP case identifiers or fingerprints")
    replayed_reads = {case["operation"] for case in cases}
    matching_reads = {
        case["operation"] for case in cases
        if case["tagged_sha256"] == case["lite_sha256"] and case["status"] == 200
    }
    differing_reads = {
        case["operation"] for case in cases if case["tagged_sha256"] != case["lite_sha256"]
    }
    writes = set(report["flow_health_policy"]["operations"])
    if report["flow_health_policy"]["tagged"] != report["flow_health_policy"]["lite"]:
        raise ValueError("Analytics Flow Health replay has different policy outcomes")
    prefix = "api_routes:community:"
    same_ids("Analytics replayed reads and policy writes", (identity.removeprefix(prefix) for identity in routes
             if identity.startswith(prefix) and "/analytics/" in identity), replayed_reads | writes)
    controlled = report["controlled_kg"]
    kg_suffixes = ("kg", "kg-effectiveness", "kg/export", "kg-effectiveness/export")
    kg_operations = {f"GET:/api/v1/boards/{{board_id}}/analytics/{suffix}" for suffix in kg_suffixes}
    require_fields("Controlled KG replay", controlled, {
        "operations": sorted(kg_operations), "wheel_sha256": candidate["wheel"]["wheel_sha256"],
        "stages": ["empty", "active", "completed"], "success_cases": 12, "error_cases": 12,
        "cognitive_requests": 6,
    })
    if not kg_operations <= replayed_reads:
        raise ValueError("Controlled KG replay includes operations absent from the live Analytics replay")
    for suffix in kg_suffixes[:2]:
        require_fields(suffix, controlled["cognitive_paging"][suffix], {
            "route_pending_counts": [500, 1], "export_pending_total": 501,
            "export_pages": 2, "fixture_excluded_bugs": 1,
        })
    artifacts = controlled["artifacts"]
    same_ids("Controlled KG replay artifacts", ("tagged", "lite", "comparison"), artifacts)
    if any(not item["path"] or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) for item in artifacts.values()):
        raise ValueError("Malformed controlled KG replay artifact reference")
    if verify_artifacts:
        raw = {key: json.loads(verify_file(root, item).read_bytes()) for key, item in artifacts.items()}
        require_fields("Controlled KG statistics", raw["comparison"], {
            key: controlled[key] for key in ("wheel_sha256", "stages", "success_cases", "error_cases",
                                             "cognitive_requests", "cognitive_paging")
        })
        if raw["tagged"]["observations"] != raw["lite"]["observations"]:
            raise ValueError("Controlled KG observations differ across editions")
        observations = raw["lite"]["observations"]
        for stage in controlled["stages"]:
            same_ids(f"Controlled KG responses for {stage}", kg_suffixes, observations[stage])
        if len(observations["errors"]) != controlled["error_cases"]:
            raise ValueError("Controlled KG error count differs from the replay")
        require_fields("Controlled KG paging observations", observations, {
            "cognitive_paging": controlled["cognitive_paging"],
        })
    qualified = (matching_reads - differing_reads) | writes | kg_operations
    require_fields("Analytics behavior classifications", report, {
        "linked_successful_operations": sorted(qualified), "remaining_differences": sorted(differing_reads),
    })
    expected_links = {prefix + operation for operation in qualified}
    links = {identity for identity, row in entries.items() if ANALYTICS_HTTP_EVIDENCE.as_posix() in row["evidence"]}
    same_ids("Analytics HTTP replay links", expected_links, links)
    return {
        "read_operations": len(replayed_reads),
        "read_cases": len(cases),
        "matched_read_cases": sum(case["tagged_sha256"] == case["lite_sha256"] for case in cases),
        "controlled_kg_read_cases": controlled["success_cases"] + controlled["error_cases"] + controlled["cognitive_requests"],
        "linked_operations": len(links),
    }


def stage_knowledge_hash(record: dict) -> str:
    fields = ("id", "title", "description", "content", "mime_type")
    body = json.dumps({key: record[key] for key in fields}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(body.encode()).hexdigest()


def normalize_generated_rest_values(raw: dict, generated_ids: dict) -> dict:
    def normalize(value, field=""):
        if isinstance(value, dict):
            return {key: normalize(child, key) for key, child in value.items()}
        if isinstance(value, list):
            return [normalize(child, field) for child in value]
        if isinstance(value, str):
            if field in {"created_at", "updated_at", "asked_at", "answered_at"}:
                timestamp = datetime.fromisoformat(value)
                return {"generated_timestamp": True, "aware": timestamp.utcoffset() is not None}
            for identifier, label in generated_ids.items():
                value = value.replace(identifier, f"<{label}>")
        return value

    return {name: normalize(case) for name, case in raw.items() if case["route"] is not None}


def stage_rest_cases(raw: dict, generated_ids: dict) -> dict:
    """Check UUID-dependent Knowledge hashes before comparing them across editions."""
    normalized = normalize_generated_rest_values(raw, generated_ids)
    cases = {}
    for name, original in raw.items():
        if original["route"] is None:
            continue
        case = normalized[name]
        body, original_body = case["body"], original["body"]
        if original["status"] in {200, 201} and "/knowledge" in original["route"] and original_body:
            if isinstance(original_body, list):
                item, = original_body
                normalized_item, = body
                detail_name = name.replace(".knowledge.list", ".knowledge.detail")
                detail = raw[detail_name]["body"]
                if any(item[key] != detail[key] for key in ("id", "title", "description", "mime_type", "content_hash")):
                    raise ValueError(f"Knowledge summary differs from detail: {name}")
                envelope = {**item, "content": detail["content"]}
                normalized_envelope = {**normalized_item, "content": normalized[detail_name]["body"]["content"]}
                target = normalized_item
            else:
                envelope, normalized_envelope, target = original_body, body, body
            if envelope["content_hash"] != stage_knowledge_hash(envelope):
                raise ValueError(f"Knowledge hash differs from the canonical envelope: {name}")
            substituted_hash = stage_knowledge_hash(normalized_envelope)
            body = [{**target, "content_hash": substituted_hash}] if isinstance(body, list) else {
                **target, "content_hash": substituted_hash,
            }
        serialized = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        cases[name] = {
            "operation": f"{case['method']}:{case['route']}", "status": case["status"],
            "body_sha256": sha256(serialized.encode()).hexdigest(),
        }
    return cases


def verify_fresh_stage_rest(root: Path, report: dict, cases: dict) -> None:
    fresh = report["qualified_replay"]
    verify_file(root, fresh["runner"])
    lite_wheel = {"path": fresh["lite_wheel"], "sha256": report["wheel_sha256"]}
    cohorts = {"tagged": list(report["tagged_wheels"].values()), "lite": [lite_wheel]}
    same_ids("Installed Stage REST editions", cohorts, fresh["observations"])
    expected = {name: (case["operation"], case["status"]) for name, case in cases.items()}
    observed = {}
    for edition, wheels in cohorts.items():
        artifacts = fresh["observations"][edition]
        raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
        generated_ids = json.loads(verify_file(root, artifacts["generated_identifiers"]).read_bytes())
        installed = []
        for proof in wheels:
            with ZipFile(verify_file(root, proof)) as wheel:
                members = sum(not member.is_dir() and not member.filename.endswith(".dist-info/RECORD")
                              for member in wheel.infolist())
                installed.append({"wheel_sha256": proof["sha256"], "package_members": members})
        require_fields(f"Installed Stage REST runtime for {edition}",
                       json.loads(verify_file(root, artifacts["runtime"]).read_bytes()), {
                           "edition": edition, "installed": installed, "original_stores_used": False,
                           "sqlite_integrity": "ok",
                       })
        fingerprints = stage_rest_cases(raw, generated_ids)
        observed[edition] = fingerprints
        if {name: (case["operation"], case["status"]) for name, case in fingerprints.items()} != expected:
            raise ValueError(f"Installed Stage REST coverage changed in {edition}")
        requests = normalize_generated_rest_values(raw, generated_ids)
        for name, case in requests.items():
            stage, role, *_ = name.split(".")
            parent_type = stage.removesuffix("s")
            parent_role = "peer" if role == "peer" else "main"
            parent = "missing_parent" if ".missing_parent" in name else f"{parent_type}_{parent_role}"
            knowledge_role = "peer" if ".wrong_parent" in name else parent_role
            request = (case["route"].removeprefix("/api/v1")
                       .replace(f"{{{parent_type}_id}}", f"<{parent}>")
                       .replace("{knowledge_id}", f"<{parent_type}_{knowledge_role}_knowledge>"))
            if case["request_path"] != request:
                raise ValueError(f"Stage REST sent a different request in {edition}: {name}")
            if name.endswith(".restart") and raw[name] != raw[name.removesuffix(".restart")]:
                raise ValueError(f"Stage REST response changed after restarting {edition}: {name}")
    if observed["tagged"] != observed["lite"]:
        differences = [name for name in cases if observed["tagged"][name] != observed["lite"][name]]
        raise ValueError(f"Installed Stage REST responses differ across editions: {differences}")


def verify_stage_rest_replay(root: Path, routes: dict, entries: dict, *, verify_artifacts: bool = False) -> dict:
    report = json.loads((root / STAGE_REST_EVIDENCE).read_bytes())
    keyboard = json.loads((root / DESIGN_SYSTEM_KEYBOARD_EVIDENCE).read_bytes())
    require_fields("Stage REST replay", report, {
        "tags": {edition: baseline[1] for edition, baseline in BASELINES.items()},
        "wheel_source_commit": keyboard["source_commit"],
        "wheel_sha256": keyboard["candidate_installed"]["wheel_sha256"],
    })
    cases = report["cases"]
    prefix = "api_routes:community:"
    expected_operations = {
        f"{method}:/api/v1/{stage}/{{{parent}_id}}/{suffix}"
        for stage, parent in (("ideations", "ideation"), ("refinements", "refinement"), ("specs", "spec"))
        for method, suffix in (("GET", "knowledge"), ("GET", "knowledge/{knowledge_id}"),
                               ("GET", "qa"), ("POST", "knowledge"), ("POST", "qa"))
    }
    same_ids("Stage REST operations", expected_operations, {case["operation"] for case in cases.values()})
    expected_links = {prefix + operation for operation in expected_operations}
    if not expected_links <= routes.keys():
        raise ValueError("Stage REST replay contains an operation absent from the pinned inventory")
    same_ids("Stage REST coverage links", expected_links, (
        identity for identity, row in entries.items() if STAGE_REST_EVIDENCE.as_posix() in row["evidence"]
    ))
    statuses = Counter(case["status"] for case in cases.values())
    if statuses != {200: 48, 201: 12, 404: 12}:
        raise ValueError("Stage REST replay must witness successful, empty and parent-scoped responses")
    for name, case in cases.items():
        digest = case["body_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Malformed Stage REST digest for {name}")
        if name.endswith(".restart") and case != cases[name.removesuffix(".restart")]:
            raise ValueError(f"Stage REST changed after restart: {name}")
    restarts = sum(name.endswith(".restart") for name in cases)
    if restarts != 18:
        raise ValueError("Stage REST replay must reopen all populated reads")
    same_ids("Stage REST editions", ("tagged", "lite"), report["observations"])
    same_ids("Stage REST baseline wheels", BASELINES, report["tagged_wheels"])
    if verify_artifacts and "qualified_replay" in report:
        verify_fresh_stage_rest(root, report, cases)
    elif verify_artifacts:
        verify_file(root, report["observation_runner"])
        for proof in report["tagged_wheels"].values():
            verify_file(root, proof)
        for edition, artifacts in report["observations"].items():
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            generated_ids = json.loads(verify_file(root, artifacts["generated_identifiers"]).read_bytes())
            if stage_rest_cases(raw, generated_ids) != cases:
                raise ValueError(f"Stage REST response fingerprints differ in {edition}")
            for name in cases:
                if name.endswith(".restart") and raw[name] != raw[name.removesuffix(".restart")]:
                    raise ValueError(f"Stage REST response changed after restarting {edition}: {name}")
    return {"operations": len(expected_links), "cases": len(cases), "restart_reads_per_edition": restarts}


def verify_board_stage_pagination(root: Path, routes: dict, entries: dict, *, verify_artifacts: bool = False) -> dict:
    evidence = BOARD_STAGE_PAGINATION_EVIDENCE.as_posix()
    report = json.loads((root / evidence).read_bytes())
    candidate = json.loads((root / KG_HEALTH_PARITY_EVIDENCE).read_bytes())
    require_fields("Board pagination wheel", report, {
        "tags": {edition: pin[1] for edition, pin in BASELINES.items()},
        "lite_source_commit": candidate["candidate_commit"],
        "lite_wheel": {"path": candidate["wheel"]["path"], "sha256": candidate["wheel"]["wheel_sha256"]},
    })
    expected_routes = {
        f"/api/v1/boards/{{board_id}}/{suffix}"
        for suffix in ("ideations", "refinements", "specs", "cards", "ideations/lookup", "specs/lookup", "columns")
    } | {"/api/v1/ideations/{ideation_id}/refinements"}
    cases = report["cases"]
    same_ids("Board pagination replayed routes", expected_routes, {case["route"] for case in cases.values()})
    links = {f"api_routes:community:GET:{route}" for route in expected_routes}
    if not links <= routes.keys():
        raise ValueError("Board pagination encountered an operation outside the pinned inventory")
    same_ids("Board pagination coverage", links, (
        key for key, row in entries.items() if evidence in row["evidence"]
    ))
    counts = Counter(str(case["status"]) for case in cases.values())
    require_fields("Board pagination statuses", report, {"observed_statuses": {"200": 51, "400": 3, "404": 5}})
    if counts != report["observed_statuses"]:
        raise ValueError("Board pagination response counts differ from the exercised cases")
    restarts = {name for name in cases if name.endswith(".restart")}
    if len(restarts) != 13 or any(cases[name] != cases[name.removesuffix(".restart")] for name in restarts):
        raise ValueError("Board pagination replay must repeat 13 unchanged reads across restart")
    require_fields("Board pagination gap count", report["coverage"], {
        "initial_contract_only": 182, "remaining_contract_only": 174, "linked_operations": sorted(links),
    })
    same_ids("Board pagination replayed editions", ("tagged", "lite"), report["raw_artifacts"])
    if verify_artifacts:
        for artifact in (report["lite_wheel"], report["runner"], report["launcher"], *report["tagged_wheels"].values()):
            verify_file(root, artifact)
        fresh = report.get("qualified_replay")
        raw_artifacts = report["raw_artifacts"]
        if fresh:
            runtime = json.loads(verify_file(root, fresh["runtime"]).read_bytes())
            require_fields("Installed Board pagination packages", runtime, {
                "tagged": installed_members(root, report["tagged_wheels"].values()),
                "lite": installed_members(root, (report["lite_wheel"],)),
            })
            raw_artifacts = fresh["raw_artifacts"]
            same_ids("Board pagination rerun editions", report["raw_artifacts"], raw_artifacts)
        for edition, proof in raw_artifacts.items():
            raw = json.loads(verify_file(root, proof["raw"]).read_bytes())
            ids = json.loads(verify_file(root, proof["ids"]).read_bytes())
            observations = normalize_generated_rest_values(raw, ids)
            same_ids(edition, cases, observations)
            for name, observation in observations.items():
                body = json.dumps(observation["body"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                require_fields(f"{edition} {name}", cases[name], {
                    "route": observation["route"], "status": observation["status"], "body_sha256": sha256(body.encode()).hexdigest(),
                })
            if any(raw[name] != raw[name.removesuffix(".restart")] for name in restarts):
                raise ValueError(f"Native response changed after restart in {edition}")
    return {"operations": len(links), "cases": len(cases), "restart_reads_per_edition": len(restarts)}


def verify_stage_qa_mutation(root: Path, routes: dict, entries: dict, *, verify_artifacts: bool = False) -> dict:
    evidence = STAGE_QA_MUTATION_EVIDENCE.as_posix()
    report = json.loads((root / evidence).read_bytes())
    previous = json.loads((root / BOARD_STAGE_PAGINATION_EVIDENCE).read_bytes())
    require_fields("Stage Q&A runtime", report, {
        field: previous[field] for field in ("tags", "tagged_wheels", "lite_wheel", "lite_source_commit")
    })
    cases = report["common_cases"]
    statuses = {"200": 39, "204": 6, "404": 23, "422": 3}
    require_fields("Stage Q&A statuses", report, {"common_statuses": statuses})
    if Counter(str(case["status"]) for case in cases.values()) != statuses:
        raise ValueError("The Stage Q&A cases omit replies, deletions or refused writes")
    restarts = {name for name in cases if name.endswith(".restart")}
    if len(restarts) != 17 or any(cases[name] != cases[name.removesuffix(".restart")] for name in restarts):
        raise ValueError("Stage Q&A replay must repeat 17 writes' readbacks across process restart")
    ids = {f"api_routes:community:{case['operation']}" for case in cases.values()}
    if len(ids) != 22 or not ids <= routes.keys():
        raise ValueError("Stage Q&A replay contains an operation outside the pinned inventory")
    same_ids("Stage Q&A coverage links", ids, (
        identity for identity, row in entries.items() if evidence in row["evidence"]
    ))
    coverage = report["coverage"]
    require_fields("Stage Q&A coverage counts", coverage, {
        "linked_operations": sorted(ids), "initial_contract_only_total": 174, "remaining_contract_only_total": 167,
    })
    newly_qualified = set(coverage["previously_contract_only"])
    if len(newly_qualified) != 7 or not newly_qualified <= ids:
        raise ValueError("Stage Q&A has incomplete bindings to the previously contract-only routes")
    editions = ("tagged", "lite")
    same_ids("Stage Q&A observed editions", editions, report["artifact_inputs"])
    same_ids("Stage Q&A policy editions", editions, report["r02_observed"])
    stages = ("ideations", "refinements", "specs")
    fresh = report.get("qualified_replay")
    observed = {}
    for edition in editions:
        tagged = edition == "tagged"
        expected = {
            "status": 403 if tagged else 200, "stored_legacy_flag": False,
            "error_reason": "self_answering_not_allowed" if tagged else None,
            "recorded_answer": None if tagged else "Same author and responder.", "same_author": not tagged,
        }
        require_fields(f"Stage Q&A R02 outcomes in {edition}", report["r02_observed"][edition], {
            stage: expected for stage in stages
        })
        if verify_artifacts:
            artifacts = (fresh["observations"] if fresh else report["artifact_inputs"])[edition]
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            generated_ids = json.loads(verify_file(root, artifacts["ids"]).read_bytes())
            fingerprints = stage_rest_cases({key: value for key, value in raw.items() if not key.endswith(".policy_answer")},
                                            generated_ids)
            if fresh:
                observe_fresh_stage_qa(root, report, edition, artifacts, raw, fingerprints, cases)
                observed[edition] = fingerprints
            else:
                initial = json.loads(verify_file(root, artifacts["initial_title_observation"]).read_bytes())
                if initial["ideations.title.patch"] != raw["ideations.title.patch"]:
                    raise ValueError("Stage Q&A title change does not match the saved edit")
                if fingerprints != cases:
                    raise ValueError(f"Stage Q&A response fingerprints differ in {edition}")
            if any(raw[name] != raw[name.removesuffix(".restart")] for name in restarts):
                raise ValueError(f"Stage Q&A response changed after restart in {edition}")
            flag = raw["disable_self_answering"]["body"]["settings"]["allow_agent_self_answering"]
            for stage in stages:
                action = raw[f"{stage}.policy_answer"]
                stored, = raw[f"{stage}.policy_read"]["body"]
                question = raw[f"{stage}.policy_question"]["body"]
                require_fields(f"{edition} {stage} R02 replay", {
                    "status": action["status"], "stored_legacy_flag": flag,
                    "error_reason": action["body"].get("detail", {}).get("reason"),
                    "recorded_answer": stored["answer"], "same_author": stored["answered_by"] == question["asked_by"],
                }, expected)
    tests = report["source_tests"]
    if verify_artifacts:
        if fresh:
            if observed["tagged"] != observed["lite"]:
                raise ValueError("Fresh Stage Q&A fingerprints differ across editions")
            verify_file(root, fresh["runner"])
            verify_fresh_stage_qa_tests(root, report, fresh["tests"])
            tests = {**fresh["tests"], "passed": tests["passed"]}
        else:
            verify_file(root, report["runner"])
            verify_file(root, report["launcher"])
        for item in (report["lite_wheel"], *report["tagged_wheels"].values(), tests["log"]):
            verify_file(root, item)
        results = observe_junit(verify_file(root, tests["junit"]))
        if (len(results) != tests["passed"] or any(outcome != ["passed"] for outcome in results.values())
                or verify_file(root, tests["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError("Stage Q&A source regression outcomes do not match the result")
    return {"operations": len(ids), "matched_cases": len(cases), "authorized_r02_cases": len(stages),
            "restart_reads_per_edition": len(restarts), "source_passes": tests["passed"]}


def observe_fresh_stage_qa(root, report, edition, artifacts, raw, fingerprints, cases):
    expected = {name: (case["operation"], case["status"]) for name, case in cases.items()}
    actual = {name: (case["operation"], case["status"]) for name, case in fingerprints.items()}
    same_ids(f"Stage Q&A case outcomes in {edition}", expected.items(), actual.items())
    for name in cases:
        route = raw[name]["route"].removeprefix("/api/v1")
        pattern = re.sub(r"\\\{[a-z_]+\\\}", r"[0-9a-f-]{36}", re.escape(route))
        if not re.fullmatch(pattern, raw[name]["request_path"]):
            raise ValueError(f"Stage Q&A sent a different request in {edition}: {name}")
    wheels = report["tagged_wheels"].values() if edition == "tagged" else (report["lite_wheel"],)
    installed = []
    for proof in wheels:
        with ZipFile(verify_file(root, proof)) as wheel:
            installed.append({"wheel_sha256": proof["sha256"], "package_members": sum(
                not member.is_dir() and not member.filename.endswith(".dist-info/RECORD") for member in wheel.infolist()
            )})
    require_fields(f"Installed Stage Q&A runtime for {edition}",
                   json.loads(verify_file(root, artifacts["runtime"]).read_bytes()), {
                       "edition": edition, "installed": installed, "original_stores_used": False,
                       "sqlite_integrity": "ok",
                   })
    for stage in ("ideations", "refinements"):
        patch = raw[f"{stage}.title.patch"]["body"]
        events = raw[f"{stage}.title.history"]["body"]
        if not any(change == {"field": "title", "old": f"{stage.removesuffix('s').title()} main", "new": patch["title"]}
                   for event in events for change in event.get("changes") or []):
            raise ValueError(f"Stage Q&A title change is missing from history in {edition}: {stage}")


def verify_fresh_stage_qa_tests(root, report, tests):
    selection = json.loads(verify_file(root, tests["selection"]).read_bytes())
    commit = report["lite_source_commit"]
    require_fields("Stage Q&A source test revision", selection, {"source_commit": commit})
    harness = (root / "inventory/evidence/gate-matrix/core-installed-conftest.py").read_bytes().replace(b"\r\n", b"\n")
    if sha256(harness).hexdigest() != selection["installed_harness_sha256_lf"]:
        raise ValueError("Stage Q&A installed test harness changed")
    same_ids("Stage Q&A source test files", selection["inputs"], (node.partition("::")[0] for node in selection["selectors"]))
    for path, item in selection["inputs"].items():
        blob = git("rev-parse", f"{commit}:{path}").decode().strip()
        source = git("cat-file", "blob", blob).replace(b"\r\n", b"\n")
        require_fields(f"Stage Q&A test source {path}", item, {"git_blob": blob, "sha256_lf": sha256(source).hexdigest()})
    results = observe_junit(verify_file(root, tests["junit"]))
    same_ids("Stage Q&A executed tests", (junit_identity(node) for node in selection["selectors"]),
             ((module, name.partition("[")[0]) for module, name in results))


def verify_story_page_order(raw: dict, *, expect_ties: bool) -> None:
    pages = {
        name: case["body"]["items"]
        for name, case in raw.items()
        if (case["method"], case["route"], case["status"]) == ("GET", "/api/v1/boards/{board_id}/stories", 200)
    }
    full = pages["story.list.default"]
    timestamps = {story["updated_at"] for story in full}
    if len(pages) != 14 or (len(timestamps) < len(full)) != expect_ties:
        raise ValueError("Story page evidence must include the intended timestamp ordering scenario")
    for name, items in pages.items():
        order = [(datetime.fromisoformat(story["updated_at"]), story["id"]) for story in items]
        if order != sorted(order, reverse=True):
            raise ValueError(f"Story page did not preserve updated_at then ID order: {name}")
    if pages["story.list.offset"] != full[1:]:
        raise ValueError("Story offset did not preserve the ordered window")


def story_intake_fingerprints(raw: dict, generated_ids: dict) -> dict:
    observations = dict(raw)
    for name, case in raw.items():
        body = case["body"]
        if (case["method"], case["route"], case["status"]) != ("GET", "/api/v1/boards/{board_id}/stories", 200):
            continue
        # The native UUID order is checked separately. Take corresponding fixture roles
        # for equivalent records updated together by Topic merge.
        items = [item for _, rows in groupby(body["items"], key=lambda item: item["updated_at"])
                 for item in sorted(rows, key=lambda item: generated_ids[item["id"]])]
        observations[name] = {**case, "body": {**body, "items": items}}
    return stage_rest_cases(observations, generated_ids)


def verify_fresh_story_intake(root, report, cases, restarts):
    replay = report["qualified_replay"]
    verify_file(root, replay["runner"])
    verify_file(root, replay["restart_runner"])
    wheels = {"tagged": list(report["tagged_wheels"].values()), "lite": [report["lite_wheel"]]}
    same_ids("Story Intake replay editions", wheels, replay["observations"])
    expected = {name: (case["operation"], case["status"]) for name, case in cases.items()}
    fingerprints = {}
    for edition, packages in wheels.items():
        installed = []
        for proof in packages:
            with ZipFile(verify_file(root, proof)) as wheel:
                members = sum(not member.is_dir() and not member.filename.endswith(".dist-info/RECORD")
                              for member in wheel.infolist())
                installed.append({"wheel_sha256": proof["sha256"], "package_members": members})
        both_modes = replay["observations"][edition]
        same_ids(f"Story Intake fixture modes for {edition}", ("chronological", "ties"), both_modes)
        for mode, artifacts in both_modes.items():
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            ids = json.loads(verify_file(root, artifacts["ids"]).read_bytes())
            runtime = json.loads(verify_file(root, artifacts["runtime"]).read_bytes())
            require_fields(f"Story Intake installed runtime for {edition} {mode}", runtime, {
                "edition": edition, "ties": mode == "ties", "installed": installed,
                "original_stores_used": False, "sqlite_integrity": "ok",
            })
            verify_story_shutdown_logs(root, artifacts["shutdown_logs"], runtime["shutdowns"])
            verify_story_page_order(raw, expect_ties=mode == "ties")
            observed = story_intake_fingerprints(raw, ids)
            if {name: (case["operation"], case["status"]) for name, case in observed.items()} != expected:
                raise ValueError(f"Story Intake case coverage changed in {edition} {mode}")
            if any(raw[name] != raw[name.removesuffix(".restart")] for name in restarts):
                raise ValueError(f"Story Intake response changed after restart in {edition} {mode}")
            for name in cases:
                row = raw[name]
                route = row["route"].removeprefix("/api/v1")
                pattern = re.sub(r"\\\{[a-z_]+\\\}", r"[0-9a-f-]{36}", re.escape(route))
                if not re.fullmatch(pattern, row["request_path"].partition("?")[0]):
                    raise ValueError(f"Story Intake sent a different request in {edition} {mode}: {name}")
            if mode == "chronological":
                fingerprints[edition] = observed
    if fingerprints["tagged"] != fingerprints["lite"]:
        differing = [name for name in cases if fingerprints["tagged"][name] != fingerprints["lite"][name]]
        raise ValueError(f"Installed Story Intake responses differ across editions: {differing}")
    verify_fresh_story_intake_tests(root, report, replay["tests"])


def verify_story_shutdown_logs(root, logs, recorded):
    same_ids("Story Intake recorded shutdown phases", ("initial", "restart"), logs)
    same_ids("Story Intake runtime shutdown phases", logs, recorded)
    for phase, proof in logs.items():
        output = verify_file(root, proof).read_text(encoding="utf-8")
        if recorded[phase] == "settled_after_deadline":
            markers = ("community.shutdown.settled_after_failed_deadline families=event_dispatcher errors=0",
                       "Shutdown deadline failed; retained work subsequently settled.")
        elif recorded[phase] == "clean":
            markers = ("Application shutdown complete.", "kg.shutdown.graphs_closed")
            if "stop_failed" in output:
                raise ValueError(f"Story Intake misclassified the {phase} shutdown")
        else:
            raise ValueError(f"Story Intake unknown outcome for the {phase} shutdown")
        if any(marker not in output for marker in markers):
            raise ValueError(f"Story Intake incomplete shutdown evidence for {phase}")


def verify_fresh_story_intake_tests(root, report, tests):
    selection = json.loads(verify_file(root, tests["selection"]).read_bytes())
    commit = report["lite_source_commit"]
    require_fields("Story Intake source test revision", selection, {"source_commit": commit})
    harness = (root / "inventory/evidence/gate-matrix/core-installed-conftest.py").read_bytes().replace(b"\r\n", b"\n")
    if sha256(harness).hexdigest() != selection["installed_harness_sha256_lf"]:
        raise ValueError("Story Intake installed test harness changed")
    suites = selection["suites"]
    same_ids("Story Intake test suites", ("core", "community"), tests["runs"])
    same_ids("Story Intake source suite files", selection["inputs"], (path for paths in suites.values() for path in paths))
    for path, item in selection["inputs"].items():
        blob = git("rev-parse", f"{commit}:{path}").decode().strip()
        source = git("cat-file", "blob", blob).replace(b"\r\n", b"\n")
        require_fields(f"Story Intake test source {path}", item, {"git_blob": blob, "sha256_lf": sha256(source).hexdigest()})
    pass_count = 0
    for suite, artifacts in tests["runs"].items():
        verify_file(root, artifacts["log"])
        results = observe_junit(verify_file(root, artifacts["junit"]))
        same_ids(f"Story Intake executed test suites for {suite}", (junit_identity(path)[0] for path in suites[suite]),
                 (module for module, _ in results))
        if (any(outcome != ["passed"] for outcome in results.values())
                or verify_file(root, artifacts["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError(f"Story Intake source regression outcomes differ for {suite}")
        pass_count += len(results)
    if pass_count != tests["passed"]:
        raise ValueError("Story Intake source result count differs from the qualified replay")


def verify_story_intake_replay(root: Path, routes: dict, entries: dict, *, verify_artifacts: bool = False) -> dict:
    evidence = STORY_INTAKE_EVIDENCE.as_posix()
    report = json.loads((root / evidence).read_bytes())
    keyboard = json.loads((root / SPEC_VALIDATION_KEYBOARD_EVIDENCE).read_bytes())
    previous = json.loads((root / STAGE_QA_MUTATION_EVIDENCE).read_bytes())
    require_fields("Story intake wheel provenance", report, {
        "tags": previous["tags"], "tagged_wheels": previous["tagged_wheels"],
        "lite_source_commit": keyboard["source_commit"], "lite_wheel": keyboard["wheels"]["after"],
    })
    cases = report["cases"]
    links = {f"api_routes:community:{case['operation']}" for case in cases.values()}
    if len(links) != 15 or not links <= routes.keys():
        raise ValueError("Story intake does not cover the 15 pinned operations")
    same_ids("Story intake coverage links", links, (
        identity for identity, row in entries.items() if evidence in row["evidence"]
    ))
    coverage = report["coverage"]
    require_fields("Story intake route counts", coverage, {
        "linked_operations": sorted(links), "initial_contract_only_total": 167, "remaining_contract_only_total": 157,
    })
    newly_qualified = set(coverage["previously_contract_only"])
    if len(newly_qualified) != 10 or not newly_qualified <= links:
        raise ValueError("Story intake must qualify ten previously contract-only operations")
    require_fields("Story intake observed statuses", report, {
        "statuses": dict(Counter(str(case["status"]) for case in cases.values())),
    })
    for name, status in {
        "story.move.forward.ready": 200, "story.link.batch_scope": 404, "story.link.batch_rollback": 200,
        "story.link.reverse": 200, "story.link.duplicate": 400, "story.convert.create": 200,
        "story.convert.reuse": 200, "story.archive": 200, "story.restore": 200,
        "topic.delete.nonempty": 409, "topic.merge": 200,
    }.items():
        require_fields(name, cases[name], {"status": status})
    restarts = {name for name in cases if name.endswith(".restart")}
    if len(restarts) != 9 or any(cases[name] != cases[name.removesuffix(".restart")] for name in restarts):
        raise ValueError("Story intake must repeat nine unchanged readbacks across restart")
    same_ids("Story intake editions", ("tagged", "lite"), report["observations"])
    same_ids("Story ordering tie editions", report["observations"], report["tie_observations"])
    tests = report["source_tests"]
    if verify_artifacts and "qualified_replay" in report:
        verify_fresh_story_intake(root, report, cases, restarts)
    elif verify_artifacts:
        for item in (report["runner"], report["tie_runner"], report["launcher"], report["runtime_helper"], report["lite_wheel"],
                     *report["tagged_wheels"].values()):
            verify_file(root, item)
        for edition, artifacts in report["observations"].items():
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            ids = json.loads(verify_file(root, artifacts["ids"]).read_bytes())
            tied = json.loads(verify_file(root, report["tie_observations"][edition]).read_bytes())
            verify_story_page_order(raw, expect_ties=False)
            verify_story_page_order(tied, expect_ties=True)
            if stage_rest_cases(raw, ids) != cases:
                raise ValueError(f"Story intake response fingerprints differ in {edition}")
            if any(raw[name] != raw[name.removesuffix(".restart")] for name in restarts):
                raise ValueError(f"Story intake response changed after restart in {edition}")
        results = observe_junit(verify_file(root, tests["junit"]))
        if len(results) != tests["passed"] or any(outcome != ["passed"] for outcome in results.values()):
            raise ValueError("Story intake source regression outcomes differ from the recorded results")
    return {"operations": len(links), "cases": len(cases), "newly_qualified_operations": len(newly_qualified),
            "restart_reads_per_edition": len(restarts), "source_passes": tests["passed"]}


def verify_kg_worker_runtime_replay(root: Path, replay: dict, analytics: dict) -> None:
    for runner in replay["runners"]:
        verify_file(root, runner)
    installed = json.loads(verify_file(root, replay["runtime"]).read_bytes())
    lite = analytics["lite_wheel"]
    require_fields("KG worker installed packages", installed, {
        "tagged": installed_members(root, analytics["tag_wheels"]),
        "lite": installed_members(root, ({"path": lite["path"], "sha256": lite["wheel_sha256"]},)),
    })
    editions = {"tagged": "baseline", "lite": "lite"}
    same_ids("KG worker restart editions", editions, replay["observations"])
    for edition, label in editions.items():
        proof = replay["observations"][edition]
        raw = json.loads(verify_file(root, proof["capture"]).read_bytes())
        seed = json.loads(verify_file(root, proof["seed"]).read_bytes())
        require_fields(edition, raw, {"edition": label, "input_db_sha256": proof["unchanged_input_db_sha256"]})
        before, after = raw["before"], raw["after_graceful_shutdown"]
        if before["board_id"] != after["board_id"] or seed["resources"]["board_id"] != before["board_id"]:
            raise ValueError(f"KG worker restart changed the fixture Board for {edition}")
        claim = raw["claim"]
        created, sampled, expiry, restarted = (
            datetime.fromisoformat(claim[key]) for key in
            ("created_at", "sampled_at", "expired_at", "restart_started_at")
        )
        claimed, = (row for row in before["queue"] if row["status"] == "claimed")
        expiry_in_store = datetime.fromisoformat(claimed["claim_timeout_at"]).replace(tzinfo=timezone.utc)
        created_in_store = datetime.fromisoformat(claimed["claimed_at"]).replace(tzinfo=timezone.utc)
        if not (created == created_in_store <= sampled < expiry_in_store == expiry < restarted):
            raise ValueError(f"The {edition} CLI did not restart after an observed claim expired")
        if Counter(row["status"] for row in before["queue"]) != {"pending": 2, "claimed": 1} or before["outbox"]:
            raise ValueError(f"Missing native pending work before the {edition} restart")
        event_types = Counter(row["event_type"] for row in after["outbox"])
        if after["queue"] or after["dead_letters"] or event_types != {"consolidation_committed": 4}:
            raise ValueError(f"Worker recovery left unsettled work or lost events in {edition}")
        if any(not row["processed"] or row["error_code"] for row in after["outbox"]):
            raise ValueError(f"The restarted {edition} worker did not acknowledge all outbox events")
        live = raw["replay"]
        require_fields(edition, live, {
            "active_items_at_last_sqlite_sample": 0, "unprocessed_outbox_at_last_sqlite_sample": 0,
        })
        same_ids(f"{edition} recovery Analytics reports",
                 ("kg", "kg-effectiveness", "kg/export", "kg-effectiveness/export"), live["reports"])
        if live["activation_http"][-1] != 200 or any(result["status"] != 200 for result in live["reports"].values()):
            raise ValueError(f"The {edition} Board did not serve Analytics after recovery")


def verify_kg_worker_recovery(root: Path, entries: dict, *, verify_artifacts: bool = False) -> dict:
    report = json.loads((root / KG_WORKER_RECOVERY_EVIDENCE).read_bytes())
    analytics = json.loads((root / ANALYTICS_HTTP_EVIDENCE).read_bytes())
    require_fields("KG worker recovery provenance", report, {
        "tags": analytics["tags"], "wheel_sha256": analytics["lite_wheel"]["wheel_sha256"],
        "wheel_source_commit": analytics["lite_wheel_build_commit"],
    })
    evidence = KG_WORKER_RECOVERY_EVIDENCE.as_posix()
    require_fields("Analytics worker recovery link", analytics["kg_observations"], {"worker_recovery_replay": evidence})
    timing = [datetime.fromisoformat(report[field]) for field in
              ("earlier_tagged_sample_utc", "tagged_claim_expiry_utc", "restart_started_utc")]
    if not timing[0] < timing[1] < timing[2]:
        raise ValueError("The tagged restart must follow the earlier active claim's expiry")

    sources = report["runner_source_verification"]
    proofs = indexed_csv(root, Path(SOURCE_PROOFS))
    expected = {"api_routes:community:POST:/api/v1/boards/{board_id}/runtime/activate"}
    for item in sources:
        suffix = item["edition"] + ":" + item["tag_path"]
        require_fields(suffix, proofs["files:" + suffix], {
            "baseline_blob": item["tag_git_blob"], "candidate_blob": item["wheel_source_git_blob"],
            "candidate_path": item["wheel_source_path"],
        })
        expected.update(("files:" + suffix, "architecture:" + suffix))
    same_ids("KG worker recovery evidence links", expected, report["coverage_ids"])
    same_ids("KG worker recovery coverage entries", expected, {
        identity for identity, entry in entries.items() if evidence in entry["evidence"]
    })

    runtime = report["runtime"]
    for edition, initial_queue in (("tagged", 3), ("lite", 0)):
        require_fields(edition, runtime[edition], {
            "initial_queue": initial_queue, "final_queue": 0, "acknowledged_outbox": 3, "dead_letters": 0,
        })
    if verify_artifacts:
        fresh = report.get("qualified_source_regressions")
        suites = report["source_regressions"]
        if fresh:
            verify_file(root, fresh["runner"])
            same_ids("KG worker source suites", suites, fresh["suites"])
        for edition, suite in suites.items():
            if fresh:
                replay = fresh["suites"][edition]
                suite_sources = replay["selection"]
                same_ids(f"{edition} KG worker source inputs", KG_WORKER_SOURCE_SUITE[edition],
                         (item["path"] for item in suite_sources))
                for source in suite_sources:
                    require_fields(edition, source, {"commit": fresh["source_commit"]})
                    verify_replay_source(root, source)
                junit = replay["junit"]
            else:
                junit = suite["junit"]
            observed = observe_junit(verify_file(root, junit))
            if fresh:
                same_ids(f"{edition} KG worker JUnit modules",
                         {Path(path).stem for path in KG_WORKER_SOURCE_SUITE[edition]},
                         {module.rsplit(".", 1)[-1] for module, _ in observed})
            outcomes = Counter(outcome for cases in observed.values() for outcome in cases)
            if outcomes != {"passed": suite["passing"]}:
                raise ValueError(f"Invalid KG worker regression results for {edition}")
        if replay := report.get("qualified_runtime"):
            verify_kg_worker_runtime_replay(root, replay, analytics)
        else:
            observation = json.loads(verify_file(root, report["artifact"]).read_bytes())
            require_fields("KG worker recovery observations", observation, {
                "wheel_sha256": report["wheel_sha256"], "input_db_sha256": report["unchanged_input_db_sha256"],
            })
            for edition, recorded in runtime.items():
                initial = observation["before"][edition]
                final = observation["after_graceful_shutdown"][edition]
                require_fields(edition, recorded, {
                    "initial_queue": len(initial["queue"]), "final_queue": len(final["queue"]),
                    "acknowledged_outbox": sum(event["processed"] for event in final["outbox"]),
                    "dead_letters": final["dead_letters"],
                })
                if any(not item["processed"] or item["error_code"] for item in final["outbox"]):
                    raise ValueError(f"Worker recovery left unsettled Global Discovery events in {edition}")
    return {
        "verified_source_files": len(sources), "linked_inventory_entries": len(expected),
        "source_regression_cases": sum(suite["passing"] for suite in report["source_regressions"].values()),
    }


def verify_policy_restart_artifacts(root: Path, name: str, record: dict, wheel: dict, *, log=None) -> None:
    raw = json.loads(verify_file(root, record["report"]).read_bytes())
    require_fields(name, raw, {
        key: value for key, value in record.items() if key not in {"report", "log", "terminal", "script"}
    })
    require_fields(name, raw["wheel"], {"wheel_sha256": wheel["wheel_sha256"]})
    verify_file(root, log if log is not None else record["log"])
    verify_file(root, record["script"])
    if verify_file(root, record["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
        raise ValueError(f"The {name} installed replay did not pass")


def verify_additional_traceability_policy_restarts(root: Path, report: dict, gates: dict, *, verify_artifacts: bool) -> dict:
    trials = {
        "observed-state": ("observed_state_policy", "require_committed_attestation", "allow_dirty_attestation",
                           "code_investigation_unavailable", 1),
        "overlap": ("overlap_policy", "block_parallel", "warn", "implementation_overlap_blocking", 2),
    }
    same_ids("Task-start policy restart trials", trials, report["trials"])
    wheel = report["wheel"]
    logs = report.get("qualified_logs", {})
    if verify_artifacts and logs:
        same_ids("Fresh traceability policy logs", (*trials, "receipt-content"), logs)
    for name, (field, strict_value, relaxed_value, blocker, records) in trials.items():
        trial = report["trials"][name]
        require_fields(name, trial, {
            "policy_field": field, "control_board_unchanged": True, "overlap_peer_stayed_active": name == "overlap",
        })
        require_fields(name, trial["seed_evidence_unchanged"], {"receipts": records, "targets": records})
        strict, relaxed = trial["strict"], trial["relaxed"]
        blocked_policy, allowed_policy = (stage["policy_read_back_after_restart"] for stage in (strict, relaxed))
        require_fields(name, blocked_policy, {field: strict_value, "target_resolution": "required_current_receipt"})
        require_fields(name, allowed_policy, {field: relaxed_value, "target_resolution": "required_current_receipt"})
        if {**blocked_policy, field: relaxed_value} != allowed_policy or strict["policy_revision"] == relaxed["policy_revision"]:
            raise ValueError(f"The {field} replay differs in more than the selected Board policy")
        require_fields(name, strict, {
            "public_gate_result": "fail", "rest_move_status": 409, "public_transition_reason": blocker,
            "stored_status": "not_started", "card_unchanged": True,
        })
        require_fields(name, relaxed, {
            "public_gate_result": "pass", "rest_blocked_reason": None, "public_transition_reason": None,
            "stored_status": "in_progress",
        })
        if not strict["rest_blocked_reason"].startswith(f"{blocker}:"):
            raise ValueError(f"The {field} preview disagrees with the transition refusal")
        key = f"board_setting:code_traceability.{field}"
        if TRACEABILITY_POLICY_EVIDENCE.as_posix() not in gates[key]["test_evidence"].split("; "):
            raise ValueError(f"Missing Task-start replay evidence for {key}")
        if verify_artifacts:
            verify_policy_restart_artifacts(root, name, trial, wheel, log=logs.get(name))

    receipt = report["receipt_content"]
    require_fields("Receipt Content replay", receipt, {"control_board_unchanged": True})
    require_fields("Receipt Content initial policy", receipt["initial_policy"], {"receipt_content": "safe_excerpt"})
    require_fields("Receipt Content after restart", receipt, {
        "policy_read_back_after_restart": {**receipt["initial_policy"], "receipt_content": "metadata_only"},
    })
    observations = receipt["observed"]
    require_fields("Receipt Content accepted write", observations, {
        "metadata_only_http": 201, "excerpt_omitted_reason": "not_submitted", "historical_excerpt_unchanged": True,
    })
    rejected = observations["rejected_writes"]
    same_ids("Receipt Content denied writes", ("same_request", "fresh_request", "supersede"), rejected)
    for name, refusal in rejected.items():
        require_fields(name, refusal, {
            "http": 409, "code": "code_evidence_submission_failed", "reason": "excerpt_forbidden_by_receipt_content",
        })
    if TRACEABILITY_POLICY_EVIDENCE.as_posix() not in gates["board_setting:code_traceability.receipt_content"]["test_evidence"].split("; "):
        raise ValueError("Missing Receipt Content replay in the Board Settings matrix")

    regressions = report["source_regressions"]
    if verify_artifacts:
        if git("diff", "--name-only", report["runtime_wheel_source_commit"], report["tested_checkout"], "--",
               "src", "frontend", "tests", "upstream/core/tests", "contracts", "pyproject.toml", "uv.lock"):
            raise ValueError("Task-start policy tests used different product sources from the installed wheel")
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        verify_policy_restart_artifacts(root, "receipt-content", receipt, wheel, log=logs.get("receipt-content"))
        fresh = report.get("qualified_source_regressions")
        if fresh:
            same_ids("Task-start policy source fixtures", {
                "tests/test_spec_planning_code_evidence_parity.py",
                "tests/test_native_target_overlap_projection.py",
            }, (item["path"] for item in fresh["sources"]))
            for source in fresh["sources"]:
                require_fields("Task-start policy source pin", source, {"commit": report["runtime_wheel_source_commit"]})
                verify_replay_source(root, source)
        test_artifacts = fresh or regressions
        verify_file(root, test_artifacts["log"])
        observations = observe_junit(verify_file(root, test_artifacts["junit"]))
        if Counter(outcome for values in observations.values() for outcome in values) != {"passed": regressions["passed"]}:
            raise ValueError("The Task-start policy regression results differ from the report")
        if fresh:
            same_ids("Selected Task-start policy regression cases", (
                "test_board_receipt_policy_patch_reaches_the_card_start_gate[committed]",
                "test_board_receipt_policy_patch_reaches_the_card_start_gate[dirty_worktree]",
                "test_board_overlap_policy_blocks_only_while_the_other_card_is_active",
            ), (name for _, name in observations))
    return {"task_start_policies_after_restart": len(trials), "task_start_effects_after_restart": 2 * len(trials),
            "receipt_content_writes_after_restart": len(rejected) + 1}


def verify_critical_context_policy_restart(root: Path, gates: dict, *, verify_artifacts: bool = False) -> dict:
    path = CRITICAL_CONTEXT_POLICY_RESTART_EVIDENCE
    report = json.loads((root / path).read_bytes())
    keyboard = json.loads((root / DESIGN_SYSTEM_KEYBOARD_EVIDENCE).read_bytes())
    require_fields("Critical context policy replay", report, {
        "tags": {edition: baseline[1] for edition, baseline in BASELINES.items()},
        "wheel_source_commit": keyboard["source_commit"],
        "wheel_sha256": keyboard["candidate_installed"]["wheel_sha256"],
        "gate_bindings": ["board_setting:require_full_context_for_critical_actions", "gate_contract:critical_context"],
    })
    for key in report["gate_bindings"]:
        if path not in gates[key]["test_evidence"].split("; "):
            raise ValueError(f"Missing installed critical context replay on {key}")
    if verify_artifacts:
        verify_file(root, report["runner"])
        fresh = report.get("qualified_replay")
        artifact = fresh["observations"] if fresh else report["observations"]
        if fresh:
            verify_file(root, fresh["source_test_runner"])
            require_fields("Critical context installed package pin", fresh["wheel"], {"sha256": report["wheel_sha256"]})
            runtime = json.loads(verify_file(root, fresh["installation"]).read_bytes())
            if runtime != installed_members(root, (fresh["wheel"],)) or runtime[0]["package_members"] != (
                keyboard["candidate_installed"]["installed_member_count"]
            ):
                raise ValueError("The critical context replay did not verify the installed wheel")
        raw = json.loads(verify_file(root, artifact).read_bytes())
        require_fields("Critical context before restart", raw["edited_before_restart"], {
            "settings": {"edited": False, "control": True}, "rest_status": "review",
        })
        require_fields("Critical context after restart", raw["after_restart"], {
            "settings": {"edited": False, "control": True},
            "edited_retry": {"state": "review", "exact_replay": True},
        })
        require_fields("Critical context recovery", raw["recovered"], {"state": "review", "exact_replay": True})
        audit = {
            board: [row["details"] for row in rows] for board, rows in raw["audit_after_restart"].items()
        }
        for board, refused in (
            ("edited", raw["initial"]["edited"]), ("control", raw["initial"]["control"]),
            ("control", raw["after_restart"]["control_retry"]), ("edited", raw["restored"]),
        ):
            require_fields("Native critical context refusal", refused, {
                "code": "POLICY_BLOCKED", "reason": "full_context_unavailable", "unchanged_status": "draft",
            })
            if refused["decision"] not in audit[board] or "context_fingerprint" in refused["decision"]:
                raise ValueError("Critical context refusal did not persist its bounded audit event")
        recovered = [row for row in audit["edited"] if row["reason"] == "full_context_resolved"]
        if len(recovered) != 1 or not re.fullmatch(r"ctx_sha256_v1:[0-9a-f]{64}", recovered[0]["context_fingerprint"]):
            raise ValueError("Critical context recovery did not retain the native fingerprint")
        require_fields("Recovered critical context audit", recovered[0], {
            "entity_id": raw["restored"]["decision"]["entity_id"], "context_profile": "full", "outcome": "allow",
        })
        exact = {
            "edited": {"full_context_unavailable": 2, "guard_disabled": 2, "full_context_resolved": 1},
            "control": {"full_context_unavailable": 2},
        }
        for board, reasons in exact.items():
            if Counter(row["reason"] for row in audit[board]) != reasons:
                raise ValueError(f"Unexpected critical context audit counts on {board} Board")
        expected = {
            "core": {"upstream/core/tests/test_board_governance_critical_context_guard.py",
                     "upstream/core/tests/test_board_governance_critical_context_wiring.py"},
            "lite": {"tests/test_delivery_readiness_critical_context.py",
                     "tests/test_lite_lifecycle_transition_transport.py"},
        }
        if fresh:
            same_ids("Critical context source suites", report["source_tests"], fresh["source_tests"])
        for suite, proof in report["source_tests"].items():
            replay = fresh["source_tests"][suite] if fresh else proof
            if fresh:
                same_ids(suite, expected[suite], (item["path"] for item in replay["selection"]))
                for item in replay["selection"]:
                    require_fields(suite, item, {"commit": report["wheel_source_commit"]})
                    verify_replay_source(root, item)
            outcomes = observe_junit(verify_file(root, replay["junit"]))
            if len(outcomes) != proof["passed"] or any(result != ["passed"] for result in outcomes.values()):
                raise ValueError("Critical context source regressions did not all pass")
            if fresh:
                same_ids(f"{suite} critical context JUnit modules", {Path(file).stem for file in expected[suite]},
                         {module.rsplit(".", 1)[-1] for module, _ in outcomes})
    return {"gate_bindings": len(report["gate_bindings"]), "source_tests": sum(
        proof["passed"] for proof in report["source_tests"].values()
    )}


def verify_traceability_policy_restart(root: Path, gates: dict, *, verify_artifacts: bool = False) -> dict:
    evidence = json.loads((root / TRACEABILITY_POLICY_EVIDENCE).read_bytes())
    report = evidence["live_policy_restart_verification"]
    release = json.loads((root / INVENTORY / "r5-release-cross-surface-replay.json").read_bytes())
    candidate = release["current_installed_comparison"]
    require_fields("Traceability restart", report, {
        "runtime_wheel_source_commit": candidate["source_commit"], "invalid_write_http": 422,
        "control_board_unchanged": True,
    })
    require_fields("Traceability restart wheel", report["installed_wheel"], {
        "wheel_sha256": candidate["wheel"]["wheel_sha256"],
    })
    cases = {
        "expired": (300, "single_attestation", "required_current_receipt", "code_investigation_receipt_expired"),
        "insufficient_trust": (1800, "corroborated", "required_current_receipt", "code_investigation_trust_insufficient"),
        "target_required": (300, "single_attestation", "required", None),
    }
    same_ids("Traceability restart decisions", cases, report["cases"])
    for name, (freshness, minimum_trust, resolution, reason) in cases.items():
        observation = report["cases"][name]
        require_fields(name, observation["policy_read_back_after_restart"], {
            "mode": "blocking", "preflight_freshness_seconds": freshness,
            "minimum_trust": minimum_trust, "target_resolution": resolution,
        })
        require_fields(name, observation, {
            "move_http": 409 if reason else 200, "public_mcp_gate": "fail" if reason else "pass",
            "public_mcp_reason": reason, "stored_status": "not_started" if reason else "in_progress",
        })
        rest_reason = observation["rest_blocked_reason"] or ""
        if (reason and not rest_reason.startswith(reason + ":")) or (not reason and rest_reason):
            raise ValueError(f"Traceability preview did not agree with MCP for {name}")
    settings = ("minimum_trust", "preflight_freshness_seconds", "target_resolution")
    same_ids("Traceability restart policy fields", ("code_traceability." + key for key in settings), report["settings"])
    for key in report["settings"]:
        if TRACEABILITY_POLICY_EVIDENCE.as_posix() not in gates[f"board_setting:{key}"]["test_evidence"].split("; "):
            raise ValueError(f"Missing Traceability restart evidence for {key}")
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        artifact = fresh["observations"] if fresh else report["artifact"]
        raw = json.loads(verify_file(root, artifact).read_bytes())
        require_fields("Traceability live observations", raw, {
            key: report[key] for key in ("installed_wheel", "invalid_write_http", "control_board_unchanged")
        })
        if fresh:
            verify_file(root, fresh["runner"])
            require_fields("Traceability replay source test", fresh["source"], {
                "commit": report["runtime_wheel_source_commit"], "path": report["source_regressions"]["source"],
            })
            verify_replay_source(root, fresh["source"])
            same_ids("Traceability live decisions", report["cases"], raw["cases"])
            for name, expected in report["cases"].items():
                require_fields(name, raw["cases"][name], {k: v for k, v in expected.items() if k != "observed_at"})
        elif raw["cases"] != report["cases"]:
            raise ValueError("The Traceability decision observations differ from the report")
        captured = datetime.fromisoformat(raw["receipt_observed_at"])
        for name, observation in raw["cases"].items():
            age = (datetime.fromisoformat(observation["observed_at"]) - captured).total_seconds()
            if not 300 < age < 1800:
                raise ValueError(f"Traceability trial {name} ran outside the distinguishing receipt-age window")
        junit = report["source_regressions"]
        observed = observe_junit(verify_file(root, fresh["junit"] if fresh else junit["junit"]))
        if Counter(outcome for items in observed.values() for outcome in items) != {"passed": junit["passed"]}:
            raise ValueError("Traceability restart source regressions disagree with the report")
        if fresh and {name.split("[", 1)[0] for _, name in observed} != {
            "test_board_traceability_mode_patch_reaches_the_card_start_gate",
            "test_board_receipt_policy_patch_reaches_the_card_start_gate",
        }:
            raise ValueError("The Traceability replay did not run the selected source suites")
    refinement = evidence["refinement_evidence_attestation_after_restart"]
    wheel = refinement["runtime_wheel"]
    require_fields("Refinement attestation replay", refinement, {
        "wheel_sha256": wheel["wheel_sha256"],
        "control_board_unchanged": True,
    })
    observations = refinement["observed"]
    same_ids("Refinement attestation policies", ("preferred", "required"), observations)
    for policy, outcome in observations.items():
        require_fields(policy, outcome["policy_read_back_after_restart"], {"evidence_attestation": policy})
    require_fields("Preferred evidence", observations["preferred"], {
        "rest_move_status": 200, "stored_status": "done", "rest_blocked_reason": None, "mcp_gate_result": "pass",
    })
    require_fields("Required evidence", observations["required"], {
        "rest_move_status": 409, "stored_status": "review", "public_mcp_transition_blocked": True, "mcp_gate_result": "fail",
    })
    reason = observations["required"]["rest_blocked_reason"]
    if not reason.startswith("code_evidence_attestation_required:") or observations["required"]["mcp_gate_reason"] != reason:
        raise ValueError("Refinement attestation returned different REST and MCP reasons")
    for key in ("board_setting:code_traceability.evidence_attestation", "gate_contract:code_traceability_refinement_evidence"):
        if TRACEABILITY_POLICY_EVIDENCE.as_posix() not in gates[key]["test_evidence"].split("; "):
            raise ValueError(f"Missing persisted Refinement attestation evidence for {key}")
    if verify_artifacts:
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        artifacts = {key: verify_file(root, item) for key, item in refinement["artifacts"].items()}
        raw = json.loads(artifacts["observations"].read_bytes())
        require_fields("Refinement attestation observations", raw, {
            key: refinement[key] for key in ("wheel_sha256", "control_board_unchanged", "observed")
        })
        if artifacts["terminal"].read_text(encoding="utf-8-sig").strip() != "0":
            raise ValueError("Refinement attestation replay did not pass")
    additional = verify_additional_traceability_policy_restarts(
        root, evidence["additional_policy_restarts"], gates, verify_artifacts=verify_artifacts,
    )
    return {"effects_after_restart": len(cases), "policy_fields": len(settings),
            "refinement_attestation_effects_after_restart": len(observations), **additional}


def restore_code_evidence_fixture_ids(policy: dict, observed: dict, value: dict) -> dict:
    expected = dict(policy["fixture"])
    actual = {key: observed[key] for key in expected}
    snapshot = "source_refinement_snapshot_id"
    expected[snapshot] = policy["observations"]["strict"]["spec_state"][snapshot]
    actual[snapshot] = observed["observations"]["strict"]["spec_state"][snapshot]
    if len(set(actual.values())) != len(expected) or any(not item for item in actual.values()):
        raise ValueError("Code Evidence fixtures must have distinct generated identities")
    raw = json.dumps(value, ensure_ascii=False)
    for key, target in expected.items():
        raw = raw.replace(actual[key], target)
    return json.loads(raw)


def verify_code_evidence_skip_restart(root: Path, gates: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / CODE_EVIDENCE_SKIP_RESTART).read_bytes())
    fixture = report["fixture"]
    pending = "code_evidence_disposition_required"
    observations = report["observations"]
    strict = observations["strict"]
    same_ids("Code Evidence policy trials", observations, ("strict", "board_override", "spec_override", "strict_restored"))
    if not report["control_board_unchanged"] or not strict["spec_state"]["source_refinement_snapshot_id"]:
        raise ValueError("The Code Evidence replay lacks its isolated control or frozen snapshot")
    for name, outcome in observations.items():
        board_skip, spec_skip = name == "board_override", name == "spec_override"
        skipped = board_skip or spec_skip
        reason = "disabled_by_board_policy" if board_skip else "disabled_by_spec_exception" if spec_skip else pending
        require_fields(name, outcome, {"board_skip": board_skip, "spec_skip": spec_skip})
        require_fields(name, outcome["gate"], {
            "key": "code_evidence", "applicable": True, "reason_codes": [reason],
            "state": "ready" if skipped else "blocked", "mode": "off" if skipped else "blocking",
            "native_result": "off" if skipped else "failed",
        })
        require_fields(name, outcome["spec_state"], {
            "status": "draft", "edition": strict["spec_state"]["edition"],
            "source_refinement_snapshot_id": strict["spec_state"]["source_refinement_snapshot_id"],
        })
        require_fields(name, outcome["coverage"], {
            "total": 1, "linked": 0, "dispositioned": 0, "pending": 1,
            "pending_ids": [fixture["evidence_id"]], "coverage_pct": 0.0, "skipped": skipped,
        })
    if observations["board_override"]["spec_state"] != strict["spec_state"]:
        raise ValueError("Changing the Board policy mutated the covered Spec")

    transition = report["transition"]
    require_fields("Spec writer with and without exception", transition, {
        "spec_id": fixture["spec_id"], "strict_http": 409, "exception_http": 200,
        "stored_status": "review", "quiescent_after_refusal": True,
        "coverage_after_review": observations["spec_override"]["coverage"],
    })
    require_fields("Strict transition refusal", transition["refusal"], {"code": pending})
    if (not transition["strict_edge"]["blocked_reason"].startswith(pending + ":")
            or transition["exception_edge"]["blocked_reason"] is not None):
        raise ValueError("Transition previews did not distinguish the Code Evidence coverage override")
    require_fields("Strict transition evidence", transition["refusal"]["details"], {
        "evidence_pending_ids": [fixture["evidence_id"]],
        "source_refinement_snapshot_id": strict["spec_state"]["source_refinement_snapshot_id"],
    })
    for key in ("board_setting:skip_code_evidence_coverage_global", "gate_contract:spec_planning_code_evidence",
                "gate_contract:code_traceability_spec_evidence_disposition"):
        if CODE_EVIDENCE_SKIP_RESTART.as_posix() not in gates[key]["test_evidence"].split("; "):
            raise ValueError(f"Missing installed Code Evidence replay link for {key}")

    wheel = report["wheel"]
    reference = report["wheel_preservation_reference"]
    archived = git("show", f"{reference['commit']}:{WHEEL_PRESERVATION_EVIDENCE.as_posix()}")
    if sha256(archived).hexdigest() != reference["sha256"]:
        raise ValueError("The historical Code Evidence preservation report differs")
    tested = json.loads(archived)
    if (report["wheel_source_commit"] != tested["wheel_source_commit"]
            or wheel["wheel_sha256"] != tested["wheel"]["wheel_sha256"]):
        raise ValueError("Code Evidence replay did not use its recorded preservation wheel")
    runs = report["runs"]
    same_ids("Code Evidence replay runs", runs, ("policy", "transition", "source", "frontend"))
    if verify_artifacts:
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        fresh = report.get("qualified_replay")
        if fresh:
            same_ids("Fresh Code Evidence policy runs", runs, fresh["runs"])
            same_ids("Fresh Code Evidence source test suites", ("source", "frontend"), fresh["inputs"])
            for label, inputs in fresh["inputs"].items():
                if label == "source":
                    expected_inputs = {module.replace(".", "/") + ".py" for module, _ in runs[label]["passed"]}
                else:
                    expected_inputs = {"frontend/" + file for file, _ in runs[label]["passed"]}
                same_ids(label, expected_inputs, (item["path"] for item in inputs))
                for source in inputs:
                    require_fields(label, source, {"commit": report["wheel_source_commit"]})
                    verify_replay_source(root, source)
        raw = {}
        for label, run in runs.items():
            used = fresh["runs"][label] if fresh else run
            artifacts = {key: verify_file(root, value) for key, value in used.items() if key != "passed"}
            if artifacts["terminal"].read_text(encoding="utf-8-sig").strip() != "0":
                raise ValueError(f"Code Evidence {label} run did not pass")
            if "observations" in artifacts:
                raw[label] = json.loads(artifacts["observations"].read_bytes())
            else:
                outcomes = observe_junit(artifacts["junit"])
                expected = {tuple(identity): ["passed"] for identity in run["passed"]}
                allowed = (["passed"], ["skipped"]) if label == "frontend" else (["passed"],)
                if (any(outcome not in allowed for outcome in outcomes.values())
                        or {key: value for key, value in outcomes.items() if value == ["passed"]} != expected):
                    raise ValueError(f"Code Evidence {label} raw results differ")
        if fresh:
            raw = restore_code_evidence_fixture_ids(report, raw["policy"], raw)
        require_fields("Installed policy raw observations", raw["policy"], {
            **fixture, "board_untouched": True, "observations": observations,
            "installed_wheel": {name: value for name, value in wheel.items() if name != "path"},
        })
        if raw["transition"] != transition:
            raise ValueError("Code Evidence raw transition observations differ")
    return {"planning_observations": len(observations), "transition_trials": 2,
            "source_tests": len(runs["source"]["passed"]), "frontend_tests": len(runs["frontend"]["passed"])}


def verify_code_evidence_remediation(root: Path, entries: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / CODE_EVIDENCE_REMEDIATION).read_bytes())
    earlier, updated = (report[label]["observations"] for label in ("before", "after"))
    crosswalk = indexed_csv(root, Path("MCP_TOOL_CROSSWALK.csv"))
    tool_name = "okto_pulse_link_code_evidence"
    tool_id = f"mcp_tools:core:{tool_name}"
    require_fields("Native Code Evidence link", crosswalk[tool_id], {"destination": "REST/UI-only"})
    if (earlier["tool_names"] != updated["tool_names"] or len(set(updated["tool_names"])) != 19
            or tool_name in updated["tool_names"]):
        raise ValueError("The Code Evidence replay changed the public tool surface")
    reason = "code_evidence_disposition_required"
    for observation in (earlier, updated):
        require_fields("Spec evidence refusal", observation["rest_error"], {"code": reason})
        require_fields("Spec evidence MCP error", observation["mcp_error"], {"code": "POLICY_BLOCKED"})
        require_fields("Spec evidence MCP reason", observation["mcp_error"]["details"], {"reason": reason})
    native, lite = earlier["rest_error"], updated["rest_error"]
    action, = lite["remediation"]
    require_fields("Preceding REST action", native["remediation"][0], {"tool": tool_name})
    if native["message"] != lite["message"] or earlier["initial_coverage"] != updated["initial_coverage"]:
        raise ValueError("The Code Evidence remediation changed the native refusal")
    if ({key: value for key, value in native["details"].items() if key != "blockers"}
            != {key: value for key, value in lite["details"].items() if key != "blockers"}):
        raise ValueError("The Code Evidence remediation changed the native refusal facts")
    require_fields("Lite Code Evidence nested action", lite["details"]["blockers"][0], {"remediation": [action]})
    require_fields("Lite Code Evidence operator action", action, {
        "tool": None, "ui": "Code Evidence Matrix", "action": native["remediation"][0]["action"],
    })
    require_fields("Lite Code Evidence MCP action", updated["mcp_error"]["details"], {"remediation": action})
    if "Code Evidence Matrix" not in updated["guide_reason"] or "Code Evidence Matrix" not in updated["mcp_error"]["message"]:
        raise ValueError("The MCP response does not name the retained UI action")
    rest_routes = [(item["method"], item["path"]) for item in action["rest_actions"]]
    if rest_routes != [
        ("POST", "/api/v1/boards/{board_id}/specs/{spec_id}/code-evidence-links"),
        ("PUT", "/api/v1/boards/{board_id}/specs/{spec_id}/code-evidence/{evidence_id}/disposition"),
    ]:
        raise ValueError("The Code Evidence error advertised different REST actions")
    require_fields("After linking Code Evidence", updated["after_link"], {"linked": 1, "pending": 0, "skipped": False})
    require_fields("After dispositioning Code Evidence", updated["after_disposition"], {
        "dispositioned": 1, "pending": 0, "skipped": False,
    })
    require_fields("Accepted Spec transition", updated, {"accepted_state": "review"})
    linked = {f"api_routes:community:{method}:{path}" for method, path in rest_routes}
    linked.update({"api_routes:community:POST:/api/v1/specs/{spec_id}/move",
                   "gate_contract:code_traceability_spec_evidence_disposition", tool_id})
    same_ids("Code Evidence remediation evidence links", linked, (
        key for key, entry in entries.items() if CODE_EVIDENCE_REMEDIATION.as_posix() in entry["evidence"]
    ))
    require_fields("Code Evidence wheel delta", report["delta"], {
        "removed": [], "added": ["pulse_lite/inbound/code_evidence_remediation.py"],
        "modified": ["pulse_lite/api/specs.py", "pulse_lite/inbound/lite_mcp_errors.py",
                     "pulse_lite/inbound/lite_mcp_transition.py"],
    })
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        wheel_contents = {}
        if fresh:
            require_fields("Code Evidence fixture lineage", report, {"fixture_report": CODE_EVIDENCE_SKIP_RESTART.as_posix()})
            policy = json.loads((root / CODE_EVIDENCE_SKIP_RESTART).read_bytes())
            policy_capture = policy["qualified_replay"]["runs"]["policy"]["observations"]
            policy_observed = json.loads(verify_file(root, policy_capture).read_bytes())
            fixture = decompress(verify_file(root, fresh["fixture_db"]).read_bytes())
            fingerprint = sha256(fixture).hexdigest()
            fingerprints = json.loads(verify_file(root, fresh["fixture_fingerprints"]).read_bytes())
            if not fixture.startswith(b"SQLite format 3\0") or fingerprints != {
                "initial_database_sha256": fingerprint,
                "copies_before_launch": dict.fromkeys(("before", "after"), fingerprint),
            }:
                raise ValueError("Code Evidence wheels did not start from the same disposable fixture")
            verify_file(root, fresh["clone_runner"])
        for label in ("before", "after"):
            run = report[label]
            wheel = run["wheel"]
            proof = fresh["runs"][label] if fresh else run
            wheel_path = proof["wheel_path"] if fresh else wheel["path"]
            artifact = verify_file(root, {"path": wheel_path, "sha256": wheel["wheel_sha256"]})
            observed = json.loads(verify_file(root, proof["raw_report"]).read_bytes())
            if fresh:
                observed = restore_code_evidence_fixture_ids(policy, policy_observed, observed)
                with ZipFile(artifact) as archive:
                    wheel_contents[label] = {
                        name: sha256(archive.read(name)).hexdigest() for name in archive.namelist()
                        if not name.endswith(".dist-info/RECORD")
                    }
            if observed != run["observations"] or verify_file(root, proof["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
                raise ValueError(f"The Code Evidence replay disagrees for {label}")
            verify_file(root, proof["log"])
        if fresh:
            before, after = wheel_contents["before"], wheel_contents["after"]
            common = before.keys() & after.keys()
            unchanged = {name for name in common if before[name] == after[name]}
            actual_delta = {
                "added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
                "modified": sorted(common - unchanged), "unchanged": len(unchanged),
                "unchanged_frontend_members": sum(name.startswith("pulse_lite/frontend_dist/") for name in unchanged),
            }
            if report["delta"] != actual_delta:
                raise ValueError("The recovered Code Evidence wheel delta differs from the recorded package comparison")
        else:
            verify_file(root, report["fixture_database"])
        verify_file(root, report["replay"])
        source = json.loads(verify_file(root, (fresh or report)["source_compare"]).read_bytes())
        require_fields("Current pinned file comparison", source, {
            "candidate_commit": report["source_commit"], "pinned_git_files": 5338,
            "keep_files_requiring_review": [], "stale_file_review_ids": [],
            "m01_files_requiring_review_beyond_namespace_rewrite": [],
        })
        tests = report["source_tests"]
        if fresh:
            test_proof = fresh["source_tests"]
            artifacts = {key: verify_file(root, test_proof[key]) for key in ("junit", "terminal", "log", "runner")}
            expected_sources = {
                "tests/test_lite_code_evidence_remediation.py", "tests/test_code_traceability_rest.py",
                "tests/test_spec_planning_code_evidence_parity.py", "tests/test_spec_validation_lifecycle_gate.py",
            }
            same_ids("Code Evidence remediation test sources", (item["path"] for item in test_proof["sources"]), expected_sources)
            for item in test_proof["sources"]:
                require_fields("Code Evidence remediation test commit", item, {"commit": report["source_commit"]})
                verify_replay_source(root, item)
        else:
            artifacts = {key: verify_file(root, item) for key, item in tests.items() if key != "passed"}
        outcomes = observe_junit(artifacts["junit"])
        if (len(outcomes) != tests["passed"] or any(outcome != ["passed"] for outcome in outcomes.values())
                or artifacts["terminal"].read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError("The Code Evidence source tests disagree")
        if fresh:
            wanted = {path.removesuffix(".py").replace("/", ".") for path in expected_sources}
            same_ids("Code Evidence remediation JUnit modules", {".".join(owner.split(".")[:2]) for owner, _ in outcomes}, wanted)
    return {"rest_actions_executed": len(rest_routes), "mcp_tool_count": len(updated["tool_names"]),
            "source_tests": report["source_tests"]["passed"]}


def verify_design_system_keyboard(root: Path, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / DESIGN_SYSTEM_KEYBOARD_EVIDENCE).read_bytes())
    source = report["source_commit"]
    blobs = tree_files(source)
    paths = report["source_git_blobs"]
    if any(blobs[path][1] != blob for path, blob in paths.items()):
        raise ValueError("The Design System source digests differ from the tested Git tree")
    form_names = ("globalCreate", "inlineCreate", "globalEdit", "inlineEdit")
    for label in ("baseline", "candidate"):
        witness = report[label]
        observed = witness["observations"]
        fixed = label == "candidate"
        require_fields(label, observed, {"label": label, "writeRequests": []})
        if len(observed["report"]) != 2:
            raise ValueError(f"Expected two Design System viewport observations for {label}")
        same_ids("Design System viewports", (row["width"] for row in observed["report"]), (1440, 390))
        for row in observed["report"]:
            require_fields(label, row, {
                "namedDialog": fixed, "initialCloseFocus": fixed, "reverseWrap": fixed, "forwardWrap": fixed,
                "escapeReturnedToMenu": fixed, "boardActivated": True,
            })
            for form in form_names:
                require_fields(form, row[form], {
                    "titleFocused": fixed, "namedFields": fixed, "returnedFocus": fixed,
                    "disabledEmptySave": form.endswith("Create"),
                })
        if verify_artifacts:
            log = verify_file(root, witness["log"]).read_text(encoding="utf-8-sig")
            raw = json.loads(log.split("### Result", 1)[1].split("### Ran Playwright code", 1)[0].strip())
            readback = json.loads(verify_file(root, witness["readback"]).read_bytes())
            if raw != observed or readback != {"unchanged": True, "checked_reads": 4}:
                raise ValueError(f"Design System raw browser or REST evidence differs for {label}")
            for key in ("browser_terminal", "serve_terminal"):
                if verify_file(root, witness[key]).read_text(encoding="utf-8-sig").strip() != "0":
                    raise ValueError(f"Design System process failed for {label}: {key}")
    expected = {key for key, row in matrix.items()
                if row["path"] in paths and row["disposition"] == "MODIFY" and "A62" in row["authority"].split("/")}
    linked = {key for key, entry in entries.items() if DESIGN_SYSTEM_KEYBOARD_EVIDENCE.as_posix() in entry["evidence"]}
    same_ids("Design System preservation links", linked, expected)
    live = report["live"]
    require_fields("Design System live package", report["candidate_installed"], {
        "wheel_sha256": report["wheels"]["candidate"]["sha256"],
    })
    if verify_artifacts:
        for wheel in report["wheels"].values():
            verify_file(root, wheel)
        if installed_proof := report.get("installed_replay"):
            installed = json.loads(verify_file(root, installed_proof).read_bytes())
            same_ids("Design System verified installations", installed, report["wheels"])
            for label, wheel in report["wheels"].items():
                require_fields(label, installed[label], {"wheel_sha256": wheel["sha256"]})
            if installed["candidate"] != report["candidate_installed"]:
                raise ValueError("The Design System candidate installation differs from its historical package")
        for key in ("browser_runner", "serve_runner"):
            verify_file(root, report[key])
        for label, check in report["checks"].items():
            verify_file(root, check["log"])
            if verify_file(root, check["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
                raise ValueError(f"The Design System replay failed its {label} check")
        vitest = report["vitest"]
        files, cases = passing_cases(verify_file(root, vitest["junit"]))
        if (len(files), cases.total()) != (vitest["files"], vitest["passed"]):
            raise ValueError("The Design System test counts differ")
        raw = json.loads(verify_file(root, live["artifact"]).read_bytes())
        verify_file(root, live["script"])
        for label, wheel in report["wheels"].items():
            require_fields(label, raw[label], {"wheel_sha256": wheel["sha256"],
                           "openapi_sha256": live["openapi_sha256"], "openapi_operations": live["openapi_operations"]})
            if len(raw[label]["assets"]) != live["assets_per_wheel"]:
                raise ValueError(f"Missing installed frontend assets for {label}")
        require_fields("Unchanged non-frontend content", raw, {
            "unchanged_non_frontend_members": live["unchanged_non_frontend_members"],
        })
        ui = report["ui"]
        comparison = json.loads(verify_file(root, ui["paths"]).read_bytes())
        require_fields("Design System pinned UI comparison", comparison, {"candidate_commit": source, "removed_paths": 0})
        diagrams = json.loads(verify_file(root, ui["diagram_source"]).read_bytes())
        if len(diagrams["resources"]) != ui["diagram_modules"] or any(
            module["candidate"]["sha256"] != raw["candidate"]["assets"][module["candidate"]["path"]]["served_sha256"]
            for module in diagrams["resources"].values()
        ):
            raise ValueError("A Design System wheel diagram module is missing or differs")
        verify_file(root, ui["declarations"])
    return {"viewports": 2, "form_paths": len(form_names), "linked_surfaces": len(linked),
            "focused_tests": report["vitest"]["passed"], "served_assets": live["assets_per_wheel"]}


def json_pointer(document, pointer: str):
    if not pointer.startswith("/"):
        raise ValueError(f"Expected a JSON pointer, received {pointer!r}")
    for part in pointer[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def verify_frontend_inventory_replay(root, ui, entries, *, verify_artifacts):
    report = json.loads((root / FRONTEND_INVENTORY_REPLAY).read_bytes())
    runner = "scripts/verify_lite_frontend_inventory.py"
    workflow = ".github/workflows/ci.yml"
    same_ids("Tagged frontend replay evidence links", {f"files:lite:{runner}", f"files:community:{workflow}"},
             (identity for identity, entry in entries.items() if FRONTEND_INVENTORY_REPLAY in entry["evidence"]))
    pinned = BASELINES["community"]
    replay = report["replay"]
    require_fields("Tagged frontend inventory", replay, {
        "community_commit": pinned[1], "community_git_tree": pinned[2],
        "frontend_git_tree": git("rev-parse", f"{pinned[1]}:frontend").decode().strip(),
    })
    require_fields("Tagged frontend declarations", replay["extractor"], {
        "ui_surfaces": len(ui), "baseline_capture_bindings": sum(bool(row["screenshot_baseline"]) for row in ui.values()),
        "test_declarations": replay["counts"]["frontend_tests.csv"],
    })
    require_fields("UI catalog", replay["counts"], {"ui_components.csv": len(ui)})
    for name, files in (("source_hashes", report["source_hashes"]),
                        ("artifact_hashes", {f"inventory/{path}": value for path, value in report["artifact_hashes"].items()})):
        for path, checksum in files.items():
            raw = (root / path).read_bytes().replace(b"\r\n", b"\n")
            if sha256(raw).hexdigest() != checksum:
                raise ValueError(f"Tagged frontend replay {name} is stale for {path}")
    build = (root / workflow).read_text(encoding="utf-8")
    if (f'          bash build.sh --out-dir "$RUNNER_TEMP/lite-dist"\n'
            f"          python -B {runner}\n"
            "          node scripts/verify_lite_ui_overlays.mjs --verify\n"
            "          node scripts/verify_lite_ui_overlays.mjs --verify-renderers\n") not in build:
        raise ValueError("CI must replay the tagged frontend inventory after installing its TypeScript toolchain")
    same_ids("Frontend replay artifacts", replay["counts"], report["artifact_hashes"])
    failures = report["negative_cases"]
    same_ids("Tagged frontend omission controls", ("omitted_declaration", "changed_call_site", "omitted_api_module"), failures)
    if verify_artifacts:
        if json.loads(verify_file(root, report["positive_log"]).read_bytes()) != replay:
            raise ValueError("Raw tagged frontend extraction differs from the report")
        negative = json.loads(verify_file(root, report["negative_log"]).read_bytes())
        require_fields("Tagged frontend negative replay", negative, {"positive_counts": replay["counts"], "rejections": failures})
        if json.loads(verify_file(root, report["python312_log"]).read_bytes()) != replay:
            raise ValueError("The CI Python version produced a different frontend inventory")
        shell = json.loads(verify_file(root, report["workflow_shell_replay"]).read_bytes())
        check = f"python -B {runner}"
        success_commands = shell["pass"]["commands"]
        if (shell["fail"]["step_exit"], shell["pass"]["step_exit"]) != (31, 0) or (
            shell["fail"]["commands"] != success_commands[:success_commands.index(check) + 1]
        ):
            raise ValueError("The frontend inventory failure did not stop the CI build and test step")
    return {"modules": replay["extractor"]["modules"], "artifacts": replay["counts"], "omission_controls": len(failures)}


def verify_ui_navigation(root, ui, entries, pinned_community, *, verify_artifacts):
    report = json.loads((root / UI_NAVIGATION).read_bytes())
    require_fields("UI navigation source", report, {"baseline": pinned_community})
    for key, commit in (("baseline_definitions", pinned_community), ("candidate_definitions", "HEAD")):
        definitions = report[key]
        observed = git("rev-parse", *(f"{commit}:{path}" for path in definitions)).decode().splitlines()
        require_fields(f"UI navigation {key}", definitions, dict(zip(definitions, observed, strict=True)))
    routes = report["routes"]
    stages = report["stages"]
    bindings = [(f"route {row['path']}", row["component"]) for row in routes]
    bindings.extend((f"board tab {row['id']}", row["component"]) for row in stages)
    expected = {}
    for point, component in bindings:
        path = component["path"]
        rows = [row for row in ui.values() if row["path"] == path
                and (row["symbol"] == "<module>" or row["exported_as"] == component["exported_as"])]
        if len(rows) != 2 or path not in report["baseline_definitions"]:
            raise ValueError(f"UI navigation does not resolve to a module and export for {point}")
        for row in rows:
            if row["id"] in expected:
                raise ValueError(f"Duplicate UI navigation binding for {row['id']}")
            expected[row["id"]] = point
            require_fields(row["id"], row, {"entry_point": point})
    same_ids("UI navigation evidence links", expected,
             (identity for identity, entry in entries.items() if UI_NAVIGATION in entry["evidence"]))
    same_ids("UI navigation entry points", expected,
             (identity for identity, row in ui.items() if row["entry_point"].startswith(("route ", "board tab "))))
    same_ids("Installed UI navigation evidence links", expected,
             (identity for identity, entry in entries.items() if UI_NAVIGATION_RUNTIME in entry["evidence"]))
    runtime = json.loads((root / UI_NAVIGATION_RUNTIME).read_bytes())
    wheel = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    require_fields("Installed UI navigation", runtime, {"tagged_commit": pinned_community,
                   "lite_source_commit": wheel["lite_source_commit"], "original_stores_used": False,
                   "decision": "UNDECIDED_BLOCKING"})
    wheel_roles = {"tagged": wheel["tagged_wheels"], "lite": {"lite": wheel["lite_wheel"]}}
    menu_labels = {"tagged": "tagged menu icon", "lite": "Board and application menu"}
    paths = [row["path"] for row in routes]
    labels = [row["label"] for row in stages]
    if verify_artifacts:
        from replay_lite_navigation_fixture import handler_fingerprints

        tagged_handlers = handler_fingerprints(pinned_community)
        require_fields("Installed navigation handlers", runtime["handlers"],
                       {"tagged": tagged_handlers, "lite": handler_fingerprints(runtime["lite_source_commit"])})
        if runtime["handlers"]["lite"] != tagged_handlers:
            raise ValueError("Lite changed the inherited navigation handlers")
        browser_source = (root / "scripts/replay_lite_installed_navigation.js").read_text(encoding="utf-8").rstrip()
    edition_count = 0
    for edition in ("tagged", "lite"):
        observed = runtime["editions"][edition]
        server = observed["server"]
        browser = observed["browser"]
        require_fields(f"{edition} fixture storage", observed["storage"], {"sqlite_quick_check": "ok"})
        require_fields(f"{edition} fixture isolation", server, {"original_stores_used": False})
        same_ids(f"{edition} installed wheel roles", wheel_roles[edition], server["wheels"])
        for role, proof in wheel_roles[edition].items():
            require_fields(f"{edition} installed {role}", server["wheels"][role], proof)
            if server["wheels"][role]["members"] <= 0:
                raise ValueError(f"No installed members were compared for {edition} {role}")
        require_fields(f"{edition} browser responses", browser,
                       {"server_errors": [], "writes": [], "menu_label": menu_labels[edition]})
        documents = runtime["documents"][edition]
        same_ids(f"{edition} direct SPA routes", paths, documents)
        for path, result in documents.items():
            require_fields(f"{edition} document {path}", result, {"status": 200, "type": "text/html"})
        viewports = [(row["width"], row["height"]) for row in browser["results"]]
        if viewports != [(1440, 900), (390, 844)]:
            raise ValueError(f"Wrong browser viewports for {edition}")
        for result in browser["results"]:
            cases = result["cases"]
            for path in paths:
                require_fields(f"{edition} browser navigation to {path}", cases[f"direct {path}"],
                               {"route": path, "status": 200, "rendered": True, "passed": True})
            require_fields(edition, cases["SDLC tabs from Board"],
                           {"selected": labels, "default_tab": "Stories", "passed": True})
            require_fields(edition, cases["Analytics keyboard and browser history"],
                           {"steps": ["/analytics", "/", "/analytics", "/"], "passed": True})
            require_fields(edition, cases["KG and Action Center keyboard and browser history"],
                           {"steps": ["/kg-health", "/cognitive-action-center", "/kg-health", "/cognitive-action-center", "/"],
                            "passed": True})
            require_fields(edition, cases["Close Action Center opened from KG"],
                           {"final_path": "/", "kg_health_visible": True, "board_focus": False, "passed": True})
            edition_count += len(cases)
        if verify_artifacts:
            raw = verify_file(root, observed["browser_log"]).read_text(encoding="utf-8-sig")
            heading, result, command = raw.split("\n", 2)
            code, fence, _ = command.partition("\n```\n")
            if heading != "### Result" or json.loads(result) != browser or (
                not fence or code != f"### Ran Playwright code\n```js\nawait ({browser_source}\n)(page);"
            ):
                raise ValueError(f"Installed browser observations differ for {edition}")
            for key, expected_proof in (
                ("fixture_terminal", server),
                ("storage_before", {"storage": observed["storage"], "documents": documents}),
                ("storage_after", {"storage": observed["storage"]}),
            ):
                if json.loads(verify_file(root, observed[key]).read_bytes()) != expected_proof:
                    raise ValueError(f"Installed navigation evidence differs for {edition} {key}")
            shutdown = verify_file(root, observed["shutdown_log"]).read_text(encoding="utf-8")
            if shutdown.count("Application shutdown complete.") != 2 or shutdown.count("Finished server process") != 2:
                raise ValueError(f"Installed navigation listener shutdown is incomplete for {edition}")
            for proof in (observed["screenshot"], *server["wheels"].values()):
                verify_file(root, proof)
    replay = json.loads((root / UI_NAVIGATION_EXTRACTOR).read_bytes())
    extractor = f"files:lite:{NAVIGATION_EXTRACTOR}"
    same_ids("UI navigation extractor evidence link", (extractor,),
             (identity for identity, entry in entries.items() if UI_NAVIGATION_EXTRACTOR in entry["evidence"]))
    files = NAVIGATION_EXTRACTOR_SOURCES + (UI_NAVIGATION,)
    for ref in ("HEAD", replay["candidate"]):
        blobs = git("rev-parse", *(f"{ref}:{path}" for path in files)).decode().splitlines()
        require_fields(f"UI navigation extractor {ref}", replay["source_blobs"], dict(zip(files, blobs, strict=True)))
    declarations = json.loads((root / UI_DECLARATION_EVIDENCE).read_bytes())
    absence_review = json.loads((root / UI_ABSENCE_REVIEW).read_bytes())
    expected_output = {
        "baseline": pinned_community, "candidate": replay["candidate"], "typescript": report["typescript"],
        "checkedFiles": declarations["checked_files"], "checkedDeclarations": declarations["checked_declarations"],
        "checkedModules": declarations["checked_modules"], "differences": [],
        "reviewedAbsences": len({identity for group in absence_review["groups"] for identity in group["declarations"]}),
    }
    require_fields("UI navigation extractor replay", replay, {"output": expected_output})
    if verify_artifacts:
        actual = json.loads(verify_file(root, replay["log"]).read_text(encoding="utf-8-sig"))
        exit_code = verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip()
        if actual != expected_output or exit_code != "0":
            raise ValueError("UI navigation extractor did not reproduce the pinned comparison")
    return {"spa_routes": len(routes), "sdlc_tabs": len(stages), "ui_inventory_rows": len(expected),
            "tagged_source_files": len(report["baseline_definitions"]), "browser_scenarios": edition_count,
            "extractor_replayed": True,
            "inherited_close_behavior": runtime["decision"]}


def verify_ui_captures(root: Path, ui: dict[str, dict], catalog: dict) -> dict:
    _, pinned, _ = BASELINES["community"]
    require_fields("UI capture catalog", catalog, {"baseline_commit": pinned})
    entries = catalog["entries"]
    same_ids("UI capture bindings", entries, (key for key, row in ui.items() if row["screenshot_baseline"]))
    additional = catalog.get("additional_captures", {})
    if missing := additional.keys() - entries.keys():
        raise ValueError(f"Additional UI captures lack a primary declaration: {sorted(missing)}")
    references = [(identity, entry) for identity, entry in entries.items()]
    for identity, views in additional.items():
        primary = entries[identity]["path"]
        view_names = {entry["view"] for entry in views}
        view_paths = {entry["path"] for entry in views}
        if not views or "" in view_names or len(view_names) != len(views) or len(view_paths) != len(views) or primary in view_paths:
            raise ValueError(f"Missing or duplicate UI views for {identity}")
        references.extend((identity, entry) for entry in views)
    same_ids("UI capture reports", catalog["sources"], (entry["source"] for _, entry in references))

    sources = {}
    for name, record in catalog["sources"].items():
        relative = Path(record["report"])
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or relative.parts[:1] != ("inventory",) or path.suffix != ".json":
            raise ValueError(f"Invalid baseline UI report path: {relative}")
        document = json.loads(path.read_bytes())
        if json_pointer(document, record["commit_pointer"]) != pinned:
            raise ValueError(f"UI capture report does not refer to the pinned Community commit: {relative}")
        sources[name] = document

    hashes = {}
    for identity, entry in entries.items():
        require_fields(identity, ui[identity], {"screenshot_baseline": entry["path"]})
    for identity, entry in references:
        capture = entry["path"]
        relative = Path(capture)
        path = (root / relative).resolve()
        baseline_folder = any(
            folder == "baseline" or folder.endswith("-baseline") for folder in relative.parts[2:-1]
        )
        path_pointer = entry.get("path_pointer", "")
        tagged_capture = (
            relative.parent.name == "tag"
            and (
                path_pointer.startswith((
                    "/screenshots/tag/", "/paired_browser/tag/screenshots/", "/paired_results/tag/screenshots/",
                ))
                or entry["sha256_pointer"] == "/captures/" + capture.replace("~", "~0").replace("/", "~1")
            )
            or relative.parent.name == "tagged"
            and path_pointer.startswith("/qualified_replay/editions/tagged/screenshots/")
        )
        if (not path.is_relative_to(root) or relative.parts[:2] != ("output", "playwright")
                or not (baseline_folder or tagged_capture) or path.suffix != ".png"):
            raise ValueError(f"Invalid baseline screenshot path for {identity}: {capture}")
        source = sources[entry["source"]]
        if "path_pointer" in entry and json_pointer(source, entry["path_pointer"]) != capture:
            raise ValueError(f"Screenshot differs from its tagged evidence path: {capture}")
        if capture not in hashes:
            with path.open("rb") as image:
                hashes[capture] = file_digest(image, "sha256").hexdigest()
        if hashes[capture] != json_pointer(source, entry["sha256_pointer"]):
            raise ValueError(f"Baseline UI screenshot checksum disagrees with its report: {capture}")
    return {
        "ui_baseline_capture_bindings": len(entries),
        "ui_baseline_capture_files": len(hashes),
        "ui_baseline_additional_capture_bindings": len(references) - len(entries),
    }


def verify_contextual_frames(root: Path, evidence: dict, frames: dict) -> None:
    for edition, witnesses in evidence["editions"].items():
        same_ids(f"{edition} contextual screenshots", frames, witnesses["screenshots"])
        for name, image in witnesses["screenshots"].items():
            raw = verify_file(root, image).read_bytes()
            if raw[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" or list(unpack(">II", raw[16:24])) != frames[name]:
                raise ValueError(f"Invalid contextual screenshot dimensions for {edition} {name}")
    same_ids("Contextual screenshot comparison", frames, evidence["visual_comparison"])
    for name, comparison in evidence["visual_comparison"].items():
        width, height = frames[name]
        require_fields(name, comparison, {"size": [width, height], "total_pixels": width * height})
        if not 0 <= comparison["changed_pixels"] <= comparison["total_pixels"]:
            raise ValueError(f"Contextual screenshot pixel count exceeds frame size: {name}")


def verify_architecture_connection_panel(root: Path, evidence: dict, site: str, viewports: dict) -> dict:
    panel = evidence["architecture_connection"]
    require_fields("Architecture connection panel", panel, {"site": site, "original_stores_used": False})
    verify_file(root, panel["fixture_runner"])
    verify_file(root, panel["browser_driver"])
    same_ids("Architecture connection panel editions", evidence["editions"], panel["editions"])
    frames = {f"connection-panel-{width}.png": [width, height] for width, height in viewports.values()}
    verify_contextual_frames(root, panel, frames)

    writes = [{"method": "PATCH", "path": "/api/v1/architecture/{id}"}] * len(viewports)
    stored_by_edition = {}
    overflow_by_edition = {}
    for edition, witnesses in panel["editions"].items():
        require_fields(edition, witnesses, {"installation": evidence["editions"][edition]["installation"]})
        verify_file(root, witnesses["installation"])
        browser = json.loads(verify_file(root, witnesses["browser"]).read_bytes())
        store = json.loads(verify_file(root, witnesses["readbacks"]).read_bytes())
        require_fields(edition, browser, {"writes": writes})
        require_fields(edition, store, {
            "edition": edition, "original_stores_used": False, "sqlite_integrity": "ok",
        })
        if store["restart"] != store["after"]:
            raise ValueError(f"Saved architecture connection differs after restart for {edition}")
        if not browser["browserVersion"] or len(browser["runs"]) != len(viewports):
            raise ValueError(f"Missing architecture connection browser cases for {edition}")
        for phase in ("before", "after"):
            same_ids(f"{edition} architecture connection {phase} readbacks",
                     (name.title() for name in viewports), store[phase])
        interface = [store["interface_id"]]
        overflow = {}
        for (viewport, (width, height)), run in zip(viewports.items(), browser["runs"], strict=True):
            before, saved = (store[phase][viewport.title()] for phase in ("before", "after"))
            require_fields(edition, run, {
                "width": width, "height": height, "selectedBy": "pointer" if viewport == "desktop" else "enter",
                "interfaceSelected": True, "connectionType": "elbow", "versionGuard": before["version"],
                "status": 200,
            })
            if before["interfaces"] != interface or {"connectionType", "linkedInterfaceIds"} & before["connection"].keys():
                raise ValueError(f"Architecture connection fixture starts with recorded edits for {edition}")
            expected = {**before, "version": before["version"] + 1, "connection": {
                **before["connection"], "connectionType": "elbow", "linkedInterfaceIds": interface,
            }}
            if saved != expected:
                raise ValueError(f"Architecture connection save did not preserve unrelated fields for {edition} {viewport}")
            panel_bounds, selector = run["panelBounds"], run["selectorBounds"]
            if not (panel_bounds["x"] >= 0 and panel_bounds["width"] > 0
                    and 0 <= panel_bounds["y"] < panel_bounds["y"] + panel_bounds["height"] <= height):
                raise ValueError(f"Invalid architecture connection panel bounds for {edition} {viewport}")
            overflow[viewport] = max(0, panel_bounds["x"] + panel_bounds["width"] - width)
            if not (0 <= selector["x"] < selector["x"] + selector["width"] <= width
                    and 0 <= selector["y"] < selector["y"] + selector["height"] <= height):
                raise ValueError(f"Architecture connection selector is outside the viewport for {edition} {viewport}")
        overflow_by_edition[edition] = overflow
        stored_by_edition[edition] = {
            viewport: {key: value for key, value in readback.items() if key != "diagram"}
            for viewport, readback in store["after"].items()
        }
    if stored_by_edition["baseline"] != stored_by_edition["lite"]:
        raise ValueError("Stored architecture connections differ between editions")
    expected_overflow = {edition: dict.fromkeys(viewports, pixels) for edition, pixels in (("baseline", 15), ("lite", 0))}
    if overflow_by_edition != expected_overflow:
        raise ValueError("Recorded architecture connection panel overflow differs")
    return {
        "architecture_connection_capture_pairs": len(frames),
        "architecture_connection_persisted_edits": len(writes) * len(panel["editions"]),
    }


def verify_contextual_controls(root: Path, ui: dict, tagged: dict, controls: list[dict]) -> dict:
    kinds = {row["kind"]: row for row in controls}
    same_ids("Tagged contextual controls", ("architecture-connection", "mention-suggestions", "spec-filter"),
             (row["kind"] for row in controls))
    if len(kinds) != len(controls):
        raise ValueError("Duplicate tagged contextual control")
    for row in controls:
        line, column, path = row["line"], row["column"], row["path"]
        expected = ui[row["declaration"]]
        require_fields(row["kind"], row, {
            "id": f"{path}:{line}:{column}", "path": expected["path"], "git_blob": expected["git_blob"],
        })
        source = git("show", f'{tagged["baseline_commit"]}:{path}').decode().splitlines()
        if not (int(expected["line"]) <= line <= len(source) and column > 0
                and source[line - 1][column - 1:].startswith("<" + row["jsx_tag"] + " ")
                and "{" + row["guard"] + " && (" in source[line - 2]):
            raise ValueError(f'The tagged {row["kind"]} JSX site differs from its source')

    evidence = json.loads((root / "inventory/r5-contextual-controls-viewports.json").read_bytes())
    viewports = {"desktop": [1440, 960], "mobile": [390, 844]}
    captions = {"spec-filter": "kanban-filter", "mention-suggestions": "mention-suggestions"}
    sites = {kind: kinds[kind]["id"] for kind in captions}
    release = json.loads((root / "inventory/r5-entity-export-viewport-pair.json").read_bytes())
    require_fields("Contextual browser controls", evidence, {
        "baseline_commit": tagged["baseline_commit"], "viewports": viewports, "sites": sites,
        "lite_runtime_payload_source": release["lite_runtime_payload_source"],
        "fixture_runner": release["fixture_runner"], "installation_evidence": release["installation_evidence"],
        "original_stores_used": False,
    })
    for proof in ("fixture_runner", "linked_card_setup", "browser_driver"):
        verify_file(root, evidence[proof])
    same_ids("Contextual control editions", ("baseline", "lite"), evidence["editions"])
    frames = {f"{prefix}-{width}.png": [width, height] for prefix in captions.values()
              for width, height in viewports.values()}
    browser_results = {}
    for edition, witnesses in evidence["editions"].items():
        require_fields(edition, witnesses, {
            "installation": release["keyboard_dismissal"]["observations"][edition]["installation"],
        })
        verify_file(root, witnesses["installation"])
        observed = json.loads(verify_file(root, witnesses["browser"]).read_bytes())
        readback = json.loads(verify_file(root, witnesses["readbacks"]).read_bytes())
        linked_card = json.loads(verify_file(root, witnesses["linked_card"]).read_bytes())
        require_fields(edition, readback, {
            "edition": edition, "original_stores_used": False, "sqlite_integrity": "ok",
            "after": readback["before"], "restart": readback["before"],
        })
        require_fields(edition, linked_card, {
            "edition": edition, "spec_id": readback["before"]["spec"]["id"], "spec_unchanged": True,
        })
        require_fields(edition, observed, {
            "subjectWrites": 0,
            "runs": [{
                "width": width, "height": height,
                "specFilter": {
                    "searchFocused": True, "matchingSpec": True, "filterSelected": True, "cleared": True,
                    "escapeClosed": False, "withinHorizontalViewport": True,
                },
                "mentionSuggestions": {
                    "ownerListed": True, "escapeDismissed": True, "restoredInput": True, "insertedOnEnter": True,
                    "withinHorizontalViewport": True,
                },
            } for width, height in viewports.values()],
        })
        browser_results[edition] = observed
    if browser_results["baseline"] != browser_results["lite"]:
        raise ValueError("Contextual control observations differ between editions")
    verify_contextual_frames(root, evidence, frames)
    architecture = verify_architecture_connection_panel(root, evidence, kinds["architecture-connection"]["id"], viewports)
    return {
        "contextual_source_sites": len(controls),
        "contextual_capture_pairs": len(frames) + architecture["architecture_connection_capture_pairs"],
        **architecture,
    }


def verify_ui_overlay_inventory(root: Path, ui: dict, capture_catalog: dict, report: dict, navigation: dict,
                                *, verify_artifacts: bool) -> dict:
    require_fields("Tagged overlay inventory", report, {
        "baseline_commit": capture_catalog["baseline_commit"], "typescript": navigation["typescript"],
    })
    overlays = report["overlays"]
    named = report["named_renderers"]
    guarded = report["inline_menus"]
    controls = report["contextual_controls"]
    renderers = [*overlays, *named]
    all_sites = [*renderers, *guarded]
    if len({site["id"] for site in all_sites}) != len(all_sites):
        raise ValueError("A tagged JSX site was recorded as more than one overlay")

    def verify_source(site):
        row = ui[site["declaration"]]
        require_fields(row["id"], site, {"path": row["path"], "git_blob": row["git_blob"]})
        if not int(row["line"]) <= site["line"] or site["column"] <= 0:
            raise ValueError(f"Invalid JSX source location for {row['id']}")

    for site in all_sites:
        verify_source(site)
        identity = site["declaration"]
        require_fields(identity, site, {
            "id": f"{site['path']}:{site['line']}:{site['column']}",
            "primary_capture": capture_catalog["entries"].get(identity, {}).get("path"),
            "additional_capture_count": len(capture_catalog["additional_captures"].get(identity, ())),
        })
        for caller in site.get("component_uses", ()):
            verify_source(caller)

    expected = {
        "explicit_overlays": len(overlays),
        "explicit_dialogs": sum(bool({"dialog", "alertdialog"} & set(site["roles"])) for site in overlays),
        "explicit_menus": sum("menu" in site["roles"] for site in overlays),
        "additional_named_renderers": len(named),
        "inline_menu_branches": len(guarded),
        "contextual_controls": len(controls),
        "renderer_declarations": len({site["declaration"] for site in all_sites}),
        "renderers_without_capture": len({site["declaration"] for site in all_sites if not site["primary_capture"]}),
        "renderers_without_resolved_jsx_calls": len({site["declaration"] for site in renderers if not site["component_uses"]}),
        "component_uses": sum(len(site["component_uses"]) for site in renderers),
    }
    require_fields("Tagged overlay counts", report["counts"], expected)
    if verify_artifacts:
        evidence = json.loads((root / "inventory/evidence/tagged-ui-overlays/observed.json").read_bytes())
        omission = evidence["omission_control"]
        require_fields("Overlay omission control", omission, {
            "removed": "ui_components:community:frontend/src/components/knowledge/NodeDetailModal.tsx#ScopedNodeDetail::35",
        })
        if omission["removed"] not in {site["declaration"] for site in overlays} or (
            verify_file(root, omission["exit"]).read_text().strip() != "1"
            or "Error: Pinned UI overlay inventory differs from replay"
            not in verify_file(root, omission["log"]).read_text(encoding="utf-8")
        ):
            raise ValueError("The source replay did not reject a missing tagged overlay")
        tests = evidence["component_tests"]
        log = verify_file(root, tests["log"]).read_text(encoding="utf-8")
        if (verify_file(root, tests["exit"]).read_text().strip() != "0"
                or f"{tests['passed']} passed ({tests['passed']})" not in log
                or any(not (root / path).is_file() for path in tests["suite_paths"])):
            raise ValueError("Focused overlay component tests did not pass")
    return {**report["counts"], **verify_contextual_controls(root, ui, report, controls)}


def verify_ui_renderer_inventory(root: Path, ui: dict, captures: dict, overlays: dict, navigation: dict,
                                 report: dict) -> dict:
    require_fields("Tagged renderer inventory", report, {
        "baseline_commit": captures["baseline_commit"], "typescript": overlays["typescript"],
    })
    declarations = report["declarations"]
    screens = {item["declaration"] for item in navigation["navigation_captures"]}
    overlay_roots = {item["declaration"] for section in ("overlays", "named_renderers", "inline_menus")
                     for item in overlays[section]}
    if not (screens | overlay_roots) <= declarations.keys():
        raise ValueError("The tagged renderer inventory omits a screen or overlay")

    counts = Counter({key: 0 for key in (
        "screens", "overlays", "components", "with_primary_capture", "without_primary_capture",
        "without_direct_screen_path", "missing_screen_capture", "missing_overlay_capture",
    )})
    for identity, renderer in declarations.items():
        row = ui[identity]
        role = "screen" if identity in screens else "overlay" if identity in overlay_roots else "component"
        primary = captures["entries"].get(identity, {}).get("path")
        require_fields(identity, renderer, {
            "path": row["path"], "git_blob": row["git_blob"], "role": role, "primary_capture": primary,
            "additional_capture_count": len(captures["additional_captures"].get(identity, ())),
        })
        location = renderer["first_jsx"]
        if location["line"] < int(row["line"]) or location["column"] < 1 or renderer["jsx_sites"] < 1:
            raise ValueError(f"Invalid JSX renderer source coordinate: {identity}")
        for field, reverse in (("callers", "children"), ("children", "callers")):
            edges = renderer[field]
            if edges != sorted(set(edges)) or identity in edges or any(
                neighbor not in declarations or identity not in declarations[neighbor][reverse]
                for neighbor in edges
            ):
                raise ValueError(f"Invalid direct JSX {field} for {identity}")
        counts[role + "s"] += 1
        counts["with_primary_capture" if primary else "without_primary_capture"] += 1
        if role != "component" and not primary:
            counts[f"missing_{role}_capture"] += 1

    source_cache = {}

    def source_at(site, row):
        require_fields("Tagged renderer host source", site, {"path": row["path"], "git_blob": row["git_blob"]})
        path = site["path"]
        if path not in source_cache:
            source_cache[path] = git("show", f"{captures['baseline_commit']}:{path}").decode("utf-8")
        source = source_cache[path]
        lines = source.splitlines()
        line, column = site["line"], site["column"]
        if not (1 <= line <= len(lines) and 1 <= column <= len(lines[line - 1])):
            raise ValueError(f"Invalid tagged renderer source location: {path}:{line}:{column}")
        return source, lines[line - 1][column - 1:]

    mount_id = "ui_components:community:frontend/src/main.tsx#<module>::1"
    same_ids("Tagged React mounts", (mount_id,), (site["declaration"] for site in report["mounts"]))
    mount, = report["mounts"]
    _, source_line = source_at(mount, ui[mount_id])
    if not source_line.startswith("createRoot(") or ".render(" not in source_line:
        raise ValueError("The tagged application mount does not call React render")

    host_children = defaultdict(set)
    bindings = report["react_flow_node_bindings"]
    for site in bindings:
        owner, renderer = site["owner"], site["renderer"]
        if owner not in declarations or renderer not in declarations or owner == renderer:
            raise ValueError("Invalid tagged React Flow renderer binding")
        source, source_line = source_at(site, ui[owner])
        entry = rf'{re.escape(site["node_type"])}\s*:\s*{re.escape(ui[renderer]["symbol"])}\b'
        if not source_line.startswith("<ReactFlow") or not re.search(entry, source):
            raise ValueError("The tagged React Flow node binding differs from its source")
        host_children[owner].add(renderer)
    if sum(map(len, host_children.values())) != len(bindings):
        raise ValueError("Duplicate tagged React Flow renderer binding")
    content = report["graph_help_registry"]
    owner, renderer = content["owner"], content["renderer"]
    if (owner not in declarations or renderer not in declarations or ui[owner]["symbol"] != "KGHelpModal"
            or ui[renderer]["symbol"] != "KG_HELP_SECTIONS"):
        raise ValueError("Invalid tagged Knowledge Graph Help body registry")
    _, source_line = source_at(content, ui[owner])
    if not source_line.startswith("current.body.node"):
        raise ValueError("Invalid tagged Knowledge Graph Help body slot")
    host_children[owner].add(renderer)
    value_pairs = set()
    for site in report["jsx_value_bindings"]:
        owner, renderer = site["owner"], site["renderer"]
        if owner not in declarations or renderer not in declarations or owner == renderer:
            raise ValueError("Invalid tagged JSX value owner or renderer")
        _, line = source_at(site, ui[owner])
        if (owner, renderer) in value_pairs or not line.startswith(site["expression"].splitlines()[0]):
            raise ValueError(f"Invalid tagged JSX value reference for {owner}")
        value_pairs.add((owner, renderer))
        host_children[owner].add(renderer)

    def descend(roots, host_edges, boundaries=frozenset()):
        reachable = set(roots)
        pending = list(roots)
        while pending:
            identity = pending.pop()
            children = set(declarations[identity]["children"]) | host_edges.get(identity, set())
            novel = children - reachable - boundaries
            reachable.update(novel)
            pending.extend(novel)
        return reachable

    reachable = descend(screens, {})
    application_paths = descend(screens | {mount_id}, host_children)
    same_ids("Tagged direct screen JSX paths", reachable, (
        identity for identity, renderer in declarations.items() if renderer["direct_screen_path"]
    ))
    same_ids("Tagged application JSX paths", application_paths, (
        identity for identity, renderer in declarations.items() if renderer["application_path"]
    ))
    entrypoints = {entry["declaration"]: {"type": entry["type"], "identity": entry["identity"]}
                   for entry in navigation["navigation_captures"]}
    entrypoints.update({identity: {"type": "overlay"} for identity in (overlay_roots & application_paths) - screens})
    entrypoints[mount_id] = {"type": "mount"}
    require_fields("Tagged JSX entrypoints", report, {"entrypoints": entrypoints})
    boundaries = set(entrypoints)
    source_entrypoints = defaultdict(list)
    for entrypoint in sorted(entrypoints):
        for identity in descend({entrypoint}, host_children, boundaries):
            source_entrypoints[identity].append(entrypoint)
    same_ids("Tagged JSX entrypoint reachability", application_paths, source_entrypoints)
    for identity, renderer in declarations.items():
        require_fields(identity, renderer, {"source_entrypoints": source_entrypoints.get(identity, [])})

    report_name = "r5-ui-bundle-module-verification.json"
    bundle = json.loads((root / INVENTORY / report_name).read_bytes())
    rebuilt_modules = set(bundle["common_chunk_modules"]) | set(
        bundle["preset_modules_excluded_from_lite_build"]["community_importers"]
    )
    require_fields("Tagged renderer rebuild", bundle["community"], {"source_commit": captures["baseline_commit"]})
    require_fields("Tagged chunk assignment count", bundle["module_counts"]["assigned_to_output_chunks"], {
        "community": len(rebuilt_modules),
    })
    unlinked = sorted(declarations.keys() - application_paths)
    unlinked_in_chunks = [identity for identity in unlinked if declarations[identity]["path"] in rebuilt_modules]
    require_fields("Unlinked JSX module assignments", report["unlinked_by_module_assignment"], {
        "report": report_name,
        "in_rebuilt_chunks": unlinked_in_chunks,
        "outside_rebuilt_chunks": [identity for identity in unlinked if declarations[identity]["path"] not in rebuilt_modules],
    })
    references = report["unlinked_by_module_assignment"]["in_rebuilt_source_references"]
    same_ids("Unlinked JSX source references", unlinked_in_chunks, references)
    ui_paths = {row["path"]: row for row in ui.values()}
    for sites in references.values():
        for site in sites:
            _, line = source_at(site, ui_paths[site["path"]])
            if site["kind"] not in {"import", "export", "reference"} or not line.startswith(site["identifier"]):
                raise ValueError("Incorrect tagged identifier in the unlinked JSX review")
    counts.update(
        renderers=len(declarations), without_direct_screen_path=len(declarations) - len(reachable),
        application_mounts=1, react_flow_node_bindings=len(bindings), graph_help_registries=1,
        jsx_value_bindings=len(value_pairs),
        without_application_path=len(declarations) - len(application_paths),
        source_entrypoints=len(entrypoints),
        multiple_source_entrypoints=sum(len(entries) > 1 for entries in source_entrypoints.values()),
    )
    require_fields("Tagged renderer counts", report["counts"], dict(counts))
    return dict(counts)


def verify_unlinked_ui_renderers(root: Path, matrix: dict, tagged: dict, report: dict) -> dict:
    """Check source preservation, paired build evidence, and component test bindings."""
    unlinked = {identity: entry["path"] for identity, entry in tagged["declarations"].items()
                if not entry["application_path"]}
    require_fields("Unlinked JSX scope", report, {
        "declarations": unlinked, "tagged_community": tagged["baseline_commit"],
    })
    modules = report["modules"]
    same_ids("Unlinked JSX modules", unlinked.values(), modules)
    current_tree = tree_files("HEAD")
    for identity, path in unlinked.items():
        require_fields(identity, matrix[identity], {"disposition": "KEEP"})
        require_fields(identity, modules[path], {
            "shared_git_blob": tagged["declarations"][identity]["git_blob"],
        })
        if current_tree.get(path, (None, None))[1] != modules[path]["shared_git_blob"]:
            raise ValueError(f"Unlinked JSX source has changed: {path}")

    payload = json.loads(decompress(verify_file(root, report["observations"]).read_bytes()))
    tests = report["tests"]
    for proof in (tests["fixture"], tests["fixture_config"], report["local_builds"]["runner"]):
        verify_replay_source(root, proof)
    baseline_tree = tree_files(tagged["baseline_commit"])
    fixture_path = tests["fixture"]["path"]
    fixture_blob = git("hash-object", f"--path={fixture_path}", str(root / fixture_path)).decode().strip()
    for edition, source_tree in (("community", baseline_tree), ("lite", current_tree)):
        build = payload["builds"][edition]
        require_fields(f"{edition} JSX build", build, {
            "commit": report["local_build_source"][edition], "auth_mode": "local",
        })
        suites = payload["test_suites"][edition]
        for path, suite in suites.items():
            expected_blob = (fixture_blob
                             if path == tests["fixture"]["path"] else source_tree[path][1])
            if suite["blob"] != expected_blob or not suite["passed"]:
                raise ValueError(f"Unlinked JSX test evidence has changed: {edition} {path}")
        require_fields(f"{edition} JSX tests", tests[edition], {
            "files": len(suites), "passed": sum(len(suite["passed"]) for suite in suites.values()),
        })
        for path, module in modules.items():
            suite_paths = [module["paired_component_suite"]]
            if "additional_paired_suite" in module:
                suite_paths.append(module["additional_paired_suite"])
            if any(suite_path not in suites for suite_path in suite_paths):
                raise ValueError(f"Unlinked JSX module is missing a test binding: {path}")
            assignments = build["modules"].get(path, ())
            require_fields(f"{edition} build module {path}", module["both_local_builds"], {
                "loaded": path in build["loaded"], "assigned": bool(assignments),
                "rendered_length": sum(assignment["renderedLength"] for assignment in assignments),
                "rendered_exports": sorted({name for assignment in assignments for name in assignment["renderedExports"]}),
            })

    lite_assets = payload["builds"]["lite"]["assets"]
    for path, asset in lite_assets.items():
        data = (root / "src/pulse_lite/frontend_dist" / path).read_bytes()
        require_fields(f"Rebuilt Lite asset {path}", asset, {"bytes": len(data), "sha256": sha256(data).hexdigest()})
    require_fields("Lite rebuilt assets", report["local_builds"], {
        "lite_build_assets_matching_the_wheel": len(lite_assets),
    })
    assigned = {path for path, module in modules.items() if module["both_local_builds"]["assigned"]}
    counts = {
        "declarations": len(unlinked), "source_files": len(modules),
        "declarations_in_assigned_modules": sum(path in assigned for path in unlinked.values()),
        "declarations_in_modules_outside_local_builds": sum(
            not modules[path]["both_local_builds"]["loaded"] for path in unlinked.values()
        ),
        "assigned_modules": len(assigned),
        "assigned_modules_with_rendered_code": sum(
            module["both_local_builds"]["rendered_length"] > 0 for module in modules.values()
        ),
    }
    require_fields("Unlinked JSX evidence counts", report["counts"], counts)
    return counts


def build_a02_inventory_qualification(
    tagged: dict, direct_captures: dict, stage: dict, unlinked: dict, inventory_counts: dict,
) -> dict:
    """Give every JSX renderer a source and capture context."""
    declarations = tagged["declarations"]
    mount, = (entry["declaration"] for entry in tagged["mounts"])
    same_ids("Detached JSX declarations", (key for key, row in declarations.items() if not row["application_path"]),
             unlinked["declarations"])
    boot_source = {}
    for path in ("frontend/src/main.tsx", "frontend/src/contexts/ApiContext.tsx"):
        original = git("rev-parse", f"{tagged['baseline_commit']}:{path}").decode().strip()
        for commit in (stage["product_source"], "HEAD"):
            if git("rev-parse", f"{commit}:{path}").decode().strip() != original:
                raise ValueError(f"Application bootstrap source differs: {path}")
        boot_source[path] = original

    capture_roots = {
        identity: {"kind": entry["type"], "primary_capture": declarations[identity]["primary_capture"]}
        for identity, entry in tagged["entrypoints"].items()
    }
    same_ids("Application capture entrypoints without a direct image",
             (identity for identity, row in capture_roots.items() if row["primary_capture"] is None), [mount])

    counts = Counter()
    records = {}
    for identity, renderer in sorted(declarations.items()):
        primary = renderer["primary_capture"]
        if primary != direct_captures.get(identity, {}).get("path"):
            raise ValueError(f"Tagged renderer image is missing: {identity}")
        entries = renderer["source_entrypoints"]
        context_roots = [entry for entry in entries if capture_roots[entry]["primary_capture"] is not None]
        if primary is not None:
            method = "direct_capture"
        elif identity in unlinked["declarations"]:
            method = "isolated_component_check"
        elif context_roots:
            method = "captured_entrypoint"
        elif entries == [mount] and renderer["path"] in boot_source:
            method = "installed_bootstrap"
        else:
            raise ValueError(f"Tagged renderer has no capture context: {identity}")
        counts[method] += 1
        records[identity] = {
            "method": method,
            "primary_capture": primary,
            "capture_entrypoints": context_roots,
        }

    return {
        "criterion": "A02",
        "scope": "Inventory of the pinned tool, REST, UI, domain and gate surfaces. Context captures identify the enclosing entrypoint and source path. The acceptance register tracks individual behavior separately.",
        "tagged_sources": {edition: value[1] for edition, value in BASELINES.items()},
        "inventory_counts": inventory_counts,
        "evidence": {
            "source_tables": "inventory/r5-frozen-tagged-source-replay.json",
            "tools_and_schemas": "inventory/r5-native-mcp-source-verification.json",
            "rest_registrations_and_handlers": "inventory/baseline-rest-handler-bindings.json",
            "rest_openapi": "inventory/baseline-openapi.json",
            "ui_declarations": "inventory/ui_components.csv",
            "ui_renderers": "inventory/r5-tagged-ui-renderers.json",
            "tagged_capture_bindings": "inventory/ui-baseline-captures.json",
            "ui_rest_consumers": "inventory/r5-tagged-ui-rest-entrypoints.json",
            "detached_renderers": "inventory/r5-unlinked-jsx-renderers.json",
            "installed_bootstrap": "inventory/r5-board-stage-keyboard-verification.json",
            "domain_declarations": "inventory/domain.csv",
            "domain_relations": "inventory/baseline-relational-domain.json",
            "state_transitions": "inventory/r5-sdlc-transition-census.json",
            "persistence_schema": "inventory/r5-sqlite-schema-object-inventory.json",
            "migrations": "inventory/r5-installed-storage-migration-chain.json",
            "gate_contracts_and_settings": "GATE_MATRIX.csv",
            "gate_candidates": "inventory/r5-gate-candidate-final-review.json",
        },
        "capture_counts": dict(counts),
        "context_entrypoints": capture_roots,
        "bootstrap": {
            "entrypoint": mount,
            "product_source": stage["product_source"],
            "shared_git_blobs": boot_source,
            "installed_frames": {
                edition: {frame: payload["screenshots"][frame]["path"]
                          for frame in ("desktop-tasks.png", "mobile-tasks.png")}
                for edition, payload in stage["editions"].items()
            },
        },
        "renderers": records,
    }


def ui_navigation_capture_map(root: Path, ui: dict, captures: dict, screenshots: dict, navigation: dict) -> dict:
    sources = {
        key: json.loads((root / captures["sources"][key]["report"]).read_bytes())
        for key in ("installed_comparison", "installed_kg_routes")
    }
    overview = sources["installed_comparison"]
    kg = sources["installed_kg_routes"]["pairs"]
    routes = {
        "/": ("installed_comparison", overview["pairs"]["light"], "stories.png"),
        "/analytics": ("installed_comparison", overview["pairs"]["light"], "analytics.png"),
        "/kg-health": ("installed_kg_routes", kg, "kg-health"),
        "/cognitive-action-center": ("installed_kg_routes", kg, "cognitive-action-center"),
    }
    same_ids("Captured route definitions", routes, (route["path"] for route in navigation["routes"]))
    pairs = []
    for point_type, points in (("route", navigation["routes"]), ("board tab", navigation["stages"])):
        for point in points:
            component = point["component"]
            path, exported = component["path"], component["exported_as"]
            identity = point["path"] if point_type == "route" else point["id"]
            if identity == "/":
                pinned = navigation["baseline"]
                if not git("show", f"{pinned}:{path}").rstrip().endswith(b"export default App;"):
                    raise ValueError("The root route no longer exports the captured App declaration")
                candidates = [row for row in ui.values() if row["path"] == path
                              and row["symbol"] == "App" and row["id"] in captures["entries"]]
            else:
                candidates = [row for row in ui.values() if row["path"] == path and row["exported_as"] == exported]
            if len(candidates) != 1:
                raise ValueError(f"No exact renderer for {point_type} {identity}")
            declaration = candidates[0]["id"]
            source, selected, image = routes[identity] if point_type == "route" else (
                "installed_comparison", overview["populated_native_views"]["pairs"]["light"], f"{identity}-list.png",
            )
            bindings = [captures["entries"][declaration], *captures["additional_captures"].get(declaration, ())]
            observed = {}
            for viewport in ("desktop", "mobile"):
                pair = selected[f"{viewport}-{image}"]
                if not any(binding["source"] == source and binding["path"] == pair["baseline"]["path"]
                           for binding in bindings):
                    raise ValueError(f"Missing {viewport} renderer capture for {point_type} {identity}")
                size = pair.get("size", pair.get("viewport"))
                comparisons = {edition: pair[edition] for edition in ("baseline", "lite")}
                for entry in comparisons.values():
                    require_fields(entry["path"], screenshots["screenshots"][entry["path"]], {
                        "sha256": entry["sha256"], "width": size[0], "height": size[1],
                    })
                observed[viewport] = {
                    "size": size, "changed_pixels": pair.get("pixels_changed", pair.get("changed_pixels")), **comparisons,
                }
            pairs.append({"type": point_type, "identity": identity, "declaration": declaration,
                          "report": captures["sources"][source]["report"], "pairs": observed})
    return {"baseline_commit": navigation["baseline"], "navigation_captures": pairs}


def verify_overlay_viewport_captures(root: Path, overlays: dict, captures: dict, screenshots: dict,
                                    matrix: dict, report: dict) -> dict:
    require_fields("Overlay viewport baseline", report, {"baseline_commit": captures["baseline_commit"]})
    retained, presets = report["retained"], report["permission_presets"]
    if retained.keys() & presets.keys():
        raise ValueError("An overlay has both a Lite capture and a preset reachability entry")
    same_ids("Overlay viewport declarations", (
        row["declaration"] for group in ("overlays", "named_renderers", "inline_menus") for row in overlays[group]
    ), retained.keys() | presets.keys())
    source_names = {row["source"] for row in (*retained.values(), *presets.values())}
    sources = {name: json.loads((root / captures["sources"][name]["report"]).read_bytes()) for name in source_names}
    viewports = {
        "desktop": re.compile(r"desktop|1440|1280|1366", re.I),
        "mobile": re.compile(r"mobile|390|430|375", re.I),
    }

    def tagged_binding(identity, source, viewport, path):
        entries = [captures["entries"][identity], *captures["additional_captures"].get(identity, ())]
        matches = [
            row for row in entries if row["source"] == source and row["path"] == path
            and viewports[viewport].search(row.get("view", "") + " " + path)
        ]
        if len(matches) != 1:
            raise ValueError(f"No unique {viewport} capture binding for {identity}: {path}")
        return matches[0]

    def scenario(path):
        return re.sub(r"(^|[-_])(?:desktop|mobile|1440|1280|1366|390|430|375)(?=[-_]|$)", "",
                      Path(path).stem.lower()).strip("-_")

    for identity, record in retained.items():
        source = sources[record["source"]]
        same_ids(f"Overlay viewports for {identity}", viewports, record["pairs"])
        paths = set()
        for viewport, pair in record["pairs"].items():
            tagged = tagged_binding(identity, record["source"], viewport, pair["tagged_path"])
            lite = pair["lite"]
            path = json_pointer(source, lite["path_pointer"])
            if (not viewports[viewport].search(Path(path).name)
                    or not any(part == "lite" or part.endswith("-lite") for part in Path(path).parts[:-1])):
                raise ValueError(f"Invalid Lite {viewport} capture for {identity}: {path}")
            if any(scenario(pathname) != record["scenario"] for pathname in (tagged["path"], path)):
                raise ValueError(f"Overlay scenario differs for {identity} at {viewport}")
            for frame, digest in ((tagged["path"], json_pointer(source, tagged["sha256_pointer"])),
                                  (path, json_pointer(source, lite["sha256_pointer"]))):
                require_fields(frame, screenshots[frame], {"sha256": digest})
                paths.add(frame)
        if len(paths) != 4:
            raise ValueError(f"Repeated overlay frame for {identity}")

    preset_modules = json.loads((root / INVENTORY / "r5-ui-bundle-module-verification.json").read_bytes())[
        "preset_modules_excluded_from_lite_build"
    ]
    require_fields("Preset launch authority", preset_modules, {"authority": "R04"})
    same_ids("Preset renderer modules", ("PresetEditorModal.tsx", "PresetListModal.tsx"),
             (Path(matrix[identity]["path"]).name for identity in presets))
    for boundary in preset_modules["boundary_importers_in_matrix"]:
        if matrix[boundary]["disposition"] != "MODIFY" or "R04" not in matrix[boundary]["authority"].split("/"):
            raise ValueError(f"Missing R04 authority for preset launcher {boundary}")
    for identity, record in presets.items():
        path = matrix[identity]["path"]
        if matrix[identity]["disposition"] != "KEEP" or path not in preset_modules["community_importers"]:
            raise ValueError(f"Missing retained preset renderer evidence for {identity}")
        tagged = record["tagged_captures"]
        same_ids(f"Preset viewports for {identity}", viewports, tagged)
        source = sources[record["source"]]
        for viewport in viewports:
            binding = tagged_binding(identity, record["source"], viewport, tagged[viewport])
            require_fields(binding["path"], screenshots[binding["path"]], {
                "sha256": json_pointer(source, binding["sha256_pointer"]),
            })
            label = f"{viewport}-presets"
            for edition, controls in (("baseline", 1), ("lite", 0)):
                row, = (item for item in source["browser"][edition]["observations"]["cases"] if item["label"] == label)
                require_fields(f"{edition} {label}", row, {"passed": True, "presetControls": controls})
    return {"retained_with_desktop_and_mobile_pairs": len(retained), "permission_preset_renderers": len(presets)}


def verify_story_topic_menu(root: Path, overlays: dict, report: dict, *, verify_artifacts: bool) -> dict:
    path = "frontend/src/components/stories/StoriesPanel.tsx"
    menu, = (site for site in overlays["inline_menus"] if site["path"] == path)
    require_fields("Tagged Topic menu", menu, {"guard": "topicMenuOpen === topic.id"})
    viewports = {"desktop": [1440, 900], "mobile": [390, 844]}
    require_fields("Topic menu replay", report, {
        "baseline_commit": overlays["baseline_commit"], "original_stores_used": False, "viewports": viewports,
    })
    same_ids("Topic menu editions", ("baseline", "lite"), report["editions"])
    expected_frames = {f"{device}-{state}.png": size for device, size in viewports.items()
                       for state in ("topic-menu", "topic-edit", "topic-merge")}
    for edition, evidence in report["editions"].items():
        browser = evidence["browser"]
        require_fields("Topic menu browser", browser, {"edition": edition})
        same_ids("Topic menu viewports", viewports, browser["results"])
        same_ids("Topic menu screenshots", expected_frames, evidence["screenshots"])
        for device, size in viewports.items():
            case = browser["results"][device]
            require_fields(f"Topic menu {edition} {device}", case, {
                "viewport": dict(zip(("width", "height"), size, strict=True)),
                "actions": ["Edit details", "Merge into...", "Archive / delete"], "closesOnEscape": False,
                "editScoped": True, "targetSwitched": True, "mergeRequiresConfirmation": True,
                "archiveOpensEditor": True, "triggerToggles": True, "domainWrites": [],
            })
        if verify_artifacts:
            artifacts = evidence["artifacts"]
            log = verify_file(root, artifacts["browser.log"]).read_text(encoding="utf-8-sig")
            observed = json.loads(verify_file(root, artifacts["observed.json"]).read_bytes())
            observed_browser = json.loads(log.split("### Result", 1)[1].split("### Ran Playwright code", 1)[0])
            if (observed_browser != browser or observed["edition"] != edition
                    or observed["original_stores_used"] or observed["sqlite_integrity"] != "ok"
                    or observed["before"] != observed["after"] or observed["before"] != observed["restart"]
                    or set(observed["before"]) != {"Source topic for audit", "Target topic for audit"}):
                raise ValueError(f"Topic menu replay diverged from the archived results for {edition}")
            for proof in (artifacts["ready.json"], artifacts["browser.js"], *evidence["screenshots"].values()):
                verify_file(root, proof)
            for terminal in (artifacts["browser.exit"], evidence["server_exit"]):
                if verify_file(root, terminal).read_text(encoding="utf-8-sig").strip() != "0":
                    raise ValueError(f"Topic menu replay did not complete for {edition}")
    pixels = report["pixel_comparison"]["pairs"]
    same_ids("Topic menu pixel comparisons", expected_frames, pixels)
    for frame, (width, height) in expected_frames.items():
        require_fields(frame, pixels[frame], {"total_pixels": width * height, "changed_pixels": 0})
    tests = report["focused_tests"]
    require_fields("Topic menu tests", tests, {"passed": 19})
    if verify_artifacts:
        verify_file(root, report["fixture_runner"])
        if (verify_file(root, tests["exit"]).read_text(encoding="utf-8-sig").strip() != "0"
                or "19 passed (19)" not in verify_file(root, tests["log"]).read_text(encoding="utf-8-sig")):
            raise ValueError("Topic menu tests did not pass")
    return {"viewport_pairs": len(expected_frames), "pixel_identical_pairs": len(pixels), "focused_tests": tests["passed"]}


def verify_spec_validation_keyboard(root: Path, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    path = SPEC_VALIDATION_KEYBOARD_EVIDENCE.as_posix()
    report = json.loads((root / path).read_bytes())
    commit = report["source_commit"]
    for file, blob in report["source_git_blobs"].items():
        if git("rev-parse", f"{commit}:{file}").decode().strip() != blob:
            raise ValueError(f"Spec validation keyboard evidence uses a different source blob for {file}")
    diff = git("diff", "--name-only", report["preceding_checkout"], commit, "--", "frontend/src").decode().splitlines()
    same_ids("Spec validation keyboard source paths", report["source_git_blobs"], diff)
    linked = {identity for identity, row in entries.items() if path in row["evidence"]}
    same_ids("Spec validation keyboard links", linked, report["coverage_bindings"])
    if len(linked) != 9 or any(matrix[key]["disposition"] != "MODIFY" or "A62" not in matrix[key]["authority"]
                                for key in linked):
        raise ValueError("Spec validation keyboard matrix authority is incomplete")
    for edition in ("before", "after"):
        after = edition == "after"
        record = report[edition]
        steps = record["observations"]["steps"]
        if [step["width"] for step in steps] != [1440, 390] or record["observations"]["writes"]:
            raise ValueError(f"Spec validation keyboard coverage differs in {edition}")
        for step in steps:
            require_fields(f"Spec validation keyboard {edition}", step, {
                **dict.fromkeys(("named", "initialClose", "initialVisible", "explicitModal", "parentSuspended",
                                "backwardToCancel", "forwardToClose", "escapeRestoredFallback", "cancelRestoredOpener"),
                                after),
                "description": "Keyboard planning fixture · Edition 1" if after else None,
                "submitDisabled": True, "parentRestored": True, "escapeRestoredOpener": False,
            })
        if verify_artifacts:
            log = verify_file(root, record["log"]).read_text(encoding="utf-8-sig")
            observed = json.loads(log.split("### Result", 1)[1].split("### Ran Playwright code", 1)[0].strip())
            if observed != record["observations"]:
                raise ValueError(f"Spec validation keyboard log differs in {edition}")
            require_fields("Spec validation REST readback", json.loads(verify_file(root, record["readback"]).read_bytes()), {
                "unchanged": True, "status": "review", "version": 2, "edition": 1,
            })
            if verify_file(root, record["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
                raise ValueError(f"Spec validation browser replay failed in {edition}")
            if len(record["screenshots"]) != 2:
                raise ValueError(f"Missing validation dialog screenshots in {edition}")
            for screenshot in record["screenshots"]:
                verify_file(root, screenshot)
    package = report["package"]
    require_fields("Spec validation installed package", package, {
        "manifest_entries": 79, "openapi_operations": 463, "unchanged_non_frontend_members": 1409,
    })
    tests = report["frontend_tests"]
    require_fields("Spec validation frontend tests", tests, {"passed": 30, "files": 2})
    if verify_artifacts:
        for edition, wheel in report["wheels"].items():
            path = report.get("archive_paths", {}).get(edition, wheel["path"])
            verify_file(root, {**wheel, "path": path})
        for proof in (report["browser_runner"], report["serve_runner"],
                      report["ui_paths"], report["ui_declarations"], report["diagram_source"], package["runner"],
                      tests["log"], *report.get("historical_runners", ())):
            verify_file(root, proof)
        installed = json.loads(verify_file(root, package["observations"]).read_bytes())
        if (len(installed["assets"]) != package["manifest_entries"]
                or installed["openapi_sha256"] != package["openapi_sha256"]
                or installed["candidate_installed"]["wheel_sha256"] != report["wheels"]["after"]["sha256"]):
            raise ValueError("Spec validation package verification does not match the installed wheel")
        test_files, passed = passing_cases(verify_file(root, tests["junit"]))
        if len(test_files) != tests["files"] or passed.total() != tests["passed"]:
            raise ValueError("Spec validation frontend test results disagree with the report")
        if verify_file(root, tests["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
            raise ValueError("Spec validation frontend test process did not pass")
    return {"viewports": 2, "linked_surfaces": len(linked), "focused_tests": tests["passed"], "served_assets": 79}


def verify_ui_declaration_sources(root: Path, ui: dict, entries: dict) -> dict:
    report = json.loads((root / UI_DECLARATION_EVIDENCE).read_bytes())
    lock = json.loads((root / "frontend/package-lock.json").read_bytes())
    files = report["files"]
    require_fields("UI declaration source evidence", report, {
        "baseline": BASELINES["community"][1],
        "typescript": lock["packages"]["node_modules/typescript"]["version"],
        "checked_files": len(files),
    })
    identities = set()
    modules = set()
    current = tree_files("HEAD")
    for path, file in files.items():
        baseline_blob = file["baseline_blob"]
        candidate_blob = file["candidate_blob"]
        declarations = file["declarations"]
        module = file.get("module")
        if (not declarations and not module) or baseline_blob == candidate_blob or not all(
            re.fullmatch(r"[0-9a-f]{40}", blob) for blob in (baseline_blob, candidate_blob)
        ):
            raise ValueError(f"Invalid changed UI source comparison for {path}")
        if current.get(path, (None, None))[1] != candidate_blob:
            raise ValueError(f"UI declaration source evidence is stale for {path}")
        for identity, digest in declarations.items():
            if (identity in identities or identity not in ui or ui[identity]["symbol"] == "<module>"
                    or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise ValueError(f"Invalid UI declaration source witness for {identity}")
            require_fields(identity, ui[identity], {"path": path, "git_blob": baseline_blob})
            require_fields(identity, entries[identity], {"disposition": "KEEP"})
            identities.add(identity)
        if module:
            identity = module["id"]
            if identity != f"ui_components:community:{path}#<module>::1" or not re.fullmatch(
                r"[0-9a-f]{64}", module["digest"]
            ):
                raise ValueError(f"Invalid UI module source witness for {path}")
            require_fields(identity, ui[identity], {"path": path, "symbol": "<module>", "git_blob": baseline_blob})
            require_fields(identity, entries[identity], {"disposition": "KEEP"})
            modules.add(identity)
    require_fields("UI declaration source evidence", report, {
        "checked_declarations": len(identities), "checked_modules": len(modules),
    })
    linked = {identity for identity, entry in entries.items() if UI_DECLARATION_EVIDENCE.as_posix() in entry["evidence"]}
    same_ids("UI declaration and module source evidence links", identities | modules, linked)
    return {"checked_files": len(files), "checked_declarations": len(identities), "checked_modules": len(modules)}


def verify_packaged_diagram_resources(root: Path, candidates: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / PACKAGED_DIAGRAM_EVIDENCE).read_bytes())
    current_bundle = json.loads((root / GENERATED_FRONTEND_EVIDENCE).read_bytes())
    source = report["source"]
    require_fields("Pinned and current diagram bundles", source, {
        "baseline_commit": BASELINES["community"][1],
        "candidate_bundle_git_tree": current_bundle["frontend_git_tree"],
    })
    require_fields("Current diagram runtime evidence", report, {
        "candidate_commit": current_bundle["source_commit"],
        "lite_wheel_build_commit": current_bundle["source_commit"],
        "current_lite_http_probe": {**current_bundle["served"], "script": current_bundle["runner"]["path"]},
    })
    if verify_artifacts:
        capture = json.loads(verify_file(root, current_bundle["served"]).read_bytes())
        if capture["wheel"] != current_bundle["wheel"] or capture["served_files"] != report["served"]["lite"]["served_files"]:
            raise ValueError("Current diagram HTTP evidence is not from the installed wheel")
    resources = source["resources"]
    expected = {
        identity for identity, row in candidates.items() if row["repository"] == "community"
        and row["path"].startswith(BASELINE_FRONTEND_DIST + "assets/") and row["path"].endswith(".js")
    }
    same_ids("Packaged diagram declarations", expected, resources)
    same_ids("Packaged frontend editions", ("baseline", "lite"), report["served"])
    for edition, payload in report["served"].items():
        files = payload["served_files"]
        if len(files) != source["manifest_entries"][edition]:
            raise ValueError(f"Incomplete HTTP bundle evidence for {edition}")
        for name, record in files.items():
            if record["status"] != 200 or record["size"] < 1 or (
                name != "index.html" and record["manifest_sha256"] != record["served_sha256"]
            ):
                raise ValueError(f"Invalid HTTP bundle response for {edition} {name}")
    current = tree_files(current_bundle["source_commit"])
    for identity, row in resources.items():
        require_fields(identity, entries[identity], {"disposition": "KEEP"})
        require_fields(identity, row["baseline"], {
            "path": candidates[identity]["path"].removeprefix(BASELINE_FRONTEND_DIST),
            "git_blob": candidates[identity]["git_blob"],
        })
        asset = row["candidate"]
        path = f"src/pulse_lite/frontend_dist/{asset['path']}"
        if current.get(path, (None, None))[1] != asset["git_blob"]:
            raise ValueError(f"Packaged diagram evidence is stale for {path}")
        for edition, side in (("baseline", "baseline"), ("lite", "candidate")):
            asset = row[side]
            require_fields(identity, report["served"][edition]["served_files"][asset["path"]], {
                "served_sha256": asset["sha256"],
            })
    linked = {
        identity for identity, entry in entries.items() if identity.startswith("resource_candidates:")
        and PACKAGED_DIAGRAM_EVIDENCE.as_posix() in entry["evidence"]
    }
    same_ids("Packaged diagram resource evidence links", expected, linked)
    return {"linked_modules": len(linked), "served_manifest_entries": source["manifest_entries"],
            "current_bundle_git_tree": source["candidate_bundle_git_tree"]}


def verify_ui_report_screenshots(root: Path, catalog: dict) -> dict:
    report = Path("UI_PRESERVATION_REPORT.md")
    require_fields("UI screenshot index", catalog, {"report": report.as_posix()})
    evidence_root = (root / "output/playwright").resolve()
    if not evidence_root.is_relative_to(root):
        raise ValueError("UI screenshots must be inside the repository")
    report_links = set(re.findall(
        r"\]\((output/playwright/[^#)\s]+)\)",
        (root / report).read_text(encoding="utf-8"),
    ))
    links = catalog["links"]
    same_ids("UI report screenshot links", report_links, links)

    referenced_images = set()
    for link, images in links.items():
        relative = Path(link)
        if ".." in relative.parts or not images or len(images) != len(set(images)):
            raise ValueError(f"Invalid UI screenshot link entry: {link}")
        if relative.suffix:
            if images != [link]:
                raise ValueError(f"UI screenshot link does not point to its recorded image: {link}")
        elif any(not Path(image).is_relative_to(relative) for image in images):
            raise ValueError(f"UI screenshot index contains images outside their linked folder: {link}")
        referenced_images.update(images)

    entries = catalog["screenshots"]
    same_ids("UI report screenshot files", referenced_images, entries)
    for name, expected in entries.items():
        relative = Path(name)
        path = (root / relative).resolve()
        if (".." in relative.parts or relative.parts[:2] != ("output", "playwright")
                or relative.suffix != ".png" or not path.is_relative_to(evidence_root)
                or not path.is_file()):
            raise ValueError(f"Missing or invalid UI report screenshot: {name}")
        with path.open("rb") as stream:
            header = stream.read(24)
            if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
                raise ValueError(f"Invalid PNG header for UI report screenshot: {name}")
            width, height = unpack(">II", header[16:])
            stream.seek(0)
            digest = file_digest(stream, "sha256").hexdigest()
        require_fields(name, expected, {"sha256": digest, "width": width, "height": height})
    return {"ui_report_links": len(links), "ui_report_screenshots": len(entries)}


def verify_ui_absence_reviews(root: Path, matrix: dict, entries: dict) -> int:
    catalog = json.loads((root / UI_ABSENCE_REVIEW).read_bytes())
    require_fields("UI declaration absence review", catalog, {"baseline": BASELINES["community"][1]})
    reviewed = set()
    for group in catalog["groups"]:
        authority = set(group["authority"])
        if not authority or not group["declarations"] or not group["reason"].strip() or not group["evidence"]:
            raise ValueError("UI declaration absence groups require authority, declarations and evidence")
        for path in group["evidence"]:
            source = (root / path).resolve()
            if not source.is_relative_to(root) or not source.is_file():
                raise ValueError(f"Missing UI declaration absence evidence: {path}")
        for identity in group["declarations"]:
            row = matrix.get(identity)
            if identity in reviewed or not identity.startswith("ui_components:community:") or row is None:
                raise ValueError(f"Invalid or repeated UI declaration absence: {identity}")
            if row["disposition"] not in {"MODIFY", "REMOVE"} or not authority <= set(row["authority"].split("/")):
                raise ValueError(f"UI declaration absence has no applicable authority: {identity}")
            if UI_ABSENCE_REVIEW.as_posix() not in entries[identity]["evidence"]:
                raise ValueError(f"UI declaration absence is missing its coverage entry: {identity}")
            reviewed.add(identity)
    return len(reviewed)


def retained_test_source(declaration: dict) -> str:
    prefix = "upstream/core/" if declaration["repository"] == "core" else ""
    return prefix + declaration["path"]


def verify_kg_health_parity(root: Path, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / KG_HEALTH_PARITY_EVIDENCE).read_bytes())
    changed = json.loads((root / CHANGED_TEST_EVIDENCE).read_bytes())
    previous = json.loads((root / DESIGN_SYSTEM_KEYBOARD_EVIDENCE).read_bytes())
    source = "src/core/services/kg_health_service.py"
    pinned_source = "src/okto_pulse/core/services/kg_health_service.py"
    require_fields("KG health parity", report, {
        "tags": {edition: pin[1] for edition, pin in BASELINES.items()},
        "previous_wheel_sha256": previous["candidate_installed"]["wheel_sha256"],
        "source_blob": git("rev-parse", f"{report['candidate_commit']}:{source}").decode().strip(),
    })
    require_fields("KG health installed wheel delta", report["wheel_delta"], {
        "added": [], "removed": [], "unchanged_frontend_members": 80,
        "changed": ["core/services/kg_health_service.py", "okto_pulse_lite-0.4.3.dist-info/RECORD"],
    })
    same_ids("KG health retained declarations", report["preserved_declarations"], (
        key for key, row in matrix.items() if row["path"] == pinned_source and row["symbol"]
    ))
    same_ids("KG health proof links", report["coverage_bindings"], (
        key for key, row in entries.items() if KG_HEALTH_PARITY_EVIDENCE.as_posix() in row["evidence"]
    ))
    outcomes = {
        "red": {"passed": 1, "failure": 1}, "before": {"passed": 1, "failure": 1},
        "after": {"passed": 13}, "core-boundaries": {"passed": 56},
    }
    same_ids("KG health runs", outcomes, report["verified_tests"])
    for name, expected in outcomes.items():
        require_fields(name, report["verified_tests"][name], {"outcomes": expected})
    recheck = report["current_source_recheck"]
    node = "upstream/core/tests/test_kg_r1_imp2.py::test_health_surfaces_mismatch_with_fields_then_clears"
    require_fields("Current KG health recheck", recheck, {"resolved_standard_node": node, "passed": 13})
    paths = {
        source, "src/core/kg/global_discovery/layer_parity.py",
        "src/pulse_lite/adapters/routed_board_graph_composition.py",
        "upstream/core/tests/test_kg_health.py", node.partition("::")[0],
    }
    same_ids("Current KG health sources", paths, recheck["source_blobs"])
    for commit in (recheck["source_commit"], report["candidate_commit"], "HEAD"):
        files = tree_files(commit)
        if any(recheck["source_blobs"][path] != files[path][1] for path in paths):
            raise ValueError(f"KG health qualification needs a new recheck at {commit}")
    if verify_artifacts and "qualified_replay" in report:
        verify_kg_health_replay(root, report, changed)
    elif verify_artifacts:
        wheel = report["wheel"]
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        installed = json.loads(verify_file(root, report["wheel_observations_artifact"]).read_bytes())
        require_fields("KG health installed observations", installed, {
            "health_status": 200, "tools": 19, "resources": 8, "openapi_operations": 463, "packaged_spa": True,
        })
        if installed != report["wheel_observations"]:
            raise ValueError("KG health response or package smoke does not match the report")
        audit = json.loads(verify_file(root, report["pinned_file_audit"]).read_bytes())
        require_fields("KG health pinned file audit", audit, {
            "candidate_commit": report["candidate_commit"], "pinned_git_files": 5338,
            "keep_files_requiring_review": [], "m01_files_requiring_review_beyond_namespace_rewrite": [],
            "stale_file_review_ids": [],
        })
        observed = {}
        for name, proof in report["verified_tests"].items():
            results = observe_junit(verify_file(root, proof["junit"]))
            if Counter(status for statuses in results.values() for status in statuses) != outcomes[name]:
                raise ValueError(f"KG health test outcomes differ for {name}")
            verify_file(root, proof["log"])
            if verify_file(root, proof["terminal"]).read_text(encoding="utf-8-sig").strip() != str(int("failure" in outcomes[name])):
                raise ValueError(f"KG health exit disagrees for {name}")
            observed[name] = results
        previous_group = observe_junit(verify_file(root, changed["runs"]["core-boundaries"]["junit"]))
        same_ids("KG health historical group selection", previous_group, observed["core-boundaries"])
        for name in ("red", "before"):
            if any(observed["after"].get(identity) != ["passed"] for identity in observed[name]):
                raise ValueError(f"KG health correction did not replay all {name} tests")
        current = observe_junit(verify_file(root, recheck["junit"]))
        if current != observed["after"] or current.get(junit_identity(node)) != ["passed"]:
            raise ValueError("Current KG health recheck did not replay every focused case")
        require_fields("Current KG health source capture",
                       json.loads(verify_file(root, recheck["source"]).read_bytes()), {
                           "commit": recheck["source_commit"], "blobs": recheck["source_blobs"],
                       })
        verify_file(root, recheck["runner"])
        verify_file(root, recheck["log"])
        if verify_file(root, recheck["terminal"]).read_text(encoding="utf-8-sig").strip() != "0":
            raise ValueError("Current KG health recheck did not exit successfully")
    return {"focused_passes": 13, "historical_group_passes": 56, "current_source_passes": recheck["passed"],
            "resolved_standard_node": node, "preserved_declarations": len(report["preserved_declarations"])}


def verify_changed_test_replay(
    root: Path, declarations: dict, entries: dict, *, resolved_standard_node: str, verify_artifacts: bool,
) -> dict:
    report = json.loads((root / CHANGED_TEST_EVIDENCE).read_bytes())
    census = json.loads((root / INVENTORY / "r5-current-pytest-collection-census.json").read_bytes())
    require_fields("Current changed test comparison", report, {
        "frozen_commit": census["candidate"], "marker_expression": "not e2e and not stress",
        "missing_standard_variants": [],
    })
    frozen, candidate = report["frozen_commit"], report["candidate"]
    paths = git("diff", "--name-only", "--no-renames", "-z", frozen, candidate, "--",
                "tests", "upstream/core/tests").decode().split("\0")
    recorded = report["changed_test_files"]
    same_ids("Changed application test paths", recorded, filter(None, paths))
    before, after = tree_files(frozen), tree_files(candidate)
    for path, selection in recorded.items():
        require_fields(path, selection, {
            "frozen_test_blob": before.get(path, (None, None))[1], "current_test_blob": after[path][1],
        })
    expected_frozen = sum(row["frozen_standard_variants"] for row in recorded.values())
    require_fields("Retained frozen variants", report, {
        "retained_standard_variants": expected_frozen, "completed_runs": len(report["runs"]),
    })
    total = report["current_observation_count"]
    additional = report["current_only_variants"]
    if expected_frozen + len(additional) != total:
        raise ValueError("The summary does not account for all current test variants")

    open_variants = {
        junit_identity(case["node"]): case for case in report["open_standard_variants"]
    }
    if len(open_variants) != len(report["open_standard_variants"]):
        raise ValueError("Duplicate open changed test variants")
    resolved = junit_identity(resolved_standard_node)
    if resolved not in open_variants:
        raise ValueError("KG health recheck does not match a previously failing standard variant")
    qualified = report.get("qualified_standard_replay") if verify_artifacts else None
    cases = {}
    covered_paths = set()
    measured = Counter()
    for label, run in report["runs"].items():
        outcomes = run["outcomes"]
        expected_failures = {identity for identity, case in open_variants.items() if case["run"] == label}
        require_fields(label, run, {"exit": int(bool(expected_failures))})
        if (set(outcomes) - {"passed", "failure"} or outcomes.get("failure", 0) != len(expected_failures)
                or not outcomes.get("passed") or covered_paths.intersection(run["files"])):
            raise ValueError(f"Invalid changed test run: {label}")
        covered_paths.update(run["files"])
        measured.update(outcomes)
        if verify_artifacts and not qualified:
            observed = observe_junit(verify_file(root, run["junit"]))
            if (Counter(status for statuses in observed.values() for status in statuses) != outcomes
                    or len(observed) != sum(outcomes.values())
                    or {identity for identity, statuses in observed.items() if statuses == ["failure"]}
                    != expected_failures):
                raise ValueError(f"The raw results differ for {label}")
            cases[label] = observed
            verify_file(root, run["log"])
            if verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() != str(run["exit"]):
                raise ValueError(f"The {label} process exit disagrees with the report")
            if verify_file(root, run["selection"]).read_text(encoding="utf-8-sig").splitlines() != run["files"]:
                raise ValueError(f"The raw file selection differs for {label}")
    same_ids("Changed test files selected", recorded, covered_paths)
    if (measured.total() != total or measured["passed"] != report["current_pass_count"]
            or measured["failure"] != len(open_variants)):
        raise ValueError("Changed test totals differ from the run reports")
    if verify_artifacts:
        if qualified:
            cases, frozen_cases = verify_changed_standard_replay(root, report, qualified)
        historical_diagnostics = open_variants
        if "qualified_kg_deadline_replay" in report:
            verify_kg_deadline_replay(root, report, resolved_standard_node)
            historical_diagnostics = {}
        for identity, case in historical_diagnostics.items():
            replay = case["isolated_recheck"]
            if observe_junit(verify_file(root, replay["junit"])) != {identity: ["failure"]}:
                raise ValueError(f"The isolated recheck disagrees with the recorded failure: {case['node']}")
            if verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() != "1":
                raise ValueError(f"The isolated recheck process disagrees with the recorded failure: {case['node']}")
            verify_file(root, replay["log"])
            diagnostic = case["instrumented_diagnostic"]
            if (observe_junit(verify_file(root, diagnostic["junit"])) != {identity: ["passed"]}
                    or verify_file(root, diagnostic["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
                raise ValueError(f"The instrumented diagnostic differs for {case['node']}")
            for name in ("log", "runner"):
                verify_file(root, diagnostic[name])
            followup = case["route_deadline_followup"]
            pinned = json.loads(verify_file(root, followup["pinned_provenance"]).read_bytes())
            require_fields("Paired test tags", {name: value["commit"] for name, value in pinned.items()}, {
                edition: baseline[1] for edition, baseline in BASELINES.items()
            })
            for edition, provenance in pinned.items():
                for name, artifact in provenance["files"].items():
                    pinned_bytes = git("show", f"{provenance['commit']}:{name}")
                    local_bytes = Path(artifact["path"]).read_bytes().replace(b"\r\n", b"\n")
                    if local_bytes != pinned_bytes or sha256(pinned_bytes).hexdigest() != artifact["sha256"]:
                        raise ValueError(f"Pinned {edition} test input differs: {name}")
            pinned_identity = junit_identity(case["node"].removeprefix("upstream/core/"))
            for run, run_identity in (("pinned", pinned_identity), ("candidate", identity), ("routed_trace", identity)):
                witness = followup[run]
                if (observe_junit(verify_file(root, witness["junit"])) != {run_identity: ["passed"]}
                        or verify_file(root, witness["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
                    raise ValueError(f"Paired KG follow-up differs for {run}")
                verify_file(root, witness["runner"])
                log = verify_file(root, witness["log"])
                if run == "routed_trace" and not any(
                    "KG_PROBE_EXCEPTION" in line and "'reason': 'graph_health_deadline_exceeded'" in line
                    for line in log.read_text(encoding="utf-8-sig").splitlines()
                ):
                    raise ValueError("The routed graph deadline is missing from the diagnostic")
        if not qualified:
            frozen_cases = {
                junit_identity(case["node"])
                for edition in census["editions"].values()
                for case in json.loads(verify_file(root, edition["collection"]).read_bytes())
                if not case["opt_in"] and case["node"].partition("::")[0] in recorded
            }
        current_cases = {identity for observed in cases.values() for identity in observed}
        if len(frozen_cases) != expected_frozen or len(current_cases) != total or not frozen_cases <= current_cases:
            raise ValueError("The raw results do not preserve the frozen standard variants")
        same_ids("Additional changed test variants", current_cases - frozen_cases, (
            junit_identity(case["node"]) for case in additional
        ))
        for case in additional:
            identity = junit_identity(case["node"])
            if case["outcome"] != ("failure" if identity in open_variants else "passed"):
                raise ValueError(f"The additional test outcome differs for {case['node']}")

    installed = report["installed_opt_in"]
    same_ids("Changed test opt-in selection", report["frozen_opt_in_variants"], (installed["node"],))
    wheel = installed["wheel"]
    require_fields("Installed Delivery observations", installed["observations"], {
        "wheel_provenance": {key: value for key, value in wheel.items() if key != "path"},
        "served_entrypoint_matches_wheel": True, "browser_returncode": 0,
        "prior_records_preserved": 4, "new_records": 1,
        "fixture_sha256": installed["fixture"]["sha256"],
    })
    if verify_artifacts:
        qualified_installed = report.get("current_installed_opt_in", report.get("qualified_installed_opt_in"))
        if qualified_installed:
            cases["installed_opt_in"] = verify_installed_delivery_replay(root, installed, qualified_installed)
        else:
            verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
            for key in ("fixture", "test_log", "browser_log"):
                verify_file(root, installed[key])
            raw = json.loads(verify_file(root, installed["result"]).read_bytes())
            browser = observe_junit(verify_file(root, installed["browser_junit"]))
            cases["installed_opt_in"] = observe_junit(verify_file(root, installed["junit"]))
            if (raw != installed["observations"]
                    or browser != {("installed-delivery.spec.ts", name): ["passed"] for name in installed["browser_cases"]}
                    or cases["installed_opt_in"] != {junit_identity(installed["node"]): ["passed"]}):
                raise ValueError("Installed Delivery raw observations disagree with their summary")
        if not qualified:
            verify_file(root, report["standard_runner"])
            if json.loads(verify_file(root, report["runner_versions_capture"]).read_bytes()) != report["runner_versions"]:
                raise ValueError("The changed test runner versions differ from the capture")
    linked = {identity for identity, entry in entries.items() if CHANGED_TEST_EVIDENCE.as_posix() in entry["evidence"]}
    bindings = report["pinned_test_declarations"]
    same_ids("Current changed test links", bindings, linked)
    for identity, proof in bindings.items():
        declaration = declarations[identity]
        path = retained_test_source(declaration)
        if path not in recorded or proof["source_blob"] != after[path][1]:
            raise ValueError(f"Incorrect changed test blob for {identity}")
        module, name = junit_identity(f"{path}::{declaration['symbol'].replace('.', '::')}")
        variants = proof["variants"]
        if not variants or any(variant.partition("[")[0] != name for variant in variants):
            raise ValueError(f"Incorrect changed test selectors for {identity}")
        if verify_artifacts and any(cases[proof["run"]].get((module, variant)) != ["passed"] for variant in variants):
            raise ValueError(f"Missing passing evidence for {identity}")
    return {"files": len(recorded), "initial_standard_passes": measured["passed"],
            "standard_passes_with_followups": measured["passed"] + 1, "frozen_variants_retained": expected_frozen,
            "resolved_standard_variants": 1, "open_standard_variants": len(open_variants) - 1,
            "installed_opt_in_passes": 1, "linked_declarations": len(linked)}


def verify_retained_pytest_results(
    root: Path, declarations: dict, entries: dict, *,
    results_file: str = RESULTS_FILE, summary_file: str = SUMMARY_FILE,
) -> tuple[dict, tuple[dict, ...]]:
    results_path = INVENTORY / results_file
    summary_path = INVENTORY / summary_file
    linked = {identity for identity, entry in entries.items() if results_path.as_posix() in entry["evidence"]}
    if not linked and not (root / summary_path).is_file() and not (root / results_path).is_file():
        return {}, ()

    report = json.loads((root / summary_path).read_bytes())
    results_bytes = (root / results_path).read_bytes().replace(b"\r\n", b"\n")
    require_fields(summary_file, report, {
        "results_file": results_file,
        "results_sha256": sha256(results_bytes).hexdigest(),
    })
    rows = indexed_csv(root, results_path)
    archives = report.get("superseded_observations", {})
    if archives and results_file != RECHECK_RESULTS_FILE:
        raise ValueError("Only the recheck index can archive superseded observations")
    for run_id, previous in archives.items():
        for identity, row in previous.items():
            if (identity not in rows or rows[identity]["run_id"] == run_id or row["run_id"] != run_id
                    or row["id"] != identity):
                raise ValueError(f"Invalid superseded recheck observation for {identity} in {run_id}")
    observations = (rows, *archives.values())
    comparison_commit = report["candidate_for_test_source_comparison"]
    comparison_commits = {
        run.get("test_source_comparison_commit", comparison_commit)
        for run in report["runs"].values()
    }
    comparisons = {commit: tree_files(commit) for commit in comparison_commits}
    source_overrides = report.get("candidate_test_source_blob_overrides", {})
    eligible = set()
    observed = {run_id: Counter() for run_id in report["runs"]}
    for identity, row in (item for index in observations for item in index.items()):
        run_id = row["run_id"]
        if identity not in declarations or run_id not in observed:
            raise ValueError(f"Unknown test declaration or recorded run for {identity}")
        declaration = declarations[identity]
        run = report["runs"][run_id]
        if declaration["repository"] != run["edition"]:
            raise ValueError(f"Test declaration and run edition disagree for {identity}")
        path = retained_test_source(declaration)
        if results_file == RECHECK_RESULTS_FILE:
            tested = run["source_test_files"].get(path)
            if tested is None or tested["git_blob"] != row["tested_git_blob"]:
                raise ValueError(f"Rechecked test source disagrees with its run: {identity}")
        totals = {outcome: int(row[outcome]) for outcome in OUTCOMES}
        if min(totals.values()) < 0 or sum(totals.values()) == 0:
            raise ValueError(f"Invalid JUnit counts for {identity}")
        observed[run_id].update(totals)
        same_source = row["same_test_source_at_candidate"]
        run_commit = run.get("test_source_comparison_commit", comparison_commit)
        comparison_blob = comparisons[run_commit].get(path, (None, None))[1]
        if run_commit == comparison_commit:
            comparison_blob = source_overrides.get(path, comparison_blob)
        same_blob = comparison_blob == row["tested_git_blob"]
        if same_source != str(same_blob).lower():
            raise ValueError(f"Invalid source comparison for {identity}")
        if same_source == "true" and totals["passed"] == sum(totals.values()):
            eligible.add(identity)
    same_ids("Retained Pytest evidence links", eligible, linked)
    for run_id, run in report["runs"].items():
        for outcome in OUTCOMES:
            if observed[run_id][outcome] + run["outside_pinned_declarations"][outcome] != run["outcomes"][outcome]:
                raise ValueError(f"Retained Pytest outcomes disagree in {run_id}")
    counts = {"recorded_declarations": len(rows), "linked_declarations": len(linked)}
    if archives:
        counts["superseded_observations"] = sum(map(len, archives.values()))
    return counts, observations


def passing_test_blobs(identity, observations):
    return {row["tested_git_blob"] for index in observations if (row := index.get(identity)) is not None
            and int(row["passed"]) and not any(int(row[key]) for key in OUTCOMES[1:])}


def current_test_source_evidence(declarations: dict, observations: tuple[dict, ...], candidate: str = "HEAD",
                                 *, replacement: dict | None = None) -> dict:
    files = tree_files(candidate)
    editions = defaultdict(Counter)
    historical_only = Counter()
    test_blobs = {}
    for identity, declaration in declarations.items():
        path = retained_test_source(declaration)
        blob = files[path][1] if path in files else None
        test_blobs[path] = blob
        tested = [rows[identity] for rows in observations if identity in rows]
        passing = passing_test_blobs(identity, observations)
        if blob in passing:
            status = "passing_observation_at_current_test_blob"
        elif replacement and identity == replacement["pinned_declaration"] and blob == replacement["tested_git_blob"]:
            status = "passing_authorized_replacement_at_current_test_blob"
        elif passing:
            status = "passing_observation_at_older_test_blob"
            historical_only[path] += 1
        elif tested:
            status = "no_all_passing_observation"
        else:
            status = "no_observation_in_retained_indexes"
        editions[declaration["repository"]][status] += 1
    return {
        "by_edition": {edition: dict(sorted(counts.items())) for edition, counts in sorted(editions.items())},
        "current_test_blobs_sha256": sha256(json.dumps(test_blobs, sort_keys=True).encode("utf-8")).hexdigest(),
        "paths_with_passing_observations_only_at_older_test_blobs": len(historical_only),
        "scope": "Compare retained Pytest observation files with the candidate test blobs. Frozen standard, opt-in, standalone and application runtime qualification have separate reports.",
    }


def verify_current_test_blob_recheck(root, declarations, entries, *, verify_artifacts):
    report = json.loads((root / CURRENT_TEST_BLOB_RECHECK).read_bytes())
    commit = report["source_commit"]
    previous = tuple({row["id"]: row for row in csv.DictReader(git("show", f"{commit}:inventory/{name}").decode().splitlines())}
                     for name in (RESULTS_FILE, RECHECK_RESULTS_FILE))
    history = json.loads(git("show", f"{commit}:inventory/{RECHECK_SUMMARY_FILE}"))["superseded_observations"]
    earlier = (*previous, *history.values())
    source = tree_files(commit)
    pending = {identity for identity, row in declarations.items() if (passed := passing_test_blobs(identity, earlier))
               and source.get(retained_test_source(row), (None, None))[1] not in passed}
    index = indexed_csv(root, INVENTORY / RECHECK_RESULTS_FILE)
    rechecks = json.loads((root / INVENTORY / RECHECK_SUMMARY_FILE).read_bytes())["runs"]
    runs = {name: rechecks[name] for name in report["runs"]}
    replacement = report["replacement"]
    replaced = replacement["pinned_declaration"]
    selected = {identity for identity, row in index.items() if row["run_id"] in runs}
    same_ids("Pending test blob rechecks", pending, selected | {replaced})
    same_ids("Test blob recheck links", pending,
             (identity for identity, entry in entries.items() if CURRENT_TEST_BLOB_RECHECK.as_posix() in entry["evidence"]))
    native_replacement = json.loads((root / INVENTORY / "r5-nonstandard-test-declarations.json").read_bytes())
    authorized = native_replacement["authorized_replacements"][replaced]
    path, _, _ = replacement["selector"].partition("::")
    require_fields("Authorized current replacement", replacement, {
        "authority": authorized["authority"], "tested_git_blob": source[path][1],
        "selector": authorized["replacement_cases"][0]["node"],
    })
    if path != retained_test_source(declarations[replaced]) or replaced in selected or report["original_stores_used"] is not False:
        raise ValueError("Invalid current test replacement or replay store")
    if {run["edition"] for run in runs.values()} != {"core", "community"} or any(
        run["source_commit"] != commit or not run["outcomes"]["passed"]
        or any(run["outcomes"][outcome] for outcome in OUTCOMES[1:]) for run in runs.values()
    ):
        raise ValueError("Current test rechecks lack passing observations for both editions")
    require_fields("Current test blob replay totals", report, {"declarations": len(pending),
                   "passing_variants": 1 + sum(run["outcomes"]["passed"] for run in runs.values())})
    if verify_artifacts:
        verify_file(root, report["runner"])
        for name, record in (*runs.items(), ("replacement", replacement)):
            proofs = {key: verify_file(root, item) for key, item in record["artifacts"].items()}
            plan = json.loads(proofs["selection"].read_bytes())
            completed = json.loads(proofs["exit"].read_bytes())
            collection = json.loads(proofs["collected"].read_bytes())
            require_fields(name, completed, {"source_commit": commit, "exit_code": 0})
            if name == "replacement":
                expected = {replacement["selector"]: replaced}
            else:
                expected = {f"{retained_test_source(declarations[identity])}::{declarations[identity]['symbol'].replace('.', '::')}": identity
                            for identity in selected if index[identity]["run_id"] == name}
            require_fields(name, plan, {"source_commit": commit, "nodes": expected})
            same_ids(f"{name} test files", (node.partition("::")[0] for node in expected), plan["source_test_files"])
            for test_file, witness in plan["source_test_files"].items():
                blob = source[test_file][1]
                data = git("cat-file", "blob", blob).replace(b"\r\n", b"\n")
                require_fields(test_file, witness, {"git_blob": blob, "sha256_lf": sha256(data).hexdigest()})
            actual = observe_junit(proofs["junit"])
            if actual != {junit_identity(node): ["passed"] for node in collection} or len(actual) != len(collection):
                raise ValueError(f"Current test replay JUnit did not pass the full collection in {name}")
            observed_counts = Counter(node.partition("[")[0] for node in collection)
            expected_counts = {node: 1 if name == "replacement" else int(index[identity]["passed"])
                               for node, identity in expected.items()}
            if observed_counts != expected_counts:
                raise ValueError(f"Indexed variants disagree with the current test collection in {name}")
    return replacement


def historical_run_records(report, run_id):
    declarations = (
        record for entry in report["declarations"].values()
        for record in (*entry["selection"], *entry.get("fixture_replays", ()))
    )
    e2e = report["separate_traceability_e2e"]["declarations"].values()
    return [record for record in (*declarations, *e2e) if record["run"] == run_id]


def verify_historical_replayed_run(root, report, run_id, replay):
    if not replay["runners"]:
        raise ValueError(f"Historical replay has no runner provenance for {run_id}")
    for runner in replay["runners"]:
        verify_file(root, runner)
    verify_file(root, replay["log"])
    plan = json.loads(verify_file(root, replay["selection"]).read_bytes())
    terminal = json.loads(verify_file(root, replay["exit"]).read_bytes())
    locked = report["runner_versions"]["core_targeted_replays"]
    marker = (report["separate_traceability_e2e"]["marker_expression"] if run_id == "community-traceability-e2e"
              else report["marker_expression"])
    records = historical_run_records(report, run_id)
    require_fields(f"Historical replay selection for {run_id}", plan, {
        "source_commit": report["candidate"], "original_stores_used": False,
        "selectors": sorted({record["selector"] for record in records}), "marker_expression": marker,
        "pytest": locked["pytest"], "pytest_asyncio": locked["pytest_asyncio"],
    })
    expected = {}
    for record in records:
        owner, _ = junit_identity(record["selector"])
        for variant, outcome in record["variants"]:
            if expected.setdefault((owner, variant), [outcome]) != [outcome]:
                raise ValueError(f"Conflicting archived replay variants for {run_id}: {owner}::{variant}")
    if Counter(outcome for states in expected.values() for outcome in states) != report["runs"][run_id]["outcomes"]:
        raise ValueError(f"Historical replay variant list differs from the recorded totals for {run_id}")
    observed = observe_junit(verify_file(root, replay["junit"]))
    if not expected or observed.keys() != expected.keys():
        raise ValueError(f"Historical replay differs from the archived case identities for {run_id}")
    changed = sorted(key for key in observed if observed[key] != expected[key])
    if any(observed[key] != ["passed"] for key in changed) or [list(key) for key in changed] != replay.get("passed_rechecks", []):
        raise ValueError(f"Historical replay outcomes changed outside the recorded passing rechecks for {run_id}")
    failed = any(state in ("failure", "error") for states in observed.values() for state in states)
    require_fields(f"Historical replay terminal for {run_id}", terminal, {"exit_code": int(failed)})
    return observed


def verify_current_takedown_replay(root, report, replay):
    release = json.loads((root / INVENTORY / "r5-stage-creation-visual-pair.json").read_bytes())
    commit = release["lite_source_commit"]
    path = "upstream/core/tests/test_spec_takedown_ts1_ts8.py"
    require_fields("Current takedown Git evidence", replay, {
        "source_commit": commit, "test_blob": tree_files(commit)[path][1],
    })
    for runner in replay["runners"]:
        verify_file(root, runner)
    verify_file(root, replay["log"])
    plan = json.loads(verify_file(root, replay["selection"]).read_bytes())
    require_fields("Current takedown selection", plan, {
        "source_commit": commit, "selectors": [path], "original_stores_used": False,
    })
    variants = report["ts8_diagnostics"]["runners"]["core-ts8-diagnostic-group"]["test_variants"]
    owner = path.removesuffix(".py").replace("/", ".")
    if (observe_junit(verify_file(root, replay["junit"])) != {(owner, name): ["passed"] for name in variants}
            or json.loads(verify_file(root, replay["exit"]).read_bytes())["exit_code"] != 0):
        raise ValueError("The qualified grouped takedown replay did not pass all ten variants")


def verify_historical_failure_replay(
    root: Path, declarations: dict, entries: dict, observations: tuple[dict, ...], *,
    verify_artifacts: bool = False,
) -> dict:
    report = json.loads((root / HISTORICAL_FAILURE_REPLAY).read_bytes())
    require_fields("Historical failure replay baselines", report, {
        f"baseline_{edition}": BASELINES[edition][1] for edition in ("core", "community")
    })
    if Counter(row["status"] for row in report["declarations"].values()) != report["declaration_counts"]:
        raise ValueError("Historical failure replay declaration totals disagree")
    reported_source = tree_files(report["candidate"])
    current_source = tree_files("HEAD")
    replayed = report.get("replayed_runs", {})
    if replayed.keys() - report["runs"].keys():
        raise ValueError("Historical failure replay cites unknown replacement observations")
    artifact_refs = [report["selection"]]
    raw_runs = {}
    for run_id, run in report["runs"].items():
        artifact_refs.extend((run["log"], run["junit"]))
        outcomes = run["outcomes"]
        if (not outcomes or outcomes.keys() - {"passed", "failure", "error", "skipped"}
                or min(outcomes.values()) <= 0
                or run["exit_code"] != int(bool(outcomes.get("failure") or outcomes.get("error")))):
            raise ValueError(f"Invalid historical replay outcomes for {run_id}")
        if verify_artifacts:
            if run_id in replayed:
                verify_historical_replayed_run(root, report, run_id, replayed[run_id])
            else:
                verify_file(root, run["log"])
                raw_runs[run_id] = observe_junit(verify_file(root, run["junit"]))
                if Counter(outcome for cases in raw_runs[run_id].values() for outcome in cases) != outcomes:
                    raise ValueError(f"Historical replay JUnit totals disagree for {run_id}")
    for artifact in artifact_refs:
        if not artifact["path"] or not re.fullmatch(r"[0-9a-f]{64}", artifact["sha256"]):
            raise ValueError("Malformed historical failure replay artifact reference")
    if verify_artifacts:
        if replayed.keys() != report["runs"].keys() or (root / report["selection"]["path"]).is_file():
            verify_file(root, report["selection"])
        if current_replay := report.get("current_takedown_replay"):
            verify_current_takedown_replay(root, report, current_replay)

    additional = Counter()
    overlap = Counter()
    older = []
    rechecked = []
    for identity, entry in report["declarations"].items():
        declaration = declarations[identity]
        path = retained_test_source(declaration)
        selector = f"{path}::{declaration['symbol'].replace('.', '::')}"
        exact_pass = False
        for record in (*entry["selection"], *entry.get("fixture_replays", ())):
            run_id, node = record["run"], record["selector"]
            source_path, separator, _ = node.partition("::")
            blob = reported_source.get(source_path, (None, None))[1]
            if not separator or blob is None or blob != record["test_blob"]:
                raise ValueError(f"Historical replay source disagrees for {node}")
            module, name = junit_identity(node)
            variants = record["variants"]
            tallies = Counter(outcome for _, outcome in variants)
            if (not variants or len({variant for variant, _ in variants}) != len(variants)
                    or tallies != record["outcomes"]
                    or any(count > report["runs"][run_id]["outcomes"].get(outcome, 0)
                           for outcome, count in tallies.items())):
                raise ValueError(f"Invalid historical replay variants for {node}")
            if "[" in name:
                same_selector = [variant for variant, _ in variants] == [name]
            else:
                same_selector = all(variant.partition("[")[0] == name for variant, _ in variants)
            if not same_selector:
                raise ValueError(f"Historical replay variants disagree with their selector: {node}")
            if verify_artifacts and run_id not in replayed:
                observed = {
                    variant: outcomes for (owner, variant), outcomes in raw_runs[run_id].items()
                    if owner == module and (variant == name if "[" in name else variant.partition("[")[0] == name)
                }
                if observed != {variant: [outcome] for variant, outcome in variants}:
                    raise ValueError(f"Historical replay cases disagree for {node} in {run_id}")
            exact_pass |= node == selector and tallies.keys() == {"passed"}

        if entry["status"] != "passed" or not exact_pass:
            continue
        if HISTORICAL_FAILURE_REPLAY.as_posix() not in entries[identity]["evidence"]:
            raise ValueError(f"Missing historical failure replay evidence link for {identity}")
        edition = declaration["repository"]
        current_blob = current_source.get(path, (None, None))[1]
        current_retained_pass = current_blob is not None and any(
            row["tested_git_blob"] == current_blob and int(row["passed"])
            and not any(int(row[outcome]) for outcome in OUTCOMES[1:])
            for index in observations if (row := index.get(identity)) is not None
        )
        if reported_source[path][1] != current_blob:
            (rechecked if current_retained_pass else older).append(identity)
        elif current_retained_pass:
            overlap[edition] += 1
        else:
            additional[edition] += 1

    return {
        "archive": HISTORICAL_FAILURE_REPLAY.as_posix(),
        "archive_checkout": report["candidate"],
        "archive_declaration_outcomes": report["declaration_counts"],
        "archive_runs": len(report["runs"]),
        "exact_current_test_source_additional": dict(sorted(additional.items())),
        "exact_current_test_source_already_in_retained_indexes": dict(sorted(overlap.items())),
        "exact_older_replays_with_current_retained_recheck": sorted(rechecked),
        "exact_older_replays_without_current_retained_recheck": sorted(older),
        "scope": "Exact passing selectors with a passing archive classification. Authorized replacements, mixed archive verdicts and changes to application code have separate evidence.",
    }


def verify_pinned_acceptance(root: Path, declarations: dict, entries: dict) -> dict:
    report = json.loads((root / PINNED_ACCEPTANCE_EVIDENCE).read_bytes())
    _, pinned, _ = BASELINES["community"]
    require_fields("Pinned acceptance baseline", report, {"baseline_community_commit": pinned})
    named = {
        identity.partition("#")[2]: identity for identity, declaration in declarations.items()
        if declaration["repository"] == "community"
        and declaration["path"] in PINNED_ACCEPTANCE_SOURCE_FILES
    }
    method_inventory = report["method_inventory"]
    opt_in = method_inventory["installed_opt_in"]
    if opt_in != [PINNED_INSTALLED_ACCEPTANCE] or PINNED_INSTALLED_ACCEPTANCE not in named:
        raise ValueError("Installed acceptance method disagrees with the pinned declaration")
    source = {name: identity for name, identity in named.items() if name not in opt_in}
    require_fields("Source acceptance inventory", method_inventory, {"source": len(source)})
    known_suites = {name.partition(".")[0] for name in source}
    observed = set()
    passed = set()
    for run, record in report["runs"].items():
        suites = set(record.get("suites", ()))
        methods = set(record.get("scenarios", ()))
        if suites - known_suites or methods - source.keys():
            raise ValueError(f"Unknown pinned acceptance selector in {run}")
        selection = {
            identity for name, identity in source.items()
            if (not suites or name.partition(".")[0] in suites)
            and (not methods or name in methods)
        }
        success = record["passing_declarations"]
        failed = record["nonpassing_declarations"]
        if not selection or len(success) != len(set(success)) or set(success) & failed.keys():
            raise ValueError(f"Invalid pinned acceptance outcome in {run}")
        same_ids(f"Pinned acceptance selection in {run}", selection, [*success, *failed])
        counts = {name: count for name, count in (("passed", len(success)), ("failed", len(failed))) if count}
        require_fields(run, record, {"source_outcomes": counts})
        path = record["result"]
        if not path["path"] or not re.fullmatch(r"[0-9a-f]{64}", path["sha256"]):
            raise ValueError(f"Malformed pinned acceptance report reference in {run}")
        observed.update(selection)
        passed.update(success)
    linked = {
        identity for identity, entry in entries.items()
        if identity.startswith("test_baseline:") and PINNED_ACCEPTANCE_EVIDENCE.as_posix() in entry["evidence"]
    }
    same_ids("Passing pinned acceptance evidence links", passed, linked)
    return {"observed": len(observed), "passed": len(passed), "installed_opt_in": len(opt_in)}


def verify_source_results(root: Path, files: dict, matrix: dict, entries: dict) -> dict:
    results = indexed_csv(root, Path(SOURCE_PROOFS))
    if not results:
        raise ValueError("Missing pinned source results")
    kinds = Counter()
    for identity, row in results.items():
        baseline = files.get(identity)
        if not baseline or not source_preservation_scope(matrix[identity]):
            raise ValueError(f"Source result outside the pinned preservation scope: {identity}")
        if row.keys() != set(SOURCE_PROOF_FIELDS):
            raise ValueError(f"Unexpected source result fields for {identity}")
        require_fields(identity, row, {
            "authority": matrix[identity]["authority"],
            "candidate_path": destination(baseline["repository"], baseline["path"]),
            "baseline_blob": baseline["git_blob"],
            "baseline_mode": baseline["mode"],
            "candidate_mode": baseline["mode"],
        })
        observed = row["observed"]
        candidate_blob = row["candidate_blob"] or ""
        identical = candidate_blob == row["baseline_blob"]
        if (
            observed not in {"identical", "recorded_namespace_rewrite"}
            or identical != (observed == "identical")
            or not re.fullmatch(r"[0-9a-f]{40}", candidate_blob)
        ):
            raise ValueError(f"Invalid pinned source comparison for {identity}")
        kinds[observed] += 1

    eligible = source_evidence_ids(matrix.values(), set(results))
    linked = {identity for identity, entry in entries.items() if SOURCE_PROOFS in entry["evidence"]}
    same_ids("Pinned source preservation links", eligible, linked)
    linked_counts = Counter(identity.partition(":")[0] for identity in linked)
    return {
        "qualified_files_by_kind": dict(kinds),
        "linked_surfaces_by_inventory": dict(sorted(linked_counts.items())),
    }


def verify_declaration_results(root: Path, snapshots: dict, matrix: dict, entries: dict) -> dict:
    declarations = {
        identity: row for table in DECLARATION_TABLES for identity, row in snapshots[table].items()
    }
    whole_files = indexed_csv(root, Path(SOURCE_PROOFS))
    files = snapshots["files"]
    pending = {
        identity: row for identity, row in declarations.items()
        if f"files:{row['repository']}:{row['path']}" not in whole_files
    }
    results = indexed_csv(root, Path(DECLARATION_RESULTS))
    same_ids("Declaration comparison scope", pending, results)
    for identity, result in results.items():
        source = pending[identity]
        edition, path = source["repository"], source["path"]
        require_fields(identity, result, {
            "baseline_blob": files[f"files:{edition}:{path}"]["git_blob"],
            "baseline_line": source["line"],
            "candidate_path": declaration_destination(source),
        })
        observed = result["observed"]
        if result.keys() != set(DECLARATION_FIELDS) or observed not in DECLARATION_OUTCOMES:
            raise ValueError(f"Invalid declaration comparison for {identity}")
        has_line = observed in {"unchanged_declaration", "changed_declaration"}
        line_pattern = r"[1-9][0-9]*" if has_line else ""
        blob_pattern = "" if observed == "missing_destination" else r"[0-9a-f]{40}"
        if not re.fullmatch(line_pattern, result["candidate_line"]) or not re.fullmatch(blob_pattern, result["candidate_blob"]):
            raise ValueError(f"Invalid declaration location for {identity}")
    qualified = declaration_evidence_ids(results.values(), matrix)
    linked = {identity for identity, entry in entries.items() if DECLARATION_RESULTS in entry["evidence"]}
    same_ids("Pinned declaration source evidence", qualified, linked)
    domain_classifications = defaultdict(Counter)
    domain_outcomes = defaultdict(Counter)
    for identity, declaration in snapshots["domain"].items():
        disposition = matrix[identity]["disposition"]
        require_fields(f"Domain inventory classification for {identity}", declaration, {
            "disposition": disposition,
        })
        outcome = results[identity]["observed"] if identity in results else "qualified_whole_file"
        if disposition == "KEEP" and outcome not in {"unchanged_declaration", "qualified_whole_file"}:
            raise ValueError(f"Domain KEEP declaration differs from the pinned source: {identity}")
        domain_classifications[declaration["kind"]][disposition] += 1
        domain_outcomes[declaration["kind"]][outcome] += 1
    return {
        "outcomes": dict(Counter(row["observed"] for row in results.values())),
        "linked_declarations": len(linked),
        "domain_classifications": dict(sorted(domain_classifications.items())),
        "domain_source_outcomes": dict(sorted(domain_outcomes.items())),
        "keep_deltas_requiring_semantic_review": sum(
            row["observed"] != "unchanged_declaration" and matrix[identity]["disposition"] == "KEEP"
            for identity, row in results.items()
        ),
    }


def verify_current_declaration_reviews(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REVIEW_RECONCILIATION).read_bytes())
    results = indexed_csv(root, Path(DECLARATION_RESULTS))
    actual = reconcile_declaration_reviews(root, matrix, results)
    by_outcome = dict(sorted(Counter(row["outcome"] for row in actual.values()).items()))
    require_fields("Current declaration reviews", report, {"declarations": actual, "by_outcome": by_outcome,
                                                           "original_stores_used": False})
    same_ids("Current declaration review links", actual,
             (identity for identity, entry in entries.items() if REVIEW_RECONCILIATION in entry["evidence"]))
    release = json.loads((root / INVENTORY / "r5-task-threshold-labels-verification.json").read_bytes())
    require_fields("Current declaration review wheel", report, {"wheel": release["wheel"],
                                                                "wheel_source_commit": release["source_commit"]})
    source = tree_files(report["test_source_commit"])
    test_paths = {selector.partition("::")[0] for cases in DECLARATION_REVIEW_TESTS.values() for selector in cases}
    require_fields("Current declaration review test blobs", report, {"tests": {path: source[path][1] for path in test_paths}})
    same_ids("Current declaration review test editions", DECLARATION_REVIEW_TESTS, report["runs"])
    if verify_artifacts:
        wheel = verify_file(root, report["wheel"])
        replay = report.get("qualified_replay")
        if replay:
            conftest = git("show", f"{report['test_source_commit']}:upstream/core/tests/conftest.py")
            original_site = b'_CORE_SRC = Path(__file__).resolve().parents[3] / "src"'
            installed_site = b'_CORE_SRC = Path(os.environ["PULSE_DECLARATION_INSTALLED_SITE"]).resolve(strict=True)'
            community_source = b'        if checkout.edition == "community"\n    ),\n    None,\n)'
            if conftest.count(original_site) != 1 or conftest.count(community_source) != 1:
                raise ValueError("The installed declaration test harness no longer has its original source binding")
            installed_conftest = conftest.replace(original_site, installed_site)
            composed_conftest = installed_conftest.replace(
                community_source, community_source.replace(b"    None,", b"    _CORE_SRC,"),
            )
            with ZipFile(wheel) as archive:
                members = {entry.filename for entry in archive.infolist()
                           if not entry.is_dir() and not entry.filename.endswith(".dist-info/RECORD")}
            runs = replay["runs"]
            for edition, run in runs.items():
                verify_file(root, run["runner"])
                expected_conftest = composed_conftest if edition == "core" else installed_conftest
                provenance = json.loads(verify_file(root, run["provenance"]).read_bytes())
                require_fields(f"Installed declaration replay provenance for {edition}", provenance, {
                    "test_source_commit": report["test_source_commit"], "test_blobs": report["tests"],
                    "wheel": report["wheel"], "wheel_source_commit": report["wheel_source_commit"],
                    "original_stores_used": False, "installed_members_checked": len(members),
                    "core_conftest_before_sha256": sha256(conftest).hexdigest(),
                    "core_conftest_after_sha256": sha256(expected_conftest).hexdigest(),
                    "pytest": "9.1.1", "pytest_asyncio": "1.4.0",
                })
                imports = json.loads(verify_file(root, run["imports"]).read_bytes())
                require_fields(f"Installed declaration import origins for {edition}", imports, {
                    "core": "core/__init__.py", "pulse_lite": "pulse_lite/__init__.py",
                })
                if not set(imports.values()) <= members:
                    raise ValueError(f"The {edition} declaration replay loaded modules outside the wheel")
        else:
            for proof in report["harness"]:
                verify_file(root, proof)
            runs = report["runs"]
        same_ids("Installed declaration review editions", DECLARATION_REVIEW_TESTS, runs)
        selection = json.loads(verify_file(root, (replay or report)["selection"]).read_bytes())
        if selection != DECLARATION_REVIEW_TESTS:
            raise ValueError("The declaration review did not select the expected regression tests")
        for edition, run in runs.items():
            verify_file(root, run["log"])
            terminal = verify_file(root, run["exit"]).read_text(encoding="utf-8")
            if (replay and json.loads(terminal) != {"exit_code": 0}) or (not replay and terminal.strip() != "0"):
                raise ValueError(f"The installed declaration review did not pass for {edition}")
            seen = observe_junit(verify_file(root, run["junit"]))
            remaining = set(seen)
            for selector in selection[edition]:
                if "::" in selector:
                    owner, method = junit_identity(selector)
                    matching = {key for key in seen if key[0] == owner and key[1].partition("[")[0] == method}
                else:
                    module = selector.removesuffix(".py").replace("/", ".")
                    matching = {key for key in seen if key[0] == module or key[0].startswith(module + ".")}
                if not matching or any(seen[key] != ["passed"] for key in matching):
                    raise ValueError(f"Missing passing installed review test: {selector}")
                remaining.difference_update(matching)
            if remaining or len(seen) != report["runs"][edition]["passed"]:
                raise ValueError(f"The installed declaration replay contains unexpected cases for {edition}")
    return {"reviewed_declarations": len(actual), "by_outcome": by_outcome,
            "installed_regressions": sum(run["passed"] for run in report["runs"].values())}


def verify_domain_enums(domain: dict, matrix: dict) -> dict:
    indexed = {identity: row for identity, row in domain.items() if row["kind"] in {"enum", "enum_factory"}}
    expected = {}
    original_declarations = {}
    for edition, (_, baseline, _) in BASELINES.items():
        paths = {path: entry[1] for path, entry in tree_files(baseline).items()
                 if path.startswith("src/") and path.endswith(".py")}
        blobs = read_blobs(set(paths.values()))
        for path, blob in paths.items():
            source = blobs[blob]
            if b"enum" not in source:
                continue
            original = enum_declarations(ast.parse(source, filename=path))
            if not original:
                continue
            relocated = enum_declarations(ast.parse(transform(source), filename=path))
            for name, node in original.items():
                identity = f"domain:{edition}:{path}#{name}"
                expected[identity] = {"repository": edition, "path": path, "symbol": name,
                                      "line": str(node.lineno), **enum_inventory_fields(node)}
                original_declarations[identity] = relocated[name]
    same_ids("Pinned Enum declarations", expected, indexed)
    current_tree = tree_files("HEAD")
    destinations = {destination(row["repository"], row["path"]) for row in expected.values()}
    candidate_paths = {path: current_tree[path][1] for path in destinations if path in current_tree}
    blobs = read_blobs(set(candidate_paths.values()))
    current = {path: enum_declarations(ast.parse(blobs[blob], filename=path)) for path, blob in candidate_paths.items()}

    surface = "domain:core:src/okto_pulse/core/kg/rebuild_audit.py#CognitiveUnsafePayloadSurface"
    rest_update = ast.dump(ast.parse('REST_UPDATE = "rest_update"').body[0])
    observed = Counter()
    for identity, row in expected.items():
        require_fields(identity, indexed[identity], row)
        candidate_path = destination(row["repository"], row["path"])
        actual = current.get(candidate_path, {}).get(row["symbol"])
        if actual is None:
            raise ValueError(f"Missing retained Enum: {identity}")
        original = original_declarations[identity]
        if identity == surface and isinstance(actual, ast.ClassDef):
            require_fields(identity, matrix[identity], {"disposition": "MODIFY", "authority": "M02/M11/R08"})
            additions = [item for item in actual.body if ast.dump(item) == rest_update]
            if len(additions) != 1:
                raise ValueError(f"Missing or duplicate approved REST audit member: {identity}")
            actual.body.remove(additions[0])
            observed["approved_rest_audit_addition"] += 1
        else:
            observed["preserved"] += 1
        if ast.dump(actual) != ast.dump(original):
            raise ValueError(f"Unexpected Enum contract delta: {identity}")
    return {"class_declarations": sum(row["kind"] == "enum" for row in expected.values()),
            "factory_declarations": sum(row["kind"] == "enum_factory" for row in expected.values()), **observed}


def verify_domain_dataclasses(root: Path, domain: dict, files: dict, matrix: dict) -> tuple[dict, dict]:
    indexed = {identity: row for identity, row in domain.items() if row["kind"] == "dataclass"}
    product_files = [row for row in files.values() if row["path"].startswith("src/") and row["path"].endswith(".py")]
    blobs = read_blobs({row["git_blob"] for row in product_files})
    expected = {}
    for row in product_files:
        path, edition = row["path"], row["repository"]
        raw = blobs[row["git_blob"]]
        if b"dataclass" not in raw:
            continue
        for node in dataclass_declarations(ast.parse(raw, filename=path)):
            identity = f"domain:{edition}:{path}#{node.name}"
            if identity in expected:
                raise ValueError(f"Duplicate pinned dataclass declaration: {identity}")
            expected[identity] = {"path": path, "repository": edition, "symbol": node.name,
                                  "line": str(node.lineno), **dataclass_inventory_fields(node)}
    same_ids("Pinned dataclass declarations", expected, indexed)
    source_proofs = indexed_csv(root, Path(SOURCE_PROOFS))
    declaration_proofs = indexed_csv(root, Path(DECLARATION_RESULTS))
    changes = {}
    counts = Counter()
    for identity, row in expected.items():
        require_fields(identity, indexed[identity], row)
        file = f"files:{row['repository']}:{row['path']}"
        if file in source_proofs:
            counts["unchanged_file"] += 1
            continue
        comparison = declaration_proofs[identity]
        if comparison["observed"] == "unchanged_declaration":
            counts["unchanged_declaration"] += 1
            continue
        decision = matrix[identity]
        if (comparison["observed"] != "changed_declaration" or decision["disposition"] != "MODIFY"
                or decision["authority"] == "DEFAULT KEEP"):
            raise ValueError(f"Unapproved dataclass declaration difference: {identity}")
        changes[identity] = {"authority": decision["authority"], "justification": decision["justification"],
                             "candidate_path": comparison["candidate_path"], "candidate_blob": comparison["candidate_blob"]}
        counts["modified"] += 1
    return {"class_declarations": len(expected), **counts}, dict(sorted(changes.items()))


def verify_domain_replay_sources(commit, selectors, source_files):
    expected = {selector.split("::", 1)[0] for selector in selectors}
    same_ids("Domain regression source files", expected, source_files)
    for path, digest in source_files.items():
        if sha256(git("show", f"{commit}:{path}")).hexdigest() != digest:
            raise ValueError(f"Domain regression test does not match its recorded source: {path}")


def verify_domain_replay_terminal(root, run, label, exit_code=0):
    if verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() != str(exit_code):
        raise ValueError(f"Domain replay terminal differs for {label}")
    verify_file(root, run["log"])


def verify_dataclass_replay(root: Path, snapshots: dict, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    counts, changes = verify_domain_dataclasses(root, snapshots["domain"], snapshots["files"], matrix)
    report = json.loads((root / DATACLASS_DOMAIN_EVIDENCE).read_bytes())
    require_fields("Dataclass verification", report, {
        "counts": counts, "changes": changes, "tags": {edition: baseline[1] for edition, baseline in BASELINES.items()},
    })
    same_ids("Dataclass change evidence links", changes, {
        identity for identity, entry in entries.items() if DATACLASS_DOMAIN_EVIDENCE.as_posix() in entry["evidence"]
    })
    tests = report["regressions"]
    same_ids("Dataclass verification suites", BASELINES, tests)
    installed = report["installed"]
    require_fields("Installed dataclass probe", installed["observed"], {
        "wheel_sha256": installed["wheel"]["wheel_sha256"],
        "legacy_board_import_retained": True,
        "board_fields": ["allow_agent_self_answering", "require_full_context_for_critical_actions", "settings"],
        "board_policy": {"repeat_authorship": True, "require_full_context": False},
        "native_command_defaults": {"target_spec_id": None, "expected_board_id": None, "preserve_metric_overrides": False},
    })
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        if fresh:
            same_ids("Dataclass regression replay suites", tests, fresh["regressions"])
            verify_domain_replay_terminal(root, fresh["census"], "dataclass census")
            census = verify_file(root, fresh["census"]["log"]).read_text(encoding="utf-8")
            if "Import aliases resolved. Missing and unapproved declarations were rejected." not in census:
                raise ValueError("Dataclass census replay did not record the negative checks")
            verify_file(root, fresh["census"]["runner"])
            installed_run = fresh["installed"]
            verify_domain_replay_terminal(root, installed_run, "installed dataclass probe")
            for name in ("script", "report"):
                if installed_run[name]["sha256"] != installed[name]["sha256"]:
                    raise ValueError(f"Installed dataclass {name} differs from the earlier artifact")
        else:
            verify_file(root, report["census_negative_checks"])
            installed_run = installed
        for edition, result in tests.items():
            replay = fresh["regressions"][edition] if fresh else result
            observed = observe_junit(verify_file(root, replay["junit"]))
            if Counter(outcome for values in observed.values() for outcome in values) != {"passed": result["passed"]}:
                raise ValueError(f"Dataclass regression observations differ for {edition}")
            if fresh:
                verify_domain_replay_sources(report["regression_source_commit"], result["files"], replay["source_files"])
                verify_domain_replay_terminal(root, replay, f"dataclass {edition}")
            else:
                verify_file(root, result["log"])
        wheel = installed["wheel"]
        verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
        verify_file(root, installed_run["script"])
        observed = json.loads(verify_file(root, installed_run["report"]).read_bytes())
        if observed != installed["observed"]:
            raise ValueError("Installed dataclass observations differ from the replay")
    return {**counts, "regression_cases": sum(result["passed"] for result in tests.values())}


def verify_domain_typing_contracts(domain: dict, matrix: dict) -> tuple[dict, dict]:
    indexed = {identity: row for identity, row in domain.items() if row["kind"] in TYPING_KINDS}
    pinned = {(edition, path): blob for edition, (_, ref, _) in BASELINES.items()
              for path, (_, blob, _) in tree_files(ref).items() if path.startswith("src/") and path.endswith(".py")}
    candidate = {("lite", path): blob for path, (_, blob, _) in tree_files("HEAD").items()
                 if path.startswith("src/") and path.endswith(".py")}
    blobs = read_blobs(set(pinned.values()) | set(candidate.values()))
    original = scan_typing_contracts({origin: blobs[blob] for origin, blob in pinned.items()})
    current = scan_typing_contracts({origin: blobs[blob] for origin, blob in candidate.items()})
    expected = {}
    changes = {}
    kinds = Counter()
    for (edition, path), declarations in original.items():
        relocated = source_declarations(transform(blobs[pinned[edition, path]]), path)
        target = destination(edition, path)
        for name, (kind, node) in declarations.items():
            symbol = typing_domain_symbol(name, node)
            identity = f"domain:{edition}:{path}#{symbol}"
            expected[identity] = {
                "repository": edition, "path": path, "symbol": symbol, "line": str(node.lineno),
                **typing_inventory_fields(kind, node),
            }
            kinds[kind] += 1
            source, = [item for item in relocated[name] if item.lineno == node.lineno]
            found = current.get(("lite", target), {}).get(name)
            if found is None or found[0] != kind:
                raise ValueError(f"Missing or retyped pinned contract: {identity}")
            after = compact_ast_dump(found[1])
            before = compact_ast_dump(source)
            if before == after:
                continue
            decision = matrix.get(identity, {})
            if (identity not in OPTIONAL_PORT_PARAMETERS or decision.get("disposition") != "MODIFY"
                    or decision["authority"] == "DEFAULT KEEP" or not isinstance(source, ast.ClassDef)
                    or compact_ast_dump(optional_port_extension(identity, source)) != after):
                raise ValueError(f"Unapproved typing contract difference: {identity}")
            method, parameter = OPTIONAL_PORT_PARAMETERS[identity]
            changes[identity] = {
                "authority": decision["authority"], "candidate_path": target,
                "method": method, "added_keyword_only": parameter, "default": False,
                "pinned_ast_sha256": sha256(before.encode()).hexdigest(), "lite_ast_sha256": sha256(after.encode()).hexdigest(),
            }
    same_ids("Pinned typing contract inventory", indexed, expected)
    same_ids("Authorized typing syntax differences", changes, OPTIONAL_PORT_PARAMETERS)
    for identity, row in expected.items():
        require_fields(identity, indexed[identity], row)
    return {"declarations": len(expected), "kinds": dict(kinds), "unchanged": len(expected) - len(changes),
            "modified": len(changes)}, changes


def verify_typing_replay(root: Path, domain: dict, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    counts, changes = verify_domain_typing_contracts(domain, matrix)
    report = json.loads((root / TYPING_DOMAIN_EVIDENCE).read_bytes())
    require_fields("Typing contract verification", report, {
        "counts": counts, "changes": changes, "tags": {edition: baseline[1] for edition, baseline in BASELINES.items()},
    })
    same_ids("Typing change evidence links", changes, (
        identity for identity, entry in entries.items() if TYPING_DOMAIN_EVIDENCE.as_posix() in entry["evidence"]
    ))
    baseline, candidate = (report["runtime"][label]["observed"] for label in ("baseline", "candidate"))
    for key in ("typed_dicts", "named_tuple", "type_alias"):
        relocated = json.loads(transform(json.dumps(baseline[key]).encode()))
        if relocated != candidate[key]:
            raise ValueError(f"Runtime typing shape differs for {key}")
    optional = {"kind": "KEYWORD_ONLY", "required": False, "default": False}
    for method, parameter in (("graph_scope", "existing_only"), ("spec_resource_port", "native_knowledge"),
                              ("spec_resource_service", "native_knowledge")):
        before, after = baseline["signatures"][method], candidate["signatures"][method]
        if parameter in before or after != {**before, parameter: optional}:
            raise ValueError(f"Runtime typing scope differs for {method}")
    require_fields("Installed Grafx scope", candidate["signatures"]["graph_adapter"], {"existing_only": optional})
    require_fields("Installed scope isolation", candidate, {"native_existing_only": True})
    suites = report["source_regressions"]
    if verify_artifacts:
        fresh = report.get("qualified_replay")
        replay = fresh if fresh else report
        if fresh:
            same_ids("Typing runtime replay editions", report["runtime"], fresh["runtime"])
            same_ids("Typing source replay suites", suites, fresh["source_regressions"])
            for name in ("census", "source_audit"):
                verify_domain_replay_terminal(root, fresh[name], f"typing {name}")
            for name in ("runtime_runner", "source_runner"):
                if fresh[name]["sha256"] != report[name]["sha256"]:
                    raise ValueError(f"Archived typing runner differs: {name}")
        else:
            for name in ("census_terminal", "source_audit_terminal"):
                if verify_file(root, report[name]).read_text(encoding="utf-8-sig").strip() != "0":
                    raise ValueError(f"Typing inventory preparation failed: {name}")
        for label, run in replay["runtime"].items():
            observed = json.loads(verify_file(root, run["result"]).read_bytes())
            expected = report["runtime"][label]["observed"]
            if fresh:
                origins = observed["origins"]
                same_ids(f"Typing module origins for {label}", expected["origins"], origins)
                marker = "/src/" if label == "baseline" else "/site-packages/"
                for name, path in origins.items():
                    reference = expected["origins"][name]
                    if marker not in path or path.rsplit(marker, 1)[1] != reference.rsplit(marker, 1)[1]:
                        raise ValueError(f"Runtime typing module origin differs for {name}")
                observed["origins"] = expected["origins"]
            if observed != expected:
                raise ValueError(f"Runtime typing observation differs for {label}")
            verify_domain_replay_terminal(root, run, f"typing {label}")
        verify_file(root, replay["runtime_runner"])
        verify_file(root, {"path": report["wheel_path"], "sha256": candidate["wheel"]["wheel_sha256"]})
        cases = {}
        for label, group in replay["source_regressions"].items():
            observations = observe_junit(verify_file(root, group["junit"]))
            outcomes = Counter(value for values in observations.values() for value in values)
            if outcomes != suites[label]["outcomes"]:
                raise ValueError(f"Typing regression case totals differ for {label}")
            verify_domain_replay_terminal(root, group, f"typing {label}", int(bool(outcomes["failure"])))
            selection = verify_file(root, group["selection"])
            if fresh:
                if group["selection"]["sha256"] != suites[label]["selection"]["sha256"]:
                    raise ValueError(f"Archived typing test selection differs for {label}")
                selectors = selection.read_text(encoding="utf-8-sig").splitlines()
                verify_domain_replay_sources(report["source_commit"], selectors, group["source_files"])
            cases[label] = observations
        mixed, core = cases["knowledge"], cases["knowledge-core"]
        failed = {identity for identity, outcome in mixed.items() if outcome == ["failure"]}
        if not failed or not failed <= core.keys() or any(outcome != ["passed"] for outcome in core.values()):
            raise ValueError("The isolated Core replay does not account for the mixed run failures")
        passed = {identity for observations in cases.values() for identity, outcome in observations.items() if outcome == ["passed"]}
        if len(passed) != report["unique_source_passes"]:
            raise ValueError("The number of distinct passing typing regressions differs")
        verify_file(root, replay["source_runner"])
    return {**counts, "source_regression_cases": report["unique_source_passes"]}


def verify_domain_pydantic(domain: dict, matrix: dict) -> tuple[dict, dict]:
    indexed = {identity: row for identity, row in domain.items() if row["kind"].startswith("pydantic_")}
    baseline_paths = {
        (edition, path): blob
        for edition, (_, pin, _) in BASELINES.items() for path, (_, blob, _) in tree_files(pin).items()
        if path.startswith("src/") and path.endswith(".py")
    }
    candidate_paths = {
        ("lite", path): blob
        for path, (_, blob, _) in tree_files("HEAD").items() if path.startswith("src/") and path.endswith(".py")
    }
    blobs = read_blobs(set(baseline_paths.values()) | set(candidate_paths.values()))
    originals = scan_pydantic_models({key: blobs[blob] for key, blob in baseline_paths.items()})
    candidates = scan_pydantic_models({key: blobs[blob] for key, blob in candidate_paths.items()})
    expected = {}
    observations = Counter()
    changes = {}
    for (edition, path), declarations in originals.items():
        original_index = source_declarations(transform(blobs[baseline_paths[(edition, path)]]), path)
        target = destination(edition, path)
        current = candidates.get(("lite", target), {})
        for name, original in declarations.items():
            identity = f"domain:{edition}:{path}#{name}"
            expected[identity] = {
                "repository": edition, "path": path, "symbol": name, "line": str(original.lineno),
                **pydantic_inventory_fields(original),
            }
            pinned, = [node for node in original_index[name] if node.lineno == original.lineno]
            before = compact_ast_dump(pinned)
            found = current.get(name)
            after = compact_ast_dump(found) if found is not None else None
            if before == after:
                observations["unchanged"] += 1
                continue
            row = matrix.get(identity, {})
            disposition = "MODIFY" if after is not None else "REMOVE"
            if row.get("disposition") != disposition or row["authority"] == "DEFAULT KEEP":
                raise ValueError(f"Unapproved Pydantic declaration difference: {identity}")
            changes[identity] = {
                "disposition": disposition, "authority": row["authority"], "candidate_path": target,
                "tag_normalized_ast_sha256": sha256(before.encode()).hexdigest(),
                "lite_ast_sha256": sha256(after.encode()).hexdigest() if after is not None else None,
            }
            observations[disposition.lower()] += 1
    same_ids("Pinned Pydantic declarations", expected, indexed)
    for identity, row in expected.items():
        require_fields(identity, indexed[identity], row)
    counts = Counter(row["kind"] for row in expected.values())
    return {
        "class_declarations": counts["pydantic_model"], "factory_declarations": counts["pydantic_factory"],
        **observations,
    }, changes


def verify_pydantic_replay(
    root: Path, domain: dict, matrix: dict, entries: dict, *, verify_artifacts: bool = False,
) -> dict:
    counts, changes = verify_domain_pydantic(domain, matrix)
    report = json.loads((root / PYDANTIC_DOMAIN_EVIDENCE).read_bytes())
    release = json.loads((root / INVENTORY / "r5-release-cross-surface-replay.json").read_bytes())
    candidate = release["current_installed_comparison"]
    factories = sorted(row["symbol"] for row in domain.values() if row["kind"] == "pydantic_factory")
    require_fields("Pydantic evidence", report, {
        "counts": counts, "changes": changes, "wheel": candidate["wheel"],
        "wheel_source_commit": candidate["source_commit"], "factory_components": factories,
        "installed_openapi_canonical_sha256": candidate["rest"]["installed_openapi_canonical_sha256"],
    })
    same_ids("Pydantic change evidence links", changes, {
        identity for identity, entry in entries.items() if PYDANTIC_DOMAIN_EVIDENCE.as_posix() in entry["evidence"]
    })
    history = ("ClosedGuidelineMetric", "GuidelineExportMetricV3-Input", "GuidelineExportMetricV3-Output")
    same_ids("Historic Guideline metric schemas", history, report["historical_metric_components"])
    symbols = set(factories) | set(history) | {domain[identity]["symbol"] for identity in changes}
    components = report["components"]
    same_ids("Pydantic wire schema comparisons", symbols, components)
    for name in (*factories, *history):
        row = components[name]
        if not row["lite_sha256"] or row["lite_sha256"] != row["tag_sha256"]:
            raise ValueError(f"Missing or changed retained OpenAPI component {name}")
    removed = components["GuidelineMetricRequest"]
    if removed["tag_sha256"] is None or removed["lite_sha256"] is not None:
        raise ValueError("Guideline authoring metric request does not match its approved removal")
    require_fields("Installed Guideline inputs", report["installed_guideline_inputs"], {
        name: {"retained_payload_accepted": True, "removed_field_errors": [{"path": [field], "type": "extra_forbidden"}]}
        for name, field in (("GuidelineRevisionPatchRequest", "metrics"),
                            ("PreviewGuidelineImpactRequest", "proposed_metric_threshold_overrides"))
    })
    if verify_artifacts:
        baseline = json.loads((root / INVENTORY / "baseline-openapi.json").read_bytes())
        artifacts = report["artifacts"]
        fresh = report.get("qualified_replay")
        if fresh:
            same_ids("Archived Pydantic artifacts", artifacts, fresh["artifacts"])
            wheel = report["wheel"]
            verify_file(root, {"path": wheel["path"], "sha256": wheel["wheel_sha256"]})
            verify_file(root, fresh["runner"])
            verify_file(root, fresh["log"])
            if verify_file(root, fresh["terminal"]).read_text().strip() != "0":
                raise ValueError("Installed Pydantic replay exited unsuccessfully")
            raw_documents = {name: decompress(verify_file(root, proof).read_bytes())
                             for name, proof in fresh["artifacts"].items()}
            for name, raw_document in raw_documents.items():
                if sha256(raw_document).hexdigest() != artifacts[name]["sha256"]:
                    raise ValueError(f"Archived Pydantic artifact differs from its recorded bytes: {name}")
        else:
            raw_documents = {name: verify_file(root, proof).read_bytes() for name, proof in artifacts.items()}
        installed = json.loads(raw_documents["openapi"])
        installed_inputs = json.loads(raw_documents["guideline_inputs"])
        if (sha256(json.dumps(installed, sort_keys=True).encode()).hexdigest() !=
                report["installed_openapi_canonical_sha256"]):
            raise ValueError("Installed OpenAPI document differs from the release comparison")
        require_fields("Installed Pydantic replay", report, {
            "components": compare_openapi_models(baseline, installed, symbols), "installed_guideline_inputs": installed_inputs,
        })
    return counts


def verify(root: Path, *, verify_replay_artifacts: bool = False) -> dict:
    def document(name: str) -> dict:
        return json.loads((root / INVENTORY / name).read_bytes())

    origins = document("baseline-identity.json")["origins"]
    same_ids("Pinned editions", BASELINES, origins)
    for edition, (_, commit, tree) in BASELINES.items():
        require_fields(edition, origins[edition], {"git_commit": commit, "git_tree": tree, "version": "0.4.3"})
    git("merge-base", "--is-ancestor", TRANSPLANT, "HEAD")
    require_fields("Pinned transplant", document("transplant-blob-coverage.json"),
                   verify_transplant(TRANSPLANT, root / INVENTORY / "files.csv"))

    snapshots = {
        name: indexed_csv(root, INVENTORY / f"{name}.csv") for name in SOURCE_TABLES
    }
    source = indexed_csv(root, INVENTORY / "SOURCE_CHANGE_MATRIX.csv")
    all_source = {key: row for table in snapshots.values() for key, row in table.items()}
    same_ids("Frozen source matrix", all_source, source)
    counts = {name: len(rows) for name, rows in snapshots.items()}
    if len(all_source) != sum(counts.values()):
        raise ValueError("Frozen source inventories share IDs")
    require_fields("Source census", document("source-census.json"), {
        "counts": counts, "total": len(all_source),
        "dispositions": dict(Counter(row["disposition"] for row in source.values())),
    })
    tagged_source_replay = verify_frozen_source_inventory(snapshots, source, origins)

    files = snapshots["files"]
    file_counts = Counter(row["repository"] for row in files.values())
    same_ids("Editions in file inventory", BASELINES, file_counts)
    for edition in BASELINES:
        require_fields(f"{edition} file count", origins[edition], {"files": file_counts[edition]})
    for identity, row in all_source.items():
        edition, path = row["repository"], row["path"]
        if f"files:{edition}:{path}" not in files:
            raise ValueError(f"Frozen source row {identity} does not refer to an inventoried file")
        require_fields(identity, source[identity], {
            "repository": edition, "path": path, "symbol": row["symbol"],
        })
    relational_catalog = document("baseline-relational-domain.json")
    require_fields("Relational baseline tags", relational_catalog, {
        f"baseline_{edition}_commit": origin["git_commit"] for edition, origin in origins.items()
    })
    relational_domain = verify_relational_domain(
        snapshots["domain"], files, relational_catalog,
        document("r5-installed-sqlite-preservation.json"),
    )
    relational_navigation = verify_relational_navigation(
        root, relational_catalog, verify_artifacts=verify_replay_artifacts,
    )

    tools = indexed_csv(root, INVENTORY / "mcp_tools.csv")
    routes = indexed_csv(root, INVENTORY / "api_routes.csv")
    resources = indexed_csv(root, INVENTORY / "resources.csv")
    ui = indexed_csv(root, INVENTORY / "ui_components.csv")
    gates = indexed_csv(root, Path("GATE_MATRIX.csv"))
    pinned = origins["core"]["git_commit"]
    pinned_community = origins["community"]["git_commit"]

    def pinned_source(path: str) -> bytes:
        return git("show", f"{pinned}:{path}")

    def pinned_community_source(path: str) -> bytes:
        return git("show", f"{pinned_community}:{path}")

    operational_rows = operational_gate_rows(
        pinned_source, pinned_community_source,
        [row for identity, row in gates.items() if identity.startswith("board_setting:")],
    )
    baseline_openapi = document("baseline-openapi.json")
    baseline_schemas = baseline_openapi["components"]["schemas"]
    board_fields = baseline_schemas["BoardSettings"]["properties"]
    gate_board_defaults = verify_gate_board_defaults(gates, baseline_schemas, pinned_source)
    native_rows = native_gate_rows(pinned_source, pinned_community_source, board_fields)
    same_ids("Pinned normalized gate contracts", (row["id"] for row in native_rows), (
        identity for identity, row in gates.items()
        if row["schema"].startswith(f"core:{NATIVE_GATE_CORE}/{NATIVE_GATE_CONTRACT_PATH}:")
    ))
    require_fields("Normalized gate binding evidence", document(Path(NATIVE_GATE_BINDINGS_EVIDENCE).name), {
        "tags": {"core": pinned, "community": pinned_community},
        "gate_bindings": {row["id"]: {
            "contract": json.loads(row["baseline_contract"]),
            "services": json.loads(row["service_reference_candidates"]),
            "ui": json.loads(row["ui_references"]),
            "tests": json.loads(row["test_reference_candidates"]),
        } for row in native_rows},
    })
    ui_lines = {f'{row["path"]}:{row["line"]}' for row in ui.values()}
    test_lines = {f'{row["repository"]}:{row["path"]}:{row["line"]}'
                  for row in snapshots["test_baseline"].values()}
    for row in native_rows:
        require_fields(row["id"], gates[row["id"]], row)
        if NATIVE_GATE_BINDINGS_EVIDENCE not in gates[row["id"]]["test_evidence"].split("; "):
            raise ValueError(f'Missing normalized gate binding evidence for {row["id"]}')
        for column, indexed_references in (("ui_references", ui_lines), ("test_reference_candidates", test_lines)):
            if missing := set(json.loads(row[column])) - indexed_references:
                raise ValueError(f'{row["id"]} has unindexed {column}: {sorted(missing)}')
    for row in operational_rows:
        require_fields(row["id"], gates[row["id"]], row)
        if missing := set(json.loads(row["test_reference_candidates"])) - test_lines:
            raise ValueError(f'{row["id"]} has unindexed test references: {sorted(missing)}')
        contract = json.loads(row["baseline_contract"])
        for schema in ("SpecUpdate", "SpecResponse"):
            fields = baseline_schemas[schema]["properties"]
            for field in contract.get("spec_overrides", ()):
                if field not in fields:
                    raise ValueError(f'{row["id"]} override {field} missing from {schema}')
    operational_sources = operational_gate_sources(pinned_source, lambda path: (root / path).read_bytes())
    require_fields("Operational gate evidence", document(Path(OPERATIONAL_GATE_EVIDENCE).name), {
        "baseline_core": pinned,
        "gates": [row["id"] for row in operational_rows],
        "declarations": operational_sources,
    })
    closeout = document(Path(ARCHITECTURE_CLOSEOUT).name)
    closeout_rows = [row for row in operational_rows if ARCHITECTURE_CLOSEOUT in row["test_evidence"].split("; ")]
    release = document(Path(PROGRESS_PAGINATION).name)
    service = "src/core/services/resource_gate.py"
    service_bytes = git("show", f"{closeout['source_commit']}:{service}")
    wheel = release["wheel"]
    canonical_wheel = {**wheel, "path": f"dist/{Path(wheel['path']).name}"}
    require_fields("Architecture closeout replay", closeout, {
        "baseline_core": pinned,
        "baseline_community": pinned_community,
        "gate_ids": [row["id"] for row in closeout_rows],
        "source_commit": release["source_commit"],
        "product_commit": release["source_commit"],
        "wheel": canonical_wheel,
        "resource_gate_sha256": sha256(service_bytes).hexdigest(),
        "original_stores_used": False,
    })
    expected_closeout_cases = {}
    for test in closeout["test_declarations"]:
        row = snapshots["test_baseline"][test["id"]]
        require_fields(test["id"], row, {"repository": "core", "line": str(test["baseline_line"])})
        expected_closeout_cases[(Path(row["path"]).stem, test["name"])] = ["passed"]
    if len(expected_closeout_cases) != 5 or set(closeout["runs"]) != {"source", "installed"}:
        raise ValueError("Missing architecture closeout cases or replay modes")
    if verify_replay_artifacts:
        with ZipFile(verify_file(root, closeout["wheel"])) as wheel:
            if wheel.read(service.removeprefix("src/")) != service_bytes:
                raise ValueError("Installed architecture closeout service differs from the qualified source")
        for run in closeout["runs"].values():
            verify_file(root, run["log"])
            observed = observe_junit(verify_file(root, run["junit"]))
            cases = {(module.rsplit(".", 1)[-1], name): outcome for (module, name), outcome in observed.items()}
            if cases != expected_closeout_cases or len(observed) != run["passed"]:
                raise ValueError("Architecture closeout JUnit results differ from the pinned case set")
        harness = closeout["installed_harness"]
        runner = (root / harness["runner"]["path"]).read_text(encoding="utf-8")
        fixture = (root / harness["conftest"]["path"]).read_text(encoding="utf-8")
        if (sha256(runner.encode()).hexdigest() != harness["runner"]["sha256"]
                or sha256(fixture.encode()).hexdigest() != harness["conftest"]["source_sha256"]
                or sha256(installed_fixture(fixture).encode()).hexdigest() != harness["conftest"]["installed_sha256"]):
            raise ValueError("Architecture closeout fixture or runner differs from the pinned replay")
    sdlc_census = transition_census(root, origins["core"]["git_commit"])
    if json.loads((root / SDLC_TRANSITION_CENSUS).read_bytes()) != sdlc_census:
        raise ValueError("SDLC transition census differs from the pinned registry replay")
    if SDLC_TRANSITION_CENSUS not in gates["gate_contract:state_transition"]["test_evidence"].split("; "):
        raise ValueError("The state transition gate is missing its registry census")
    rest_transition_replay = verify_rest_transition_bindings(root, sdlc_census, routes, gates)
    transition_gate_count = verify_transition_gate_inventory(
        gates, pinned_source(f"src/okto_pulse/{REGISTRY_SOURCE}"), sdlc_census,
        snapshots["test_baseline"],
        pinned_source=pinned_source,
    )
    planning_gate_count = verify_planning_gate_inventory(
        gates, document(Path(INSTALLED_PLANNING_GATES_EVIDENCE).name), origins["core"]["git_commit"],
    )
    phase_report = document(Path(TRACEABILITY_PHASE_INVENTORY_EVIDENCE).name)["phase_selector"]
    phase_prefix = "gate_contract:code_traceability_"
    traceability_scope = code_traceability_scope_bindings(pinned_source)
    same_ids(
        "Pinned Code Traceability gate phases",
        (phase_prefix + phase for phase in phase_report["baseline_selected_edges_by_phase"]),
        (identity for identity in gates if identity.startswith(phase_prefix)),
    )
    for phase in phase_report["baseline_selected_edges_by_phase"]:
        identity = phase_prefix + phase
        gate = gates[identity]
        contract = json.loads(gate["baseline_contract"])
        if (
            contract["stage"] != phase
            or contract.get("scope") != {"subject_type": contract["entity"].lower(), **traceability_scope}
            or "code_traceability.mode" not in contract["board_settings"]
            or not json.loads(gate["test_reference_candidates"])
            or not json.loads(gate["service_reference_candidates"])
        ):
            raise ValueError(f"Missing native bindings for {identity}")
    for identity, row in gates.items():
        if identity.startswith("gate_contract:") and not json.loads(row["baseline_contract"]).get("scope"):
            raise ValueError(f"Missing scope for normalized gate {identity}")
    traceability_scope_replay = verify_traceability_scope_replay(
        root, gates, phase_report, document("r5-final-code-traceability-scopes.json"),
        verify_artifacts=verify_replay_artifacts,
    )
    addendum = indexed_csv(root, INVENTORY / "r5-addendum-crosswalk.csv")
    same_ids("R5-A1 addendum", (f"A1-{number:02d}" for number in range(1, 16)), addendum)
    for identity, row in addendum.items():
        if f"files:{row['repository']}:{row['path']}" not in files:
            raise ValueError(f"Addendum row {identity} does not refer to an inventoried baseline file")
    crosswalk = indexed_csv(root, Path("MCP_TOOL_CROSSWALK.csv"))
    same_ids("MCP crosswalk", tools, crosswalk)
    schemas = document("baseline-mcp-schemas.json")
    same_ids("Pinned MCP schemas", (row["name"] for row in tools.values()), schemas)
    for identity, tool in tools.items():
        require_fields(identity, crosswalk[identity], {
            "old_tool": tool["name"], "origin_path": tool["path"], "schema_baseline": tool["schema"],
        })
    recorded_resources = {row["uri"] for row in resources.values() if row["id"].startswith("mcp_resource:")}
    same_ids("Pinned MCP resources", document("baseline-mcp-resources.json"), recorded_resources)

    app_routes = {key for key, row in routes.items() if row["repository"] == "community"}
    framework_routes = {
        f"{row['method']}:{row['route']}" for row in routes.values() if row["repository"] == "dependency"
    }
    if len(routes) != len(app_routes) + len(framework_routes):
        raise ValueError("REST inventory has routes outside the application and framework registrations")
    rest_contracts = verify_rest_contracts(routes, baseline_openapi)
    rest_handlers = build_rest_handler_bindings(routes, baseline_openapi, origins["community"]["git_commit"])
    if json.loads((root / REST_HANDLER_BINDINGS).read_bytes()) != rest_handlers:
        raise ValueError("Pinned REST handler bindings differ from the registered routes and tagged source")
    for identity, row in routes.items():
        require_fields(identity, row, handler_inventory_fields(identity, rest_handlers))
    rest_contracts["canonical_handler_inventory"] = {
        "application_routes_with_declared_success": len(rest_handlers["routes"]),
        "routes_with_source_service_references": sum(bool(json.loads(row["source_service_references"]))
                                                     for row in routes.values()),
        "framework_routes_outside_openapi": len(framework_routes),
    }
    require_fields("Pinned registry counts", document("baseline-contract-counts.json"), {
        "core_and_transport_tool_count": len(tools),
        "community_resource_count": len(recorded_resources),
        "http_route_method_count": len(routes),
        "websocket_route_count": len(document("baseline-websockets.json")),
    })

    for row in ui.values():
        file_id = f"files:community:{row['path']}"
        require_fields(row["id"], row, {"git_blob": files[file_id]["git_blob"]})
    ui_catalog = document("ui-baseline-captures.json")
    ui_captures = verify_ui_captures(root, ui, ui_catalog)
    overlay_catalog = document("r5-tagged-ui-overlays.json")
    ui_overlays = verify_ui_overlay_inventory(
        root, ui, ui_catalog, overlay_catalog, document("r5-ui-navigation-inventory.json"),
        verify_artifacts=verify_replay_artifacts,
    )
    ui_screenshot_index = document("ui-screenshot-artifacts.json")
    ui_screenshots = verify_ui_report_screenshots(root, ui_screenshot_index)
    board_stage_keyboard = verify_board_stage_keyboard(
        root, document("r5-board-stage-keyboard-verification.json"), ui_screenshot_index["screenshots"],
    )
    ui_navigation_captures = ui_navigation_capture_map(
        root, ui, ui_catalog, ui_screenshot_index, document("r5-ui-navigation-inventory.json"),
    )
    if document("r5-ui-navigation-capture-map.json") != ui_navigation_captures:
        raise ValueError("The tagged navigation capture map differs from the canonical evidence")
    renderer_catalog = document(UI_RENDERERS)
    ui_renderers = verify_ui_renderer_inventory(
        root, ui, ui_catalog, overlay_catalog, ui_navigation_captures, renderer_catalog,
    )
    ui_rest_entrypoints = verify_ui_rest_entrypoints(
        document(UI_REST_ENTRYPOINTS), renderer_catalog, document(UI_REST_CONSUMERS)["editions"]["tagged"], ui, routes,
    )
    stage_creation_visual_pair = verify_stage_creation_visual_pair(
        root, ui_screenshot_index["screenshots"], {"core": pinned, "community": pinned_community},
        verify_artifacts=verify_replay_artifacts,
    )
    matrix = indexed_csv(root, Path("CHANGE_MATRIX.csv"))
    ui_unlinked_renderers = verify_unlinked_ui_renderers(
        root, matrix, renderer_catalog, document("r5-unlinked-jsx-renderers.json"),
    )
    overlay_viewports = verify_overlay_viewport_captures(
        root, overlay_catalog, ui_catalog, ui_screenshot_index["screenshots"], matrix,
        document("r5-overlay-viewport-capture-map.json"),
    )
    story_topic_menu = verify_story_topic_menu(
        root, overlay_catalog, document("r5-story-topic-menu-browser.json"), verify_artifacts=verify_replay_artifacts,
    )
    domain_enums = verify_domain_enums(snapshots["domain"], matrix)
    sqlite_objects = schema_descriptors(root / INVENTORY)
    grafx_objects = grafx_schema_rows(root / INVENTORY)
    additions = {key for key, row in matrix.items() if row["repository"] == "lite"}
    for identity in additions:
        if not identity.startswith(("files:lite:", "api_routes:lite:", SQLITE_SCHEMA_PREFIX + "lite:")) or not (root / matrix[identity]["path"]).is_file():
            raise ValueError(f"Declared Lite addition does not resolve to a source file: {identity}")
    expected_ids = source.keys() | tools.keys() | routes.keys() | resources.keys() | ui.keys() | gates.keys() | addendum.keys()
    same_ids("Change matrix", expected_ids | additions | sqlite_objects.keys() | grafx_objects.keys(), matrix)
    story_form_accessibility = verify_story_form_accessibility(root, matrix, verify_artifacts=verify_replay_artifacts)
    excalidraw_import = verify_excalidraw_import_keyboard(root, matrix, verify_artifacts=verify_replay_artifacts)

    replayed = build_matrix(
        root / INVENTORY, list(routes.values()), list(crosswalk.values()), list(gates.values()),
        [row for row in resources.values() if row["kind"] == "MCP documentation exposure"],
    )
    same_ids("Generated change matrix", (row["id"] for row in replayed), matrix)
    for row in replayed:
        identity = row["id"]
        require_fields(f"Generated classification for {identity}", matrix[identity], {
            key: row[key] for key in ("disposition", "authority", "justification")
        })
    for identity, route in routes.items():
        require_fields(f"REST inventory classification for {identity}", route, {
            "disposition": matrix[identity]["disposition"],
        })
    for identity, component in ui.items():
        require_fields(
            f"UI inventory classification for {identity}", component,
            ui_inventory_classification(matrix[identity]),
        )

    for table, symbol_field in ((source, "symbol"), (routes, "handler"), (tools, "handler"),
                               (ui, "symbol"), (resources, "symbol"), (addendum, "baseline_symbol")):
        for identity, row in table.items():
            expected = {"path": row["path"]}
            if identity in tools:
                expected["symbol"] = row["name"]
            elif identity in resources and not row[symbol_field]:
                expected["symbol"] = row["id"] if row["id"].startswith("mcp_resource:") else ""
            else:
                expected["symbol"] = row[symbol_field]
            if identity not in tools:
                expected["repository"] = row["repository"]
            require_fields(identity, matrix[identity], expected)
    for identity, gate in gates.items():
        require_fields(identity, matrix[identity], {
            "disposition": gate["disposition"], "authority": gate["authority"],
        })

    coverage = document("feature-preservation-coverage.json")
    entries = coverage["surfaces"]
    sqlite_schema_objects = verify_sqlite_schema_inventory(root, sqlite_objects, matrix, entries,
                                                           verify_artifacts=verify_replay_artifacts)
    sqlite_constraints = verify_sqlite_constraints(root, relational_catalog, sqlite_objects)
    grafx_schema_objects = verify_grafx_schema_inventory(root, grafx_objects, matrix, entries,
                                                         verify_artifacts=verify_replay_artifacts)
    ui_navigation = verify_ui_navigation(root, ui, entries, pinned_community, verify_artifacts=verify_replay_artifacts)
    frontend_inventory_replay = verify_frontend_inventory_replay(root, ui, entries, verify_artifacts=verify_replay_artifacts)
    product_files = verify_product_file_authority(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    core_test_paths = verify_core_test_paths(root, matrix)
    core_test_deltas = verify_core_test_deltas(root, matrix)
    distribution_boundary_deltas = verify_distribution_boundaries(root, matrix)
    community_distribution_tests = verify_community_distribution_tests(root, matrix)
    retained_package_deltas = verify_retained_package_deltas(root, matrix)
    guideline_metric_file_deltas = verify_guideline_metric_file_deltas(root, matrix)
    workflow_file_deltas = verify_workflow_file_deltas(root, matrix)
    file_review_index = verify_file_review_index(root, matrix)
    replaced_test_selectors = verify_replaced_test_selectors(root, snapshots["test_baseline"], matrix)
    uow_test_fixtures = verify_uow_test_fixtures(root, matrix)
    writer_pair = verify_current_writer_pair(root) if verify_replay_artifacts else None
    generated_frontend = verify_generated_frontend(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    task_threshold_labels = verify_task_threshold_labels(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    rendered_baseline = verify_rendered_baseline(root, ui, ui_catalog, entries)
    rendered_baseline["kg_routes"] = verify_kg_route_comparison(
        root, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["dialogs_and_analytics"] = verify_dialog_analytics_captures(
        root, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["standalone_editors"] = verify_standalone_editor_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["spec_dialogs"] = verify_spec_dialog_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["terms_and_guideline_configuration"] = verify_terms_and_guideline_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["node_detail"] = verify_node_detail_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["spec_verification_editors"] = verify_spec_editor_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    rendered_baseline["metrics_panel"] = verify_metrics_panel_captures(
        root, ui, ui_catalog, ui_screenshot_index["screenshots"], entries, verify_artifacts=verify_replay_artifacts,
    )
    same_ids("Preservation coverage index", matrix, entries)
    dispositions = Counter()
    evidence_paths: set[str] = set()
    entries_with_evidence = Counter()
    for identity, row in matrix.items():
        disposition = row["disposition"]
        if disposition not in DISPOSITIONS:
            raise ValueError(f"Invalid disposition for {identity}: {disposition}")
        if disposition in {"MODIFY", "REMOVE"} and (
            row["authority"] in {"", "DEFAULT KEEP"} or not row["justification"].strip()
        ):
            raise ValueError(f"Changed surface has no authority or justification: {identity}")
        require_fields(identity, entries[identity], {"disposition": disposition})
        dispositions[disposition] += 1
        evidence = entries[identity]["evidence"]
        if not isinstance(evidence, list) or any(not isinstance(path, str) for path in evidence):
            raise ValueError(f"Invalid evidence references for {identity}")
        if evidence:
            entries_with_evidence[disposition] += 1
            evidence_paths.update(evidence)
    declared_counts = coverage["dispositions"]
    if (set(declared_counts) - DISPOSITIONS or
            any(declared_counts.get(name, 0) != dispositions[name] for name in DISPOSITIONS)):
        raise ValueError("Preservation coverage disposition counts disagree with the matrix")
    if coverage["total_inventory"] != len(matrix):
        raise ValueError("Preservation coverage total disagrees with the matrix")
    addendum_reports: set[str] = set()
    for identity, row in addendum.items():
        reports = row["evidence"].split("; ")
        if any(not name.strip() for name in reports) or len(reports) != len(set(reports)):
            raise ValueError(f"Invalid addendum evidence references for {identity}")
        if missing := set(reports) - set(entries[identity]["evidence"]):
            raise ValueError(f"Missing addendum coverage links for {identity}: {sorted(missing)}")
        addendum_reports.update(reports)
    runtime_report = json.loads((root / BOARD_SETTINGS_RUNTIME_EVIDENCE).read_bytes())
    runtime_paths = runtime_report["paths_verified_after_restart"]
    if len(runtime_paths) != len(set(runtime_paths)):
        raise ValueError("Board Settings runtime evidence contains duplicate paths")
    same_ids(
        "Board Settings runtime evidence",
        (gate["setting"] for identity, gate in gates.items() if identity.startswith("board_setting:")),
        runtime_paths,
    )
    for identity, gate in gates.items():
        reports = set(gate["test_evidence"].split("; ")) if gate["test_evidence"] else set()
        if identity.startswith("board_setting:") and BOARD_SETTINGS_RUNTIME_EVIDENCE not in reports:
            raise ValueError(f"Missing Board Settings runtime evidence for {identity}")
        if missing := reports - set(entries[identity]["evidence"]):
            raise ValueError(f"Missing gate coverage links for {identity}: {sorted(missing)}")
    for name in evidence_paths:
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Missing preservation evidence: {name}")
    gate_sources = verify_gate_source_inventory(
        root, gates, snapshots["gate_candidates"], snapshots["test_baseline"], entries, matrix,
        verify_artifacts=verify_replay_artifacts,
    )
    retained_pytest, observed_pytest = verify_retained_pytest_results(root, snapshots["test_baseline"], entries)
    retained_rechecks, observed_rechecks = verify_retained_pytest_results(
        root, snapshots["test_baseline"], entries,
        results_file=RECHECK_RESULTS_FILE, summary_file=RECHECK_SUMMARY_FILE,
    )
    current_blob_replacement = verify_current_test_blob_recheck(
        root, snapshots["test_baseline"], entries, verify_artifacts=verify_replay_artifacts,
    )
    current_test_sources = current_test_source_evidence(
        snapshots["test_baseline"], (*observed_pytest, *observed_rechecks), replacement=current_blob_replacement,
    )
    historical_failure_replay = verify_historical_failure_replay(
        root, snapshots["test_baseline"], entries, (*observed_pytest, *observed_rechecks),
        verify_artifacts=verify_replay_artifacts,
    )
    kg_health_parity = verify_kg_health_parity(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    changed_test_replay = verify_changed_test_replay(
        root, snapshots["test_baseline"], entries, resolved_standard_node=kg_health_parity["resolved_standard_node"],
        verify_artifacts=verify_replay_artifacts,
    )
    pinned_acceptance = verify_pinned_acceptance(root, snapshots["test_baseline"], entries)
    source_results = verify_source_results(root, files, matrix, entries)
    declaration_results = verify_declaration_results(root, snapshots, matrix, entries)
    declaration_reviews = verify_current_declaration_reviews(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    ui_declaration_sources = verify_ui_declaration_sources(root, ui, entries)
    ui_absence_reviews = verify_ui_absence_reviews(root, matrix, entries)
    framework_http_replay = verify_framework_http_replay(root, entries)
    installed_wire_contracts = verify_installed_wire_contracts(root, routes, matrix, entries)
    lint_rest_admission = verify_requirement_lint_rest_admission(root, routes, matrix, entries, verify_artifacts=verify_replay_artifacts)
    spec_cycle_review = verify_spec_cycle_review(root, routes, matrix, entries, verify_artifacts=verify_replay_artifacts)
    analytics_http_replay = verify_analytics_http_replay(root, routes, entries, verify_artifacts=verify_replay_artifacts)
    analytics_file_review = verify_analytics_file_review(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    storage_migration_chain = verify_storage_migration_chain(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    stage_rest_replay = verify_stage_rest_replay(root, routes, entries, verify_artifacts=verify_replay_artifacts)
    stage_qa_mutation = verify_stage_qa_mutation(root, routes, entries, verify_artifacts=verify_replay_artifacts)
    story_intake = verify_story_intake_replay(root, routes, entries, verify_artifacts=verify_replay_artifacts)
    rest_regressions = verify_rest_regressions(
        root, routes, entries, matrix, normalize_generated_rest_values, verify_artifacts=verify_replay_artifacts,
    )
    spec_preset_manifest = verify_spec_preset_manifest(
        root, entries, normalize_generated_rest_values, verify_artifacts=verify_replay_artifacts,
    )
    planning_rest_replay = verify_planning_rest_replay(
        root, routes, entries, normalize_generated_rest_values, verify_artifacts=verify_replay_artifacts,
    )
    agent_admin_rest = verify_agent_admin_rest(
        root, routes, entries, matrix, normalize_generated_rest_values, verify_artifacts=verify_replay_artifacts,
    )
    cold_board_delete_fix = verify_cold_board_delete_fix(root, entries, matrix, verify_artifacts=verify_replay_artifacts)
    catalog_gate_replay = verify_catalog_gate_replay(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    exploration_rest_replay = verify_exploration_replay(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    stage_validation_rest_replay = verify_stage_validation_replay(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    planning_authoring_rest_replay = verify_planning_authoring_replay(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    code_traceability_rest_replay = verify_code_traceability_rest(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    receipt_content_restart = verify_receipt_content_restart(root, gates, entries, verify_artifacts=verify_replay_artifacts)
    target_execution_credential_replay = verify_target_execution_credential_replay(
        root, routes, matrix, verify_artifacts=verify_replay_artifacts,
    )
    target_receipt_rest = verify_target_receipt_rest(root, routes, matrix, entries,
                                                    verify_artifacts=verify_replay_artifacts)
    cognitive_rest_replay = verify_cognitive_rest(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    cognitive_inventory_replay = verify_cognitive_inventory_replay(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    semantic_exceptions_rest_replay = verify_semantic_exceptions_rest(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    human_delivery_rebase_rest_replay = verify_human_delivery_rebase_rest(
        root, routes, entries, matrix, verify_artifacts=verify_replay_artifacts,
    )
    board_stage_pagination = verify_board_stage_pagination(root, routes, entries, verify_artifacts=verify_replay_artifacts)
    kg_worker_recovery = verify_kg_worker_recovery(root, entries, verify_artifacts=verify_replay_artifacts)
    traceability_policy = verify_traceability_policy_restart(root, gates, verify_artifacts=verify_replay_artifacts)
    critical_context_policy = verify_critical_context_policy_restart(root, gates, verify_artifacts=verify_replay_artifacts)
    code_evidence_skip = verify_code_evidence_skip_restart(root, gates, verify_artifacts=verify_replay_artifacts)
    code_evidence_remediation = verify_code_evidence_remediation(root, entries, verify_artifacts=verify_replay_artifacts)
    design_system_keyboard = verify_design_system_keyboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    spec_validation_keyboard = verify_spec_validation_keyboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    spec_cancellation_keyboard = verify_spec_cancellation_keyboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    a16_gate_policy_coverage = verify_a16_gate_coverage(
        root, gates, entries, verify_artifacts=verify_replay_artifacts,
    )
    added_rest_replay = verify_lite_added_rest_replay(root, entries, matrix, verify_artifacts=verify_replay_artifacts)
    entity_export_browser = verify_entity_export_browser(root, ui, entries, verify_artifacts=verify_replay_artifacts)
    bug_learning_board_policy = verify_bug_learning_board_policy(
        root, gates, entries, verify_artifacts=verify_replay_artifacts,
    )
    design_system_gate_restart = verify_design_system_gate_restart(
        root, gates, entries, verify_artifacts=verify_replay_artifacts,
    )
    board_settings_help_keyboard = verify_board_settings_help_keyboard(
        root, matrix, entries, verify_artifacts=verify_replay_artifacts,
    )
    receipt_revocation_keyboard = verify_receipt_revocation_keyboard(
        root, matrix, entries, verify_artifacts=verify_replay_artifacts,
    )
    pydantic_domain = verify_pydantic_replay(root, snapshots["domain"], matrix, entries, verify_artifacts=verify_replay_artifacts)
    dataclass_domain = verify_dataclass_replay(root, snapshots, matrix, entries, verify_artifacts=verify_replay_artifacts)
    typing_domain = verify_typing_replay(root, snapshots["domain"], matrix, entries, verify_artifacts=verify_replay_artifacts)
    packaged_diagrams = verify_packaged_diagram_resources(
        root, snapshots["resource_candidates"], entries, verify_artifacts=verify_replay_artifacts,
    )
    wheel_preservation = verify_wheel_preservation_report(root, verify_artifacts=verify_replay_artifacts)
    current_release_delta = verify_current_release_delta(root, matrix, verify_artifacts=verify_replay_artifacts)
    release_config = verify_release_config(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    release_qualification = verify_installed_release_qualification(root, matrix, verify_artifacts=verify_replay_artifacts)
    lineage_release = verify_lineage_release(root, matrix, verify_artifacts=verify_replay_artifacts)
    installed_preservation = verify_current_installed_preservation(
        root, matrix, indexed_csv(root, INVENTORY / "acceptance-cases.csv")["A92"], verify_artifacts=verify_replay_artifacts,
    )
    restored_graph_activation = verify_restored_graph_activation(root, verify_artifacts=verify_replay_artifacts)
    lineage_board_runtime = verify_lineage_board_runtime(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    frontend_rest_consumers = verify_frontend_rest_consumers(
        root, matrix, entries, routes, ui, verify_artifacts=verify_replay_artifacts,
    )
    agent_guidance = verify_installed_agent_guidance(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    guide_clipboard = verify_submission_guide_clipboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    lineage_keyboard = verify_lineage_keyboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    lineage_node_keyboard = verify_lineage_node_keyboard(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    architecture_boundaries = verify_architecture_boundaries(root, matrix, entries, verify_artifacts=verify_replay_artifacts)
    card_impact_selection = verify_card_impact_selection(root, matrix, entries, verify_artifacts=verify_replay_artifacts)

    with (root / "CHANGE_MATRIX.csv").open("rb") as stream:
        matrix_sha256 = file_digest(stream, "sha256").hexdigest()
    a02_inventory = build_a02_inventory_qualification(
        renderer_catalog, ui_catalog["entries"],
        document("r5-board-stage-keyboard-verification.json"), document("r5-unlinked-jsx-renderers.json"), {
            "matrix_identities": len(matrix),
            "mcp_tools": len(tools),
            "rest_inventory_rows": len(routes),
            "rest_application_registrations": rest_handlers["counts"]["registrations"],
            "ui_declarations": len(ui),
            "jsx_renderers": len(renderer_catalog["declarations"]),
            "domain_declarations": len(snapshots["domain"]),
            "relational_navigations": relational_navigation["relationships"],
            "tagged_status_transitions": sdlc_census["transition_counts"]["retained"],
            "gate_contracts": sum(identity.startswith("gate_contract:") for identity in gates),
            "board_settings_fields": sum(identity.startswith("board_setting:") for identity in gates),
            "gate_candidates": gate_sources["final_candidate_review"]["total"],
        },
    )
    require_fields("A02 inventory qualification", document("r5-a02-inventory-qualification.json"), a02_inventory)
    require_fields("A02 acceptance", indexed_csv(root, INVENTORY / "acceptance-cases.csv")["A02"], {"status": "PASS"})

    return {
        "matrix_sha256": matrix_sha256,
        "baseline_git_files": dict(file_counts),
        "source_inventory_counts": counts,
        "tagged_source_replay": tagged_source_replay,
        "derived_inventories": {
            "rest_application_registrations": len(app_routes),
            "rest_framework_registrations": sorted(framework_routes),
            "rest_contract_only_operations": sorted(current_contract_only_operations(entries)),
            "rest_framework_http_replays": framework_http_replay,
            "rest_analytics_http_replay": analytics_http_replay,
            "analytics_file_review": analytics_file_review,
            "storage_migration_chain": storage_migration_chain,
            "sqlite_schema_objects": sqlite_schema_objects,
            "sqlite_constraints": sqlite_constraints,
            "grafx_schema_objects": grafx_schema_objects,
            "rest_stage_knowledge_qa_replay": stage_rest_replay,
            "rest_stage_qa_mutation_history": stage_qa_mutation,
            "rest_story_intake": story_intake,
            "rest_installed_regressions_and_presets": rest_regressions,
            "spec_preset_manifest": spec_preset_manifest,
            "card_spec_native_rest_replay": planning_rest_replay,
            "agent_board_admin_rest_replay": agent_admin_rest,
            "cold_board_delete_fix": cold_board_delete_fix,
            "catalog_gate_rest_replay": catalog_gate_replay,
            "lineage_discovery_exploration_rest_replay": exploration_rest_replay,
            "stage_validation_rest_replay": stage_validation_rest_replay,
            "planning_authoring_rest_replay": planning_authoring_rest_replay,
            "code_traceability_rest_replay": code_traceability_rest_replay,
            "receipt_content_paired_restart": receipt_content_restart,
            "target_execution_credential_replay": target_execution_credential_replay,
            "target_receipt_rest": target_receipt_rest,
            "cognitive_rest_replay": cognitive_rest_replay,
            "cognitive_inventory_replay": cognitive_inventory_replay,
            "semantic_exceptions_rest_replay": semantic_exceptions_rest_replay,
            "human_delivery_rebase_rest_replay": human_delivery_rebase_rest_replay,
            "rest_board_stage_pagination": board_stage_pagination,
            "kg_worker_recovery": kg_worker_recovery,
            "kg_health_parity": kg_health_parity,
            "traceability_policy_restart": traceability_policy,
            "critical_context_policy_restart": critical_context_policy,
            "code_evidence_skip_restart": code_evidence_skip,
            "code_evidence_remediation": code_evidence_remediation,
            "design_system_keyboard": design_system_keyboard,
            "spec_validation_keyboard": spec_validation_keyboard,
            "spec_cancellation_keyboard": spec_cancellation_keyboard,
            "bug_learning_board_policy": bug_learning_board_policy,
            "a16_gate_policy_coverage": a16_gate_policy_coverage,
            "added_rest_replay": added_rest_replay,
            "entity_export_browser": entity_export_browser,
            "design_system_gate_restart": design_system_gate_restart,
            "board_settings_help_keyboard": board_settings_help_keyboard,
            "receipt_revocation_keyboard": receipt_revocation_keyboard,
            **rest_contracts,
            "installed_rest_wire_contracts": installed_wire_contracts,
            "requirement_lint_rest_admission": lint_rest_admission,
            "spec_validation_cycle_review": spec_cycle_review,
            "rest_handler_bindings": rest_handlers["counts"],
            "mcp_tools": len(tools), "mcp_resources": len(recorded_resources),
            "ui_declarations": len(ui), "gate_contract_and_setting_rows": len(gates),
            "ui_navigation": ui_navigation,
            "frontend_inventory_replay": frontend_inventory_replay,
            "gate_source_references": gate_sources,
            "normalized_gate_contracts": len(native_rows),
            "gate_board_defaults": gate_board_defaults,
            "spec_planning_gate_components": planning_gate_count,
            "code_traceability_scope_replay": traceability_scope_replay,
            "sdlc_transition_gate_contracts": transition_gate_count,
            "operational_gate_contracts": len(operational_rows),
            "operational_gate_declarations": len(operational_sources),
            "sdlc_transition_counts": sdlc_census["transition_counts"],
            "sdlc_rest_transition_bindings": rest_transition_replay,
            **ui_captures,
            "tagged_ui_overlays": ui_overlays,
            "tagged_overlay_viewports": overlay_viewports,
            "story_topic_menu": story_topic_menu,
            "tagged_ui_renderers": ui_renderers,
            "unlinked_ui_renderers": ui_unlinked_renderers,
            "a02_inventory_contexts": a02_inventory["capture_counts"],
            "board_stage_keyboard": board_stage_keyboard,
            "tagged_ui_rest_entrypoints": ui_rest_entrypoints,
            "navigation_capture_pairs": sum(len(row["pairs"]) for row in ui_navigation_captures["navigation_captures"]),
            "architecture_boundaries": architecture_boundaries,
            "card_impact_selection": card_impact_selection,
            "rendered_baseline": rendered_baseline,
            **ui_screenshots,
            "stage_creation_visual_pair": stage_creation_visual_pair,
            "story_form_accessibility": story_form_accessibility,
            "current_generated_frontend": generated_frontend,
            "product_file_authority": product_files,
            "core_test_source_path_review": core_test_paths,
            "core_test_distribution_deltas": core_test_deltas,
            "distribution_boundary_deltas": distribution_boundary_deltas,
            "community_distribution_tests": community_distribution_tests,
            "retained_package_deltas": retained_package_deltas,
            "guideline_metric_file_deltas": guideline_metric_file_deltas,
            "workflow_file_deltas": workflow_file_deltas,
            "a04_file_review_index": file_review_index,
            "replaced_test_selectors": replaced_test_selectors,
            "core_uow_test_fixtures": uow_test_fixtures,
            "task_threshold_labels": task_threshold_labels,
            "excalidraw_import_keyboard": excalidraw_import,
            **relational_domain,
            "relational_navigation": relational_navigation,
            "domain_enums": domain_enums,
            "domain_pydantic": pydantic_domain,
            "domain_dataclasses": dataclass_domain,
            "domain_typing_contracts": typing_domain,
            "addendum_rows": len(addendum), "lite_additions": len(additions),
        },
        "matrix_rows": len(matrix),
        "change_matrix_replay": {
            "classifications_verified": len(replayed),
            "rest_inventory_classifications_verified": len(routes),
            "ui_inventory_classifications_verified": len(ui),
            "domain_inventory_classifications_verified": len(snapshots["domain"]),
        },
        "matrix_dispositions": dict(dispositions),
        "rows_with_evidence_links": dict(entries_with_evidence),
        "pinned_source_results": source_results,
        "pinned_declaration_results": declaration_results,
        "current_declaration_reviews": declaration_reviews,
        "pinned_ui_declaration_sources": ui_declaration_sources,
        "reviewed_ui_declaration_absences": ui_absence_reviews,
        "packaged_diagram_resources": packaged_diagrams,
        "installed_wheel_preservation": wheel_preservation,
        "current_release_delta": current_release_delta,
        "release_config": release_config,
        "installed_release_qualification": release_qualification,
        "lineage_wheel_release": lineage_release,
        "current_installed_preservation": installed_preservation,
        "restored_graph_activation": restored_graph_activation,
        "lineage_board_runtime": lineage_board_runtime,
        "frontend_rest_consumers": frontend_rest_consumers,
        "installed_agent_guidance": agent_guidance,
        "submission_guide_clipboard": guide_clipboard,
        "lineage_keyboard": lineage_keyboard,
        "lineage_node_keyboard": lineage_node_keyboard,
        "distinct_evidence_paths": len(evidence_paths),
        "addendum_evidence": {"linked_rows": len(addendum), "distinct_reports": len(addendum_reports)},
        "board_settings_persistence_evidence": len(runtime_paths),
        **({"retained_pytest_observations": retained_pytest} if retained_pytest else {}),
        **({"retained_pytest_rechecks": retained_rechecks} if retained_rechecks else {}),
        "current_pytest_source_evidence": current_test_sources,
        "historical_failure_replay_source_evidence": historical_failure_replay,
        "current_changed_test_replay": changed_test_replay,
        **({"verified_installed_writer_pair": writer_pair} if writer_pair else {}),
        "pinned_acceptance_methods": pinned_acceptance,
        "scope": "Inventory identities, counts, crosswalk, replayed classifications and evidence links. Functional coverage requires separate evidence.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify-replay-artifacts", action="store_true",
                        help="Recheck the historical failure replay's cited logs and JUnit artifacts.")
    args = parser.parse_args()
    report = verify(ROOT, verify_replay_artifacts=args.verify_replay_artifacts)
    if args.output:
        write_json(args.output, report)
    print(f"Verified {report['matrix_rows']} matrix and inventory identities")


if __name__ == "__main__":
    main()
