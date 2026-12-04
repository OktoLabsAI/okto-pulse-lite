"""Paired-checkout helpers for cross-repository Core tests."""

from __future__ import annotations

from pathlib import Path

from core.application.boundary.repository_checkout import (
    repository_package_path,
    resolve_repository_checkout,
)


def community_repo_for(core_repo: str | Path) -> Path:
    checkout = resolve_repository_checkout(
        "community",
        anchor_repo=core_repo,
    )
    assert checkout is not None
    return checkout.repo_root


def community_source_for(core_repo: str | Path) -> Path:
    return repository_package_path(community_repo_for(core_repo), "community")


def core_source_for(anchor: str | Path) -> Path:
    checkout = resolve_repository_checkout("core", anchor_repo=anchor)
    assert checkout is not None
    return repository_package_path(checkout.repo_root, "core")


__all__ = ["community_repo_for", "community_source_for", "core_source_for"]
