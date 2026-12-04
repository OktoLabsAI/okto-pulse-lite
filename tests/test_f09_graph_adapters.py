"""F09 Community adapter conformance tests."""

from __future__ import annotations

import inspect
from pathlib import Path

from core.application.boundary.repository_checkout import repository_package_path
from pulse_lite.adapters.local_storage_ref import (
    local_storage_ref,
    resolve_local_storage_ref,
)
from core.kg.interfaces.global_discovery_runtime import (
    GlobalDiscoveryRuntime,
)
from repo_layout import resolve_core_repo


COMMUNITY_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = resolve_core_repo(COMMUNITY_ROOT)


class _NativeCursor:
    def __init__(self) -> None:
        self._rows = iter((("n1", 0.9), ("n2", 0.8)))
        self._next = None
        self.closed = False

    def has_next(self) -> bool:
        try:
            self._next = next(self._rows)
            return True
        except StopIteration:
            return False

    def get_next(self):
        row, self._next = self._next, None
        return list(row)

    def get_column_names(self):
        return ["id", "score"]

    def close(self) -> None:
        self.closed = True


def test_f09_local_storage_locator_round_trips_only_inside_adapter(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "boards" / "b1" / "graph.lbug"
    ref = local_storage_ref(artifact)
    assert str(artifact) not in ref.token
    assert resolve_local_storage_ref(ref) == artifact.resolve()


def test_f09_global_runtime_exposes_typed_contract_without_native_openers() -> None:
    from pulse_lite.adapters.grafx_global_discovery_runtime import (
        CommunityGrafxGlobalDiscoveryRuntime,
    )

    runtime = CommunityGrafxGlobalDiscoveryRuntime(
        lambda: None, lambda: Path("unused"), lambda: None, lambda _phase: None
    )
    assert isinstance(runtime, GlobalDiscoveryRuntime)
    public_methods = {
        name
        for name, _ in inspect.getmembers(runtime, predicate=callable)
        if not name.startswith("_")
    }
    assert "open_connection" not in public_methods
    assert "open_kuzu_db" not in public_methods
    assert (
        inspect.signature(runtime.execute).return_annotation == "GraphStatementResult"
    )


def test_f09_community_owns_graph_ddl_pool_and_concrete_search_adapter() -> None:
    adapters = repository_package_path(COMMUNITY_ROOT, "community") / "adapters"
    community_sources = {
        "graph_ddl": adapters / "graph_ddl.py",
        "pool": adapters / "grafx_database_pool.py",
        "hybrid": adapters / "hybrid_search.py",
        "chaos": adapters / "kg_chaos_executor.py",
    }
    assert all(path.exists() for path in community_sources.values())
    from pulse_lite.adapters.grafx_schema_manifest import build_grafx_schema_manifest
    manifest = build_grafx_schema_manifest()
    assert manifest.nodes and manifest.relationships
    assert all(table.ddl().startswith("CREATE NODE TABLE ") for table in manifest.nodes)
    assert all(table.ddl().startswith("CREATE REL TABLE ") for table in manifest.relationships)
    core_kg = repository_package_path(CORE_ROOT, "core") / "kg"
    assert not (core_kg / "connection_pool.py").exists()
    assert not (core_kg / "hybrid_search" / "kuzu_adapter.py").exists()
