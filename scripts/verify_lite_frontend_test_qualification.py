"""Compare the pinned and current Vitest results by file, title and multiplicity."""

from argparse import ArgumentParser
from collections import Counter
from gzip import open as open_gzip
import json
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET

from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_test_declarations import digest, git, read_csv


def frontend_blobs(repo: Path, revision: str) -> dict[str, str]:
    listing = git(repo, "ls-tree", "-rz", revision, "--", "frontend")
    blobs = {}
    for entry in listing.rstrip("\0").split("\0"):
        metadata, path = entry.split("\t", 1)
        _, kind, object_id = metadata.split()
        if kind == "blob":
            blobs[path] = object_id
    return blobs


def passing_cases(path: Path) -> tuple[set[str], Counter]:
    return passing_report(ET.parse(path).getroot(), path)


def passing_report(report, source):
    require(report.tag == "testsuites" and report.get("name") == "vitest tests",
            f"Expected a Vitest JUnit report: {source}")
    files = set()
    cases = Counter()
    for suite in report:
        name = suite.attrib["name"]
        relative = PurePosixPath(name)
        module = f"frontend/{name}"
        require(suite.tag == "testsuite" and name and not relative.is_absolute()
                and ".." not in relative.parts and relative.as_posix() == name and module not in files,
                f"Invalid or repeated Vitest file: {name}")
        require(len(suite) > 0 and len(suite) == int(suite.attrib["tests"]),
                f"Incomplete Vitest file: {name}")
        for case in suite:
            require(case.tag == "testcase" and case.get("classname") == name and case.get("name")
                    and all(item.tag in ("system-out", "system-err") for item in case),
                    f"Nonpassing or malformed Vitest case in {name}: {case.get('name')}")
            cases[module, case.attrib["name"]] += 1
        require(all(int(suite.get(outcome, "0")) == 0 for outcome in ("errors", "failures", "skipped")),
                f"Nonpassing Vitest file: {name}")
        files.add(module)
    require(cases.total() == int(report.attrib["tests"]) and files
            and all(int(report.get(outcome, "0")) == 0 for outcome in ("errors", "failures", "skipped")),
            f"The Vitest results do not reconcile: {source}")
    return files, cases


def reconcile_collection_failures(initial: Path, replay: Path) -> tuple[set[str], Counter, dict]:
    with open_gzip(initial, "rb") as stream:
        report = ET.parse(stream).getroot()
    require(report.tag == "testsuites" and report.get("name") == "vitest tests"
            and all(report.get(status, "0") == "0" for status in ("errors", "skipped")),
            f"Invalid initial Vitest report: {initial}")
    collected = ET.Element("testsuites", {"name": "vitest tests"})
    failed = {}
    for suite in report:
        path = suite.attrib["name"]
        if suite.get("failures") == "0":
            collected.append(suite)
            continue
        require(suite.tag == "testsuite" and len(suite) == 1 and suite.get("tests") == suite.get("failures") == "1"
                and all(suite.get(status, "0") == "0" for status in ("errors", "skipped")),
                f"Expected a single Vitest collection placeholder in {path}")
        placeholder = suite[0]
        child = placeholder.find("failure")
        require(placeholder.tag == "testcase" and placeholder.get("name") == placeholder.get("classname") == path
                and child is not None and len(placeholder) == 1 and path not in failed,
                f"Unexpected failed test case in {path}")
        detail = (child.get("message", "") + " " + (child.text or ""))
        missing = [name for name in ("guideline_revision_editor_contract.json", "mermaid-preview.generated.js?url")
                   if name in detail]
        require(len(missing) == 1 and "Failed to resolve import" in detail,
                f"Unexpected failure while collecting {path}")
        failed[path] = missing[0]
    collected_count = sum(int(suite.attrib["tests"]) for suite in collected)
    require(failed and int(report.attrib["tests"]) == collected_count + len(failed)
            and int(report.attrib["failures"]) == len(failed),
            f"The initial Vitest collection counts do not reconcile: {initial}")
    collected.set("tests", str(collected_count))
    files, cases = passing_report(collected, initial)
    replay_files, replay_cases = passing_cases(replay)
    require(replay_files == {f"frontend/{name}" for name in failed} and not files & replay_files,
            "The replay must pass every uncollected suite and include none of the completed suites")
    return files | replay_files, cases + replay_cases, {
        "direct_passes": cases.total(), "uncollected_files": failed, "replay_passes": replay_cases.total(),
    }


def verify_frontend_collection_replay(root, proof, commit):
    require(proof["source_commit"] == commit, "Frontend replay source commit changed")
    lock = git(root, "rev-parse", f"{commit}:frontend/package-lock.json").strip()
    require(proof["lock_git_blob"] == lock, "Frontend replay dependency lock changed")
    fixture_path = "tests/fixtures/guideline_revision_editor_contract.json"
    fixture = git(root, "rev-parse", f"{commit}:{fixture_path}").strip()
    require(proof["guideline_fixture_git_blob"] == fixture, "Frontend replay contract fixture changed")
    expected_phases = {"initial": "1", "recheck": "0"}
    for phase, expected in expected_phases.items():
        artifacts = proof[phase]
        require(verify_file(root, artifacts["terminal"]).read_text(encoding="utf-8-sig").strip() == expected,
                f"Unexpected frontend collection replay status for {phase}")
        verify_file(root, artifacts["log"])
    initial, recheck = (verify_file(root, proof[phase]["junit"]) for phase in expected_phases)
    files, cases, outcome = reconcile_collection_failures(initial, recheck)
    require(outcome == proof["outcome"], "Frontend collection results differ from the archived summary")
    if "mermaid-preview.generated.js?url" in outcome["uncollected_files"].values():
        generator = proof["mermaid_preview"]
        require(set(generator["inputs"]) == {
            "frontend/scripts/build-mermaid-assets.mjs", "frontend/scripts/mermaid-preview-entry.mjs",
        }, "The frontend replay is missing its Mermaid generator source")
        for name, blob in generator["inputs"].items():
            require(git(root, "rev-parse", f"{commit}:{name}").strip() == blob,
                    f"Frontend Mermaid generator source changed: {name}")
        verify_file(root, generator["log"])
        require(verify_file(root, generator["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "Frontend Mermaid preview was not generated")
    verify_terminal_log(verify_file(root, proof["recheck"]["log"]), len(outcome["uncollected_files"]),
                        outcome["replay_passes"])
    require(files <= frontend_blobs(root, commit).keys(), "Frontend replay contains files outside its Git tree")
    return files, cases


def reconcile_case_timeouts(initial: Path, replay: Path) -> tuple[set[str], Counter, dict]:
    report = ET.parse(initial).getroot()
    require(report.tag == "testsuites" and report.get("name") == "vitest tests", f"Invalid Vitest report: {initial}")
    files = set()
    cases: Counter = Counter()
    failed: Counter = Counter()
    for suite in report:
        path = suite.attrib["name"]
        module = f"frontend/{path}"
        require(suite.tag == "testsuite" and module not in files and len(suite) == int(suite.attrib["tests"]),
                f"Incomplete Vitest suite: {path}")
        for case in suite:
            title = case.attrib["name"]
            require(case.tag == "testcase" and case.attrib["classname"] == path
                    and all(child.tag in ("failure", "system-out", "system-err") for child in case),
                    f"Unexpected Vitest outcome: {path} {title}")
            cases[module, title] += 1
            failures = case.findall("failure")
            if failures:
                require(len(failures) == 1 and failures[0].get("message", "").startswith("Test timed out in 5000ms."),
                        f"Only timed-out cases can be reconciled: {path} {title}")
                failed[module, title] += 1
        files.add(module)
    require(failed and cases.total() == int(report.attrib["tests"])
            and failed.total() == int(report.attrib["failures"]) and report.get("errors", "0") == "0",
            f"Invalid Vitest timeout counts: {initial}")
    replay_files, replay_cases = passing_cases(replay)
    require(replay_files == {path for path, _ in failed}
            and replay_cases == Counter({key: count for key, count in cases.items() if key[0] in replay_files}),
            "The isolated replay must pass all original cases in every affected file")
    return files, cases, {
        "direct_passes": cases.total() - failed.total(), "timeouts": records(failed),
        "isolated_passes": replay_cases.total(),
    }


def records(cases: Counter) -> list[dict]:
    return [{"file": path, "title": name, "occurrences": count}
            for (path, name), count in sorted(cases.items())]


def verify_terminal_log(path: Path, files: int, cases: int) -> None:
    source = path.read_text(encoding="utf-8-sig")
    for label, count in (("Test Files", files), ("Tests", cases)):
        summaries = re.findall(rf"^[ \t]*{label}[ \t]+(.+)$", source, flags=re.MULTILINE)
        require(summaries == [f"{count} passed ({count})"], f"Wrong Vitest {label} summary in {path}")


def verify_reviews(review: dict, matrix: dict, baseline_blobs: dict, product_blobs: dict,
                   missing: Counter, lite_cases: Counter) -> tuple[Counter, list[dict]]:
    reviewed = set()
    counts = Counter()
    pending = []
    for path, file in review["files"].items():
        require(file["pinned_test_blob"] == baseline_blobs.get(path)
                and file["lite_test_blob"] == product_blobs.get(path), f"A reviewed test file changed: {path}")
        decision = matrix[f"frontend_test_files:community:{path}"]
        authorized = set(decision["authority"].split("/"))
        require(decision["disposition"] == "MODIFY", f"The matrix does not authorize changes to {path}")
        for title, case in file["cases"].items():
            key = path, title
            status = case["status"]
            candidates = case["lite_titles"]
            require(missing[key] == 1 and key not in reviewed, f"Unexpected or ambiguous review: {key}")
            require(status in ("passing_counterpart", "authorized_change", "requires_followup")
                    and case["authority"] and set(case["authority"]) <= authorized
                    and case["observation"].strip(), f"Unbound reviewed change: {key}")
            require((candidates or status == "requires_followup") and len(set(candidates)) == len(candidates)
                    and all(lite_cases[path, candidate] == 1 for candidate in candidates),
                    f"Missing or ambiguous passing counterpart: {key}")
            if status == "requires_followup":
                pending.append({"file": path, "title": title})
            counts[status] += 1
            reviewed.add(key)
    require(reviewed == missing.keys(), f"No source review for {sorted(missing.keys() - reviewed)}")
    return counts, pending


def compare(repo: Path, *, historical: bool = False,
            candidate_file: str = "r5-frontend-regression-fidelity-verification.json",
            review_file: str = "r5-frontend-regression-fidelity-case-review.json") -> dict:
    inventory = repo / "inventory"
    paired_path = inventory / "r5-frontend-v043-paired-results.json"
    candidate_path = inventory / candidate_file
    identity_path = inventory / "baseline-identity.json"
    files_path = inventory / "frontend_test_files.csv"
    reviews_path = inventory / review_file
    matrix_path = repo / "CHANGE_MATRIX.csv"
    paired = read_json(paired_path)
    candidate = read_json(candidate_path)
    baseline_run = paired["baseline"]
    candidate_run = candidate["unit_tests"]["full"]
    pinned, product = baseline_run["source_commit"], candidate["product_commit"]
    origin = read_json(identity_path)["origins"]["community"]
    require(pinned == origin["git_commit"] == git(repo, "rev-parse", f"{origin['git_ref']}^{{commit}}").strip(),
            "The original result does not refer to the pinned Community tag")
    checkout = product if historical else git(repo, "rev-parse", "HEAD").strip()
    baseline_tree = git(repo, "rev-parse", f"{pinned}:frontend").strip()
    product_tree = git(repo, "rev-parse", f"{product}:frontend").strip()
    require(baseline_tree == baseline_run["git_frontend_tree"], "The baseline frontend Git tree differs")
    require(candidate.get("frontend_tree", product_tree) == product_tree,
            "The result does not refer to the recorded Lite frontend Git tree")
    if not historical:
        require(product_tree == git(repo, "rev-parse", f"{checkout}:frontend").strip()
                and not git(repo, "status", "--porcelain", "--untracked-files=all", "--", "frontend"),
                "The current frontend differs from the tested frontend")

    baseline_blobs = frontend_blobs(repo, pinned)
    product_blobs = frontend_blobs(repo, product)
    lock = "frontend/package-lock.json"
    require(baseline_blobs[lock] == product_blobs[lock] == paired["runner"]["same_package_lock_git_blob"],
            "The runs do not share the same frontend lockfile")
    pinned_files = read_csv(files_path)
    pinned_blobs = {row["path"]: row["git_blob"] for row in pinned_files}
    require(len(pinned_blobs) == len(pinned_files)
            and all(baseline_blobs.get(path) == blob for path, blob in pinned_blobs.items()),
            "The pinned test file inventory differs from the baseline Git tree")

    original_files, original_cases = passing_cases(verify_file(repo, baseline_run["junit"]))
    lite_files, lite_cases = passing_cases(verify_file(repo, candidate_run["junit"]))
    verify_terminal_log(verify_file(repo, baseline_run["log"]), len(original_files), original_cases.total())
    verify_terminal_log(verify_file(repo, candidate_run["log"]), len(lite_files), lite_cases.total())
    require(baseline_run["exit_code"] == 0 and baseline_run["files"] == len(original_files)
            and baseline_run["tests"] == original_cases.total() == baseline_run["outcomes"]["passed"],
            "The original JUnit totals differ from the recorded run")
    require(lite_cases.total() == candidate_run["counts"]["passed"],
            "The Lite JUnit total differs from the recorded run")
    launch = candidate_run.get("runner_input")
    if launch is not None:
        recorded = read_json(verify_file(repo, launch))
        require((recorded["source_commit"], recorded["frontend_git_tree"]) == (product, product_tree),
                "The Lite Vitest launch does not match the candidate Git tree")
    terminal = candidate_run.get("terminal")
    if terminal is not None:
        require(verify_file(repo, terminal).read_text(encoding="utf-8-sig").strip() == "0",
                "The Lite Vitest command did not exit successfully")
    require(original_files <= pinned_blobs.keys() and lite_files <= product_blobs.keys(),
            "A Vitest suite has no inventoried or tracked test file")
    wheel = candidate["installed_wheel"]
    verify_file(repo, wheel)
    current_payload = git(repo, "rev-parse", f"{checkout}:src/pulse_lite/frontend_dist").strip()
    require(current_payload == candidate["embedded_bundle_equivalence"]["embedded_frontend_git_tree"],
            "The checked-in bundle differs from the verified wheel bundle")

    shared = original_cases & lite_cases
    missing = original_cases - lite_cases
    changed = {path for path in original_files & lite_files if baseline_blobs[path] != product_blobs[path]}
    matrix = {row["id"]: row for row in read_csv(matrix_path)}
    review_counts, pending = verify_reviews(read_json(reviews_path), matrix, baseline_blobs, product_blobs,
                                            missing, lite_cases)
    return {
        "scope": "Passing Vitest JUnit occurrences matched by test file and full title. Equal titles in changed files do not prove equal assertions. Repeated titles identify counts, not individual parameter values.",
        "inputs": {path.relative_to(repo).as_posix(): digest(path)
                   for path in (paired_path, candidate_path, identity_path, files_path, reviews_path, matrix_path)},
        "shared_package_lock_git_blob": product_blobs[lock],
        "baseline": {"commit": pinned, "frontend_tree": baseline_tree, "passing_files": len(original_files),
                     "passing_cases": original_cases.total(), "junit": baseline_run["junit"], "log": baseline_run["log"]},
        "lite": {"commit": product, "frontend_tree": product_tree, "embedded_frontend_tree": current_payload,
                 "passing_files": len(lite_files), "passing_cases": lite_cases.total(),
                 "junit": candidate_run["junit"], "log": candidate_run["log"],
                 **({"terminal": terminal} if terminal is not None else {}),
                 "wheel": {name: wheel[name] for name in ("path", "sha256")}},
        "same_title_occurrences": shared.total(),
        "same_title_occurrences_in_unchanged_test_files": sum(count for (path, _), count in shared.items()
                                                              if path not in changed),
        "same_title_occurrences_in_changed_test_files": sum(count for (path, _), count in shared.items()
                                                            if path in changed),
        "original_files_missing_in_lite_junit": sorted(original_files - lite_files),
        "lite_only_files": sorted(lite_files - original_files),
        "pinned_files_outside_vitest": sorted(pinned_blobs.keys() - original_files),
        "original_only_cases": records(missing),
        "original_only_case_review_statuses": dict(review_counts),
        "original_only_cases_requiring_followup": pending,
        "lite_only_cases": records(lite_cases - original_cases),
        "repeated_original_titles": records(Counter({key: count for key, count in original_cases.items() if count > 1})),
        "repeated_lite_titles": records(Counter({key: count for key, count in lite_cases.items() if count > 1})),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--historical", action="store_true",
                        help="Verify the recorded candidate commit when the checkout has advanced")
    parser.add_argument("--candidate-evidence", default="r5-frontend-regression-fidelity-verification.json",
                        help="Name of the result file under inventory")
    parser.add_argument("--case-review", default="r5-frontend-regression-fidelity-case-review.json",
                        help="Name of the original-title review under inventory")
    args = parser.parse_args()
    report = compare(Path(__file__).resolve().parents[1], historical=args.historical,
                     candidate_file=args.candidate_evidence, review_file=args.case_review)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{report['baseline']['passing_cases']} pinned passes, {report['lite']['passing_cases']} Lite passes, "
          f"{report['same_title_occurrences']} matched occurrences")


if __name__ == "__main__":
    main()
