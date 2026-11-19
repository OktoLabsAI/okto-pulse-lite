"""Assess a stopped v405 SQLite database against its pre-upgrade backup.

Exit 2 refuses an unqualified predecessor restore. This command never restores
or changes either file. A positive result is valid only while writers stay
stopped; follow docs/READINESS_PERSISTED_UPGRADE_PLAN.md before any restore.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pulse_lite.adapters.readiness_rollback_assessment import (  # noqa: E402
    assess_readiness_rollback,
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upgraded", type=Path)
    parser.add_argument("backup", type=Path)
    result = assess_readiness_rollback(**vars(parser.parse_args()))
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["restore_allowed_without_preservation_plan"] else 2)
