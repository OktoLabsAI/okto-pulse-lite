"""Bind declarations outside standard pytest to separately verified executions."""

import argparse
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from lite_relocate_sources import transform
from verify_lite_opt_in_qualification import verify as verify_marked
from verify_lite_standard_followups import qualify_reconciled, require, verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit, read_json, reconcile
from verify_lite_test_declarations import digest, git, read_csv, standard_outcomes


def artifact(path: Path) -> dict:
    return {"path": path.as_posix(), "sha256": digest(path)}


def text_digest(path: Path) -> str:
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check_child(root: Path, child: dict) -> None:
    require(child["status"] == "passed" and child["exit_code"] == 0,
            f"Child run did not pass: {child['id']}")
    report_path = verify_file(root, child["report"])
    if child["kind"] == "pytest":
        require(child["role"] in ("core", "community"), f"Unexpected pytest child: {child['id']}")
        counts = Counter(status for result in observe_junit(report_path).values() for status in result)
        require(counts == {"passed": child["counts"]["passed"]} and child["counts"]["other"] == 0,
                f"Unexpected pytest results: {child['id']}")
    else:
        require((child["kind"], child["role"]) == ("vitest", "frontend"), f"Unexpected child kind: {child['id']}")
        raw = read_json(report_path)
        observed_files = {Path(file["name"]).as_posix().split("/frontend/", 1)[-1] for file in raw["testResults"]}
        require(observed_files == set(child["selectors"]), f"Wrong Vitest test files: {child['id']}")
        assertions = [case for file in raw["testResults"] for case in file["assertionResults"]]
        counts = Counter(case["status"] for case in assertions)
        args = child["args"]
        pattern = re.compile(args[args.index("-t") + 1], re.IGNORECASE) if "-t" in args else None
        require(raw["success"] is True and raw["numFailedTests"] == raw["numTodoTests"] == 0
                and counts.keys() <= {"passed", "skipped"} and counts.total() == raw["numTotalTests"]
                and counts["passed"] == raw["numPassedTests"] == child["counts"]["passed"]
                and counts["skipped"] == child["counts"]["other"], f"Unexpected Vitest results: {child['id']}")
        require(all((pattern is None or bool(pattern.search(case["fullName"]))) == (case["status"] == "passed")
                    for case in assertions), f"The Vitest title selection differs: {child['id']}")
    require(child["counts"]["passed"] > 0, f"No tests passed: {child['id']}")


def standalone(root: Path, proof: dict, candidate: str, pinned: str, declarations: dict) -> tuple[dict, dict]:
    inputs = proof["result_files"]
    runs = {phase: read_json(verify_file(root, reference)) for phase, reference in inputs.items()}
    original, replay = runs["initial"], runs["replay"]
    sources = ("tests/acceptance_v043.py", "tests/task_delivery_scenario_runner.py")
    runner = "scripts/run_lite_pinned_acceptance.py"
    runner_source = git(root, "show", f"{candidate}:{runner}").encode("utf-8")
    runner_hashes = {sha256(content).hexdigest() for content in (runner_source, runner_source.replace(b"\n", b"\r\n"))}
    expected = {item["symbol"]: identity for identity, item in declarations.items()
                if item["repository"] == "community" and item["path"] in sources}
    for report in runs.values():
        require(report["candidate"] == candidate and report["baseline"] == pinned and report["stable"] is True
                and report["runner_sha256"] == proof["runner_sha256"] and report["runner_sha256"] in runner_hashes,
                "Standalone acceptance ran against a different source or launcher")
        require(report["installed_opt_in"] == proof["opt_in_fixture_methods"] and set(report["sources"]) == set(sources),
                "The standalone wrapper inventory differs")
        for path, blobs in report["sources"].items():
            before = git(root, "rev-parse", f"{pinned}:{path}").strip()
            after = git(root, "rev-parse", f"{candidate}:{path}").strip()
            require(before == after == blobs["pinned_blob"] == blobs["candidate_blob"], f"Changed wrapper source: {path}")
    for method in original["installed_opt_in"]:
        require(method in expected, f"Unknown installed wrapper: {method}")
        del expected[method]
    replacement = proof["failed_method_reconciliation"]
    replay_method = replacement["method"]
    require(set(original["scenarios"]) == set(expected) and replay["scenarios"].keys() == {replay_method},
            "Standalone wrapper execution selection differs from the source declarations")

    verified = {}
    child_runs = {}
    for phase, report in runs.items():
        children = {item["id"]: item for item in report["runs"]}
        require(len(children) == len(report["runs"]) and set(children) == {
            label for method in report["scenarios"].values() for label in method["runs"]
        }, f"Invalid child run inventory for {phase}")
        child_runs[phase] = children
        for child in children.values():
            verify_file(root, child["log"])
            if phase == "initial" and child["id"] == replacement["initial_group"]:
                require(child["status"] == replacement["initial_status"] == "execution_error" and child["exit_code"] is None,
                        "The original interrupted run differs")
                continue
            check_child(root, child)
        for name, method in report["scenarios"].items():
            require(method["id"] == expected[name] and method["runs"], f"Wrong execution binding for {name}")
            if phase == "initial" and name == replay_method:
                require(method["status"] == "failed" and method["failures"] and replacement["initial_group"] in method["runs"],
                        "The replay does not identify the original failure")
                continue
            require(method["status"] == "passed" and not method["failures"]
                    and all(children[label]["status"] == "passed" for label in method["runs"]),
                    f"No passing child evidence for {name}")
            verified[method["id"]] = {"basis": "standalone_wrapper", "phase": phase, "runs": method["runs"]}

    before = child_runs["initial"][replacement["initial_group"]]
    after = child_runs["replay"][replacement["replacement_group"]]
    require(replacement["replacement_group"] in replay["scenarios"][replay_method]["runs"]
            and all(before[field] == after[field] for field in ("kind", "role", "selectors", "authorized_selector_replacements"))
            and after["counts"] == replacement["replacement_observed"], "The standalone replay changed the selectors")
    require(len(verified) == len(expected) == proof["wrapper_methods"]["qualified"],
            "Standalone acceptance has unresolved declarations")
    return verified, {"candidate": candidate, "inputs": inputs, "installed_opt_in": original["installed_opt_in"]}


def verify_digest_unittests(root: Path, proofs: dict, candidate: str) -> dict:
    result = {}
    for suite, recorded in proofs.items():
        path = verify_file(root, recorded["terminal"])
        terminal = read_json(path)
        require(all(terminal[key] == recorded[key] for key in terminal)
                and terminal["candidate"] == candidate and terminal["exit_code"] == 0
                and terminal["selector"].startswith(suite + "."), f"Invalid digest unittest terminal: {suite}")
        log_ref = {"path": (path.parent / "unittest.log").as_posix(), "sha256": terminal["log_sha256"]}
        log = verify_file(root, log_ref).read_text(encoding="utf-8-sig")
        require(re.search(r"^Ran 1 test in .*s$", log, re.MULTILINE) and log.rstrip().endswith("\nOK"),
                f"No successful unittest termination: {suite}")
        stage_counts = Counter()
        results = {}
        for reference in terminal["summaries"]:
            summary_path = verify_file(root, reference)
            summary = read_json(summary_path)
            require(summary["state"] == "passed" and summary["stages"], f"Digest diagnostic did not pass: {suite}")
            for stage in summary["stages"]:
                expected = stage["expected_count"]
                require(stage["state"] == "passed" and stage["process_state"] == "exited" and stage["exit_code"] == 0
                        and stage["case_count"] > 0 and (expected is None or stage["case_count"] == expected)
                        and all(stage[key] == 0 for key in ("failures", "errors", "skipped", "anonymous_cases")),
                        f"Digest stage did not pass: {suite}/{stage['name']}")
                junit = summary_path.parent / stage["name"] / "results.xml"
                statuses = Counter(status for values in observe_junit(junit).values() for status in values)
                require(statuses == {"passed": stage["case_count"]}, f"Digest stage JUnit differs: {suite}/{stage['name']}")
                stage_counts[stage["name"]] += stage["case_count"]
                results[stage["name"]] = artifact(junit)
        require(stage_counts and stage_counts == recorded["stage_counts"], f"Digest stage populations differ: {suite}")
        identity = f"test_baseline:community:tests/test_digest_reconciliation_acceptance.py#{terminal['selector']}"
        result[identity] = {"basis": "standalone_unittest", "terminal": recorded["terminal"],
                            "log": log_ref, "stage_cases": dict(stage_counts), "stage_junit": results}
    return result


def marked(root: Path, lab: Path, proof: dict, candidate: str) -> dict:
    terminal = verify_file(lab, proof["groups"]["stress"]["captured_replay"]["terminal"])
    current = verify_marked(lab, root / "inventory", terminal)
    require(current["candidate"] == candidate and all(current[key] == proof[key] for key in current),
            "Recomputed marked qualification differs from the published result")
    results = defaultdict(list)
    for name, group in current["groups"].items():
        for node in group["original_outcomes"]:
            edition = "core" if node.startswith("upstream/core/") else "community"
            path, _, selector = node.removeprefix("upstream/core/").partition("::")
            declaration = selector.partition("[")[0].replace("::", ".")
            identity = f"test_baseline:{edition}:{path}#{declaration}"
            results[identity].append({"group": name, "node": node})
    return results


def exact_passes(root: Path, proof: dict, selector: str, names: list[str]) -> None:
    module, name = junit_identity(selector)
    if "[" in name:
        require(names == [name], f"A targeted variant differs from the recorded result: {selector}")
    else:
        require(all(variant.partition("[")[0] == name for variant in names),
                f"An unrelated result was included for {selector}")
    require(names and len(names) == len(set(names)), f"Invalid passing variants for {selector}")
    observed = observe_junit(verify_file(root, proof))
    require(all(observed.get((module, variant)) == ["passed"] for variant in names),
            f"Missing exact passing observations for {selector}")


def pinned_selector(identity: str) -> tuple[str, str]:
    _, edition, declaration = identity.split(":", 2)
    path, _, name = declaration.partition("#")
    return edition, f"{path}::{name.replace('.', '::')}"


def present_standard_variants(root: Path, lab: Path, candidate: str) -> dict:
    snapshot = reconcile(lab)
    require(snapshot["launch"]["candidate"] == candidate, "Replacement standard run differs from the frozen candidate")
    qualification = qualify_reconciled(snapshot, lab, root, root / "inventory/r5-standard-case-followups.json")
    by_selector = defaultdict(list)
    for edition, suite in snapshot["editions"].items():
        manifest = read_json(lab / suite["manifest"]["path"])
        collection = read_json(lab / suite["collection"]["path"])
        verified, groups = standard_outcomes(manifest, collection, suite, qualification["editions"][edition])
        for node, group in sorted(groups.items()):
            by_selector[node.partition("[")[0]].append({"node": node, "group": group, "basis": verified.get(node)})
    return by_selector


def authorized_replacements(root: Path, candidate: str, frozen_variants: dict, outside: set[str], matrix: dict) -> dict:
    inventory = root / "inventory"
    registry = read_json(inventory / "r5-retained-test-replacements.json")
    historical = read_json(inventory / "r5-current-historical-failure-replay.json")
    verified = {}

    def add(identity: str, authority: str, basis: str, cases: list[dict]) -> None:
        decision = matrix[identity]
        require(decision["disposition"] == "MODIFY" and set(authority.split("/")) <= set(decision["authority"].split("/")),
                f"The matrix does not authorize the recorded test replacement: {identity}")
        require(cases, f"Empty replacement for {identity}")
        verified[identity] = {"basis": basis, "authority": authority, "replacement_cases": cases}

    def standard_cases(selector: str) -> list[dict]:
        cases = frozen_variants.get(selector)
        require(cases and all(case["basis"] for case in cases), f"Open frozen variants for {selector}")
        return cases

    recent = registry["current_authorized_replays"]
    for identity in sorted(outside & recent.keys()):
        replay = recent[identity]
        edition, origin = pinned_selector(identity)
        require(replay["baseline_node"] == origin
                and replay[f"baseline_{edition}_commit"] == registry["baseline_commits"][edition],
                f"Focused replay refers to another declaration: {identity}")
        path = replay["replacement_node"].partition("::")[0]
        tested = git(root, "rev-parse", f"{replay['source_commit']}:{path}").strip()
        require(tested == replay["tested_git_blob"], f"Replacement source differs for {identity}")
        artifacts = replay.get("lite", replay)["artifacts"]
        junit = artifacts["junit.xml"]
        exact_passes(root, junit, replay["replacement_node"], replay["passed"])
        verify_file(root, artifacts["pytest.log"])
        add(identity, replay["authority"], "authorized_focused_replay", [{"selector": replay["replacement_node"],
            "variants": replay["passed"], "source_commit": replay["source_commit"], "junit": junit}])

    for identity in sorted((outside - verified.keys()) & historical["declarations"].keys()):
        replay = historical["declarations"][identity]
        edition, origin = pinned_selector(identity)
        require(replay["original_selector"].removeprefix("upstream/core/").partition("[")[0] == origin
                and historical[f"baseline_{edition}"] == registry["baseline_commits"][edition],
                f"Historical replay refers to another declaration: {identity}")
        require(replay["status"] == "passed" and replay["replacement_authority"], f"Invalid historical replay: {identity}")
        cases = []
        for selection in replay["selection"]:
            path = selection["selector"].partition("::")[0]
            tested = git(root, "rev-parse", f"{historical['candidate']}:{path}").strip()
            require(tested == selection["test_blob"], f"Historical replacement source differs for {identity}")
            names = [name for name, status in selection["variants"] if status == "passed"]
            require(len(names) == len(selection["variants"]) and selection["outcomes"] == {"passed": len(names)},
                    f"Unexpected historical outcomes for {identity}")
            run = historical["runs"][selection["run"]]
            exact_passes(root, run["junit"], selection["selector"], names)
            verify_file(root, run["log"])
            cases.append({"selector": selection["selector"], "variants": names, "junit": run["junit"],
                          "source_commit": historical["candidate"]})
        add(identity, replay["replacement_authority"], "authorized_historical_replay", cases)

    reviewed = registry["reclassified_from_keep_to_modify"]
    for identity in sorted((outside - verified.keys()) & reviewed.keys()):
        replacement = reviewed[identity]
        cases = [case for assertion in replacement["replacement_tests"] for case in standard_cases(assertion["source"])]
        add(identity, replacement["authority"], "authorized_standard_counterpart", cases)

    reviewed = read_json(inventory / "r5-pinned-outside-standard-review.json")
    require(reviewed["frozen_commit"] == candidate, "The source review refers to another frozen candidate")
    for edition, pinned in reviewed["baseline_commits"].items():
        require(pinned == git(root, "rev-parse", f"refs/tags/upstream/{edition}/v0.4.3^{{commit}}").strip(),
                f"The {edition} reviewed replacements refer to another baseline")
    for identity, replacement in reviewed["authorized_replacements"].items():
        require(identity in outside - verified.keys(), f"Unexpected or duplicate source review: {identity}")
        _, edition, original = identity.split(":", 2)
        pinned = reviewed["baseline_commits"][edition]
        original_path = original.partition("#")[0]
        replacement_path = replacement["selector"].partition("::")[0]
        require(git(root, "rev-parse", f"{pinned}:{original_path}").strip() == replacement["pinned_test_blob"]
                and git(root, "rev-parse", f"{candidate}:{replacement_path}").strip() == replacement["frozen_test_blob"]
                and replacement["reason"].strip(), f"The reviewed source changed: {identity}")
        add(identity, replacement["authority"], "authorized_standard_counterpart", standard_cases(replacement["selector"]))
    return verified


def non_test_helper(root: Path, candidate: str, frozen_variants: dict) -> dict:
    path = "tests/test_logging.py"
    function = "test_log_filename"
    pinned_tag = "refs/tags/upstream/core/v0.4.3^{commit}"
    sources = [git(root, "show", f"{revision}:{source}") for revision, source in (
        (pinned_tag, path), (candidate, f"upstream/core/{path}"),
    )]
    functions = []
    for source in sources:
        module = ast.parse(source)
        definition, = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == function]
        functions.append(ast.dump(definition))
        require(any(isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and node.value.value is False
                    and [ast.unparse(target) for target in node.targets] == [f"{function}.__test__"] for node in module.body),
                f"The declaration is no longer excluded from pytest: {function}")
    require(functions[0] == functions[1], f"Portable logging helper differs from the tag: {function}")

    caller = "upstream/core/tests/test_log_filename_portability.py"
    selector = f"{caller}::test_parametrized_ids_are_writable_and_distinct"
    caller_source = git(root, "show", f"{candidate}:{caller}")
    require(f"from test_logging import {function} as filename" in caller_source,
            "The portability test does not import the preserved helper")
    cases = frozen_variants.get(selector)
    require(cases and all(case["basis"] for case in cases), "The logging helper was not exercised")
    return {f"test_baseline:core:{path}#{function}": {"basis": "helper_excluded_at_source",
            "function_matches_pinned_ast": True, "exercised_by": cases}}


def installed_historical_journey(root: Path, proof: dict, pinned: str, candidate: str) -> dict:
    evidence = proof.get("installed_lite_journey")
    if evidence is None:
        return {}

    helper = "tests/installed_acceptance_v043.py"
    original = git(root, "show", f"{pinned}:{helper}").encode()
    installed = git(root, "show", f"{candidate}:{helper}").encode()
    require(installed == transform(original), "The installed R6 helper differs from the pinned procedures")
    require(verify_file(root, evidence["exit"]).read_text(encoding="utf-8-sig").strip() == "0",
            "The historical Lite journey did not finish successfully")
    result = read_json(verify_file(root, evidence["result"]))
    archive = proof["historical_fixture_archive"]["lite_copy_upgrade"]
    require(result["state"] == "completed" and result["history_preserved"] is True
            and result["installed"]["runtime"]["wheel_sha256"] == archive["installed_wheel"]["sha256"]
            and result["installed"]["historical_git_targets"] == proof["fixture_targets"],
            "The completed journey is not tied to the audited historical fixture and Lite package")
    issued = result["issued"]
    associations = result["associations"]
    require(issued.keys() == {"a1", "b1", "b_failed", "b2", "a2", "b3"}
            and issued["b_failed"]["status"] == "failed"
            and Counter(item["base"] for item in associations.values()) == {"A": 2, "B": 3}
            and {item["receipt"] for item in associations.values()} == {
                item["receipt"] for key, item in issued.items() if key != "b_failed"},
            "The historical journey did not verify both bases through failure, reset and recovery")
    checkpoints = {
        "initial": (False, False), "a_only": (True, False), "both_initial": (True, True),
        "b_failed": (True, False), "b_fresh_unassociated": (True, False), "both_recovered": (True, True),
        "reset_all": (False, False), "a_fresh_unassociated": (False, False), "a_restored_only": (True, False),
        "b_after_reset_unassociated": (True, False), "both_after_reset": (True, True),
    }
    require(evidence["checkpoints"].keys() == checkpoints.keys(), "A historical checkpoint is missing")
    for name, reference in evidence["checkpoints"].items():
        checkpoint = read_json(verify_file(root, reference))
        a, b = checkpoints[name]
        require(checkpoint["scope"]["edition"] == 3 and checkpoint["card_projections"]
                and checkpoint["expected_verified"] == {"ac:ac_qa_v043": a, "fr:fr_qa_v043": a, "br:br_qa_v043": b},
                f"Unexpected historical checkpoint: {name}")
    require(evidence["human_receipts"].keys() == {"progress", "delivery_report"}, "Missing human submission evidence")
    for action, reference in evidence["human_receipts"].items():
        receipt = read_json(verify_file(root, reference))
        require(receipt["actor_kind"] == "human" and receipt["spec_edition"] == 3 and receipt["action"] == action,
                f"Unexpected historical human submission: {action}")
    return {proof["wrapper"]: {"basis": "installed_historical_journey", "result": evidence["result"],
                               "wheel_sha256": archive["installed_wheel"]["sha256"], "checkpoints": len(checkpoints)}}


def compare(root: Path, lab: Path) -> dict:
    inventory = root / "inventory"
    expected = read_json(inventory / "r5-pinned-pytest-execution.json")
    standard_path = inventory / expected["declaration_results"]["file"]
    require(text_digest(standard_path) == expected["declaration_results"]["sha256"],
            "Standard execution ledger has changed")
    standard = {row["id"]: row for row in read_csv(standard_path)}
    declarations = {row["id"]: row for row in read_csv(inventory / "test_baseline.csv")}
    require(standard.keys() == declarations.keys(), "The declaration inventory differs from the standard execution ledger")
    release_path = inventory / "r5-release-opt-in-replay.json"
    marked_path = inventory / "r5-opt-in-marked-qualification.json"
    historical_path = inventory / "r5-historical-r6-fixture-evidence.json"
    release = read_json(release_path)
    candidate = expected["frozen_commit"]
    tag = git(root, "rev-parse", "refs/tags/upstream/community/v0.4.3^{commit}").strip()
    wrapper, wrapper_proof = standalone(root, release["pinned_acceptance_reconciliation"], candidate, tag, declarations)
    digest_cases = verify_digest_unittests(root, release["native_digest_unittest_rechecks"], candidate)
    historical = installed_historical_journey(root, read_json(historical_path), tag, candidate)
    verified = {**wrapper, **digest_cases, **historical}
    require(len(verified) == len(wrapper) + len(digest_cases) + len(historical), "Duplicate standalone evidence")
    cases = marked(root, lab, read_json(marked_path), candidate)
    outside = {identity for identity, row in standard.items() if row["status"] == "outside_collection"}
    require(verified.keys() <= outside and cases.keys() <= standard.keys() - outside,
            "Supplemental execution evidence points outside its declared selection")
    opt_in = {identity for identity, row in standard.items() if row["status"] == "opt_in_only"}
    require(opt_in <= cases.keys() and all(int(standard[identity]["opt_in_variants"]) == len(nodes)
                                          for identity, nodes in cases.items()),
            "Marked execution is missing a collected variant")
    matrix_path = root / "CHANGE_MATRIX.csv"
    matrix = {row["id"]: row for row in read_csv(matrix_path)}
    frozen_variants = present_standard_variants(root, lab, candidate)
    counterparts = authorized_replacements(root, candidate, frozen_variants, outside - verified.keys(), matrix)
    helpers = non_test_helper(root, candidate, frozen_variants)
    require(helpers.keys() <= outside - verified.keys() - counterparts.keys(), "A helper has a competing execution record")
    pending = outside - verified.keys() - counterparts.keys() - helpers.keys()
    return {
        "scope": "Standalone executions, marked pytest and authorized replacements for pinned Python declarations outside standard pytest. Original standard outcomes remain in the standard execution ledger.",
        "frozen_commit": candidate,
        "inputs": {path.name: text_digest(path) for path in (standard_path, release_path, marked_path, historical_path, matrix_path,
                   inventory / "r5-retained-test-replacements.json", inventory / "r5-current-historical-failure-replay.json",
                   inventory / "r5-pinned-outside-standard-review.json")},
        "standalone_wrapper_execution": wrapper_proof,
        "verified_outside_standard_collection": dict(sorted(verified.items())),
        "authorized_replacements": dict(sorted(counterparts.items())),
        "non_test_helpers": helpers,
        "verified_marked_declarations": dict(sorted(cases.items())),
        "open_outside_standard_collection": sorted(pending),
        "counts": {
            "outside_standard_collection": len(outside), "standalone_declarations_verified": len(verified),
            "opt_in_only_declarations_verified": len(opt_in), "marked_cases_verified": sum(map(len, cases.values())),
            "authorized_replacements_verified": len(counterparts), "open_outside_standard_collection": len(pending),
            "non_test_helpers": len(helpers),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(Path(__file__).resolve().parents[1], args.qualification_directory.resolve())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["counts"]))


if __name__ == "__main__":
    main()
