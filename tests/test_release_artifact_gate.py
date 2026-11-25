"""Keep paired-release probes and the native recovery inventory under test."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_global_discovery_recovery_installed_e2e import (
    InstalledRelease,
    installed_release as installed_release,
)

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "scripts" / "release_artifact_gate.py"


@pytest.mark.asyncio
async def test_installed_recovery_e2e_inventory_matches_live_release_catalog() -> None:
    """Verify the shared release contract against the public Lite host in memory."""
    from fastmcp import Client

    from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
    from test_global_discovery_recovery_installed_e2e import _assert_mcp_inventory

    def unexpected_workspace_access(*_args, **_kwargs):
        pytest.fail("Listing the public release catalog accessed workspace data")

    manifest_path = REPO / "src/pulse_lite/resources/lite/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    host = build_lite_mcp_host(unexpected_workspace_access, unexpected_workspace_access)
    async with Client(host) as client:
        await _assert_mcp_inventory(client, manifest)


@pytest.fixture
def legacy_core_checkout(monkeypatch, tmp_path: Path) -> Path:
    checkout = tmp_path / "okto-pulse-core"
    (checkout / "src/okto_pulse/core").mkdir(parents=True)
    (checkout / "pyproject.toml").write_text(
        "[project]\nname = 'okto-pulse-core'\nversion = '0.4.2'\n", encoding="utf-8",
    )
    monkeypatch.setenv("OKTO_PULSE_CORE_REPO", str(checkout))
    return checkout


def test_ts24_historical_release_probe_keeps_its_paired_contract(legacy_core_checkout: Path) -> None:
    spec = importlib.util.spec_from_file_location("release_artifact_gate", GATE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.CORE_REPO == legacy_core_checkout
    with (module.CORE_REPO / "pyproject.toml").open("rb") as stream:
        assert module.EXPECTED_VERSION == tomllib.load(stream)["project"]["version"]
    assert module.EXPECTED_VERSION == "0.4.2"
    assert module.EXPECTED_GRAFX_VERSION == "0.0.8"
    assert module.GRAFX_WHEEL_ENV == "OKTO_E2E_GRAFX_WHEEL"
    assert module.GRAFX_REPO_ENV == "OKTO_E2E_GRAFX_REPO"
    assert module.EXPECTED_MCP_TOOL_COUNT == module.EXPECTED_CANONICAL_TOOL_COUNT == 288
    assert module.EXPECTED_TOOL_ALIAS_COUNT == 0
    assert module.EXPECTED_RESOURCE_COUNT == 54
    resource_manifest = json.loads(
        (REPO / "src/core/mcp/resources/ska_resource_manifest.json")
        .read_text(encoding="utf-8")
    )
    assert resource_manifest["resource_count"] == 22
    assert module.MINIMUM_SUPPORTED_PYTHON == (3, 11)
    assert module._is_core_checkout(module.CORE_REPO)
    assert "site-packages" not in str(module.CORE_REPO).lower()
    forbidden_names = {path.name for path in module.FORBIDDEN_CHECKOUT_ROOTS}
    assert "okto_labs_pulse_core" in forbidden_names
    assert "okto_labs_pulse_community" in forbidden_names
    assert "ska_tool_manifest.json" in module._INSTALLED_ORIGIN_PROBE
    assert "ska_resource_manifest.json" in module._INSTALLED_ORIGIN_PROBE
    assert "installed semantic-v2 reader contract mismatch" in (
        module._INSTALLED_ORIGIN_PROBE
    )
    assert 'metadata.distribution("okto-grafx")' in module._INSTALLED_ORIGIN_PROBE
    assert 'grafx_dist.read_text("direct_url.json")' in (module._INSTALLED_ORIGIN_PROBE)
    assert "__EXPECTED_" not in module._MCP_CLIENT_PROBE
    for tool in ("okto_pulse_get_decision_reviews", "okto_pulse_record_decision_reviews"):
        assert f'assert "{tool}" in names' in module._MCP_CLIENT_PROBE
    for probe in (module._INSTALLED_ORIGIN_PROBE, module._MCP_CLIENT_PROBE):
        assert "__EXPECTED_" not in probe
        assert '"0.3.3"' not in probe
        assert json.dumps(module.EXPECTED_VERSION) in probe
        compile(probe, "<installed-release-probe>", "exec")
    assert "installed runtime" in module._INSTALLED_RUNTIME_VERSION_PROBE
    assert 'metadata.version("pydantic")' in (module._INSTALLED_RUNTIME_VERSION_PROBE)
    assert 'metadata.version("okto-grafx")' in (module._INSTALLED_RUNTIME_VERSION_PROBE)
    assert module.RUNTIME_MATRIX_PROBE.is_file()
    runtime_probe = module.RUNTIME_MATRIX_PROBE.read_text(encoding="utf-8")
    assert '"coverage": "TS24-C11 covered"' in runtime_probe
    assert '"productive_grafx_materialized": False' in runtime_probe
    assert '"productive_grafx_purged": False' in runtime_probe
    assert '"family_projection_hashes": family_hashes' in runtime_probe
    assert "third_rerun_snapshot" in runtime_probe


def test_release_gate_rejects_unproved_bytes_before_product_probes(
    monkeypatch, tmp_path, legacy_core_checkout,
):
    spec = importlib.util.spec_from_file_location("release_gate_proof_order", GATE)
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    commands = []

    def run(command, **kwargs):
        commands.append(tuple(map(str, command)))
        if len(commands) > 3:
            pytest.fail("behavioral probe ran before successful payload proof")
        return SimpleNamespace(stdout=str(tmp_path / "venv/Lib/site-packages"))

    def reject_payload(**kwargs):
        assert len(commands) == 3  # venv, installation, stdlib path discovery
        assert "sysconfig" in commands[-1][2]
        raise gate.ReleaseArtifactGateError("installed payload differs from source")

    monkeypatch.setattr(gate, "_run", run)
    monkeypatch.setattr(gate, "_installed_payload_provenance", reject_payload)
    with pytest.raises(gate.ReleaseArtifactGateError, match="differs from source"):
        gate._installed_gate(
            "uv", tmp_path / "core.whl", tmp_path / "community.whl",
            tmp_path / "grafx.whl", tmp_path, offline=True,
        )


def test_release_gate_resolves_core_from_explicit_workspace_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    expected = workspace / "okto-pulse-core"
    (expected / "src" / "okto_pulse" / "core").mkdir(parents=True)
    (expected / "pyproject.toml").write_text(
        "[project]\nname = 'okto-pulse-core'\nversion = '0.0.0'\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("OKTO_PULSE_CORE_REPO", raising=False)
    monkeypatch.setenv("OKTO_PULSE_WORKSPACE_ROOT", str(workspace))

    spec = importlib.util.spec_from_file_location(
        "release_artifact_gate_workspace_resolution",
        GATE,
    )
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)

    assert gate.CORE_REPO == expected.resolve()


def test_release_gate_prefers_the_anchor_checkout_family(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    if REPO.name.casefold() == "okto_labs_pulse_community":
        expected = workspace / "okto_labs_pulse_core"
        stale = workspace / "okto-pulse-core"
    else:
        expected = workspace / "okto-pulse-core"
        stale = workspace / "okto_labs_pulse_core"
    for checkout in (stale, expected):
        (checkout / "src" / "okto_pulse" / "core").mkdir(parents=True)
        (checkout / "pyproject.toml").write_text(
            "[project]\nname = 'okto-pulse-core'\nversion = '0.0.0'\n",
            encoding="utf-8",
        )
    monkeypatch.delenv("OKTO_PULSE_CORE_REPO", raising=False)
    monkeypatch.setenv("OKTO_PULSE_WORKSPACE_ROOT", str(workspace))

    spec = importlib.util.spec_from_file_location(
        "release_artifact_gate_anchor_family_resolution",
        GATE,
    )
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)

    assert gate.COMMUNITY_REPO == REPO.resolve()
    assert gate.CORE_REPO == expected.resolve()


def test_release_gate_rejects_invalid_explicit_workspace_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("OKTO_PULSE_CORE_REPO", raising=False)
    monkeypatch.setenv("OKTO_PULSE_WORKSPACE_ROOT", str(tmp_path))

    spec = importlib.util.spec_from_file_location(
        "release_artifact_gate_invalid_workspace",
        GATE,
    )
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    with pytest.raises(
        RuntimeError,
        match="OKTO_PULSE_WORKSPACE_ROOT contains no valid Core checkout",
    ):
        spec.loader.exec_module(gate)


@pytest.mark.e2e
@pytest.mark.skipif(
    os.environ.get("OKTO_SKIP_RELEASE_ARTIFACT_GATE") == "1",
    reason="explicit operator opt-out: OKTO_SKIP_RELEASE_ARTIFACT_GATE=1",
)
def test_fresh_wheels_install_and_serve_from_isolated_venv(
    tmp_path: Path, request: pytest.FixtureRequest,
) -> None:
    """Qualify the current release layout with the full installed runtime matrix."""
    if (REPO / "src/pulse_lite/__init__.py").is_file():
        _verify_lite_release(tmp_path, request.getfixturevalue("installed_release"))
    else:
        _verify_historical_paired_release(tmp_path)


_LITE_RELEASE_ORIGINS = r"""
import hashlib
import inspect
import json
import sys
from importlib import metadata
from pathlib import Path
from zipfile import ZipFile

from packaging.specifiers import SpecifierSet

import core
import okto_grafx
import pulse_lite
from core.mcp import ska_resource_manifest, ska_tool_manifest
from core.ports.semantic_subject_projection import SemanticAssessmentV2ReadPort
from pulse_lite.adapters.sqlalchemy_semantic_guideline_v2 import (
    CommunitySqlAlchemySemanticGuidelineAssessmentV2,
)

version, python_requirement, wheel_path, grafx_sha256 = sys.argv[1:]
grafx_wheel = Path(wheel_path).resolve()
prefix = Path(sys.prefix).resolve()
assert sys.flags.isolated and prefix != Path(sys.base_prefix).resolve()
assert ".".join(str(part) for part in sys.version_info[:3]) in SpecifierSet(python_requirement)
for module in (core, okto_grafx, pulse_lite):
    assert Path(module.__file__).resolve().is_relative_to(prefix)

lite = metadata.distribution("okto-pulse-lite")
grafx = metadata.distribution("okto-grafx")
assert lite.version == version
assert SpecifierSet(lite.metadata["Requires-Python"]) == SpecifierSet(python_requirement)
assert grafx.version == "0.0.8" and grafx.files
assert metadata.version("pydantic")
direct = json.loads(grafx.read_text("direct_url.json"))
assert direct["url"] == grafx_wheel.as_uri()
assert hashlib.sha256(grafx_wheel.read_bytes()).hexdigest() == grafx_sha256
with ZipFile(grafx_wheel) as archive:
    members = [item for item in archive.infolist()
               if item.filename.startswith("okto_grafx/") and not item.is_dir()]
    assert members
    for item in members:
        path = Path(grafx.locate_file(item.filename)).resolve()
        assert path.is_relative_to(prefix) and path.read_bytes() == archive.read(item)

manifests = {
    "tool_count": (ska_tool_manifest.verify_checked_in_manifest(), 13),
    "resource_count": (ska_resource_manifest.verify_checked_in_manifest(), 22),
}
for key, (path, count) in manifests.items():
    assert path.resolve().is_relative_to(prefix)
    assert json.loads(path.read_text(encoding="utf-8"))[key] == count

port = inspect.signature(SemanticAssessmentV2ReadPort.get_current_semantic_assessment_v2)
reader = inspect.signature(CommunitySqlAlchemySemanticGuidelineAssessmentV2.get_current_semantic_assessment_v2)
assert port == reader and "subject_edition" in reader.parameters

frontend = Path(pulse_lite.__file__).resolve().parent / "frontend_dist"
label = "Pulse Lite \u00b7 Local edition \u00b7 v"
javascript = [path.read_text(encoding="utf-8") for path in frontend.rglob("*.js")]
about, = (source for source in javascript if label in source)
assert about.count(label) == 1 and version in about
print(json.dumps({"version": version, "python": list(sys.version_info[:3]),
                  "grafx": grafx.version, "grafx_sha256": grafx_sha256,
                  "semantic_reader": str(reader),
                  "native_manifests": {key: count for key, (_, count) in manifests.items()}}))
"""


def _verify_lite_release(tmp_path: Path, release: InstalledRelease) -> None:
    import scripts.verify_lite_wheel as wheel

    release.assert_artifact_hashes()
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    provenance = wheel.verify_installed_wheel(release.lite_wheel, REPO, release.python)
    assert provenance["version"] == version and provenance["wheel_sha256"] == release.lite_sha256
    assert provenance["installed_member_count"] > 0
    environment = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "DATABASE_URL", "KG_BASE_DIR",
                "UPLOAD_DIR", "METRICS_DIR", "API_KEY"):
        environment.pop(key, None)
    environment.update(DATA_DIR=str(tmp_path / "matrix-home"),
                       OKTO_PULSE_DATA_HOME=str(tmp_path / "matrix-home"),
                       KG_EMBEDDING_MODE="stub", PYTHONUTF8="1")

    def run(label: str, *argv: str) -> str:
        completed = subprocess.run(
            argv, cwd=tmp_path, env=environment, capture_output=True,
            text=True, encoding="utf-8", timeout=1200,
        )
        (tmp_path / f"{label}.log").write_text(
            completed.stdout + completed.stderr, encoding="utf-8"
        )
        assert completed.returncode == 0, f"{label} failed, see {tmp_path / (label + '.log')}"
        return completed.stdout

    python = str(release.python)
    origin = json.loads(run(
        "installed-origins", python, "-I", "-c", _LITE_RELEASE_ORIGINS,
        version, project["requires-python"], str(release.grafx_wheel), release.grafx_sha256,
    ))
    matrix_prefix = "INSTALLED_RUNTIME_MATRIX="
    matrix_output = run(
        "runtime-matrix", python, "-I", "-B", str(REPO / "scripts/release_runtime_matrix_probe.py"),
        "--work-dir", str(tmp_path / "matrix"),
    )
    matrix, = (json.loads(line.removeprefix(matrix_prefix)) for line in matrix_output.splitlines()
               if line.startswith(matrix_prefix))
    assert matrix["status"] == "passed"
    assert all(
        Path(path).is_relative_to(release.python.parent.parent)
        for path in matrix["module_origins"].values()
    )
    _assert_runtime_matrix(matrix)

    smoke = json.loads(run(
        "installed-smoke", sys.executable, "-B", str(REPO / "scripts/smoke_lite_wheel.py"),
        "--python", python, "--wheel", str(release.lite_wheel), "--source-root", str(REPO),
        "--workdir", str(tmp_path / "smoke"), "--startup-timeout", "240",
    ))
    assert smoke["version"] == f"pulse-lite {version}"
    assert smoke["provenance"] == provenance
    assert (smoke["runtime"]["tools"], smoke["runtime"]["resources"]) == (19, 8)
    assert smoke["runtime"]["authenticated_project_read"] and smoke["runtime"]["board_graph_ready"]
    assert smoke["init"] and smoke["restart"] and smoke["full_backup_restored"]
    result = {"origin": origin, "provenance": provenance, "runtime_matrix": matrix, "smoke": smoke}
    (tmp_path / "release-artifact-evidence.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def _verify_historical_paired_release(tmp_path: Path) -> None:
    work_dir = tmp_path / "release-artifact-gate"
    command = [sys.executable, str(GATE), "--work-dir", str(work_dir)]
    if os.environ.get("OKTO_RELEASE_ARTIFACT_OFFLINE") == "1":
        command.append("--offline")

    completed = subprocess.run(
        command,
        check=False,
        cwd=REPO,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=1200,
    )

    assert completed.returncode == 0, (
        f"release artifact gate failed\nstdout={completed.stdout[-4000:]}\n"
        f"stderr={completed.stderr[-4000:]}"
    )
    results = [
        line.removeprefix("RELEASE_ARTIFACT_GATE=")
        for line in completed.stdout.splitlines()
        if line.startswith("RELEASE_ARTIFACT_GATE=")
    ]
    assert len(results) == 1, completed.stdout[-4000:]
    evidence = json.loads(results[0])

    assert evidence["status"] == "passed"
    assert evidence["expected_version"] == "0.4.2"
    assert evidence["installed"]["runtime_version"]["python_major_minor"] == [3, 11]
    assert evidence["installed"]["runtime_version"]["required_major_minor"] == [3, 11]
    assert evidence["installed"]["runtime_version"]["pydantic"]
    assert evidence["installed"]["runtime_version"]["okto_grafx"] == "0.0.8"
    assert evidence["core_artifact_audit"]["forbidden_wheel_paths"] == []
    assert evidence["core_artifact_audit"]["missing_required_resources"] == []
    origin = evidence["installed"]["origin_probe"]
    assert origin["versions"]["grafx"] == "0.0.8"
    assert origin["distribution_file_counts"]["grafx"] > 0
    assert "site-packages" in origin["origins"]["okto_grafx"]
    assert origin["grafx_wheel_sha256"] == evidence["wheels"]["grafx"]["sha256"]
    assert origin["grafx_direct_url"]["url"].endswith(
        "/" + evidence["wheels"]["grafx"]["name"]
    )
    assert origin["about_version"] == "0.4.2"
    assert origin["ska_contract_manifests"]["tool_count"] == 13
    assert origin["ska_contract_manifests"]["resource_count"] == 22
    assert origin["semantic_v2_reader_contract"]["compatible"] is True
    assert "subject_edition" in origin["semantic_v2_reader_contract"]["signature"]
    assert len(origin["required_core_resources"]) == 2
    for distribution in ("core", "community"):
        provenance = evidence["installed"]["payload_provenance"][distribution]
        assert provenance["version"] == "0.4.2"
        assert provenance["commit"]
        assert provenance["repository_root"]
        assert provenance["wheel"]["sha256"]
        assert provenance["byte_identical"] is True
        assert provenance["byte_identical_member_count"] > 0
        assert len(set(provenance["chain_hashes"].values())) == 1
        assert provenance["mismatches"] == []
    _assert_runtime_matrix(evidence["installed"]["runtime_matrix"])
    assert evidence["installed"]["cli_version"] == (
        "okto-pulse 0.4.2 (okto-pulse-core 0.4.2)"
    )
    mcp_http = evidence["installed"]["mcp_http"]
    assert mcp_http["transport"] == "streamable-http-loopback"
    assert mcp_http["tool_count"] == 288
    assert mcp_http["canonical_tool_count"] == 288
    assert mcp_http["tool_alias_count"] == 0
    assert mcp_http["resource_count"] == 54
    assert mcp_http["ska_tool_count"] == 13
    assert (work_dir / "release-artifact-evidence.json").is_file()


def _assert_runtime_matrix(runtime_matrix: dict) -> None:
    assert runtime_matrix["status"] == "passed"
    sqlite = runtime_matrix["sqlite"]
    assert sqlite["fresh"]["foreign_key_errors"] == []
    assert sqlite["incompatible_storage"]["rejected"] is True
    assert sqlite["incompatible_storage"]["byte_identical"] is True
    assert sqlite["incompatible_storage"]["sidecars_unchanged"] is True
    assert sqlite["rerun"]["logical_sha256"] == sqlite["fresh"]["logical_sha256"]
    assert sqlite["crash_resume"]["logical_sha256"] == sqlite["fresh"]["logical_sha256"]
    concurrency = sqlite["concurrency"]
    assert concurrency["returncodes"] == [0, 0]
    assert concurrency["both_workers_succeeded"] is True
    assert concurrency["hash_identical_to_single"] is True
    assert (
        concurrency["third_rerun_snapshot"]["logical_sha256"]
        == concurrency["single_start_baseline"]["logical_sha256"]
    )
    assert sqlite["non_sqlite"]["rejected"] is True
    assert sqlite["non_sqlite"]["before_bootstrap"] is True
    kg_parity = runtime_matrix["kg_parity"]
    assert kg_parity["coverage"] == "TS24-C11 covered"
    assert kg_parity["artifact_families"] == [
        "story",
        "ideation",
        "refinement",
        "spec",
        "card",
    ]
    assert kg_parity["artifact_family_count"] == 5
    assert kg_parity["retired_sprint_rejected"] is True
    assert set(kg_parity["family_projection_hashes"]) == {
        "story", "ideation", "refinement", "spec", "card",
    }
    assert kg_parity["mismatches"] == []
    assert kg_parity["oracle"]["productive_grafx_materialized"] is False
    assert kg_parity["oracle"]["productive_grafx_purged"] is False
    assert all(
        family["match"] and family["incremental_sha256"] == family["rebuild_sha256"]
        for family in kg_parity["family_projection_hashes"].values()
    )
    assert kg_parity["ska"]["quality"] == "covered"
    assert kg_parity["ska"]["research_decision_ledger"] == "covered"
