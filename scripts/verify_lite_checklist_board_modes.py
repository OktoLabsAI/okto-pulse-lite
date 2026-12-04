"""Exercise persisted Spec Checklist policies through the installed Lite REST API."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from verify_lite_board_settings_runtime import serve
from verify_lite_wheel import verify_installed_wheel


MODES = {
    "blocking": (False, "checklist_receipt_required"),
    "advisory": (True, "checklist_advisory"),
    "off": (True, "checklist_off"),
}


def binding_path(board: str) -> str:
    return f"/boards/{board}/checklist-bindings/spec/spec_validation"


def change_mode(api, board: str, mode: str, revision: int, *, expect: int = 200) -> dict:
    return api("PUT", binding_path(board), {
        "mode": mode, "expected_revision": revision, "template_version_id": "/specify/v1",
    }, expect=expect)


def read_gate(api, board: str, spec: str, binding: dict) -> dict:
    state = api("GET", f"/boards/{board}/specs/{spec}/checklist-state")
    mode = binding["mode"]
    allowed, reason = MODES[mode]
    assert state["binding"] == binding, state
    assert state["subject"]["board_id"] == board and state["subject"]["spec_id"] == spec, state
    assert state["current_receipt"] is None and state["currentness"] is None, state
    gate = state["gate"]
    assert (gate["mode"], gate["allowed"], gate["reason"]) == (mode, allowed, reason), state
    return state


def create_spec(api, board: str, title: str) -> dict:
    path = f"/boards/{board}/specs"
    spec = api("POST", path, {
        "title": title,
        "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
        "acceptance_criteria": [{"id": "ac_note", "text": "The note can be retrieved."}],
    }, expect=201)
    assert spec["status"] == "draft", spec
    return spec


def admit_spec(api, spec: dict) -> dict:
    admitted = api("POST", f"/specs/{spec['id']}/move", {"status": "review"})
    assert admitted["status"] == "review" and admitted["edition"] == spec["edition"], admitted
    return admitted


def exercise(python: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=False)
    with serve(python, work, 1) as (api, _):
        default = api("GET", "/default-board-config/active")["active"]
        assert default is None, default
        control = api("POST", "/boards", {"name": "Checklist control"}, expect=201)["id"]
        edited = api("POST", "/boards", {"name": "Checklist policies"}, expect=201)["id"]
        untouched = api("GET", binding_path(control))
        initial = api("GET", binding_path(edited))
        for inherited in (untouched, initial):
            assert (inherited["mode"], inherited["expected_revision"]) == ("advisory", 1), inherited

        frozen = {}
        binding = initial
        for mode in MODES:
            revision = binding["expected_revision"]
            response = change_mode(api, edited, mode, revision)
            binding = response["effective"]
            assert response["revision"] == revision + 1 == binding["expected_revision"], response
            assert binding["mode"] == mode and binding["digest"] == response["binding_id"], response
            assert api("GET", binding_path(edited)) == binding
            document = admit_spec(api, create_spec(api, edited, f"Checklist {mode} fixture"))
            frozen[mode] = read_gate(api, edited, document["id"], binding)

        stale = change_mode(api, edited, "blocking", 1, expect=409)
        assert stale["code"] == "checklist_binding_conflict", stale
        assert api("GET", binding_path(edited)) == binding
        assert api("GET", binding_path(control)) == untouched
        after_edits = {mode: read_gate(api, edited, state["subject"]["spec_id"], state["binding"])
                       for mode, state in frozen.items()}
        assert after_edits == frozen, after_edits

    with serve(python, work, 2) as (api, _):
        assert api("GET", binding_path(edited)) == binding
        assert api("GET", binding_path(control)) == untouched
        after_restart = {mode: read_gate(api, edited, state["subject"]["spec_id"], state["binding"])
                         for mode, state in frozen.items()}
        assert after_restart == frozen, after_restart
        fresh = admit_spec(api, create_spec(api, edited, "Checklist after restart"))
        assert read_gate(api, edited, fresh["id"], binding)["gate"] == frozen["off"]["gate"]
    return {"board": edited, "control": control, "active_default_template": default,
            "initial_board_binding": initial,
            "frozen": frozen, "after_edits": after_edits,
            "after_restart": after_restart, "persisted_board_binding": binding,
            "stale_edit_rejected": stale, "control_binding_unchanged": untouched,
            "fresh_spec_after_restart": fresh["id"]}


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
    print("Verified all three Checklist modes, edition snapshots and the stale Board edit after restart")


if __name__ == "__main__":
    main()
