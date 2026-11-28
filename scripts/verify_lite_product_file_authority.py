"""Check that product files outside the tagged destinations have explicit authority."""

from collections import Counter
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, git, tree_files
from verify_lite_file_delta import FRONTEND_DIST, destination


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


def verify_product_file_authority(root, matrix, entries):
    report = json.loads((root / REPORT).read_bytes())
    actual = product_file_authority("HEAD", matrix)
    if report != actual:
        raise ValueError("Product file authority report differs from current Git sources and the matrix")
    expected = {row["matrix_id"] for row in actual["additions"].values()}
    linked = {identity for identity, entry in entries.items() if REPORT.as_posix() in entry["evidence"]}
    if linked != expected:
        raise ValueError("Product file authority evidence does not cover the exact added paths")
    return actual["counts"]
