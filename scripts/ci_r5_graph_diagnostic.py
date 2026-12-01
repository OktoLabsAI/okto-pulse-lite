"""Observe the real health payload used by the hosted consolidation check."""

from importlib import import_module
import json
import os
from pathlib import Path
import time

import pytest


CASE = "test_allowed_cognitive_candidates_still_commit"


@pytest.fixture(autouse=True)
def report_graph_health(monkeypatch, request):
    if request.node.name != CASE:
        return

    package = os.environ["PULSE_R5_GRAPH_CORE_PACKAGE"]
    output = Path(os.environ["PULSE_R5_GRAPH_RESULTS"])
    service = import_module(f"{package}.services.kg_health_service")
    collect = service._collect_materialization_evidence
    get_health = service.get_kg_health

    def record(stage, **fields):
        with output.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"stage": stage, "test": request.node.nodeid, **fields}) + "\n")

    async def observe_materialization(*args, **kwargs):
        evidence, reason, configured = await collect(*args, **kwargs)
        record("materialization", available=evidence is not None, reason=reason, configured=configured)
        return evidence, reason, configured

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
        return result

    monkeypatch.setattr(service, "_collect_materialization_evidence", observe_materialization)
    monkeypatch.setattr(service, "get_kg_health", observe_health)
