"""Compare the installed Board Settings schemas with the pinned OpenAPI."""

from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import file_digest
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from pulse_lite.main import create_community_app


MODELS = ("BoardSettings", "CodeTraceabilitySettings", "AnalyticsSettings", "FlowHealthSettings")
DEFAULTS = {
    "allow_agent_self_answering": (False, True, "M03/R02"),
    "reviewer_separation_mode": ("enforce", "warn", "M04/M08/R02"),
}


def measure() -> dict:
    with TemporaryDirectory(prefix="pulse-lite-board-settings-") as home:
        for name in ("DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "DATA_DIR_ORIGIN"):
            os.environ.pop(name, None)
        os.environ.update(DATA_DIR=home, KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false")
        return create_community_app().openapi()["components"]["schemas"]


def compare(baseline: dict, installed: dict) -> dict:
    models = {}
    for name in MODELS:
        expected = deepcopy(baseline[name])
        deltas = {}
        if name == "BoardSettings":
            for field, (before, after, authority) in DEFAULTS.items():
                if expected["properties"][field]["default"] != before:
                    raise ValueError(f"Unexpected pinned default for {field}")
                expected["properties"][field]["default"] = after
                deltas[field] = {"baseline_default": before, "installed_default": after, "authority": authority}
        if installed[name] != expected:
            raise ValueError(f"Installed schema {name} differs outside the approved defaults")
        models[name] = {
            "preserved_fields": sorted(expected["properties"]),
            "approved_default_changes": deltas,
        }
    return models


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline-openapi", "frontend-report", "wheel", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    baseline = json.loads(args.baseline_openapi.read_bytes())["components"]["schemas"]
    models = compare(baseline, measure())
    count = sum(len(model["preserved_fields"]) for model in models.values())
    with args.wheel.open("rb") as wheel:
        digest = file_digest(wheel, "sha256").hexdigest()
    report = {
        "baseline_community_commit": "d2bfa4d235dfc4e522fcb94588fe9640c2795cad",
        "wheel_source_commit": args.source_commit,
        "wheel_sha256": digest,
        "scope": "Installed OpenAPI registration and TypeScript source comparison. No lifespan or route dispatch.",
        "preserved_field_count": count,
        "frontend": json.loads(args.frontend_report.read_bytes()),
        "models": models,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Preserved {count} Board Settings contract fields and verified the approved defaults")


if __name__ == "__main__":
    main()
