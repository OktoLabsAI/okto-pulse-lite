"""Reconcile the current browser replay and the pinned Vitest and Playwright declarations."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from verify_lite_browser_declarations import artifact, declarations, junit_outcomes
from verify_lite_frontend_test_qualification import compare as compare_vitest
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_test_declarations import git
from verify_lite_ui_sources import verify as verify_ui_sources


def compare(repo: Path, audit: Path) -> dict:
    inventory = repo / "inventory"
    prior = read_json(inventory / "r5-pinned-browser-declarations.json")
    reviewed = read_json(inventory / "r5-pinned-browser-evidence-sources.json")
    current_surface = read_json(inventory / "r5-release-cross-surface-current.json")
    files = set(prior["files"])
    require(set(read_json(audit / "original-files.json")) == files == reviewed["files"].keys(),
            "The current collection does not select all pinned files outside Vitest")
    pinned = prior["baseline"]["commit"]
    require(pinned == git(repo, "rev-parse", "refs/tags/upstream/community/v0.4.3^{commit}").strip(),
            "Browser evidence is not from the pinned Community tag")
    original_path = verify_file(repo, prior["baseline"]["collection"])
    previous_path = verify_file(repo, prior["lite"]["collection"])
    original, previous = declarations(original_path, files), declarations(previous_path, files)
    current = declarations(audit / "current.list.json", files)
    require(current == previous, "The retained browser declaration census changed")
    require(all(git(repo, "rev-parse", f"HEAD:{path}").strip() == prior["files"][path]["lite_blob"]
                for path in files), "A retained browser file differs from its reviewed source blob")
    reviews = {(row["path"], row["original"]): row for row in reviewed["changed_titles"]}
    require(len(reviews) == len(reviewed["changed_titles"])
            and reviews.keys() == original.keys() - current.keys(),
            "Missing or stale review of original browser titles")
    require(all((row["path"], row["counterpart"]) in current and row["reason"].strip()
                for row in reviews.values()), "A reviewed browser counterpart is missing")

    architecture = "frontend/tests/canvas/architecture-keyboard.spec.ts"
    supplemental = declarations(audit / "supplemental.list.json", {architecture})
    require(len(supplemental) == 3 and not current.keys() & supplemental.keys(),
            "Unexpected supplemental diagram keyboard declarations")
    installed = read_json(audit / "installed-browser-current.json")
    delivery = audit / "installed-delivery-current/test_installed_spa_preserves_n0"
    delivery_result = read_json(delivery / "installed-browser-result.json")
    require(installed["wheel_sha256"] == delivery_result["wheel_provenance"]["wheel_sha256"]
            == current_surface["artifact"]["wheel_sha256"]
            and delivery_result["browser_returncode"] == 0
            and delivery_result["served_entrypoint_matches_wheel"]
            and delivery_result["new_records"] == 1,
            "The browsers did not test the current wheel and native Delivery fixture")

    groups = {
        "canvas": (audit / "canvas.xml", audit / "canvas.log"),
        "standalone": (audit / "standalone.xml", audit / "standalone.log"),
        "readiness": (audit / "readiness.xml", audit / "readiness.log"),
        "native_canvas": (audit / "native-canvas/test_inherited_br_promoted_ir_0/browser.xml",
                          audit / "native-canvas/test_inherited_br_promoted_ir_0/browser.log"),
        "installed_delivery": (delivery / "browser.xml", delivery / "browser.log"),
    }
    require(installed["groups"].keys() == {"root", "graph", "visual"}, "Incomplete installed browser groups")
    for name, state in installed["groups"].items():
        path = audit / f"{name}-current.xml"
        require(state["exit_code"] == 0
                and state["junit_sha256"] == artifact(path)["sha256"], f"Unverified installed group: {name}")
        groups["installed_" + name] = (path, audit / f"{name}-current.log")

    absence = reviewed["unsupported_imported_cases"]
    unsupported = {(path, title) for path, titles in absence["tests"].items() for title in titles}
    original_failures = junit_outcomes(verify_file(repo, prior["tagged_fixture_replay"]["report"]), original)
    baseline_proof = read_json(inventory / absence["report"])["historical_import_ui_and_api"]
    require(baseline_proof["disposition"] == "NOT_IN_BASELINE"
            and not any(baseline_proof["source_lookup"].values())
            and all(original_failures.get(case) in {"error", "failure"} for case in unsupported),
            "The required negative controls for imported scenarios are missing")
    declared = current | supplemental
    observations = defaultdict(list)
    test_runs = {}
    for name, (path, log) in groups.items():
        results = junit_outcomes(path, declared)
        for identity, outcome in results.items():
            observations[identity].append({"run": name, "outcome": outcome})
        test_runs[name] = {"junit": artifact(path), "log": artifact(log), "outcomes": dict(Counter(results.values()))}
    passed = {case for case, results in observations.items() if any(row["outcome"] == "passed" for row in results)}
    failed = {case for case, results in observations.items()
              if any(row["outcome"] in {"error", "failure"} for row in results)}
    require(set(observations) == declared.keys() and failed == unsupported
            and declared.keys() - passed == unsupported,
            "Current browser outcomes contain an unresolved declaration or an unexpected failure")

    vitest = compare_vitest(
        repo, candidate_file="r5-current-frontend-test-run.json", review_file="r5-current-frontend-case-review.json",
    )
    require(not vitest["original_files_missing_in_lite_junit"]
            and not vitest["original_only_cases_requiring_followup"],
            "The pinned unit test reconciliation has unresolved cases")
    ui = verify_ui_sources()
    absence_path = inventory / "r5-ui-declaration-absences.json"
    ui_absences = read_json(absence_path)
    reviewed_absence_count = sum(len(group["declarations"]) for group in ui_absences["groups"])
    require(ui["removed_paths"] == 0
            and current_surface["frontend"]["frontend_including_tests"] == vitest["lite"]["frontend_tree"]
            and ui_absences["baseline"] == pinned
            and current_surface["frontend"]["previously_reviewed_absences"] == reviewed_absence_count,
            "Missing or outdated frontend path and declaration preservation evidence")
    return {
        "scope": "Current frontend path and declaration preservation, pinned Vitest cases and executed browser cases.",
        "pinned_community_commit": pinned,
        "candidate_commit": ui["candidate_commit"],
        "wheel": vitest["lite"]["wheel"],
        "source": {
            **{key: ui[key] for key in ("original_paths", "removed_paths", "modified_paths", "added_paths")},
            "reviewed_declaration_absences": reviewed_absence_count,
            "artifact_audit": "inventory/r5-release-cross-surface-current.json",
            "absence_review": "inventory/r5-ui-declaration-absences.json",
        },
        "vitest": vitest,
        "browser": {
            "original": len(original), "same_file_and_title": len(original.keys() & current.keys()),
            "reviewed_original_titles": len(reviews), "retained_declarations": len(current),
            "supplemental_declarations": len(supplemental), "passed": len(passed),
            "not_in_baseline": absence,
            "collection": artifact(audit / "current.list.json"),
            "supplemental_collection": artifact(audit / "supplemental.list.json"),
            "installed_delivery_fixture_result": artifact(delivery / "installed-browser-result.json"),
            "runs": test_runs,
            "cases": [{"file": path, "title": title, "observations": observations[path, title]}
                      for path, title in sorted(declared)],
        },
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("audit_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    result = compare(repo, args.audit_directory.resolve())
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{result['browser']['passed']} browser passes and {result['vitest']['lite']['passing_cases']} Vitest passes reconciled")


if __name__ == "__main__":
    main()
