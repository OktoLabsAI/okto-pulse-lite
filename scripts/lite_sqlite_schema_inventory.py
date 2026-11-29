"""Classify and verify the physical SQLite schema from the disposable release stores."""

from collections import Counter
from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from verify_lite_standard_followups import require, verify_file


CATALOG = "baseline-relational-domain.json"
MIGRATIONS = "r5-installed-storage-migration-chain.json"
REVIEWED_STORAGE = "r5-installed-sqlite-preservation.json"
OBJECTS = "inventory/sqlite_schema_objects.csv"
REPORT = "inventory/r5-sqlite-schema-object-inventory.json"
PREFIX = "sqlite_schema:"
PINNED_SCHEMA = "src/okto_pulse/community/adapters/current_relational_schema.py"
LITE_UPGRADE = "src/pulse_lite/adapters/lite_progress_storage_upgrade.py"
FIELDS = "id repository path kind name table introduced_in sql_sha256 disposition authority"


def read_json(path):
    return json.loads(path.read_bytes())


def schema_identity(edition, kind, name):
    return f"{PREFIX}{edition}:{kind}:{name}"


def descriptor(edition, kind, name, table, version, authority, *, digest=""):
    pinned = edition == "community"
    return {
        "id": schema_identity(edition, kind, name), "repository": edition,
        "path": PINNED_SCHEMA if pinned else LITE_UPGRADE, "kind": kind, "name": name, "table": table,
        "introduced_in": str(version) if version else "", "sql_sha256": digest,
        "disposition": "KEEP" if pinned else "MODIFY", "authority": authority,
    }


def schema_descriptors(inventory):
    catalog = read_json(inventory / CATALOG)
    migration = read_json(inventory / MIGRATIONS)["replay"]
    authorities = {step["target_version"]: "/".join(step["authority"])
                   for step in read_json(inventory / REVIEWED_STORAGE)["steps"]}
    pinned = [descriptor("community", kind, name, table, None, "DEFAULT KEEP", digest=sha256(sql.encode()).hexdigest())
              for kind, name, table, sql in catalog["schema_objects"]]
    added = [descriptor("lite", kind, name, table, step["to"], authorities[step["to"]])
             for step in migration["public_cli_runs"]["lite"]["steps"] if step["from"] >= catalog["format"]
             for kind, name, table in step["delta"]["added"]]
    rows = {row["id"]: row for row in (*pinned, *added)}
    require(len(rows) == len(pinned) + len(added), "Duplicate SQLite schema inventory ID")
    return rows


def sqlite_matrix_rows(inventory):
    return [
        {**{key: row[key] for key in ("id", "repository", "path", "disposition", "authority")},
         "symbol": row["name"],
         "justification": ("Preserve the complete pinned SQLite definition." if row["disposition"] == "KEEP" else
                           f"Add the reviewed SQLite object in the explicit copy upgrade to {row['introduced_in']}.")}
        for row in schema_descriptors(inventory).values()
    ]


def inspect_schema(connection, name):
    version, = connection.execute("PRAGMA main.user_version").fetchone()
    app_id, = connection.execute("PRAGMA main.application_id").fetchone()
    integrity = connection.execute("PRAGMA quick_check").fetchall()
    foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
    objects = [list(row) for row in connection.execute(
        "SELECT type, name, tbl_name, sql FROM main.sqlite_schema "
        "WHERE name NOT GLOB 'sqlite_*' ORDER BY type, name",
    )]
    require(app_id == 0x4F50554C and integrity == [("ok",)] and not foreign_keys,
            f"Invalid SQLite fixture {name}")
    digest = sha256(json.dumps(objects, ensure_ascii=True).encode()).hexdigest()
    return {"version": version, "sha256": digest, "objects": len(objects)}, objects


def inspect_disposable_schema(database):
    original = sha256(database.read_bytes()).hexdigest()
    for suffix in ("-wal", "-journal"):
        sidecar = database.with_name(database.name + suffix)
        require(not sidecar.exists() or not sidecar.stat().st_size, f"Uncheckpointed SQLite fixture: {database.name}")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
        schema = inspect_schema(connection, database.name)
    require(sha256(database.read_bytes()).hexdigest() == original, f"SQLite fixture changed: {database.name}")
    return schema


def read_storage_artifact(archive, proof):
    data = archive.read(proof["member"])
    require(sha256(data).hexdigest() == proof["sha256"], f"Changed SQLite evidence: {proof['member']}")
    return data


def verify_sqlite_schema_inventory(root, descriptors, matrix, entries, *, verify_artifacts):
    inventory = root / "inventory"
    report = read_json(root / REPORT)
    catalog = read_json(inventory / CATALOG)
    migration = read_json(inventory / MIGRATIONS)
    latest = read_json(inventory / "r5-task-threshold-labels-verification.json")
    require(report["baseline_community_commit"] == catalog["baseline_community_commit"] == migration["tagged_community"]
            and report["wheel"] == migration["wheel"] == latest["wheel"]
            and report["wheel_source_commit"] == migration["wheel_source_commit"] == latest["source_commit"]
            and report["original_stores_used"] is False, "SQLite object inventory used another tag, wheel or store")
    with (root / OBJECTS).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == FIELDS.split(), "Unexpected SQLite object inventory columns")
        rows = list(reader)
    indexed = {row["id"]: row for row in rows}
    require(len(indexed) == len(rows) and indexed.keys() == descriptors.keys(), "Incomplete SQLite object census")
    links = {identity for identity, entry in entries.items() if REPORT in entry["evidence"]}
    require(links == indexed.keys(), "SQLite object evidence is missing or linked to an unrelated surface")
    for identity, expected in descriptors.items():
        row = indexed[identity]
        digest = row["sql_sha256"]
        require(len(digest) == 64 and all(char in "0123456789abcdef" for char in digest)
                and row == {**expected, "sql_sha256": expected["sql_sha256"] or digest}
                and all(matrix[identity][key] == row[key] for key in ("repository", "path", "authority", "disposition"))
                and matrix[identity]["symbol"] == row["name"] and OBJECTS in entries[identity]["evidence"],
                f"Invalid SQLite object row {identity}")
    metrics = {status: dict(sorted(Counter(row["kind"] for row in rows if row["disposition"] == status).items()))
               for status in ("KEEP", "MODIFY")}
    require(report["objects_by_disposition"] == metrics, "SQLite object counts differ from the catalog")

    replay = migration["replay"]
    steps = replay["public_cli_runs"]
    known_databases = {"tagged": steps["tagged"]["steps"][-1]["output_database"]}
    known_databases.update({str(step["to"]): step["output_database"] for step in steps["lite"]["steps"]
                           if step["to"] >= catalog["format"]})
    captures = report["databases"]
    current_homes = {"initialized", "backup", "restored"}
    require(captures.keys() == known_databases.keys() | current_homes
            and all(captures[name]["database"] == proof for name, proof in known_databases.items()),
            "SQLite object census does not use the audited migration artifacts")
    versions = {name: max(map(int, replay["contracts"])) for name in current_homes}
    versions.update({"tagged": catalog["format"], **{name: int(name) for name in known_databases if name != "tagged"}})
    for name, capture in captures.items():
        version = versions[name]
        require(capture["schema"] == {"version": version, **replay["contracts"][str(version)]},
                f"SQLite object capture disagrees with the contract for {name}")
    if verify_artifacts:
        require(report["artifact_bundle"] == migration["artifact_bundle"], "The SQLite reports cite different archives")
        with ZipFile(verify_file(root, report["artifact_bundle"])) as archive:
            smoke = report["backup_smoke"]
            manifest = json.loads(read_storage_artifact(archive, smoke["manifest"]))
            result = json.loads(read_storage_artifact(archive, smoke["result"]))
            upload = read_storage_artifact(archive, smoke["restored_upload"])
            backup = captures["backup"]["database"]
            require(manifest["database"] == "data/pulse.db"
                    and backup["member"] == "smoke/backup/home/data/pulse.db"
                    and backup["sha256"] == manifest["sha256"][manifest["database"]]
                    and sha256(upload).hexdigest() == manifest["sha256"]["uploads/local-smoke-fixture.bin"]
                    and result["provenance"]["wheel_sha256"] == replay["wheel"]["sha256"]
                    and result["runtime"]["tools"] == 19 and result["runtime"]["resources"] == 8
                    and result["backup_source_files"] == len(manifest["sha256"])
                    and all(result[key] for key in ("init", "restart", "preserved_unmarked_store",
                                                    "sqlite_backup_verified", "full_backup_verified", "full_backup_restored")),
                    "SQLite capture differs from the verified backup and restore manifest")
            pinned = {(kind, name): (table, sql) for kind, name, table, sql in catalog["schema_objects"]}
            for name, capture in captures.items():
                data = read_storage_artifact(archive, capture["database"])
                # SQLite WAL headers require a file even for a checkpointed snapshot.
                with NamedTemporaryFile(suffix=".db", delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(data)
                try:
                    observed, objects = inspect_disposable_schema(temporary)
                finally:
                    temporary.unlink()
                require(observed == capture["schema"], f"The archived schema does not match {name}")
                current = {(kind, name): (table, sql) for kind, name, table, sql in objects}
                require(all(current.get(key) == value for key, value in pinned.items()),
                        f"A pinned SQLite definition changed in {name}")
                added = {schema_identity("lite", kind, key): (table, sha256(sql.encode()).hexdigest())
                         for (kind, key), (table, sql) in current.items() if (kind, key) not in pinned}
                expected = {identity: (row["table"], row["sql_sha256"]) for identity, row in indexed.items()
                            if row["introduced_in"] and int(row["introduced_in"]) <= observed["version"]}
                require(added == expected, f"SQLite additions differ from the authorized objects in {name}")
    return {"by_disposition": metrics, "database_captures": len(captures), "rows": len(indexed)}
