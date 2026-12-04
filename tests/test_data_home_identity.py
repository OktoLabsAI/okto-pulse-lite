from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pulse_lite import cli
from pulse_lite.config import CommunitySettings
from pulse_lite.data_home import (
    IncompatibleDataHomeError,
    STORE_MARKER,
    assert_serve_data_home_ready,
    claim_lite_data_home,
    data_home_banner_lines,
)


@pytest.fixture(autouse=True)
def use_test_storage_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR"):
        monkeypatch.delenv(name, raising=False)


def _clear_data_home_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.delenv("OKTO_PULSE_HOME", raising=False)
    monkeypatch.delenv("DATA_DIR_ORIGIN", raising=False)


def test_data_home_origin_precedence_is_resolved_once(tmp_path, monkeypatch):
    _clear_data_home_env(monkeypatch)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")
    explicit = tmp_path / "explicit"
    data_dir = tmp_path / "data-dir"
    retired = tmp_path / "retired-home"
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("OKTO_PULSE_HOME", str(retired))

    settings = CommunitySettings(data_dir=str(explicit), _env_file=None)
    assert settings.data_dir == str(explicit.resolve())
    assert settings.data_dir_origin == "explicit"
    settings = CommunitySettings(_env_file=None)
    assert settings.data_dir == str(data_dir.resolve())
    assert settings.data_dir_origin == "DATA_DIR"

    monkeypatch.delenv("DATA_DIR")
    settings = CommunitySettings(_env_file=None)
    assert settings.data_dir == str((tmp_path / "user/.pulse-lite").resolve())
    assert settings.data_dir_origin == "default"
    assert not retired.exists()


def test_explicit_empty_data_dir_uses_default_without_old_alias(tmp_path, monkeypatch):
    _clear_data_home_env(monkeypatch)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")
    monkeypatch.setenv("DATA_DIR", "   ")
    retired = tmp_path / "retired-home"
    monkeypatch.setenv("OKTO_PULSE_HOME", str(retired))
    settings = CommunitySettings(data_dir="", _env_file=None)
    assert settings.data_dir == str((tmp_path / "user/.pulse-lite").resolve())
    assert settings.data_dir_origin == "default"
    assert not retired.exists()


def test_explicit_empty_data_dir_uses_current_environment(tmp_path, monkeypatch):
    _clear_data_home_env(monkeypatch)
    data_dir = tmp_path / "data-dir"
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    settings = CommunitySettings(data_dir="   ", _env_file=None)
    assert settings.data_dir == str(data_dir.resolve())
    assert settings.data_dir_origin == "DATA_DIR"


def test_retired_home_does_not_override_dotenv_data_dir(tmp_path, monkeypatch):
    _clear_data_home_env(monkeypatch)
    retired = tmp_path / "retired-home"
    dotenv_data = tmp_path / "dotenv-data"
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(f"DATA_DIR={dotenv_data}\n", encoding="utf-8")
    monkeypatch.setenv("OKTO_PULSE_HOME", str(retired))
    settings = CommunitySettings(_env_file=dotenv_path)
    assert settings.data_dir == str(dotenv_data.resolve())
    assert settings.data_dir_origin == "DATA_DIR"
    assert not retired.exists()


def test_dotenv_data_dir_equal_to_default_keeps_source_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_data_home_env(monkeypatch)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    default_home = tmp_path / ".pulse-lite"
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(f"DATA_DIR={default_home}\n", encoding="utf-8")

    settings = CommunitySettings(_env_file=dotenv_path)

    assert settings.data_dir == str(default_home.resolve())
    assert settings.data_dir_origin == "DATA_DIR"


def test_default_uninitialized_home_passes_without_creating_any_path(
    tmp_path: Path,
) -> None:
    data_home = tmp_path / "missing-default"
    settings = CommunitySettings(data_dir=str(data_home), _env_file=None)
    assert assert_serve_data_home_ready(settings) == data_home.resolve()
    assert not data_home.exists()


@pytest.mark.parametrize("origin", ["explicit", "DATA_DIR"])
def test_non_default_origins_allow_a_new_home(tmp_path: Path, origin: str) -> None:
    data_home = tmp_path / origin
    settings = CommunitySettings(data_dir=str(data_home), _env_file=None)
    settings.data_dir_origin = origin

    assert assert_serve_data_home_ready(settings) == data_home.resolve()
    assert not data_home.exists()


@pytest.mark.parametrize("origin", ["explicit", "DATA_DIR"])
def test_new_explicit_home_acquires_lock_with_resolved_origin(
    tmp_path: Path,
    origin: str,
) -> None:
    from pulse_lite import serve_lock

    data_home = tmp_path / f"new-{origin}"
    settings = SimpleNamespace(data_dir=str(data_home), data_dir_origin=origin)

    lock = serve_lock.acquire_serve_lock(settings)
    try:
        payload = json.loads(
            (data_home / serve_lock.LOCK_FILENAME).read_text(encoding="utf-8")
        )
        assert data_home.is_dir()
        assert payload["data_dir"] == str(data_home.resolve())
        assert payload["data_dir_origin"] == origin
    finally:
        lock.release()


def test_initialized_default_home_is_allowed(tmp_path: Path) -> None:
    from pulse_lite.serve_lock import acquire_serve_lock

    data_home = tmp_path / "initialized-default"
    settings = CommunitySettings(data_dir=str(data_home), _env_file=None)
    with acquire_serve_lock(settings):
        assert claim_lite_data_home(settings) == data_home.resolve()
    database = data_home / "data" / "pulse.db"
    database.parent.mkdir(parents=True)
    database.touch()

    assert assert_serve_data_home_ready(settings) == data_home.resolve()
    assert (data_home / STORE_MARKER).is_file()


def test_existing_unmarked_database_is_refused_without_writes(tmp_path: Path) -> None:
    home = tmp_path / "previous-store"
    database = home / "data" / "pulse.db"
    database.parent.mkdir(parents=True)
    previous = b"legacy SQLite fixture"
    database.write_bytes(previous)
    settings = CommunitySettings(data_dir=str(home), _env_file=None)

    with pytest.raises(IncompatibleDataHomeError, match="STORE_INCOMPATIBLE"):
        assert_serve_data_home_ready(settings)

    assert database.read_bytes() == previous
    assert not (home / STORE_MARKER).exists()


@pytest.mark.parametrize("suffix", ["", "-wal", "-shm", "-journal"], ids=["database", "wal", "shm", "journal"])
def test_claimed_home_refuses_shared_sqlite_files(tmp_path: Path, suffix: str) -> None:
    from pulse_lite.serve_lock import acquire_serve_lock

    home = tmp_path / "lite"
    settings = CommunitySettings(data_dir=str(home), _env_file=None)
    with acquire_serve_lock(settings):
        claim_lite_data_home(settings)
    marker = (home / STORE_MARKER).read_bytes()

    original = tmp_path / f"previous.db{suffix}"
    original.write_bytes(b"previous store contents")
    local = home / "data" / f"pulse.db{suffix}"
    local.parent.mkdir()
    local.hardlink_to(original)
    assert local.lstat().st_nlink == 2

    with pytest.raises(IncompatibleDataHomeError, match="STORE_INCOMPATIBLE: SQLite file is linked"):
        assert_serve_data_home_ready(settings)

    assert original.read_bytes() == b"previous store contents"
    assert (home / STORE_MARKER).read_bytes() == marker


def test_fresh_default_serve_claims_home_and_prints_identity_before_urls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pulse_lite import config as community_config
    from pulse_lite import main as community_main

    data_home = tmp_path / "existing-default"
    settings = CommunitySettings(data_dir=str(data_home), _env_file=None)
    settings.data_dir_origin = "default"

    monkeypatch.delenv("OKTO_PULSE_TERMS_ACCEPTED", raising=False)
    monkeypatch.setattr(community_config, "CommunitySettings", lambda: settings)
    monkeypatch.setattr(cli, "_is_port_in_use", lambda _port: False)
    monkeypatch.setattr(community_main, "run", lambda: 0)

    cli.cmd_serve(SimpleNamespace(api_port=38110, mcp_port=38111, accept_terms=False))

    output = capsys.readouterr().out
    assert (data_home / STORE_MARKER).is_file()
    assert output.index("Data home:") < output.index("http://127.0.0.1:38110")
    assert output.index("Source: default") < output.index("http://127.0.0.1:38110")


def test_banner_always_names_resolved_home_and_source(tmp_path: Path) -> None:
    settings = SimpleNamespace(
        data_dir=str(tmp_path / "pulse-home"),
        data_dir_origin="default",
    )

    lines = data_home_banner_lines(settings)

    assert lines[0] == f"Data home: {(tmp_path / 'pulse-home').resolve()}"
    assert lines[1] == "Source: default"


def test_cmd_serve_refuses_upstream_home_before_port_or_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pulse_lite import config as community_config
    from pulse_lite import serve_lock

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    data_home = tmp_path / ".okto-pulse"

    class Settings:
        data_dir = str(data_home)
        data_dir_origin = "default"

    monkeypatch.setattr(community_config, "CommunitySettings", Settings)
    monkeypatch.setattr(
        cli,
        "_is_port_in_use",
        lambda _port: pytest.fail("port probes must run after data-home preflight"),
    )
    monkeypatch.setattr(
        serve_lock,
        "acquire_serve_lock",
        lambda _settings: pytest.fail("serve lock must not be acquired"),
    )

    before_ports = {
        "OKTO_PULSE_PORT": "before-api",
        "OKTO_PULSE_MCP_PORT": "before-mcp",
    }
    for key, value in before_ports.items():
        monkeypatch.setenv(key, value)

    with pytest.raises(IncompatibleDataHomeError, match="STORE_INCOMPATIBLE"):
        cli.cmd_serve(
            SimpleNamespace(api_port=38100, mcp_port=38101, accept_terms=False)
        )

    assert {key: __import__("os").environ[key] for key in before_ports} == before_ports
    assert not data_home.exists()


def test_main_run_refuses_upstream_home_before_lock_or_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pulse_lite import main as community_main
    from pulse_lite import serve_lock

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    data_home = tmp_path / ".okto-pulse"

    class Settings:
        data_dir = str(data_home)
        data_dir_origin = "default"

    monkeypatch.setattr(community_main, "CommunitySettings", Settings)
    monkeypatch.setattr(
        community_main,
        "_enable_native_crash_diagnostics",
        lambda: pytest.fail("crash diagnostics must run after data-home preflight"),
    )
    monkeypatch.setattr(
        serve_lock,
        "acquire_serve_lock",
        lambda _settings: pytest.fail("serve lock must not be acquired"),
    )

    assert community_main.run() == 2
    assert "STORE_INCOMPATIBLE" in capsys.readouterr().err
    assert not data_home.exists()


def test_status_does_not_confirm_a_port_only_listener(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pulse_lite import config as community_config

    data_home = tmp_path / "status-home"

    class Settings:
        data_dir = str(data_home)
        data_dir_origin = "explicit"

    monkeypatch.setattr(community_config, "CommunitySettings", Settings)
    monkeypatch.setattr(cli, "_is_port_in_use", lambda _port: True)

    cli.cmd_status(SimpleNamespace(api_port=38100, mcp_port=38101))

    output = capsys.readouterr().out
    assert "Runtime identity: unknown" in output
    assert "identity confirmed" not in output.lower()


def test_status_runtime_identity_matrix_confirms_only_live_fresh_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pulse_lite import config as community_config
    from pulse_lite import serve_lock

    args = SimpleNamespace(api_port=38120, mcp_port=38121)

    def run_status(settings: SimpleNamespace, *, ports_up: bool) -> str:
        monkeypatch.setattr(community_config, "CommunitySettings", lambda: settings)
        monkeypatch.setattr(cli, "_is_port_in_use", lambda _port: ports_up)
        cli.cmd_status(args)
        return capsys.readouterr().out

    live = SimpleNamespace(
        data_dir=str(tmp_path / "live"),
        data_dir_origin="explicit",
    )
    lock = serve_lock.acquire_serve_lock(live)
    try:
        confirmed = run_status(live, ports_up=True)
    finally:
        lock.release()

    stale = SimpleNamespace(
        data_dir=str(tmp_path / "stale"),
        data_dir_origin="explicit",
    )
    stale_path = Path(stale.data_dir)
    stale_path.mkdir()
    (stale_path / serve_lock.LOCK_FILENAME).write_text(
        json.dumps(
            {
                "schema_version": 2,
                "instance_id": "stale-instance",
                "pid": 424242,
                "data_dir": str(stale_path.resolve()),
                "data_dir_origin": "explicit",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "heartbeat_at": (
                    datetime.now(timezone.utc)
                    - timedelta(seconds=serve_lock.HEARTBEAT_TTL_SECONDS + 5)
                ).isoformat(),
                "heartbeat_ttl_seconds": serve_lock.HEARTBEAT_TTL_SECONDS,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(serve_lock, "_pid_is_running", lambda _pid: False)
    stopped = run_status(stale, ports_up=False)

    missing_created = SimpleNamespace(
        data_dir=str(tmp_path / "missing-created"),
        data_dir_origin="explicit",
    )
    missing_created_path = Path(missing_created.data_dir)
    missing_created_path.mkdir()
    (missing_created_path / serve_lock.LOCK_FILENAME).write_text(
        json.dumps(
            {
                "schema_version": 2,
                "instance_id": "missing-created-instance",
                "pid": 424242,
                "data_dir": str(missing_created_path.resolve()),
                "data_dir_origin": "explicit",
                "heartbeat_at": datetime.now(timezone.utc).isoformat(),
                "heartbeat_ttl_seconds": serve_lock.HEARTBEAT_TTL_SECONDS,
            }
        ),
        encoding="utf-8",
    )
    identity_mismatch = run_status(missing_created, ports_up=True)

    corrupt = SimpleNamespace(
        data_dir=str(tmp_path / "corrupt"),
        data_dir_origin="explicit",
    )
    corrupt_path = Path(corrupt.data_dir)
    corrupt_path.mkdir()
    (corrupt_path / serve_lock.LOCK_FILENAME).write_text('{"pid":', encoding="utf-8")
    monkeypatch.setattr(serve_lock.time, "sleep", lambda _seconds: None)
    unreadable = run_status(corrupt, ports_up=False)

    port_only = SimpleNamespace(
        data_dir=str(tmp_path / "port-only"),
        data_dir_origin="explicit",
    )
    unknown = run_status(port_only, ports_up=True)

    outputs = (confirmed, stopped, identity_mismatch, unreadable, unknown)
    assert sum("Runtime identity: confirmed" in output for output in outputs) == 1
    assert "Runtime identity: stopped" in stopped
    assert "Runtime identity: identity mismatch" in identity_mismatch
    assert "Runtime identity: unreadable" in unreadable
    assert "Runtime identity: unknown" in unknown
