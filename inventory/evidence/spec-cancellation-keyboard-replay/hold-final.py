from pathlib import Path
import sys
import time
workspace = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(workspace / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import serve, write_json

edition = sys.argv[1]
root = Path(__file__).resolve().parent / edition
root.mkdir(exist_ok=True)
for phase in (1,):
    signal = root / "stop"
    with serve(edition, root, root / "home", phase, []) as origin:
        write_json(root / f"ready-{phase}.json", {"origin": origin})
        print(f"{edition} phase {phase} ready", flush=True)
        deadline = time.monotonic() + 600
        while not signal.exists() and time.monotonic() < deadline:
            time.sleep(.25)
        if not signal.exists():
            break
