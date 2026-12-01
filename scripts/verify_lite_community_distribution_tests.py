"""Qualify the remaining Community M01/R07 test deltas."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import tomllib
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git, tree_files
from lite_relocate_sources import transform
from verify_lite_core_test_deltas import REPORT as CORE_TESTS, junit_outcomes, test_declarations
from verify_lite_distribution_boundaries import REPORT as SOURCES, distribution_wheels
from verify_lite_file_delta import read_blobs, verify as audit_pinned_files
from verify_lite_replaced_test_selectors import REPORT as REPLACEMENTS, node_id
from verify_lite_standard_followups import require


REPORT = "inventory/r5-community-distribution-test-deltas.json"
EVIDENCE = "inventory/evidence/community-distribution-test-deltas"
RELEASE = "inventory/r5-current-installed-wheel-smoke.json"
RECHECKS = "inventory/r5-retained-pytest-rechecks.csv"
DOC_PATH = "docs/ARCHITECTURE.md"
DOC_TESTS = "tests/test_af25_docs_truthfulness.py"
DOC_CASE = DOC_TESTS + "::test_af42_boundary_oracle_matches_executable_report"
READINESS_RECHECKS = {
    "tests/test_readiness_diagnostic_scenarios.py::CommunityReadinessDiagnosticScenarios::test_sc25_instrumentation_samples_and_parity",
    "tests/test_readiness_diagnostic_scenarios.py::CommunityReadinessDiagnosticScenarios::test_sc27_safe_diagnostics",
}
F14 = "tests/test_f14_distribution_packaging.py::test_lite_wheel_builds_the_local_app_from_declared_metadata"
RELEASE_CASE = "tests/test_release_artifact_gate.py::test_fresh_wheels_install_and_serve_from_isolated_venv"
REVIEWS = {
    "test_a1_cold_start_registry_injection.py": "Check the native registration call inside the relocated runtime composition scope.",
    "test_af21_core_import_boundary.py": "Audit relocated imports and provenance, and verify that malformed frontend files stay outside the Python scan.",
    "test_af25_docs_truthfulness.py": "Check the relocated Docker entrypoint and compare the documented import inventory with the native auditor.",
    "test_af33_capstone_community_readiness.py": "Read the pinned Core architecture document and resolve the migrated adapter inventory.",
    "test_af41_runtime_dependency_ownership.py": "Check MCP dependencies against the actual Lite manifest and lock package name.",
    "test_cli_removed_maintenance.py": "Exercise the installed pulse-lite launcher and verify retired commands cannot touch stored data.",
    "test_cli_version.py": "Check the single installed distribution version reported by pulse-lite.",
    "test_distribution_compatibility.py": "Check the unified wheel and refuse mismatched embedded Core or package metadata before initialization.",
    "test_f14_distribution_packaging.py": "Exercise the single-wheel manifest, lock, package boundaries and clean installed application.",
    "test_learning_materialization_writer.py": "Resolve the original Core test helper through the repository layout.",
    "test_mcp_installed_inventory_smoke.py": "Verify the native internal host against the measured tagged schemas and token budget with Lite distribution metadata.",
    "test_package_version_adapter.py": "Resolve application and MCP versions from the single Lite distribution.",
    "test_r05b_community_adapters.py": "Scan the same adapter sources relative to the relocated package entrypoint.",
    "test_r08c_worker_registry.py": "Verify the worker boundary scans both Lite app entrypoints and the Core processor.",
    "test_readiness_diagnostic_scenarios.py": "Resolve the pinned Core scenarios in the checkout and restore the test environment after execution.",
    "test_release_artifact_gate.py": "Retain split-wheel rejection probes and verify the unified wheel, public catalog and isolated runtime.",
    "test_retired_public_rebuild.py": "Keep the internal rebuild path and verify retired names against the relocated CLI and MCP composition.",
    "test_ska_permission_lineage_adapter.py": "Load the same permission guard and adapter tests from their relocated package roots.",
}


def read_json(root, name):
    return json.loads((root / name).read_bytes())


def distribution_deltas(candidate):
    records = []
    audit_pinned_files(candidate, file_deltas=records)
    return {
        row["id"]: row for row in records
        if row["authority"] == "M01/R07" and row["matching_file_review"] == "false" and row["disposition"] == "MODIFY"
    }


def source_review(root, candidate):
    deltas = distribution_deltas(candidate)
    selected = [row for row in deltas.values() if row["candidate_path"].startswith("tests/")]
    require({Path(row["candidate_path"]).name for row in selected} == REVIEWS.keys(),
            "The Community packaging test review does not cover the scoped files")
    known_replacements = read_json(root, REPLACEMENTS)["scope"]["replacements"]
    sources = read_blobs({row[field] for row in selected for field in ("baseline_blob", "candidate_blob")})
    result = {}
    seen = set()
    for row in selected:
        path = row["candidate_path"]
        require(row["baseline_mode"] == row["candidate_mode"], f"Unexpected Community test file mode: {path}")
        before = test_declarations(transform(sources[row["baseline_blob"]]))
        after = test_declarations(sources[row["candidate_blob"]])
        replacements = {}
        for name in sorted(before.keys() - after.keys()):
            identity = f"test_baseline:community:{path}#{name}"
            replacement = known_replacements[identity]
            require(replacement["authority"] == "M01/R07" and replacement["baseline_blob"] == row["baseline_blob"]
                    and all(target.partition("::")[0] == path
                            and target.partition("::")[2].replace("::", ".") in after
                            for target in replacement["replacements"]),
                    f"The Community test replacement differs from registered authority: {identity}")
            replacements[name] = replacement["replacements"]
        seen.add(row["id"])
        result[path] = {
            "matrix_id": row["id"],
            "baseline_blob": row["baseline_blob"],
            "candidate_blob": row["candidate_blob"],
            "review": REVIEWS[Path(path).name],
            "changed_declarations": sorted(name for name in before.keys() & after.keys() if before[name] != after[name]),
            "added_declarations": sorted(after.keys() - before.keys()),
            "replaced_declarations": replacements,
            "current_test_declarations": sorted(after),
        }
    core = read_json(root, CORE_TESTS)["review"]
    core_files = set(core["previous_reviews"]) | {row["matrix_id"] for row in core["remaining_file_reviews"].values()}
    production = {row["matrix_id"] for row in read_json(root, SOURCES)["source_files"].values()}
    require(seen | core_files | production == deltas.keys() and len(deltas) == len(seen) + len(core_files) + len(production),
            "The Core, Community and production packaging reviews do not partition the file deltas")
    return {"community_tests": result, "core_test_files": len(core_files), "production_files": len(production)}


def verify_architecture_inventory(candidate, fix):
    original = git("show", f"{candidate}:{DOC_PATH}").decode()
    updated = git("show", f"{fix}:{DOC_PATH}").decode()
    expected = original.replace("inventory | `1615` |", "inventory | `1625` |").replace(
        "public_contract=1615", "public_contract=1625",
    )
    require(updated != original and updated == expected and git("show", f"HEAD:{DOC_PATH}").decode() == updated,
            "The AF42 architecture correction covers a different source delta")
    return {
        "commit": fix,
        "old_blob": git("rev-parse", f"{candidate}:{DOC_PATH}").decode().strip(),
        "new_blob": git("rev-parse", f"{fix}:{DOC_PATH}").decode().strip(),
        "imports": 1625,
    }


def retained_release_runs(root, community):
    previous = read_json(root, REPLACEMENTS)
    path = F14.partition("::")[0]
    f14_blob = community[path]["candidate_blob"]
    require(previous["scope"]["target_blobs"][path] == f14_blob,
            "The retained clean-wheel test uses another source blob")
    run = previous["runs"]["community"]["junit"]
    observed = junit_outcomes(root, run, {
        path.removesuffix(".py").replace("/", "."): path
        for path in previous["scope"]["target_blobs"] if path.startswith("tests/")
    })
    require({node_id(*key): value for key, value in observed.items()}.get(F14) == "passed",
            "The retained clean-wheel test has no passing outcome")
    artifact = read_json(root, RELEASE)["pinned_release_artifact_gate"]
    path, _, selector = RELEASE_CASE.partition("::")
    declaration = f"test_baseline:community:{path}#{selector}"
    require(artifact["test_declaration"] == declaration and artifact["test_execution"] == RECHECKS,
            "The opt-in release test evidence has a different scope")
    with (root / RECHECKS).open(encoding="utf-8", newline="") as stream:
        entry, = (row for row in csv.DictReader(stream) if row["id"] == declaration)
    blob = community[path]["candidate_blob"]
    require(entry["tested_git_blob"] == blob
            and git("rev-parse", f"{artifact['test_source_commit']}:{path}").decode().strip() == blob
            and [entry[key] for key in ("passed", "failures", "errors", "skipped")] == ["1", "0", "0", "0"],
            "The archived release E2E test did not pass with the same test source")
    return {
        F14: {"evidence": REPLACEMENTS, "junit": run, "test_blob": f14_blob},
        RELEASE_CASE: {"evidence": RELEASE, "run_id": entry["run_id"], "test_blob": blob,
                       "wheel_source_commit": artifact["wheel_source_commit"],
                       "wheel_sha256": artifact["result"]["provenance"]["wheel_sha256"]},
    }


def verify_execution(root, community, execution):
    suite = execution["junit"]
    docs = execution["docs_junit"]
    readiness = execution["readiness_junit"]
    selection = execution["selection"]
    require(suite["path"] == f"{EVIDENCE}/junit.xml" and docs["path"] == f"{EVIDENCE}/docs-recheck.xml"
            and readiness["path"] == f"{EVIDENCE}/readiness-recheck.xml"
            and selection["path"] == f"{EVIDENCE}/selection.txt", "Unexpected Community test evidence paths")
    launcher_wheel, = distribution_wheels(root)["lite"].values()
    require(execution["launcher_wheel_sha256"] == launcher_wheel, "The Community launcher used a different Lite wheel")
    modules = {path.removesuffix(".py").replace("/", "."): path for path in community}
    outcomes = junit_outcomes(root, suite, modules)
    cases = {node_id(*key): status for key, status in outcomes.items()}
    text = (root / selection["path"]).read_text(encoding="utf-8")
    require(sha256(text.encode()).hexdigest() == selection["sha256_lf"]
            and len(text.splitlines()) == len(cases) and set(text.splitlines()) == cases.keys(),
            "The Community JUnit results differ from the collected variants")
    failed = {case for case, status in cases.items() if status == "failure"}
    require(dict(Counter(cases.values())) == execution["initial_outcomes"]
            and failed == READINESS_RECHECKS | {DOC_CASE}
            and set(cases.values()) == {"passed", "failure"}, "The Community replay contains an unresolved result")
    docs_cases = {node_id(*key): status for key, status in junit_outcomes(root, docs, modules).items()}
    require(docs_cases.keys() == {case for case in cases if case.startswith(DOC_TESTS + "::")}
            and set(docs_cases.values()) == {"passed"}, "The architecture correction did not pass the whole docs suite")
    failures = {
        row.attrib["name"]: row.findtext("failure", "")
        for row in ElementTree.parse(root / suite["path"]).findall(".//testcase") if row.find("failure") is not None
    }
    pin, = (package["version"] for package in tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))["package"]
            if package["name"] == "psutil")
    require(execution["psutil_version"] == pin
            and all("No module named 'psutil'" in failures[case.rsplit("::", 1)[1]] for case in READINESS_RECHECKS),
            "The initial readiness failures or pinned test dependency differ")
    readiness_cases = {node_id(*key): status for key, status in junit_outcomes(root, readiness, modules).items()}
    require(readiness_cases.keys() == READINESS_RECHECKS and set(readiness_cases.values()) == {"passed"},
            "The readiness dependency recheck did not resolve the failed cases")
    retained = retained_release_runs(root, community)
    require(retained == execution["retained"] and not (retained.keys() & cases.keys()),
            "The reused test evidence does not match the excluded wheel variants")
    selected = defaultdict(set)
    for case in cases.keys() | retained.keys():
        path, _, selector = case.split("[", 1)[0].partition("::")
        selected[path].add(selector.replace("::", "."))
    require(dict(selected) == {path: set(row["current_test_declarations"]) for path, row in community.items()},
            "The packaging replay omitted a current Community test declaration")
    return len(cases), len(retained)


def verify_community_distribution_tests(root: Path, matrix):
    report = read_json(root, REPORT)
    candidate = report["product_source"]
    require(candidate == read_json(root, CORE_TESTS)["product_source"]
            and report["baseline_community"] == BASELINES["community"][1], "Community test review refers to another release")
    revision = report["architecture_correction"]
    require(revision == verify_architecture_inventory(candidate, revision["commit"]),
            "Stale source evidence for the AF42 architecture correction")
    review = source_review(root, candidate)
    require(review == report["review"], "The Community test deltas differ from their source review")
    head = tree_files("HEAD")
    files = review["community_tests"]
    require(all(head[path][1] == row["candidate_blob"] and matrix[row["matrix_id"]]["authority"] == "M01/R07"
                and matrix[row["matrix_id"]]["disposition"] == "MODIFY" for path, row in files.items()),
            "A reviewed Community test file changed or lost authority")
    passed, archived = verify_execution(root, files, report["execution"])
    return {
        "community_test_files": len(files),
        "fresh_passing_variants_after_rechecks": passed,
        "retained_wheel_variants": archived,
        "m01_r07_files_reconciled": len(files) + review["core_test_files"] + review["production_files"],
    }
