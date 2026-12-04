"""Verify the remaining M01/K17 source and test receipts."""

import csv
from difflib import SequenceMatcher
from gzip import decompress
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, tree_files
from lite_relocate_sources import transform
from verify_lite_core_test_deltas import test_declarations
from verify_lite_distribution_boundaries import distribution_wheels
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import require, verify_file, verify_replay_source


REPORT = "inventory/r5-retained-package-deltas.json"
FILE_AUDIT = "inventory/evidence/current-pinned-file-delta/deltas.csv"
AUTHORITY = "M01/K17"
ROLLBACK_SUITE = "tests/test_readiness_schema_upgrade.py"
LAYOUT_SUITE = "tests/test_af33_capstone_community_readiness.py"
STRESS_SUITE = "tests/test_readiness_stress_fixture_cache.py"
TEST_BINDINGS = {
    "scripts/check_readiness_rollback.py": [ROLLBACK_SUITE],
    "scripts/stress_readiness_fixture.py": [STRESS_SUITE],
    "tests/conftest.py": [LAYOUT_SUITE, ROLLBACK_SUITE],
    "tests/repo_layout.py": [
        LAYOUT_SUITE, "tests/test_f09_graph_adapters.py", "tests/test_f12_community_inbound_adapters.py",
    ],
}


def build_retained_package_scope(root, matrix, candidate="HEAD"):
    with (root / FILE_AUDIT).open(encoding="utf-8", newline="") as source:
        rows = [row for row in csv.DictReader(source) if row["authority"] == AUTHORITY]
    baselines = {edition: tree_files(row[1]) for edition, row in BASELINES.items()}
    current = tree_files(candidate)
    previous, remaining = [], []
    for row in rows:
        identity = row["id"]
        _, edition, original = identity.split(":", 2)
        target = row["candidate_path"]
        classification = matrix[identity]
        require(classification["authority"] == AUTHORITY and classification["disposition"] == "MODIFY"
                and row["baseline_mode"] == row["candidate_mode"] == "100644"
                and baselines[edition][original][:2] == (row["baseline_mode"], row["baseline_blob"])
                and current[target][:2] == (row["candidate_mode"], row["candidate_blob"]),
                f"Stale M01/K17 file receipt: {identity}")
        if row["matching_file_review"] == "true":
            previous.append(identity)
        else:
            remaining.append({**row, "authorized_delta": classification["justification"]})

    blobs = read_blobs({row[key] for row in remaining for key in ("baseline_blob", "candidate_blob")})
    files = {}
    for row in remaining:
        path = row["candidate_path"]
        before = transform(blobs[row["baseline_blob"]]).replace(b"\r\n", b"\n")
        after = blobs[row["candidate_blob"]].replace(b"\r\n", b"\n")
        changes = [
            [tag, before_start + 1, before_end - before_start, after_start + 1, after_end - after_start]
            for tag, before_start, before_end, after_start, after_end in
            SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False).get_opcodes()
            if tag != "equal"
        ]
        bindings = TEST_BINDINGS.get(path, [])
        record = {
            "matrix_id": row["id"], "baseline_blob": row["baseline_blob"], "candidate_blob": row["candidate_blob"],
            "authorized_delta": row["authorized_delta"], "hunks_beyond_normalized_relocation": changes,
            "fresh_test_suites": bindings,
        }
        if path.startswith("upstream/core/tests/test_"):
            original = test_declarations(before)
            retained = test_declarations(after)
            require(original.keys() <= retained.keys(), f"Removed retained test declarations in {path}")
            record.update(
                fresh_test_suites=[path], retained_test_declarations=len(original),
                changed_test_declarations=sorted(name for name in original if original[name] != retained[name]),
                added_test_declarations=sorted(retained.keys() - original.keys()),
            )
        files[path] = record
    require({path for path, row in files.items() if not row["hunks_beyond_normalized_relocation"]} == {
        "scripts/benchmark_readiness_fixture.py", "scripts/stress_readiness_fixture.py",
    }, "M01/K17 normalized script changes have shifted")
    return {"previous_verified_file_ids": sorted(previous), "new_file_reviews": files}


def verify_retained_package_deltas(root: Path, matrix) -> dict:
    report = json.loads((root / REPORT).read_bytes())
    actual = build_retained_package_scope(root, matrix)
    require(report["source_review"] == actual, "M01/K17 reviewed scope differs from the exact files")
    require(report["wheels"] == distribution_wheels(root), "M01/K17 fixture wheel authority changed")
    verify_replay_source(root, report["fixture_runner"])
    observations = json.loads(decompress(verify_file(root, report["observations"]).read_bytes()))
    tree = tree_files("HEAD")
    suites = observations["suites"]
    expected = {path for row in actual["new_file_reviews"].values() for path in row["fresh_test_suites"]}
    require(suites.keys() == expected, "M01/K17 test observations do not cover the reviewed bindings")
    for path, suite in suites.items():
        require(suite["blob"] == tree[path][1] and suite["passed"]
                and len(suite["passed"]) == len(set(suite["passed"])), f"Invalid M01/K17 JUnit cases: {path}")
    benchmark = observations["benchmark"]
    require(benchmark["tagged"] == benchmark["lite"] and benchmark["lite"]["reads_per_mode"] == 3
            and benchmark["lite"]["summary_count"] == 5, "The paired Readiness benchmark differs")
    require(observations["odd_card_fixture"] == dict.fromkeys(("tagged", "lite"), {
        "cards_per_spec": 3, "error": "UNIQUE constraint failed: cards.id",
    }), "The paired odd-card fixture did not reproduce its recorded behavior")
    stress = observations["lite_stress"]
    require(stress["reads"] == 12 and stress["error_count"] == 0
            and stress["post_load_parity"] == {"drained_publications": 0, "scopes": 2, "status": "pass"},
            "The persisted Lite stress fixture failed its scope parity check")
    require(any(node.endswith("|test_rollback_assessment_refuses_source_writes_and_revision_advance")
                for node in suites[ROLLBACK_SUITE]["passed"]), "The Readiness rollback CLI check is missing")
    counts = {
        "previous_file_reviews": len(actual["previous_verified_file_ids"]),
        "new_file_reviews": len(actual["new_file_reviews"]),
        "tested_files": len(suites),
        "core_passes": sum(len(row["passed"]) for path, row in suites.items() if path.startswith("upstream/core/")),
        "community_passes": sum(len(row["passed"]) for path, row in suites.items() if path.startswith("tests/")),
        "stress_reads": stress["reads"],
    }
    require(report["counts"] == counts, "The M01/K17 counts differ from the measured scope")
    return counts
