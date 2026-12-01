"""Observe the real health payload used by the hosted consolidation check."""

from importlib import import_module
import json
import logging
import os
from pathlib import Path
import time

import pytest


CASE = "test_allowed_cognitive_candidates_still_commit"


@pytest.fixture(autouse=True)
def report_graph_health(monkeypatch, caplog, request):
    if request.node.name != CASE:
        return

    package = os.environ["PULSE_R5_GRAPH_CORE_PACKAGE"]
    output = Path(os.environ["PULSE_R5_GRAPH_RESULTS"])
    service = import_module(f"{package}.services.kg_health_service")
    caplog.set_level(logging.DEBUG, logger=service.logger.name)
    collect = service._collect_materialization_evidence
    get_health = service.get_kg_health
    graph_metrics = service._aggregate_graph_metrics
    board_telemetry = service._probe_board_graph_telemetry

    def record(stage, **fields):
        with output.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"stage": stage, "test": request.node.nodeid, **fields}) + "\n")

    if os.environ.get("PULSE_R5_GRAPH_CHECKPOINT_CONTROL") == "1":
        module = request.module
        seed = module._seed_entity_root_async
        schema = import_module("kg_schema_testing")

        async def seed_and_checkpoint(board_id, source_ref):
            result = await seed(board_id, source_ref)
            await module.run_blocking_graph_io(
                lambda: schema._board_database(board_id).checkpoint(),
                task_name="tests.closeout_ownership.checkpoint_disposable_fixture",
            )
            record("fixture_checkpoint", completed=True)
            return result

        monkeypatch.setattr(module, "_seed_entity_root_async", seed_and_checkpoint)

    async def observe_materialization(*args, **kwargs):
        evidence, reason, configured = await collect(*args, **kwargs)
        record("materialization", available=evidence is not None, reason=reason, configured=configured)
        return evidence, reason, configured

    def observe_metrics(*args, **kwargs):
        result = graph_metrics(*args, **kwargs)
        record("graph_metrics", **{key: result.get(key) for key in ("status", "reason", "total_nodes")})
        return result

    def observe_board_telemetry(**kwargs):
        result = board_telemetry(**kwargs)
        record("board_telemetry", schema_version=kwargs["graph_schema_version"],
               total_nodes=kwargs["total_nodes"], empty_after_history=kwargs["empty_after_materialized_history"],
               wal_errors=result.recent_wal_errors, commit_errors=result.recent_commit_errors)
        return result

    async def observe_health(*args, **kwargs):
        start = time.monotonic()
        try:
            result = await get_health(*args, **kwargs)
        except Exception as error:
            record("health_exception", error=type(error).__name__)
            raise

        fields = (
            "graph_state", "discovery_state", "overall_state", "metric_status",
            "classification_reason", "classification_reasons", "probe_reason_codes",
            "total_nodes",
        )
        record("health", elapsed_seconds=round(time.monotonic() - start, 4),
               **{field: result.get(field) for field in fields})
        def cause_reason(error):
            cause = error.__cause__
            native = getattr(cause, "__cause__", None)
            details = getattr(native, "details", {})
            return (type(cause).__name__, str(getattr(cause, "reason", "")),
                    type(native).__name__, str(native)[:300], str(details.get("field", "")),
                    *(str(details.get(key, "")) for key in (
                        "last_committed_lsn", "checkpoint_lsn", "wal_committed_lsn")))

        failures = {
            (entry.msg.split()[0], type(entry.args[-1]).__name__, str(entry.args[-1])[:240],
             *cause_reason(entry.args[-1]))
            for entry in caplog.records
            if entry.name == service.logger.name and isinstance(entry.args, tuple)
            and entry.args and isinstance(entry.args[-1], Exception)
            and entry.msg.startswith(("kg.health.graph_query_failed", "kg.health.graph_open_failed",
                                      "kg.health.graph_schema_lookup_failed"))
        }
        record("graph_read_failures", failures=sorted(failures)[:8])
        return result

    monkeypatch.setattr(service, "_collect_materialization_evidence", observe_materialization)
    monkeypatch.setattr(service, "_aggregate_graph_metrics", observe_metrics)
    monkeypatch.setattr(service, "_probe_board_graph_telemetry", observe_board_telemetry)
    monkeypatch.setattr(service, "get_kg_health", observe_health)
