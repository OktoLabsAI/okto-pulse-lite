"""Validate the source and reports for gate regression suites."""

from collections import Counter

from lite_baseline_inventory import git
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit, read_json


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
        if replay := report.get("test_replay"):
            installation = read_json(verify_file(root, replay["installation"]))
            release = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
            wheel = installation["wheel"]
            if (replay["runner"] != "scripts/replay_lite_gate_reviews.py"
                    or installation["source_commit"] != release["lite_source_commit"]
                    or installation["original_stores_used"] is not False
                    or {key: wheel[key] for key in ("path", "sha256")} != release["lite_wheel"]
                    or wheel["members"] <= 0
                    or git("diff", "--name-only", installation["source_commit"], "--", *paths).strip()):
                raise ValueError("Gate review replay differs from the qualified source or distribution")
            verify_file(root, release["lite_wheel"])
        for edition, evidence in suites.items():
            if replay:
                selection = read_json(verify_file(root, evidence["selection"]))
                selectors = sorted(owner.replace(".", "/") + ".py" for owner in expected_suites[edition])
                if selection != {"review": replay["review"], "group": edition, "selectors": selectors}:
                    raise ValueError(f"Gate review selected different files: {edition}")
            verify_file(root, evidence["log"])
            terminal = verify_file(root, evidence["terminal"]).read_text(encoding="utf-8-sig")
            counts = passing_tests_by_suite(verify_file(root, evidence["junit"]), expected_suites[edition])
            if terminal.strip() != "0" or counts != evidence["counts"]:
                raise ValueError(f"Gate regression results differ from the recorded evidence: {edition}")
    return sum(sum(run["counts"].values()) for run in suites.values())
