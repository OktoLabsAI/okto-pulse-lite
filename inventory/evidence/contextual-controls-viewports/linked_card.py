import json
from pathlib import Path
import sys

repo, directory = map(Path, sys.argv[1:3])
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, write_json

ready = json.loads((directory / "ready.json").read_bytes())
assert ready["original_stores_used"] is False
assert ready["origin"].startswith("http://127.0.0.1:")
assert (directory / "home").resolve().is_relative_to(directory.resolve())
client = Replay(directory)
client.origin = ready["origin"]
recorded = json.loads((directory / "before.json").read_bytes())["spec"]
spec = client.call("spec", "GET", f"/specs/{recorded['id']}", 200)
board_id = spec["board_id"]
created = client.call("linked", "POST", f"/boards/{board_id}/cards", 201, {
    "title": "Contextual control audit Task", "spec_id": recorded["id"],
})["card"]
after = client.call("readback", "GET", f"/specs/{recorded['id']}", 200)
assert {key: after.get(key) for key in recorded} == recorded
assert created["spec_id"] == spec["id"]
write_json(directory / "linked-card.json", {"edition": ready["edition"], "spec_id": spec["id"],
                                         "card_id": created["id"], "spec_unchanged": True})
