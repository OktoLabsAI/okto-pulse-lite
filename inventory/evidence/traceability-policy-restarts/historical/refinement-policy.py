import asyncio
from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import sys

root, wheel = (Path(value).resolve() for value in sys.argv[1:3])
lab = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from core.domain.realm import RealmScope
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
from core.domain.enums import RefinementStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from pulse_lite.adapters.sqlalchemy_models import Ideation, Refinement, RefinementSnapshot
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment

assert Path(sys.modules["pulse_lite"].__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
actor_id = "local-user"
missing = "code_evidence_attestation_required"

async def seed(path, fixtures):
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}")
    factory = async_sessionmaker(engine, expire_on_commit=False, sync_session_class=CommunitySemanticSession, info={"realm_scope": RealmScope.local()})
    try:
        async with factory.begin() as db:
            for item in fixtures.values():
                board_id, subject = item["board"], item["refinement"]
                ideation = subject + "-idea"
                db.add(Ideation(id=ideation, board_id=board_id, title="Source Idea", status="done", created_by=actor_id))
                await db.flush()
                db.add(Refinement(
                    id=subject, board_id=board_id, ideation_id=ideation,
                    title="Attested Refinement", status=RefinementStatus.REVIEW,
                    created_by=actor_id, delivery_context="brownfield",
                    in_scope=["Extend the existing module"],
                    analysis="The existing module shapes this Refinement.",
                ))
                await db.flush()
                resources = CommunitySqlAlchemyResourceGateAdapter(db)
                for kind in ("architecture", "mockup"):
                    await resources.save_not_applicable(
                        board_id, "refinement", subject, kind, actor_id,
                        justification="The existing module needs no change to architecture or interface.",
                        source_channel="test",
                    )
                await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
                    board_id=board_id, entity_type=PolicyEntityType.REFINEMENT, subject_id=subject,
                    actor_id=actor_id, idempotency_key="refinement-evidence-fixture-" + subject,
                    request_digest=canonical_sha256({"fixture": subject}), changed_at=datetime.now(timezone.utc),
                )
    finally:
        await engine.dispose()

directory = lab / "refinement-policy-exact-gate"
directory.mkdir()
fixtures = {}
with serve(Path(sys.executable), directory, 1) as (api, _):
    control, = api("GET", "/boards")
    agent = api("POST", "/agents", {"name": "Refinement policy verification"}, expect=201)
    credential = agent["reveal_once_secret"]
    for label in ("preferred", "required"):
        board = api("POST", "/boards", {"name": "Refinement " + label}, expect=201)
        board_id = board["id"]
        api("POST", f"/agents/{agent['agent']['id']}/boards/{board_id}", expect=201)
        edits = {"mode": "blocking", "evidence_attestation": label, "receipt_content": "metadata_only"}
        policy = api("PATCH", f"/boards/{board_id}", {"settings": {"code_traceability": edits}})["settings"]["code_traceability"]
        assert edits.items() <= policy.items()
        fixtures[label] = {"board": board_id, "refinement": "test-refinement-" + label, "policy": policy}
    print("Saved both Board policies before restart", flush=True)

asyncio.run(seed(directory / "lite-home" / "data" / "pulse.db", fixtures))
observed = {}
with serve(Path(sys.executable), directory, 2) as (api, mcp_url):
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    with mcp_session(mcp_url, credential, bearer=True) as mcp:
        for label, item in fixtures.items():
            board, subject = item["board"], item["refinement"]
            required = label == "required"
            policy = api("GET", f"/boards/{board}")["settings"]["code_traceability"]
            assert policy == item["policy"]
            path = f"/refinements/{subject}"
            before = api("GET", path)
            assert before["status"] == "review"
            transitions = api("GET", f"/boards/{board}/allowed-transitions?entity_type=refinement&entity_id={subject}")
            edge, = [edge for edge in transitions["allowed_transitions"] if edge["to_status"] == "done"]
            guide = call_tool(mcp, "pulse_next", {
                "board_id": board, "target_type": "refinement", "target_id": subject,
            })
            gate, = [gate for gate in guide["gates"] if gate["id"] == f"refinement.done.{edge['gate']}"]
            assert guide["policy"]["code_traceability"] == policy
            result = {
                "policy_read_back_after_restart": policy,
                "rest_blocked_reason": edge["blocked_reason"], "mcp_gate_result": gate["result"],
                "mcp_gate_reason": gate["evaluation_reason"],
            }
            if required:
                assert edge["blocked_reason"].startswith(missing + ":")
                assert gate["result"] == "fail" and gate["evaluation_reason"] == edge["blocked_reason"]
                error = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
                    "board_id": board, "entity_ref": {"type": "refinement", "id": subject},
                    "action": "complete", "request_id": "installed-missing-evidence",
                    "expected_revision": guide["transition_revision"],
                }})
                assert error.get("isError") and error["structuredContent"]["error"]["details"]["reason"] == missing
                denied = api("POST", path + "/move", {"status": "done"}, expect=409)
                assert denied["detail"]["code"] == missing
                after = api("GET", path)
                assert (after["status"], after["version"]) == (before["status"], before["version"])
                result.update(rest_move_status=409, public_mcp_transition_blocked=True, stored_status=after["status"])
            else:
                assert not edge["blocked_reason"] and gate["result"] != "fail"
                done = api("POST", path + "/move", {"status": "done"})
                assert done["status"] == api("GET", path)["status"] == "done"
                result.update(rest_move_status=200, stored_status="done")
            observed[label] = result
            print(f"{label} yielded HTTP {result['rest_move_status']}", flush=True)

with wheel.open("rb") as stream:
    digest = file_digest(stream, "sha256").hexdigest()
(lab / "refinement-policy.json").write_text(json.dumps({
    "wheel_sha256": digest, "control_board_unchanged": True,
    "fixtures": "Two identical brownfield Refinements with absent attestations and resource not-applicable records.",
    "observed": observed,
}, indent=2) + "\n", encoding="utf-8")

