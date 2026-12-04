"""Exercise saved Refinement receipt content and enforcement modes."""

import asyncio
import json
import os
from pathlib import Path
import sys

ROOT = Path.cwd()
LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent / "refinement-receipt-controls"))
from replay import POLICY, attach, inspect, seed
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel

REASON = "code_investigation_capability_missing"
MODES = {"restore_content": "blocking", "advisory": "advisory"}


def configure(api, board, policy):
    stored = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": policy}})["settings"]
    assert stored["code_traceability"] == policy


def complete(api, mcp, name, case):
    board, subject = case["board"], case["subject"]
    path = f"/refinements/{subject}"
    if name == "advisory":
        guide = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "refinement", "target_id": subject})
        result = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
            "board_id": board, "entity_ref": {"type": "refinement", "id": subject}, "action": "complete",
            "request_id": f"finish-{name}", "expected_revision": guide["transition_revision"],
        }})
        assert not result.get("isError") and result["structuredContent"]["state"] == "done", result
        case["completion"] = {"transport": "mcp", "decision": result["structuredContent"]}
    else:
        decision = api("POST", path + "/move", {"status": "done"})
        assert decision["status"] == "done"
        case["completion"] = {"transport": "rest", "http": 200, "decision": decision}
    case["completed"] = api("GET", path)
    assert case["completed"]["status"] == "done"


def run(label):
    folder = LAB / label
    folder.mkdir(exist_ok=False)
    package = json.loads((ROOT / "inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())["wheel"]
    python = Path(sys.executable)
    assert verify_installed_wheel(ROOT / "dist" / Path(package["path"]).name, ROOT, python)["wheel_sha256"] == package["sha256"]
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "PYTHONPATH"):
        os.environ.pop(key, None)
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")

    cases = {}
    with serve(python, folder, 1) as (api, _):
        control, = api("GET", "/boards")
        agent = api("POST", "/agents", {"name": "Refinement receipt mode verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for name in MODES:
            board = api("POST", "/boards", {"name": f"Receipt mode fixture {name}"}, expect=201)["id"]
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            settings = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": POLICY}})["settings"]
            base = settings["code_traceability"]
            assert POLICY.items() <= base.items()
            cases[name] = {"board": board, "subject": f"refinement-mode-{name}", "base": base}
    home = folder / "lite-home"
    asyncio.run(seed(home / "data/pulse.db", home, cases))
    print("Seeded two disposable Refinements.", flush=True)

    with serve(python, folder, 2) as (api, mcp_url):
        with mcp_session(mcp_url, credential, bearer=True) as mcp:
            for name, case in cases.items():
                receipt, evidence, _ = attach(api, name, case, credential)
                assert "safe_excerpt" not in receipt["capabilities"]
                case.update(receipt=receipt, evidence=evidence)
                case["initial"] = inspect(api, mcp, case, case["base"])
                strict = {**case["base"], "receipt_content": "safe_excerpt"}
                configure(api, case["board"], strict)
                case["blocked"] = inspect(api, mcp, case, strict, blocker=REASON)
                case["saved"] = {**strict, "mode": MODES[name]}
                if case["saved"] != strict:
                    configure(api, case["board"], case["saved"])
            advisory = cases["advisory"]
            invalid = api("PATCH", f"/boards/{advisory['board']}", {
                "settings": {"code_traceability": {**advisory["saved"], "mode": "off"}},
            }, expect=422)
            after_invalid = api("GET", f"/boards/{advisory['board']}")["settings"]["code_traceability"]
            assert after_invalid == advisory["saved"]
            invalid_mode = {"status": 422, "response": invalid, "policy": after_invalid}
    print("Saved the blocking and advisory policies with safe_excerpt.", flush=True)

    with serve(python, folder, 3) as (api, mcp_url):
        assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
        with mcp_session(mcp_url, credential, bearer=True) as mcp:
            for name, case in cases.items():
                blocker = REASON if name == "restore_content" else None
                case["reopened"] = inspect(api, mcp, case, case["saved"], blocker=blocker)
                if name == "restore_content":
                    configure(api, case["board"], case["base"])
                    case["restored"] = inspect(api, mcp, case, case["base"])
                complete(api, mcp, name, case)
                print(f"{name}: {MODES[name]} policy read after restart, completed through {case['completion']['transport']}.",
                      flush=True)
    (folder / "observed.json").write_text(json.dumps({"wheel": package, "original_stores_used": False,
                                                    "control_board_unchanged": True, "cases": cases,
                                                    "invalid_mode": invalid_mode},
                                                   indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run(sys.argv[1])
