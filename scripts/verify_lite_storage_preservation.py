"""Compare clean SQLite test artifacts and exercise the explicit copy upgrades."""

from __future__ import annotations

import argparse
from contextlib import closing
from hashlib import file_digest
import json
import os
from pathlib import Path
from shutil import copyfile
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from pulse_lite.adapters.current_relational_schema import (
    RelationalSchemaContract,
    SCHEMA_VERSION,
    current_schema_contract,
    inspect_current_schema,
)
from pulse_lite.adapters.historical_relational_schema import (
    historical_schema_contract,
    inspect_historical_schema,
)
from pulse_lite.adapters.lite_progress_storage_upgrade import upgrade_lite_progress_copy


BASELINE_VERSION = 408
COMMUNITY_BASELINE = "d2bfa4d235dfc4e522fcb94588fe9640c2795cad"
UPGRADE_AUTHORITIES = {
    408: ("M01", "M05", "M12", "R03", "A1-05"),
    409: ("M06", "M07", "M12"),
    410: ("M05", "M08", "M12", "A1-07"),
}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify_database(path: Path, version: int, contract: RelationalSchemaContract) -> dict:
    """Verify the complete SQLite fingerprint and integrity without opening a writer."""
    if not path.is_file():
        raise ValueError(f"Missing SQLite test artifact {path}")
    for suffix in ("-wal", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError(f"Use a checkpointed SQLite test artifact. Pending sidecar {sidecar}")
    digest = sha256(path)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        with closing(connection.cursor()) as cursor:
            if version == SCHEMA_VERSION:
                inspect_current_schema(cursor, contract)
            else:
                inspect_historical_schema(cursor, contract, version=version)
    if sha256(path) != digest:
        raise ValueError(f"SQLite test artifact changed during verification {path}")
    return {"version": version, "schema_sha256": contract.sha256, "database_sha256": digest}


def verify_legacy_startup_refusal(baseline: Path, directory: Path) -> dict:
    home = directory / "baseline-home"
    database = home / "data" / "pulse.db"
    database.parent.mkdir(parents=True)
    copyfile(baseline, database)
    original_digest = sha256(database)
    paths_before = sorted(path.relative_to(home).as_posix() for path in home.rglob("*"))
    executable = Path(sys.executable).parent / ("pulse-lite.exe" if os.name == "nt" else "pulse-lite")
    environment = os.environ.copy()
    for key in (
        "DATA_DIR", "DATA_DIR_ORIGIN", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "HOST", "MCP_HOST", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR",
    ):
        environment.pop(key, None)
    environment.update(
        PATH=os.defpath,
        KG_EMBEDDING_MODE="stub",
        KG_CLEANUP_ENABLED="false",
        OKTO_PULSE_NO_BANNER="1",
        PYTHONIOENCODING="utf-8",
    )
    result = subprocess.run(
        [str(executable), "serve", "--home", str(home)], cwd=directory,
        env=environment, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    if result.returncode != 2 or "STORE_INCOMPATIBLE" not in result.stderr:
        raise ValueError(f"Installed CLI did not refuse the unsupported baseline home (exit {result.returncode})")
    paths_after = sorted(path.relative_to(home).as_posix() for path in home.rglob("*"))
    if sha256(database) != original_digest or paths_after != paths_before:
        raise ValueError("Startup changed the baseline database copy or its home")
    return {
        "exit_code": result.returncode,
        "reason": "STORE_INCOMPATIBLE",
        "database_sha256_before_and_after": original_digest,
        "home_paths_before_and_after": paths_after,
    }


def compare_storage(baseline: Path, installed: Path, restored: Path) -> dict:
    versions = range(BASELINE_VERSION, SCHEMA_VERSION + 1)
    contracts = {
        version: current_schema_contract() if version == SCHEMA_VERSION else historical_schema_contract(version)
        for version in versions
    }
    measured = {
        "baseline": verify_database(baseline, BASELINE_VERSION, contracts[BASELINE_VERSION]),
        "installed": verify_database(installed, SCHEMA_VERSION, contracts[SCHEMA_VERSION]),
        "restored": verify_database(restored, SCHEMA_VERSION, contracts[SCHEMA_VERSION]),
    }
    steps = []
    with TemporaryDirectory(prefix="pulse-lite-storage-audit-") as directory:
        startup_refusal = verify_legacy_startup_refusal(baseline, Path(directory))
        source = baseline
        for version in range(BASELINE_VERSION, SCHEMA_VERSION):
            target = version + 1
            before = {(row[0], row[1]): row[2:] for row in contracts[version].objects}
            after = {(row[0], row[1]): row[2:] for row in contracts[target].objects}
            if any(after.get(key) != definition for key, definition in before.items()):
                raise ValueError(f"Predecessor SQLite definitions differ in {version} to {target}")
            added = [
                {"kind": kind, "name": name, "table": after[kind, name][0]}
                for kind, name in sorted(after.keys() - before.keys())
            ]
            output = Path(directory) / f"format-{target}.db"
            source_before = sha256(source)
            result = upgrade_lite_progress_copy(source, output, source_version=version)
            if (
                sha256(source) != source_before or not result["source_database_unchanged"]
                or result["installation_switched"] or result["objects_added"] != len(added)
            ):
                raise ValueError(f"Copy verification failed for {version} to {target}")
            copied = verify_database(output, target, contracts[target])
            steps.append({
                "source_version": version,
                "target_version": target,
                "authority": UPGRADE_AUTHORITIES[version],
                "target_schema_sha256": copied["schema_sha256"],
                "unchanged_schema_objects": len(before),
                "preserved_tables": len(result["preserved_tables"]),
                "preserved_tables_sha256": result["preserved_tables_sha256"],
                "source_database_unchanged": True,
                "added_objects": added,
            })
            source = output
    if sha256(baseline) != measured["baseline"]["database_sha256"]:
        raise ValueError("The baseline artifact changed during the copy chain")
    return {
        "baseline_community_commit": COMMUNITY_BASELINE,
        "scope": "SQLite schema and verified copy upgrades using disposable test artifacts.",
        "databases": measured,
        "baseline_objects_preserved": len(contracts[BASELINE_VERSION].objects),
        "installed_objects": len(contracts[SCHEMA_VERSION].objects),
        "removed_or_changed_baseline_objects": 0,
        "baseline_startup_refusal": startup_refusal,
        "steps": steps,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "installed", "restored", "wheel"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = compare_storage(args.baseline, args.installed, args.restored)
    report["wheel_sha256"] = sha256(args.wheel)
    report["wheel_source_commit"] = args.source_commit
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"SQLite preserved {report['baseline_objects_preserved']} baseline objects in {SCHEMA_VERSION}")


if __name__ == "__main__":
    main()
