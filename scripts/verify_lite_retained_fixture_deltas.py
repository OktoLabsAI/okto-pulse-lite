"""Verify source and case evidence for the reviewed retained Pytest fixtures."""

from collections import Counter, defaultdict
import csv
from pathlib import Path

from lite_relocate_sources import transform
from verify_lite_core_test_deltas import junit_outcomes, test_declarations
from verify_lite_core_test_paths import normalized_paths
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import require


REPORT = "inventory/r5-retained-fixture-deltas.json"


def compare_selectors(delta, blobs, comparison):
    tagged = blobs[delta["baseline_blob"]]
    lite = blobs[delta["candidate_blob"]]
    before = test_declarations(transform(tagged))
    after = test_declarations(lite)
    require(before.keys() == after.keys(), f"Retained Pytest selectors changed: {delta['id']}")
    if comparison == "relocated_source_path":
        old_ast, old_paths = normalized_paths(tagged, tagged=True)
        new_ast, new_paths = normalized_paths(lite, tagged=False)
        require(old_ast == new_ast and old_paths and new_paths, f"Source path rewrite differs: {delta['id']}")
    return before, after, sorted(name for name in before if before[name] != after[name])


def verify_retained_fixture_deltas(root: Path, deltas: dict, report: dict) -> None:
    files = report["files"]
    require(report["counts"] == {"files": len(files), "passing_cases_in_qualified_files":
            sum(review["passed_cases"] for review in files.values())}, "Retained fixture review totals changed")
    paths = {path: deltas[review["id"]] for path, review in files.items()}
    blobs = read_blobs({delta[key] for delta in paths.values() for key in ("baseline_blob", "candidate_blob")})
    pinned = defaultdict(set)
    with (root / "inventory/test_baseline.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["runner"] == "pytest":
                pinned[f"files:{row['repository']}:{row['path']}"].add(row["symbol"])

    selected = set()
    observed_files = set()
    suite_names = set()
    for suite in report["suites"]:
        suite_name = suite["name"]
        require(suite_name not in suite_names, f"Duplicate fixture replay: {suite_name}")
        suite_names.add(suite_name)
        qualified = {path for path in suite["files"] if files.get(path, {}).get("suite") == suite_name}
        selected.update(qualified)
        modules = {path.removesuffix(".py").replace("/", "."): path for path in suite["files"]}
        outcomes = junit_outcomes(root, suite["junit"], modules)
        require(dict(Counter(outcomes.values())) == suite["outcomes"], "Fixture replay outcomes changed")
        require({path for path, _, _ in outcomes} == set(suite["files"]), "Fixture replay files changed")
        observed_files.update(suite["files"])
        passed = defaultdict(set)
        for (path, context, name), outcome in outcomes.items():
            if path in qualified:
                require(outcome == "passed", f"A reviewed retained case did not pass: {path}::{name}")
                passed[path].add(".".join(part for part in (context, name) if part))
        require(set(passed) == qualified, "A retained fixture test file has no execution evidence")
        for path, selectors in passed.items():
            require(len(selectors) == files[path]["passed_cases"], f"Case count changed: {path}")
            declared = {selector.split("[", 1)[0] for selector in selectors}
            require(declared == set(files[path]["declarations"]), f"Executed selectors differ: {path}")
            require(pinned[paths[path]["id"]] <= declared, f"A pinned selector is missing from the replay: {path}")

    require(observed_files - selected == report["not_qualified"].keys(), "Fixture replay exclusions changed")
    for path, review in files.items():
        delta = paths[path]
        require((path, review["baseline_blob"], review["candidate_blob"], review["authority"])
                == (delta["candidate_path"], delta["baseline_blob"], delta["candidate_blob"], delta["authority"])
                and delta["baseline_mode"] == delta["candidate_mode"], f"Stale retained fixture source: {path}")
        comparison = review["comparison"]
        require(comparison in {"fixture_only", "relocated_source_path", "reviewed_test_setup"},
                f"Invalid fixture comparison: {path}")
        before, after, changed = compare_selectors(delta, blobs, comparison)
        require(review["declarations"] == sorted(after)
                and review["changed_declarations"] == {name: [before[name], after[name]] for name in changed}
                and (comparison != "fixture_only" or not changed), f"A fixture review changed test bodies: {path}")
        if after:
            require(path in selected, f"A reviewed retained test has no replay: {path}")
        else:
            require(path not in selected and not pinned[delta["id"]]
                    and review["exercised_by"] in selected, f"A retained helper has no exercising test: {path}")
