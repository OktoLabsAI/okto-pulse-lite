"""Contracts for bounded board maintenance and graph read amplification."""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.events.handlers import kg_decay_tick as tick
from core.kg import guarded_write, scoring, tier_power
from core.kg.interfaces import registry
from core.kg.interfaces.graph_runtime_store import RelevanceSchedule
from core.kg.safe_write_lifecycle import _lifecycle_execution
from pulse_lite.adapters import grafx_global_discovery_runtime as discovery
from pulse_lite.adapters import grafx_graph_lifecycle as lifecycle
from pulse_lite.adapters import relevance_schedule as schedules

NOW = datetime(2026, 1, 8, tzinfo=timezone.utc)
DAY = timedelta(days=1)


@pytest.mark.parametrize("count", [49, 50, 51, 200, 201])
def test_same_score_never_causes_bulk_writes(count):
    inputs = [0.7, 0, 0, 0, None, None, 0, 0, 1, None, None, None]
    writes = []
    reads = []

    def execute(query, args):
        if "ids" in args:
            reads.append(len(args["ids"]))
            return SimpleNamespace(rows=[[i, *inputs] for i in args["ids"]])
        writes.extend(args["rows"])

    ids = [("Decision", str(i)) for i in range(count)]
    def run(now):
        return scoring.score_relevance_batch(
            SimpleNamespace(execute=execute), "board", ids, now=now, trigger="test", require_all=True,
        )

    assert run(NOW).written == count
    assert sum(reads) == count and max(reads) <= 200
    inputs[5], inputs[-1] = writes[0]["score"], NOW.isoformat()
    assert run(NOW + 8 * DAY) == scoring.RelevanceBatch(count, 0)
    assert len(writes) == count


def test_cursor_is_disposable_and_scoped_to_generation(tmp_path):
    route = SimpleNamespace(binding_path=tmp_path / "binding.json", route_sha256="g")
    cursor = RelevanceSchedule("g", NOW, NOW + DAY, "Decision", "node")
    assert schedules.load_schedule(route) is None
    schedules.save_schedule(route, cursor)
    assert schedules.load_schedule(route) == cursor
    schedules._path(route).write_bytes(b"{")
    assert schedules.load_schedule(route) is None
    schedules.save_schedule(route, cursor)
    route.route_sha256 = "next"
    assert schedules.load_schedule(route) is None
    with pytest.raises(RuntimeError, match="generation_changed"):
        schedules.save_schedule(route, cursor)


@pytest.fixture
def maintenance(monkeypatch):
    store = SimpleNamespace(exists=lambda _: True, relevance_schedule=Mock(return_value=("g", None)),
                            save_relevance_schedule=Mock())
    lease = Mock()
    scope = AsyncMock()
    scope.__aenter__.return_value = scope
    scope.execute = Mock(return_value=SimpleNamespace(rows=[]))
    begin = AsyncMock(return_value=scope)
    reg = SimpleNamespace(graph_runtime_store=store, graph_transaction=SimpleNamespace(begin=begin))
    monkeypatch.setattr(tick, "get_kg_registry", lambda: reg)
    monkeypatch.setattr(guarded_write, "guarded_board_write", lambda *a, **kw: nullcontext(lease))

    def run(now=NOW, force=False):
        return tick._process_board_sync("board", (now - 7 * DAY).isoformat(), batch_size=200, now=now, force=force)
    return store, lease, begin, scope, run


def test_empty_tick_rolls_back_then_skips_graph_until_due(maintenance):
    store, lease, begin, scope, run = maintenance
    assert run() == (0, 0)
    scope.rollback.assert_awaited_once()
    lease.ensure_durable.assert_not_called()
    store.relevance_schedule.return_value = "g", store.save_relevance_schedule.call_args.args[1]
    assert run(NOW + DAY) == (0, 0)
    begin.assert_awaited_once()
    run(NOW + DAY, force=True)
    run(NOW + 7 * DAY)
    assert begin.await_count == 3
    assert scope.execute.call_args.args[1]["limit"] == 20


@pytest.mark.parametrize("phase", ["query", "rollback", "durability", "ownership"])
def test_fault_never_publishes_schedule(maintenance, phase):
    store, lease, _, scope, run = maintenance
    if phase == "query":
        scope.execute.side_effect = ValueError("query")
    elif phase == "rollback":
        scope.rollback.side_effect = ValueError("rollback")
    elif phase == "ownership":
        lease.ensure_owned.side_effect = ValueError("ownership")
    else:
        scope.execute.side_effect = ValueError("uncertain")
        lease.ensure_durable.side_effect = ValueError("durability")
    with pytest.raises(ValueError, match=phase):
        run()
    store.save_relevance_schedule.assert_not_called()


def test_qualification_reads_only_hit_types_and_rejects_unknown_layers(monkeypatch):
    executor = Mock()
    executor.execute_read_only.return_value = {"rows": [("1", "canonical"), ("2", None)]}
    monkeypatch.setattr(registry, "get_kg_registry", lambda: SimpleNamespace(cypher_executor=executor))
    rows = [{"node_type": "Decision", "node_id": i, "graph_layer": "canonical"} for i in ("1", "2", "3")]
    hits = tier_power._filter_natural_source_confidence("board", rows, 0.5)
    kept, audit = tier_power._apply_graph_layer_to_natural_results(hits, "canonical")
    assert [row["node_id"] for row in kept] == ["1"]
    assert audit["counts_by_layer"]["legacy_unknown"] == 1
    executor.execute_read_only.assert_called_once()
    query = executor.execute_read_only.call_args.args[1]
    assert "Decision" in query and "source_confidence" in query and "graph_layer" in query


@pytest.mark.parametrize("flush,lsns,expected", [
    ([0, 0], [RuntimeError("no receipt")], 2), ([0, 0], [1, 1], 1), ([1, 0], [1, 1], 2), ([0, 1], [1, 1], 2), ([0, 0], [1, 2], 2),
])
def test_checkpoint_receipt_only_covers_same_clean_publication(monkeypatch, flush, lsns, expected):
    db = Mock()
    db.identity.page_size = 8192
    db.flush.side_effect = [*flush, 0]
    db.transactions.published_lsn.side_effect = lsns
    monkeypatch.setattr(lifecycle, "Database", type(db))
    graph = lifecycle.CommunityGrafxGraphLifecycle(lambda _: db, Mock(), Mock(), Mock())
    with _lifecycle_execution("board"):
        for step in ("checkpoint", "flush", "fsync"):
            assert graph.apply_step("board", "board_graph", step).ok
    assert db.checkpoint.call_count == expected
    assert graph.apply_step("board", "board_graph", "fsync").ok
    assert db.checkpoint.call_count == expected + 1


def test_global_certification_expires_at_revision_and_initialization_boundaries(monkeypatch, tmp_path):
    db = Mock()
    db.transactions.published_lsn.return_value = 3
    certify = Mock()
    monkeypatch.setattr(discovery, "certify_grafx_global_vector_indexes", certify)
    with discovery.global_bootstrap_certification():
        discovery._verify_bootstrap(db, tmp_path)
        discovery._verify_bootstrap(db, tmp_path)
        certify.assert_called_once()
        discovery._verify_bootstrap(db, tmp_path)
        db.transactions.published_lsn.return_value = 4
        discovery._verify_bootstrap(db, tmp_path)
        assert certify.call_count == 3
    discovery._verify_bootstrap(db, tmp_path)
    assert certify.call_count == 4

def test_failed_event_repairs_only_affected_nodes_without_moving_due_date(maintenance, monkeypatch):
    store, lease, _, scope, run = maintenance
    schedule = RelevanceSchedule("g", NOW, NOW + 7 * DAY, "Decision", "cursor")
    store.relevance_schedule.return_value = "g", schedule
    monkeypatch.setattr(registry, "get_kg_registry", lambda: SimpleNamespace(graph_runtime_store=store))
    scoring.queue_relevance_repair("board", [("Decision", "changed")] * 2)
    store.relevance_schedule.return_value = "g", store.save_relevance_schedule.call_args.args[1]
    score = Mock(return_value=scoring.RelevanceBatch(1, 1))
    monkeypatch.setattr(tick, "score_relevance_batch", score)
    assert run(NOW + DAY) == (1, 1)
    assert score.call_args.args[2] == [("Decision", "changed")]
    scope.execute.assert_not_called()
    lease.ensure_durable.assert_called_once()
    assert store.save_relevance_schedule.call_args.args[1] == schedule


def test_failed_repair_durability_retains_pending_set(maintenance, monkeypatch):
    store, lease, _, _, run = maintenance
    store.relevance_schedule.return_value = "g", RelevanceSchedule(
        "g", NOW, NOW + 7 * DAY, "Decision", pending=(("Decision", "changed"),),
    )
    monkeypatch.setattr(tick, "score_relevance_batch", Mock(return_value=scoring.RelevanceBatch(1, 1)))
    lease.ensure_durable.side_effect = RuntimeError("checkpoint")
    with pytest.raises(RuntimeError, match="checkpoint"):
        run(NOW + DAY)
    store.save_relevance_schedule.assert_not_called()
