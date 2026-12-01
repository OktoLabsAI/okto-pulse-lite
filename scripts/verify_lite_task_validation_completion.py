"""Recheck the Task Validation switch against real completion on a fixture copy."""

from argparse import ArgumentParser
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from run_lite_installed_r6 import prepare_home
from verify_lite_board_settings_runtime import serve
from verify_lite_wheel import verify_installed_wheel


OPTIONS = {"delivery_evidence_gate": "advisory", "missing_link_gate": "advisory",
           "skip_cognitive_consolidation": True, "impact_evidence_mode": "off"}
DONE = {"status": "done", "conclusion": "The disposable fixture completed its local operation.",
        "completeness": 100, "completeness_justification": "The only fixture operation is complete.",
        "drift": 0, "drift_justification": "The fixture followed its declared operation."}


def prepare(work: Path, board: str, spec: str) -> None:
    target = work / "lite-home/data/pulse.db"
    with closing(sqlite3.connect(target)) as clone, clone:
        # This fixture exercises Task completion with a Spec already in progress.
        prepared = clone.execute("UPDATE specs SET status='in_progress' WHERE id=? AND board_id=? AND status='draft'",
                                 (spec, board))
        assert prepared.rowcount == 1


def blocked_completion(api, path: str) -> dict:
    error = api("POST", path + "/move", DONE, expect=409)["detail"]
    assert error["code"] == "scope_progress_incomplete", error
    assert [item["kind"] for item in error["details"]["pending"]] == ["card_without_scenarios"], error
    assert api("GET", path)["status"] == "in_progress"
    return error


def exercise(python: Path, work: Path, fixture: dict) -> dict:
    board, spec = fixture["board_id"], fixture["edited_spec_id"]
    board_path = f"/boards/{board}"
    assert fixture["after_clearing_spec_overrides"]["first"]["policy"]["required"] is True
    paths = [f"/cards/{fixture['after_clearing_spec_overrides'][name]['card_id']}" for name in ("first", "second")]
    with serve(python, work, 1) as (api, _):
        assert api("GET", f"/specs/{spec}")["status"] == "in_progress"
        assert api("GET", board_path)["settings"]["require_task_validation"] is True
        readback = api("PATCH", board_path, {"settings": OPTIONS})["settings"]
        assert all(readback[key] == value for key, value in OPTIONS.items())
        for path in paths:
            card = api("GET", path)
            assert card["status"] == "not_started" and card["spec_id"] == spec, card
            for resource in ("architecture", "mockup"):
                api("POST", f"/resource-gate/card/{card['id']}/not-applicable?board_id={board}", {
                    "resource_type": resource, "justification": "This fixture changes no design or architecture artifact.",
                })
            assert api("POST", path + "/move", {"status": "in_progress"})["status"] == "in_progress"
        first, second = paths
        blocked = blocked_completion(api, first)
        disabled = api("PATCH", board_path, {"settings": {"require_task_validation": False}})["settings"]
        assert disabled["require_task_validation"] is False
        completed = api("POST", first + "/move", DONE)
        assert completed["status"] == "done" == api("GET", first)["status"]
        restored = api("PATCH", board_path, {"settings": {"require_task_validation": True}})["settings"]
        assert restored["require_task_validation"] is True
        again = blocked_completion(api, second)
    return {"board_id": board, "spec_id": spec, "independent_policies": OPTIONS, "initial_block": blocked,
            "completed_card": completed["id"], "completed_status": "done", "after_restoring_validation": again}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    for arg in ("wheel", "policy-report", "source-db", "workdir", "output"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    args = parser.parse_args()
    python = Path(sys.executable)
    wheel = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    fixture = json.loads(args.policy_report.read_bytes())
    assert fixture["wheel"]["wheel_sha256"] == wheel["wheel_sha256"]
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    prepare_home(python, work, args.source_db.resolve(strict=True))
    prepare(work, fixture["board_id"], fixture["edited_spec_id"])
    result = exercise(python, work, fixture)
    result["wheel_sha256"] = wheel["wheel_sha256"]
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Task completion honored the persisted Board validation switch for both Tasks")


if __name__ == "__main__":
    main()
