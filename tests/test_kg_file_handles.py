"""File-descriptor regression guard for the routed Grafx stack.

Ported from the removed ``okto-pulse-core`` ``tests/test_kg_file_handles.py``
(retrievable at ``384c4ce0^``; the Kùzu-era guard disappeared when the KG suite
was rebuilt on routed Grafx adapters) and adapted to the Lite Grafx/``ln``
stack: pools from :mod:`pulse_lite.adapters.grafx_database_pool` opened over
real ``okto_grafx`` databases, with psutil introspecting the process's open
files under the graph root.

Why this guard exists (2026-12-05 incident, okto-pulse-lite#14 /
okto-pulse-core#141): a greenfield single-board deployment exhausted the
container's 1024-descriptor limit with ~946 graph files open. Every pooled
lane handle keeps its own engine descriptor cache; the routed composition holds
one writer handle, two Board read-lane handles, two foreground query-lane
handles and the Global lanes, and each handle independently cached the same
board index working set. Pulse now bounds every pooled handle with an explicit
``max_open_files`` ceiling (``KG_GRAFX_MAX_OPEN_FILES``, default 96) so the
worst-case routed-composition graph budget stays near 8 x 96 descriptors
instead of 8 x 256.

The native tests below prove three properties with the real engine:

* concurrent lane handles keep the open-file footprint bounded by
  ``handles x cap`` instead of growing with the on-disk working set;
* repeated borrow/read cycles never grow the footprint;
* ``close_all()`` releases every descriptor under the graph root.

Handled with a small tolerance because the engine may transiently hold a WAL
or control descriptor beside the cache; we care about the graph-specific
handles not leaking and not scaling with the table count, not about a global
zero-delta.
"""

from __future__ import annotations

import gc
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

psutil = pytest.importorskip("psutil")

from pydantic import ValidationError

from pulse_lite.adapters.grafx_database_pool import (
    CommunityGrafxDatabasePool,
    GrafxDatabasePoolError,
)
from pulse_lite.adapters.routed_board_graph_composition import (
    build_community_routed_board_graph_composition,
)
from pulse_lite.config import (
    PULSE_GRAFX_DEFAULT_MAX_OPEN_FILES,
    CommunitySettings,
)

PAGE_SIZE = 8192
# The native fixture keeps the working set far above the cap so the ceiling is
# what actually bounds the process, not the size of the database.
DESCRIPTOR_CAP = 16
TABLE_COUNT = 40
# The engine evicts at the ceiling; a few descriptors (a rotating WAL segment,
# a control file mid-swap) may be open beside the cache during a transition.
_TRANSIENT_SLACK = 8


def _settings(root: Path, *, budget: int = 64, cap: int | None = 256):
    """Composition settings for forwarding tests.

    ``cap=None`` omits the field entirely so the composition must apply the
    Pulse default; ``cap=256`` pins the Grafx engine default, which preserves
    the historical connector call surface.
    """

    values = dict(
        kg_base_dir=str(root),
        kg_graph_backend="grafx",
        kg_global_graph_backend="grafx",
        kg_grafx_page_size=PAGE_SIZE,
        kg_grafx_descriptor_revalidation="strict",
        kg_grafx_buffer_pool_mb=budget,
    )
    if cap is not None:
        values["kg_grafx_max_open_files"] = cap
    return SimpleNamespace(**values)


def _recording_connector(calls: list[dict]):
    def connector(path, **options):
        calls.append(dict(options))
        return SimpleNamespace(
            path=str(path),
            identity=SimpleNamespace(page_size=options["page_size"]),
            descriptor_revalidation=options["descriptor_revalidation"],
            close=lambda: None,
        )

    return connector


def _graph_file_handles(proc: psutil.Process, graph_path: Path) -> list[str]:
    """Return paths of open files under the graph root, case-insensitive."""

    graph_str = str(graph_path).lower()
    out: list[str] = []
    try:
        for f in proc.open_files():
            try:
                if graph_str in f.path.lower():
                    out.append(f.path)
            except Exception:
                continue
    except (psutil.AccessDenied, psutil.NoSuchProcess):
        return []
    return out


# -- settings and pool validation ------------------------------------------


def test_settings_default_and_environment_override(monkeypatch):
    monkeypatch.delenv("KG_GRAFX_MAX_OPEN_FILES", raising=False)
    assert (
        CommunitySettings(_env_file=None).kg_grafx_max_open_files
        == PULSE_GRAFX_DEFAULT_MAX_OPEN_FILES
        == 96
    )
    monkeypatch.setenv("KG_GRAFX_MAX_OPEN_FILES", "128")
    assert CommunitySettings(_env_file=None).kg_grafx_max_open_files == 128
    assert (
        CommunitySettings(_env_file=None, kg_grafx_max_open_files=64).kg_grafx_max_open_files
        == 64
    )


@pytest.mark.parametrize("value", [0, -1, True, 96.5, "96.5", "invalid"])
def test_settings_reject_invalid_descriptor_cap(value):
    with pytest.raises(ValidationError, match="positive integer"):
        CommunitySettings(_env_file=None, kg_grafx_max_open_files=value)


@pytest.mark.parametrize("value", [0, -1, True, 16.5, "16"])
def test_pool_rejects_invalid_descriptor_cap_before_open(tmp_path, value):
    with pytest.raises(GrafxDatabasePoolError) as caught:
        CommunityGrafxDatabasePool(tmp_path, max_open_files=value)
    assert caught.value.reason == "pool_max_open_files_invalid"


# -- cap forwarding through the composition ---------------------------------


def test_pulse_default_descriptor_cap_reaches_every_composed_lane(tmp_path):
    calls: list[dict] = []
    bundle = build_community_routed_board_graph_composition(
        # No kg_grafx_max_open_files attribute: the Pulse default must apply.
        settings=_settings(tmp_path, cap=None),
        grafx_connect=_recording_connector(calls),
    )
    assert calls == []  # Composition does not open any database.
    path = tmp_path / "cap-lanes"
    pools = (bundle.grafx_pool, *bundle.grafx_read_pools, *bundle.grafx_query_pools)
    assert len(pools) == 5  # one writer lane plus two read and two query lanes
    try:
        for pool in pools:
            pool.get(path, page_size=PAGE_SIZE)
            assert pool.max_open_files == PULSE_GRAFX_DEFAULT_MAX_OPEN_FILES
        temporary = bundle.grafx_pool.open_unpooled(path, page_size=PAGE_SIZE)
        temporary.close()
    finally:
        for pool in pools:
            pool.close_all()
    assert len(calls) == 6
    assert all(
        call.get("max_open_files") == PULSE_GRAFX_DEFAULT_MAX_OPEN_FILES
        for call in calls
    )


def test_operator_constructor_cap_overrides_the_pool_default(tmp_path):
    calls: list[dict] = []
    settings = _settings(tmp_path)
    settings.kg_grafx_options = {"max_open_files": 32}
    bundle = build_community_routed_board_graph_composition(
        settings=settings,
        grafx_connect=_recording_connector(calls),
    )
    path = tmp_path / "cap-override"
    try:
        bundle.grafx_pool.get(path, page_size=PAGE_SIZE)
    finally:
        bundle.grafx_pool.close_all()
    assert calls[-1]["max_open_files"] == 32


def test_engine_default_cap_preserves_the_historical_call_surface(tmp_path):
    calls: list[dict] = []
    bundle = build_community_routed_board_graph_composition(
        settings=_settings(tmp_path, cap=256),
        grafx_connect=_recording_connector(calls),
    )
    path = tmp_path / "cap-engine-default"
    try:
        bundle.grafx_pool.get(path, page_size=PAGE_SIZE)
    finally:
        bundle.grafx_pool.close_all()
    # At the engine default Pulse does not widen the connector surface; the
    # engine itself still enforces its own 256-descriptor ceiling.
    assert "max_open_files" not in calls[-1]


def test_shared_pool_reuse_requires_same_descriptor_cap(tmp_path):
    first = build_community_routed_board_graph_composition(
        settings=_settings(tmp_path, cap=64)
    )
    shared = dict(
        binding_store=first.binding_store,
        resolver=first.resolver,
        grafx_pool=first.grafx_pool,
    )
    second = build_community_routed_board_graph_composition(
        settings=_settings(tmp_path, cap=64),
        **shared,
    )
    assert second.grafx_pool is first.grafx_pool
    assert all(pool.max_open_files == 64 for pool in second.grafx_read_pools)
    with pytest.raises(ValueError, match="descriptor cap must match settings"):
        build_community_routed_board_graph_composition(
            settings=_settings(tmp_path, cap=128),
            **shared,
        )


# -- native descriptor bound (the ported leak guard) -------------------------


@pytest.fixture
def native_board(tmp_path: Path):
    """One real board graph plus two independent read-lane pool handles.

    Mirrors the routed composition's lane multiplicity at a small explicit cap
    so the test exercises the engine's LRU descriptor cache under real opens.
    """

    root = tmp_path / "kg"
    root.mkdir()
    path = root / "boards" / "probe" / "generation-1"
    writer = CommunityGrafxDatabasePool(
        root, descriptor_revalidation="generation", max_open_files=DESCRIPTOR_CAP
    )
    readers = tuple(
        CommunityGrafxDatabasePool(
            root,
            descriptor_revalidation="generation",
            read_only=True,
            max_open_files=DESCRIPTOR_CAP,
        )
        for _ in range(2)
    )
    database = writer.get(path, page_size=PAGE_SIZE)
    with database.begin("write") as transaction:
        for index in range(TABLE_COUNT):
            transaction.execute(
                f"CREATE NODE TABLE T{index}(id STRING, PRIMARY KEY(id))"
            )
        transaction.execute("CREATE (:T0 {id: 'seed'})")
    database.checkpoint()
    yield SimpleNamespace(
        root=root,
        path=path,
        writer=writer,
        readers=readers,
        pools=(writer, *readers),
    )
    for pool in (writer, *readers):
        pool.close_all()


def _touch_every_table(database) -> None:
    for index in range(TABLE_COUNT):
        database.execute(f"MATCH (n:T{index}) RETURN n.id")


def test_concurrent_lane_handles_keep_the_descriptor_footprint_bounded(native_board):
    proc = psutil.Process(os.getpid())
    index_files_on_disk = len(list((native_board.path / "index").iterdir()))
    assert index_files_on_disk > DESCRIPTOR_CAP  # the working set exceeds the cap

    databases = [native_board.writer.get(native_board.path, page_size=PAGE_SIZE)]
    databases += [
        reader.get(native_board.path, page_size=PAGE_SIZE)
        for reader in native_board.readers
    ]
    for database in databases:
        _touch_every_table(database)
    gc.collect()

    opened = _graph_file_handles(proc, native_board.root)
    bound = len(databases) * DESCRIPTOR_CAP + _TRANSIENT_SLACK
    assert len(opened) <= bound, (
        f"graph file handles grew past the per-handle cap: "
        f"opened={len(opened)} bound={bound}"
    )


def test_open_read_close_cycles_do_not_grow_handles(native_board):
    proc = psutil.Process(os.getpid())

    # Warm-up: every lane opens its own handle on first use and keeps it
    # cached — that is the pool's contract, not a leak. The guard is about
    # growth past that steady state, exactly like the original Kùzu-era test's
    # first warm-up open.
    for pool in native_board.pools:
        with pool.borrow(native_board.path, page_size=PAGE_SIZE) as database:
            _touch_every_table(database)
    gc.collect()
    baseline = len(_graph_file_handles(proc, native_board.root))
    assert baseline > 0, "warm-up lanes should hold graph handles open"

    for _ in range(5):
        for pool in native_board.pools:
            with pool.borrow(native_board.path, page_size=PAGE_SIZE) as database:
                _touch_every_table(database)
        gc.collect()

    after = len(_graph_file_handles(proc, native_board.root))
    assert after <= baseline, (
        f"graph file handles grew across cycles: baseline={baseline} after={after}"
    )
    assert after <= len(native_board.pools) * DESCRIPTOR_CAP + _TRANSIENT_SLACK


def test_close_releases_every_graph_handle(native_board):
    proc = psutil.Process(os.getpid())

    for pool in native_board.pools:
        with pool.borrow(native_board.path, page_size=PAGE_SIZE) as database:
            _touch_every_table(database)
    gc.collect()
    # Sanity: the handles really were open before the close.
    assert _graph_file_handles(proc, native_board.root)

    for pool in native_board.pools:
        pool.close_all()
    gc.collect()

    remaining = _graph_file_handles(proc, native_board.root)
    assert remaining == [], f"handles still open after close_all: {remaining!r}"