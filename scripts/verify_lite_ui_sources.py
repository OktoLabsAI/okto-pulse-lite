"""Check every original frontend source path against the approved file delta."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from lite_baseline_inventory import ROOT, git, write_json
from lite_baseline_matrix import read_csv


ADDED_FRONTEND_PATHS = {
    "frontend/src/components/architecture/ArchitectureMermaidPreview.tsx": "A1-10",
    "frontend/src/components/help/__tests__/HelpPanel.lite.test.tsx": "M13",
}


def verify() -> dict:
    ref = "refs/tags/upstream/community/v0.4.3"
    change_matrix = read_csv(ROOT / "CHANGE_MATRIX.csv")
    dispositions = {
        row["path"]: row for row in change_matrix
        if row["id"].startswith("files:community:frontend/src/")
    }
    changed = git("diff", "--no-renames", "--name-status", "-z", ref, "--", "frontend/src")
    entries = changed.decode().removesuffix("\0").split("\0") if changed else []
    evidence = []
    for change, path in zip(entries[::2], entries[1::2], strict=True):
        if change == "A" and path in ADDED_FRONTEND_PATHS:
            evidence.append({"change": change, "path": path, "authority": ADDED_FRONTEND_PATHS[path]})
            continue
        row = dispositions.get(path)
        expected = {"M": "MODIFY", "D": "REMOVE"}.get(change)
        if expected is None or row is None or row["disposition"] != expected:
            raise ValueError(f"Frontend change without matching authority: {change} {path}")
        evidence.append({"change": change, "path": path, "authority": row["authority"]})
    pending = git("ls-files", "--others", "--exclude-standard", "-z", "--", "frontend/src")
    if pending:
        raise ValueError(f"Unregistered frontend source paths: {pending.decode().split(chr(0))[:-1]}")
    return {"baseline": ref, "original_paths": len(dispositions), "changes": evidence}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify()
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
