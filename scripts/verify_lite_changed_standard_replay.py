"""Check a fresh source replay of the changed standard pytest suites."""

from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from lite_baseline_inventory import tree_files
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit
from verify_lite_wheel import verify_wheel_archive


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

    if "wheel" in replay:
        release = json.loads((root / "inventory/r5-final-runtime-file-deltas.json").read_bytes())
        source = release["product_source"]
        wheel = replay["wheel"]
        require(wheel["sha256"] == release["wheel_sha256"], "The Delivery replay used a different release wheel")
        with ZipFile(verify_file(root, wheel)) as archive:
            package = verify_wheel_archive(archive, root)
            record = package.pop("record_path")
            package["installed_member_count"] = sum(
                not entry.is_dir() and entry.filename != record for entry in archive.infolist()
            )
        package["wheel_sha256"] = wheel["sha256"]
        verify_delivery_fixture_generation(root, replay["fixture_generation"])
    else:
        release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
        kg = json.loads((root / "inventory/r5-kg-health-parity-probe-verification.json").read_bytes())
        package = read(kg["qualified_replay"]["installed"]["observations"])["package"]
        wheel = release["lite_wheel"]
        source = release["lite_source_commit"]
        verify_file(root, wheel)
        verify_file(root, replay["runner"])
    node = original["node"]
    paths = (
        node.partition("::")[0],
        "frontend/playwright.installed-delivery.config.ts",
        "frontend/tests/e2e/installed-delivery.spec.ts",
    )
    source_files, head = tree_files(source), tree_files("HEAD")
    require(all(source_files[path] == head[path] for path in paths), "The installed Delivery test sources changed")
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
    for artifact in ("test_log", "browser_log"):
        verify_file(root, replay[artifact])
    return observations


def verify_delivery_fixture_generation(root: Path, generation: dict) -> None:
    path = "tests/test_native_verification_context.py"
    node = f"{path}::test_inherited_br_promoted_ir_and_partial_work_remain_distinct[native_schema]"
    require(generation["test_blob"] == tree_files("HEAD")[path][1],
            "The native Delivery fixture test changed")
    require(observe_junit(verify_file(root, generation["junit"])) == {junit_identity(node): ["passed"]},
            "The native Delivery fixture did not pass")
    browser = observe_junit(verify_file(root, generation["browser_junit"]))
    require(browser == {
        ("delivery-evidence.spec.ts", "native partial proof stays blocked in the read-only Spec rollup"): ["passed"],
        ("delivery-evidence.spec.ts", "records authentic proof through the Card endpoint and reads it in the native interface"): ["passed"],
    }, "The native Delivery fixture browser cases differ")
    proof = json.loads(verify_file(root, generation["result"]).read_bytes())
    require(proof["records"] == 4 and proof["delivery_gate"] == "blocked" and proof["replayed"] is True,
            "The native Delivery fixture did not preserve the four expected records")
