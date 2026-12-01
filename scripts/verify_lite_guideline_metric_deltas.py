"""Verify the file and runtime evidence for the Guideline authoring delta."""

import csv
from difflib import SequenceMatcher
from gzip import decompress
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, tree_files
from lite_relocate_sources import transform
from verify_lite_distribution_boundaries import distribution_wheels
from verify_lite_file_delta import read_blobs
from verify_lite_retained_package_deltas import FILE_AUDIT
from verify_lite_standard_followups import require, verify_file, verify_replay_source


REPORT = "inventory/r5-guideline-metric-file-deltas.json"
AUTHORITY = "A1-13"
GUIDELINES = "frontend/src/components/guidelines/"
IMPACT = GUIDELINES + "__tests__/GuidelineImpactDialog.test.tsx"
REVISION = GUIDELINES + "__tests__/GuidelineRevisionEditor.test.tsx"
TRANSFER = GUIDELINES + "__tests__/GuidelinesPanel.import-export.test.tsx"
CLIENT = "frontend/src/services/policy-governance-api.test.ts"
REST = "tests/test_skb_b13_policy_governance_rest.py"
PERSISTED_IMPORT = "tests/test_skb_b12_guideline_import_export_persistence.py"
FILE_SUITES = {
    "GuidelineImpactDialog.tsx": [IMPACT],
    "GuidelinePolicyTransfer.tsx": [TRANSFER, CLIENT],
    "GuidelineRevisionEditor.tsx": [REVISION, CLIENT],
    "guidelineEditorShared.ts": [REVISION, IMPACT],
    "semanticMetricEditorModel.ts": [IMPACT],
    "policy-governance-api.ts": [CLIENT, TRANSFER],
    "policy-governance.ts": [IMPACT, REVISION, TRANSFER, CLIENT],
    "guideline_revision_editor_contract.json": [CLIENT, REST],
    "guideline_import_export.py": [PERSISTED_IMPORT, REST],
}


def build_guideline_metric_scope(root, matrix):
    with (root / FILE_AUDIT).open(encoding="utf-8", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["authority"] == AUTHORITY]
    pinned = {edition: tree_files(row[1]) for edition, row in BASELINES.items()}
    current = tree_files("HEAD")
    blobs = read_blobs({row[key] for row in rows for key in ("baseline_blob", "candidate_blob")})
    receipts = {}
    for row in rows:
        identity, path = row["id"], row["candidate_path"]
        _, edition, source = identity.split(":", 2)
        classification = matrix[identity]
        require(classification["authority"] == AUTHORITY and classification["disposition"] == "MODIFY"
                and pinned[edition][source][:2] == (row["baseline_mode"], row["baseline_blob"])
                and current[path][:2] == (row["candidate_mode"], row["candidate_blob"]),
                f"Stale Guideline file authority: {identity}")
        before = blobs[row["baseline_blob"]]
        if path.endswith(".py"):
            before = transform(before)
        after = blobs[row["candidate_blob"]]
        hunks = [
            [tag, first + 1, end_first - first, second + 1, end_second - second]
            for tag, first, end_first, second, end_second in
            SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False).get_opcodes()
            if tag != "equal"
        ]
        receipts[path] = {
            "id": identity, "tagged_blob": row["baseline_blob"], "lite_blob": row["candidate_blob"],
            "authorized_delta": classification["justification"], "hunks": hunks,
            "test_suites": FILE_SUITES.get(Path(path).name, [path]),
        }
    return receipts


def verify_installed_metric_contracts(observations):
    tagged, lite = (observations[edition] for edition in ("baseline", "lite"))
    old, new = tagged["openapi"], lite["openapi"]
    require(set(old["revision_fields"]) - {"metrics"} == set(new["revision_fields"])
            and "metrics" in old["revision_fields"] and "metrics" not in new["revision_fields"]
            and set(old["preview_fields"]) - {"proposed_metric_threshold_overrides"} == set(new["preview_fields"])
            and "proposed_metric_threshold_overrides" in old["preview_fields"]
            and "proposed_metric_threshold_overrides" not in new["preview_fields"]
            and old["import_metrics_limit"] is None and new["import_metrics_limit"] == 0
            and old["export_metrics_limit"] is new["export_metrics_limit"] is None,
            "Installed Guideline schema does not match the authorized authoring delta")
    validation = {
        "revision-null", "revision-empty", "revision-metric", "preview-null", "preview-empty",
        "preview-override", "metric-import-true", "metric-import-false",
    }
    require(lite["validation_errors"] == dict.fromkeys(validation, "validation_failed")
            and all(lite["http"][case] == 400 for case in validation),
            "Failed to reproduce the closed commands on the installed Lite package")
    for edition in (tagged, lite):
        require(edition["original_stores_used"] is False
                and all(edition["http"][case] == 200 for case in (
                    "export", "valid-dry-import", "restart-revision", "restart-history", "restart-export",
                ))
                and all(edition["http"][case] == 201 for case in ("revision-valid", "preview-valid"))
                and edition["persistence"]["revision_count"] == 2
                and edition["persistence"]["equivalent_after_restart"] is True
                and edition["persistence"]["retained_history"] is True
                and edition["persistence"]["minimum_confidence"] == 81,
                "An installed edition lost its published Guideline behavior")
    require(tagged["persistence"]["export_metric_count"] == 1 and lite["persistence"]["export_metric_count"] == 0
            and tagged["persistence"]["effective_thresholds"] == {"hexagonal_conformance": 76}
            and lite["persistence"]["effective_thresholds"] == {},
            "Installed metric authoring control or historical export differs")
    return sum(len(row["http"]) for row in (tagged, lite))


def verify_guideline_metric_file_deltas(root: Path, matrix) -> dict:
    report = json.loads((root / REPORT).read_bytes())
    receipts = build_guideline_metric_scope(root, matrix)
    require(report["files"] == receipts and len(receipts) == 17, "The A1-13 file review does not match Git")
    require(report["wheels"] == distribution_wheels(root), "Guideline replay used a different wheel")
    verify_replay_source(root, report["installed_runner"])
    observations = json.loads(decompress(verify_file(root, report["observations"]).read_bytes()))
    suites = observations["suites"]
    require(suites.keys() == {path for row in receipts.values() for path in row["test_suites"]},
            "Guideline file review omitted an exact test suite")
    current = tree_files("HEAD")
    for path, suite in suites.items():
        require(suite["blob"] == current[path][1] and suite["cases"]
                and len(suite["cases"]) == len(set(suite["cases"])), f"Stale Guideline suite evidence: {path}")
    counts = {
        "files": len(receipts),
        "frontend_passes": sum(len(row["cases"]) for path, row in suites.items() if path.startswith("frontend/")),
        "community_passes": sum(len(row["cases"]) for path, row in suites.items() if path.startswith("tests/")),
        "installed_http_cases": verify_installed_metric_contracts(observations["installed"]),
    }
    require(report["counts"] == counts and report["typecheck_exit"] == 0,
            "Guideline tests or the frontend type check differ")
    return counts
