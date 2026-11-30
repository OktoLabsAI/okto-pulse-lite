"""Create independent Analytics homes through the installed CLIs."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
scripts = Path(sys.argv[2]).resolve() / "scripts"
sys.path.insert(0, str(scripts))
from verify_lite_analytics_transport import seed
from verify_lite_kg_worker_recovery import BOARD_NAME, read_state

from stage_replay import serve, write_json

edition = sys.argv[1]
assert edition in ("baseline", "lite")
directory = root / edition
directory.mkdir()
home = directory / "home"
with serve(edition, directory, home, 1, []) as origin:
    ids = seed(origin)
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home.resolve())
observed = read_state(db, board_name=BOARD_NAME)
assert ids["board_id"] == observed["board_id"]
write_json(directory / "seed.json", {"resources": ids, "state": observed})
print(edition, [(row["artifact_type"],row["status"]) for row in observed["queue"]],
      [row["processed"] for row in observed["outbox"]],flush=True)
