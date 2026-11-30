"""Read back the two administration replays and preserve the cold deletion witness."""
from pathlib import Path
from time import monotonic, sleep
import json
import re
import sqlite3
import sys

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, write_json

edition = sys.argv[1]
root = Path(__file__).resolve().parent / edition
raw = json.loads((root / "raw-complete.json").read_bytes())
ids = json.loads((root / "ids-complete.json").read_bytes())
aliases = {label: identity for identity, label in ids.items()}
work = aliases["work-board"]
control = aliases["control-board"]
survivor = aliases["primary-agent"]
replay = Replay(root)

def origin(phase):
    deadline = monotonic() + 135
    path = root / f"ready-{phase}.json"
    while monotonic() < deadline:
        if path.exists():
            try:
                value = json.loads(path.read_bytes())["origin"]
            except json.JSONDecodeError:
                pass
            else:
                assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", value)
                return value
        sleep(.25)
    raise TimeoutError(path)

def proof():
    home = (root / "home").resolve(strict=True)
    database = (home / "data" / "pulse.db").resolve(strict=True)
    assert database.is_relative_to(home)
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10) as db:
        board_rows = db.execute("SELECT count(*) FROM boards WHERE id = ?", (control,)).fetchone()[0]
        jobs = db.execute("SELECT count(*) FROM kg_board_erasure_jobs WHERE board_id = ?", (control,)).fetchone()[0]
        other = db.execute("SELECT count(*) FROM boards WHERE id = ?", (work,)).fetchone()[0]
    return {"status": raw["board.delete.control"]["status"], "board_rows": board_rows, "pending_jobs": jobs,
            "survivor_rows": other, "global_binding_exists": (home / "global/graph_backend_binding.json").is_file()}

def remove_migration_observation(row):
    if row.get("id") == survivor:
        flags = row["permission_flags"]
        if "card" in flags:
            expected = {"move": {"in_progress_to_not_started": True}}
            assert flags.pop("card") == expected
            return True
    return False

def check_restart(before, after):
    old = json.loads(json.dumps(before))
    new = json.loads(json.dumps(after))
    added = 0
    if isinstance(new["body"], dict):
        added += remove_migration_observation(new["body"])
    if isinstance(new["body"], list):
        for row in new["body"]:
            added += remove_migration_observation(row)
    assert old == new
    return added

if edition == "candidate" and not (root / "restart").exists():
    replay.origin = origin(1)
    body = replay.call("board.list.final", "GET", "/boards", route="/api/v1/boards")
    assert work in {row["id"] for row in body} and control not in {row["id"] for row in body}
    raw.update(replay.cases)
    (root / "restart").touch()

observation = proof()
assert observation["board_rows"] == 0 and observation["survivor_rows"] == 1
assert observation["pending_jobs"] == (1 if edition == "candidate" else 0)
assert observation["status"] == (500 if edition == "candidate" else 204)
replay.origin = origin(2)
added_fields = {}
for name, path in (
    ("agent.list.catalog.final", "/agents"),
    ("agent.list.work.final", f"/agents/board/{work}"),
    ("agent.get.final", f"/agents/{survivor}"),
    ("shares.list.final", f"/boards/{work}/shares"),
    ("board.list.final", "/boards"),
):
    before = raw.get(name)
    route = before["route"] if before else "/api/v1/boards"
    replay.call(name + ".restart", "GET", path, route=route)
raw.update(replay.cases)

write_json(root / "after-complete.json", raw)
write_json(root / "cold-delete.json", observation)
write_json(root / "startup-flag-refresh.json", added_fields)

print(edition, "completed five restart reads and recorded the isolated deletion result")


