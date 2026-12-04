"""Recover an expired native consolidation claim in a disposable copy."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4

from stage_replay import serve, write_json

root = Path(__file__).resolve().parent
edition, workspace = sys.argv[1:]
assert edition in ("baseline", "lite")
source = root / edition / "home"
source_db, = source.rglob("pulse.db")
assert source_db.resolve().is_relative_to(source.resolve())
sys.path.insert(0, str(Path(workspace).resolve() / "scripts"))
from verify_lite_analytics_transport import http, isolated_environment
from verify_lite_kg_worker_recovery import BOARD_NAME, digest, observe, read_state

directory = root / (edition + "-recovery")
directory.mkdir()
home = directory / "home"
source_hash = digest(source_db)
shutil.copytree(source, home)
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home.resolve()) and digest(db) == source_hash

if edition == "lite":
    with (directory / "init.log").open("wb") as log:
        subprocess.run(
            [sys.executable, "-I", "-B", "-u", "-m", "pulse_lite.cli", "init", "--home", str(home)],
            cwd=directory, env=isolated_environment(), stdout=log, stderr=subprocess.STDOUT,
            timeout=180, check=True,
        )

with serve(edition, directory, home, 2, []) as origin:
    board = read_state(db, board_name=BOARD_NAME)["board_id"]
    http(origin, f"/boards/{board}/specs", payload={
        "title": "Third spec for recovery", "delivery_context": "greenfield",
    }, status=201)
