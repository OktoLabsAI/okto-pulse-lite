
"""Exercise the Task completion switch after restarting the same installed store."""
import json
import os
from pathlib import Path
import sys

repo = Path.cwd()
sys.path.insert(0, str(repo / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session
from verify_lite_overlap_policy_restart import start_server
from verify_lite_task_validation_completion import DONE, OPTIONS, prepare
from verify_lite_task_validation_policy import make_card, make_spec
from verify_lite_wheel import verify_installed_wheel

lab = Path(sys.argv[1]).resolve()
python = Path(sys.executable).absolute()
wheel_path = Path(sys.argv[2]).resolve()
os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
wheel = verify_installed_wheel(wheel_path, Path(sys.argv[3]), python)
board_policy = {**OPTIONS, "require_task_validation": True, "require_full_context_for_critical_actions": False}
blocker = "scope_progress_incomplete"
fixture = {}

with start_server(python, lab, 1) as (api, _):
    for label in ("edited", "control"):
        board = api("POST", "/boards", {"name": f"Validation switch {label}", "settings": board_policy}, expect=201)["id"]
        spec = make_spec(api, board, "Persist a note")
        subjects = ("mcp", "rest", "restore") if label == "edited" else ("control",)
        fixture[label] = {"board": board, "spec": spec, "cards": {
            name: make_card(api, board, spec, f"Complete the note task {name}") for name in subjects}}
    agent = api("POST", "/agents", {"name": "Validation switch verifier"}, expect=201)
    credential = agent["reveal_once_secret"]
    for group in fixture.values():
        api("POST", f"/agents/{agent['agent']['id']}/boards/{group['board']}", expect=201)
for group in fixture.values():
    prepare(lab, group["board"], group["spec"])

def board_path(label):
    return f"/boards/{fixture[label]['board']}"

def assert_settings(api, label, required):
    settings = api("GET", board_path(label))["settings"]
    assert all(settings[key] == value for key, value in (board_policy | {"require_task_validation": required}).items()), settings
    return settings

def patch_switch(api, required):
    before = api("GET", board_path("edited"))["settings"]
    edited = api("PATCH", board_path("edited"), {"settings": {"require_task_validation": required}})["settings"]
    assert edited == before | {"require_task_validation": required}
    return edited

def check_decision(api, mcp, group, subject, required, label, *, action=None):
    board = fixture[group]["board"]
    spec = fixture[group]["spec"]
    identity = fixture[group]["cards"][subject]
    path = f"/cards/{identity}"
    before = api("GET", path)
    assert before["status"] == "in_progress" and before["validation_config"]["required"] is required
    progress = api("GET", f"/boards/{board}/specs/{spec}/scope-progress?card_id={identity}")
    assert progress["validation"] == {"completed":0,"total":0,"percent":"unknown"}
    proxy = call_tool(mcp, "pulse_next", {"board_id":board,"target_type":"task","target_id":identity})
    progress_gate, = [gate for gate in proxy["gates"] if gate["id"] == "card.done.scope_progress"]
    assert progress["completion_gate"] == progress_gate
    assert progress_gate["configuration"]["scenario_results_required"] is required
    assert progress_gate["result"] == ("fail" if required else "skipped"), progress_gate
    missing = [item["blocking"] for item in proxy["pending"] if item["kind"] == "card_without_scenarios"]
    assert missing == ([True] if required else []), missing
    preview = api("GET", f"/boards/{board}/allowed-transitions?entity_type=card&entity_id={identity}")
    move, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "done"]
    reason = move["blocked_reason"]
    assert bool(reason) is required, move
    native_gate, = [gate for gate in proxy["gates"] if gate["id"].startswith("card.done.") and gate["origin"] == preview["source"]]
    if required:
        assert native_gate["evaluation_reason"] == reason and native_gate["result"] == "fail", native_gate
    mcp_result = None
    rest_result = None
    if required or action == "mcp":
        outcome = mcp.rpc("tools/call", {"name":"pulse_transition","arguments":{
            "board_id":board,"entity_ref":{"type":"task","id":identity},"action":"complete",
            "expected_revision":proxy["transition_revision"],"request_id":f"validation-switch-{label}-{subject}",
        }})
        payload = outcome["structuredContent"]
        if required:
            assert outcome.get("isError") and payload["error"]["details"]["reason"] == blocker, payload
            mcp_result = blocker
        else:
            assert not outcome.get("isError") and payload["state"] == "done", payload
            mcp_result = "done"
    if required or action == "rest":
        outcome = api("POST", f"{path}/move", DONE, expect=409 if required else 200)
        if required:
            assert outcome["detail"]["code"] == blocker
            assert [row["kind"] for row in outcome["detail"]["details"]["pending"]] == ["card_without_scenarios"]
            rest_result = blocker
        else:
            assert outcome["status"] == "done"
            rest_result = "done"
    after = api("GET", path)
    assert (before == after) if required else (after["status"] == "done")
    return {"card":identity,"validation_required":required,"status_after":after["status"],
            "validation_metrics":progress["validation"],"rest_blocked_reason":reason,"rest_mcp_progress_gate_match":True,
            "gate_result":progress_gate["result"],"missing_scenarios_pending":missing,
            "rest_move":rest_result,"mcp_move":mcp_result,"rejection_preserved_card":before==after if required else None}

with start_server(python, lab, 2) as (api, url):
    control_settings = assert_settings(api, "control", True)
    assert_settings(api, "edited", True)
    for group in fixture.values():
        for card in group["cards"].values():
            for resource in ("architecture", "mockup"):
                api("POST", f"/resource-gate/card/{card}/not-applicable?board_id={group['board']}", {
                    "resource_type":resource, "justification":"This note fixture changes no design or architecture artifact."})
            assert api("POST", f"/cards/{card}/move", {"status":"in_progress"})["status"] == "in_progress"
    with mcp_session(url, credential, bearer=True) as mcp:
        initial = check_decision(api,mcp,"edited","mcp",True,"initial")
    (lab/"initial.json").write_text(json.dumps(initial),encoding="utf-8")
    disabled = patch_switch(api,False)
    print("initial strict: REST and MCP both blocked; saved off",flush=True)

with start_server(python, lab, 3) as (api, url):
    assert assert_settings(api,"control",True) == control_settings
    assert assert_settings(api,"edited",False) == disabled
    with mcp_session(url, credential, bearer=True) as mcp:
        relaxed = {}
        for name in ("mcp","rest"):
            relaxed[name] = check_decision(api,mcp,"edited",name,False,"disabled",action=name)
            (lab/f"relaxed-{name}.json").write_text(json.dumps(relaxed[name]),encoding="utf-8")
        control = check_decision(api,mcp,"control","control",True,"control")
    restored = patch_switch(api,True)
    print("after restart: both completion transports passed on edited board; control blocked",flush=True)

with start_server(python, lab, 4) as (api, url):
    assert assert_settings(api,"control",True) == control_settings
    assert assert_settings(api,"edited",True) == restored
    persisted = {name:api("GET", f"/cards/{fixture['edited']['cards'][name]}")["status"] for name in ("rest","mcp")}
    assert set(persisted.values()) == {"done"}
    with mcp_session(url, credential, bearer=True) as mcp:
        last = check_decision(api,mcp,"edited","restore",True,"restored")
    print("after second restart: original gate restored; both completed cards stayed done",flush=True)

(lab/"task-validation-switch.json").write_text(json.dumps({
    "wheel":wheel,"fixture":fixture,"original_stores_used":False,"server_starts":4,
    "initial":initial,"relaxed":relaxed,"control":control,"restored":last,"persisted_completions":persisted,
},indent=2)+"\n",encoding="utf-8")
