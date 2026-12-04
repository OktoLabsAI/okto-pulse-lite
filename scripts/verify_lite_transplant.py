"""Verify the exact import of every blob from the two pinned Pulse tags."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
import json
from pathlib import Path
import subprocess

from lite_baseline_inventory import BASELINES, ROOT, git, tree_files, write_json


TRANSPLANT = "4fa92deaab6a26c95fd3f823a4c8dd4f2720eed1"


def verify(ref: str, manifest: Path) -> dict:
    commit = git("rev-parse", f"{ref}^{{commit}}").decode().strip()
    actual = tree_files(commit)
    for _, upstream, _ in BASELINES.values():
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", upstream, commit], check=True)

    origins = {}
    for edition, (_, upstream, _) in BASELINES.items():
        origins[edition] = tree_files(upstream)
    checked = Counter()
    seen = {edition: set() for edition in origins}
    failures = []
    with manifest.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            edition, path = row["repository"], row["path"]
            if path in seen[edition]:
                raise ValueError(f"Duplicate source manifest entry {edition}:{path}")
            seen[edition].add(path)
            expected = row["mode"], row["git_blob"], int(row["bytes"])
            if expected != origins[edition].get(path):
                failures.append({"source": f"{edition}:{path}", "reason": "manifest disagrees with upstream"})
                continue
            destination = f"upstream/core/{path}" if edition == "core" else path
            if expected != actual.get(destination):
                failures.append({
                    "source": f"{edition}:{path}", "destination": destination,
                    "reason": "import differs in contents or mode",
                })
            else:
                checked[edition] += 1

    for edition, records in origins.items():
        for path in sorted(records.keys() - seen[edition]):
            failures.append({"source": f"{edition}:{path}", "reason": "missing from manifest"})
    if failures:
        raise ValueError(json.dumps(failures, indent=2))
    return {
        "commit": commit, "verified_blobs": dict(checked), "total": sum(checked.values()),
        "scope": "Exact mode, blob and size at the transplant commit. Runtime evidence is tracked separately.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default=TRANSPLANT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.ref, ROOT / "inventory/files.csv")
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
