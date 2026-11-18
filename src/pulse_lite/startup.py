"""Initialize an isolated persistent installation under an exclusive lock."""
import json
import os
import secrets
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from core.contracts import validator
from core.storage import connect, initialize

DEFAULT_CONFIG = {"product": "pulse-lite", "format_version": 1,
                  "server": {"host": "127.0.0.1", "port": 8110}}


@contextmanager
def locked(home):
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory = home / "run"
    directory.mkdir(exist_ok=True, mode=0o700)
    with (directory / "instance.lock").open("a+b") as file:
        file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(f"The Pulse Lite home is already in use: {home}") from error
        yield


def db_path(home):
    return home / "data" / "pulse-lite.sqlite3"


def publish_file(temporary, destination):
    if os.name == "nt":
        temporary.rename(destination)
    else:
        # Linking the staged file is atomic and fails if the target exists.
        os.link(temporary, destination)


def configuration(home, *, create=False):
    from jsonschema import ValidationError

    path = home / "config.json"
    if not path.exists() and create:
        with NamedTemporaryFile(dir=home, prefix=".pulse-lite-config-", delete=False) as file:
            temporary = Path(file.name)
            file.write((json.dumps(DEFAULT_CONFIG, indent=2) + "\n").encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        try:
            publish_file(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    try:
        data = json.loads(path.read_bytes())
        validator("cli-config.schema.json").validate(data)
    except (json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"Invalid Pulse Lite configuration: {path}") from error
    return data["server"]


def installation(home, *, create=False):
    path = db_path(home)
    if any((home / relative).exists() for relative in ("pulse.db", "data/pulse.db", "data/pulse.db-wal")):
        raise ValueError("A legacy Pulse database is present. Select another home.")
    if not path.exists():
        if not create:
            raise ValueError(f"Pulse Lite home does not exist: {home}")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=path.parent, prefix=".pulse-lite-", delete=False) as file:
            temporary = Path(file.name)
        try:
            with closing(connect(temporary, existing=False)) as db:
                initialize(db, secrets.token_urlsafe(32))
            publish_file(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    try:
        with closing(connect(path)) as db:
            row = db.execute("SELECT product, token FROM installation WHERE singleton=1").fetchone()
            version = db.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError as error:
        raise ValueError("The existing database is not a recognized Lite installation.") from error
    if not row or row[0] != "okto-pulse-lite" or version != 1:
        raise ValueError("The existing database is not a recognized Lite installation.")
    return path, row[1]


def ensure_initialized(home):
    if (home / "config.json").exists():
        configuration(home)
    path, token = installation(home, create=True)
    with closing(connect(path)) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError(f"Pulse Lite database integrity check failed: {path}")
        db.execute("PRAGMA journal_mode=WAL")
    return path, token, configuration(home, create=True)
