"""Replay native KG workers against copies of two stopped synthetic Analytics homes."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time

from lite_baseline_inventory import BASELINES
from verify_lite_analytics_transport import http, normalize_response, tagged
from verify_lite_board_settings_runtime import serve
from verify_lite_wheel import verify_installed_wheel


BOARD_NAME = "=Analytics preservation"
ROUTES = ("kg", "kg-effectiveness", "kg/export", "kg-effectiveness/export")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_state(path: Path, *, board_name: str) -> dict:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        board, = connection.execute("SELECT id FROM boards WHERE name = ?", (board_name,)).fetchone()
        queue = connection.execute(
            """SELECT artifact_type, work_kind, status, attempts, triggered_at, claimed_at,
                      claim_timeout_at, last_error
                 FROM consolidation_queue WHERE board_id = ?
             ORDER BY artifact_type, work_kind, id""",
            (board,),
        )
        outbox = connection.execute(
            """SELECT event_type, processed_at IS NOT NULL AS processed, retry_count,
                      CASE WHEN instr(last_error, ':') > 0 THEN substr(last_error, 1, instr(last_error, ':') - 1)
                           ELSE last_error END AS error_code
                 FROM global_update_outbox WHERE board_id = ?
             ORDER BY created_at, id""",
            (board,),
        )
        dead_letters, = connection.execute(
            "SELECT count(*) FROM consolidation_dead_letter WHERE board_id = ?", (board,),
        ).fetchone()
        return {"board_id": board, "queue": [dict(row) for row in queue],
                "outbox": [dict(row) for row in outbox], "dead_letters": dead_letters}


def observe(origin: str, path: Path, *, seconds: int) -> dict:
    state = read_state(path, board_name=BOARD_NAME)
    board_id = state["board_id"]
    activation = []
    for delay in (1, 2, 4, 8, 0):
        result = http(origin, f"/boards/{board_id}/runtime/activate", method="POST", status=(200, 503))
        activation.append(result["status"])
        if result["status"] == 200:
            break
        assert result["body"]["detail"]["code"] == "board_runtime_busy", result
        time.sleep(delay)
    assert activation[-1] == 200, activation
    deadline = time.monotonic() + seconds
    changes = []
    while True:
        sampled = read_state(path, board_name=BOARD_NAME)
        if not changes or changes[-1]["state"] != sampled:
            changes.append({"at": datetime.now(timezone.utc).isoformat(), "state": sampled})
        active = sum(row["status"] in {"pending", "claimed"} for row in sampled["queue"])
        unprocessed = sum(not row["processed"] for row in sampled["outbox"])
        if (not active and not unprocessed) or time.monotonic() >= deadline:
            break
        time.sleep(2)

    prefix = f"/boards/{board_id}/analytics/"
    http_reports = {
        route: normalize_response(http(origin, prefix + route), {board_id: "<board_id>"})
        for route in ROUTES
    }
    return {"activation_http": activation, "sqlite_changes": changes,
            "active_items_at_last_sqlite_sample": active, "unprocessed_outbox_at_last_sqlite_sample": unprocessed,
            "reports": http_reports}


def replay_tagged(python: Path, sources: dict, home: Path, seconds: int) -> dict:
    database = home / "data/pulse.db"
    with tagged(python, sources, home, attempt=2) as origin:
        return observe(origin, database, seconds=seconds)


def replay_lite(python: Path, home: Path, seconds: int) -> dict:
    database = home / "lite-home/data/pulse.db"
    with serve(python, home, 1):
        log = (home / "serve-1.log").read_text(encoding="utf-8", errors="replace")
        origin = re.search(r"App:\s+(http://127\.0\.0\.1:\d+)", log)[1]
        return observe(origin, database, seconds=seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag-core", type=Path, required=True)
    parser.add_argument("--tag-community", type=Path, required=True)
    parser.add_argument("--tag-python", type=Path, required=True)
    parser.add_argument("--lite-python", type=Path, required=True)
    parser.add_argument("--tag-home", type=Path, required=True)
    parser.add_argument("--lite-home", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--wait-seconds", type=int, default=150)
    args = parser.parse_args()
    sources = {"core": args.tag_core.resolve(), "community": args.tag_community.resolve()}
    for edition, checkout in sources.items():
        pin = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        assert pin == BASELINES[edition][1], (edition, pin)
        assert not subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"])

    output = args.output_dir.resolve()
    tag_home, lite_home = args.tag_home.resolve(), args.lite_home.resolve()
    assert not output.is_relative_to(tag_home) and not output.is_relative_to(lite_home)
    input_dbs = {"tagged": tag_home / "data/pulse.db", "lite": lite_home / "data/pulse.db"}
    initial = {edition: read_state(path, board_name=BOARD_NAME) for edition, path in input_dbs.items()}
    before_sha = {edition: digest(path) for edition, path in input_dbs.items()}
    now = datetime.now(timezone.utc)
    claim_timeouts = [datetime.fromisoformat(row["claim_timeout_at"]).replace(tzinfo=timezone.utc)
                      for row in initial["tagged"]["queue"] if row["status"] == "claimed" and row["claim_timeout_at"]]
    assert claim_timeouts and all(timeout < now for timeout in claim_timeouts), claim_timeouts
    wheel = verify_installed_wheel(args.wheel.resolve(), Path(__file__).resolve().parents[1], args.lite_python.absolute())
    output.mkdir()
    tag_copy, lite_copy = output / "tagged", output / "lite"
    tag_copy.mkdir()
    lite_copy.mkdir()
    for name in ("data", "kg", "uploads", "metrics"):
        if (tag_home / name).is_dir():
            shutil.copytree(tag_home / name, tag_copy / name)
    shutil.copytree(lite_home, lite_copy / "lite-home")
    with ThreadPoolExecutor(max_workers=2) as pool:
        tag_job = pool.submit(replay_tagged, args.tag_python.absolute(), sources, tag_copy, args.wait_seconds)
        lite_job = pool.submit(replay_lite, args.lite_python.absolute(), lite_copy, args.wait_seconds)
        replay = {"tagged": tag_job.result(), "lite": lite_job.result()}

    assert {edition: digest(path) for edition, path in input_dbs.items()} == before_sha
    after = {"tagged": read_state(tag_copy / "data/pulse.db", board_name=BOARD_NAME),
             "lite": read_state(lite_copy / "lite-home/data/pulse.db", board_name=BOARD_NAME)}
    record = {
        "started_at": now.isoformat(), "wheel_sha256": digest(args.wheel), "wheel_provenance": wheel,
        "input_db_sha256": before_sha, "before": initial, "after_graceful_shutdown": after, "replay": replay,
    }
    path = output / "worker-recovery.json"
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print({edition: case["active_items_at_last_sqlite_sample"] for edition, case in replay.items()})


if __name__ == "__main__":
    main()
