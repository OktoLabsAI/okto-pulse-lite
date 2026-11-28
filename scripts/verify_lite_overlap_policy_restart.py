"""Exercise the saved target overlap policy on a freshly installed Lite store."""

import argparse
import asyncio
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from http.client import BadStatusLine
import json
from pathlib import Path
import site
import sys

from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_traceability_policy_restart import BASE_POLICY, saved_policy
from verify_lite_wheel import verify_installed_wheel


CARD = "card-2"
PEER = "card"
BLOCKER = "implementation_overlap_blocking"
TRIALS = (
    ("off", "off", "in_progress"),
    ("warn", "warn", "in_progress"),
    ("peer_active", "block_parallel", "in_progress"),
    ("peer_paused", "block_parallel", "on_hold"),
)


@contextmanager
def start_server(python, workdir, attempt):
    with ExitStack() as stack:
        try:
            server = stack.enter_context(serve(python, workdir, attempt))
        except BadStatusLine:
            # A malformed health reply can occur before the local listener binds.
            log = workdir / f"serve-{attempt}.log"
            log.rename(log.with_name(f"serve-{attempt}-interrupted.log"))
            server = stack.enter_context(serve(python, workdir, attempt))
        yield server


async def seed(factory, board_id, spec_id, support_site):
    from sqlalchemy import insert
    from core.domain.code_traceability import DeliveryContext
    from core.domain.enums import CardStatus, SpecStatus
    from core.domain.guideline_policy import PolicyEntityType
    from core.domain.quality_canonicalization import canonical_sha256
    from pulse_lite.adapters.sqlalchemy_models import Base, Card, Spec
    from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import (
        CommunitySqlAlchemySemanticGuidelineAssessment,
    )

    site.addsitedir(str(support_site))
    sys.path.append(str(Path(__file__).resolve().parents[1] / "tests"))
    from test_native_target_overlap_projection import seed_overlapping_targets

    now = datetime.now(timezone.utc)
    async with factory.begin() as db:
        spec = await db.get(Spec, spec_id)
        assert spec.board_id == board_id
        spec.status = SpecStatus.IN_PROGRESS
        spec.functional_requirements = [{
            "id": "fr_one", "title": "Update the shared module",
            "text": "Both Tasks use the same implementation target.", "linked_task_ids": [PEER, CARD],
        }]
        delivery_context = DeliveryContext(spec.delivery_context)
        db.add(Card(
            id=PEER, board_id=board_id, spec_id=spec_id, title="Active peer",
            status=CardStatus.IN_PROGRESS, created_by="local-user",
        ))
    await seed_overlapping_targets(
        factory, now=now, board_id=board_id, spec_id=spec_id, peer_status="not_started",
        delivery_context=delivery_context,
    )
    async with factory.begin() as db:
        await db.execute(insert(Base.metadata.tables["implementation_target_spec_links"]).values(
            id="target-spec-link-2", target_id="target-2", spec_id=spec_id, entity_type="functional_requirement",
            entity_id="fr_one", created_by="local-user", created_at=now + timedelta(seconds=4),
        ))
        await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
            board_id=board_id, entity_type=PolicyEntityType.CARD, subject_id=CARD, actor_id="local-user",
            idempotency_key="overlap-fixture", request_digest=canonical_sha256({"fixture": "overlap-fixture"}),
            changed_at=now,
        )


async def current_overlap(factory, board_id):
    from core.ports.code_traceability import TargetOverlapQuery
    from pulse_lite.adapters.sqlalchemy_code_traceability import CommunitySqlAlchemyCodeTraceabilityStore
    async with factory() as db:
        overlap, = await CommunitySqlAlchemyCodeTraceabilityStore(db).overlap_report(
            TargetOverlapQuery(board_id=board_id, card_id=CARD),
        )
    assert overlap.severity.value == "high" and overlap.acknowledgement is None
    return {"target_ids": sorted((overlap.target_a_id, overlap.target_b_id)),
            "severity": overlap.severity.value, "acknowledged": False}


def check_decision(api, url, credential, board_id, policy, label, peer_status):
    path = f"/boards/{board_id}"
    assert api("GET", path)["settings"]["code_traceability"] == policy
    before = api("GET", f"/cards/{CARD}")
    assert before["status"] == "not_started"
    assert api("GET", f"/cards/{PEER}")["status"] == peer_status
    preview = api("GET", f"{path}/allowed-transitions?entity_type=card&entity_id={CARD}")
    edge, = [row for row in preview["allowed_transitions"] if row["to_status"] == "in_progress"]
    reason = edge["blocked_reason"]
    blocking = label == "peer_active"
    start = label == "peer_paused"
    assert bool(reason) == blocking, edge
    with mcp_session(url, credential, bearer=True) as mcp:
        guide = call_tool(mcp, "pulse_next", {"board_id": board_id, "target_type": "task", "target_id": CARD})
        gate, = [row for row in guide["gates"] if row["id"].startswith("card.in_progress.")]
        assert guide["policy"]["code_traceability"] == policy
        assert gate["result"] == ("fail" if blocking else "pass")
        if blocking or start:
            move = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
                "board_id": board_id, "entity_ref": {"type": "task", "id": CARD}, "action": "start",
                "request_id": f"overlap-restart-{label}", "expected_revision": guide["transition_revision"],
            }})
            result = move["structuredContent"]
            if blocking:
                assert gate["evaluation_reason"] == reason
                assert move.get("isError") and result["error"]["details"]["reason"] == BLOCKER
            else:
                assert not move.get("isError") and result["state"] == "in_progress"
    if blocking:
        assert reason.startswith(f"{BLOCKER}:")
        refusal = api("POST", f"/cards/{CARD}/move", {"status": "in_progress"}, expect=409)
        assert refusal["detail"]["code"] == BLOCKER
    after = api("GET", f"/cards/{CARD}")
    if start:
        assert after["status"] == "in_progress"
    else:
        assert before == after
    return {
        "policy": policy, "rest_blocked_reason": reason, "mcp_gate": gate["result"],
        "mcp_transition": "refused" if blocking else ("started" if start else None),
        "rest_transition_http": 409 if blocking else None, "stored_status": after["status"],
        "card_unchanged": before == after, "peer_status": api("GET", f"/cards/{PEER}")["status"],
    }


async def stored_overlap(database, board_id, spec_id, support_site=None):
    from core.domain.realm import RealmScope
    from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    engine = create_async_engine(f"sqlite+aiosqlite:///{database.as_posix()}")
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False, sync_session_class=CommunitySemanticSession,
                                     info={"realm_scope": RealmScope.local()})
        if support_site is not None:
            await seed(factory, board_id, spec_id, support_site)
        return await current_overlap(factory, board_id)
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--support-site", type=Path, required=True)
    args = parser.parse_args()
    python = Path(sys.executable).absolute()
    root = Path(__file__).resolve().parents[1]
    wheel = verify_installed_wheel(args.wheel.resolve(), root, python)
    workdir = args.workdir.resolve()
    workdir.mkdir()
    with start_server(python, workdir, 1) as (api, _):
        control, = api("GET", "/boards")
        board = api("POST", "/boards", {"name": "Installed overlap policy"}, expect=201)
        board_id = board["id"]
        path = f"/boards/{board_id}"
        spec = api("POST", f"{path}/specs", {"title": "Shared module", "delivery_context": "greenfield"}, expect=201)
        agent = api("POST", "/agents", {"name": "Overlap policy verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        api("POST", f"/agents/{agent['agent']['id']}/boards/{board_id}", expect=201)
        policy = saved_policy(api, path, BASE_POLICY | {"overlap_policy": TRIALS[0][1]})

    database = workdir / "lite-home/data/pulse.db"
    overlap = asyncio.run(stored_overlap(database, board_id, spec["id"], args.support_site.resolve()))
    assert overlap["target_ids"] == ["target-1", "target-2"]
    decisions = {}
    for attempt, (label, mode, peer_status) in enumerate(TRIALS, start=2):
        with start_server(python, workdir, attempt) as (api, url):
            assert asyncio.run(stored_overlap(database, board_id, spec["id"])) == overlap
            assert policy["overlap_policy"] == mode
            decisions[label] = check_decision(api, url, credential, board_id, policy, label, peer_status)
            print(f"{label}: {decisions[label]['mcp_gate']}", flush=True)
            assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
            if label == "peer_active":
                paused = api("POST", f"/cards/{PEER}/move", {"status": "on_hold"})
                assert paused["status"] == "on_hold"
                assert api("GET", path)["settings"]["code_traceability"] == policy
            elif attempt <= len(TRIALS):
                expected = {**policy, "overlap_policy": TRIALS[attempt - 1][1]}
                policy = saved_policy(api, path, expected)
                assert policy == expected

    result = {"wheel": wheel, "overlap": overlap, "decisions": decisions, "control_unchanged": True}
    (workdir / "overlap-policy-restart.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Verified four persisted overlap decisions on the installed wheel.")


if __name__ == "__main__":
    main()
