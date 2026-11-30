import json
from pathlib import Path
import sys
from urllib.parse import urlencode

root, lab = (Path(value).resolve() for value in sys.argv[1:3])
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve

record = json.loads((lab / "observations.json").read_bytes())
directory = lab / "run-1"
spec = record["spec_id"]
evidence = record["evidence_id"]
path = f"/specs/{spec}"
reason = "code_evidence_disposition_required"

with serve(Path(sys.executable), directory, 5) as (api, url):
    before = api("GET", path)
    assert before["status"] == "draft" and before["skip_code_evidence_coverage"] is False, before["status"]
    board = before["board_id"]
    board_path = f"/boards/{board}"
    assert api("GET", board_path)["settings"]["skip_code_evidence_coverage_global"] is False
    agent = api("POST", "/agents", {"name": "Code Evidence transition verifier"}, expect=201)
    api("POST", f"/agents/{agent['agent']['id']}{board_path}", expect=201)
    credential = agent["reveal_once_secret"]
    query = urlencode({"entity_type": "spec", "entity_id": spec})
    with mcp_session(url, credential, bearer=True) as mcp:
        target = {"board_id": board, "target_type": "spec", "target_id": spec}
        def edge():
            rest = api("GET", f"{board_path}/allowed-transitions?{query}")
            public = call_tool(mcp, "pulse_read", {**target, "profile": "allowed_transitions"})["result"]
            rest_review, = [row for row in rest["allowed_transitions"] if row["to_status"] == "review"]
            mcp_review, = [row for row in public["allowed_transitions"] if row["to_status"] == "review"]
            assert rest_review == mcp_review, (rest_review, mcp_review)
            return rest_review

        strict_edge = edge()
        assert strict_edge["blocked_reason"].startswith(reason + ":"), strict_edge
        reject = api("POST", path + "/move", {"status": "review"}, expect=409)["detail"]
        assert reject["code"] == reason and reject["details"]["evidence_pending_ids"] == [evidence], reject
        assert api("GET", path) == before
        saved = api("PATCH", path, {"skip_code_evidence_coverage": True})
        assert saved["skip_code_evidence_coverage"] is True
        relaxed_edge = edge()
        assert relaxed_edge["blocked_reason"] is None, relaxed_edge
        advanced = api("POST", path + "/move", {"status": "review"})
        assert advanced["status"] == api("GET", path)["status"] == "review"
        version = advanced["version"]
        projected = api("GET", f"{board_path}/code-traceability-projection"
                        f"?subject_type=spec&subject_id={spec}&subject_version={version}")
        assert projected["inherited_evidence_ids"] == projected["coverage"]["pending_ids"] == [evidence]
        result = {"spec_id": spec, "strict_edge": strict_edge, "strict_http": 409, "refusal": reject,
                  "quiescent_after_refusal": True, "exception_edge": relaxed_edge, "exception_http": 200,
                  "stored_status": "review", "coverage_after_review": projected["coverage"]}
(lab / "transition.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print("REST and MCP agree on the Draft to Review gate; strict HTTP 409 and exception HTTP 200", flush=True)

