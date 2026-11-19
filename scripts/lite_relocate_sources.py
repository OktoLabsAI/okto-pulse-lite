"""Rewrite the Python module paths after relocating the exact source trees."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
from pathlib import Path

from lite_baseline_inventory import ROOT, git, write_csv


REPLACEMENTS = {
    b"okto_pulse.core": b"core",
    b"okto_pulse.community": b"pulse_lite",
    b"src/okto_pulse/core": b"src/core",
    b"src/okto_pulse/community": b"src/pulse_lite",
}


def transform(source: bytes) -> bytes:
    for before, after in REPLACEMENTS.items():
        source = source.replace(before, after)
    return source


def listed_files(*directories: str) -> list[Path]:
    return [
        ROOT / path for item in git("ls-files", "-z", "--", *directories).split(b"\0")
        if item and (path := item.decode("utf-8"))
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not (ROOT / "src/core/__init__.py").is_file() or not (ROOT / "src/pulse_lite/__init__.py").is_file():
        raise RuntimeError("Relocate the pinned source trees first")
    rows = []
    for path in listed_files("src/core", "src/pulse_lite", "tests", "upstream/core/tests"):
        if path.suffix not in {".py", ".json"} or "frontend_dist" in path.parts:
            continue
        before = path.read_bytes()
        after = transform(before)
        if after == before:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if path.suffix == ".py":
            ast.parse(after, filename=relative)
        if args.apply:
            path.write_bytes(after)
        rows.append({
            "path": relative,
            "authority": "M01",
            "sha256_before": hashlib.sha256(before).hexdigest(),
            "sha256_after": hashlib.sha256(after).hexdigest(),
        })
    if args.apply:
        write_csv(ROOT / "inventory/module-relocation.csv", "path authority sha256_before sha256_after", rows)
    print(f"{len(rows)} files {'rewritten' if args.apply else 'to rewrite'}")


if __name__ == "__main__":
    main()
