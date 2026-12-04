"""Identify pinned test declarations in the completed R5 Pytest checkpoints."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import file_digest, sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import ROOT, git, tree_files, write_csv, write_json
from verify_lite_file_delta import read_blobs


INVENTORY = ROOT / "inventory"
CORE_EVIDENCE = "r5-core-and-opt-in-qualification.json"
COMMUNITY_EVIDENCE = "r5-community-sharded-qualification.json"
RESULTS_FILE = "r5-retained-pytest-results.csv"
SUMMARY_FILE = "r5-retained-pytest-execution.json"
RECHECK_RESULTS_FILE = "r5-retained-pytest-rechecks.csv"
RECHECK_SUMMARY_FILE = "r5-retained-pytest-rechecks.json"
OUTCOMES = ("passed", "failures", "errors", "skipped")
CASE_OUTCOMES = {"failure": "failures", "error": "errors", "skipped": "skipped"}


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verified_sha256(path: Path, expected: str) -> str:
    actual = checksum(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}")
    return actual


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def xml_cases(path: Path, expected: dict) -> list[tuple[str, str, str]]:
    cases = []
    for case in ElementTree.parse(path).iter("testcase"):
        results = {CASE_OUTCOMES[child.tag] for child in case if child.tag in CASE_OUTCOMES}
        if len(results) > 1:
            raise ValueError(f"Conflicting outcomes in one JUnit record in {path}")
        outcome = next(iter(results), "passed")
        cases.append((case.attrib["classname"], case.attrib["name"], outcome))
    totals = Counter(outcome for _, _, outcome in cases)
    measured = {"tests": len(cases), **{name: totals[name] for name in OUTCOMES}}
    recorded = {name: expected[name] for name in ("tests", "failures", "errors", "skipped")}
    nonpassing = sum(recorded[name] for name in OUTCOMES[1:])
    recorded["passed"] = expected.get("passed", recorded["tests"] - nonpassing)
    if measured != recorded:
        raise ValueError(f"JUnit results disagree with the recorded totals in {path}")
    return cases


def pinned_declarations(path: Path) -> dict[tuple[str, str, str], tuple[str, str]]:
    declarations = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            edition = row["repository"]
            test_file = f"upstream/core/{row['path']}" if edition == "core" else row["path"]
            containing_class, _, name = row["symbol"].rpartition(".")
            modules = test_file.removesuffix(".py").replace("/", ".")
            owner = f"{modules}.{containing_class}" if containing_class else modules
            key = (edition, owner, name)
            if key in declarations:
                raise ValueError(f"Ambiguous test declaration: {key}")
            declarations[key] = (row["id"], test_file)
    return declarations


def core_input(junit: Path) -> tuple[str, dict, list[tuple[str, str, str]]]:
    frozen = read_json(INVENTORY / CORE_EVIDENCE)["frozen_broad_core"]
    return "core", {
        "edition": "core",
        "checkpoint": f"inventory/{CORE_EVIDENCE}",
        "source_commit": frozen["source_commit"],
        "marker_expression": frozen["marker_expression"],
        "junit_sha256": verified_sha256(junit, frozen["junit_sha256"]),
    }, xml_cases(junit, frozen["results"])


def community_inputs(directory: Path):
    frozen = read_json(INVENTORY / COMMUNITY_EVIDENCE)["corrected_shard_run"]
    manifest_path = directory / "manifest.json"
    manifest_hash = verified_sha256(manifest_path, frozen["manifest_sha256"])
    manifest = read_json(manifest_path)
    for field in ("source_commit", "wheel_source_commit", "wheel_sha256", "selected_cases", "selected_files"):
        if manifest[field] != frozen[field]:
            raise ValueError(f"Community shard manifest disagrees with the tracked {field}")
    if manifest["markers"] != frozen["marker_expression"]:
        raise ValueError("Community shard marker expression differs")

    events_path = directory / "events.jsonl"
    events_hash = verified_sha256(events_path, frozen["completed_shard_results"]["terminal_events"]["sha256"])
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    if events[-1]["event"] != "run_finished":
        raise ValueError("Community shard supervisor has no terminal event")
    finished = {event["shard"]: event for event in events if event["event"] == "shard_finished"}
    recorded = {
        value["shard"]: value for value in frozen.values()
        if isinstance(value, dict) and value.get("event") == "shard_finished"
    } | frozen["groups_twenty_four_to_thirty_three"]
    shard_ids = {f"{index:02}" for index in range(1, len(manifest["shards"]) + 1)}
    if finished.keys() != shard_ids or recorded.keys() != shard_ids or len(shard_ids) != frozen["shards"]:
        raise ValueError("Missing or unexpected Community shards")

    for index, part in enumerate(manifest["shards"], 1):
        shard = f"{index:02}"
        metadata = finished[shard]
        expected = recorded[shard]
        for field in ("junit_sha256", "results", "expected", "exit"):
            if metadata[field] != expected[field]:
                raise ValueError(f"Community shard {shard} disagrees with the tracked {field}")
        if part["expected"] != expected["expected"]:
            raise ValueError(f"Community shard {shard} disagrees with the selected record count")
        junit = directory / f"{shard}.xml"
        yield f"community-{shard}", {
            "edition": "community",
            "checkpoint": f"inventory/{COMMUNITY_EVIDENCE}",
            "source_commit": manifest["source_commit"],
            "wheel_source_commit": manifest["wheel_source_commit"],
            "wheel_sha256": manifest["wheel_sha256"],
            "marker_expression": manifest["markers"],
            "manifest_sha256": manifest_hash,
            "terminal_events_sha256": events_hash,
            "junit_sha256": verified_sha256(junit, metadata["junit_sha256"]),
        }, xml_cases(junit, metadata["results"]), set(part["files"])


def index_results(core_junit: Path, community_directory: Path, candidate: str, output_dir: Path) -> dict:
    candidate_commit = git("rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}").decode().strip()
    candidate_files = tree_files(candidate_commit)
    declarations = pinned_declarations(INVENTORY / "test_baseline.csv")
    core_id, core_run, core_cases = core_input(core_junit)
    runs = [(core_id, core_run, core_cases, None), *community_inputs(community_directory)]
    source_files = {commit: tree_files(commit) for commit in {run["source_commit"] for _, run, _, _ in runs}}
    grouped = {}
    counts_by_run = {}
    for run_id, run, cases, selection in runs:
        totals = Counter(outcome for _, _, outcome in cases)
        unmatched = Counter()
        recorded_files = source_files[run["source_commit"]]
        for classname, node_name, outcome in cases:
            key = (run["edition"], classname, node_name.partition("[")[0])
            declaration = declarations.get(key)
            if declaration is None:
                unmatched[outcome] += 1
                continue
            identity, path = declaration
            if path not in recorded_files or (selection is not None and path not in selection):
                raise ValueError(f"JUnit test {identity} falls outside the recorded source selection for {run_id}")
            blob = recorded_files[path][1]
            row = grouped.setdefault(identity, {
                "id": identity, "run_id": run_id, "tested_git_blob": blob,
                "same_test_source_at_candidate": str(candidate_files.get(path, (None, None))[1] == blob).lower(),
                **dict.fromkeys(OUTCOMES, 0),
            })
            if row["run_id"] != run_id:
                raise ValueError(f"Test declaration {identity} appears in multiple shards")
            row[outcome] += 1
        counts_by_run[run_id] = {
            **run, "junit_records": len(cases),
            "outcomes": {name: totals[name] for name in OUTCOMES},
            "outside_pinned_declarations": {name: unmatched[name] for name in OUTCOMES},
        }

    rows = sorted(grouped.values(), key=lambda row: row["id"])
    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / RESULTS_FILE
    write_csv(results_path, " ".join(rows[0]), rows)
    edition_counts = {}
    for edition in ("core", "community"):
        edition_rows = [row for row in rows if row["id"].startswith(f"test_baseline:{edition}:")]
        passing = [row for row in edition_rows if all(row[name] == 0 for name in OUTCOMES[1:])]
        edition_counts[edition] = {
            "pinned_declarations": sum(key[0] == edition for key in declarations),
            "declarations_with_results": len(edition_rows),
            "declarations_with_only_passed_records": len(passing),
            "linkable_declarations": sum(row["same_test_source_at_candidate"] == "true" for row in passing),
        }
    summary = {
        "candidate_for_test_source_comparison": candidate_commit,
        "results_file": RESULTS_FILE, "results_sha256": checksum(results_path),
        "editions": edition_counts, "runs": counts_by_run,
        "scope": (
            "Historical execution under each recorded revision, wheel and marker selection. "
            "Links cover declarations whose observed records all passed and whose Git test file matches the candidate. "
            "Application and release qualification require their own evidence."
        ),
    }
    write_json(output_dir / SUMMARY_FILE, summary)
    return summary


def recheck_identity(node: str) -> tuple[str, str]:
    declaration, bracket, parameter = node.partition("[")
    path, *containers, name = declaration.split("::")
    module = path.removesuffix(".py").replace("/", ".")
    return ".".join([module, *containers]), name + bracket + parameter


def index_rechecks(directories: list[Path], candidate: str, output_dir: Path) -> dict:
    candidate_commit = git("rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}").decode().strip()
    candidate_files = tree_files(candidate_commit)
    declarations = pinned_declarations(INVENTORY / "test_baseline.csv")
    rows = {}
    runs = {}
    for directory in directories:
        run_id = directory.name
        if run_id in runs:
            raise ValueError(f"Duplicate recheck run: {run_id}")
        artifacts = {
            name: directory / f"{name}.{suffix}"
            for name, suffix in (("selection", "json"), ("collected", "json"), ("exit", "json"),
                                 ("junit", "xml"), ("pytest", "log"))
        }
        plan = read_json(artifacts["selection"])
        edition, source_commit = plan["edition"], plan["source_commit"]
        finished = read_json(artifacts["exit"])
        if finished["source_commit"] != source_commit or finished["exit_code"] not in {0, 1}:
            raise ValueError(f"Recheck {run_id} did not finish on its selected source")
        if set(plan["source_test_files"]) != {node.split("::", 1)[0] for node in plan["nodes"]}:
            raise ValueError(f"Recheck {run_id} test files disagree with its selection")
        tested_files = tree_files(source_commit)
        tested_blobs = read_blobs({tested_files[path][1] for path in plan["source_test_files"]})
        for path, record in plan["source_test_files"].items():
            blob = tested_files[path][1]
            if blob != record["git_blob"]:
                raise ValueError(f"Recheck source blob disagrees with Git: {path}")
            normalized = tested_blobs[blob].replace(b"\r\n", b"\n")
            if sha256(normalized).hexdigest() != record["sha256_lf"]:
                raise ValueError(f"Recheck source SHA-256 disagrees with Git: {path}")
        selected = {}
        for node, identity in plan["nodes"].items():
            owner, name = recheck_identity(node)
            expected_identity, path = declarations[edition, owner, name]
            if identity != expected_identity or identity in rows:
                raise ValueError(f"Invalid or repeated rechecked declaration: {identity}")
            blob = tested_files[path][1]
            selected[owner, name] = identity
            rows[identity] = {
                "id": identity, "run_id": run_id, "tested_git_blob": blob,
                "same_test_source_at_candidate": str(candidate_files.get(path, (None, None))[1] == blob).lower(),
                **dict.fromkeys(OUTCOMES, 0),
            }
        # Match the completed variant list, including parameter IDs, before
        # awarding evidence to any declaration selected by its bare node ID.
        collected = read_json(artifacts["collected"])
        expected_variants = Counter(map(recheck_identity, collected))
        expected_declarations = {(owner, name.partition("[")[0]) for owner, name in expected_variants}
        report = ElementTree.parse(artifacts["junit"]).getroot()
        totals = {
            name: sum(int(suite.attrib[name]) for suite in report.iter("testsuite"))
            for name in ("tests", "failures", "errors", "skipped")
        }
        cases = xml_cases(artifacts["junit"], totals)
        if (
            len(expected_variants) != len(collected)
            or expected_declarations != selected.keys()
            or Counter((owner, node) for owner, node, _ in cases) != expected_variants
            or finished["exit_code"] != int(bool(totals["errors"] or totals["failures"]))
        ):
            raise ValueError(f"Recheck {run_id} JUnit results differ from the selected variants")
        outcomes = Counter()
        for owner, node, outcome in cases:
            rows[selected[owner, node.partition("[")[0]]][outcome] += 1
            outcomes[outcome] += 1
        runs[run_id] = {
            "edition": edition, "source_commit": source_commit,
            "source_test_files": plan["source_test_files"],
            "junit_records": len(cases), "outcomes": {name: outcomes[name] for name in OUTCOMES},
            "outside_pinned_declarations": dict.fromkeys(OUTCOMES, 0),
            "artifacts": {
                name: {"path": path.resolve().as_posix(), "sha256": checksum(path)}
                for name, path in artifacts.items()
            },
        }

    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / RECHECK_RESULTS_FILE
    ordered = sorted(rows.values(), key=lambda row: row["id"])
    write_csv(results_path, " ".join(ordered[0]), ordered)
    summary = {
        "candidate_for_test_source_comparison": candidate_commit,
        "results_file": RECHECK_RESULTS_FILE, "results_sha256": checksum(results_path),
        "runs": runs,
        "scope": "Explicitly selected pinned test declarations and all their collected variants on the rechecked source.",
    }
    write_json(output_dir / RECHECK_SUMMARY_FILE, summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core-junit", type=Path)
    parser.add_argument("--community-results", type=Path)
    parser.add_argument("--recheck", type=Path, action="append", help="Index an explicit selection and its completed variants.")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.recheck:
        if args.core_junit or args.community_results:
            parser.error("Use --recheck separately from the frozen Core and Community inputs.")
        result = index_rechecks(args.recheck, args.candidate, args.output_dir)
        print(json.dumps({key: run["outcomes"] for key, run in result["runs"].items()}, indent=2))
        return
    if not args.core_junit or not args.community_results:
        parser.error("Provide both --core-junit and --community-results, or a --recheck directory.")
    result = index_results(args.core_junit, args.community_results, args.candidate, args.output_dir)
    print(json.dumps(result["editions"], indent=2))


if __name__ == "__main__":
    main()
