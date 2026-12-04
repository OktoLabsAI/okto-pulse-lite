"""Audit pinned Git files against the declared source and packaging deltas."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess

from lite_baseline_inventory import BASELINES, ROOT, git, tree_files, write_csv, write_json
from lite_relocate_sources import transform


PACKAGE_PATHS = {"core": "src/core/", "community": "src/pulse_lite/"}
CONSOLIDATED_CORE_FILES = {"pyproject.toml", "scripts/run_kg_tick_once.py", "uv.lock"}
FILE_REVIEW = "inventory/r5-m01-file-review.json"
FRONTEND_DIST = "src/pulse_lite/frontend_dist"
SOURCE_PROOFS = "inventory/r5-pinned-source-results.csv"
SOURCE_PROOF_FIELDS = (
    "id", "candidate_path", "authority", "observed", "baseline_blob", "candidate_blob",
    "baseline_mode", "candidate_mode",
)
FILE_DELTA_FIELDS = (*SOURCE_PROOF_FIELDS, "disposition", "matching_file_review")
SOURCE_SURFACES = {"files", "architecture", "domain", "gate_candidates", "resource_candidates", "ui_components"}


def source_preservation_scope(row: dict) -> bool:
    return row["disposition"] == "KEEP" or (row["disposition"] == "MODIFY" and row["authority"] == "M01")


def analytics_preservation_scope(path: str) -> bool:
    if path.startswith("frontend/src/components/analytics/"):
        return "/__tests__/" not in path and not any(tag in path for tag in (".test.", ".spec."))
    name = path.rsplit("/", 1)[-1]
    return path.startswith(("src/core/", "src/pulse_lite/api/")) and "analytics" in name and name.endswith(".py")


def source_evidence_ids(rows: Iterable[dict], qualified_files: set[str]) -> set[str]:
    return {
        row["id"]
        for row in rows
        if row["id"].partition(":")[0] in SOURCE_SURFACES
        and source_preservation_scope(row)
        and f"files:{row['repository']}:{row['path']}" in qualified_files
    }


def destination(edition: str, path: str) -> str:
    prefix = f"src/okto_pulse/{edition}/"
    if path.startswith(prefix):
        return PACKAGE_PATHS[edition] + path.removeprefix(prefix)
    if edition == "core" and path not in CONSOLIDATED_CORE_FILES:
        return f"upstream/core/{path}"
    return path


def read_blobs(identifiers: set[str]) -> dict[str, bytes]:
    order = sorted(identifiers)
    requests = "".join(f"{oid}\n" for oid in order).encode()
    output = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "--batch"], input=requests)
    blobs = {}
    offset = 0
    for oid in order:
        header_end = output.index(b"\n", offset)
        returned, kind, size = output[offset:header_end].decode().split()
        if returned != oid or kind != "blob":
            raise ValueError(f"Expected Git blob {oid}, received {returned} {kind}")
        end = header_end + 1 + int(size)
        blobs[oid] = output[header_end + 1:end]
        offset = end + 1
    if offset != len(output):
        raise ValueError("Unexpected additional Git blob data")
    return blobs


def relocation_witness(before: bytes, row: dict) -> bool:
    if row["authority"] != "M01":
        return False
    # The manifest was generated from working copies on Windows. Git stores
    # some of those files with LF while the recorded bytes used CRLF.
    crlf = before.replace(b"\n", b"\r\n") if b"\r\n" not in before else before
    return any(
        sha256(payload).hexdigest() == row["sha256_before"]
        and sha256(transform(payload)).hexdigest() == row["sha256_after"]
        for payload in (before, crlf)
    )


def committed_csv(commit: str, path: str) -> list[dict]:
    return list(csv.DictReader(StringIO(git("show", f"{commit}:{path}").decode())))


def verify(
    candidate: str,
    *,
    source_proofs: list[dict] | None = None,
    file_deltas: list[dict] | None = None,
) -> dict:
    commit = git("rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}").decode().strip()
    original = {edition: tree_files(baseline) for edition, (_, baseline, _) in BASELINES.items()}
    current = tree_files(commit)
    matrix = {row["id"]: row for row in committed_csv(commit, "CHANGE_MATRIX.csv")}
    relocations = {row["path"]: row for row in committed_csv(commit, "inventory/module-relocation.csv")}
    review = json.loads(git("show", f"{commit}:{FILE_REVIEW}")) if FILE_REVIEW in current else {}
    reviewed = {entry["id"]: entry for entry in review.get("files", [])}
    if len(reviewed) != len(review.get("files", [])):
        raise ValueError("Duplicate file ID in the namespace delta review")
    dist_tree = git("rev-parse", f"{commit}:{FRONTEND_DIST}").decode().strip() if review else None
    blob_ids = set()
    comparisons = []
    for edition, files in original.items():
        for path, old in files.items():
            target = destination(edition, path)
            identity = f"files:{edition}:{path}"
            row = matrix[identity]
            if row["repository"] != edition or row["path"] != path:
                raise ValueError(f"Incorrect source identity for {identity}")
            new = current.get(target)
            comparisons.append((row, target, old, new))
            if new and old != new and target in relocations:
                blob_ids.update((old[1], new[1]))

    blobs = read_blobs(blob_ids)
    outcomes: dict[str, Counter] = {}
    remaining = []
    m01_followup = []
    missing_modify = []
    analytics_outcomes: Counter = Counter()
    analytics_unreviewed = []
    verified_reviews = []
    stale_reviews = set(reviewed)
    for row, target, old, new in comparisons:
        disposition = row["disposition"]
        relocation = relocations.get(target)
        if new is None:
            change = "destination_missing"
        elif old == new:
            change = "identical"
        elif relocation is not None:
            before = blobs[old[1]]
            after = blobs[new[1]]
            namespace = old[0] == new[0] and transform(before) == after
            attested = relocation_witness(before, relocation)
            if namespace and attested:
                change = "recorded_namespace_rewrite"
            elif namespace:
                change = "namespace_rewrite_without_matching_manifest"
            else:
                change = "further_changes_after_namespace_rewrite" if attested else "changed_with_unmatched_manifest"
        else:
            change = "changed"
        if disposition not in outcomes:
            outcomes[disposition] = Counter()
        outcomes[disposition][change] += 1
        record = {
            "id": row["id"], "candidate_path": target, "authority": row["authority"],
            "observed": change, "baseline_blob": old[1], "candidate_blob": new[1] if new else None,
        }
        modes = {"baseline_mode": old[0], "candidate_mode": new[0] if new else None}
        if (
            source_proofs is not None
            and source_preservation_scope(row)
            and change in {"identical", "recorded_namespace_rewrite"}
        ):
            source_proofs.append({**record, **modes})
        file_review = reviewed.get(row["id"])
        if file_review:
            expected = {**record, **modes}
            if target.startswith(f"{FRONTEND_DIST}/"):
                expected["generated_dist_git_tree"] = dist_tree
            if (file_review["review"].strip() and disposition == "MODIFY"
                    and all(file_review.get(key) == value for key, value in expected.items())):
                verified_reviews.append(row["id"])
                stale_reviews.remove(row["id"])
        unreviewed = file_review is None or row["id"] in stale_reviews
        if analytics_preservation_scope(target):
            analytics_outcomes[change] += 1
            if disposition == "MODIFY" and change not in {"identical", "recorded_namespace_rewrite"} and unreviewed:
                analytics_unreviewed.append(record)
        if new is None and disposition == "MODIFY" and unreviewed:
            missing_modify.append(record)
        if change not in {"identical", "recorded_namespace_rewrite"}:
            if file_deltas is not None:
                file_deltas.append({
                    **record, **modes, "disposition": disposition,
                    "matching_file_review": "false" if unreviewed else "true",
                })
            if disposition == "KEEP":
                remaining.append(record)
            elif row["authority"] == "M01" and unreviewed:
                m01_followup.append(record)

    return {
        "candidate_commit": commit,
        "change_matrix_git_blob": current["CHANGE_MATRIX.csv"][1],
        "pinned_git_files": sum(len(files) for files in original.values()),
        "pinned_file_outcomes": {key: dict(value) for key, value in outcomes.items()},
        "keep_files_requiring_review": remaining,
        "m01_files_requiring_review_beyond_namespace_rewrite": m01_followup,
        "modified_files_missing_without_review": missing_modify,
        "analytics_file_outcomes": dict(analytics_outcomes),
        "analytics_files_requiring_review": analytics_unreviewed,
        "verified_file_review_ids": verified_reviews,
        "stale_file_review_ids": sorted(stale_reviews),
        "scope": (
            "Git modes and blobs at the pinned source paths and established destinations. "
            "Namespace rewrites are checked against the existing relocation manifest. "
            "Semantic equivalence and authorized changes beyond those rewrites require separate evidence."
        ),
    }


def audit_summary(result: dict) -> dict:
    return {
        "pinned_files": result["pinned_git_files"],
        "keep_files_requiring_review": len(result["keep_files_requiring_review"]),
        "m01_files_requiring_review": len(result["m01_files_requiring_review_beyond_namespace_rewrite"]),
        "modified_files_missing_without_review": len(result["modified_files_missing_without_review"]),
        "analytics_files_checked": sum(result["analytics_file_outcomes"].values()),
        "analytics_files_requiring_review": len(result["analytics_files_requiring_review"]),
        "verified_file_reviews": len(result["verified_file_review_ids"]),
        "stale_file_reviews": len(result["stale_file_review_ids"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source-proofs-output", type=Path, help="Write the verified file source results as CSV.")
    parser.add_argument("--file-deltas-output", type=Path, help="List file deltas beyond recorded namespace rewrites.")
    parser.add_argument(
        "--check", action="store_true", help="Fail on unreviewed preservation changes and stale file reviews.",
    )
    args = parser.parse_args()
    source_proofs = [] if args.check or args.source_proofs_output else None
    file_deltas = [] if args.file_deltas_output else None
    result = verify(args.candidate, source_proofs=source_proofs, file_deltas=file_deltas)
    if file_deltas is not None:
        write_csv(args.file_deltas_output, " ".join(FILE_DELTA_FIELDS), sorted(file_deltas, key=lambda row: row["id"]))
    if source_proofs is not None:
        source_proofs.sort(key=lambda row: row["id"])
        if args.source_proofs_output:
            write_csv(args.source_proofs_output, " ".join(SOURCE_PROOF_FIELDS), source_proofs)
        if args.check:
            commit = result["candidate_commit"]
            if git("ls-tree", commit, "--", SOURCE_PROOFS) and committed_csv(commit, SOURCE_PROOFS) != source_proofs:
                raise SystemExit("The committed source results differ from the pinned-file verification.")
    if args.output:
        write_json(args.output, result)
    print(json.dumps(audit_summary(result)))
    if args.check and any(result[key] for key in (
        "keep_files_requiring_review",
        "m01_files_requiring_review_beyond_namespace_rewrite",
        "modified_files_missing_without_review",
        "analytics_files_requiring_review",
        "stale_file_review_ids",
    )):
        missing_paths = [row["candidate_path"] for row in result["modified_files_missing_without_review"]]
        if missing_paths:
            raise SystemExit(
                "Pinned MODIFY files are missing without a matching disappearance review:\n"
                + "\n".join(missing_paths)
            )
        analytics_paths = [row["candidate_path"] for row in result["analytics_files_requiring_review"]]
        if analytics_paths:
            raise SystemExit("Analytics files changed without a matching review:\n" + "\n".join(analytics_paths))
        raise SystemExit("The pinned file audit found unreviewed changes or stale evidence.")


if __name__ == "__main__":
    main()
