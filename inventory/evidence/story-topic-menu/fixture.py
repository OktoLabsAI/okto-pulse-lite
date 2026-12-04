"""Run a disposable installed Board with two Topics for the browser replay."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

repo, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in ("baseline", "lite")
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work / "home"
assert home.resolve().is_relative_to(work.resolve()) and not home.exists()
replay = Replay(work)
label = "Topic actions audit Board"
names = ("Source topic for audit", "Target topic for audit")
def read_topics(phase):
    result = replay.call(f"topics-{phase}", "GET", f"/boards/{board}/topics", 200)
    rows = result["items"] if isinstance(result, dict) else result
    records = {row["name"]: row for row in rows}
    assert set(records) == set(names) and not any(row["archived"] for row in rows), result
    database, = home.rglob("pulse.db")
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return records

with serve(edition, work, home, 1, []) as origin:
    replay.origin = origin
    board = replay.call("board", "POST", "/boards", 201, {"name": label})["id"]
    replay.call("activate", "POST", f"/boards/{board}/runtime/activate", 200, {})
    for i, name in enumerate(names):
        replay.call(f"topic-{i}", "POST", f"/boards/{board}/topics", 201,
                    {"name": name, "description": "Disposable Topic menu verification"})
    initial = read_topics("before")
    write_json(work / "ready.json", {"origin": origin, "board": board, "edition": edition,
                                     "name": label, "original_stores_used": False})
    deadline = monotonic() + 420
    while not (work / "browser.done").is_file():
        assert monotonic() < deadline, "Browser did not complete in the disposable fixture"
        sleep(0.25)
    after = read_topics("after")
with serve(edition, work, home, 2, []) as origin:
    replay.origin = origin
    restarted = read_topics("restart")
assert initial == after == restarted
write_json(work / "observed.json", {"edition": edition, "before": initial, "after": after, "restart": restarted,
                                    "sqlite_integrity": "ok", "original_stores_used": False})

