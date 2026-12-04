"""Replay the saved Board full-context policy across restart on an installed wheel."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5") / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve

SETTING = "require_full_context_for_critical_actions"
NAME = "critical_context_guard_decision"
UNAVAILABLE = "fixture context reader unavailable"
ORIGIN_FIXTURE = r"""
from pathlib import Path
from pulse_lite.adapters.sqlalchemy_critical_context import CommunitySqlAlchemyCriticalContextReader
from pulse_lite.cli import main

original = CommunitySqlAlchemyCriticalContextReader.resolve_full_context
fault = Path.cwd() / "context-unavailable"

async def resolve(self, context, **scope):
    if scope["entity_type"] == "spec" and fault.exists():
        raise RuntimeError("fixture context reader unavailable")
    return await original(self, context, **scope)

CommunitySqlAlchemyCriticalContextReader.resolve_full_context = resolve
main()
"""


def replay(python, directory):
    directory.mkdir()
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
        os.environ.pop(key, None)
    entry = ("-c", ORIGIN_FIXTURE)
    fault = directory / "context-unavailable"
    observed = {}

    def setting(api, board):
        return api("GET", f"/boards/{board}")["settings"][SETTING]

    def save(api, board, enabled):
        before = api("GET", f"/boards/{board}")["settings"]
        saved = api("PATCH", f"/boards/{board}", {"settings": {SETTING: enabled}})["settings"]
        assert saved == {**before, SETTING: enabled}

    def mcp_request(mcp, board, spec, request_id):
        state = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "spec", "target_id": spec})
        assert state.get("transition_revision") is not None, state
        return {
            "board_id": board, "entity_ref": {"type": "spec", "id": spec},
            "action": "evaluate", "request_id": request_id, "expected_revision": state["transition_revision"],
        }

    def mcp_deny(api, mcp, request, spec):
        before = api("GET", f"/specs/{spec}")
        result = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": request})
        assert result.get("isError"), result
        error = result["structuredContent"]["error"]
        assert (error["code"], error["details"]["reason"]) == ("POLICY_BLOCKED", "full_context_unavailable"), error
        assert UNAVAILABLE not in json.dumps(error)
        assert api("GET", f"/specs/{spec}") == before
        decision = error["details"]["decision"]
        assert decision["entity_id"] == spec and decision["outcome"] == "deny"
        assert "context_fingerprint" not in decision
        return {"code": error["code"], "reason": error["details"]["reason"], "decision": decision,
                "unchanged_status": before["status"], "unchanged_version": before["version"]}

    def mcp_allow(api, mcp, request, spec):
        result = call_tool(mcp, "pulse_transition", request)
        assert result["state"] == "review", result
        assert call_tool(mcp, "pulse_transition", request) == result
        assert api("GET", f"/specs/{spec}")["status"] == "review"
        return {"state": result["state"], "exact_replay": True}

    def audit(api, board):
        return api("GET", f"/boards/{board}/activity?action={NAME}&include_details=true",
                   headers={"Authorization": f"Bearer {credential}"})

    with serve(python, directory, 1, entry_point=entry) as (api, url):
        fixtures = {}
        credential_create = api("POST", "/agents", {"name": "Critical context verification"}, expect=201)
        credential = credential_create["reveal_once_secret"]
        agent = credential_create["agent"]["id"]
        for label in ("edited", "control"):
            board = api("POST", "/boards", {"name": f"Critical context {label}"}, expect=201)["id"]
            assert setting(api, board) is True
            api("POST", f"/agents/{agent}/boards/{board}", expect=201)
            specs = {}
            for kind in ("retry", "restored", "rest"):
                specs[kind] = api("POST", f"/boards/{board}/specs", {
                    "title": f"Policy fixture {kind}",
                    "delivery_context": "greenfield",
                }, expect=201)["id"]
            fixtures[label] = (board, specs)
        edited, e = fixtures["edited"]
        control, c = fixtures["control"]
        fault.touch()
        with mcp_session(url, credential) as mcp:
            edited_retry = mcp_request(mcp, edited, e["retry"], "edited-retry")
            control_retry = mcp_request(mcp, control, c["retry"], "control-retry")
            observed["initial"] = {
                "edited": mcp_deny(api, mcp, edited_retry, e["retry"]),
                "control": mcp_deny(api, mcp, control_retry, c["retry"]),
            }
            assert [row["details"] for row in audit(api, edited)] == [observed["initial"]["edited"]["decision"]]
            save(api, edited, False)
            assert setting(api, control) is True
            rest_before = api("GET", f"/specs/{e['rest']}")
            assert rest_before["status"] == "draft"
            rest_allowed = api("POST", f"/specs/{e['rest']}/move", {"status": "review"})
            assert rest_allowed["status"] == "review"
            observed["edited_before_restart"] = {
                "settings": {"edited": setting(api, edited), "control": setting(api, control)},
                "rest_status": rest_allowed["status"],
                "edited_audit": audit(api, edited),
            }
    with serve(python, directory, 2, entry_point=entry) as (api, url):
        settings = {"edited": setting(api, edited), "control": setting(api, control)}
        assert settings == {"edited": False, "control": True}
        with mcp_session(url, credential) as mcp:
            observed["after_restart"] = {
                "settings": settings,
                "edited_retry": mcp_allow(api, mcp, edited_retry, e["retry"]),
                "control_retry": mcp_deny(api, mcp, control_retry, c["retry"]),
            }
            save(api, edited, True)
            restored = mcp_request(mcp, edited, e["restored"], "restored-retry")
            observed["restored"] = mcp_deny(api, mcp, restored, e["restored"])
            fault.unlink()
            observed["recovered"] = mcp_allow(api, mcp, restored, e["restored"])
            observed["audit_after_restart"] = {"edited": audit(api, edited), "control": audit(api, control)}
            assert setting(api, edited) is setting(api, control) is True
    return observed


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("python", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = replay(args.python.resolve(), args.directory.resolve())
    (args.directory / "raw.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Verified full-context policy across restart and same-request recovery.")

