"""Capture a stopped, initialized Pulse Lite home with verified file hashes."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath
import re
import sqlite3
from tempfile import mkdtemp

from filelock import FileLock

from pulse_lite import serve_lock
from pulse_lite.adapters.filesystem_erasure import (
    fsync_directory,
    reject_filesystem_alias_ancestry,
    remove_contained_tree,
    validate_scope_id,
)
from pulse_lite.data_home import STORE_FORMAT, STORE_MARKER
from pulse_lite.adapters.recovery_runtime_fence import offline_recovery_window
from pulse_lite.adapters.relational_recovery_snapshot import (
    _digest,
    create_sqlite_recovery_snapshot,
    verify_sqlite_recovery_snapshot,
)


def _copy_checked(source: Path, target: Path) -> str:
    before = source.stat()
    digest = sha256()
    with source.open("rb") as reader, target.open("xb") as writer:
        while chunk := reader.read(1024 * 1024):
            digest.update(chunk)
            writer.write(chunk)
        writer.flush()
        os.fsync(writer.fileno())
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(f"Source changed during backup: {source.name}")
    if _digest(target) != digest.hexdigest():
        raise ValueError(f"Backup copy failed checksum verification: {target.name}")
    return digest.hexdigest()


def _raise_walk_error(error: OSError) -> None:
    raise error


def _copy_files(home: Path, target: Path, excluded: set[Path]) -> dict[str, str]:
    checksums = {}
    for directory, children, files in os.walk(home, onerror=_raise_walk_error):
        source = Path(directory)
        relative = source.relative_to(home)
        destination = target / relative
        reject_filesystem_alias_ancestry(source)
        destination.mkdir(mode=0o700, exist_ok=True)
        children.sort()
        for name in children:
            reject_filesystem_alias_ancestry(source / name)
        for name in sorted(files):
            path = source / name
            if path in excluded:
                continue
            reject_filesystem_alias_ancestry(path)
            if not path.is_file():
                raise ValueError(f"Unsupported file in Pulse Lite home: {relative / name}")
            checksums[(relative / name).as_posix()] = _copy_checked(path, destination / name)
    return checksums


def create_home_backup(
    home: Path, database: Path, graph_root: Path, output: Path, *, snapshot_id: str,
) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", snapshot_id):
        raise ValueError("Invalid backup name")
    reject_filesystem_alias_ancestry(output)
    output = output.resolve()
    original_home = (Path.home() / ".okto-pulse").resolve()
    if output.is_relative_to(home) or output.is_relative_to(original_home):
        raise ValueError("Choose a backup directory outside the Pulse Lite and Pulse data homes")
    if not output.is_dir():
        raise ValueError("Choose an existing private backup directory")
    final = output / snapshot_id
    reject_filesystem_alias_ancestry(final)
    lock = output / ".pulse-lite-backup.lock"
    reject_filesystem_alias_ancestry(lock)
    db_relative = database.relative_to(home)
    graph_root.relative_to(home)
    runtime_roots = (home, graph_root) if graph_root != home and graph_root.is_dir() else (home,)

    with offline_recovery_window(runtime_roots), FileLock(str(lock), timeout=60):
        if final.exists():
            raise FileExistsError("The backup name is already in use")
        stage = Path(mkdtemp(prefix=f".{snapshot_id}.", suffix=".partial", dir=output))
        try:
            relational = create_sqlite_recovery_snapshot(database, stage, snapshot_id="relational")
            sql_facts = verify_sqlite_recovery_snapshot(relational)
            captured_home = stage / "home"
            excluded = {database, *(Path(str(database) + suffix) for suffix in ("-wal", "-shm", "-journal"))}
            for root in runtime_roots:
                excluded.update((root / serve_lock.LOCK_FILENAME, root / serve_lock._ACQUIRE_MUTEX_FILENAME))
            hashes = _copy_files(home, captured_home, excluded)
            restored_db = captured_home / db_relative
            (relational.directory / sql_facts["database_file"]).rename(restored_db)
            if _digest(restored_db) != relational.database_sha256:
                raise ValueError("SQLite backup copy failed checksum verification")
            hashes[db_relative.as_posix()] = relational.database_sha256
            remove_contained_tree(relational.directory, base_dir=stage)
            (stage / ".relational-recovery.lock").unlink(missing_ok=True)
            manifest = {
                "format": "pulse-lite-home-backup/1",
                "snapshot_id": snapshot_id,
                "database": db_relative.as_posix(),
                "sqlite": sql_facts,
                "sha256": hashes,
            }
            encoded = json.dumps(manifest, sort_keys=True).encode("utf-8")
            with (stage / "manifest.json").open("xb") as manifest_file:
                manifest_file.write(encoded)
                manifest_file.flush()
                os.fsync(manifest_file.fileno())
            for directory, _, _ in os.walk(stage, topdown=False, onerror=_raise_walk_error):
                fsync_directory(Path(directory))
            # The backup root lock serializes cooperating publishers.
            if final.exists():
                raise FileExistsError("The backup name is already in use")
            stage.rename(final)
            fsync_directory(output)
            return {
                "directory": str(final),
                "manifest_sha256": sha256(encoded).hexdigest(),
                "database_sha256": relational.database_sha256,
            }
        finally:
            if stage.exists():
                remove_contained_tree(stage, base_dir=output)


def _relative_path(value: object) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("Invalid relative path in the backup")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or PureWindowsPath(value).drive:
        raise ValueError("Invalid relative path in the backup")
    return Path(*path.parts)


def _restore_attachment_paths(
    database: Path, staged: Path, destination: Path, uploads: Path, hashes: dict[str, str],
) -> int:
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute("""
            SELECT attachments.id, attachments.path, attachments.filename, attachments.size, boards.id
            FROM attachments
            LEFT JOIN cards ON cards.id = attachments.card_id
            LEFT JOIN boards ON boards.id = cards.board_id
            ORDER BY attachments.id
        """)
        updated = 0
        for attachment_id, old_path, filename, size, board_id in rows:
            if not board_id or validate_scope_id(board_id) != board_id:
                raise ValueError("An attachment has no valid board in the backup")
            filename_path = _relative_path(filename)
            if len(filename_path.parts) != 1:
                raise ValueError("An attachment has an invalid filename in the backup")
            relative = uploads / board_id / filename_path
            encoded = relative.as_posix()
            if encoded not in hashes or (staged / relative).stat().st_size != size:
                raise ValueError("An attachment object is missing or has the wrong size")
            recorded = PureWindowsPath(old_path) if PureWindowsPath(old_path).is_absolute() else PurePosixPath(old_path)
            if (
                not recorded.is_absolute() or ".." in recorded.parts
                or tuple(recorded.parts[-len(relative.parts):]) != relative.parts
            ):
                raise ValueError("An attachment path disagrees with its captured object")
            connection.execute(
                "UPDATE attachments SET path = ? WHERE id = ?",
                (str(destination / relative), attachment_id),
            )
            updated += 1
        if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("The restored SQLite copy failed integrity verification")
        connection.commit()
    return updated


def restore_home_backup(snapshot: Path, destination: Path) -> dict:
    """Verify and publish a restored home at a fresh destination."""
    from pulse_lite.adapters.current_relational_schema import current_schema_contract, require_current_database_file

    snapshot = snapshot.expanduser()
    destination = destination.expanduser()
    reject_filesystem_alias_ancestry(snapshot)
    reject_filesystem_alias_ancestry(destination)
    snapshot = snapshot.resolve(strict=True)
    destination = destination.resolve()
    if destination.is_relative_to(snapshot) or destination.is_relative_to((Path.home() / ".okto-pulse").resolve()):
        raise ValueError("Choose a new directory outside the backup and the original Pulse home")
    if any((parent / STORE_MARKER).exists() for parent in destination.parents):
        raise ValueError("Choose a destination outside an initialized Pulse Lite home")
    if not destination.parent.is_dir():
        raise ValueError("Choose an existing private parent directory for the restored home")
    manifest_file = snapshot / "manifest.json"
    reject_filesystem_alias_ancestry(manifest_file)
    encoded = manifest_file.read_bytes()
    manifest = json.loads(encoded)
    if not isinstance(manifest, dict) or manifest.get("format") != "pulse-lite-home-backup/1":
        raise ValueError("Use a full Pulse Lite home backup")
    hashes = manifest.get("sha256")
    if not isinstance(hashes, dict) or not hashes:
        raise ValueError("The backup has no file checksums")
    db_relative = _relative_path(manifest.get("database"))
    if db_relative.as_posix() not in hashes or STORE_MARKER not in hashes:
        raise ValueError("The backup is missing its database or store marker")

    lock = destination.parent / ".pulse-lite-restore.lock"
    reject_filesystem_alias_ancestry(lock)
    with FileLock(str(lock), timeout=60):
        if destination.exists():
            raise FileExistsError("The restore destination already exists")
        stage = Path(mkdtemp(prefix=f".{destination.name}.", suffix=".partial", dir=destination.parent))
        try:
            captured_home = snapshot / "home"
            reject_filesystem_alias_ancestry(captured_home)
            if not captured_home.is_dir() or _copy_files(captured_home, stage, set()) != hashes:
                raise ValueError("Backup contents failed checksum verification")
            identity = json.loads((stage / STORE_MARKER).read_text(encoding="utf-8"))
            if not isinstance(identity, dict) or identity.get("format") != STORE_FORMAT or _relative_path(identity.get("database")) != db_relative:
                raise ValueError("The backup store marker disagrees with the captured database")
            database = stage / db_relative
            require_current_database_file(f"sqlite+aiosqlite:///{database.as_posix()}", current_schema_contract())
            uploads = _relative_path(identity.get("uploads"))
            attachments = _restore_attachment_paths(database, stage, destination, uploads, hashes)
            database_sha256 = _digest(database)
            for directory, _, _ in os.walk(stage, topdown=False, onerror=_raise_walk_error):
                fsync_directory(Path(directory))
            if destination.exists():
                raise FileExistsError("The restore destination already exists")
            stage.rename(destination)
            fsync_directory(destination.parent)
            return {
                "directory": str(destination), "manifest_sha256": sha256(encoded).hexdigest(),
                "database_sha256": database_sha256, "restored_attachments": attachments,
            }
        finally:
            if stage.exists():
                remove_contained_tree(stage, base_dir=destination.parent)
