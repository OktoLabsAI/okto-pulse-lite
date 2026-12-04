"""Resume the copied home after the installed worker's actual claim expires."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

from stage_replay import serve, write_json

root = Path(__file__).resolve().parent
edition, workspace = sys.argv[1:]
assert edition in ("baseline", "lite")
directory = root / (edition + "-recovery")
home = directory / "home"
source = root / edition / "home"
assert home.resolve().is_relative_to(directory.resolve())
db, = home.rglob("pulse.db")
src, = source.rglob("pulse.db")
sys.path.insert(0, str(Path(workspace).resolve() / "scripts"))
from verify_lite_kg_worker_recovery import BOARD_NAME, digest, observe, read_state

source_hash = digest(src)
before = read_state(db, board_name=BOARD_NAME)
claimed, = [row for row in before["queue"] if row["status"] == "claimed"]
expiry = datetime.fromisoformat(claimed["claim_timeout_at"]).replace(tzinfo=timezone.utc)
claimed_at = datetime.fromisoformat(claimed["claimed_at"]).replace(tzinfo=timezone.utc)
sample_at = datetime.now(timezone.utc)
assert len(before["queue"]) == 3 and claimed_at <= sample_at < expiry
print(edition, "native claim expires", expiry.isoformat(), flush=True)
delay = (expiry - datetime.now(timezone.utc)).total_seconds()
if delay > 0:
    time.sleep(delay + 0.1)
started_at = datetime.now(timezone.utc)
assert sample_at < expiry < started_at
with serve(edition, directory, home, 3, []) as origin:
    replay = observe(origin, db, seconds=135)
after = read_state(db, board_name=BOARD_NAME)
assert digest(src) == source_hash
write_json(directory / "runtime.json", {
    "edition": edition, "input_db_sha256": source_hash,
    "claim": {"created_at": claimed_at.isoformat(), "sampled_at": sample_at.isoformat(),
              "expired_at": expiry.isoformat(), "restart_started_at": started_at.isoformat()},
    "before": before, "after_graceful_shutdown": after, "replay": replay,
})
print(edition, len(before["queue"]), len(after["queue"]), [row["processed"] for row in after["outbox"]],
      after["dead_letters"], flush=True)
