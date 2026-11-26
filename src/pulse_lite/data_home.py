"""Pulse Lite data-home identity and non-destructive startup preflight."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
from typing import Any

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

STORE_MARKER = ".pulse-lite-store.json"
STORE_FORMAT = "pulse-lite-store/1"


class IncompatibleDataHomeError(RuntimeError):
    """Raised before writing to an unowned or incompatible data home."""


def _assert_private_sqlite_files(database: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = database.with_name(database.name + suffix)
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise IncompatibleDataHomeError(
                f"STORE_INCOMPATIBLE: cannot inspect SQLite file {candidate.name}."
            ) from exc
        reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        if reparse or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise IncompatibleDataHomeError(
                f"STORE_INCOMPATIBLE: SQLite file is linked or not a regular file: {candidate.name}."
            )


def _identity(settings: Any, home: Path) -> dict[str, str]:
    try:
        url = make_url(settings.database_url)
    except ArgumentError as exc:
        raise IncompatibleDataHomeError("STORE_INCOMPATIBLE: invalid database URL.") from exc
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:" or url.query:
        raise IncompatibleDataHomeError("STORE_INCOMPATIBLE: Pulse Lite requires a local SQLite file.")

    paths = {
        "database": Path(url.database),
        "graph": Path(settings.kg_base_dir),
        "uploads": Path(settings.upload_dir),
        "metrics": Path(settings.metrics_dir),
    }
    identity = {"format": STORE_FORMAT}
    for name, path in paths.items():
        configured = path.expanduser()
        resolved = configured.resolve()
        if not resolved.is_relative_to(home) or (name == "database" and resolved == home):
            raise IncompatibleDataHomeError(
                f"STORE_INCOMPATIBLE: {name} must resolve inside the selected Pulse Lite home."
            )
        if name == "database":
            # A copied ownership marker cannot prove ownership of a shared inode.
            _assert_private_sqlite_files(configured)
        identity[name] = resolved.relative_to(home).as_posix()
    return identity


def assert_serve_data_home_ready(settings: Any) -> Path:
    """Validate the resolved home without creating or opening a database."""
    home = Path(settings.data_dir).expanduser().resolve()
    if home.is_relative_to((Path.home() / ".okto-pulse").resolve()):
        raise IncompatibleDataHomeError(
            f"STORE_INCOMPATIBLE: {home} is reserved for upstream Pulse. "
            "Select a new directory with 'pulse-lite init --home NEW_HOME'."
        )
    identity = _identity(settings, home)
    marker = home / STORE_MARKER
    if marker.is_symlink():
        raise IncompatibleDataHomeError("STORE_INCOMPATIBLE: the Pulse Lite store marker is a link.")
    if marker.exists():
        try:
            disk_identity = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise IncompatibleDataHomeError("STORE_INCOMPATIBLE: invalid Pulse Lite store marker.") from exc
        if disk_identity != identity:
            raise IncompatibleDataHomeError(
                "STORE_INCOMPATIBLE: the configured storage paths differ from the Pulse Lite store marker."
            )
    else:
        # Detect previous installations even if a different database path was
        # selected. Ownership is established only for a new store.
        managed = {"data", "graphs", "kg", "uploads", "metrics"} | {
            identity[key] for key in ("graph", "uploads", "metrics") if identity[key] != "."
        }
        populated = any(
            path.exists() and (not path.is_dir() or any(path.iterdir()))
            for path in (home / name for name in managed)
        )
        if populated or (home / identity["database"]).exists():
            raise IncompatibleDataHomeError(
                f"STORE_INCOMPATIBLE: existing data in {home} lacks a Pulse Lite store marker. "
                "Select a new directory with 'pulse-lite init --home NEW_HOME'."
            )
    return home


def claim_lite_data_home(settings: Any) -> Path:
    """Persist ownership under the serving lock before initializing storage."""
    home = assert_serve_data_home_ready(settings)
    marker = home / STORE_MARKER
    if marker.exists():
        return home
    temporary_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=home, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(_identity(settings, home), temporary, sort_keys=True)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, marker)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return home


def data_home_banner_lines(settings: Any) -> tuple[str, ...]:
    home = Path(settings.data_dir).expanduser().resolve()
    origin = str(getattr(settings, "data_dir_origin", "default"))
    return f"Data home: {home}", f"Source: {origin}"
