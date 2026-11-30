"""Reopen the already validated disposable Board for in-viewport captures."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

repo, scratch = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import serve, write_json

original = scratch / edition
work = scratch / "framed" / edition
work.mkdir()
home = original / "home"
fixture = json.loads((original / "ready.json").read_bytes())
record = json.loads((original / "observed.json").read_bytes())
assert record["board"] == fixture["board"] and record["original_stores_used"] is False
assert home.resolve().is_relative_to(scratch.resolve()) and home.is_dir()
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
reference = record["phase_counts"]["after_restart"]

def verify_empty():
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        counts = {table: conn.execute(f"SELECT count(*) FROM {table} WHERE board_id=?", (fixture["board"],)).fetchone()[0]
                  for table in reference}
        assert counts == reference
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return counts

with serve(edition, work, home, 3, []) as origin:
    before = verify_empty()
    fixture["origin"] = origin
    write_json(work / "ready.json", fixture)
    deadline = monotonic() + 420
    while not (work / "browser.done").is_file():
        assert monotonic() < deadline, "In-viewport capture did not complete"
        sleep(0.25)
    assert before == verify_empty()
record["framed_capture_store_verified"] = True
write_json(work / "observed.json", record)

