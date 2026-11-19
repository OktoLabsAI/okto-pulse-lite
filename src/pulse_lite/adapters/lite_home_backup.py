"""Capture a stopped, initialized Pulse Lite home with verified file hashes."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import mkdtemp

from filelock import FileLock

from pulse_lite import serve_lock
from pulse_lite.adapters.filesystem_erasure import (
    fsync_directory,
    reject_filesystem_alias_ancestry,
    remove_contained_tree,
)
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
