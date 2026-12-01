"""Regenerate the tagged frontend inventory and detect missing or changed rows."""

from argparse import ArgumentParser
import csv
import io
import json
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from lite_baseline_inventory import BASELINES, ROOT, write_json


CSV_COLUMNS = {
    "ui_components.csv": {"disposition", "justification"},
    "frontend_tests.csv": set(),
    "frontend_api_calls.csv": set(),
}
JSON_TABLES = ("frontend-api-reference-candidates.json", "frontend-api-by-module.json")


def source_rows(path: Path, classification_fields: set[str]) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return [{key: value for key, value in row.items() if key not in classification_fields}
                for row in csv.DictReader(stream)]


def compare_inventory(derived: Path, recorded: Path) -> dict[str, int]:
    counts = {}
    for name, classification_fields in CSV_COLUMNS.items():
        expected = source_rows(derived / name, classification_fields)
        actual = source_rows(recorded / name, classification_fields)
        if actual != expected:
            first = next((index for index, pair in enumerate(zip(expected, actual), 2) if pair[0] != pair[1]),
                         min(len(expected), len(actual)) + 2)
            raise ValueError(f"{name} differs from the tagged frontend at row {first}. "
                             f"Expected {len(expected)} data rows, found {len(actual)}.")
        counts[name] = len(expected)
    for name in JSON_TABLES:
        expected = json.loads((derived / name).read_bytes())
        actual = json.loads((recorded / name).read_bytes())
        if actual != expected:
            raise ValueError(f"{name} differs from the tagged frontend references")
        counts[name] = len(expected)
    return counts


def verify_frontend_inventory(root: Path) -> dict:
    _, commit, community_tree = BASELINES["community"]
    frontend_tree = subprocess.check_output(["git", "rev-parse", f"{commit}:frontend"], cwd=root, text=True).strip()
    # Archive only the pinned frontend. Disable checkout newline conversion so
    # the TypeScript grouper can verify the raw source bytes against Git blobs.
    source = subprocess.check_output(
        ["git", "-c", "core.autocrlf=false", "archive", commit, "frontend"], cwd=root,
    )
    with TemporaryDirectory(prefix="pulse-lite-frontend-inventory-") as temporary:
        directory = Path(temporary)
        snapshot = directory / "tagged"
        snapshot.mkdir()
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(snapshot, filter="data")
        derived = directory / "inventory"
        typescript = root / "frontend/node_modules/typescript/lib/typescript.js"
        result = subprocess.check_output(
            ["node", "scripts/lite_baseline_ui.mjs", str(snapshot), str(typescript), str(derived)], cwd=root,
        )
        counts = compare_inventory(derived, root / "inventory")
    return {"community_commit": commit, "community_git_tree": community_tree, "frontend_git_tree": frontend_tree,
            "extractor": json.loads(result), "counts": counts}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = verify_frontend_inventory(ROOT)
    if args.output:
        write_json(args.output, report)
    print(f"Replayed {len(report['counts'])} tagged frontend inventories")


if __name__ == "__main__":
    main()
