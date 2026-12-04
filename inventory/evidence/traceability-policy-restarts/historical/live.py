import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import site
import sqlite3
import sys

edition, root, lab, wheel = sys.argv[1:]
root, lab, wheel = Path(root).resolve(), Path(lab).resolve(), Path(wheel).resolve()
sys.path.insert(0, str(root / "scripts"))
site.addsitedir(site.getusersitepackages())
sys.path.append(str(root / "tests"))

from core.domain.code_traceability import DeliveryContext
from core.domain.enums import CardStatus, SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from pulse_lite.adapters.sqlalchemy_models import Base, Card, Spec
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from test_code_traceability_kg_rebuild_e2e import seed_complete_traceability_source
from test_native_target_overlap_projection import seed_overlapping_targets
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_traceability_policy_restart import saved_policy
from verify_lite_wheel import verify_installed_wheel

BASE_POLICY = {
    "mode": "blocking", "target_resolution": "required_current_receipt",
    "preflight_freshness_seconds": 1800, "minimum_trust": "single_attestation",
}
TRIALS = {
    "observed-state": (
        "observed_state_policy", "require_committed_attestation", "allow_dirty_attestation",
        "code_investigation_unavailable", "card",
    ),
    "overlap": ("overlap_policy", "block_parallel", "warn", "implementation_overlap_blocking", "card-2"),
}
USER = "local-user"
os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for env in ("OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "API_KEY", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(env, None)

async def seed(database, kind, board, spec_id):
    engine = create_async_engine(f"sqlite+aiosqlite:///{database.as_posix()}", connect_args={"timeout": 30})
    factory = async_sessionmaker(engine, expire_on_commit=False, sync_session_class=CommunitySemanticSession,
                                 info={"realm_scope": RealmScope.local()})
    observed_at = datetime.now(timezone.utc)
    overlap = kind == "overlap"
    try:
        async with factory.begin() as db:
            spec = await db.get(Spec, spec_id)
            assert spec.board_id == board
            delivery = DeliveryContext(spec.delivery_context)
            spec.status = SpecStatus.IN_PROGRESS
            spec.functional_requirements = [{
                "id": "fr_one", "title": "Use accepted target", "text": "Use a resolved implementation target.",
                "linked_task_ids": ["card", "card-2"] if overlap else ["card"],
            }]
            db.add(Card(id="card", board_id=board, spec_id=spec_id, title="Resolved Task",
                        status=CardStatus.IN_PROGRESS if overlap else CardStatus.NOT_STARTED, created_by=USER))
            await db.flush()
            if not overlap:
                await seed_complete_traceability_source(
                    db, board_id=board, spec_id=spec_id, card_id="card", requirement_id="fr_one",
                    include_parents=False, now=observed_at, link_spec_version=spec.version + 1,
                    delivery_context=delivery, declared_dirty=True,
                )
                spec.version += 1
                await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
                    board_id=board, entity_type=PolicyEntityType.CARD, subject_id="card", actor_id=USER,
                    idempotency_key="observed-state-restart-fixture",
                    request_digest=canonical_sha256({"fixture": "observed-state"}), changed_at=observed_at,
                )
        if overlap:
            await seed_overlapping_targets(
                factory, now=observed_at, board_id=board, spec_id=spec_id, peer_status="not_started",
                delivery_context=delivery,
            )
            async with factory.begin() as db:
                await db.execute(insert(Base.metadata.tables["implementation_target_spec_links"]).values(
                    id="target-spec-link-2", target_id="target-2", spec_id=spec_id, entity_type="functional_requirement",
                    entity_id="fr_one", created_by=USER, created_at=observed_at + timedelta(seconds=4),
                ))
                await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
                    board_id=board, entity_type=PolicyEntityType.CARD, subject_id="card-2", actor_id=USER,
                    idempotency_key="overlap-restart-fixture", request_digest=canonical_sha256({"fixture": "overlap"}),
                    changed_at=observed_at,
                )
    finally:
        await engine.dispose()
    return observed_at

def evidence_digest(database):
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as conn:
        receipts = conn.execute("SELECT id, subject_id, generation FROM code_investigation_receipts ORDER BY id").fetchall()
        targets = conn.execute("SELECT id, card_id, current_resolution_id FROM implementation_targets ORDER BY id").fetchall()
    return {"receipts": len(receipts), "targets": len(targets),
            "sha256": sha256(json.dumps([receipts, targets]).encode()).hexdigest()}

def decide(api, mcp, board, card, label, blocker, expected_policy):
    board_route, card_route = f"/boards/{board}", f"/cards/{card}"
    assert api("GET", board_route)["settings"]["code_traceability"] == expected_policy
    before = api("GET", card_route)
    assert before["status"] == "not_started"
    preview = api("GET", f"{board_route}/allowed-transitions?entity_type=card&entity_id={card}")
    start, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "in_progress"]
    guide = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "task", "target_id": card})
    gate, = [gate for gate in guide["gates"] if gate["id"] == f"card.in_progress.{start['gate']}"]
    if gate["result"] != ("fail" if blocker else "pass"):
        raise AssertionError((label, start, gate))
    assert guide["policy"]["code_traceability"] == expected_policy and gate["scope"] == {"type": "task", "id": card}
    result = {"policy_read_back_after_restart": expected_policy, "rest_blocked_reason": start["blocked_reason"],
              "public_gate_result": gate["result"], "policy_revision": guide["policy_revision"]}
    transition = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
        "board_id": board, "entity_ref": {"type": "task", "id": card},
        "action": "start", "request_id": f"start-after-restart-{label}",
        "expected_revision": guide["transition_revision"],
    }})
    if blocker:
        assert start["blocked_reason"].startswith(f"{blocker}:") and start["blocked_reason"] == gate["evaluation_reason"]
        assert transition.get("isError") and transition["structuredContent"]["error"]["details"]["reason"] == blocker
        response = api("POST", card_route + "/move", {"status": "in_progress"}, expect=409)
        assert response["detail"]["code"] == blocker
        assert api("GET", card_route) == before
        result.update(rest_move_status=409, public_transition_reason=blocker, stored_status="not_started",
                      card_unchanged=True)
    else:
        assert not start["blocked_reason"] and not transition.get("isError"), transition
        assert transition["structuredContent"]["state"] == api("GET", card_route)["status"] == "in_progress"
        result.update(public_transition_reason=None, stored_status="in_progress")
    return result

field, strict, relaxed, blocker, card = TRIALS[edition]
directory = lab / f"{edition}-composed"
directory.mkdir()
python = Path(sys.executable)
package = verify_installed_wheel(wheel, root, python)
with serve(python, directory, 1) as (api, _):
    control, = api("GET", "/boards")
    board = api("POST", "/boards", {"name": f"Traceability fixture {edition}"}, expect=201)["id"]
    route = f"/boards/{board}"
    spec = api("POST", route + "/specs",
               {"title": "Scope for start policy", "delivery_context": "greenfield"}, expect=201)["id"]
    strict_policy = saved_policy(api, route, BASE_POLICY | {field: strict})
    agent = api("POST", "/agents", {"name": "Persisted start-policy verifier"}, expect=201)
    credential = agent["reveal_once_secret"]
    api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
    print(f"{field} saved as {strict}.", flush=True)

database = directory / "lite-home/data/pulse.db"
captured = asyncio.run(seed(database, edition, board, spec))
initial_evidence = evidence_digest(database)

with serve(python, directory, 2) as (api, mcp_url), mcp_session(mcp_url, credential, bearer=True) as mcp:
    strict_result = decide(api, mcp, board, card, strict, blocker, strict_policy)
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    assert evidence_digest(database) == initial_evidence
    if edition == "overlap":
        assert api("GET", "/cards/card")["status"] == "in_progress"
    relaxed_policy = saved_policy(api, route, BASE_POLICY | {field: relaxed})
    differences = {key for key in strict_policy if strict_policy[key] != relaxed_policy[key]}
    assert differences == {field}
    print(f"{strict} blocked REST and MCP. Saved {relaxed}.", flush=True)

with serve(python, directory, 3) as (api, mcp_url), mcp_session(mcp_url, credential, bearer=True) as mcp:
    relaxed_result = decide(api, mcp, board, card, relaxed, None, relaxed_policy)
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    assert evidence_digest(database) == initial_evidence
    if edition == "overlap":
        assert api("GET", "/cards/card")["status"] == "in_progress"
    assert relaxed_result["policy_revision"] != strict_result["policy_revision"]
    assert datetime.now(timezone.utc) - captured < timedelta(seconds=1800)
    print(f"{relaxed} passed MCP and REST read back the new state.", flush=True)

(lab / f"{edition}.json").write_text(json.dumps({
    "wheel": package, "policy_field": field, "strict": strict_result, "relaxed": relaxed_result,
    "origins": "Disposable homes. Only the starting Spec, Task and traceability records were staged offline.",
    "control_board_unchanged": True, "seed_evidence_unchanged": initial_evidence,
    "overlap_peer_stayed_active": edition == "overlap",
}, indent=2) + "\n", encoding="utf-8")

