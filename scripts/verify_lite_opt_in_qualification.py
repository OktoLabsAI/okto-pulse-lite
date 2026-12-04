"""Reconcile the marked R5 collection with its exact JUnit and stress evidence."""

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath

from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import evidence, expected_shards, junit_identity, observe_junit, read_json


GROUPS = {
    "test_kg_ci_destructive_release.py": ("core", "stress", "stress"),
    "test_kg_pipeline_e2e.py": ("core", "e2e", "pipeline"),
    "test_code_traceability_kg_rebuild_e2e.py": ("community", "e2e", "traceability"),
    "test_code_traceability_transport_parity.py": ("community", "e2e", "traceability"),
    "test_global_discovery_recovery_installed_e2e.py": ("community", "e2e", "recovery"),
    "test_installed_delivery_browser.py": ("community", "e2e", "browser"),
    "test_release_artifact_gate.py": ("community", "e2e", "artifact"),
    "test_skm_spec_dependency_postgresql.py": ("community", "e2e", "postgresql"),
}
CHAOS_MODES = {
    "memory_pressure", "sigkill_during_write", "oom_during_write",
    "restart_during_consolidation", "tick_consolidation_rebuild_concurrency",
}


def marked_selection(lab: Path, census: dict, candidate: str) -> tuple[dict, dict]:
    inputs = {}
    groups = {}
    for edition, frozen in census["editions"].items():
        manifest_path = verify_file(lab, frozen["manifest"])
        collection_path = verify_file(lab, frozen["collection"])
        manifest = read_json(manifest_path)
        require((manifest["edition"], manifest["candidate"]) == (edition, candidate),
                f"Unexpected candidate in {edition} marked test selection")
        expected_shards(read_json(collection_path), manifest)
        for case in manifest["opt_in_cases"]:
            node = case["node"]
            expected_edition, marker, group = GROUPS[PurePosixPath(node.partition("::")[0]).name]
            require((edition, case["opt_in"]) == (expected_edition, [marker]), f"Unexpected marker on {node}")
            groups.setdefault(group, []).append(node)
        inputs[edition] = {"manifest": frozen["manifest"], "collection": frozen["collection"]}
    return groups, inputs


def outcomes(lab: Path, proof: dict, nodes: list[str]) -> dict:
    observations = observe_junit(verify_file(lab, proof))
    expected = {junit_identity(node) for node in nodes}
    require(len(expected) == len(nodes) and observations.keys() == expected,
            f"Marked selectors differ from {proof['path']}")
    require(all(len(result) == 1 for result in observations.values()), f"Repeated results in {proof['path']}")
    return {node: observations[junit_identity(node)][0] for node in nodes}


def installed_recovery(lab: Path, release: dict, launch: dict, nodes: list[str]) -> dict:
    original = release["installed_recovery_external"]
    replay = release["installed_recovery_hard_kill_recheck"]
    for run in (original, replay):
        require(run["candidate"] == launch["candidate"] and run["sha256_lite"] == launch["wheel_sha256"]
                and run["offline_install"], "Recovery evidence targets another artifact or install mode")
    require(original["sha256_grafx"] == replay["sha256_grafx"], "Recovery replay changed the Grafx artifact")
    proof = {"path": original["junit_path"], "sha256": original["xml_sha256"]}
    observation = outcomes(lab, proof, nodes)
    node, = [node for node, status in observation.items() if status != "passed"]
    require(node.endswith("::" + replay["case"]) and observation[node] == "failure"
            and original["exit_code"] == 1 and replay["exit_code"] == 0,
            "Recovery replay does not identify the original failed selector")
    guard = replay["fixture_path_guard"]
    require(f"assert '{guard}' in" in verify_file(lab, proof).read_text(encoding="utf-8"),
            "Original recovery failure does not match the fixture path assertion")
    replay_proof = {"path": replay["junit_path"], "sha256": replay["xml_sha256"]}
    require(outcomes(lab, replay_proof, [node]) == {node: "passed"}, "Recovery selector failed its replay")
    for run in (original, replay):
        verify_file(lab, {"path": Path(run["junit_path"]).with_suffix(".log").as_posix(), "sha256": run["log_sha256"]})
    return {"original_junit": proof, "original_outcomes": observation,
            "fixture_path_replay": {"node": node, "outcome": "passed", "junit": replay_proof, "required_path_marker": guard}}


def stress_evidence(lab: Path, terminal: Path, launch: dict, nodes: list[str]) -> dict:
    run = read_json(terminal)
    require(run["candidate"] == launch["candidate"] and run["wheel_sha256"] == launch["wheel_sha256"]
            and [run["node"]] == nodes and run["exit_code"] == 0, "Stress replay targets another run")
    require(outcomes(lab, run["junit"], nodes) == {run["node"]: "passed"}, "Stress replay did not pass")
    verify_file(lab, run["log"])
    artifact = read_json(verify_file(lab, run["stress_evidence"]))
    iterations = artifact["iterations_per_mode"]
    require(artifact["profile"] == "ci_destructive" and artifact["passed"] is True
            and artifact["per_mode_complete"] is True and artifact["below_ci_floor"] is False
            and artifact["iterations_completed"] == 1000 and iterations.keys() == CHAOS_MODES
            and all(type(count) is int and count > 0 for count in iterations.values()) and sum(iterations.values()) == 1000,
            "Stress evidence does not account for all release iterations")
    require(all(artifact["counters"][name] == 0 for name in (
        "corruption_detected", "wal_truncated", "orphaned_lock", "purge_without_quarantine",
    )), "Stress invariant checks failed")
    return {"terminal": evidence(lab, terminal), "junit": run["junit"], "raw_evidence": run["stress_evidence"],
            "iterations_per_mode": iterations, "counters": artifact["counters"]}


def verify(lab: Path, inventory: Path, stress_terminal: Path) -> dict:
    launch = read_json(lab / "launch.json")
    for file, key in (("qualification.py", "runner_sha256"), ("r5qa_collection.py", "collection_plugin_sha256")):
        verify_file(lab, {"path": file, "sha256": launch[key]})
    census = read_json(inventory / "r5-current-pytest-collection-census.json")
    cross_surface = read_json(inventory / "r5-release-cross-surface-replay.json")
    release = read_json(inventory / "r5-release-opt-in-replay.json")
    for report in (cross_surface, release):
        require(report["candidate"] == launch["candidate"] and report["wheel"]["wheel_sha256"] == launch["wheel_sha256"],
                "Opt-in evidence targets another frozen artifact")
    groups, inputs = marked_selection(lab, census, launch["candidate"])
    browser = release["installed_browser_delivery"]
    proofs = {name: value["junit"] for name, value in cross_surface["independent_opt_in_results"].items()}
    proofs.update({
        "browser": browser["pytest"]["junit"],
        "artifact": release["installed_release_artifact"]["junit"]["junit"],
        "postgresql": release["postgresql_isolation"]["junit"]["junit"],
    })
    result = {}
    for name, proof in proofs.items():
        selected = outcomes(lab, proof, groups[name])
        require(set(selected.values()) == {"passed"}, f"Unqualified opt-in group {name}")
        result[name] = {"original_junit": proof, "original_outcomes": selected}
    for name in ("pipeline", "traceability"):
        terminal = lab / "opt-in" / f"{name}-terminal.json"
        run = read_json(terminal)
        require(run["candidate"] == launch["candidate"] and run["exit_code"] == 0
                and run["passed"] == len(groups[name]) and sorted(run["selected"]) == sorted(groups[name])
                and run["junit_sha256"] == proofs[name]["sha256"], f"Original {name} run does not match the collection")
        result[name]["original_terminal"] = evidence(lab, terminal)
    browser_xml = verify_file(lab, browser["playwright_chromium"]["junit"])
    require(observe_junit(browser_xml) == {(browser["playwright_chromium"]["suite"],
            browser["playwright_chromium"]["case"]): ["passed"]}, "The nested installed browser case did not match")
    result["browser"]["playwright_junit"] = browser["playwright_chromium"]["junit"]
    result["recovery"] = installed_recovery(lab, release, launch, groups["recovery"])
    result["stress"]["captured_replay"] = stress_evidence(lab, stress_terminal, launch, groups["stress"])
    require(result.keys() == groups.keys(), "Some marked selectors have no verified artifacts")
    original_counts = Counter(status for group in result.values() for status in group["original_outcomes"].values())
    return {"candidate": launch["candidate"], "wheel_sha256": launch["wheel_sha256"], "evidence_root": lab.as_posix(),
            "selection_inputs": inputs, "original_outcomes": dict(original_counts),
            "verified_marked_cases": sum(map(len, groups.values())), "groups": result}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--stress-terminal", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inventory = Path(__file__).resolve().parents[1] / "inventory"
    report = verify(args.qualification_directory.resolve(), inventory, args.stress_terminal.resolve())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Verified evidence for {report['verified_marked_cases']} marked cases")


if __name__ == "__main__":
    main()
