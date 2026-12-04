from pathlib import Path
import json
import subprocess
import sys

lab = Path(__file__).resolve().parent
sys.path.insert(0, str(lab / "helper"))
from stage_replay import Replay, serve

edition = sys.argv[1]
assert edition in {"baseline", "lite"}
work = lab / (sys.argv[2] if len(sys.argv) == 3 else edition)
work.mkdir()
with serve(edition, work, work / "home", 1, []) as origin:
    replay = Replay(work)
    replay.origin = origin
    board = replay.call("board", "POST", "/boards", 201, {"name": "Spec editor keyboard fixture"})
    assert board["name"] == "Spec editor keyboard fixture"
    (work / "fixture.json").write_text(json.dumps({"board": board["id"], "name": board["name"],
                                                  "original_stores_used": False}, indent=2) + "\n", encoding="utf-8")
    prefix = ["rtk", "proxy", "C:/Users/jpamb/AppData/Local/npm-cache/_npx/31e32ef8478fbf80/node_modules/.bin/playwright-cli.cmd",
              f"-s=r5-settings-replay-{edition}"]
    with (work / "browser.log").open("wb") as log:
        try:
            subprocess.run([*prefix, "open", origin, "--browser=chrome"], cwd=work, check=True, timeout=90)
            subprocess.run([*prefix, "snapshot"], cwd=work, check=True, timeout=60)
            subprocess.run([*prefix, "run-code", "--filename", str(lab / "settings.js")],
                           cwd=work, check=True, timeout=220, stdout=log, stderr=subprocess.STDOUT)
        finally:
            subprocess.run([*prefix, "close"], cwd=work, timeout=45)
