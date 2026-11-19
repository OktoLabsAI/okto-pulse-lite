"""F4: init retains admission and no longer accepts the reset-only bypass."""

from types import SimpleNamespace

import pytest

from pulse_lite import cli, config, serve_lock


def test_init_refuses_live_runtime_before_composition(tmp_path, monkeypatch, capsys):
    settings = SimpleNamespace(
        data_dir=str(tmp_path),
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'data/pulse.db').as_posix()}",
        kg_base_dir=str(tmp_path),
        upload_dir=str(tmp_path / "uploads"),
        metrics_dir=str(tmp_path / "metrics"),
    )
    monkeypatch.setattr(config, "CommunitySettings", lambda: settings)
    monkeypatch.setattr(
        cli,
        "_init_local_data",
        lambda *args, **kwargs: pytest.fail("live runtime reached composition"),
    )
    with serve_lock.ServeInstanceLock(tmp_path).acquire():
        with pytest.raises(SystemExit) as error:
            cli.cmd_init(SimpleNamespace())
    assert error.value.code == 2
    assert "ERROR [serve-lock]: refusing 'init'" in capsys.readouterr().err
    assert not (tmp_path / ".pulse-lite-store.json").exists()


def test_init_no_longer_accepts_reset_only_lock_capability(tmp_path):
    with serve_lock.ServeInstanceLock(tmp_path).acquire() as lock:
        with pytest.raises(TypeError, match="owned_serve_lock"):
            cli.cmd_init(SimpleNamespace(), owned_serve_lock=lock)
