"""Explicit, source-preserving SQLite 408 → 409 copy for Lite progress."""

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
from .historical_relational_schema import (
    FORMAT408_SHA256,
    historical_schema_contract,
    inspect_historical_schema,
)
from .sqlite_verification_currentness import install_verification_currentness_functions
from .storage_upgrade_v043 import StorageUpgradeError, _source_state, _table_fingerprint


_SOURCE_VERSION = 408
_TARGET_VERSION = 409
_NEW_TABLES = frozenset({"lite_mutation_receipts", "lite_progress_results"})


def _convert_copy(connection, source, target):
    before = {(row[0], row[1]): row for row in source.objects}
    after = {(row[0], row[1]): row for row in target.objects}
    if any(after.get(key) != row for key, row in before.items()):
        raise StorageUpgradeError("unsupported_schema_delta")
    additions = [row for key, row in after.items() if key not in before]
    if (
        {row[1] for row in additions if row[0] == "table"} != _NEW_TABLES
        or any(row[0] not in {"table", "index", "trigger"} or row[2] not in _NEW_TABLES for row in additions)
    ):
        raise StorageUpgradeError("unsupported_schema_delta")

    source_tables = sorted(row[1] for row in source.objects if row[0] == "table")
    preserved = {table: _table_fingerprint(connection, table) for table in source_tables}
    connection.execute("BEGIN IMMEDIATE")
    try:
        for row in sorted(additions, key=lambda record: (record[0] != "table", record[1])):
            connection.execute(row[3])
        connection.execute(f"PRAGMA main.user_version={_TARGET_VERSION}")
        if {table: _table_fingerprint(connection, table) for table in source_tables} != preserved:
            raise StorageUpgradeError("source_rows_changed")
        inspect_current_schema(connection.cursor(), target)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    return preserved, len(additions)


def upgrade_lite_progress_copy(source: Path, output: Path) -> dict:
    source = Path(source).expanduser().resolve()
    output = Path(output).expanduser().resolve()
    if not source.is_file():
        raise StorageUpgradeError("source_file_required")
    if source == output or output.exists() or not output.parent.is_dir():
        raise StorageUpgradeError("unused_output_file_required")
    if SCHEMA_VERSION != _TARGET_VERSION:
        raise StorageUpgradeError("target_version")
    source_contract = historical_schema_contract(_SOURCE_VERSION)
    target = current_schema_contract()
    descriptor, filename = tempfile.mkstemp(prefix=".pulse-lite-progress-upgrade-", suffix=".db", dir=output.parent)
    os.close(descriptor)
    pending = Path(filename)
    try:
        original_state = _source_state(source)
        with _read_without_side_effects(source) as reader, closing(sqlite3.connect(pending)) as writer:
            inspect_historical_schema(reader.cursor(), source_contract, version=_SOURCE_VERSION)
            reader.backup(writer)
            if _source_state(source) != original_state:
                raise StorageUpgradeError("source_changed_during_copy")
            writer.execute("PRAGMA journal_mode=DELETE")
            writer.execute("PRAGMA foreign_keys=ON")
            writer.execute("PRAGMA synchronous=FULL")
            install_verification_currentness_functions(writer)
            inspect_historical_schema(writer.cursor(), source_contract, version=_SOURCE_VERSION)
            preserved, additions = _convert_copy(writer, source_contract, target)

        with pending.open("r+b") as stream:
            os.fsync(stream.fileno())
        if _source_state(source) != original_state:
            raise StorageUpgradeError("source_changed_during_copy")
        os.link(pending, output)
        return {
            "contract_version": "lite-progress-storage-upgrade-copy/v1",
            "source_schema_version": _SOURCE_VERSION,
            "target_schema_version": _TARGET_VERSION,
            "source_schema_sha256": FORMAT408_SHA256,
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
