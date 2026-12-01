"""Verify live Task Validation policy inheritance on the installed Lite wheel."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


BOARD_POLICY = {"require_task_validation": True, "min_confidence": 89, "min_completeness": 91, "max_drift": 19}
LATER_BOARD = {"require_task_validation": True, "min_confidence": 94, "min_completeness": 93, "max_drift": 23}
SPEC_OVERRIDES = {"require_task_validation": False, "validation_min_confidence": 0, "validation_max_drift": 0}


def policy(board: dict, *, spec: dict | None = None) -> dict:
    fields = {"required": "require_task_validation", "min_confidence": "min_confidence",
              "min_completeness": "min_completeness", "max_drift": "max_drift"}
    values = {key: board[field] for key, field in fields.items()}
    sources = dict.fromkeys(fields, "board")
    if spec:
        values.update(spec)
        sources.update(dict.fromkeys(spec, "spec"))
    return {**values, "resolved_from": sources["required"], "resolved_sources": sources}


def make_spec(api, board: str, title: str) -> str:
    return api("POST", f"/boards/{board}/specs", {
        "title": title, "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
    }, expect=201)["id"]


def make_card(api, board: str, spec: str, title: str) -> str:
    return api("POST", f"/boards/{board}/cards", {
        "title": title, "spec_id": spec, "card_type": "normal", "functional_requirement_ids": ["fr_note"],
    }, expect=201)["card"]["id"]


def compare_cards(api, mcp, board: str, cards: dict, overridden: dict, inherited: dict) -> dict:
    actual = {}
    for name, card_id in cards.items():
        expected = inherited if name == "control" else overridden
        card = api("GET", f"/cards/{card_id}")
        context = call_tool(mcp, "pulse_read", {
            "board_id": board, "target_type": "card", "target_id": card_id, "profile": "context",
            "context": {"profile": "full", "context_scope": "gate"},
        })["result"]
        assert card["id"] == context["card"]["id"] == card_id, (name, card, context)
        assert card["validation_config"] == context["validation_config"] == expected, (name, card["validation_config"], expected)
        actual[name] = {"card_id": card_id, "policy": card["validation_config"], "status": card["status"]}
    return actual


def assert_board_patch(api, path: str, settings: dict) -> None:
    readback = api("PATCH", path, {"settings": settings})["settings"]
    assert {key: readback[key] for key in settings} == settings, readback


def assert_spec_patch(api, path: str, patch: dict) -> dict:
    mutated = api("PATCH", path, patch)
    assert {key: mutated[key] for key in patch} == patch, mutated
    readback = api("GET", path)
    assert {key: readback[key] for key in patch} == patch, readback
    return readback


def exercise(python: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=False)
    with serve(python, work, 1) as (api, url):
        board = api("POST", "/boards", {"name": "Task validation policy fixture"}, expect=201)["id"]
        board_path = f"/boards/{board}"
        assert_board_patch(api, board_path, BOARD_POLICY)
        subject = make_spec(api, board, "Editable Spec")
        sibling = make_spec(api, board, "Inheriting Spec")
        spec_path = f"/specs/{subject}"
        cards = {name: make_card(api, board, spec, f"Policy Task {name}") for name, spec in
                 (("first", subject), ("second", subject), ("control", sibling))}
        agent = api("POST", "/agents", {"name": "Task validation policy checker"}, expect=201)
        api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
        credential = agent["reveal_once_secret"]
        with mcp_session(url, credential) as mcp:
            initial = compare_cards(api, mcp, board, cards, policy(BOARD_POLICY), policy(BOARD_POLICY))
            assert_spec_patch(api, spec_path, SPEC_OVERRIDES)
            explicit = {"required": False, "min_confidence": 0, "max_drift": 0}
            overridden = compare_cards(api, mcp, board, cards, policy(BOARD_POLICY, spec=explicit), policy(BOARD_POLICY))
            assert_board_patch(api, board_path, LATER_BOARD)
            changed = compare_cards(api, mcp, board, cards, policy(LATER_BOARD, spec=explicit), policy(LATER_BOARD))

    with serve(python, work, 2) as (api, url):
        with mcp_session(url, credential) as mcp:
            restarted = compare_cards(api, mcp, board, cards, policy(LATER_BOARD, spec=explicit), policy(LATER_BOARD))
            assert restarted == changed
            cleared = dict.fromkeys(SPEC_OVERRIDES)
            assert_spec_patch(api, spec_path, cleared)
            inherited = compare_cards(api, mcp, board, cards, policy(LATER_BOARD), policy(LATER_BOARD))
    return {"board_id": board, "edited_spec_id": subject, "control_spec_id": sibling, "initial": initial,
            "spec_overrides": overridden, "board_changed": changed, "after_restart": restarted,
            "after_clearing_spec_overrides": inherited}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    python = Path(sys.executable)
    wheel = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    report = exercise(python, args.workdir.resolve())
    report["wheel"] = wheel
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Verified per-field REST and MCP Task Validation policy across Spec edits, Board edits and restart")


if __name__ == "__main__":
    main()
