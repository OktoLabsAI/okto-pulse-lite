"""Exercise three persisted receipt controls on cited Refinement Code Evidence."""

import asyncio
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic, sleep
from uuid import uuid4

ROOT = Path.cwd()
LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from core.domain.enums import RefinementStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from pulse_lite.adapters.sqlalchemy_models import Ideation, Refinement
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment

ACTOR = "local-user"
POLICY = {"mode": "blocking", "evidence_attestation": "required", "receipt_content": "metadata_only",
          "minimum_trust": "single_attestation", "observed_state_policy": "allow_dirty_attestation",
          "preflight_freshness_seconds": 3600}
TRIALS = {
    "freshness": ("preflight_freshness_seconds", 60, "code_investigation_receipt_expired"),
    "trust": ("minimum_trust", "corroborated", "code_investigation_trust_insufficient"),
    "workspace": ("observed_state_policy", "require_committed_attestation", "code_investigation_unavailable"),
}


async def seed(database, home, cases):
    assert database.is_file() and database.resolve().is_relative_to(home.resolve())
    engine = create_async_engine(f"sqlite+aiosqlite:///{database.as_posix()}")
    factory = async_sessionmaker(engine, expire_on_commit=False, sync_session_class=CommunitySemanticSession,
                                 info={"realm_scope": RealmScope.local()})
    try:
        async with factory.begin() as db:
            for case in cases.values():
                board, subject = case["board"], case["subject"]
                idea = f"{subject}-idea"
                db.add(Ideation(id=idea, board_id=board, title="Source idea", status="done", created_by=ACTOR))
                await db.flush()
                db.add(Refinement(id=subject, board_id=board, ideation_id=idea, title="Refine a source module",
                                  status=RefinementStatus.DRAFT, created_by=ACTOR, delivery_context="brownfield",
                                  in_scope=["Extend the existing module"], analysis="The module shapes the Refinement."))
                await db.flush()
                resources = CommunitySqlAlchemyResourceGateAdapter(db)
                for kind in ("architecture", "mockup"):
                    await resources.save_not_applicable(board, "refinement", subject, kind, ACTOR,
                                                        justification="The source-only fixture needs no design resources.",
                                                        source_channel="test")
                await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
                    board_id=board, entity_type=PolicyEntityType.REFINEMENT, subject_id=subject, actor_id=ACTOR,
                    idempotency_key=f"seed-{subject}", request_digest=canonical_sha256({"fixture": subject}),
                    changed_at=datetime.now(timezone.utc),
                )
    finally:
        await engine.dispose()


def attach(api, label, case, credential):
    board, subject = case["board"], case["subject"]
    headers = {"Authorization": f"Bearer {credential}"}
    path = f"/refinements/{subject}"
    draft = api("GET", path)
    assert draft["status"] == "draft"
    requests = f"/boards/{board}/code-investigations"
    opening = api("POST", requests, {"subject_type": "refinement", "subject_id": subject,
                                   "expected_subject_version": draft["version"], "idempotency_key": f"start-{label}"},
                  expect=201, headers=headers)
    revision = f"fixture-{label}"
    workspace = f"known-worktree-{label}"
    captured = api("POST", f"{requests}/{opening['request']['id']}/receipts", {
        "contract_version": 2, "challenge_token": opening["challenge_token"], "outcome": "evidence_applicable",
        "capabilities": opening["request"]["required_capabilities"], "declared_revision": revision,
        "source_identity_digest": "a" * 64,
        "workspace_state": {"workspace_state_id": workspace, "declared_dirty": True,
                            "reproducibility_claim": "worktree_snapshot", "fingerprint_algorithm": "sha256",
                            "manifest_digest": sha256(revision.encode()).hexdigest(), "manifest_entry_count": 1},
        "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
        "observed_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": f"capture-{label}",
    }, expect=201, headers=headers)["receipt"]
    receipt_time = monotonic()
    item = api("POST", f"/boards/{board}/code-evidence", {
        "contract_version": 2, "investigation_receipt_id": captured["id"],
        "parent_type": "refinement", "parent_id": subject, "evidence_type": "structure",
        "claim": "The current module implements this behavior.", "source_role": "current_implementation",
        "relevance_summary": "This module is within the Refinement scope.",
        "scope_relation": "The current module is the starting state.",
        "source_origin": "Preexisting worktree observed by the fixture agent.",
        "selector": {"kind": "file", "relative_path": "src/module.py"},
        "declared_source_content_sha256": "b" * 64, "idempotency_key": f"evidence-{label}",
        "baseline_provenance": {"presence": "preexisting_worktree", "workspace_state_id": workspace,
                                "provenance_note": "The module was present before the Refinement."},
    }, expect=201, headers=headers)["evidence"]
    assert item["investigation_receipt_id"] == captured["id"]
    amended = api("PATCH", path, {"analysis": f"The module shapes the Refinement. evidence:{item['id']}"})
    assert amended["version"] == draft["version"]
    assert api("POST", path + "/move", {"status": "review"})["status"] == "review"
    return captured, item, receipt_time


def inspect(api, mcp, case, policy, blocker=None):
    board, subject = case["board"], case["subject"]
    assert api("GET", f"/boards/{board}")["settings"]["code_traceability"] == policy
    subject_path = f"/refinements/{subject}"
    before = api("GET", subject_path)
    edge, = [row for row in api("GET", f"/boards/{board}/allowed-transitions?entity_type=refinement&entity_id={subject}")
             ["allowed_transitions"] if row["to_status"] == "done"]
    guide = call_tool(mcp, "pulse_next", {"board_id": board, "target_type": "refinement", "target_id": subject})
    gate, = [row for row in guide["gates"] if row["id"] == f"refinement.done.{edge['gate']}"]
    assert guide["policy"]["code_traceability"] == policy
    assert gate["result"] == ("fail" if blocker else "pass"), (blocker, gate)
    result = {"policy": policy, "rest_preview": edge, "mcp_gate": gate, "before": before}
    if blocker:
        assert edge["blocked_reason"] == gate["evaluation_reason"] and edge["blocked_reason"].startswith(blocker + ":")
        denial = api("POST", subject_path + "/move", {"status": "done"}, expect=409)["detail"]
        assert denial["code"] == blocker, denial
        public = mcp.rpc("tools/call", {"name": "pulse_transition", "arguments": {
            "board_id": board, "entity_ref": {"type": "refinement", "id": subject}, "action": "complete",
            "request_id": str(uuid4()), "expected_revision": guide["transition_revision"],
        }})
        assert public.get("isError") and public["structuredContent"]["error"]["details"]["reason"] == blocker, public
        result.update(rest_http=409, rest_error=denial, mcp_error=public["structuredContent"]["error"])
    else:
        assert edge["blocked_reason"] is None
    after = api("GET", subject_path)
    assert after == before and before["status"] == "review"
    result["after"] = after
    return result


def run(label):
    folder = LAB / label
    folder.mkdir(exist_ok=False)
    package = json.loads((ROOT / "inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())["wheel"]
    python = Path(sys.executable)
    provenance = verify_installed_wheel(ROOT / "dist" / Path(package["path"]).name, ROOT, python)
    assert provenance["wheel_sha256"] == package["sha256"]
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "PYTHONPATH"):
        os.environ.pop(key, None)
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    cases = {}
    with serve(python, folder, 1) as (api, _):
        control, = api("GET", "/boards")
        agent = api("POST", "/agents", {"name": "Refinement policy verifier"}, expect=201)
        credential = agent["reveal_once_secret"]
        for name in TRIALS:
            board = api("POST", "/boards", {"name": f"Refinement fixture {name}"}, expect=201)["id"]
            api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
            settings = api("PATCH", f"/boards/{board}", {"settings": {"code_traceability": POLICY}})["settings"]
            policy = settings["code_traceability"]
            assert POLICY.items() <= policy.items()
            cases[name] = {"board": board, "subject": f"refinement-policy-{name}", "relaxed": policy}
    home = folder / "lite-home"
    asyncio.run(seed(home / "data/pulse.db", home, cases))
    print("Seeded three disposable Refinements.", flush=True)
    with serve(python, folder, 2) as (api, mcp_url):
        with mcp_session(mcp_url, credential, bearer=True) as mcp:
            for name, case in cases.items():
                receipt, evidence, received_at = attach(api, name, case, credential)
                print(f"Stored and cited Code Evidence for {name}.", flush=True)
                case.update(receipt=receipt, evidence=evidence, captured=received_at)
                case["initial"] = inspect(api, mcp, case, case["relaxed"])
                field, value, _ = TRIALS[name]
                case["strict"] = {**case["relaxed"], field: value}
                observed = api("PATCH", f"/boards/{case['board']}", {"settings": {"code_traceability": case["strict"]}})
                assert observed["settings"]["code_traceability"] == case["strict"]
    with serve(python, folder, 3) as (api, mcp_url):
        age = 65 - (monotonic() - cases["freshness"]["captured"])
        if age > 0:
            sleep(age)
        assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
        with mcp_session(mcp_url, credential, bearer=True) as mcp:
            for name, case in cases.items():
                _, _, blocker = TRIALS[name]
                case["blocked"] = inspect(api, mcp, case, case["strict"], blocker=blocker)
                patch = api("PATCH", f"/boards/{case['board']}", {"settings": {"code_traceability": case["relaxed"]}})
                assert patch["settings"]["code_traceability"] == case["relaxed"]
                case["restored"] = inspect(api, mcp, case, case["relaxed"])
                endpoint = f"/refinements/{case['subject']}/move"
                assert api("POST", endpoint, {"status": "done"})["status"] == "done"
                case["completed"] = api("GET", endpoint.removesuffix("/move"))
                assert case["completed"]["status"] == "done"
                case["receipt_age_seconds"] = monotonic() - case.pop("captured")
                print(f"{name}: {blocker}, then Done after restoring the Board policy.", flush=True)
    (folder / "observed.json").write_text(json.dumps({"wheel": package, "original_stores_used": False,
                                                    "control_board_unchanged": True, "trials": cases},
                                                   indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run(sys.argv[1])
