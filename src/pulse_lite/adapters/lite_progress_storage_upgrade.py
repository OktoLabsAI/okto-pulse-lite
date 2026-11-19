"""Explicit, source-preserving SQLite copies for Lite progress and corrections."""

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from .current_relational_schema import (
    SCHEMA_VERSION,
    StorageFormatError,
    _read_without_side_effects,
    current_schema_contract,
    inspect_current_schema,
)
from .historical_relational_schema import historical_schema_contract, inspect_historical_schema
from .sqlite_verification_currentness import install_verification_currentness_functions
from .storage_upgrade_v043 import StorageUpgradeError, _source_state, _table_fingerprint


_COPY_STEPS = {
    408: (409, frozenset({"lite_mutation_receipts", "lite_progress_results"})),
    409: (410, frozenset({"lite_corrective_links"})),
    410: (411, frozenset({"lite_card_progress_revisions"})),
}


def _convert_copy(connection, source, target, *, target_version, new_tables):
    before = {(row[0], row[1]): row for row in source.objects}
    after = {(row[0], row[1]): row for row in target.objects}
    if any(after.get(key) != row for key, row in before.items()):
        raise StorageUpgradeError("unsupported_schema_delta")
    additions = [row for key, row in after.items() if key not in before]
    if (
        {row[1] for row in additions if row[0] == "table"} != new_tables
        or any(row[0] not in {"table", "index", "trigger"} or row[2] not in new_tables for row in additions)
    ):
        raise StorageUpgradeError("unsupported_schema_delta")

    source_tables = sorted(row[1] for row in source.objects if row[0] == "table")
    preserved = {table: _table_fingerprint(connection, table) for table in source_tables}
    connection.execute("BEGIN IMMEDIATE")
    try:
        for row in sorted(additions, key=lambda record: (record[0] != "table", record[1])):
            connection.execute(row[3])
        connection.execute(f"PRAGMA main.user_version={target_version}")
        if {table: _table_fingerprint(connection, table) for table in source_tables} != preserved:
            raise StorageUpgradeError("source_rows_changed")
        if target_version == SCHEMA_VERSION:
            inspect_current_schema(connection.cursor(), target)
        else:
            inspect_historical_schema(connection.cursor(), target, version=target_version)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    return preserved, len(additions)


def upgrade_lite_progress_copy(source: Path, output: Path, *, source_version: int = 408) -> dict:
    source = Path(source).expanduser().resolve()
    output = Path(output).expanduser().resolve()
    if not source.is_file():
        raise StorageUpgradeError("source_file_required")
    if source == output or output.exists() or not output.parent.is_dir():
        raise StorageUpgradeError("unused_output_file_required")
    if source_version not in _COPY_STEPS:
        raise StorageUpgradeError("source_version")
    target_version, new_tables = _COPY_STEPS[source_version]
    if SCHEMA_VERSION < target_version:
        raise StorageUpgradeError("target_version")
    source_contract = historical_schema_contract(source_version)
    target = current_schema_contract() if target_version == SCHEMA_VERSION else historical_schema_contract(target_version)
    descriptor, filename = tempfile.mkstemp(prefix=".pulse-lite-progress-upgrade-", suffix=".db", dir=output.parent)
    os.close(descriptor)
    pending = Path(filename)
    try:
        original_state = _source_state(source)
        with _read_without_side_effects(source) as reader, closing(sqlite3.connect(pending)) as writer:
            inspect_historical_schema(reader.cursor(), source_contract, version=source_version)
            reader.backup(writer)
            if _source_state(source) != original_state:
                raise StorageUpgradeError("source_changed_during_copy")
            writer.execute("PRAGMA journal_mode=DELETE")
            writer.execute("PRAGMA foreign_keys=ON")
            writer.execute("PRAGMA synchronous=FULL")
            install_verification_currentness_functions(writer)
            inspect_historical_schema(writer.cursor(), source_contract, version=source_version)
            preserved, additions = _convert_copy(
                writer, source_contract, target, target_version=target_version, new_tables=new_tables,
            )

        with pending.open("r+b") as stream:
            os.fsync(stream.fileno())
        if _source_state(source) != original_state:
            raise StorageUpgradeError("source_changed_during_copy")
        os.link(pending, output)
        return {
            "contract_version": "lite-progress-storage-upgrade-copy/v1",
            "source_schema_version": source_version,
            "target_schema_version": target_version,
            "source_schema_sha256": source_contract.sha256,
            "target_schema_sha256": target.sha256,
            "source_database_unchanged": True,
            "objects_added": additions,
            "preserved_tables": preserved,
            "preserved_tables_sha256": sha256(json.dumps(preserved, sort_keys=True).encode()).hexdigest(),
            "output_database": str(output),
            "installation_switched": False,
        }
    except StorageFormatError as exc:
        raise StorageUpgradeError(exc.reason) from exc
    finally:
        pending.unlink(missing_ok=True)
        for suffix in ("-wal", "-shm", "-journal"):
            pending.with_name(pending.name + suffix).unlink(missing_ok=True)
