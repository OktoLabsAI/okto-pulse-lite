"""R10B — rebuild ingestion moves behind the Community-owned port."""

from __future__ import annotations

import ast
from pathlib import Path


from repository_checkout_testing import community_repo_for

CORE_ROOT = Path(__file__).resolve().parents[1]
COMMUNITY_ROOT = community_repo_for(CORE_ROOT)


def test_community_composition_registers_real_rebuild_ingestion_provider(
    tmp_path: Path,
) -> None:
    from pulse_lite.adapters.board_rebuild_ingestion import (
        CommunityBoardRebuildIngestionAdapter,
    )
    from pulse_lite.adapters.composition import build_community_kg_composition

    composition = build_community_kg_composition(
        upload_dir=str(tmp_path),
        include_graph=False,
    )

    assert isinstance(
        composition.base_registry.rebuild_ingestion_port,
        CommunityBoardRebuildIngestionAdapter,
    )


def test_community_entrypoints_share_configure_community_kg_registry() -> None:
    for module, entrypoint in (("main.py", "combined_lifespan"), ("cli.py", "_init")):
        source = (COMMUNITY_ROOT / "src/pulse_lite" / module).read_text(encoding="utf-8")
        function = next(
            node for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.AsyncFunctionDef) and node.name == entrypoint
        )
        calls = {
            node.func.id: node.lineno for node in ast.walk(function)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert (
            calls["configure_community_kg_registry"]
            < calls["seed_community_defaults"]
            < calls["complete_seed_board_graph"]
        ), entrypoint
