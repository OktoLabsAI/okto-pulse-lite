"""Observe the copied Board without creating a peer or issuing any other mutating request."""
import json
from pathlib import Path
import runpy
from shutil import copytree
import sqlite3
from time import monotonic, sleep

LAB = Path(__file__).resolve().parent
shared = runpy.run_path(str(LAB / "board-root-inputs.py"))
Client, serve, snapshot, digest, sqlite_path, write_json = (
    shared[name] for name in ("Client", "serve", "snapshot", "digest", "sqlite_path", "write_json")
)
source = shared["FIXTURES"] / "lite/home"
work = LAB / "lite-elapsed-board-root"
home = work / "home"
copytree(source, home)
original_db, database = sqlite_path(source), sqlite_path(home)
initial = digest(snapshot(original_db))
assert initial == digest(snapshot(database))
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
    board, = db.execute("SELECT id FROM boards").fetchone()
from preheld_writer import attach, hold_writer
client = Client()
result = {"packages": shared["qualified_packages"](), "original_stores_used": False,
          "before_sha256": initial, "probes": []}
try:
    with hold_writer("lite", home, board) as release, serve("lite", work, home, 2, []) as client.origin:
        attach(client, "copied.activate", release, 4, [503] * 4)
        assert client.call("copied.board", "GET", f"/boards/{board}")["status"] == 200
        start = monotonic()
        result["initial"] = client.activate("copied.activate", board)
        for deadline in (15, 30, 45, 60):
            sleep(max(0, deadline - (monotonic() - start)))
            row = client.call(f"copied.wait_{deadline}", "POST", f"/boards/{board}/runtime/activate")
            result["probes"].append({"scheduled_seconds": deadline, "elapsed_seconds": round(monotonic() - start, 3),
                                     "status": row["status"]})
            if row["status"] == 200:
                assert row["body"] == {"board_id": board, "state": "ready"}
                break
            assert row["status"] == 503 and row["body"]["detail"]["code"] == "board_runtime_busy", row
        result["graph"] = client.call("copied.graph", "GET", f"/kg/boards/{board}/graph")["status"]
        result["topics"] = client.call("copied.topics", "GET", f"/boards/{board}/topics")["status"]
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT id FROM boards").fetchall() == [(board,)]
    result["after_sha256"] = digest(snapshot(database))
    result["source_after_sha256"] = digest(snapshot(original_db))
    assert result["after_sha256"] == result["source_after_sha256"] == initial
    write_json(work / "result.json", result)
finally:
    write_json(work / "http.json", client.captures)
