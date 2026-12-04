"""Reconcile every test delta in the Core M01/R07 review scope."""

import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from lite_relocate_sources import transform
from verify_lite_core_test_paths import CATALOG_CASE, REPORT as PATHS, ast_structure, core_test_delta_rows
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-core-distribution-test-deltas.json"
UOW = "inventory/r5-core-uow-test-fixture-review.json"
REFERENCE = "inventory/r5-f16-readme-wheel-verification.json"
SUITE = "inventory/evidence/core-distribution-test-deltas/junit.xml"
SELECTION = "inventory/evidence/core-distribution-test-deltas/selection.txt"
TOKEN_RECHECK = "inventory/evidence/core-distribution-test-deltas/tokenizer-junit.xml"
STANDALONE_CORE = "inventory/evidence/current-rest-gaps/baseline-installed.json"
F14 = "test_f14_distribution_dependency_ownership.py"
F14_RENAME = (
    "test_core_wheel_imports_in_clean_environment_without_edition_runtimes",
    "test_packaged_core_imports_in_clean_environment_without_edition_runtimes",
)
REVIEWS = {
    "repository_checkout_testing.py": "Resolve Community and Core package paths from the repository layout.",
    "test_af03_llm_provider_bridge_cache.py": "Resolve bridge source paths from module names and require nonempty audited coverage.",
    "test_af04_core_test_suite_import_gate.py": "Verify checked-out packages take precedence and the boundary import does not load Community.",
    "test_af16_rebuild_audit_generation.py": "Read the same Core service and Community transport sources at their relocated paths.",
    "test_af21_public_facades.py": "Scan the same public facades under the relocated Core package.",
    "test_af22_actor_query_scope.py": "Run the query-scope gate at the relocated Core package root.",
    "test_af33_capstone_conformance.py": "Run capstone conformance over both resolved packages.",
    "test_af35_s1_service_facades.py": "Resolve the service and repository paths while preserving their historical allowlist keys.",
    "test_af41_mcp_runner_ownership.py": "Read tagged manifests and inspect the standalone Core wheel alongside Lite source ownership checks.",
    "test_agent_instructions_auto_copy.py": "Resolve the same instruction and resource files under the relocated Core package.",
    "test_architecture_negative_wiring.py": "Scan the relocated Core package and report paths relative to it.",
    "test_boundary_audit_12.py": "Audit both layouts, reject incomplete scans and exercise the single-wheel manifest and Python import boundary.",
    "test_commit_coordinator.py": "Read the relocated instruction assets and the owning manifest for the pinned version.",
    "test_conformance_suite_15.py": "Reject empty scans and missing selectors and detect unregistered singletons in the Lite layout.",
    "test_consolidation_enqueuer_race.py": "Scan the same consolidation handler in the relocated checkout.",
    "test_degraded_kg_fallback.py": "Resolve the workflow files and verify the authorized Ideation version update alongside the unchanged KG version.",
    "test_delivery_protocol_guidance.py": "Resolve the same tool documents for closed-report and handoff checks.",
    "test_doc_multivalue_drift_guard.py": "Resolve the same resource and Python files for cross-document contracts.",
    "test_f09_graph_neutral_ports.py": "Scan the relocated public graph ports and report source-relative paths.",
    F14: "Audit the unified distribution and both source owners and retain coverage of malformed historical Core wheels.",
    "test_lifespan_replay_boundary_03b.py": "Exercise the relocated Core scan and the three tagged and Lite worker entrypoints.",
    "test_r02_imp2_storage_bypass_gate_and_ledger.py": "Run the storage allowlist check with both source layouts and assert the reported path.",
    "test_r05e_dependency_conformance.py": "Check the Lite dependency manifests, wheel metadata and retained architecture documents.",
}


def test_declarations(source):
    declarations = {}

    def visit(body, scope):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, f"{scope}{node.name}.")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                name = scope + node.name
                require(name not in declarations, f"Duplicate test declaration: {name}")
                declarations[name] = sha256(repr(ast_structure(node)).encode()).hexdigest()

    visit(ast.parse(source).body, "")
    return declarations


def build(root, candidate):
    rows = {row["id"]: row for row in core_test_delta_rows(candidate)}
    path_report = json.loads((root / PATHS).read_bytes())
    uow_report = json.loads((root / UOW).read_bytes())
    require(path_report["product_source"] == uow_report["product_source"] == candidate,
            "The Core test reviews refer to different release sources")
    prior = {identity: PATHS for identity in path_report["source_review"]["cases"]}
    prior[f"files:core:{CATALOG_CASE}"] = PATHS
    prior.update({fixture["matrix_id"]: UOW for fixture in uow_report["fixtures"].values()})
    require(prior.keys() <= rows.keys(), "Reviewed Core test paths are outside the current delta scope")
    remaining = [row for identity, row in rows.items() if identity not in prior]
    require({Path(row["candidate_path"]).name for row in remaining} == REVIEWS.keys(),
            "The Core distribution test reviews do not cover every remaining file")
    blobs = read_blobs({row[key] for row in remaining for key in ("baseline_blob", "candidate_blob")})
    changes = {}
    for row in remaining:
        path = row["candidate_path"]
        name = Path(path).name
        require(row["baseline_mode"] == row["candidate_mode"], f"Core test file mode changed: {path}")
        before = test_declarations(transform(blobs[row["baseline_blob"]]))
        after = test_declarations(blobs[row["candidate_blob"]])
        removed = before.keys() - after.keys()
        require(removed == ({F14_RENAME[0]} if name == F14 else set()),
                f"A retained Core test was removed: {path}")
        if name == F14:
            require(F14_RENAME[1] in after.keys() - before.keys(), "The installed Core test counterpart is missing")
        changes[path] = {
            "matrix_id": row["id"],
            "baseline_blob": row["baseline_blob"],
            "candidate_blob": row["candidate_blob"],
            "review": REVIEWS[name],
            "retained_test_declarations": len(before.keys() & after.keys()),
            "changed_test_declarations": {
                selector: {"tagged": before[selector], "lite": after[selector]}
                for selector in sorted(before.keys() & after.keys()) if before[selector] != after[selector]
            },
            "added_test_declarations": sorted(after.keys() - before.keys() - {F14_RENAME[1]}),
            "renamed_test_declarations": {F14_RENAME[0]: F14_RENAME[1]} if name == F14 else {},
            "candidate_test_declarations": sorted(after),
        }
    return {"previous_reviews": prior, "remaining_file_reviews": changes}


def junit_outcomes(root, artifact, modules):
    outcomes = {}
    for case in ElementTree.parse(verify_file(root, artifact)).findall(".//testcase"):
        classname, name = case.attrib["classname"], case.attrib["name"]
        matching = [module for module in modules if classname == module or classname.startswith(module + ".")]
        require(len(matching) == 1, f"Unexpected Core distribution test module: {classname}")
        module, = matching
        key = (modules[module], classname.removeprefix(module).lstrip("."), name)
        require(key not in outcomes, f"Duplicate Core distribution test case: {key}")
        outcomes[key] = next((child.tag for child in case if child.tag in {"failure", "error", "skipped"}), "passed")
    return outcomes


def verify_execution(root, changes, proof):
    modules = {
        path.removesuffix(".py").replace("/", "."): path
        for path, row in changes.items() if row["candidate_test_declarations"]
    }
    observed = junit_outcomes(root, proof["junit"], modules)
    require(dict(Counter(observed.values())) == proof["initial_outcomes"],
            "Core distribution initial test counts differ")
    rechecked = junit_outcomes(root, proof["tokenizer_recheck"], modules)
    pending = {case for case, status in observed.items() if status == "skipped"}
    require(rechecked.keys() == pending and set(rechecked.values()) == {"passed"},
            "The Core resource token check does not resolve the initial skip")
    observed.update(rechecked)
    require(dict(Counter(observed.values())) == {"passed": proof["passed"]},
            "The Core distribution replay does not contain a passing result for each selected case")
    observed_ids = {"::".join(part for part in (path, *context.split("."), name) if part)
                    for path, context, name in observed}
    selection_text = (root / SELECTION).read_text(encoding="utf-8")
    require(sha256(selection_text.encode()).hexdigest() == proof["selection"]["sha256_lf"],
            "The retained Core distribution selection changed")
    selection = selection_text.splitlines()
    require(len(selection) == len(observed_ids) and set(selection) == observed_ids,
            "The passed Core distribution cases differ from the collected variants")
    declarations = defaultdict(set)
    for path, context, name in observed:
        declarations[path].add(".".join(part for part in (context, name.split("[", 1)[0]) if part))
    require(declarations.keys() == set(modules.values()), "Missing Core distribution test files")
    for path, selectors in declarations.items():
        require(selectors == set(changes[path]["candidate_test_declarations"]),
                f"The passing Core distribution cases differ from their selectors: {path}")
    return len(declarations), len(observed)


def verify_core_test_deltas(root, matrix):
    proof = json.loads((root / REPORT).read_bytes())
    release = json.loads((root / REFERENCE).read_bytes())
    candidate = proof["product_source"]
    require(proof["tagged_core"] == BASELINES["core"][1] and candidate == release["product_source_commit"],
            "Core distribution test deltas refer to another baseline or product release")
    review = build(root, candidate)
    require(proof["review"] == review, "The Core distribution test source review differs")
    baseline = json.loads((root / STANDALONE_CORE).read_bytes())
    core_wheel, = (package for package in baseline["packages"] if package["wheel"].startswith("okto_pulse_core-"))
    require(proof["execution"]["edition"] == "Lite checkout"
            and proof["execution"]["junit"]["path"] == SUITE and proof["execution"]["selection"]["path"] == SELECTION
            and proof["execution"]["tokenizer_recheck"]["path"] == TOKEN_RECHECK
            and proof["execution"]["standalone_core_wheel"] == core_wheel,
            "The Core distribution replay does not cite the pinned standalone wheel and retained JUnit log")
    for path, row in review["remaining_file_reviews"].items():
        entry = matrix[row["matrix_id"]]
        require(entry["disposition"] == "MODIFY" and entry["authority"] == "M01/R07"
                and git("rev-parse", f"HEAD:{path}").decode().strip() == row["candidate_blob"],
                f"Core distribution test changed or has no matrix authority: {path}")
    files, passed = verify_execution(root, review["remaining_file_reviews"], proof["execution"])
    return {
        "previously_verified_files": len(review["previous_reviews"]),
        "newly_reviewed_files": len(review["remaining_file_reviews"]),
        "replayed_files": files,
        "passing_cases": passed,
    }
