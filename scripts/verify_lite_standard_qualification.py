"""Reconcile terminal JUnit reports with the frozen R5 standard test collection."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import file_digest
import json
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree


EDITION_NAMES = ("core", "community")
OUTCOMES = ("error", "failure", "skipped", "passed")


def read_json(path: Path):
    return json.loads(path.read_bytes())


def evidence(lab: Path, path: Path) -> dict:
    path = path.resolve()
    with path.open("rb") as stream:
        sha256 = file_digest(stream, "sha256").hexdigest()
    return {"path": path.relative_to(lab).as_posix(), "sha256": sha256}


def junit_identity(node_id: str) -> tuple[str, str]:
    path, _, selector = node_id.partition("::")
    name, bracket, parameter = selector.partition("[")
    *owners, function = name.split("::")
    module = ".".join(PurePosixPath(path).with_suffix("").parts)
    return ".".join((module, *owners)), function + bracket + parameter


def expected_shards(collection: list[dict], manifest: dict) -> list[dict]:
    by_file = defaultdict(dict)
    standard_ids = {row["node"] for row in collection if not row["opt_in"]}
    if len(standard_ids) + len(manifest["opt_in_cases"]) != len(collection):
        raise ValueError("Collection includes duplicate or unclassified cases")
    if [row for row in collection if row["opt_in"]] != manifest["opt_in_cases"]:
        raise ValueError("Opt-in selection differs from the frozen collection")
    for node_id in sorted(standard_ids):
        by_file[node_id.partition("::")[0]][junit_identity(node_id)] = node_id

    seen_files = set()
    expected = []
    for shard in manifest["shards"]:
        files = shard["files"]
        if seen_files.intersection(files) or len(files) != len(set(files)):
            raise ValueError("A test file belongs to more than one standard shard")
        seen_files.update(files)
        identities = {key: node for file in files for key, node in by_file[file].items()}
        if len(identities) != shard["expected"]:
            raise ValueError(f"Collection does not match the shard plan for {files[0]}")
        expected.append(identities)
    if seen_files != by_file.keys() or sum(map(len, expected)) != len(standard_ids):
        raise ValueError("The shards do not partition the frozen standard cases")
    if len(standard_ids) != manifest["standard_cases"]:
        raise ValueError("The manifest standard count differs from collection")
    return expected


def observe_junit(path: Path) -> dict:
    cases = defaultdict(list)
    for case in ElementTree.parse(path).getroot().iter("testcase"):
        key = (case.get("classname", ""), case.attrib["name"])
        outcome = next((kind for kind in OUTCOMES if case.find(kind) is not None), "passed")
        cases[key].append(outcome)
    return dict(cases)


def reconcile_cases(expected: dict, observations: dict) -> dict:
    found = expected.keys() & observations.keys()
    outcomes = {
        expected[key]: min(observations[key], key=OUTCOMES.index)
        for key in sorted(found)
    }
    return {
        "recorded_cases": len(found),
        "case_outcomes": dict(Counter(outcomes.values())),
        "nonpassing_cases": {node: outcome for node, outcome in outcomes.items() if outcome != "passed"},
        "missing_cases": [expected[key] for key in sorted(expected.keys() - observations.keys())],
        "unexpected_cases": [list(key) for key in sorted(observations.keys() - expected.keys())],
        "repeated_observations": {
            expected[key]: observations[key] for key in sorted(found) if len(observations[key]) > 1
        },
    }


def read_run(lab: Path, terminal: Path, expected: dict) -> dict:
    run = read_json(terminal)
    if run["expected"] != len(expected):
        raise ValueError(f"Unexpected selected case count in {terminal}")
    for artifact in run["artifacts"].values():
        if evidence(lab, lab / artifact["path"]) != artifact:
            raise ValueError(f"Report artifact no longer matches {terminal}")
    ref = run["artifacts"].get("junit")
    observations = observe_junit(lab / ref["path"]) if ref else {}
    if Counter(run["counts"]) != Counter(result for results in observations.values() for result in results):
        raise ValueError(f"JUnit outcomes differ from {terminal}")
    return {
        "exit_code": run["exit_code"],
        "expected_cases": len(expected),
        "terminal": evidence(lab, terminal),
        "artifacts": run["artifacts"],
        **reconcile_cases(expected, observations),
    }


def complete_selection(report: dict) -> bool:
    return report["exit_code"] in (0, 1) and not (
        report["unexpected_cases"] or report["missing_cases"] or report["repeated_observations"]
    )


def qualified(report: dict) -> bool:
    return (
        complete_selection(report)
        and report["exit_code"] == 0
        and report["case_outcomes"].get("passed", 0) == report["expected_cases"]
    )


def read_replay(lab: Path, folder: Path, launch: dict, group: dict, expected: dict, original: dict) -> dict:
    requested = read_json(folder / "input.json")
    edition, number = requested["edition"], requested["shard"]
    if (
        edition != folder.name or requested["frozen_checkout"] != launch["candidate"]
        or requested["runner_sha256"] != launch["runner_sha256"] or requested["selection"] != group
        or requested["collection_manifest_sha256"] != evidence(lab, lab / edition / "manifest.json")["sha256"]
        or requested["prior_log_sha256"] != original["artifacts"]["log"]["sha256"]
        or requested["prior_junit_sha256"] != original["artifacts"]["junit"]["sha256"]
    ):
        raise ValueError(f"Disk-full replay inputs do not match the standard group in {folder}")
    terminal = folder / f"{number:03}-terminal.json"
    result = {"input": evidence(lab, folder / "input.json")}
    if terminal.is_file():
        result["result"] = read_run(lab, terminal, expected)
    return result


def reconcile_edition(lab: Path, edition: str, launch: dict) -> dict:
    home = lab / edition
    collection_path, manifest_path = home / "collection.json", home / "manifest.json"
    manifest = read_json(manifest_path)
    if manifest["candidate"] != launch["candidate"] or manifest["edition"] != edition:
        raise ValueError(f"Standard manifest does not match the frozen {edition} run")
    expected = expected_shards(read_json(collection_path), manifest)
    replay_folder = lab / "standard-disk-full-replay" / edition
    replay_input = replay_folder / "input.json"
    replay_number = read_json(replay_input)["shard"] if replay_input.is_file() else None
    groups = {}
    totals = Counter()
    for index, cases in enumerate(expected, 1):
        label = f"{index:03}"
        terminal = home / f"{label}-terminal.json"
        if not terminal.is_file():
            continue
        original = read_run(lab, terminal, cases)
        selected, outcome_source = original, "original"
        entry = {"original": original}
        if replay_number == index:
            replay = read_replay(lab, replay_folder, launch, manifest["shards"][index - 1], cases, original)
            entry["disk_full_replay"] = replay
            # A complete replay supersedes the disk-full observations even
            # when it reveals other failures. Keep the original as provenance.
            if "result" in replay and complete_selection(replay["result"]):
                selected, outcome_source = replay["result"], "disk_full_replay"
        entry["case_outcome_source"] = outcome_source
        entry["qualified_by"] = outcome_source if qualified(selected) else None
        totals.update(selected["case_outcomes"])
        groups[label] = entry
    return {
        "collection": evidence(lab, collection_path),
        "manifest": evidence(lab, manifest_path),
        "expected_groups": len(expected),
        "terminal_groups": len(groups),
        "expected_standard_cases": manifest["standard_cases"],
        "opt_in_cases": len(manifest["opt_in_cases"]),
        "observed_case_outcomes": dict(totals),
        "unqualified_terminal_groups": [label for label, entry in groups.items() if entry["qualified_by"] is None],
        "groups": groups,
    }


def reconcile(lab: Path) -> dict:
    lab = lab.resolve()
    launch = read_json(lab / "launch.json")
    for name, key in (("qualification.py", "runner_sha256"), ("r5qa_collection.py", "collection_plugin_sha256")):
        if evidence(lab, lab / name)["sha256"] != launch[key]:
            raise ValueError(f"{name} differs from the frozen qualification launcher")
    return {
        "scope": "Terminal standard groups in the frozen qualification. Opt-in cases have independent evidence.",
        "evidence_root": lab.as_posix(),
        "launch": launch,
        "editions": {name: reconcile_edition(lab, name, launch) for name in EDITION_NAMES},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = reconcile(args.qualification_directory)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({edition: {key: value for key, value in data.items() if key != "groups"}
                      for edition, data in report["editions"].items()}))


if __name__ == "__main__":
    main()
