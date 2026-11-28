"""Validate the source and reports for gate regression suites."""

from collections import Counter

from lite_baseline_inventory import git
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


def passing_tests_by_suite(path, expected_suites):
    counts = Counter()
    for (owner, _), outcomes in observe_junit(path).items():
        if outcomes != ["passed"]:
            raise ValueError(f"Gate regression report contains a nonpassing variant: {path}")
        matches = [suite for suite in expected_suites if owner == suite or owner.startswith(suite + ".")]
        if len(matches) != 1:
            raise ValueError(f"Gate regression report has an unexpected suite {owner}: {path}")
        counts[matches[0]] += 1
    if counts.keys() != set(expected_suites):
        raise ValueError(f"Gate regression report has unexpected suites: {path}")
    return dict(sorted(counts.items()))


def verify_gate_review_tests(root, report, expected_suites, product_paths, *, verify_artifacts):
    suites = report["tests"]
    if suites.keys() != expected_suites.keys() or any(
        run["counts"].keys() != set(expected_suites[edition]) for edition, run in suites.items()
    ):
        raise ValueError("Gate review omits an expected regression suite")
    paths = [*product_paths, "pyproject.toml", "uv.lock"]
    paths.extend(owner.replace(".", "/") + ".py" for owners in expected_suites.values() for owner in owners)
    if git("diff", "--name-only", report["source_commit"], "--", *paths).strip():
        raise ValueError("The reviewed gate modules, suite files or dependencies differ from the tested revision")
    if verify_artifacts:
        verify_file(root, report["distribution_metadata"])
        for edition, evidence in suites.items():
            verify_file(root, evidence["log"])
            terminal = verify_file(root, evidence["terminal"]).read_text(encoding="utf-8-sig")
            counts = passing_tests_by_suite(verify_file(root, evidence["junit"]), expected_suites[edition])
            if terminal.strip() != "0" or counts != evidence["counts"]:
                raise ValueError(f"Gate regression results differ from the recorded evidence: {edition}")
    return sum(sum(run["counts"].values()) for run in suites.values())
