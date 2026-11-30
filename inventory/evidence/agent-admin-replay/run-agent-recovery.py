"""Exercise due and deferred Board erasure against separate private fixture copies."""

from argparse import ArgumentParser
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from time import monotonic, sleep

sys.path.insert(0, os.environ["R5_REPLAY_SCRIPTS"])
from replay_lite_gate_reviews import isolated_environment
from replay_lite_preset_pair import server
from replay_lite_requirement_lint import RestCapture, store_integrity
from replay_lite_stage_creation import read, write


def compact_state(db, roles):
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=10)) as connection:
        deleted = connection.execute("SELECT count(*) FROM boards WHERE id = ?", (roles["control-board"],)).fetchone()[0]
        surviving = connection.execute("SELECT count(*) FROM boards WHERE id = ?", (roles["work-board"],)).fetchone()[0]
        pending = connection.execute("SELECT count(*) FROM kg_board_erasure_jobs WHERE board_id = ?",
                                     (roles["control-board"],)).fetchone()[0]
    return {"pending_erasure_jobs": pending, "deleted_board_rows": deleted, "surviving_board_rows": surviving}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("before_due", "after_due"), required=True)
    args = parser.parse_args()
    lab = Path(__file__).resolve().parent
    fixture = (lab / "agent-lite/candidate").resolve(strict=True)
    source = (fixture / "home").resolve(strict=True)
    if not source.is_relative_to(lab):
        raise ValueError("The captured fixture escaped its private lab")
    for directory, directories, files in os.walk(source):
        for name in directories + files:
            candidate = Path(directory) / name
            if candidate.is_symlink() or candidate.is_junction() or not candidate.resolve().is_relative_to(source):
                raise ValueError("The captured fixture contains a link outside its private store")
    output = lab / "agent-recovery" / args.mode
    output.mkdir(parents=True)
    home = output / "home"
    shutil.copytree(source, home)
    db = (home / "data/pulse.db").resolve(strict=True)
    if not db.is_relative_to(home):
        raise ValueError("The fixture database escaped its copied home")
    roles = {label: identity for identity, label in json.loads((fixture / "ids-complete.json").read_bytes()).items()}
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as connection, connection:
        saved, = connection.execute("SELECT next_attempt_at FROM kg_board_erasure_jobs WHERE board_id = ?",
                                    (roles["control-board"],)).fetchone()
        original_due = datetime.fromisoformat(saved)
        controlled_due = original_due
        if args.mode == "before_due":
            controlled_due = now + timedelta(minutes=15)
            count = connection.execute("UPDATE kg_board_erasure_jobs SET next_attempt_at = ? WHERE board_id = ?",
                                       (controlled_due.isoformat(sep=" "), roles["control-board"])).rowcount
            assert count == 1
        else:
            assert original_due <= now
    write(output / "schedule.json", {"fixture_copy": True, "original": original_due.isoformat(),
                                     "observed_now": now.isoformat(), "tested_due": controlled_due.isoformat()})
    env = isolated_environment(home)
    env.pop("DATABASE_URL", None)
    env["OKTO_PULSE_SKIP_DEMO_SEED"] = "1"
    with (output / "init.log").open("wb") as log:
        subprocess.run([sys.executable, "-I", "-B", "-m", "pulse_lite.cli", "init", "--home", str(home)],
                       cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=240, check=True)
    before = compact_state(db, roles)
    with server("lite", output, 2) as origin:
        deadline = monotonic() + 90
        after = compact_state(db, roles)
        while args.mode == "after_due" and after["pending_erasure_jobs"] and monotonic() < deadline:
            sleep(.5)
            after = compact_state(db, roles)
        capture = RestCapture(output)
        capture.origin = origin
        work = roles["work-board"]
        grant, = capture("surviving grant", "GET", f"/agents/board/{work}")
        share, = capture("surviving share", "GET", f"/boards/{work}/shares")
        assert grant["id"] == roles["primary-agent"]
        assert share["id"] == roles["primary-share"] and share["permission"] == "editor"
    assert store_integrity(output) == "ok"
    result = {"after_manual_init_before_serve": before, "after_restart": after,
              "surviving_agent_and_share_verified": True,
              "global_binding_present": (home / "global/graph_backend_binding.json").is_file()}
    write(output / "recovery.json", result)
    expected = read("r5-agent-board-admin-rest-replay.json")["cold_delete"]["explicit_init_recovery"][args.mode]["result"]
    assert result == expected, result
    print(f"{args.mode}: recorded the expected deletion retry and surviving grant and share", flush=True)


if __name__ == "__main__":
    main()
