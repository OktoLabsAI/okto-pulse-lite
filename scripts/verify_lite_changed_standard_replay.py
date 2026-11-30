"""Check a fresh source replay of the changed standard pytest suites."""

from collections import Counter
import json
from pathlib import Path

from lite_baseline_inventory import tree_files
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


def verify_changed_standard_replay(root: Path, historical: dict, replay: dict) -> tuple[dict, set[tuple[str, str]]]:
    def read(proof: dict):
        return json.loads(verify_file(root, proof).read_bytes())

    release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    source = release["lite_source_commit"]
    current, head = tree_files(source), tree_files("HEAD")
    frozen_commit = historical["frozen_commit"]
    versions = {"pytest": "9.1.1", "pytest_asyncio": "1.4.0", "original_stores_used": False}
    recorded = historical["changed_test_files"]

    frozen_nodes = set()
    opt_in = set()
    require(set(replay["frozen_collection"]) == {"core", "community"}, "The frozen changed selection lacks an edition")
    for edition, proof in replay["frozen_collection"].items():
        blobs = {
            path: entry["frozen_test_blob"] for path, entry in recorded.items()
            if entry["frozen_test_blob"] and path.startswith("upstream/core/") == (edition == "core")
        }
        selection = read(proof["selection"])
        require(selection == {
            **versions, "edition": edition, "source_commit": frozen_commit, "selectors": sorted(blobs),
            "test_blobs": blobs, "python": replay["python"],
        }, f"The frozen changed selection differs for {edition}")
        counts = Counter()
        for case in read(proof["collection"]):
            node = case["node"]
            path = node.partition("::")[0]
            marked = bool({"e2e", "stress"}.intersection(case["markers"]))
            require(path in blobs and case["opt_in"] is marked and node not in frozen_nodes and node not in opt_in,
                    f"Unexpected frozen changed test: {node}")
            if marked:
                opt_in.add(node)
            else:
                frozen_nodes.add(node)
                counts[path] += 1
        require(all(counts[path] == recorded[path]["frozen_standard_variants"] for path in blobs),
                f"The frozen standard count differs for {edition}")
        require(read(proof["terminal"]) == {"exit_code": 0}, f"The frozen {edition} collection failed")
        verify_file(root, proof["log"])
    require(opt_in == set(historical["frozen_opt_in_variants"]), "The frozen installed opt-in selection differs")
    verify_file(root, replay["collection_runner"])

    replayed = {}
    current_nodes = frozen_nodes | {variant["node"] for variant in historical["current_only_variants"]}
    require(replay["runs"].keys() == historical["runs"].keys(), "The changed standard replay has incomplete groups")
    for label, run in historical["runs"].items():
        proof = replay["runs"][label]
        paths = run["files"]
        require(all(current[path] == head[path] for path in paths), f"Changed test sources are stale for {label}")
        expected = {junit_identity(node): ["passed"] for node in current_nodes if node.partition("::")[0] in paths}
        selection = read(proof["selection"])
        if label != "core-boundaries":
            require(selection.pop("python") == replay["python"], f"The changed test interpreter differs for {label}")
        require(selection == {
            **versions, "source_commit": source, "selectors": paths,
            "test_blobs": {path: current[path][1] for path in paths},
            "marker_expression": historical["marker_expression"],
        }, f"The changed standard selection differs for {label}")
        outcomes = observe_junit(verify_file(root, proof["junit"]))
        require(outcomes == expected and len(outcomes) == sum(run["outcomes"].values()),
                f"The changed standard replay outcomes differ for {label}")
        require(read(proof["terminal"]) == {"exit_code": 0}, f"The changed standard replay failed for {label}")
        verify_file(root, proof["log"])
        replayed[label] = outcomes
    verify_file(root, replay["runner"])
    return replayed, {junit_identity(node) for node in frozen_nodes}


def verify_installed_delivery_replay(root: Path, original: dict, replay: dict) -> dict:
    def read(proof: dict) -> dict:
        return json.loads(verify_file(root, proof).read_bytes())

    release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    kg = json.loads((root / "inventory/r5-kg-health-parity-probe-verification.json").read_bytes())
    package = read(kg["qualified_replay"]["installed"]["observations"])["package"]
    wheel = release["lite_wheel"]
    source = release["lite_source_commit"]
    node = original["node"]
    paths = (
        node.partition("::")[0],
        "frontend/playwright.installed-delivery.config.ts",
        "frontend/tests/e2e/installed-delivery.spec.ts",
    )
    source_files, head = tree_files(source), tree_files("HEAD")
    require(all(source_files[path] == head[path] for path in paths), "The installed Delivery test sources changed")
    verify_file(root, wheel)
    fixture = replay["fixture"]
    verify_file(root, fixture)
    require(read(replay["selection"]) == {
        "source_commit": source, "wheel": wheel, "fixture_sha256": fixture["sha256"],
        "test_blobs": {path: source_files[path][1] for path in paths},
        "original_stores_used": False, "node": node,
    }, "The installed Delivery selection has incorrect provenance")
    raw = read(replay["result"])
    require(all(raw.get(key) == value for key, value in {
        "wheel_provenance": package, "served_entrypoint_matches_wheel": True, "browser_returncode": 0,
        "prior_records_preserved": 4, "new_records": 1, "fixture_sha256": fixture["sha256"],
        "recorded_actor": "local-user",
    }.items()), "The installed Delivery replay disagrees with the expected evidence ledger")
    observations = observe_junit(verify_file(root, replay["junit"]))
    browser = observe_junit(verify_file(root, replay["browser_junit"]))
    require(observations == {junit_identity(node): ["passed"]} and browser == {
        ("installed-delivery.spec.ts", name): ["passed"] for name in original["browser_cases"]
    }, "The installed Delivery results differ from the original case selection")
    require(read(replay["terminal"]) == {"exit_code": 0}, "The installed Delivery replay process failed")
    for artifact in ("test_log", "browser_log", "runner"):
        verify_file(root, replay[artifact])
    return observations
