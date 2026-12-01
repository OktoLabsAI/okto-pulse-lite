"""Reconcile the tagged browser declarations outside Vitest with the Lite test tree."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
from xml.etree import ElementTree

from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_test_declarations import digest, git


def artifact(path: Path) -> dict:
    return {"path": path.as_posix(), "sha256": digest(path)}


def collect(suite: dict, suite_names: tuple[str, ...] = ()):
    for spec in suite.get("specs", []):
        require(len(spec["tests"]) == 1 and not spec["tests"][0]["results"],
                f"Expected one unexecuted Playwright declaration: {spec['title']}")
        title = " › ".join((*suite_names, spec["title"]))
        yield ("frontend/" + spec["file"].replace("\\", "/"), title), spec["line"]
    for child in suite.get("suites", []):
        yield from collect(child, (*suite_names, child["title"]))


def declarations(report: Path, expected: set[str]) -> dict:
    data = read_json(report)
    require(not data["errors"], f"Playwright collection errors in {report.name}")
    rows = [row for suite in data["suites"] for row in collect(suite)]
    result = dict(rows)
    require(len(result) == len(rows) and {path for path, _ in result} == expected,
            f"Duplicate or missing Playwright declarations in {report.name}")
    return result


def git_state(root: Path, capture: Path) -> dict:
    commit, tree, lockfile = capture.read_text(encoding="utf-8-sig").splitlines()
    require(tree == git(root, "rev-parse", f"{commit}:frontend").strip()
            and lockfile == git(root, "rev-parse", f"{commit}:frontend/package-lock.json").strip(),
            "Playwright collection refers to a different source tree")
    return {"commit": commit, "frontend_tree": tree, "lockfile_blob": lockfile}


def junit_outcomes(report: Path, declared: dict) -> dict:
    by_filename = {Path(path).name: path for path, _ in declared}
    results = {}
    for case in ElementTree.parse(report).iter("testcase"):
        filename = Path(case.attrib["classname"].replace("\\", "/")).name
        identity = by_filename.get(filename), case.attrib["name"]
        require(identity in declared and identity not in results,
                f"Unexpected or repeated Playwright result in {report.name}: {identity}")
        results[identity] = next((tag for tag in ("failure", "error", "skipped") if case.find(tag) is not None), "passed")
    require(results, f"Empty Playwright JUnit result in {report.name}")
    return results


def current_observations(root: Path, audit: Path, current: dict, canvas: dict, wheel: dict) -> tuple[dict, dict]:
    canvas_report = "lite-junit.xml"
    native_canvas_report = "native-temp/test_inherited_br_promoted_ir_0/browser.xml"
    for name in (canvas_report, native_canvas_report):
        verify_file(Path(canvas["artifact_directory"]), {"path": name, "sha256": canvas["artifacts"][name]})
    installed = audit / "installed-delivery/test_installed_spa_preserves_n0"
    delivery = read_json(installed / "installed-browser-result.json")
    require((audit / "installed-delivery.exit").read_text(encoding="utf-8-sig").strip() == "0"
            and delivery["wheel_provenance"]["wheel_sha256"] == wheel["sha256"]
            and delivery["served_entrypoint_matches_wheel"] and delivery["new_records"] == 1,
            "The installed delivery result does not match the current package and fixture")
    verify_file(root, wheel)
    runs = {
        "canvas": Path(canvas["artifact_directory"]) / canvas_report,
        "native_canvas": Path(canvas["artifact_directory"]) / native_canvas_report,
        "readiness": audit / "readiness-current.xml",
        "installed_delivery": installed / "browser.xml",
        "lite-retained": audit / "lite-retained.xml",
        "installed-help-retest": audit / "installed-help-retest.xml",
    }
    graph = audit / "installed-browser-graph"
    runtime = read_json(graph / "runtime.json")
    require(runtime["wheel"]["wheel_sha256"] == wheel["sha256"], "The graph runtime used another package")
    groups = read_json(graph / "groups.json")
    require(groups.keys() == {"root", "graph", "visual"}, "Incomplete installed graph groups")
    for name, evidence in groups.items():
        report = {"path": name + ".xml", "sha256": evidence["junit_sha256"]}
        runs["installed_" + name] = verify_file(graph, report)
    logs = {
        "canvas": Path(canvas["artifact_directory"]) / "lite.log",
        "native_canvas": runs["native_canvas"].with_suffix(".log"),
        "readiness": audit / "readiness-current.log",
        "installed_delivery": installed / "browser.log",
    }
    observed = defaultdict(list)
    summaries = {}
    for name, path in runs.items():
        results = junit_outcomes(path, current)
        for identity, outcome in results.items():
            observed[identity].append({"run": name, "outcome": outcome})
        summaries[name] = {"report": artifact(path), "log": artifact(logs.get(name, path.with_suffix(".log"))),
                           "outcomes": dict(Counter(results.values()))}
    return observed, summaries


def compare(root: Path, audit: Path) -> dict:
    inventory = root / "inventory"
    source = inventory / "r5-frontend-regression-fidelity-reconciliation.json"
    evidence_path = inventory / "r5-pinned-browser-evidence-sources.json"
    evidence = read_json(evidence_path)
    expected = set(read_json(source)["pinned_files_outside_vitest"])
    require(set(read_json(audit / "original-files.json")) == expected == evidence["files"].keys(),
            "The audit selection differs from the tagged files outside Vitest")
    before_report = audit / "baseline.list.json"
    original_lite_report = audit / "lite.list.json"
    after_report = audit / "lite-current.list.json"
    before = declarations(before_report, expected)
    after = declarations(after_report, expected)
    tagged = git_state(root, audit / "baseline.git.txt")
    initial_lite = git_state(root, audit / "lite.git.txt")
    lite = git_state(root, audit / "lite-current.git.txt")
    require(lite == git_state(root, audit / "installed-help-retest.git.txt"), "The Help retest used another frontend")
    require(tagged["commit"] == git(root, "rev-parse", "refs/tags/upstream/community/v0.4.3^{commit}").strip()
            and tagged["lockfile_blob"] == initial_lite["lockfile_blob"] == lite["lockfile_blob"]
            and lite["frontend_tree"] == git(root, "rev-parse", "HEAD:frontend").strip(),
            "The collection does not match the tagged baseline and active frontend")
    changed_files = git(root, "diff", "--name-only", initial_lite["commit"], lite["commit"], "--", "frontend").splitlines()
    require(changed_files == ["frontend/test_kg.spec.ts"]
            and declarations(original_lite_report, expected) == after,
            "The Help retest changed an unrelated frontend file or test declaration")
    reviews = {(item["path"], item["original"]): item for item in evidence["changed_titles"]}
    require(len(reviews) == len(evidence["changed_titles"]) and reviews.keys() == before.keys() - after.keys(),
            "Missing or stale review of original-only declarations")
    for item in reviews.values():
        require(item["reason"].strip() and (item["path"], item["counterpart"]) in after,
                f"Missing reviewed counterpart: {item['original']}")
    sources = {name: artifact(inventory / name) for names in evidence["files"].values() for name in names}
    canvas = read_json(inventory / "r5-native-delivery-canvas-verification.json")["current_source_regression"]
    require(canvas["frontend_tree"] == initial_lite["frontend_tree"], "Canvas evidence used another frontend tree")
    wheel = read_json(inventory / "r5-frontend-regression-fidelity-verification.json")["installed_wheel"]
    observations, runs = current_observations(root, audit, after, canvas, wheel)
    passed = {case for case, rows in observations.items() if any(row["outcome"] == "passed" for row in rows)}
    unsupported = evidence["unsupported_imported_cases"]
    absence = read_json(inventory / unsupported["report"])["historical_import_ui_and_api"]
    unsupported_cases = {(path, title) for path, titles in unsupported["tests"].items() for title in titles}
    require(absence["disposition"] == "NOT_IN_BASELINE" and not any(absence["source_lookup"].values())
            and all(git(root, "rev-parse", f"{tagged['commit']}:{path}").strip() == blob
                    and git(root, "rev-parse", f"{lite['commit']}:{path}").strip() == blob
                    for path, blob in absence["pinned_test_blobs_retained"].items()),
            "The unsupported historical archive evidence differs from the audited source")
    require(set(observations) == after.keys() and unsupported_cases == after.keys() - passed
            and all(any(row["outcome"] in {"error", "failure"} for row in observations[case]) for case in unsupported_cases),
            "There are additional unqualified Playwright declarations or missing original failures")
    tag_report = audit / "tag-retained.xml"
    tag_outcomes = junit_outcomes(tag_report, before)
    require(all(tag_outcomes.get(case) in {"error", "failure"} for case in unsupported_cases),
            "The tagged standalone replay did not reproduce the imported failures")
    reports = {}
    for path in sorted(expected):
        originals = {title: line for (file, title), line in before.items() if file == path}
        candidates = {title: line for (file, title), line in after.items() if file == path}
        pairs = [git(root, "rev-parse", f"{status['commit']}:{path}").strip() for status in (tagged, lite)]
        reports[path] = {"tag_blob": pairs[0], "lite_blob": pairs[1], "prior_evidence": evidence["files"][path],
            "original": [{"title": title, "line": line, "counterpart": reviews.get((path, title)),
                          "tagged_fixture_replay": tag_outcomes.get((path, title))}
                         for title, line in originals.items()],
            "lite": [{"title": title, "line": line, "current_observations": observations.get((path, title), [])}
                     for title, line in candidates.items()]}
    return {"scope": "Playwright declarations outside Vitest. Equal file and title establish identity. Runs record their own evidence and results.",
            "baseline": {**tagged, "collection": artifact(before_report)},
            "lite": {**lite, "collection": artifact(after_report)},
            "lite_before_help_locator_fix": {**initial_lite, "collection": artifact(original_lite_report)},
            "installed_wheel": wheel,
            "tagged_fixture_replay": {"scope": "Standalone Vite uses the original test fixtures and has no running API backend.",
                                      "report": artifact(tag_report), "log": artifact(tag_report.with_suffix(".log")),
                                      "outcomes": dict(Counter(tag_outcomes.values()))},
            "inputs": {source.name: artifact(source), evidence_path.name: artifact(evidence_path),
                       "playwright_collection_config": artifact(audit / "enumerate.cjs"), **sources},
            "counts": {"files": len(reports), "original_declarations": len(before), "lite_declarations": len(after),
                       "same_file_and_title": len(before.keys() & after.keys()), "reviewed_original_titles": len(reviews),
                       "passed_in_current_replay": len(passed), "not_in_baseline": len(unsupported_cases)},
            "not_in_baseline": unsupported,
            "current_runs": runs, "files": reports}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("audit_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(Path(__file__).resolve().parents[1], args.audit_directory.resolve())
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["counts"]))


if __name__ == "__main__":
    main()
