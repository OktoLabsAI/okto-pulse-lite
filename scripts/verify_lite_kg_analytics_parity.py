"""Compare installed KG analytics routes using identical durable queue facts."""

from __future__ import annotations

import argparse
import asyncio
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib import import_module, metadata
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


NOW = datetime(2026, 8, 20, 12, tzinfo=timezone.utc)
BOARD = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-000000000002"
ROUTES = ("kg", "kg-effectiveness", "kg/export", "kg-effectiveness/export")
DATES = {"from": "2026-08-19", "to": "2026-08-20"}


class FixedTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz is not None else NOW.replace(tzinfo=None)


async def exercise(edition: str, tag_sources: list[str]) -> dict:
    import httpx
    from sqlalchemy import select, update

    from verify_lite_analytics_transport import verify_tag_sources

    community = "okto_pulse.community" if edition == "tagged" else "pulse_lite"
    core = "okto_pulse.core" if edition == "tagged" else "core"
    distributions = ("okto-pulse", "okto-pulse-core") if edition == "tagged" else ("okto-pulse-lite",)
    versions = {name: metadata.version(name) for name in distributions}
    assert set(versions.values()) == {"0.4.3"}, versions
    for name in (community, core):
        package = import_module(name)
        assert Path(package.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    if edition == "tagged":
        verify_tag_sources(*tag_sources)

    main = import_module(f"{community}.main")
    database = import_module(f"{community}.adapters.sqlalchemy_database")
    models = import_module(f"{community}.adapters.sqlalchemy_models")
    analytics = import_module(f"{community}.api.analytics")
    evidence = import_module(f"{community}.adapters.sqlalchemy_analytics_evidence")
    health_types = import_module(f"{core}.ports.board_kg_analytics")
    app = main.create_community_app()
    await database.init_db()
    session_factory = database.get_session_factory()

    def queue_row(board_id, artifact_id, status, age_hours):
        return models.ConsolidationQueue(
            board_id=board_id, artifact_type="card", artifact_id=artifact_id,
            status=status, priority="high", source="state_transition",
            triggered_at=(NOW - timedelta(hours=age_hours)).replace(tzinfo=None),
        )

    health_inputs = []

    async def health_probe(_session, *, board_id):
        assert board_id == BOARD
        health_inputs.append(board_id)
        return health_types.BoardKgHealthEvidenceSnapshot(
            board_id=board_id,
            health_state=health_types.BoardKgHealthState.AT_RISK,
            result_state=health_types.BoardKgAnalyticsResultState.PARTIAL,
            classification_reason="graph_metrics_observation_incomplete",
            reason_codes=("graph:metric.unavailable",),
            components=(
                health_types.BoardKgHealthComponent(
                    "discovery", health_types.BoardKgHealthState.HEALTHY,
                    health_types.BoardKgAnalyticsResultState.AVAILABLE,
                    "board_graph_metadata_present",
                ),
                health_types.BoardKgHealthComponent(
                    "graph", health_types.BoardKgHealthState.AT_RISK,
                    health_types.BoardKgAnalyticsResultState.UNAVAILABLE,
                    "graph_metrics_observation_incomplete",
                ),
            ),
        )

    observations = {}
    root = f"/api/v1/boards/{BOARD}/analytics/"
    try:
        async with session_factory.begin() as session:
            session.add_all([
                models.Board(id=BOARD, owner_id="local-user", realm_id="local", name="KG parity"),
                models.Board(id=OTHER, owner_id="different-owner", realm_id="local", name="Control"),
            ])
            await session.flush()
            session.add(queue_row(OTHER, "unrelated", "pending", 24))
        # The package's app factory installs normal middleware and adapters. ASGITransport
        # leaves lifespan workers stopped so only the fixture changes the queue.
        with patch.object(analytics, "datetime", FixedTime), patch.object(
            evidence, "read_board_kg_health_evidence", health_probe
        ):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
                observations["empty"] = await read_routes(client, root, expected_queue=(0, None, None, None), dlq_count=0)
                async with session_factory.begin() as session:
                    session.add_all([
                        queue_row(BOARD, "waiting", "pending", 2),
                        queue_row(BOARD, "in-flight", "claimed", 4),
                        models.ConsolidationDeadLetter(
                            board_id=BOARD, artifact_type="card", artifact_id="failed",
                            attempts=3, dead_lettered_at=(NOW - timedelta(hours=6)).replace(tzinfo=None),
                        ),
                    ])
                observations["active"] = await read_routes(client, root, expected_queue=(2, 3.0, 3.9, 4.0), dlq_count=1)
                async with session_factory.begin() as session:
                    await session.execute(update(models.ConsolidationQueue).where(
                        models.ConsolidationQueue.board_id == BOARD
                    ).values(status="completed"))
                observations["completed"] = await read_routes(client, root, expected_queue=(0, None, None, None), dlq_count=1)
                observations["errors"] = await read_errors(client, root)
                assert len(health_inputs) == 12, len(health_inputs)
                seed_cognitive_ledger(core, app, evidence)
                observations["cognitive_paging"] = await read_cognitive_pages(client, root)
            assert len(health_inputs) == 20, len(health_inputs)
        async with session_factory() as session:
            result = await session.execute(select(models.ConsolidationQueue.board_id, models.ConsolidationQueue.status))
            stored = sorted(tuple(row) for row in result)
            assert stored == [(BOARD, "completed"), (BOARD, "completed"), (OTHER, "pending")]
            observations["stored_queue"] = stored
    finally:
        await database.close_db()
    return {"distributions": versions, "observations": observations}


async def read_routes(client, root: str, *, expected_queue: tuple, dlq_count: int) -> dict:
    found = {}
    for route in ROUTES:
        response = await client.get(root + route, params={**DATES, "limit": 500})
        assert response.status_code == 200, (route, response.status_code, response.text[:500])
        if route.endswith("/export"):
            assert response.headers["content-type"].startswith("text/csv")
            assert response.headers["content-disposition"] == f'attachment; filename="board-{BOARD}-kg-analytics.csv"'
            found[route] = response.text
        else:
            found[route] = response.json()
    payload = found["kg"]
    assert found["kg-effectiveness"] == payload
    assert found["kg/export"] == found["kg-effectiveness/export"]
    domains = {item["domain"]: (index, item) for index, item in enumerate(payload["domains"])}
    queue_index, queue = domains["active_queue"]
    dead_index, dead = domains["technical_dlq"]
    assert (
        queue["count"], queue["age"]["p50_hours"], queue["age"]["p95_hours"], queue["age"]["oldest_hours"],
    ) == expected_queue
    assert queue["age"]["sample_count"] == queue["count"]
    assert dead["count"] == dlq_count
    assert dead["age"]["oldest_hours"] == (6.0 if dlq_count else None)
    assert payload["health"]["reason_codes"] == ["graph:metric.unavailable"]
    rows = {row["path"]: json.loads(row["json_value"]) for row in csv.DictReader(io.StringIO(found["kg/export"]))}
    assert rows[f"$.domains[{queue_index}].count"] == queue["count"]
    assert rows[f"$.domains[{queue_index}].age.p95_hours"] == queue["age"]["p95_hours"]
    assert rows[f"$.domains[{dead_index}].count"] == dlq_count
    assert rows["$.query_fingerprint"] == payload["query_fingerprint"]
    return found


async def read_errors(client, root: str) -> dict:
    errors = {}
    for route in ROUTES:
        for case, board_root, params, status, code in (
            ("invalid_window", root, {"from": "2026-08-21", "to": "2026-08-19"}, 400, "analytics_query_invalid"),
            ("historical_as_of", root, {**DATES, "as_of": "2026-08-20T11:00:00Z"}, 409, "analytics_historical_as_of_unsupported"),
            ("other_owner", root.replace(BOARD, OTHER), DATES, 404, "board_not_found"),
        ):
            result = await client.get(board_root + route, params=params)
            assert result.status_code == status, (route, case, result.status_code, result.text)
            detail = result.json()["detail"]
            assert (detail.get("code") or detail.get("error")) == code, detail
            errors[f"{route}/{case}"] = {"status": status, "detail": detail}
    return errors


def seed_cognitive_ledger(core: str, app, evidence) -> None:
    audit = import_module(f"{core}.kg.rebuild_audit")
    composition = import_module(f"{core}.composition")
    with composition.runtime_composition_scope(app.state.runtime_composition):
        store = audit.CognitiveConsolidationItemStore(
            artifact_store=evidence.require_rebuild_audit_artifact_store()
        )
        sources = []
        for number in range(1, 503):
            artifact_type = "bug" if number == 502 else "spec"
            identity = f"00000000-0000-4000-9000-{number:012d}"
            sources.append({"artifact_type": artifact_type, "id": identity,
                            "source_ref": f"{artifact_type}:{identity}"})
        result = store.materialize_from_marker(
            board_id=BOARD, kg_generation_id="analytics-fixture", event_ref="analytics-fixture-marker",
            source_set=sources, recorded_at=(NOW - timedelta(hours=8)).isoformat(),
        )
        assert result.item_count == 502


async def read_cognitive_pages(client, root: str) -> dict:
    observations = {}
    params = {**DATES, "artifact_type": "spec", "cognitive_status": "pending", "limit": 500}
    for route in ("kg", "kg-effectiveness"):
        page_one = await client.get(root + route, params=params)
        assert page_one.status_code == 200, page_one.text
        first = page_one.json()
        assert first["next_cursor"]
        page_two = await client.get(root + route, params={**params, "cursor": first["next_cursor"]})
        assert page_two.status_code == 200, page_two.text
        second = page_two.json()
        assert second["next_cursor"] is None
        counts = [page["cognitive_inventory"]["by_status"]["pending"] for page in (first, second)]
        assert counts == [500, 1], counts
        assert [page["cognitive_inventory"]["age"]["oldest_hours"] for page in (first, second)] == [8.0, 8.0]

        # Ask for one row explicitly. The export contract still returns the full
        # filtered inventory, following its own cursor across both pages.
        export = await client.get(root + route + "/export", params={**params, "limit": 1})
        assert export.status_code == 200, export.text
        rows = {row["path"]: json.loads(row["json_value"])
                for row in csv.DictReader(io.StringIO(export.text))}
        assert rows["$.complete"] is True
        assert rows["$.page_count"] == 2
        for index, page in enumerate((first, second)):
            base = f"$.pages[{index}]"
            assert rows[base + ".cognitive_inventory.by_status.pending"] == counts[index]
            assert rows[base + ".cognitive_inventory.age.oldest_hours"] == 8.0
            assert rows[base + ".query_fingerprint"] == page["query_fingerprint"]
        observations[route] = {"route_pending_counts": counts, "export_pending_total": sum(counts),
                               "export_pages": rows["$.page_count"], "fixture_excluded_bugs": 1}
    return observations


def main() -> None:
    from lite_baseline_inventory import BASELINES
    from verify_lite_analytics_transport import isolated_environment
    from verify_lite_wheel import verify_installed_wheel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag-python", required=True, type=Path)
    parser.add_argument("--lite-python", required=True, type=Path)
    parser.add_argument("--tag-core", required=True, type=Path)
    parser.add_argument("--tag-community", required=True, type=Path)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve()
    wheel = args.wheel.resolve()
    tags = {}
    sources = {"core": args.tag_core.resolve(), "community": args.tag_community.resolve()}
    for edition, checkout in sources.items():
        pin = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        assert pin == BASELINES[edition][1], (edition, pin)
        assert not subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"])
        tags[edition] = pin
    provenance = verify_installed_wheel(wheel, source.parents[1], args.lite_python.absolute())
    output = args.output_dir.resolve()
    output.mkdir()
    runs = {}
    for edition, python in (("tagged", args.tag_python), ("lite", args.lite_python)):
        directory = output / edition
        directory.mkdir()
        env = {
            **isolated_environment(), "DATA_DIR": str(directory), "KG_BASE_DIR": str(directory / "kg"),
            "DATABASE_URL": f"sqlite+aiosqlite:///{(directory / 'pulse.db').as_posix()}",
            "UPLOAD_DIR": str(directory / "uploads"), "METRICS_DIR": str(directory / "metrics"),
        }
        with (directory / "run.log").open("wb") as log:
            subprocess.run([str(python.absolute()), "-I", "-B", "-u", str(source), "--edition", edition,
                            *(str(checkout) for checkout in sources.values())],
                           cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
        runs[edition] = json.loads((directory / "observations.json").read_bytes())
    assert runs["tagged"]["observations"] == runs["lite"]["observations"], output
    result = {"tags": tags, "wheel_sha256": sha256(wheel.read_bytes()).hexdigest(), "wheel_provenance": provenance,
              "stages": ["empty", "active", "completed"], "routes": list(ROUTES),
              "success_cases": 12, "error_cases": len(runs["lite"]["observations"]["errors"]),
              "cognitive_requests": 6, "cognitive_paging": runs["lite"]["observations"]["cognitive_paging"]}
    (output / "comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Matched 24 controlled KG Analytics responses and the pagination results for 6 additional requests.")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if sys.argv[1:2] == ["--edition"]:
        result = asyncio.run(exercise(sys.argv[2], sys.argv[3:]))
        Path("observations.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    else:
        main()
