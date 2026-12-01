import json
import os
from pathlib import Path
import re
import sys
import time

root = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
lab = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import serve

directory = lab / sys.argv[1]
directory.mkdir()
os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(key, None)
with serve(Path(sys.executable), directory, 1) as (api, _):
    board = api("POST", "/boards", {"name": "Keyboard validation board"}, expect=201)
    board_id = board["id"]
    api("PATCH", f"/boards/{board_id}", {
        "settings": {"require_spec_validation": True, "require_full_context_for_critical_actions": False},
    })
    binding = f"/boards/{board_id}/checklist-bindings/spec/spec_validation"
    previous = api("GET", binding, expect=(200, 404, 422))
    if previous.get("mode") != "advisory":
        api("PUT", binding, {"mode": "advisory", "expected_revision": previous.get("expected_revision", 0),
                             "template_version_id": "/specify/v1"})
    spec = api("POST", f"/boards/{board_id}/specs", {
        "title": "Keyboard planning fixture", "delivery_context": "greenfield",
    }, expect=201)
    subject = f"/specs/{spec['id']}"
    changed = api("POST", subject + "/move", {"status": "review"})
    assert changed["status"] == "review"
    def observe():
        state = api("GET", subject)
        reviews = api("GET", subject + "/validations")
        return {"spec": state, "validations": reviews}

    before = observe()
    origin = re.search(rb"App:\s*(http://127\.0\.0\.1:\d+)", (directory / "serve-1.log").read_bytes())[1].decode()
    (directory / "ready.json").write_text(json.dumps({"url": origin, "board": board_id, "name": board["name"],
                                                    "spec": spec["id"]}), encoding="utf-8")
    print(f"Ready {origin}", flush=True)
    deadline = time.monotonic() + 1200
    while not (directory / "stop").exists() and time.monotonic() < deadline:
        time.sleep(.4)
    assert (directory / "stop").exists()
    after = observe()
    assert after == before
    (directory / "readback.json").write_text(json.dumps({
        "unchanged": True, "status": after["spec"]["status"], "validation_count": len(after["validations"]),
        "version": after["spec"]["version"], "edition": after["spec"]["edition"],
    }), encoding="utf-8")

