"""Measure paired Playwright viewport differences without masking regions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops


def compare(baseline: Path, candidate: Path) -> dict:
    expected = {path.name for path in baseline.glob("*.png")}
    actual = {path.name for path in candidate.glob("*.png")}
    if not actual or actual - expected:
        raise ValueError(f"Candidate images lack baseline pairs: {sorted(actual - expected)}")
    rows = []
    for name in sorted(actual):
        with Image.open(baseline / name) as original, Image.open(candidate / name) as updated:
            if original.size != updated.size:
                raise ValueError(f"Viewport size changed for {name}")
            difference = ImageChops.difference(original.convert("RGB"), updated.convert("RGB"))
            red, green, blue = difference.split()
            histogram = ImageChops.lighter(ImageChops.lighter(red, green), blue).histogram()
            pixels = original.width * original.height
            changed = pixels - histogram[0]
            rows.append({
                "image": name, "viewport": list(original.size),
                "pixels_changed": changed, "pixels_total": pixels, "fraction_changed": changed / pixels,
            })
    return {
        "pairs": rows, "unpaired_baseline": sorted(expected - actual),
        "scope": "Raw screenshot differences, including data, transient notices and rendering variation.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.baseline, args.candidate)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "pairs": len(result["pairs"]),
        "identical": sum(row["pixels_changed"] == 0 for row in result["pairs"]),
        "unpaired_baseline": result["unpaired_baseline"],
    }))


if __name__ == "__main__":
    main()
