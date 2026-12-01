"""Check persisted Board deadlines on the installed Grafx Analytics route."""

from argparse import ArgumentParser
from contextvars import ContextVar
from functools import wraps
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import monotonic, sleep


SHORT_TIMEOUT_MS = 100
LONG_TIMEOUT_MS = 1200
ELAPSED_SECONDS = 0.25
ROUTE = "/kg/boards/{board_id}/exploration/analytics"
REQUEST = {"node_types": ["Decision"], "algorithm": "components"}
TIMEOUT_PROBLEM = {
    "type": "/errors/graph_query_timeout",
    "title": "graph_query_timeout",
    "status": 500,
}


def serve_with_test_clock() -> None:
    from pulse_lite.adapters import grafx_observations
    from pulse_lite.cli import main

    # Preserve the installed provider and native graph read. Only the deadline
    # clock inside analyze is controlled. Grafx still uses its own clock.
    ticks = ContextVar("analytics_clock", default=None)
    analyze = grafx_observations.CommunityGrafxAnalytics.analyze

    @wraps(analyze)
    def with_clock(*args, **kwargs):
        token = ticks.set(iter((0.0,)))
        try:
            return analyze(*args, **kwargs)
        finally:
            ticks.reset(token)

    def analytics_clock():
        active = ticks.get()
        return monotonic() if active is None else next(active, ELAPSED_SECONDS)

    grafx_observations.CommunityGrafxAnalytics.analyze = with_clock
    grafx_observations.monotonic = analytics_clock
    del sys.argv[1]
    main()


def read_budget(api, board_id: str) -> int:
    return api("GET", f"/boards/{board_id}")["settings"]["kg_query_timeout_ms"]


def edit_budget(api, board_id: str, value: int) -> None:
    result = api("PATCH", f"/boards/{board_id}", {"settings": {"kg_query_timeout_ms": value}})
    assert result["settings"]["kg_query_timeout_ms"] == value
    assert read_budget(api, board_id) == value


def prepare_graph(api, board_id: str) -> None:
    expires = monotonic() + 45
    while True:
        result = api("POST", f"/boards/{board_id}/runtime/activate", expect=(200, 503))
        if result.get("state") == "ready" or result.get("status") == "ready":
            return
        detail = result.get("detail", {})
        assert isinstance(detail, dict) and detail.get("code") == "board_runtime_busy", result
        assert detail.get("retryable") and monotonic() < expires, result
        sleep(1)


def query(api, board_id: str, seconds: float, expected: int) -> dict:
    response = api("POST", ROUTE.format(board_id=board_id),
                   {**REQUEST, "timeout_seconds": seconds}, expect=expected)
    if expected == 200:
        assert response["complete"] is True and response["algorithm"] == "components", response
        assert response["scope"]["node_types"] == ["Decision"]
        return {"http_status": expected, "complete": response["complete"], "nodes": response["nodes"]}
    assert all(response.get(key) == value for key, value in TIMEOUT_PROBLEM.items()), response
    return {"http_status": expected, "problem": response["title"]}


def execute(python: Path, workdir: Path) -> dict:
    from verify_lite_board_settings_runtime import serve

    fixture_entry = (str(Path(__file__).resolve()), "--serve-with-test-clock")
    with serve(python, workdir, 1, entry_point=fixture_entry) as (api, _):
        boards = {
            label: api("POST", "/boards", {"name": f"Graph deadline {label}"}, expect=201)["id"]
            for label in ("edited", "control")
        }
        for board_id in boards.values():
            edit_budget(api, board_id, LONG_TIMEOUT_MS)
            prepare_graph(api, board_id)
        before = {label: query(api, board_id, 30, 200) for label, board_id in boards.items()}
        edit_budget(api, boards["edited"], SHORT_TIMEOUT_MS)
        after = {
            "edited": query(api, boards["edited"], 30, 500),
            "control": query(api, boards["control"], 30, 200),
            "control_lower_request": query(api, boards["control"], 0.1, 500),
        }
        api("PATCH", f"/boards/{boards['edited']}", {"settings": {"kg_query_timeout_ms": 0}}, expect=422)
        assert read_budget(api, boards["edited"]) == SHORT_TIMEOUT_MS

    with serve(python, workdir, 2, entry_point=fixture_entry) as (api, _):
        persisted = {label: read_budget(api, board_id) for label, board_id in boards.items()}
        assert persisted == {"edited": SHORT_TIMEOUT_MS, "control": LONG_TIMEOUT_MS}, persisted
        for board_id in boards.values():
            prepare_graph(api, board_id)
        restarted = {
            "edited": query(api, boards["edited"], 30, 500),
            "control": query(api, boards["control"], 30, 200),
            "control_lower_request": query(api, boards["control"], 0.1, 500),
        }
        assert restarted == after
        edit_budget(api, boards["edited"], LONG_TIMEOUT_MS)
        restored = query(api, boards["edited"], 30, 200)
        assert restored == before["edited"]

    return {
        "route": "POST /api/v1" + ROUTE,
        "simulated_elapsed_seconds": ELAPSED_SECONDS,
        "before_edit": before,
        "after_edit": after,
        "invalid_zero_budget_http_status": 422,
        "persisted_settings_after_restart_ms": persisted,
        "queries_after_restart": restarted,
        "after_restoring_longer_deadline": restored,
    }


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main() -> None:
    from verify_lite_wheel import verify_installed_wheel

    parser = ArgumentParser(description=__doc__)
    for name in ("wheel", "workdir", "report"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    wheel = verify_installed_wheel(args.wheel.resolve(), root, Path(sys.executable))
    directory = args.workdir.resolve()
    assert not directory.is_relative_to(root), "Use a fresh directory outside the checkout"
    directory.mkdir()
    report = execute(Path(sys.executable), directory)
    report.update({
        "authority": ["A16", "A17"],
        "wheel_source_commit": args.source_commit,
        "installed_wheel": wheel,
        "scope": "Loopback REST and the installed Grafx Analytics adapter, using two disposable Board stores and a deterministic deadline clock.",
        "server_logs": {
            str(path): digest(path) for path in (directory / "serve-1.log", directory / "serve-2.log")
        },
    })
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Verified Board graph deadlines before the edit, after it, and after restart.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve-with-test-clock"]:
        serve_with_test_clock()
    else:
        main()
