from __future__ import annotations

import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from repository_checkout_testing import core_source_for


ROOT = core_source_for(Path(__file__).resolve().parents[1]).parents[1]


def test_public_project_urls_point_to_expected_https_destinations() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]

    repository = "https://github.com/OktoLabsAI/okto-pulse"
    assert project["name"] == "okto-pulse-lite"
    assert project["urls"] == {
        "Homepage": repository,
        "Documentation": f"{repository}#readme",
        "Repository": repository,
        "Issues": f"{repository}/issues",
        "Changelog": f"{repository}/blob/main/CHANGELOG.md",
    }


def test_dev_extra_contains_the_standard_contributor_tooling() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    development = {
        canonicalize_name(Requirement(item).name)
        for item in project["optional-dependencies"]["dev"]
    }
    runtime = {canonicalize_name(Requirement(item).name) for item in project["dependencies"]}

    assert {"build", "pyright", "pytest", "pytest-asyncio", "ruff"} <= development
    assert {"sqlalchemy", "aiosqlite"} <= runtime
    assert {"okto-pulse", "okto-pulse-core"}.isdisjoint(runtime | development)
