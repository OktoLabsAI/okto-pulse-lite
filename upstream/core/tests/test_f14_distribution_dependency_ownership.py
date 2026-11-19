from __future__ import annotations

import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

import core.application.boundary.distribution_dependency_ownership as dependency_ownership
from core.application.boundary.distribution_dependency_ownership import (
    COMMUNITY_DISTRIBUTION,
    CORE_DISTRIBUTION,
    LITE_DISTRIBUTION,
    audit_distribution_dependencies,
    build_distribution_dependency_ledger,
    build_lite_distribution_dependency_ledger,
)
from core.ports.f14 import EditionPort


REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def current_wheel(tmp_path_factory):
    """Audit the single wheel built from this checkout."""
    output = tmp_path_factory.mktemp("f14-current-wheel")
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(output)],
        cwd=REPO, check=True, capture_output=True, text=True,
    )
    wheel, = output.glob("*.whl")
    return wheel


@pytest.fixture
def paired_repos(tmp_path: Path) -> dict[str, Path]:
    """Supply the historical package layout to the paired wheel checks."""
    repos = {}
    for edition, distribution in (("core", CORE_DISTRIBUTION), ("community", COMMUNITY_DISTRIBUTION)):
        repo = tmp_path / edition
        (repo / "src" / "okto_pulse" / edition).mkdir(parents=True)
        (repo / "pyproject.toml").write_text(f'[project]\nname = "{distribution}"\n', encoding="utf-8")
        (repo / "uv.lock").write_text(f'[[package]]\nname = "{distribution}"\n', encoding="utf-8")
        repos[f"{edition}_repo"] = repo
    return repos


def _write_core_wheel(path: Path, members: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "okto_pulse_core-0.3.3.dist-info/METADATA",
            "Metadata-Version: 2.3\n"
            "Name: okto-pulse-core\n"
            "Version: 0.3.3\n"
            "Requires-Dist: pydantic>=2.12,<2.14\n"
            "Requires-Dist: pydantic-core>=2.14.1,<3\n"
            "Requires-Dist: typing-extensions>=4.14.1,<5\n"
            "Requires-Dist: PyYAML>=6,<7\n",
        )
        for member, content in members.items():
            archive.writestr(member, content)


def test_f14_wheel_surface_excludes_optional_dependency_groups(tmp_path: Path) -> None:
    wheel = tmp_path / "okto_pulse_core-0.3.3-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(
            "okto_pulse_core-0.3.3.dist-info/METADATA",
            "Metadata-Version: 2.3\n"
            "Name: okto-pulse-core\n"
            "Version: 0.3.3\n"
            "Requires-Dist: pydantic>=2.12,<2.14\n"
            "Requires-Dist: pydantic-core>=2.14.1,<3\n"
            "Requires-Dist: typing-extensions>=4.14.1,<5\n"
            "Requires-Dist: PyYAML>=6,<7\n"
            "Requires-Dist: pytest>=8; extra == 'dev'\n",
        )

    dependencies = dependency_ownership._wheel_dependencies(wheel)

    assert "pytest" not in dependencies
    assert tuple(sorted(dependencies)) == (
        "pydantic",
        "pydantic-core",
        "pyyaml",
        "typing-extensions",
    )


# Explicit ids: the raw parameter contains characters that are illegal in a
# Windows filename, and the suite derives a per-test log file from the node id.
@pytest.mark.parametrize(
    "resolved_extra, expected",
    [("", ("accel",)), (', extra = ["other"]', ("other",))],
    ids=("no-resolved-extra", "resolved-extra-other"),
)
def test_f14_lock_preserves_requested_empty_extras_without_hiding_resolved_drift(
    tmp_path: Path, resolved_extra: str, expected: tuple[str, ...],
) -> None:
    lock = tmp_path / "uv.lock"
    lock.write_text(
        '[[package]]\nname = "consumer"\n'
        f'dependencies = [{{ name = "engine"{resolved_extra} }}]\n'
        '[package.metadata]\nrequires-dist = [\n'
        '{ name = "engine", extras = ["accel"] },\n'
        '{ name = "engine", extras = ["dev-only"], marker = "extra == \'dev\'" },\n'
        '{ name = "unresolved", extras = ["ignored"] },\n]\n',
        encoding="utf-8",
    )
    assert dependency_ownership._lock_dependencies(lock, "consumer") == {"engine": expected}


@pytest.mark.parametrize(("build_ledger", "distribution"), [
    (build_distribution_dependency_ledger, COMMUNITY_DISTRIBUTION),
    (build_lite_distribution_dependency_ledger, LITE_DISTRIBUTION),
])
def test_f14_graph_dependency_is_owned_only_by_community(build_ledger, distribution) -> None:
    ledger = build_ledger()
    graph_entries = [
        entry for entry in ledger
        if entry.normalized_distribution in {"okto-grafx", "ladybug", "kuzu"}
    ]
    assert len(graph_entries) == 1
    graph = graph_entries[0]
    assert graph.normalized_distribution == "okto-grafx"
    assert graph.declared_by == distribution
    assert graph.source_owner == "community"
    assert graph.import_tokens == ("okto_grafx",)
    assert graph.required_extras == ("accel",)
    assert all(path.startswith("src/pulse_lite/") for path in graph.source_paths)


def test_f14_contract_and_all_distribution_surfaces_are_conformant(current_wheel) -> None:
    assert EditionPort is not None
    report = audit_distribution_dependencies(
        core_repo=REPO,
        community_repo=REPO,
        lite_wheel=current_wheel,
    )

    assert report.ok, report.as_dict()
    observed = report.observed[LITE_DISTRIBUTION]
    assert observed["expected"] == observed["manifest"] == observed["lock"] == observed["wheel"]
    assert {"orjson", "pydantic", "pydantic-core", "pyyaml", "typing-extensions"} <= set(observed["wheel"])
    for owner in ("core", "community"):
        assert report.observed[owner]["source_imports"] == report.observed[owner]["wheel_imports"]


@pytest.mark.parametrize('owner, dependency', [
    ("community", "fastapi"),
    ("core", "orjson"),
    ("community", "orjson"),
])
def test_f14_gate_fails_closed_when_a_runtime_dependency_loses_ownership(owner, dependency) -> None:
    ledger = tuple(
        entry
        for entry in build_lite_distribution_dependency_ledger()
        if not (
            entry.source_owner == owner
            and entry.normalized_distribution == dependency
        )
    )

    report = audit_distribution_dependencies(
        core_repo=REPO,
        community_repo=REPO,
        ledger=ledger,
    )

    codes = {(finding.owner, finding.code, finding.dependency) for finding in report.findings}
    assert (owner, "source_import_unowned", dependency) in codes
    assert ((LITE_DISTRIBUTION, "dependency_unowned", dependency) in codes) == (dependency == "fastapi")


def test_f14_source_scan_detects_community_imports_without_literal_false_positives(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "core"
    source_root.mkdir()
    (source_root / "clean_docs.py").write_text(
        '"""pulse_lite is named only as architecture documentation."""\n'
        'EXAMPLE = "from pulse_lite.docs import Example"\n',
        encoding="utf-8",
    )
    (source_root / "rogue.py").write_text(
        "import pulse_lite.runtime\n"
        "from pulse_lite.adapters import Repository\n"
        "from okto_pulse import community\n",
        encoding="utf-8",
    )

    imports = dependency_ownership._source_imports(
        source_root,
        forbidden_prefixes=dependency_ownership.CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES,
    )

    assert set(imports) == {"pulse_lite", "okto_pulse.community"}
    assert len(imports["pulse_lite"]) == 2
    assert len(imports["okto_pulse.community"]) == 1
    assert all("rogue.py:" in row for locations in imports.values() for row in locations)


def test_f14_dependency_graph_rejects_core_to_community_edge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = dependency_ownership._source_imports

    def source_imports_with_forbidden_edge(root: Path, **kwargs):
        observed = original(root, **kwargs)
        if root.name == "core":
            observed = {
                **observed,
                "pulse_lite": (
                    "src/core/rogue.py:1",
                ),
            }
        return observed

    monkeypatch.setattr(
        dependency_ownership,
        "_source_imports",
        source_imports_with_forbidden_edge,
    )

    report = audit_distribution_dependencies(
        core_repo=REPO,
        community_repo=REPO,
    )

    assert (
        "forbidden_distribution_edge",
        "pulse_lite",
    ) in {(finding.code, finding.dependency) for finding in report.findings}


def test_f14_tampered_core_wheel_rejects_community_package_member(
    tmp_path: Path,
    paired_repos: dict[str, Path],
) -> None:
    wheel = tmp_path / "okto_pulse_core-0.3.3-py3-none-any.whl"
    _write_core_wheel(
        wheel,
        {
            "okto_pulse/core/clean.py": "VALUE = 'pulse_lite docs'\n",
            "okto_pulse/community/rogue.json": "{}",
        },
    )

    report = audit_distribution_dependencies(
        **paired_repos,
        core_wheel=wheel,
    )

    assert any(
        finding.code == "forbidden_wheel_package_path"
        and finding.surface == "wheel"
        and finding.detail == "okto_pulse/community/rogue.json"
        for finding in report.findings
    )
    assert not any(
        finding.code == "forbidden_distribution_edge"
        and finding.surface == "wheel"
        for finding in report.findings
    )


def test_f14_tampered_core_wheel_ast_rejects_imports_but_not_literals(
    tmp_path: Path,
    paired_repos: dict[str, Path],
) -> None:
    wheel = tmp_path / "okto_pulse_core-0.3.3-py3-none-any.whl"
    _write_core_wheel(
        wheel,
        {
            "okto_pulse/core/clean_docs.py": (
                '"""pulse_lite is architecture documentation."""\n'
                'EXAMPLE = "from pulse_lite import adapter"\n'
            ),
            "okto_pulse/core/rogue.py": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n"
                "    from pulse_lite import adapter\n"
                "from okto_pulse import community\n"
            ),
        },
    )

    report = audit_distribution_dependencies(
        **paired_repos,
        core_wheel=wheel,
    )

    wheel_edges = [
        finding
        for finding in report.findings
        if finding.code == "forbidden_distribution_edge"
        and finding.surface == "wheel"
    ]
    assert len(wheel_edges) == 2
    assert all("okto_pulse/core/rogue.py:" in row.detail for row in wheel_edges)
    assert not any("clean_docs.py" in row.detail for row in wheel_edges)
    assert not any(
        finding.code == "forbidden_wheel_package_path"
        for finding in report.findings
    )


@pytest.mark.skipif(
    os.environ.get("OKTO_RUN_F14_WHEEL_SMOKE") != "1",
    reason="Set OKTO_RUN_F14_WHEEL_SMOKE=1 for clean-wheel acceptance.",
)
def test_packaged_core_imports_in_clean_environment_without_edition_runtimes(
    tmp_path: Path,
    current_wheel,
) -> None:
    venv = tmp_path / "core-venv"
    subprocess.run(
        ["uv", "venv", str(venv), "--python", sys.executable],
        check=True,
        cwd=REPO,
    )
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), "--no-deps", str(current_wheel)],
        check=True,
        cwd=REPO,
    )
    core_deps = {
        entry.normalized_distribution for entry in build_lite_distribution_dependency_ledger()
        if entry.source_owner == "core"
    }
    manifest = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = [
        requirement for requirement in manifest["project"]["dependencies"]
        if dependency_ownership._parse_requirement(requirement)[0] in core_deps
    ]
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            str(python),
            *requirements,
        ],
        check=True,
        cwd=REPO,
    )
    script = r"""
import importlib
import importlib.util
import importlib.abc
import pkgutil
import sys

blocked = ("fastapi", "starlette", "sqlalchemy", "aiosqlite", "mcp", "fastmcp")
present = [name for name in blocked if importlib.util.find_spec(name) is not None]
assert not present, present

class CoreOnly(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] == "pulse_lite":
            raise AssertionError(f"Core tried to load an adapter: {fullname}")
        return None

sys.meta_path.insert(0, CoreOnly())
import core

loaded = []
for module in pkgutil.walk_packages(core.__path__, "core."):
    importlib.import_module(module.name)
    loaded.append(module.name)
assert loaded
print(f"core_clean_imports={len(loaded)} blocked_present={present}")
"""
    result = subprocess.run(
        [str(python), "-I", "-c", script],
        check=True,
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
    assert "blocked_present=[]" in result.stdout
