"""Check every original frontend source path against the approved file delta."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from io import StringIO
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, git, write_json


FRONTEND_SOURCE = "frontend/src"
CHANGE_MATRIX = "CHANGE_MATRIX.csv"


def git_entries(*args: str) -> list[str]:
    result = git(*args).decode()
    return result.removesuffix("\0").split("\0") if result else []


def verify(candidate_ref: str | None = None) -> dict:
    ref = "refs/tags/upstream/community/v0.4.3"
    baseline = git("rev-parse", f"{ref}^{{commit}}").decode().strip()
    if baseline != BASELINES["community"][1]:
        raise ValueError(f"{ref} does not match the pinned Community commit")
    candidate = git("rev-parse", "--verify", "--end-of-options", f"{candidate_ref or 'HEAD'}^{{commit}}").decode().strip()
    if candidate_ref is None:
        pending = git_entries("diff", "--name-only", "-z", candidate, "--", FRONTEND_SOURCE, CHANGE_MATRIX)
        pending.extend(git_entries("ls-files", "--others", "--exclude-standard", "-z", "--", FRONTEND_SOURCE))
        if pending:
            raise ValueError(f"Uncommitted frontend source or matrix changes: {pending}")

    matrix = csv.DictReader(StringIO(git("show", f"{candidate}:{CHANGE_MATRIX}").decode()))
    original = set(git_entries("ls-tree", "-rz", "--name-only", baseline, "--", FRONTEND_SOURCE))
    dispositions: dict[tuple[str, str], dict] = {}
    for row in matrix:
        repository, path = row["repository"], row["path"]
        if repository not in ("community", "lite") or row["id"] != f"files:{repository}:{path}":
            continue
        if not path.startswith(f"{FRONTEND_SOURCE}/"):
            continue
        key = repository, path
        if key in dispositions:
            raise ValueError(f"Duplicate frontend file classification: {key}")
        dispositions[key] = row
    classified = {path for repository, path in dispositions if repository == "community"}
    if classified != original:
        raise ValueError(f"Matrix differs from pinned frontend paths: {sorted(classified ^ original)}")

    entries = git_entries("diff", "--no-renames", "--name-status", "-z", baseline, candidate, "--", FRONTEND_SOURCE)
    changes = list(zip(entries[::2], entries[1::2], strict=True))
    added = {path for change, path in changes if change == "A"}
    classified_additions = {path for repository, path in dispositions if repository == "lite"}
    if added != classified_additions:
        raise ValueError(f"Matrix differs from candidate frontend additions: {sorted(added ^ classified_additions)}")
    evidence = []
    counts: Counter[str] = Counter()
    for change, path in changes:
        row = dispositions.get(("lite" if change == "A" else "community", path))
        expected = {"A": "MODIFY", "M": "MODIFY", "D": "REMOVE"}.get(change)
        if (expected is None or row is None or row["disposition"] != expected
                or row["authority"] in ("", "DEFAULT KEEP") or not row["justification"].strip()):
            raise ValueError(f"Frontend change without matching authority: {change} {path}")
        counts[change] += 1
        evidence.append({"change": change, "path": path, "authority": row["authority"], "matrix_id": row["id"]})
    return {
        "baseline": ref, "baseline_commit": baseline, "candidate_commit": candidate,
        "change_matrix_blob": git("rev-parse", f"{candidate}:{CHANGE_MATRIX}").decode().strip(),
        "original_paths": len(original), "unchanged_paths": len(original) - counts["M"] - counts["D"],
        "modified_paths": counts["M"], "added_paths": counts["A"], "removed_paths": counts["D"],
        "changes": evidence,
        "scope": "Git paths and blob or mode changes under frontend/src. Behavioral and rendered evidence is tracked separately.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", help="Committed candidate to audit. Defaults to HEAD with a clean source tree.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.candidate)
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
