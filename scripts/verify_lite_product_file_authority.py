"""Check that product files outside the tagged destinations have explicit authority."""

from collections import Counter
import csv
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, git, tree_files
from verify_lite_file_delta import (
    FILE_DELTA_FIELDS, FILE_REVIEW, FRONTEND_DIST, audit_summary, destination, verify as audit_pinned_files,
)
from verify_lite_standard_followups import require, verify_file


REPORT = Path("inventory/r5-product-file-authority.json")
ROOTS = ("frontend/", "src/core/", "src/pulse_lite/")


def introduction_commits(candidate, paths):
    history = git("log", "--reverse", "--no-renames", "--diff-filter=A", "--format=commit:%H",
                  "--name-only", candidate, "--", *sorted(paths)).decode()
    found = {}
    for line in history.splitlines():
        if line.startswith("commit:"):
            commit = line.removeprefix("commit:")
        elif line in paths:
            found.setdefault(line, commit)
    if found.keys() != paths:
        raise ValueError("Missing Git introduction history for an added product file")
    return found


def product_file_authority(candidate, matrix):
    current = tree_files(candidate)
    inherited = {
        destination(edition, path)
        for edition, pin in BASELINES.items()
        for path in tree_files(pin[1])
    }
    product = {path: entry for path, entry in current.items() if path.startswith(ROOTS)}
    generated = {path for path in product if path.startswith(FRONTEND_DIST + "/")}
    from_tags = (product.keys() - generated) & inherited
    new = product.keys() - generated - from_tags
    authority = {
        row["path"]: row for identity, row in matrix.items()
        if identity.startswith("files:lite:") and row["path"].startswith(ROOTS)
    }
    if new != authority.keys():
        raise ValueError(f"Product additions and matrix differ. Missing authority: {sorted(new - authority.keys())}. "
                         f"Unexpected rows: {sorted(authority.keys() - new)}")
    provenance = introduction_commits(candidate, new)
    by_root = Counter(next(prefix.rstrip("/") for prefix in ROOTS if path.startswith(prefix)) for path in new)
    paths = {}
    for path in sorted(new):
        row = authority[path]
        if (row["id"] != f"files:lite:{path}" or row["disposition"] != "MODIFY"
                or not row["authority"].strip() or not row["justification"].strip()):
            raise ValueError(f"Invalid product file authority for {path}")
        mode, blob, _ = product[path]
        paths[path] = {"git_blob": blob, "git_mode": mode, "introduction_commit": provenance[path],
                       "matrix_id": row["id"], "authority": row["authority"]}
    return {
        "scope": "Tracked frontend, Core and Lite files. Inherited paths use the tagged relocation rules. Generated SPA files are checked by the embedded frontend audit.",
        "baseline_commits": {edition: pin[1] for edition, pin in BASELINES.items()},
        "counts": {
            "tracked_product_files": len(product),
            "tagged_destinations": len(from_tags),
            "explicit_additions": len(new),
            "generated_frontend_files": len(generated),
            "additions_by_directory": dict(sorted(by_root.items())),
        },
        "additions": paths,
    }


def verify_pinned_file_check_inputs(tested_commit, current="HEAD"):
    tested, checkout = tree_files(tested_commit), tree_files(current)
    inputs = {
        destination(edition, path)
        for edition, pin in BASELINES.items()
        for path in tree_files(pin[1])
    }
    inputs.update(("CHANGE_MATRIX.csv", "inventory/module-relocation.csv", FILE_REVIEW))
    inputs.update(path for path in tested.keys() | checkout.keys() if path.startswith(FRONTEND_DIST + "/"))
    changed = sorted(path for path in inputs if tested.get(path) != checkout.get(path))
    if changed:
        raise ValueError(f"The strict pinned file replay has stale inputs: {changed[:10]}")
    return len(inputs)


def verify_product_file_authority(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    replay = report.pop("latest_pinned_file_check")
    actual = product_file_authority("HEAD", matrix)
    if report != actual:
        raise ValueError("Product file authority report differs from current Git sources and the matrix")
    expected = {row["matrix_id"] for row in actual["additions"].values()}
    linked = {identity for identity, entry in entries.items() if REPORT.as_posix() in entry["evidence"]}
    if linked != expected:
        raise ValueError("Product file authority evidence does not cover the exact added paths")
    counts = actual["counts"]
    commit = replay["tested_commit"]
    command = ["python", "-B", "scripts/verify_lite_file_delta.py", "--check"]
    if "deltas" in replay["artifacts"]:
        command.extend(("--file-deltas-output", replay["artifacts"]["deltas"]["path"]))
    require(replay["command"] == command
            and git("rev-parse", f"{commit}:CHANGE_MATRIX.csv").decode().strip() == replay["change_matrix_git_blob"],
            "Archived pinned file audit is missing its strict command or matrix revision")
    counts["strict_file_check_current_inputs"] = verify_pinned_file_check_inputs(commit)
    if verify_artifacts:
        files = {label: verify_file(root, proof) for label, proof in replay["artifacts"].items()}
        recorded = json.loads(files["result"].read_bytes())
        summary = audit_summary(recorded)
        require(files["terminal"].read_text().strip() == "0" and json.loads(files["log"].read_bytes()) == summary
                and all(value == 0 for key, value in summary.items() if "review" in key and key != "verified_file_reviews")
                and all(replay[key] == summary[key] for key in ("pinned_files", "verified_file_reviews", "analytics_files_checked")),
                "Archived pinned file audit did not pass with the recorded counts")
        deltas = [] if "deltas" in files else None
        require(recorded == audit_pinned_files(commit, file_deltas=deltas),
                "Archived pinned file audit differs from its Git replay")
        if deltas is not None:
            with files["deltas"].open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                require(reader.fieldnames == list(FILE_DELTA_FIELDS), "Invalid pinned file delta columns")
                archived = list(reader)
            expected = [{field: row[field] or "" for field in FILE_DELTA_FIELDS}
                        for row in sorted(deltas, key=lambda row: row["id"])]
            require(archived == expected, "Archived pinned file deltas differ from their Git replay")
            counts["file_deltas_beyond_namespace_rewrites"] = len(deltas)
        counts["verified_pinned_file_replay"] = {**summary, "tested_commit": commit}
    return counts
