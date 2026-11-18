import json
import os
import socket
import subprocess
import sys

from pulse_lite.cli import main
from pulse_lite.config import resolve_home
from pulse_lite.startup import configuration, db_path, ensure_initialized, installation, locked


def test_status_backup_and_export_leave_absent_home_unmodified(tmp_path):
    home = tmp_path / "absent"
    for command in ("status", "backup", "export", "mcp-config"):
        assert main([command, "--home", os.fspath(home)]) == 1
        assert not home.exists()


def test_config_and_legacy_files_are_preserved(tmp_path):
    legacy_home = tmp_path / "legacy"
    legacy_home.mkdir()
    legacy = legacy_home / "pulse.db"
    legacy.write_bytes(b"Legacy installation")
    assert main(["init", "--home", os.fspath(legacy_home)]) == 1
    assert legacy.read_bytes() == b"Legacy installation"
    assert not db_path(legacy_home).exists()

    future_home = tmp_path / "future"
    future_home.mkdir()
    config = future_home / "config.json"
    config.write_bytes(b'{"product": "pulse-lite", "format_version": 999}')
    original = config.read_bytes()
    assert main(["init", "--home", os.fspath(future_home)]) == 1
    assert config.read_bytes() == original
    assert not db_path(future_home).exists()

    unknown_home = tmp_path / "unknown"
    db_path(unknown_home).parent.mkdir(parents=True)
    db_path(unknown_home).write_bytes(b"Unknown database")
    assert main(["init", "--home", os.fspath(unknown_home)]) == 1
    assert db_path(unknown_home).read_bytes() == b"Unknown database"


def test_incomplete_staging_and_config_recovery(tmp_path):
    home = tmp_path / "interrupted"
    db_path(home).parent.mkdir(parents=True)
    abandoned = db_path(home).parent / ".pulse-lite-staging"
    abandoned.write_bytes(b"incomplete staging")
    with locked(home):
        path, token, config = ensure_initialized(home)
    assert abandoned.read_bytes() == b"incomplete staging"
    assert path == db_path(home)
    (home / "config.json").unlink()
    with locked(home):
        _, new_token, restored_config = ensure_initialized(home)
    assert config == restored_config
    assert token == new_token


def test_local_connection_description_and_home_precedence(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", os.fspath(tmp_path / "old-pulse"))
    monkeypatch.setenv("PULSE_LITE_HOME", "from-environment")
    assert resolve_home() == (tmp_path / "from-environment").resolve()
    assert resolve_home(["explicit", "explicit/../explicit"]) == (tmp_path / "explicit").resolve()

    assert main(["--home", "explicit", "init", "--data-dir", "explicit"]) == 0
    capsys.readouterr()
    assert main(["mcp-config", "--home", "explicit", "--port", "18119"]) == 0
    output = json.loads(capsys.readouterr().out)
    server = output["mcpServers"]["pulse-lite"]
    assert server["url"] == "http://127.0.0.1:18119/mcp"
    assert server["headers"]["Authorization"].startswith("Bearer ")
    assert not list(tmp_path.glob("*.mcp.json"))
    assert not (tmp_path / "old-pulse").exists()
    assert configuration(tmp_path / "explicit")["port"] == 8110

    monkeypatch.delenv("PULSE_LITE_HOME")
    from pathlib import Path
    assert resolve_home() == (Path.home() / ".pulse-lite").resolve()


def test_occupied_port_keeps_a_valid_installation(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        process = subprocess.run(
            [sys.executable, "-m", "pulse_lite.cli", "serve", "--home", os.fspath(tmp_path), "--port", str(sock.getsockname()[1])],
            capture_output=True, text=True, timeout=15,
        )
        assert process.returncode == 1
        assert "bind" in process.stderr.lower()
        path, token = installation(tmp_path)
        assert path.is_file() and token


def test_process_restart_preserves_existing_configuration_and_board(tmp_path):
    from core.application.workspace import Workspace

    flags = ["--home", os.fspath(tmp_path)]
    assert main(["init", *flags]) == 0
    path, token = installation(tmp_path)
    settings = tmp_path / "config.json"
    stored = json.loads(settings.read_bytes())
    stored["server"]["port"] = 20123
    settings.write_text(json.dumps(stored), encoding="utf-8")
    created = Workspace(path).call("pulse_project_save", {"name": "Persistent", "purpose": "Reopen across processes"})

    restarted = subprocess.run([sys.executable, "-m", "pulse_lite.cli", "init", *flags], capture_output=True, timeout=15)
    assert restarted.returncode == 0, restarted.stderr
    assert installation(tmp_path) == (path, token)
    assert configuration(tmp_path)["port"] == 20123
    assert Workspace(path).call("pulse_list", {"scope_ref": "pulse-lite://workspace", "kind": "projects"})["data"]["items"] == [
        created["data"]["entity"]
    ]
