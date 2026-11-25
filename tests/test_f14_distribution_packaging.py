from __future__ import annotations

from dataclasses import replace
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from zipfile import ZipFile

import pytest

from core.application.boundary.distribution_dependency_ownership import (
    LITE_DISTRIBUTION,
    audit_distribution_dependencies,
    build_lite_distribution_dependency_ledger,
)
from core.application.boundary.conformance_matrix import build_conformance_matrix
from core.application.boundary.dependency_conformance import audit_dependency_conformance
from scripts.verify_lite_wheel import verify_installed_wheel


REPO = Path(__file__).resolve().parents[1]

def _current_wheel() -> Path:
    """Resolve the wheel for this checkout's declared version."""
    version = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    filename = f"okto_pulse_lite-{version}-py3-none-any.whl"
    configured = os.environ.get("OKTO_F14_LITE_WHEEL")
    wheel = Path(configured) if configured else REPO / "dist" / filename
    assert wheel.name == filename, f'wheel must match current checkout: {filename}'
    assert wheel.is_file(), f"build the current Lite wheel first: {wheel}"
    return wheel.resolve()


def test_lite_declares_every_runtime_dependency_directly() -> None:
    report = audit_distribution_dependencies(core_repo=REPO, community_repo=REPO)

    assert report.ok, report.as_dict()
    direct = set(report.observed[LITE_DISTRIBUTION]["manifest"])
    assert {
        "aiosqlite",
        "anyio",
        "fastapi",
        "filelock",
        "httpx",
        "jsonschema",
        "mini-racer",
        "python-multipart",
        "sqlalchemy",
        "starlette",
    } <= direct
    assert {"okto-pulse", "okto-pulse-core"}.isdisjoint(direct)
    assert "py_mini_racer" in report.observed["core"]["source_imports"]
    assert "jsonschema" in report.observed["community"]["source_imports"]


def test_build_script_verifies_frontend_before_building_one_wheel() -> None:
    script = (REPO / "build.sh").read_text(encoding="utf-8").splitlines()
    attributes = (REPO / ".gitattributes").read_text(encoding="utf-8")
    assert "*.sh text eol=lf" in attributes.splitlines()
    assert (
        script.index("npm --prefix frontend ci")
        < script.index("npm --prefix frontend run build")
        < script.index("npm --prefix frontend run verify:frontend-dist")
        < script.index('uv build --wheel "$@"')
    )
    assert sum("build --wheel" in line for line in script) == 1


@pytest.fixture
def lite_conformance_tree(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "okto-pulse-lite"\ndependencies = ["requests"]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "okto-pulse-lite"\ndependencies = [{ name = "requests" }]\n',
        encoding="utf-8",
    )
    package = tmp_path / "src/core/domain"
    package.mkdir(parents=True)
    (package / "policy.py").write_text("VALUE = 1\n", encoding="utf-8")
    metadata = tmp_path / "METADATA"
    metadata.write_text(
        "Metadata-Version: 2.3\nName: okto-pulse-lite\nVersion: 0.4.3\nRequires-Dist: requests\n",
        encoding="utf-8",
    )
    return metadata


def test_conformance_accepts_edition_declaration_on_lite_package_surfaces(
    lite_conformance_tree: Path,
) -> None:
    root = lite_conformance_tree.parent
    report = audit_dependency_conformance(repo_root=root, wheel_metadata_path=lite_conformance_tree)
    assert report.ok, report.as_dict()
    assert "source" in report.surfaces_audited
    assert {
        finding.surface for finding in report.findings
        if finding.diagnostic_code == "edition_dependency_in_lite_distribution"
    } == {"manifest", "lock", "wheel"}

    manifest = root / "pyproject.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace('"requests"', '"requests", "numpy"'),
        encoding="utf-8",
    )
    report = audit_dependency_conformance(repo_root=root, wheel_metadata_path=lite_conformance_tree)
    assert [(row.surface, row.token) for row in report.violations] == [("manifest", "numpy")]


def test_conformance_rejects_core_use_of_edition_package_in_lite_tree(
    lite_conformance_tree: Path,
) -> None:
    root = lite_conformance_tree.parent
    (root / "src/core/domain/policy.py").write_text(
        "import requests\nfrom pulse_lite.cli import main\n",
        encoding="utf-8",
    )
    report = build_conformance_matrix(repo_root=root, wheel_metadata_path=lite_conformance_tree)
    assert not report.ok
    denied = {row.symbol_or_dependency for row in report.rows if row.severity == "blocking"}
    assert {"requests", "pulse_lite.cli"} <= denied


def test_conformance_reports_unclassified_lite_core_file(lite_conformance_tree: Path) -> None:
    root = lite_conformance_tree.parent
    (root / "src/core/new_surface.py").write_text("VALUE = 1\n", encoding="utf-8")
    report = build_conformance_matrix(repo_root=root, wheel_metadata_path=lite_conformance_tree)
    assert [(row.module, row.diagnostic_code) for row in report.rows if row.severity == "blocking"] == [
        ("core/new_surface.py", "unclassified_core_layer"),
    ]


def test_lite_conformance_refuses_foreign_wheel_metadata(lite_conformance_tree: Path) -> None:
    lite_conformance_tree.write_text(
        lite_conformance_tree.read_text(encoding="utf-8").replace("Name: okto-pulse-lite", "Name: okto-pulse-core"),
        encoding="utf-8",
    )
    report = audit_dependency_conformance(
        repo_root=lite_conformance_tree.parent, wheel_metadata_path=lite_conformance_tree,
    )
    assert [(row.surface, row.diagnostic_code) for row in report.violations] == [
        ("wheel", "wheel_metadata_unavailable"),
    ]


@pytest.mark.parametrize("surface", ["source", "wheel"])
def test_lite_audit_keeps_core_to_adapter_imports_forbidden(tmp_path: Path, surface: str) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "okto-pulse-lite"\nversion = "0.4.3"\n'
        'dependencies = ["anyio", "okto-grafx[accel]"]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "okto-pulse-lite"\n'
        'dependencies = [{ name = "anyio" }, { name = "okto-grafx", extra = ["accel"] }]\n',
        encoding="utf-8",
    )
    sources = {"core": "import anyio\n", "pulse_lite": "import anyio\nimport okto_grafx\n"}
    files = {}
    for package, source in sources.items():
        path = tmp_path / "src" / package / "__init__.py"
        path.parent.mkdir(parents=True)
        path.write_text(source, encoding="utf-8")
        files[package] = path
    package_names = {"core": "core", "community": "pulse_lite"}
    ledger = tuple(
        replace(entry, source_paths=(f"src/{package_names[entry.source_owner]}/__init__.py",))
        for entry in build_lite_distribution_dependency_ledger()
        if entry.normalized_distribution in {"anyio", "okto-grafx"}
    )
    wheel = tmp_path / "test.whl"

    def write_wheel():
        with ZipFile(wheel, "w") as archive:
            archive.writestr(
                "okto_pulse_lite-0.4.3.dist-info/METADATA",
                "Metadata-Version: 2.3\nName: okto-pulse-lite\nVersion: 0.4.3\n"
                "Requires-Dist: anyio\nRequires-Dist: okto-grafx[accel]\n",
            )
            for package, source in sources.items():
                archive.writestr(f"{package}/__init__.py", source)

    write_wheel()
    assert audit_distribution_dependencies(
        core_repo=tmp_path, community_repo=tmp_path, lite_wheel=wheel, ledger=ledger,
    ).ok
    forbidden = (
        "import anyio\nimport okto_grafx\n"
        "from pulse_lite import cli\nfrom okto_pulse import community\n"
    )
    if surface == "source":
        files["core"].write_text(forbidden, encoding="utf-8")
    else:
        sources["core"] = forbidden
        write_wheel()
    report = audit_distribution_dependencies(
        core_repo=tmp_path, community_repo=tmp_path, lite_wheel=wheel, ledger=ledger,
    )
    assert [(item.code, item.surface, item.dependency) for item in report.findings] == [
        ("source_import_unowned", surface, "okto_grafx"),
        ("forbidden_distribution_edge", surface, "okto_pulse.community"),
        ("forbidden_distribution_edge", surface, "pulse_lite"),
    ]


@pytest.mark.skipif(
    os.environ.get("OKTO_RUN_F14_WHEEL_SMOKE") != "1",
    reason="Set OKTO_RUN_F14_WHEEL_SMOKE=1 for clean-wheel acceptance.",
)
def test_lite_wheel_builds_the_local_app_from_declared_metadata(
    tmp_path: Path,
) -> None:
    wheel = _current_wheel()
    report = audit_distribution_dependencies(core_repo=REPO, community_repo=REPO, lite_wheel=wheel)
    assert report.ok, report.as_dict()
    assert report.observed[LITE_DISTRIBUTION]["wheel"] == report.observed[LITE_DISTRIBUTION]["lock"]
    venv = tmp_path / "lite-venv"
    subprocess.run(
        ["uv", "venv", str(venv), "--python", sys.executable],
        check=True,
        cwd=REPO,
    )
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = tmp_path / "requirements.txt"
    for args in (
        ["export", "--locked", "--no-dev", "--no-emit-project", "--output-file", str(requirements)],
        ["pip", "sync", "--python", str(python), "--require-hashes", str(requirements)],
        ["pip", "install", "--python", str(python), "--no-deps", str(wheel)],
        ["pip", "check", "--python", str(python)],
    ):
        subprocess.run(["uv", *args], check=True, cwd=REPO)
    verify_installed_wheel(wheel, REPO, python)
    script = r"""
from pathlib import Path
from importlib.metadata import requires

# Check storage isolation before application composition can access storage.
from pulse_lite.config import CommunitySettings
import os
settings = CommunitySettings()
root = Path(os.environ["DATA_DIR"]).resolve()
assert Path(settings.data_dir).resolve() == root
assert settings.database_url == f"sqlite+aiosqlite:///{root / 'data' / 'pulse.db'}"
for value in (settings.kg_base_dir, settings.upload_dir, settings.metrics_dir):
    assert Path(value).resolve().is_relative_to(root)
from pulse_lite.main import app

metadata = requires("okto-pulse-lite") or []
for dependency in ("fastapi", "sqlalchemy", "aiosqlite", "anyio", "httpx"):
    assert any(row.lower().startswith(dependency) for row in metadata), dependency
assert app.title
paths = app.openapi()["paths"]
assert "/api/v1/boards" in paths
print(f"lite_app={app.title!r} openapi_paths={len(paths)}")
"""
    result = subprocess.run(
        [str(python), "-I", "-c", script],
        check=False,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTHONPATH": "",
            "DATA_DIR": str(tmp_path / "data"),
            "DATABASE_URL": "",
            "KG_BASE_DIR": "",
            "UPLOAD_DIR": "",
            "METRICS_DIR": "",
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "lite_app=" in result.stdout
