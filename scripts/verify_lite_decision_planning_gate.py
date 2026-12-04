"""Exercise the native Decision planning gate on an installed Lite server."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


def save_decision(mcp, board_id, spec, request_id, patch, *, decision_id=None):
    arguments = {
        "board_id": board_id,
        "scope_ref": {"type": "spec", "id": spec["id"]},
        "expected_revision": spec["version"],
        "request_id": request_id,
        "patch": patch,
    }
    if decision_id is not None:
        arguments["decision_id"] = decision_id
    return call_tool(mcp, "pulse_decision_save", arguments)


def observe(api, mcp, board_id, spec_id):
    path = f"/specs/{spec_id}"
    before = api("GET", path)
    rest = api("GET", path + "/validation-cycle?include_planning=true")
    guided = call_tool(mcp, "pulse_next", {
        "board_id": board_id, "target_type": "spec", "target_id": spec_id,
        "validation_cycle": {"include_planning": True},
    })["validation_cycle"]
    rest_gate, guided_gate = (
        next(gate for gate in cycle["planning_readiness"]["components"]
             if gate["key"] == "decision_verification")
        for cycle in (rest, guided)
    )
    assert guided_gate == rest_gate, (rest_gate, guided_gate)
    after = api("GET", path)
    fields = ("version", "edition", "status", "decisions")
    assert all(before[field] == after[field] for field in fields)
    return rest_gate


def exercise(python, directory):
    directory.mkdir(parents=True, exist_ok=False)
    boards = {}
    observations = {}
    with serve(python, directory, 1) as (api, mcp_url):
        agent = api("POST", "/agents", {"name": "Decision planning verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for label in ("edited", "control"):
            board = api("POST", "/boards", {"name": f"Decision planning {label}"}, expect=201)
            path = f"/boards/{board['id']}"
            api("PATCH", path, {"settings": {"require_spec_validation": False}})
            api("POST", f"/agents/{agent['agent']['id']}{path}", expect=201)
            spec = api("POST", path + "/specs", {
                "title": "Persist the note", "delivery_context": "greenfield",
            }, expect=201)
            boards[label] = (board["id"], spec["id"])

        with mcp_session(mcp_url, credential) as mcp:
            observations["without_decisions"] = {
                label: observe(api, mcp, *ids) for label, ids in boards.items()
            }
            assert all(gate["native_result"] == "not_applicable"
                       for gate in observations["without_decisions"].values())
            decision_ids = {}
            for label, (board_id, spec_id) in boards.items():
                saved = save_decision(mcp, board_id, api("GET", f"/specs/{spec_id}"), f"create-{label}", {
                    "title": "Store one durable note", "rationale": "Readers must see the same note after restart.",
                })
                decision_ids[label] = saved["decision"]["id"]
            initial = {label: observe(api, mcp, *ids) for label, ids in boards.items()}
            observations["missing_plan"] = initial
            for label, gate in initial.items():
                assert gate["state"] == "blocked" and gate["mode"] == "blocking", gate
                assert gate["native_result"] == "failed" and gate["applicable"], gate
                assert gate["reason_codes"] == ["decision_verification_required"], gate
                assert f"{decision_ids[label]}: decision_verification_required" in gate["message"], gate

            edited_board, edited_spec = boards["edited"]
            saved = api("PATCH", f"/boards/{edited_board}", {"settings": {"skip_decisions_coverage_global": True}})
            assert saved["settings"]["skip_decisions_coverage_global"] is True
            observations["after_legacy_skip"] = {label: observe(api, mcp, *ids) for label, ids in boards.items()}
            assert observations["after_legacy_skip"] == initial

            verification = {"inspection": {
                "condition": "The stored note is still present after restart.",
                "scope_refs": [{"kind": "spec", "id": edited_spec}],
            }}
            repaired = save_decision(mcp, edited_board, api("GET", f"/specs/{edited_spec}"), "repair-plan",
                                     {"verification": verification}, decision_id=decision_ids["edited"])
            assert repaired["decision"]["id"] == decision_ids["edited"]
            assert repaired["decision"]["verification"]["inspection"] == verification["inspection"]
            observations["after_plan"] = {label: observe(api, mcp, *ids) for label, ids in boards.items()}
            passed = observations["after_plan"]["edited"]
            assert passed["state"] == "ready" and passed["native_result"] == "passed" and passed["applicable"], passed
            assert observations["after_plan"]["control"] == initial["control"]

    with serve(python, directory, 2) as (api, mcp_url):
        for label, (board_id, _) in boards.items():
            settings = api("GET", f"/boards/{board_id}")["settings"]
            assert settings["skip_decisions_coverage_global"] is (label == "edited")
            assert settings["require_spec_validation"] is False
        with mcp_session(mcp_url, credential) as mcp:
            observations["after_restart"] = {label: observe(api, mcp, *ids) for label, ids in boards.items()}
            assert observations["after_restart"] == observations["after_plan"]
    return observations


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    python = Path(sys.executable)
    provenance = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    observations = exercise(python, args.workdir.resolve())
    report = {"installed_wheel": provenance, "observations": observations}
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Decision planning gate matched on REST and MCP before and after restart")


if __name__ == "__main__":
    main()
