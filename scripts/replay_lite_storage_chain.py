"""Replay the public tagged and Lite SQLite copy-upgrade chains on a synthetic fixture."""

import argparse
from contextlib import closing
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from zipfile import ZipFile

from lite_sqlite_schema_inventory import inspect_disposable_schema


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "inventory"
REPORT = INVENTORY / "r5-installed-storage-migration-chain.json"
VOLATILE = {"mutation_nonce", "updated_at"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def proof(path):
    return {"path": path.as_posix(), "sha256": digest(path)}


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")


def verify_wheel(python, wheel, expected):
    if digest(wheel) != expected:
        raise ValueError(f"Unexpected storage qualification wheel: {wheel}")
    installed = Path(subprocess.check_output([
        str(python), "-I", "-B", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))",
    ], text=True).strip())
    with ZipFile(wheel) as archive:
        names = [name for name in archive.namelist()
                 if name.startswith(("okto_pulse/", "core/", "pulse_lite/")) and not name.endswith("/")]
        if not names or any((installed / name).read_bytes() != archive.read(name) for name in names):
            raise ValueError(f"Installed files differ from {wheel.name}")
    return len(names)


def seed(path, schema_proof, logical):
    source = ROOT / schema_proof["pinned_path"]
    if digest(source) != schema_proof["sha256"]:
        raise ValueError("The format 405 schema differs from the pinned Community fixture")
    fixture = json.loads(gzip.decompress(source.read_bytes()))
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("PRAGMA foreign_keys=ON")
        for _, _, _, sql in sorted(fixture["objects"], key=lambda row: (row[0] != "table", row[1])):
            database.execute(sql)
        database.execute(f"PRAGMA application_id={fixture['application_id']}")
        database.execute(f"PRAGMA user_version={fixture['schema_version']}")
        database.execute(
            "INSERT INTO global_discovery_source_revision "
            "(scope_id,fence_version,trigger_manifest_version,incarnation_id,revision,mutation_nonce) "
            "VALUES ('_global','gdsr-fence-v2','gdsr-trigger-manifest-v9',?,17,?)", ("a" * 64, "b" * 64),
        )
        database.executemany("INSERT INTO boards(id,name,owner_id,realm_id) VALUES (?,?,?,?)", logical["boards"])
        database.executemany(
            "INSERT INTO specs(id,board_id,title,status,version,created_by,context,architecture_adoption) "
            "VALUES (?,?,'Delivered Spec',?,?,'owner',?,?)", logical["specs"],
        )
        database.executemany(
            "INSERT INTO cards(id,board_id,spec_id,title,status,position,created_by,card_type,details) "
            "VALUES (?,?,?,'Historical task',?,0,'owner','normal',?)", logical["cards"],
        )
        database.executemany("INSERT INTO app_settings(key,value) VALUES (?,?)", logical["app_settings"])


def retained_rows(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        queries = {
            "boards": "SELECT id,name,owner_id,realm_id FROM boards ORDER BY id",
            "specs": "SELECT id,board_id,status,version,context,architecture_adoption FROM specs ORDER BY id",
            "cards": "SELECT id,board_id,spec_id,status,details FROM cards ORDER BY id",
            "app_settings": "SELECT key,value FROM app_settings ORDER BY key",
        }
        return {table: [list(row) for row in connection.execute(query)] for table, query in queries.items()}


def fence(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        row, = connection.execute("SELECT * FROM global_discovery_source_revision").fetchall()
        return dict(row)


def schema_delta(prior, current):
    def indexed_schema(objects):
        return {(kind, name, table): sql for kind, name, table, sql in objects}
    older, newer = indexed_schema(prior), indexed_schema(current)
    shared = older.keys() & newer.keys()
    return {"added": sorted(map(list, newer.keys() - older.keys())),
            "removed": sorted(map(list, older.keys() - newer.keys())),
            "modified": sorted(list(key) for key in shared if newer[key] != older[key])}


def run_cli(python, module, directory, source, target, log_path):
    pre_source = digest(source)
    pre_target = digest(target) if target.exists() else None
    env = {key: value for key, value in os.environ.items() if key.upper() not in {
        "API_KEY", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "PYTHONPATH", "PYTHONHOME",
        "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_API_KEY", "OKTO_PULSE_CREDENTIALS",
    }}
    env.update(DATA_DIR=str(directory / "home"), OKTO_PULSE_NO_BANNER="1", PYTHONIOENCODING="utf-8",
               KG_EMBEDDING_MODE="stub", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    completed = subprocess.run([
        str(python), "-I", "-B", "-c", f"from {module}.cli import main; main()",
        "storage", "upgrade-copy", "--source-db", str(source), "--output-db", str(target),
        "--evidence-root", str(directory / "evidence"), "--json",
    ], cwd=directory, env=env, capture_output=True, text=True, encoding="utf-8", timeout=180, check=False)
    log = {"exit": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}
    write(log_path, log)
    if digest(source) != pre_source:
        raise ValueError("The native copy command changed its source database")
    if completed.returncode != 0 and (digest(target) if target.exists() else None) != pre_target:
        raise ValueError("A rejected native copy changed its output path")
    return log


def run_edition(python, module, directory, fixture, expected):
    directory.mkdir()
    (directory / "evidence").mkdir()
    source = fixture
    logical, contracts = expected["logical_rows"], expected["contracts"]
    steps, receipts = [], []
    for old in expected["edition"]["steps"]:
        before, prior_objects = inspect_disposable_schema(source)
        version = before["version"]
        target = directory / f"version{version + 1}.db"
        log_path = directory / f"{version}-{version + 1}.json"
        log = run_cli(python, module, directory, source, target, log_path)
        if log["exit"] != 0:
            raise ValueError(f"Native upgrade failed at {version}: {log['stderr']}")
        receipt = json.loads(log["stdout"])
        after, objects = inspect_disposable_schema(target)
        contract = contracts[str(after["version"])]
        if (after != {"version": version + 1, **contract}
                or retained_rows(target) != logical
                or receipt["source_schema_version"] != version
                or receipt["target_schema_version"] != after["version"]
                or receipt["target_schema_sha256"] != after["sha256"]
                or receipt["installation_switched"] or not receipt["source_database_unchanged"]):
            raise ValueError(f"SQLite contract or retained records differ at {version}")
        row = {"from": version, "to": after["version"], "schema": contract,
               "delta": schema_delta(prior_objects, objects), "source_sha256_before_after": digest(source),
               "output_database": proof(target), "preserved_tables": len(receipt["preserved_tables"]),
               "preservation_sha256": receipt["preserved_tables_sha256"], "installation_switched": False,
               "log": proof(log_path)}
        if any(row[key] != old[key] for key in ("from", "to", "delta", "preserved_tables")):
            raise ValueError(f"The native migration delta differs at {version}")
        steps.append(row)
        receipts.append(receipt)
        source = target
    reserved = directory / "existing.db"
    reserved.write_bytes(b"Reserved disposable output")
    rejections = {}
    for case, input_db, output_db in (
        ("existing-output", fixture, reserved),
        ("same-file", fixture, fixture),
        ("current-format", source, directory / "must-stay-absent.db"),
    ):
        log_path = directory / f"{case}.json"
        log = run_cli(python, module, directory, input_db, output_db, log_path)
        reason = expected["edition"]["rejections"][case]["reason"]
        if log["exit"] != 2 or reason not in log["stderr"]:
            raise ValueError(f"Unexpected failure behavior for {case}: {log['stderr']}")
        rejections[case] = {"exit": 2, "reason": reason, "log": proof(log_path)}
    return {"steps": steps, "rejections": rejections, "rows_verified": logical}, receipts


def pair(tagged, lite, receipts):
    comparisons = []
    for old, new, original, candidate in zip(tagged["steps"], lite["steps"][:3], receipts[0], receipts[1][:3], strict=True):
        before, after = (receipt["preserved_tables"] for receipt in (original, candidate))
        varying = {table for table in before if before[table] != after.get(table)}
        if before.keys() != after.keys() or varying - {"global_discovery_source_revision"}:
            raise ValueError("The paired migration receipts differ outside the discovery fence")
        left, right = (fence(Path(step["output_database"]["path"])) for step in (old, new))
        differing_fields = {name for name in left if left[name] != right[name]}
        if differing_fields - VOLATILE:
            raise ValueError("The paired source fences differ outside their volatile fields")
        comparisons.append({"from": old["from"], "to": old["to"], "retained_tables": old["preserved_tables"],
                            "varying_receipt_tables": sorted(varying), "volatile_fence_fields": sorted(differing_fields)})
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tagged-python", required=True, type=Path)
    parser.add_argument("--lite-python", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    expected = json.loads(REPORT.read_bytes())["replay"]
    release = json.loads((INVENTORY / "r5-scope-progress-pagination-keyboard.json").read_bytes())
    wheel = ROOT / "dist/okto_pulse_lite-0.4.3-py3-none-any.whl"
    tagged_wheels = [ROOT / "dist/baseline" / Path(item["path"]).name for item in expected["tagged_wheels"]]
    verified = sum(verify_wheel(args.tagged_python, path, item["sha256"])
                   for path, item in zip(tagged_wheels, expected["tagged_wheels"], strict=True))
    verified_lite = verify_wheel(args.lite_python, wheel, release["wheel"]["sha256"])
    fixture = output / "version405.db"
    seed(fixture, expected["fixture_schema"], expected["logical_rows"])
    results, receipts = {}, []
    for edition, module, python in (("tagged", "okto_pulse.community", args.tagged_python),
                                    ("lite", "pulse_lite", args.lite_python)):
        common = {**expected, "edition": expected["public_cli_runs"][edition]}
        results[edition], evidence = run_edition(python, module, output / edition, fixture, common)
        receipts.append(evidence)
    write(output / "migration-replay.json", {
        "wheel": proof(wheel), "wheel_source_commit": release["source_commit"],
        "lite_modules_verified": verified_lite, "tagged_modules_verified": verified,
        "tagged_wheels": [proof(path) for path in tagged_wheels], "original_stores_used": False,
        "fixture_schema": expected["fixture_schema"], "fixture_database": proof(fixture),
        "contracts": expected["contracts"], "logical_rows": retained_rows(fixture), "public_cli_runs": results,
        "paired_migrations": pair(results["tagged"], results["lite"], receipts),
    })


if __name__ == "__main__":
    main()
