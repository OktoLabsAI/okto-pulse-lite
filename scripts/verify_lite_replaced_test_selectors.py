"""Reconcile renamed or replaced pinned Pytest selectors with current tests."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, tree_files
from verify_lite_core_test_deltas import SUITE as CORE_DISTRIBUTION_JUNIT, junit_outcomes, test_declarations
from verify_lite_file_delta import destination, read_blobs, verify as audit_pinned_files
from verify_lite_standard_followups import require


REPORT = "inventory/r5-replaced-test-selectors.json"
PRIOR = "inventory/r5-retained-test-replacements.json"
CORE_DISTRIBUTION = "inventory/r5-core-distribution-test-deltas.json"
CORE_WHEEL_CASE = (
    "upstream/core/tests/test_f14_distribution_dependency_ownership.py"
    "::test_packaged_core_imports_in_clean_environment_without_edition_runtimes"
)
EVIDENCE = "inventory/evidence/replaced-test-selectors"
ADDITIONAL = {
    "test_mcp_add_architecture_rejects_non_excalidraw_diagram_format":
        "test_mcp_add_architecture_rejects_unsupported_authoring_format",
    "test_mcp_validate_architecture_payload_rejects_non_excalidraw_diagram_format":
        "test_mcp_validate_architecture_payload_rejects_unsupported_authoring_format",
    "test_create_rejects_non_excalidraw_diagram_format": "test_create_rejects_unsupported_architecture_authoring_format",
    "test_rest_rejects_non_excalidraw_diagram_format": "test_rest_rejects_unsupported_architecture_authoring_format",
    "test_scope_executor_cannot_review_with_enforced_separation": "test_scope_executor_can_review_with_an_attribution_warning",
    "test_native_admissibility_preserves_confidence_and_blocking_separation":
        "test_native_admissibility_requires_confidence_regardless_of_assessor",
    "test_answer_self_answer_403_with_reason": "test_answer_self_answer_200_retains_attribution",
    "test_spec_validation_gate_absent_when_not_approved": "test_spec_validation_gate_applies_in_review_and_approved",
    "test_ac8_qa_service_flag_off_same_principal_accepted": "test_card_qa_preserves_legacy_setting_and_records_same_actor",
    "test_ac8_spec_qa_service_flag_off_same_principal_accepted": "test_spec_qa_accepts_same_actor_with_stored_allow_flag",
    "test_ac9_qa_service_flag_on_same_principal_rejected": "test_card_qa_accepts_same_actor_with_legacy_false_flag",
    "test_ac9_spec_qa_service_flag_on_same_principal_rejected": "test_spec_qa_accepts_same_actor_with_legacy_false_flag",
    "test_ac9_ideation_qa_service_flag_on_same_principal_rejected": "test_ideation_qa_accepts_same_actor_with_legacy_false_flag",
    "test_ac9_refinement_qa_service_flag_on_same_principal_rejected":
        "test_refinement_qa_accepts_same_actor_with_legacy_false_flag",
    "test_ac11_all_active_handlers_reject_same_principal": "test_all_active_qa_services_record_same_actor_on_one_board",
    "test_fr8_error_message_contains_remediation": "test_spec_qa_accepts_same_actor_with_legacy_false_flag",
    "test_rest_card_qa_answer_returns_typed_self_answering_denial": (
        "test_rest_card_qa_answer_records_same_actor_and_audit",
        "test_rest_card_qa_hides_questions_on_an_inaccessible_board",
    ),
    "test_mcp_card_qa_answer_returns_typed_self_answering_denial": "test_mcp_card_qa_answer_records_same_actor_and_audit",
    "test_registry_preserves_thirteen_live_gate_edges_after_sprint_retirement":
        "test_registry_keeps_semantic_gates_on_live_lite_edges",
    "test_metric_import_requires_author_capability_before_adapter_access": "test_metric_import_is_refused_before_adapter_access",
    "test_execution_readiness_uses_only_effective_test_cards": "test_execution_readiness_uses_only_active_linked_cards",
    "test_only_validated_to_in_progress_starts_spec_execution": "test_validated_and_done_specs_can_enter_execution",
    "test_enforce_allows_an_independent_task_reviewer": "test_legacy_enforce_does_not_warn_for_an_independent_reviewer",
    "test_enforce_fails_closed_before_validation_or_status_mutation":
        "test_legacy_enforce_admits_validation_and_preserves_attribution",
    "test_mcp_enforce_response_projects_action_required_and_remediation":
        "test_native_mcp_projects_advisory_conflicts_on_admitted_validation",
    "test_new_boards_and_default_template_versions_keep_enforce_default":
        "test_new_boards_and_default_template_versions_use_advisory_default",
    "test_native_executor_alone_cannot_review_and_invalid_history_never_writes":
        "test_native_executor_review_refuses_invalid_history_and_preserves_attribution",
    "test_native_admission_refuses_invalid_assessment_before_evidence":
        "test_native_admission_checks_confidence_and_preserves_assessor",
    "test_review_rechecks_human_policy_changed_after_board_read":
        "test_review_rechecks_board_policy_changed_after_initial_read",
}


def read_json(root, path):
    return json.loads((root / path).read_bytes())


def build_replacement_scope(root, candidate, declarations, matrix):
    deltas = []
    audit_pinned_files(candidate, file_deltas=deltas)
    changed = {row["id"]: row for row in deltas}
    pinned_tests = defaultdict(list)
    for identity, row in declarations.items():
        file = f'files:{row["repository"]}:{row["path"]}'
        if file in changed and row["runner"] == "pytest":
            pinned_tests[file].append((identity, row))
    candidate_files = tree_files(candidate)
    sources = read_blobs({
        changed[file][key] for file in pinned_tests for key in ("candidate_blob", "baseline_blob")
        if changed[file][key]
    })
    prior = read_json(root, PRIOR)["reclassified_from_keep_to_modify"]
    used_prior, used_additional = set(), set()
    rows = {}
    retained_selectors = 0
    for file, selectors in pinned_tests.items():
        row = changed[file]
        old = test_declarations(sources[row["baseline_blob"]])
        new = test_declarations(sources[row["candidate_blob"]]) if row["candidate_blob"] else {}
        path = row["candidate_path"]
        for identity, declaration in selectors:
            symbol = declaration["symbol"]
            require(symbol in old, f"Pinned test selector missing from Git source: {identity}")
            if symbol in new:
                retained_selectors += 1
                continue
            authority = matrix[identity]
            require(authority["disposition"] == "MODIFY" and authority["authority"].strip(),
                    f"Original test selector changed without matrix authority: {identity}")
            if identity in prior:
                used_prior.add(identity)
                targets = [record["source"] for record in prior[identity]["replacement_tests"]]
            else:
                require(symbol in ADDITIONAL and symbol not in used_additional,
                        f"Missing unique replacement mapping: {identity}")
                used_additional.add(symbol)
                names = ADDITIONAL[symbol]
                targets = [f"{path}::{name}" for name in ((names,) if isinstance(names, str) else names)]
            require(targets and len(set(targets)) == len(targets), f"Missing or duplicate replacements: {identity}")
            rows[identity] = {
                "authority": authority["authority"],
                "rationale": authority["justification"],
                "baseline_blob": row["baseline_blob"],
                "replacements": targets,
            }

    require(used_prior == prior.keys() and used_additional == ADDITIONAL.keys(),
            "The replacement catalog includes a selector still present in the current source")
    targets = {target for row in rows.values() for target in row["replacements"]}
    paths = {target.partition("::")[0] for target in targets}
    target_blobs = {path: candidate_files[path][1] for path in sorted(paths)}
    target_sources = read_blobs(set(target_blobs.values()))
    definitions = {path: test_declarations(target_sources[blob]) for path, blob in target_blobs.items()}
    for target in targets:
        path, _, symbol = target.partition("::")
        require(path.startswith(("upstream/core/tests/", "tests/"))
                and symbol.replace("::", ".") in definitions[path], f"Missing replacement source: {target}")
    return {
        "changed_test_files": len(pinned_tests),
        "retained_selector_names": retained_selectors,
        "previously_mapped_selectors": len(used_prior),
        "newly_mapped_selectors": len(used_additional),
        "replacements": dict(sorted(rows.items())),
        "target_blobs": target_blobs,
    }


def node_id(path, context, name):
    return "::".join(part for part in (path, *context.split("."), name) if part)


def verify_replacement_runs(root, scope, runs):
    targets = {target for row in scope["replacements"].values() for target in row["replacements"]}
    retained = read_json(root, CORE_DISTRIBUTION)
    distribution_junit = retained["execution"]["junit"]
    require(distribution_junit["path"] == CORE_DISTRIBUTION_JUNIT, "The isolated Core wheel run has changed")
    distribution_files = retained["review"]["remaining_file_reviews"]
    distribution_modules = {
        path.removesuffix(".py").replace("/", "."): path for path, row in distribution_files.items()
        if row["candidate_test_declarations"]
    }
    prior = {node_id(*key): status for key, status in junit_outcomes(root, distribution_junit, distribution_modules).items()}
    core_wheel_path = CORE_WHEEL_CASE.partition("::")[0]
    require(prior.get(CORE_WHEEL_CASE) == "passed"
            and distribution_files[core_wheel_path]["candidate_blob"] == scope["target_blobs"][core_wheel_path],
            "The retained isolated Core wheel test does not match the current replacement")

    require(runs.keys() == {"core", "community"}, "Both editions of the replacement source suite are required")
    current_variants = 0
    for edition, run in runs.items():
        prefix = "upstream/core/tests/" if edition == "core" else "tests/"
        selected = {target for target in targets - {CORE_WHEEL_CASE} if target.startswith(prefix)}
        paths = {target.partition("::")[0] for target in selected}
        modules = {path.removesuffix(".py").replace("/", "."): path for path in paths}
        junit = run["junit"]
        selection = run["selection"]
        require(junit["path"] == f"{EVIDENCE}/{edition}-junit.xml"
                and selection["path"] == f"{EVIDENCE}/{edition}-selection.txt", "Unexpected replacement test evidence path")
        results = {node_id(*key): status for key, status in junit_outcomes(root, junit, modules).items()}
        text = (root / selection["path"]).read_text(encoding="utf-8")
        cases = text.splitlines()
        require(sha256(text.encode()).hexdigest() == selection["sha256_lf"]
                and len(cases) == len(results) and set(cases) == results.keys(),
                f"The {edition} replacement results do not match the collected variants")
        require({case.split("[", 1)[0] for case in cases} == selected and Counter(results.values()) == {"passed": run["passed"]},
                f"Incomplete passing {edition} replacement test execution")
        current_variants += len(results)
    return {"replacement_tests": len(targets), "current_passing_variants": current_variants, "retained_wheel_variants": 1}


def verify_replaced_test_selectors(root: Path, declarations, matrix):
    report = read_json(root, REPORT)
    release = report["product_source"]
    retained = read_json(root, CORE_DISTRIBUTION)
    require(release == retained["product_source"] and report["baseline_commits"] == {
        edition: pin[1] for edition, pin in BASELINES.items()
    }, "The replacement selector audit refers to a different release")
    candidate = report.get("test_source", release)
    scope = build_replacement_scope(root, candidate, declarations, matrix)
    require(scope == report["scope"], "Pinned Pytest selector changes differ from the replacement report")
    if candidate != release:
        require(scope == build_replacement_scope(root, release, declarations, matrix),
                "The current selector audit differs from the tested replacements")
    checkout, tested = tree_files("HEAD"), tree_files(candidate)
    paths = set(scope["target_blobs"]) | {
        destination(row["repository"], row["path"]) for row in declarations.values() if row["runner"] == "pytest"
    }
    require(all(checkout.get(path) == tested.get(path) for path in paths),
            "Audited selector sources differ from the current checkout")
    return {
        "changed_pytest_files": scope["changed_test_files"],
        "retained_selector_names": scope["retained_selector_names"],
        "replaced_selectors": len(scope["replacements"]),
        **verify_replacement_runs(root, scope, report["runs"]),
    }
