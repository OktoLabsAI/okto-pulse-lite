"""Verify installed Spec completion under persisted Board delivery policies."""

from argparse import ArgumentParser
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_test_card_coverage_policy import configure
from verify_lite_wheel import verify_installed_wheel


ROOT = Path(__file__).resolve().parents[1]
OPTIONS = {
    "require_full_context_for_critical_actions": False,
    "skip_cognitive_consolidation": True,
    "missing_link_gate": "advisory",
    "skip_test_coverage_global": True,
    "auto_derive_spec_resources_enabled": False,
    "require_spec_resource_task_coverage": False,
}


def read(api, mcp, board, spec, *, blocking):
    path = f"/specs/{spec}"
    before = api("GET", path)
    assert before["status"] == "in_progress" and not before["skip_delivery_evidence"]
    progress = api("GET", f"/boards/{board}{path}/scope-progress")
    guide = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "spec", "target_id": spec})
    gate, = (gate for gate in guide["gates"] if gate["id"] == "spec.done.scope_progress")
    assert gate == progress["completion_gate"]
    assert gate["configuration"] == dict.fromkeys(("implementation_results_required", "criterion_links_required",
                                                    "scenario_results_required"), blocking)
    assert (gate["enabled"], gate["result"]) == (blocking, "fail" if blocking else "skipped")
    metrics = {key: progress[key] for key in ("implementation", "validation")}
    assert all(value == {"completed": 0, "total": 1, "percent": 0} for value in metrics.values()), metrics
    assert all(guide["metrics"][key] == value for key, value in metrics.items())
    allowed = api("GET", f"/boards/{board}/allowed-transitions?entity_type=spec&entity_id={spec}")
    edge, = (item for item in allowed["allowed_transitions"] if item["to_status"] == "done")
    if blocking:
        assert edge["blocked_reason"].startswith("scope_progress_incomplete:"), edge
    else:
        assert edge["blocked_reason"] is None, edge
    assert api("GET", path) == before
    return {"gate": gate, "edge": edge, "metrics": metrics, "revision": guide["transition_revision"],
            "policy_revision": guide["policy_revision"],
            "state": {key: before[key] for key in ("status", "version", "edition")}}


def complete(api, mcp, board, spec, observed, transport, *, allowed):
    path = f"/specs/{spec}"
    before = api("GET", path)
    if transport == "rest":
        response = api("POST", path + "/move", {"status": "done"}, expect=200 if allowed else 409)
        if allowed:
            assert response["status"] == "done"
            result = {"status": 200, "state": response["status"]}
        else:
            detail = response["detail"]
            assert detail["code"] == "scope_progress_incomplete"
            pending = sorted({item["kind"] for item in detail["details"]["pending"]})
            assert {"criterion_unassigned", "scenario_not_run"} <= set(pending), detail
            result = {"status": 409, "code": detail["code"], "pending": pending}
    else:
        response = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
            "board_id": board, "entity_ref": {"type": "spec", "id": spec}, "action": "complete",
            "request_id": f"delivery-policy-{spec}-{'allowed' if allowed else 'blocked'}",
            "expected_revision": observed["revision"],
        }})
        payload = response["structuredContent"]
        if allowed:
            assert not response.get("isError") and payload["state"] == "done", payload
            result = {"state": payload["state"]}
        else:
            error = payload["error"]
            assert response["isError"] and error["code"] == "POLICY_BLOCKED", payload
            assert error["details"]["reason"] == "scope_progress_incomplete", payload
            result = {"code": error["code"], "reason": error["details"]["reason"]}
    after = api("GET", path)
    if allowed:
        assert after["status"] == "done" and after["version"] > before["version"]
        assert after["edition"] == before["edition"]
        assert all(after[key] == before[key] for key in ("acceptance_criteria", "test_scenarios"))
    else:
        assert after == before
    return result


def exercise(python, work):
    specs, boards, settings = {}, {}, {}
    with serve(python, work, 1) as (api, _):
        agent = api("POST", "/agents", {"name": "Spec delivery verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for label, policy in (("strict", "blocking"), ("advisory", "advisory")):
            board = api("POST", "/boards", {"name": f"Delivery policy {label}"}, expect=201)["id"]
            boards[label] = board
            settings[label] = configure(api, board, {**OPTIONS, "delivery_evidence_gate": policy})
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            spec = api("POST", f"/boards/{board}/specs", {
                "title": "Retrieve a stored result", "delivery_context": "greenfield",
                "acceptance_criteria": [{"id": "criterion", "text": "The saved result is visible."}],
                "test_scenarios": [{"id": "scenario", "title": "Verify retrieval", "status": "ready",
                                    "linked_criteria": ["criterion"]}],
            }, expect=201)
            assert spec["status"] == "draft"
            specs[label] = spec["id"]

    database = (work / "lite-home/data/pulse.db").resolve(strict=True)
    assert database.is_relative_to(work)
    with closing(sqlite3.connect(database)) as connection, connection:
        for label, spec in specs.items():
            # Stage only the unrelated planning prerequisite on the disposable store.
            updated = connection.execute(
                "UPDATE specs SET status='in_progress' WHERE id=? AND board_id=? AND status='draft'",
                (spec, boards[label]),
            )
            assert updated.rowcount == 1

    def compare(api, mcp):
        for label, board in boards.items():
            assert api("GET", f"/boards/{board}")["settings"] == settings[label]
        return {label: read(api, mcp, board, specs[label], blocking=label == "strict")
                for label, board in boards.items()}

    with serve(python, work, 2) as (api, url), mcp_session(url, credential) as mcp:
        before = compare(api, mcp)
    with serve(python, work, 3) as (api, url), mcp_session(url, credential) as mcp:
        after = compare(api, mcp)
        assert before == after and after["strict"]["metrics"] == after["advisory"]["metrics"]
        refusals = {transport: complete(api, mcp, boards["strict"], specs["strict"], after["strict"],
                                        transport, allowed=False) for transport in ("rest", "mcp")}
        advisory = complete(api, mcp, boards["advisory"], specs["advisory"], after["advisory"], "mcp", allowed=True)
        settings["strict"] = configure(api, boards["strict"], {"delivery_evidence_gate": "advisory"})
        updated = read(api, mcp, boards["strict"], specs["strict"], blocking=False)
        assert updated["metrics"] == after["strict"]["metrics"] and updated["state"] == after["strict"]["state"]
        assert updated["policy_revision"] != after["strict"]["policy_revision"]

    with serve(python, work, 4) as (api, url), mcp_session(url, credential) as mcp:
        assert api("GET", f"/boards/{boards['strict']}")["settings"] == settings["strict"]
        assert api("GET", f"/boards/{boards['advisory']}")["settings"] == settings["advisory"]
        assert api("GET", f"/specs/{specs['advisory']}")["status"] == "done"
        reloaded = read(api, mcp, boards["strict"], specs["strict"], blocking=False)
        assert reloaded == updated
        edited = complete(api, mcp, boards["strict"], specs["strict"], reloaded, "rest", allowed=True)
    return {"before_restart": before, "after_restart": after, "refusals": refusals, "advisory_completion": advisory,
            "after_policy_edit": updated, "after_edit_restart": reloaded, "edited_completion": edited}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("python", "wheel", "workdir", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
        os.environ.pop(key, None)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    package = verify_installed_wheel(args.wheel.resolve(strict=True), ROOT, args.python.resolve(strict=True))
    work = args.workdir.resolve()
    work.mkdir()
    result = exercise(args.python.resolve(), work)
    args.output.write_text(json.dumps({"installed_wheel": package, "original_stores_used": False,
                                      "observations": result}, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Verified Spec delivery policy previews and mutations across REST, MCP and restart.")


if __name__ == "__main__":
    main()
