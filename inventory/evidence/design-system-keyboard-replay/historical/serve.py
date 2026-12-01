import json
import os
from pathlib import Path
import re
import sys
import time

root, lab = (Path(value).resolve() for value in sys.argv[1:3])
directory = lab / sys.argv[3]
directory.mkdir(parents=True)
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import serve

os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(key, None)
with serve(Path(sys.executable), directory, 1) as (api, _):
    origin = re.search(rb"App:\s*(http://127\.0\.0\.1:\d+)", (directory / "serve-1.log").read_bytes())[1].decode()
    board, = api("GET", "/boards")
    target = board["id"]
    global_ds = api("POST", "/design-systems", {
        "title": "Keyboard Global", "scope": "global", "payload": {"content": "Global token documentation."},
    })
    inline_ds = api("POST", "/design-systems", {
        "title": "Keyboard Inline", "scope": "inline", "board_id": target, "payload": {"content": "Inline token documentation."},
    })
    paths = ["/design-systems?scope=global", f"/boards/{target}/design-system",
             f"/design-systems/{global_ds['id']}", f"/design-systems/{inline_ds['id']}"]
    initial = {path: api("GET", path) for path in paths}
    (directory / "ready.json").write_text(json.dumps({
        "url": origin, "board": target, "global": global_ds["id"], "inline": inline_ds["id"],
    }), encoding="utf-8")
    print(f"Ready at {origin}", flush=True)
    for _ in range(480):
        if (directory / "stop").exists():
            break
        time.sleep(1)
    else:
        raise RuntimeError("Browser replay did not signal completion")
    final = {path: api("GET", path) for path in paths}
    assert final == initial
    (directory / "readback.json").write_text(json.dumps({"unchanged": True, "checked_reads": len(paths)}), encoding="utf-8")


