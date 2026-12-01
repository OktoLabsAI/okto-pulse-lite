"""Installed Draft-to-Review Code Evidence policy comparisons."""
import asyncio
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path.cwd()
LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent / "refinement-receipt-controls"))
from replay import POLICY, attach, call_tool, mcp_session, seed, serve, verify_installed_wheel

REASON = "code_evidence_disposition_required"
FLAG = "skip_code_evidence_coverage_global"
TRIALS = {"blocking": ("blocking", False), "advisory": ("advisory", False), "bypass": ("blocking", True)}


def update(api, case, mode, bypass):
    board = f"/boards/{case['board']}"
    original = case["original"]
    policy = {**original["code_traceability"], "mode": mode}
    changes = {FLAG: True} if bypass else {"code_traceability": policy}
    edited = api("PATCH", board, {"settings": changes})["settings"]
    assert edited == {**original, FLAG: bypass, "code_traceability": policy}, (mode, bypass, edited)
    assert edited[FLAG] is bypass
    return edited


def observe(api, mcp, case, mode, bypass):
    board, spec, pending = case["board"], case["spec"], case["evidence_id"]
    before = api("GET", f"/specs/{spec}")
    assert before["skip_code_evidence_coverage"] is False
    settings = api("GET", f"/boards/{board}")["settings"]
    assert settings["code_traceability"]["mode"] == mode and settings[FLAG] is bypass
    target = {"board_id": board, "target_type": "spec", "target_id": spec}
    rest = api("GET", f"/boards/{board}/allowed-transitions?entity_type=spec&entity_id={spec}")
    public = call_tool(mcp, "pulse_read", {**target, "profile": "allowed_transitions"})["result"]
    edge, = [row for row in rest["allowed_transitions"] if row["to_status"] == "review"]
    public_edge, = [row for row in public["allowed_transitions"] if row["to_status"] == "review"]
    strict = mode == "blocking" and not bypass
    expected_public = dict(edge)
    if strict:
        expected_public["blocked_reason"] += (
            " Open the Spec's Code Evidence Matrix to link each pending item to a Spec entity"
            " or record a final disposition, then retry the transition."
        )
    assert public_edge == expected_public, (edge, public_edge)
    assert bool(edge["blocked_reason"]) is strict, (mode, bypass, edge)
    if strict:
        assert edge["blocked_reason"].startswith(REASON + ":")
    projection = api("GET", f"/boards/{board}/code-traceability-projection"
                     f"?subject_type=spec&subject_id={spec}&subject_version={before['version']}")
    coverage, gate = projection["coverage"], projection["gate_readiness"]
    assert projection["inherited_evidence_ids"] == coverage["pending_ids"] == [pending]
    assert (coverage["total"], coverage["pending"], coverage["coverage_pct"], coverage["skipped"]) == (1, 1, 0, bypass)
    assert (gate["mode"], gate["allowed"], gate["passed"], gate["evidence_coverage_skipped"]) == (
        mode, not strict, bypass, bypass
    ), gate
    assert gate["phases"] == ["spec_evidence_disposition"]
    if bypass:
        assert gate["blockers"] == []
    else:
        blocker, = gate["blockers"]
        assert blocker["code"] == REASON and blocker["blocking"] is strict
        assert blocker["details"]["evidence_pending_ids"] == [pending]
    guide = call_tool(mcp, "pulse_next", {**target, "validation_cycle": {"include_planning": True}})
    cycle = api("GET", f"/specs/{spec}/validation-cycle?include_planning=true")
    planning, public_planning = (next(row for row in value["planning_readiness"]["components"]
                                     if row["key"] == "code_evidence") for value in (cycle, guide["validation_cycle"]))
    assert planning == public_planning, (planning, public_planning)
    snapshot = {field: before[field] for field in ("status", "version", "edition", "source_refinement_snapshot_id")}
    assert api("GET", f"/specs/{spec}") == before
    return {"snapshot": snapshot, "settings": settings, "preview": edge, "public_preview": public_edge, "coverage": coverage, "gate": gate,
            "planning": planning, "transition_revision": guide["transition_revision"]}


def move_public(mcp, case, before):
    return mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
        "board_id": case["board"], "entity_ref": {"type": "spec", "id": case["spec"]},
        "action": "evaluate", "request_id": str(uuid4()), "expected_revision": before["transition_revision"],
    }})


def run(label):
    folder = LAB / label
    folder.mkdir(exist_ok=False)
    wheel = json.loads((ROOT / "inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())["wheel"]
    python = Path(sys.executable)
    installed = verify_installed_wheel(ROOT / "dist" / Path(wheel["path"]).name, ROOT, python)
    assert installed["wheel_sha256"] == wheel["sha256"]
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "PYTHONPATH"):
        os.environ.pop(key, None)
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    cases = {}
    with serve(python, folder, 1) as (api, _):
        control, = api("GET", "/boards")
        agent = api("POST", "/agents", {"name": "Spec disposition verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for name in TRIALS:
            board = api("POST", "/boards", {"name": f"Spec disposition {name}"}, expect=201)["id"]
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            settings = api("PATCH", f"/boards/{board}", {"settings": {
                "code_traceability": POLICY, "require_spec_validation": False,
            }})["settings"]
            assert POLICY.items() <= settings["code_traceability"].items() and settings[FLAG] is False
            cases[name] = {"board": board, "subject": f"spec-disposition-source-{name}", "original": settings}
    home = folder / "lite-home"
    asyncio.run(seed(home / "data/pulse.db", home, cases))
    with serve(python, folder, 2) as (api, url), mcp_session(url, credential, bearer=True) as mcp:
        for name, case in cases.items():
            receipt, evidence, _ = attach(api, name, case, credential)
            assert api("POST", f"/refinements/{case['subject']}/move", {"status": "done"})["status"] == "done"
            case.update(evidence_id=evidence["id"], receipt_id=receipt["id"])
            case["spec"] = api("POST", f"/boards/{case['board']}/specs", {
                "title": "Extend the existing module", "refinement_id": case["subject"],
            }, expect=201)["id"]
            case["before"] = observe(api, mcp, case, "blocking", False)
            assert case["before"]["snapshot"]["status"] == "draft"
            case["saved"] = update(api, case, *TRIALS[name]) if name != "blocking" else case["original"]
        print("Three Specs inherited pending evidence and started with identical strict decisions.", flush=True)
    with serve(python, folder, 3) as (api, url), mcp_session(url, credential, bearer=True) as mcp:
        assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
        for name, case in cases.items():
            reopened = observe(api, mcp, case, *TRIALS[name])
            assert reopened["settings"] == case["saved"] and reopened["snapshot"] == case["before"]["snapshot"]
            case["reopened"] = reopened
            path = f"/specs/{case['spec']}"
            if name == "blocking":
                prior = api("GET", path)
                denial = api("POST", path + "/move", {"status": "review"}, expect=409)["detail"]
                assert denial["code"] == REASON and denial["details"]["evidence_pending_ids"] == [case["evidence_id"]]
                public = move_public(mcp, case, reopened)
                assert public["isError"] and public["structuredContent"]["error"]["details"]["reason"] == REASON, public
                assert api("GET", path) == prior
                case["decision"] = {"rest_status": 409, "rest_error": denial, "mcp_error": public["structuredContent"]["error"]}
            elif name == "advisory":
                public = move_public(mcp, case, reopened)
                assert not public.get("isError") and public["structuredContent"]["state"] == "review", public
                case["decision"] = {"mcp": public["structuredContent"]}
            else:
                moved = api("POST", path + "/move", {"status": "review"})
                assert moved["status"] == "review"
                case["decision"] = {"rest_status": 200, "state": moved["status"]}
            status = api("GET", path)["status"]
            assert status == ("draft" if name == "blocking" else "review")
            case["after"] = observe(api, mcp, case, *TRIALS[name]) if status == "draft" else {
                "status": status,
                "coverage": api("GET", f"/boards/{case['board']}/code-traceability-projection"
                                f"?subject_type=spec&subject_id={case['spec']}&subject_version={api('GET', path)['version']}")["coverage"],
            }
            assert case["after"]["coverage"]["pending_ids"] == [case["evidence_id"]]
            print(f"{name}: {status}, same evidence pending after restart.", flush=True)
    (folder / "observed.json").write_text(json.dumps({
        "wheel": wheel, "original_stores_used": False, "server_starts": 3, "control_board_unchanged": True, "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run(sys.argv[1])
