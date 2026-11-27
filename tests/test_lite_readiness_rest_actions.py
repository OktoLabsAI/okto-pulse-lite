import pytest

from pulse_lite.inbound.readiness_rest_actions import project_readiness_actions


@pytest.mark.parametrize("kind,method,suffix", [
    ("associate_implementation", "POST", "/cards/c/specs/s/delivery-evidence"),
    ("associate_verification", "POST", "/cards/c/specs/s/delivery-evidence"),
    ("review_decision", "GET", "/specs/s/decision-reviews"),
    ("inspect_lifecycle", "GET", "/allowed-transitions?entity_type=card&entity_id=c"),
    ("restore_evaluation", "GET", "/specs/s/delivery-evidence?view=readiness&card_id=c"),
])
def test_readiness_summary_and_detail_actions_keep_the_native_admission(kind, method, suffix):
    action = {"id": "action", "kind": kind, "state": "waiting_dependency", "permission": "native.read",
              "depends_on_action_ids": ["prior"], "missing_inputs": ["evidence.justification"],
              "pulse_tool": "old_native_tool", "execution_surface": "pulse_tool",
              "arguments": {"board_id": "b", "spec_id": "s", "card_id": "c", "entity_type": "card", "entity_id": "c",
                            "evidence": {"kind": "test", "expected_spec_edition": 2}}}
    rest_action = {"method": method, "path": "/api/v1/boards/b" + suffix}
    if method == "POST":
        rest_action["body_argument"] = "evidence"
    expected = {**action, "execution_surface": "rest", "pulse_tool": None, "rest_action": rest_action}
    other = {"kind": "external_agent"}
    assert project_readiness_actions({"next_actions": [action, other]}) == {"next_actions": [expected, other]}
    detail = {"id": "entry", "type": "action", "section": "actions", "value": action}
    assert project_readiness_actions({"entries": [detail]}) == {"entries": [{**detail, "value": expected}]}
    assert action["pulse_tool"] == "old_native_tool"


@pytest.mark.parametrize("state", ["forbidden", "unavailable", "requires_input"])
def test_no_rest_route_without_admission_and_complete_scope(state):
    args = {"board_id": "b", "spec_id": "s", "card_id": "c"} if state != "requires_input" else {"board_id": "b"}
    action = {"kind": "associate_verification", "state": state, "arguments": args,
              "pulse_tool": "old_native_tool", "execution_surface": "pulse_tool"}
    projected, = project_readiness_actions({"next_actions": [action]})["next_actions"]
    assert projected == {**action, "execution_surface": "rest", "pulse_tool": None, "rest_action": None}
