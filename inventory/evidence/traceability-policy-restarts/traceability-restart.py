"""Exercise persisted Code Traceability admission on the installed Lite server."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import site
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel


CARD = "traceability-restart-card"
BASE_POLICY = {
    "mode": "blocking",
    "target_resolution": "required_current_receipt",
    "preflight_freshness_seconds": 1800,
    "minimum_trust": "single_attestation",
    "observed_state_policy": "allow_dirty_attestation",
}
TRIALS = (
    ("expired", {"preflight_freshness_seconds": 300}, "code_investigation_receipt_expired"),
    ("insufficient_trust", {"minimum_trust": "corroborated"}, "code_investigation_trust_insufficient"),
    ("target_required", {"target_resolution": "required", "preflight_freshness_seconds": 300}, None),
)


async def seed(database: Path, board_id: str, spec_id: str, support: Path) -> datetime:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from core.domain.code_traceability import DeliveryContext
    from core.domain.enums import SpecStatus
    from pulse_lite.adapters.sqlalchemy_models import Card, Spec

    # The installed wheel supplies application imports. The developer site
    # supplies pytest for the existing source fixture module.
    site.addsitedir(str(support))
    sys.path.append(str(Path(__file__).resolve().parents[1] / "tests"))
    from test_code_traceability_kg_rebuild_e2e import seed_complete_traceability_source

    # Older than the strict 300 s policy, while the fixture request is
    # still inside its ten-minute admission window at insertion.
    captured = datetime.now(timezone.utc) - timedelta(minutes=7)
    engine = create_async_engine(f"sqlite+aiosqlite:///{database.as_posix()}", connect_args={"timeout": 30})
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory.begin() as db:
            spec = await db.get(Spec, spec_id)
            assert spec.board_id == board_id
            spec.status = SpecStatus.IN_PROGRESS
            spec.functional_requirements = [{
                "id": "fr-1", "title": "Use the accepted implementation target",
                "text": "The Task has an agent-resolved implementation target.", "linked_task_ids": [CARD],
            }]
            db.add(Card(
                id=CARD, board_id=board_id, spec_id=spec_id, created_by="local-user",
                title="Task with a resolved implementation target",
            ))
            await db.flush()
            await seed_complete_traceability_source(
                db, board_id=board_id, spec_id=spec_id, card_id=CARD, include_parents=False,
                now=captured, link_spec_version=spec.version + 1,
                delivery_context=DeliveryContext(spec.delivery_context),
            )
            spec.version += 1
    finally:
        await engine.dispose()
    return captured


def saved_policy(api, path: str, policy: dict) -> dict:
    selected = api("PATCH", path, {"settings": {"code_traceability": policy}})["settings"]["code_traceability"]
    assert policy.items() <= selected.items(), selected
    return selected


def check_decisions(api, mcp_url: str, credential: str, board_id: str, policy: dict, label: str, blocker: str | None) -> dict:
    path = f"/boards/{board_id}"
    assert api("GET", path)["settings"]["code_traceability"] == policy
    assert api("GET", f"/cards/{CARD}")["status"] == "not_started"
    preview = api("GET", f"{path}/allowed-transitions?entity_type=card&entity_id={CARD}")
    edge, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "in_progress"]
    assert bool(edge["blocked_reason"]) == bool(blocker), edge
    args = {"board_id": board_id, "target_type": "task", "target_id": CARD}
    with mcp_session(mcp_url, credential, bearer=True) as mcp:
        guide = call_tool(mcp, "pulse_next", args)
        gate, = [gate for gate in guide["gates"] if gate["id"].startswith("card.in_progress.")]
        assert guide["policy"]["code_traceability"] == policy, guide["policy"]
        assert gate["result"] == ("fail" if blocker else "pass"), gate
        if blocker:
            assert gate["evaluation_reason"] == edge["blocked_reason"]
            assert gate["evaluation_reason"].startswith(f"{blocker}:")
            denial = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
                "board_id": board_id, "entity_ref": {"type": "task", "id": CARD},
                "action": "start", "request_id": f"traceability-restart-{label}",
                "expected_revision": guide["transition_revision"],
            }})
            assert denial.get("isError") and denial["structuredContent"]["error"]["details"]["reason"] == blocker
    moved = api("POST", f"/cards/{CARD}/move", {"status": "in_progress"}, expect=(409 if blocker else 200))
    status = api("GET", f"/cards/{CARD}")["status"]
    if blocker:
        assert moved["detail"]["code"] == blocker, moved
        assert status == "not_started"
    else:
        assert moved["status"] == status == "in_progress"
    return {"policy_read_back_after_restart": policy, "rest_blocked_reason": edge["blocked_reason"],
            "public_mcp_gate": gate["result"], "public_mcp_reason": blocker,
            "move_http": 409 if blocker else 200, "stored_status": status,
            "observed_at": datetime.now(timezone.utc).isoformat()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--support-site", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    python = Path(sys.executable).absolute()
    wheel = verify_installed_wheel(args.wheel.resolve(), root, python)
    workdir = args.workdir.resolve()
    workdir.mkdir()
    with serve(python, workdir, 1) as (api, _):
        control, = api("GET", "/boards")
        control_settings = control["settings"]
        board = api("POST", "/boards", {"name": "Restart traceability gates"}, expect=201)
        board_id = board["id"]
        path = f"/boards/{board_id}"
        spec = api("POST", f"{path}/specs", {"title": "Traceable scope", "delivery_context": "greenfield"}, expect=201)
        agent = api("POST", "/agents", {"name": "Restart gate verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        api("POST", f"/agents/{agent['agent']['id']}/boards/{board_id}", expect=201)
        policy = saved_policy(api, path, BASE_POLICY | TRIALS[0][1])
        api("PATCH", path, {"settings": {"code_traceability": {"preflight_freshness_seconds": 59}}}, expect=422)
        assert api("GET", path)["settings"]["code_traceability"] == policy
    captured = asyncio.run(seed(workdir / "lite-home/data/pulse.db", board_id, spec["id"], args.support_site.resolve()))

    cases = {}
    for attempt, (label, _, blocker) in enumerate(TRIALS, start=2):
        with serve(python, workdir, attempt) as (api, mcp_url):
            cases[label] = check_decisions(api, mcp_url, credential, board_id, policy, label, blocker)
            assert api("GET", f"/boards/{control['id']}")["settings"] == control_settings
            if attempt <= len(TRIALS):
                policy = saved_policy(api, path, BASE_POLICY | TRIALS[attempt - 1][1])
    ages = [(datetime.fromisoformat(case["observed_at"]) - captured).total_seconds() for case in cases.values()]
    assert all(300 < age < 1800 for age in ages), ages
    output = {"installed_wheel": wheel, "receipt_observed_at": captured.isoformat(),
              "cases": cases, "invalid_write_http": 422, "control_board_unchanged": True}
    (workdir / "traceability-restart.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print("Verified three persisted traceability policy decisions on the installed wheel.")


if __name__ == "__main__":
    main()
