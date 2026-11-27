"""Verify the installed Spec-start dependency gate across REST, MCP and restart."""

from argparse import ArgumentParser
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


BLOCKED = "spec_dependencies_incomplete"
POLICY = {
    "require_spec_validation": False,
    "auto_derive_spec_resources_enabled": False,
    "require_spec_resource_task_coverage": False,
    "skip_cognitive_consolidation": True,
    "skip_test_coverage_global": True,
    "skip_rules_coverage_global": True,
    "skip_trs_coverage_global": True,
    "skip_contract_coverage_global": True,
    "skip_ir_coverage_global": True,
    "skip_or_coverage_global": True,
    "skip_task_requirement_link_gate_global": True,
    "skip_code_evidence_coverage_global": True,
}
REVIEW = {
    "breakdown_completeness": 90, "breakdown_justification": "The scope is defined.",
    "granularity": 90, "granularity_justification": "Retrieval can be checked independently.",
    "dependency_coherence": 90, "dependency_justification": "The directed prerequisite is explicit.",
    "test_coverage_quality": 90, "test_coverage_justification": "The expected result is observable.",
    "overall_score": 90, "overall_justification": "The decomposition is suitable for execution.",
    "recommendation": "approve",
}


@dataclass(frozen=True)
class Case:
    board_id: str
    spec_id: str
    prerequisite: str
    dependency: str

    @property
    def spec_path(self):
        return f"/specs/{self.spec_id}"

    @property
    def dependencies_path(self):
        return f"/boards/{self.board_id}{self.spec_path}/dependencies"

    def state(self, api):
        spec = api("GET", self.spec_path)
        return {field: spec[field] for field in ("status", "version", "edition")}


def author_spec(api, board, prerequisite, label):
    project = f"/boards/{board}"
    requirement_id = f"fr-{label}"
    criterion_id = f"ac-{label}"
    scenario_id = f"scenario-{label}"
    spec = api("POST", project + "/specs", {
        "title": "Retrieve the stored result", "delivery_context": "greenfield",
        "business_rules": [], "technical_requirements": [], "api_contracts": [],
        "integration_requirements": [], "observability_requirements": [],
        "acceptance_criteria": [{"id": criterion_id, "text": "The saved result is visible"}],
        "test_scenarios": [{
            "id": scenario_id, "title": "Verify retrieval", "status": "ready",
            "given": "A saved value", "when": "The operator opens it", "then": "The value appears",
            "verification_method": "automated_test", "scenario_type": "integration",
            "linked_criteria": [criterion_id],
        }],
    }, expect=201)
    spec_id = spec["id"]
    implementation = api("POST", project + "/cards", {
        "title": "Show a saved result", "details": "Open and display the same saved item.",
        "card_type": "normal", "spec_id": spec_id,
    }, expect=201)["card"]["id"]
    verification = api("POST", project + "/cards", {
        "title": "Verify the saved result", "card_type": "test", "spec_id": spec_id,
        "test_scenario_ids": [scenario_id],
    }, expect=201)["card"]["id"]
    for card_id in (implementation, verification):
        for resource in ("architecture", "mockup"):
            api("POST", f"/resource-gate/card/{card_id}/not-applicable?board_id={board}", {
                "source_channel": "ui", "resource_type": resource,
                "justification": "The fixture checks retrieval of an existing stored value.",
            })
    spec = api("PATCH", f"/specs/{spec_id}", {
        "functional_requirements": [{
            "id": requirement_id, "text": "Show the saved result", "linked_task_ids": [implementation],
            "verification": {"mode": "explicit", "required_profiles": ["functional"]},
            "implementation_plan": {"contributions": [{"card_id": implementation, "scope": "whole_requirement"}]},
        }],
        "acceptance_criteria": [{
            "id": criterion_id, "text": "The saved result is visible", "linked_task_ids": [implementation],
            "verification_profile": "functional",
            "requirement_links": [{"requirement_type": "functional_requirement", "requirement_id": requirement_id}],
        }],
    })
    added = api("POST", f"{project}/specs/{spec_id}/dependencies", {
        "prerequisite_spec_id": prerequisite, "expected_spec_version": spec["version"],
        "expected_spec_edition": spec["edition"], "idempotency_key": f"add-{spec_id}",
    }, expect=201)
    case = Case(board, spec_id, prerequisite, added["dependency"]["id"])
    assert api("POST", case.spec_path + "/move", {"status": "review"})["status"] == "review"
    review = api("POST", case.spec_path + "/evaluations", REVIEW, expect=201)
    assert review["success"] and review["status_after"] == "review"
    return case


def observe(api, mcp, case, *, blocked):
    before = case.state(api)
    assert before["status"] == "review"
    target = {"board_id": case.board_id, "target_type": "spec", "target_id": case.spec_id}
    native = api("GET", f"/boards/{case.board_id}/allowed-transitions?entity_type=spec&entity_id={case.spec_id}")
    public = call_tool(mcp, "pulse_read", {**target, "profile": "allowed_transitions"})["result"]
    edge, = [edge for edge in native["allowed_transitions"] if edge["to_status"] == "in_progress"]
    public_edge, = [edge for edge in public["allowed_transitions"] if edge["to_status"] == "in_progress"]
    assert public_edge == edge
    guide = call_tool(mcp, "pulse_next", target)
    gate, = [gate for gate in guide["gates"] if gate["id"] == f"spec.in_progress.{edge['gate']}"]
    readiness = api("GET", case.dependencies_path)["readiness"]
    assert readiness["ready"] is not blocked
    assert readiness["blocking_count"] == int(blocked)
    assert gate["result"] == ("fail" if blocked else "pass")
    if blocked:
        facts = edge["blocked_facts"]
        assert facts is not None and edge["blocked_reason"].startswith(BLOCKED + ":"), edge
        assert facts["blocking_count"] == facts["unfinished_blocking_count"] == 1
        dependency, = facts["blocking_dependencies"]
        assert (dependency["dependency_id"], dependency["target_spec_id"], dependency["target_status"]) == (
            case.dependency, case.prerequisite, "draft",
        )
        assert gate["evaluation_reason"] == edge["blocked_reason"]
        assert "transition:in_progress" not in guide["next_actions"]
    else:
        assert edge["blocked_reason"] is None and edge["blocked_facts"] is None
    assert case.state(api) == before
    return {
        "spec_state": before, "edge": edge, "guide_gate": gate, "readiness": readiness,
        "transition_revision": guide["transition_revision"],
    }


def start_mcp(mcp, case, revision, request_id):
    return mcp.rpc("tools/call", {
        "name": "pulse_transition", "arguments": {
            "board_id": case.board_id, "entity_ref": {"type": "spec", "id": case.spec_id},
            "action": "start", "request_id": request_id, "expected_revision": revision,
        },
    })


def assert_start_blocked(api, mcp, case, observation, request_id):
    refusal = api("POST", case.spec_path + "/move", {"status": "in_progress"}, expect=409)["detail"]
    assert refusal["code"] == BLOCKED and refusal["facts"] == observation["edge"]["blocked_facts"]
    public = start_mcp(mcp, case, observation["transition_revision"], request_id)
    assert public["isError"]
    error = public["structuredContent"]["error"]
    assert error["code"] == "POLICY_BLOCKED" and error["details"]["reason"] == BLOCKED
    assert case.state(api) == observation["spec_state"]


def remove(api, case):
    before = case.state(api)
    path = f"{case.dependencies_path}/{case.dependency}"
    body = {
        "reason": "Remove the operational prerequisite from the edited plan",
        "expected_spec_version": before["version"], "expected_spec_edition": before["edition"],
        "idempotency_key": f"remove-{case.spec_id}",
    }
    refused = api("DELETE", path, {**body, "expected_spec_version": before["version"] - 1}, expect=409)
    assert refused["detail"]["code"] == "spec_dependency_version_conflict"
    assert case.state(api) == before
    result = api("DELETE", path, body)
    assert result["dependency"]["active"] is False
    assert result["dependency"]["removal_reason"] == body["reason"]
    assert result["spec_version"] == before["version"] + 1
    return result["dependency"]


def exercise(python, instance):
    instance.mkdir(parents=True, exist_ok=False)
    cases = {}
    with serve(python, instance, 1) as (api, mcp_url):
        agent = api("POST", "/agents", {"name": "Spec dependency gate verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for label, subjects in (("Edited", ("rest", "mcp")), ("Control", ("control",))):
            board = api("POST", "/boards", {"name": f"Dependency gate {label}"}, expect=201)["id"]
            api("PATCH", f"/boards/{board}", {"settings": POLICY})
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            prerequisite = api("POST", f"/boards/{board}/specs", {
                "title": "Prepare prerequisite", "delivery_context": "greenfield",
            }, expect=201)["id"]
            for subject in subjects:
                cases[subject] = author_spec(api, board, prerequisite, subject)
        with mcp_session(mcp_url, credential) as mcp:
            before = {label: observe(api, mcp, case, blocked=True) for label, case in cases.items()}
            for label, case in cases.items():
                assert_start_blocked(api, mcp, case, before[label], f"blocked-before-{label}")
    print("REST and MCP refused all three incomplete dependencies.", flush=True)

    with serve(python, instance, 2) as (api, mcp_url):
        with mcp_session(mcp_url, credential) as mcp:
            restarted = {label: observe(api, mcp, case, blocked=True) for label, case in cases.items()}
            assert restarted == before
            removed = {label: remove(api, cases[label]) for label in ("rest", "mcp")}
            after_edits = {label: observe(api, mcp, case, blocked=label == "control") for label, case in cases.items()}
            assert after_edits["control"] == before["control"]
    print("Both dependency edits took effect while the control stayed blocked.", flush=True)

    with serve(python, instance, 3) as (api, mcp_url):
        with mcp_session(mcp_url, credential) as mcp:
            final = {label: observe(api, mcp, case, blocked=label == "control") for label, case in cases.items()}
            assert final == after_edits
            for label, dependency in removed.items():
                item, = api("GET", cases[label].dependencies_path + "?active_state=removed")["items"]
                assert item["id"] == dependency["id"] and item["removal_reason"] == dependency["removal_reason"]
            assert_start_blocked(api, mcp, cases["control"], final["control"], "blocked-after-control")
            native = api("POST", cases["rest"].spec_path + "/move", {"status": "in_progress"})
            public = start_mcp(mcp, cases["mcp"], final["mcp"]["transition_revision"], "start-mcp")
            assert native["status"] == "in_progress"
            assert not public.get("isError") and public["structuredContent"]["state"] == "in_progress"
            outcomes = {label: case.state(api) for label, case in cases.items()}
            assert [item["status"] for item in outcomes.values()] == ["in_progress", "in_progress", "review"]
    return {"initial": before, "after_first_restart": restarted, "after_edits": after_edits,
            "after_second_restart": final, "outcomes": outcomes, "storage": inspect_storage(instance, cases)}


def inspect_storage(instance, cases):
    database = (instance / "lite-home/data/pulse.db").resolve(strict=True)
    assert database.is_relative_to(instance)
    edited, control = cases["rest"].board_id, cases["control"].board_id
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        started = {
            label: connection.execute("SELECT last_started_edition FROM specs WHERE id = ?", (case.spec_id,))
            .fetchone()[0]
            for label, case in cases.items()
        }
        dependency_receipts = dict(connection.execute(
            "SELECT operation, count(*) FROM spec_dependency_operations WHERE board_id IN (?, ?) GROUP BY operation",
            (edited, control),
        ))
        transition_receipts = [row[0] for row in connection.execute(
            "SELECT request_id FROM lite_mutation_receipts WHERE board_id IN (?, ?) AND operation = 'pulse_transition'",
            (edited, control),
        )]
    assert started == {"rest": 1, "mcp": 1, "control": None}
    assert dependency_receipts == {"add": 3, "remove": 2}
    assert transition_receipts == ["start-mcp"]
    return {"started_editions": started, "dependency_receipts": dependency_receipts,
            "mcp_transition_receipts": transition_receipts}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    python = Path(sys.executable)
    root = Path(__file__).resolve().parents[1]
    artifact = verify_installed_wheel(args.wheel, root, python)
    observed = exercise(python, args.workdir.resolve())
    args.report.write_text(json.dumps({"installed_wheel": artifact, **observed}, indent=2) + "\n", encoding="utf8")
    print("Installed Spec dependency gate verified through two restarts.", flush=True)


if __name__ == "__main__":
    main()
