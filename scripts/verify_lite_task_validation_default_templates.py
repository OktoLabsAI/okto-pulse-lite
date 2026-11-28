"""Replay Task Validation from Global Default templates through native completion."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from verify_lite_board_settings_runtime import mcp_session, serve
from verify_lite_task_validation_completion import DONE, OPTIONS, blocked_completion, prepare
from verify_lite_task_validation_policy import (
    BOARD_POLICY, LATER_BOARD, SPEC_OVERRIDES, assert_board_patch, assert_spec_patch,
    compare_cards, make_card, make_spec, policy,
)
from verify_lite_wheel import verify_installed_wheel


TEMPLATES = "/default-board-config/versions"
SPEC_POLICY = {"required": False, "min_confidence": 0, "max_drift": 0}
CREATION_OVERRIDE = {"min_completeness": 96}
BOARD_PATCH = {"min_confidence": 92}


def activate_template(api, values: dict) -> dict:
    template = api("POST", TEMPLATES, {"settings_payload": {**OPTIONS, **values}, "activate": True})
    assert template["is_active"]
    assert {key: template["settings_payload"][key] for key in values} == values
    return {"id": template["id"], "version": template["version"], "settings": values}


def board_observation(api, board: str, original_template: dict, initial_override: dict,
                      expected: dict) -> dict:
    current = api("GET", f"/boards/{board}")
    snapshot = current["default_config_snapshot"]
    assert snapshot["template_id"] == original_template["id"]
    assert snapshot["template_version"] == original_template["version"]
    assert snapshot["override_summary"] == initial_override
    stored = {field: current["settings"][field] for field in expected}
    assert stored == expected
    return {"id": board, "snapshot": snapshot, "settings": stored}


def complete(api, board: str, card: str, *, required: bool) -> dict:
    path = f"/cards/{card}"
    for resource in ("architecture", "mockup"):
        api("POST", f"/resource-gate/card/{card}/not-applicable?board_id={board}", {
            "resource_type": resource, "justification": "This fixture changes only a stored note.",
        })
    assert api("POST", path + "/move", {"status": "in_progress"})["status"] == "in_progress"
    if required:
        failure = blocked_completion(api, path)
        return {"id": card, "status": "in_progress", "blocker": failure["code"],
                "pending": [item["kind"] for item in failure["details"]["pending"]]}
    assert api("POST", path + "/move", DONE)["status"] == "done"
    assert api("GET", path)["status"] == "done"
    return {"id": card, "status": "done", "blocker": None}


def exercise(python: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=False)
    first_values = BOARD_POLICY | BOARD_PATCH
    second_template_values = LATER_BOARD | {"require_task_validation": False}
    second_values = second_template_values | CREATION_OVERRIDE
    with serve(python, work, 1) as (api, url):
        first_template = activate_template(api, BOARD_POLICY)
        first = api("POST", "/boards", {"name": "First template snapshot"}, expect=201)["id"]
        board_observation(api, first, first_template, {}, BOARD_POLICY)
        second_template = activate_template(api, second_template_values)
        assert second_template["version"] > first_template["version"]
        second = api("POST", "/boards", {
            "name": "Second template snapshot", "settings": CREATION_OVERRIDE,
        }, expect=201)["id"]
        assert_board_patch(api, f"/boards/{first}", BOARD_PATCH)
        first_spec = make_spec(api, first, "Spec with Task validation overrides")
        first_control = make_spec(api, first, "Spec using first Board policy")
        second_spec = make_spec(api, second, "Spec using second Board policy")
        assert_spec_patch(api, f"/specs/{first_spec}", SPEC_OVERRIDES)
        first_cards = {"override": make_card(api, first, first_spec, "Task under Spec override"),
                       "control": make_card(api, first, first_control, "Task under first Board")}
        second_cards = {"control": make_card(api, second, second_spec, "Task under second Board")}
        agent = api("POST", "/agents", {"name": "Template validation verifier"}, expect=201)
        for board in (first, second):
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
        credential = agent["reveal_once_secret"]
        before = [board_observation(api, first, first_template, {}, first_values),
                  board_observation(api, second, second_template, CREATION_OVERRIDE, second_values)]
        with mcp_session(url, credential) as mcp:
            initial_cards = {
                "first": compare_cards(api, mcp, first, first_cards,
                                       policy(first_values, spec=SPEC_POLICY), policy(first_values)),
                "second": compare_cards(api, mcp, second, second_cards,
                                        policy(second_values), policy(second_values)),
            }

    # In the disposable store, prepare the parent status so that Task completion exercises its own gates.
    for board, spec in ((first, first_spec), (first, first_control), (second, second_spec)):
        prepare(work, board, spec)

    with serve(python, work, 2) as (api, url):
        history = api("GET", TEMPLATES)
        versions = {item["id"]: item["is_active"] for item in history["versions"]}
        assert history["active_id"] == second_template["id"]
        assert versions == {first_template["id"]: False, second_template["id"]: True}
        after = [board_observation(api, first, first_template, {}, first_values),
                 board_observation(api, second, second_template, CREATION_OVERRIDE, second_values)]
        assert after == before
        with mcp_session(url, credential) as mcp:
            restarted_cards = {
                "first": compare_cards(api, mcp, first, first_cards,
                                       policy(first_values, spec=SPEC_POLICY), policy(first_values)),
                "second": compare_cards(api, mcp, second, second_cards,
                                        policy(second_values), policy(second_values)),
            }
        assert restarted_cards == initial_cards
        moves = {
            "spec_override": complete(api, first, first_cards["override"], required=False),
            "first_board": complete(api, first, first_cards["control"], required=True),
            "second_board": complete(api, second, second_cards["control"], required=False),
        }
    return {"templates": [first_template, second_template], "history": versions,
            "boards_after_restart": after, "cards_after_restart": restarted_cards, "completion": moves}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    for name in ("wheel", "workdir", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    python = Path(sys.executable)
    wheel = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    report = exercise(python, args.workdir.resolve())
    report["wheel"] = wheel
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Verified stored template versions, effective Task policies and native completion after restart")


if __name__ == "__main__":
    main()
