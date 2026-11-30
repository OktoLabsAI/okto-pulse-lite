from hashlib import sha256
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

edition = sys.argv[1]
root = Path(__file__).resolve().parent / edition
root.mkdir()
home = root / "home"
assert not home.exists()
replay = Replay(root)
binding = home / "global" / "graph_backend_binding.json"
route = "/api/v1/boards/{board_id}"

with serve(edition, root, home, 1, []) as origin:
    replay.origin = origin
    assert binding.is_file()
    binding_hash = sha256(binding.read_bytes()).hexdigest()
    starter, = replay.call("boards.initial", "GET", "/boards", route="/api/v1/boards")
    target = replay.call("board.create", "POST", "/boards", 201, {"name": "Disposable cold-start Board"}, "/api/v1/boards")
    uri = "/boards/" + target["id"]
    replay.call("board.delete", "DELETE", uri, 204, route=route)
    assert replay.call("board.delete.missing", "DELETE", uri, 404, route=route) == {"detail": "Board not found"}
    assert replay.call("board.list", "GET", "/boards", route="/api/v1/boards") == [starter]

    db_path = home / "data" / "pulse.db"
    if not db_path.exists():
        db_path = home / "pulse.db"
    with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True) as db:
        outcome = {
            "status": replay.cases["board.delete"]["status"],
            "board_rows": db.execute("SELECT count(*) FROM boards WHERE id = ?", (target["id"],)).fetchone()[0],
            "pending_jobs": db.execute("SELECT count(*) FROM kg_board_erasure_jobs WHERE board_id = ?", (target["id"],)).fetchone()[0],
            "survivor_rows": db.execute("SELECT count(*) FROM boards WHERE id = ?", (starter["id"],)).fetchone()[0],
            "global_binding_exists": binding.is_file(),
        }
    assert outcome == {"status": 204, "board_rows": 0, "pending_jobs": 0, "survivor_rows": 1, "global_binding_exists": True}

with serve(edition, root, home, 2, []) as origin:
    replay.origin = origin
    assert sha256(binding.read_bytes()).hexdigest() == binding_hash
    boards = replay.call("board.list.restart", "GET", "/boards", route="/api/v1/boards")
    assert [item["id"] for item in boards] == [starter["id"]]
    assert replay.call("board.delete.restart", "DELETE", uri, 404, route=route) == {"detail": "Board not found"}

write_json(root / "capture.json", {
    "explicit_init_before_serve": edition == "baseline",
    "after_delete": outcome,
    "deletions": {name: case for name, case in replay.cases.items() if case["method"] == "DELETE"},
    "surviving_board_after_restart": True,
    "global_binding_unchanged_after_restart": True,
})
