import json
from pathlib import Path
import sys

root, lab, fixture, wheel = (Path(value).resolve() for value in sys.argv[1:5])
edition = sys.argv[5]
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel

origin = json.loads((fixture / "observations.json").read_bytes())
evidence = origin["evidence_id"]
spec_id = origin["spec_id"]
path = f"/specs/{spec_id}"
reason = "code_evidence_disposition_required"
old_tool = "okto_pulse_link_code_evidence"
wheel_info = verify_installed_wheel(wheel, root, Path(sys.executable))

with serve(Path(sys.executable), lab / edition, 1) as (api, url):
    before = api("GET", path)
    assert before["status"] == "review"
    board = before["board_id"]
    board_path = f"/boards/{board}"
    spec_board_path = board_path + path
    assert api("POST", path + "/move", {"status": "draft"})["status"] == "draft"
    changed = api("PATCH", path, {
        "skip_code_evidence_coverage": False,
        "functional_requirements": [{"id": "fr_read", "text": "Read the existing durable note."}],
    })
    version = changed["version"]
    assert not changed["skip_code_evidence_coverage"]
    agent = api("POST", "/agents", {"name": "Code Evidence guidance verifier"}, expect=201)
    api("POST", f"/agents/{agent['agent']['id']}{board_path}", expect=201)
    credential = agent["reveal_once_secret"]
    assert api("GET", board_path)["settings"]["skip_code_evidence_coverage_global"] is False

    def coverage(current_version):
        projected = api("GET", board_path + "/code-traceability-projection"
                        f"?subject_type=spec&subject_id={spec_id}&subject_version={current_version}")
        assert projected["inherited_evidence_ids"] == [evidence]
        return projected["coverage"]

    strict = coverage(version)
    assert strict["pending_ids"] == [evidence]
    ref = {"board_id": board, "target_type": "spec", "target_id": spec_id}
    shape = {}
    with mcp_session(url, credential, bearer=True) as mcp:
        tools = mcp.rpc("tools/list", {})
        tool_names = sorted(tool["name"] for tool in tools["tools"])
        assert len(tool_names) == 19 and old_tool not in tool_names
        guide = call_tool(mcp, "pulse_next", ref)
        gate = next(item for item in guide["gates"] if item["id"] == "spec.review.none")
        assert gate["result"] == "fail" and gate["evaluation_reason"].startswith(reason + ":")
        assert "transition:review" not in guide["next_actions"]
        reject = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
            "board_id": board, "entity_ref": {"type": "spec", "id": spec_id}, "action": "evaluate",
            "request_id": "strict-review", "expected_revision": guide["transition_revision"],
        }})
        assert reject["isError"]
        mcp_error = reject["structuredContent"]["error"]
        assert mcp_error["code"] == "POLICY_BLOCKED" and mcp_error["details"]["reason"] == reason, mcp_error
        rest = api("POST", path + "/move", {"status": "review"}, expect=409)["detail"]
        assert rest["code"] == reason
        assert rest["details"]["evidence_pending_ids"] == [evidence]
        assert rest["details"]["source_refinement_snapshot_id"] == before["source_refinement_snapshot_id"]
        assert api("GET", path)["status"] == "draft" and api("GET", path)["version"] == version
        shape.update(initial_coverage=strict, rest_error=rest, mcp_error=mcp_error,
                     guide_reason=gate["evaluation_reason"], tool_names=tool_names)
        if edition == "before":
            assert rest["remediation"][0]["tool"] == old_tool
            assert rest["details"]["blockers"][0]["remediation"][0]["tool"] == old_tool
            assert "remediation" not in mcp_error["details"] and "Code Evidence Matrix" not in gate["evaluation_reason"]
        else:
            action, = rest["remediation"]
            assert rest["details"]["blockers"][0]["remediation"] == [action]
            assert action == mcp_error["details"]["remediation"]
            assert action["tool"] is None and action["ui"] == "Code Evidence Matrix"
            assert "Code Evidence Matrix" in gate["evaluation_reason"] and "Code Evidence Matrix" in mcp_error["message"]
            assert old_tool not in json.dumps((rest, mcp_error, gate))
            post, put = action["rest_actions"]
            assert (post["method"], put["method"]) == ("POST", "PUT")
            def published_path(operation):
                return operation["path"].format(board_id=board, spec_id=spec_id, evidence_id=evidence).removeprefix("/api/v1")

            link = api(post["method"], published_path(post), {
                "evidence_id": evidence, "entity_type": "functional_requirement", "entity_id": "fr_read",
                "relation_type": "supports", "rationale": "The evidence documents the existing note.",
                "expected_spec_version": version,
            })
            linked_version = api("GET", path)["version"]
            linked = coverage(linked_version)
            assert (linked["linked"], linked["pending"], linked["skipped"]) == (1, 0, False), linked
            link_id = link["link"]["id"]
            api("DELETE", f"{spec_board_path}/code-evidence-links/{link_id}?expected_spec_version={linked_version}")
            again = api("GET", path)
            assert coverage(again["version"]) == strict
            api(put["method"], published_path(put), {
                "disposition": "not_relevant", "justification": "The archived implementation details are out of scope.",
                "expected_spec_version": again["version"],
            })
            disposed = coverage(api("GET", path)["version"])
            assert (disposed["dispositioned"], disposed["pending"], disposed["skipped"]) == (1, 0, False), disposed
            unlocked = call_tool(mcp, "pulse_next", ref)
            assert "transition:review" in unlocked["next_actions"], unlocked["next_actions"]
            result = call_tool(mcp, "pulse_transition", {
                "board_id": board, "entity_ref": {"type": "spec", "id": spec_id}, "action": "evaluate",
                "request_id": "review-with-disposition", "expected_revision": unlocked["transition_revision"],
            })
            assert result["state"] == api("GET", path)["status"] == "review"
            shape.update(after_link=linked, after_disposition=disposed, accepted_state=result["state"])

(lab / (edition + ".json")).write_text(json.dumps({"installed_wheel": wheel_info, **shape}, indent=2) + "\n", encoding="utf-8")
print(f"{edition} installed archive verified and public Code Evidence transition replay passed")

