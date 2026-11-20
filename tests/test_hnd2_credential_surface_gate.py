from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_SRC = Path(__file__).parent.parent / "src"
CORE_SRC = Path(__file__).parent.parent.parent / "okto-pulse-core" / "src"

for p in (str(REPO_SRC), str(CORE_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)


def test_hnd2_credential_surface_gate_real_tree_allows_only_governed_surfaces():
    from pulse_lite.adapters.credential_surface_gate import (
        run_community_credential_surface_gate,
    )

    report = run_community_credential_surface_gate()

    assert report.ok, f"unexpected credential surface violations: {report.violations}"
    assert report.scanned_root == "pulse_lite"
    allowed = {(f.file, f.function, f.kind, f.symbol) for f in report.findings}
    assert (
        "pulse_lite/seed.py",
        "seed_community_defaults",
        "return_secret",
        "api_key",
    ) in allowed
    assert not any(
        finding.kind == "persisted_agent_api_key_read"
        for finding in report.findings
        if finding.file == "pulse_lite/cli.py"
    )
    assert ("pulse_lite/cli.py", "_init_local_data._init._on_primary_committed",
            "stdout_secret", "api_key") in allowed
    assert all(f.allowlisted for f in report.findings)


@pytest.mark.parametrize("package", ["pulse_lite", "okto_pulse/community"])
def test_hnd2_credential_surface_gate_blocks_printing_agent_api_key(tmp_path, package):
    from pulse_lite.adapters.credential_surface_gate import (
        run_community_credential_surface_gate,
    )

    rogue = tmp_path / package / "rogue.py"
    rogue.parent.mkdir(parents=True)
    rogue.write_text(
        "def leak(agent):\n    print(agent.api_key)\n",
        encoding="utf-8",
    )

    report = run_community_credential_surface_gate(source_root=tmp_path)

    assert not report.ok
    kinds = {(f.kind, f.symbol) for f in report.violations}
    assert ("stdout_secret", "api_key") in kinds
    assert ("persisted_agent_api_key_read", "api_key") in kinds


def test_hnd2_credential_surface_gate_blocks_marker_mcp_json_interpolation(tmp_path):
    from pulse_lite.adapters.credential_surface_gate import (
        run_community_credential_surface_gate,
    )

    rogue = tmp_path / "okto_pulse" / "community" / "rogue.py"
    rogue.parent.mkdir(parents=True)
    rogue.write_text(
        "import json\n"
        "from pathlib import Path\n"
        "def export_marker(marker):\n"
        "    cfg = {'mcpServers': {'local': {\n"
        "        'url': f'http://127.0.0.1:8101/mcp?api_key={marker}'\n"
        "    }}}\n"
        "    Path('.mcp.json').write_text(json.dumps(cfg))\n",
        encoding="utf-8",
    )

    report = run_community_credential_surface_gate(source_root=tmp_path)

    assert not report.ok
    assert any(
        f.kind == "credential_interpolation" and f.symbol == "marker"
        for f in report.violations
    )


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.parametrize("deliver_primary", [True, False])
def test_hnd2_init_requires_primary_delivery_without_recovering_returned_key(
    tmp_path, monkeypatch, capsys, deliver_primary
):
    import core as core
    import pulse_lite.cli as cli
    import pulse_lite.adapters.composition as composition
    import pulse_lite.adapters.relational_schema_lifecycle as lifecycle
    import pulse_lite.adapters.sqlalchemy_database as database
    import pulse_lite.config as community_config
    import pulse_lite.main as community_main
    import pulse_lite.seed as community_seed
    import core.services.application_kg as application_kg
    from pulse_lite.cli import cmd_init

    persisted_marker = "sha256:must-not-be-printed"
    revealed_key = "dash_revealed_once"

    class Settings:
        def __init__(self):
            self.data_dir = str(tmp_path / "pulse")
            self.upload_dir = str(tmp_path / "pulse" / "uploads")
            self.kg_base_dir = str(tmp_path / "pulse" / "kg")
            self.metrics_dir = str(tmp_path / "pulse" / "metrics")
            self.database_url = f"sqlite+aiosqlite:///{(tmp_path / 'pulse/data/pulse.db').as_posix()}"
            self.mcp_port = 8101

    async def fake_init_db():
        return None

    async def fake_close_db():
        return None

    async def fake_seed(_db, *, on_primary_committed=None):
        board = SimpleNamespace(id="board-1", name="Board")
        agent = SimpleNamespace(name="Agent", api_key=persisted_marker)
        seeded = (board, agent, revealed_key)
        if deliver_primary and on_primary_committed is not None:
            on_primary_committed(*seeded)
        return seeded

    class _GraphSchema:
        async def ensure_bootstrapped(self, _board_id):
            return None

        async def current_version(self, _board_id):
            return "v1"

    class _GraphPath:
        def board_graph_path(self, _board_id):
            return str(tmp_path / "graph")

    from core.kg.interfaces.graph_runtime_store import (
        GraphRuntimeObservationState,
    )

    global_runtime = SimpleNamespace(
        state=lambda: SimpleNamespace(
            state=GraphRuntimeObservationState.PRESENT_READABLE_CANDIDATE,
            reason_code="readable_candidate",
            details={},
        )
    )
    registry = SimpleNamespace(
        config=SimpleNamespace(kg_base_dir=str(tmp_path / "pulse" / "kg")),
        graph_schema_manager=_GraphSchema(),
        graph_path_resolver=_GraphPath(),
        require_global_discovery_runtime=lambda: global_runtime,
    )

    monkeypatch.setattr(community_config, "CommunitySettings", Settings)
    monkeypatch.setattr(community_main, "_ensure_data_dir", lambda settings: None)
    monkeypatch.setattr(core, "configure_settings", lambda _settings: None)
    monkeypatch.setattr(core, "configure_auth", lambda _provider: None)
    monkeypatch.setattr(core, "configure_storage", lambda _provider: None)
    monkeypatch.setattr(composition, "community_storage_provider", lambda _path: None)
    monkeypatch.setattr(
        composition,
        "configure_community_kg_registry",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        cli, "_configure_community_relational_runtime", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(database, "init_db", fake_init_db)
    monkeypatch.setattr(database, "close_db", fake_close_db)
    monkeypatch.setattr(database, "get_session_factory", lambda: lambda: _FakeSession())
    monkeypatch.setattr(community_seed, "seed_community_defaults", fake_seed)
    monkeypatch.setattr(
        lifecycle, "register_community_relational_schema_lifecycle", lambda: None
    )
    monkeypatch.setattr(
        application_kg, "get_current_provider_registry", lambda: registry
    )

    async def fake_bootstrap_board_graph(_board_id: str) -> tuple[str, str]:
        return "board:board-1", "v1"

    monkeypatch.setattr(cli, "_bootstrap_board_graph", fake_bootstrap_board_graph)
    completed = []

    async def complete_seed_board_graph(_db, board_id):
        completed.append(board_id)

    monkeypatch.setattr(community_seed, "complete_seed_board_graph", complete_seed_board_graph)

    if deliver_primary:
        cmd_init(SimpleNamespace(mcp_port=8101, agents=None))
    else:
        with pytest.raises(RuntimeError, match="seed_primary_credential_not_delivered"):
            cmd_init(SimpleNamespace(mcp_port=8101, agents=None))

    captured = capsys.readouterr()
    assert (revealed_key in captured.out) is deliver_primary
    assert persisted_marker not in captured.out
    assert persisted_marker not in captured.err
    assert completed == (["board-1"] if deliver_primary else [])
