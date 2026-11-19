"""Incompatible installations fail with guidance and preserve their database."""
import json
import os
from pathlib import Path
import sqlite3
import site
import subprocess
import sys

import pytest


@pytest.mark.parametrize("command", ["init", "serve"])
@pytest.mark.parametrize("explicit", [False, True])
def test_incompatible_storage_guidance(tmp_path, command, explicit):
    home = tmp_path / "user"
    data = home / (".okto-pulse" if explicit else ".pulse-lite")
    db = data / "data" / "pulse.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE previous_data (value TEXT)")
        connection.execute("INSERT INTO previous_data VALUES ('preserve me')")
    if not explicit:
        (data / ".pulse-lite-store.json").write_text(json.dumps({
            "format": "pulse-lite-store/1",
            "database": "data/pulse.db",
            "graph": ".",
            "uploads": "uploads",
            "metrics": "metrics",
        }), encoding="utf-8")
    before = db.read_bytes()
    env = os.environ.copy()
    env["PYTHONUSERBASE"] = site.getuserbase()
    for key in ("DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR"):
        env.pop(key, None)
    env.update(USERPROFILE=str(home), HOME=str(home), OKTO_PULSE_NO_BANNER="1")
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    if explicit:
        env["DATA_DIR"] = str(data)
    result = subprocess.run(
        [sys.executable, "-m", "pulse_lite.cli", command],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert str(data) in result.stderr
    assert "pulse-lite init --home NEW_HOME" in result.stderr
    if explicit:
        assert "reserved for upstream Pulse" in result.stderr
    else:
        assert "storage_format_incompatible:version" in result.stderr
        assert "pulse-lite storage upgrade-copy --source-db ORIGINAL_DB --output-db NEW_DB" in result.stderr
        assert "does not switch the active installation" in result.stderr
    assert "Traceback" not in result.stderr
    assert db.read_bytes() == before
    assert not Path(str(db) + "-wal").exists()
    assert not Path(str(db) + "-shm").exists()
