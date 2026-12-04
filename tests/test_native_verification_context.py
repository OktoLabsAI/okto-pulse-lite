"""Combined native population for AC-VER-18 context parity."""
from copy import deepcopy
import json
import os

import pytest
from sqlalchemy import select, update

import test_requirement_verification_read as reads
import test_architecture_classification_use_case as classification
from test_delivery_progress import command
from pulse_lite.adapters.sqlalchemy_models import Card, Spec, ArchitectureClassificationReceiptRow
from pulse_lite.adapters.sqlalchemy_delivery_evidence import CommunityDeliveryEvidenceStore
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.adapters.sqlalchemy_verification_currentness import CommunityVerificationCurrentnessStore
from core.application.use_cases.requirement_verification import (
    GetRequirementVerificationCommand, GetRequirementVerificationUseCase,
)
from core.domain.requirement_verification import requirement_verification_digest
from core.ports.verification_currentness import register_verification_currentness_store_factory

adopted_context = reads.adopted_context
classified_context = reads.classified_context


@pytest.mark.asyncio
@pytest.mark.parametrize("adopted_context", ["native_schema"], indirect=True)
async def test_inherited_br_promoted_ir_and_partial_work_remain_distinct(classified_context, tmp_path, monkeypatch):
    db = classified_context
    register_verification_currentness_store_factory(CommunityVerificationCurrentnessStore)
    await reads.seed(db)
    await reads.seed_plan(db)
    batch = await classification.batch_for(db, disposition="promote_to_ir")
    await classification.execute(db, batch)
    spec = await db.get(Spec, "spec", populate_existing=True)
    promoted = deepcopy(spec.integration_requirements)
    assert len(promoted) == 2
    promotion_receipts = list(await db.scalars(select(ArchitectureClassificationReceiptRow)))
    assert len(promotion_receipts) == 1
    rule = {
        "id": "br", "title": "Limit failed login attempts",
        "rule": "Five failures block access", "when": "Five failures", "then": "Block access",
        "linked_requirements": ["fr"],
        "verification": {"mode": "inherited", "required_profiles": ["functional"],
            "inheritance": [{
                "source": {"requirement_type": "functional_requirement", "requirement_id": "fr"},
                "source_digest": requirement_verification_digest("spec", "functional_requirement", spec.functional_requirements[0]),
                "criterion_ids": ["ac"], "covered_aspect": "Five failures and blocking",
            }]},
    }
    criteria = deepcopy(spec.acceptance_criteria)
    criteria[0]["linked_task_ids"] = ["implementation-card"]
    scenarios = deepcopy(spec.test_scenarios)
    scenarios[0]["title"] = "Observe blocking after five failures"
    for ir in promoted:
        ir.update(verification={"mode": "explicit", "required_profiles": ["integration"]},
                  linked_task_ids=["implementation-card"],
                  implementation_plan={"contributions": [
                      {"card_id": "implementation-card", "scope": "whole_requirement"}]})
        criteria.append({
            "id": "ac-" + ir["id"], "text": "Integration delivers the declared payload",
            "verification_profile": "integration", "linked_task_ids": ["implementation-card"],
            "requirement_links": [{"requirement_type": "integration_requirement", "requirement_id": ir["id"]}],
        })
        scenarios.append({
            "id": "ts-" + ir["id"], "title": "Observe integration",
            "scenario_type": "integration", "status": "ready",
            "given": "Consumer is available", "when": "Payload is delivered",
            "then": "Payload is accepted", "verification_method": "automated_test",
            "linked_criteria": ["ac-" + ir["id"]],
        })
    # Qualification/allocation is controlled input; IR scenarios remain unexecuted.
    # Promotion itself above uses the real coordinator.
    await db.execute(update(Spec).where(Spec.id == "spec").values(
        business_rules=[rule], integration_requirements=promoted, technical_requirements=[],
        api_contracts=[], decisions=[],
        acceptance_criteria=criteria, test_scenarios=scenarios, status="in_progress"))
    await db.execute(update(Card).where(Card.id == "implementation-card").values(status="in_progress"))
    for ir in promoted:
        db.add(Card(id="test-" + ir["id"], board_id="board", spec_id="spec",
                    title="Verify " + ir["title"], created_by="author", card_type="test",
                    status="not_started", archived=False, test_scenario_ids=["ts-" + ir["id"]]))
    await db.commit()
    card = await db.get(Card, "implementation-card", populate_existing=True)
    store = CommunityDeliveryEvidenceStore(db)
    progress = await store.record_card(command(
        board_id="board", spec_id="spec", card_id="implementation-card",
        expected_card_version=card.policy_version, expected_spec_edition=spec.edition,
        justification="Failed-attempt counter implemented; blocking and integration remain",
    ), actor_id="executor", actor_kind="agent")
    await db.commit()
    proof = await add_authenticated_partial_coverage(db, store, tmp_path)
    await db.close()

    who = reads.actor(planning=True)
    async with CommunityUnitOfWork(db, actor=who) as uow:
        plan = await GetRequirementVerificationUseCase().execute(
            GetRequirementVerificationCommand("board", "spec", limit=25), actor=who, uow=uow)
    rows = {(item["requirement_type"], item["requirement_id"]): item for item in plan["items"]}
    inherited = rows[("business_rule", "br")]
    assert inherited["qualification_resolved"]
    assert inherited["criteria_paths"][0]["criterion_id"] == "ac"
    assert any(step["requirement_id"] == "fr" for step in inherited["criteria_paths"][0]["path"])
    assert inherited["implementation_contributions"][0]["origin"] == "inherited"
    assert inherited["implementation_contributions"][0]["card_id"] == "implementation-card"
    for ir in promoted:
        assert rows[("integration_requirement", ir["id"])]["qualification_resolved"]
        assert rows[("integration_requirement", ir["id"])]["verification_work_complete"]
    assert plan["verification_work_complete"]
    assert not plan["delivery_evaluated"]
    delivery = await store.projection("board", "spec")
    assert not delivery["allowed"]
    covered = [row for row in delivery["rows"] if row["obligation"]["binding"]["obligation_ref"] in {"fr:fr", "br:br", "ac:ac"}]
    assert len(covered) == 3
    assert all(row["test_ids"] == (proof["id"],) and row["test_satisfied"]
               and row["implementation_satisfied"] for row in covered)
    assert all(not row["test_ids"] for row in delivery["rows"] if row not in covered)
    progress_rows = next(item for item in delivery["per_card"] if item["card_id"] == "implementation-card")["progress"]["items"]
    assert progress_rows[0]["id"] == progress["id"]
    assert progress_rows[0]["actor_id"] == "executor"
    persisted = await db.get(Spec, "spec", populate_existing=True)
    assert persisted.integration_requirements == promoted
    assert persisted.test_scenarios[0]["status"] == "passed"
    resume = await compare_transports(db, monkeypatch, plan, delivery, tmp_path)
    assert resume["tests"]["items"][0]["current_verified_run"]
    assert resume["tests"]["items"][0]["actor_id"] == "agent-1"
    assert resume["implementation_proofs"]["items"][0]["actor_id"] == "agent-1"
    assert resume["implementation_proofs"]["items"][0]["executions"][0]["source_ref"] == "source-main"
    # Payload shared with frontend rendering tests.
    (tmp_path / "native-context.json").write_text(json.dumps({
        "plan": plan, "delivery": delivery, "promoted": promoted, "resume": resume,
    }, indent=2, default=str), encoding="utf-8")


def assert_resume_parity(native, rest):
    identity = {"board_id": "board", "spec_id": "spec"}
    card = {"card_id": "implementation-card"}
    evidence_path = "/api/v1/boards/board/specs/spec/delivery-evidence"
    test_card_ids = sorted({
        card_id
        for item in native["verification_plan"]["items"]
        for card_id in item["test_card_ids"]
    })

    assert native["follow_up"] == {
        "targets": {"tool": "okto_pulse_list_implementation_targets", "board_id": "board",
                    **card, "lifecycle_status": "active", "limit": 50},
        "ledger": {"tool": "okto_pulse_get_delivery_evidence", **identity, **card, "view": "ledger"},
        "progress": {"tool": "okto_pulse_get_delivery_evidence", **identity, **card, "view": "progress"},
        "spec_rollup": {"tool": "okto_pulse_get_delivery_evidence", **identity},
        "test_card_ledgers": [
            {"tool": "okto_pulse_get_delivery_evidence", **identity, "card_id": card_id, "view": "ledger"}
            for card_id in test_card_ids
        ],
        "transition_gates": {"tool": "okto_pulse_get_task_context", "board_id": "board",
                             **card, "profile": "full", "context_scope": "gate"},
    }
    assert rest["follow_up"] == {
        "targets": {"method": "GET", "path": "/api/v1/boards/board/implementation-targets"
                    "?card_id=implementation-card&lifecycle_status=active&limit=50"},
        "ledger": {"method": "GET", "path": evidence_path + "?card_id=implementation-card&view=ledger"},
        "progress": {"method": "GET", "path": evidence_path + "?card_id=implementation-card&view=progress"},
        "spec_rollup": {"method": "GET", "path": evidence_path},
        "test_card_ledgers": [
            {"method": "GET", "path": evidence_path + f"?card_id={card_id}&view=ledger"}
            for card_id in test_card_ids
        ],
        "transition_gates": {"tool": "pulse_read", "arguments": {
            "board_id": "board", "target_type": "card", "target_id": "implementation-card",
            "profile": "context", "context": {"profile": "full", "context_scope": "gate"},
        }},
    }
    assert {**native, "follow_up": rest["follow_up"]} == rest


async def compare_transports(db, monkeypatch, plan, delivery, tmp_path):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    import httpx
    from fastmcp import Client
    import test_architecture_classification_transports as transports
    from pulse_lite.api import code_traceability as api
    from pulse_lite.adapters.mcp_host import CommunityMcpHostProvider
    from pulse_lite.inbound.rest_adapter import RESTAdapterContract
    from core.mcp import server
    from core.mcp.catalog import CoreMcpCatalog
    from core.mcp.code_traceability_tools import register_code_traceability_tools
    from core.ports.authentication import Principal
    from core.ports.permission_policy import PermissionSet, set_permission_flag
    from core.application.use_cases.base import ActorContext
    from core.ports.mcp_resources import StaticMcpResourceCatalog, freeze_mcp_resource_catalog

    who = reads.actor(planning=True)
    flags = who.permissions.flags
    set_permission_flag(flags, "code_traceability.evidence.read", True)
    set_permission_flag(flags, "board.read", True)
    if os.environ.get("PULSE_NATIVE_BROWSER_TEST") == "1":
        set_permission_flag(flags, "spec.tests.execute", True)
        set_permission_flag(flags, "spec.tests.update_status", True)
    who = ActorContext("author", "rest", actor_kind="human", board_id="board", realm_id="local", permissions=PermissionSet(flags))
    from core.application.use_cases.authorization import decide_authorization
    from core.application.use_cases.authorization import PermissionRequirement
    decision = decide_authorization(who, PermissionRequirement("code_traceability.evidence.read"), permissions=who.permissions)
    assert decision.allowed, decision.reason
    if os.environ.get("PULSE_NATIVE_BROWSER_TEST") == "1":
        write_decision = decide_authorization(who, PermissionRequirement("spec.tests.execute"), permissions=who.permissions)
        assert write_decision.allowed, write_decision.reason
    app, factory = transports.application(db)
    app.include_router(api.router)
    app.dependency_overrides[api.require_principal] = lambda: Principal(subject="author", realm_id="local")
    monkeypatch.setattr(api, "_actor", lambda *args: who)
    monkeypatch.setattr(RESTAdapterContract, "actor", staticmethod(lambda *args, **kwargs: who))
    transports.mcp_factory(monkeypatch, factory)
    context = SimpleNamespace(agent_id="author", agent_name="New reader session",
                              realm_id="local", board_id="board", permissions=who.permissions)
    monkeypatch.setattr(server, "_get_agent_ctx", AsyncMock(return_value=context))

    @asynccontextmanager
    async def scope(**kwargs):
        async with factory() as session, CommunityUnitOfWork(session, actor=kwargs["actor"]) as uow:
            yield uow

    async def agent(board_id):
        assert board_id == "board"
        return context

    catalog = CoreMcpCatalog(name="combined-context", version="0.4.0")
    catalog.tool()(server.okto_pulse_get_requirement_verification.fn)
    register_code_traceability_tools(catalog, get_board_agent=agent, get_uow=lambda: scope,
                                    get_settings=SimpleNamespace)
    frozen = freeze_mcp_resource_catalog(StaticMcpResourceCatalog("combined-context", (), precedence=1))
    host = CommunityMcpHostProvider().materialize_catalog(
        catalog, resource_catalog=frozen, projection_identity=frozen.identity)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as rest, Client(host) as mcp:
        response = await rest.get("/api/v1/boards/board/specs/spec/requirement-verification")
        assert response.status_code == 200, response.text
        result = await mcp.call_tool("okto_pulse_get_requirement_verification",
                                    {"board_id": "board", "spec_id": "spec"})
        assert result.structured_content["data"] == {"success": True, **response.json()}
        assert response.json() == json.loads(json.dumps(plan, default=str))
        for view in ("rollup", "resume"):
            query = {"view": "resume", "card_id": "implementation-card"} if view == "resume" else {}
            response = await rest.get("/boards/board/specs/spec/delivery-evidence", params=query)
            assert response.status_code == 200, response.text
            result = await mcp.call_tool("okto_pulse_get_delivery_evidence", {
                "board_id": "board", "spec_id": "spec", **query})
            body = json.loads(result.content[0].text)
            assert not result.is_error, body
            if view == "rollup":
                assert body["data"] == response.json()
                assert response.json() == json.loads(json.dumps(delivery, default=str))
            else:
                resume = response.json()
                assert_resume_parity(body["data"], resume)
                assert resume["latest_checkpoint"]["actor_id"] == "executor"
                assert not resume["actions"]["record_progress"]
    if os.environ.get("PULSE_NATIVE_BROWSER_TEST") == "1":
        from core import get_settings
        from pulse_lite.adapters.readiness_projection_worker import ReadinessProjectionProcessor
        from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, PermissionPreset
        from pulse_lite.adapters.worker_runners import TrackedBlockingExecution
        from pulse_lite.api.boards import router as boards_router

        app.include_router(boards_router, prefix="/boards")
        monkeypatch.setattr(get_settings(), "guideline_policy_cursor_signing_key",
                            "native-browser-test-cursor-signing-key")
        db.add(PermissionPreset(id="native-readiness-review", name="Native readiness review", owner_id="author",
                                flags=flags))
        db.add(Agent(id="author", name="Native readiness reviewer", created_by="author",
                     api_key="unused-native-browser-marker", api_key_hash="unused-native-browser-hash",
                     preset_id="native-readiness-review", permission_flags={}))
        db.add(AgentBoard(id="native-readiness-grant", agent_id="author", board_id="board", granted_by="author"))
        await db.commit()
        worker = ReadinessProjectionProcessor(
            db.bind, TrackedBlockingExecution(), maintenance_enabled=False,
            evidence_root=tmp_path / "partial-proof",
        )

        async def publish():
            for _ in range(10):
                if not await worker.store.eligible_pending_count():
                    return
                await worker.process_once()
            raise AssertionError("Disposable readiness queue did not drain")

        projection_path = "/boards/board/specs/spec/delivery-readiness-projection"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as rest, Client(host) as mcp:
            async def readiness():
                response = await rest.get(projection_path, params={"unit_limit": 20})
                assert response.status_code == 200, response.text
                native = await mcp.call_tool("okto_pulse_get_persisted_delivery_readiness",
                                             {"board_id": "board", "spec_id": "spec", "unit_limit": 20})
                body = json.loads(native.content[0].text)
                assert not native.is_error, body
                assert response.json() == body["data"]
                result = response.json()
                assert result["projection"]["freshness"] == "current"
                return result

            await publish()
            before = await readiness()
            await verify_native_browser(app, tmp_path)
            recorded = json.loads((tmp_path / "browser-write.json").read_text(encoding="utf-8"))
            replay = await rest.post(recorded["path"], json=recorded["payload"])
            assert replay.status_code == 200, replay.text
            assert replay.json() == {**recorded["response"], "replayed": True}
            response = await rest.get("/boards/board/specs/spec/delivery-evidence")
            result = await mcp.call_tool("okto_pulse_get_delivery_evidence", {"board_id": "board", "spec_id": "spec"})
            current = response.json()
            assert current == json.loads(result.content[0].text)["data"]
            assert not current["allowed"]
            assert any(row["id"] == recorded["response"]["id"] for row in current["tests"])
            await publish()
            after = await readiness()
            before_summary = next(row for row in before["summaries"] if row["card_id"] is None)
            after_summary = next(row for row in after["summaries"] if row["card_id"] is None)
            for field in ("implementation", "verification", "population_known", "evaluation_complete"):
                assert after_summary[field] == before_summary[field]
            assert after_summary["context"]["delivery_gate"] == before_summary["context"]["delivery_gate"]
            assert after_summary["context"]["delivery_gate"]["status"] == "blocked"
            assert after["projection"]["generation_id"] != before["projection"]["generation_id"]
            assert after["projection"]["source_revision"] > before["projection"]["source_revision"]
        from pulse_lite.adapters.sqlalchemy_models import CardDeliveryEvidenceRecordRow
        async with factory() as verified:
            saved = await verified.get(CardDeliveryEvidenceRecordRow, recorded["response"]["id"])
            assert (saved.actor_id, saved.actor_kind, saved.kind, saved.card_id) == ("author", "human", "test", "test-card")
            records = list(await verified.scalars(select(CardDeliveryEvidenceRecordRow)))
            assert len(records) == 4  # checkpoint, implementation, original test, browser association
        (tmp_path / "browser-native-proof.json").write_text(json.dumps({
            "before": before["projection"],
            "after": after["projection"],
            "spec_metrics": {key: after_summary[key] for key in ("implementation", "verification")},
            "delivery_gate": after_summary["context"]["delivery_gate"]["status"],
            "records": len(records),
            "association": {"actor_id": saved.actor_id, "actor_kind": saved.actor_kind, "card_id": saved.card_id},
            "replayed": replay.json()["replayed"],
        }, indent=2) + "\n", encoding="utf-8")

    return resume


async def add_authenticated_partial_coverage(db, store, tmp_path):
    from dataclasses import replace
    from datetime import datetime, timezone
    from test_code_traceability_persistence import _attestation_bundle
    from core.domain.code_traceability import code_investigation_observation_sha256_v2
    from pulse_lite.adapters.sqlalchemy_code_traceability import CommunitySqlAlchemyCodeInvestigationStore
    from pulse_lite.adapters.sqlalchemy_models import ImplementationTargetRow, ImplementationTargetExecutionRecordRow
    from pulse_lite.adapters.test_evidence import (
        CommunityEvidenceLedger, CommunityTestVerificationReportIssuer, CommunityTestEvidenceWriteVerifier,
    )
    from core.ports.test_evidence import TestVerificationReportRequest, register_test_evidence_write_verifier
    from core.services.test_scenario_lifecycle import compute_test_scenario_semantic_sha256
    from verification_report_fixtures import report, bind_report_sources
    import test_delivery_evidence_integration as evidence

    now = datetime.now(timezone.utc)
    opened, consumed, receipt, head, workspace = _attestation_bundle(now, subject_id="implementation-card")
    workspace = replace(workspace, declared_revision="a" * 40)
    request = replace(consumed, board_id="board")
    observation = code_investigation_observation_sha256_v2(
        source_ref=receipt.source_ref, selector_scope_digest=receipt.selector_scope_digest,
        delivery_context=receipt.delivery_context, outcome=receipt.contextual_outcome,
        capabilities=receipt.capabilities, source_identity_digest=receipt.source_identity_digest,
        declared_revision=workspace.declared_revision, workspace_state=workspace, omission_manifest=())
    receipt = replace(receipt, board_id="board", declared_revision="a" * 40,
                      workspace_state=workspace, observation_sha256=observation)
    investigation = CommunitySqlAlchemyCodeInvestigationStore(db)
    await investigation.create_request(replace(opened, board_id="board"))
    await investigation.consume_request_append_receipt_and_advance_head(
        request=request, receipt=receipt, head=replace(head, board_id="board"), expected_head_revision=None)
    db.add(ImplementationTargetRow(
        id="target", board_id="board", card_id="implementation-card", source_ref=receipt.source_ref,
        selector_kind="file", relative_path_hint="src/file.py", role="modify", intent="Deliver",
        required=True, source_spec_version=1, lifecycle_status="active", revision=1,
        created_by="agent-1", created_at=now, updated_at=now))
    await db.flush()
    db.add(ImplementationTargetExecutionRecordRow(
        id="execution", board_id="board", card_id="implementation-card", target_id="target",
        target_revision=1, result_investigation_receipt_id=receipt.id, source_ref=receipt.source_ref,
        disposition="touched", result_declared_revision="a" * 40,
        result_workspace_state_id=workspace.workspace_state_id, actual_relative_path="src/file.py",
        justification="Blocking implementation", submitted_by="agent-1", received_at=now,
        payload_sha256="b" * 64, idempotency_key="execution"))
    spec = await db.get(Spec, "spec", populate_existing=True)
    scenarios = deepcopy(spec.test_scenarios)
    scenarios[0]["verification_method"] = "demonstration"
    digest = compute_test_scenario_semantic_sha256(
        board_id="board", spec_id="spec", scenario=scenarios[0], acceptance_criteria=spec.acceptance_criteria)
    await db.execute(update(Spec).where(Spec.id == "spec").values(test_scenarios=scenarios))
    await db.commit()
    context = await evidence.reserve_verification(
        db, "ts", board_id="board", spec_id="spec", actor_id="agent-1",
    )
    value = report("demonstration")
    await bind_report_sources(db, value)
    value["observed_at"] = datetime.now(timezone.utc).isoformat()
    value["result"] = "passed"
    value["observations"] = [{
        **value["observations"][0], "criterion_id": "ac", "outcome": "passed",
        "expected": "Five failures block access", "observed": "Access blocked after five failures",
    }]
    native = CommunityEvidenceLedger(evidence_root=tmp_path / "partial-proof")
    issued = await CommunityTestVerificationReportIssuer(ledger=native).admit(TestVerificationReportRequest(
        board_id="board", spec_id="spec", scenario_id="ts", scenario_sha256=digest,
        actor_id="agent-1", report=value, verification_context=context))
    register_test_evidence_write_verifier(CommunityTestEvidenceWriteVerifier(ledger=native))
    await evidence.publish_verification(
        db, dict(issued.evidence), "passed", spec_id="spec", actor_id="agent-1",
    )
    await db.execute(update(Card).where(Card.id.in_(["implementation-card", "test-card"])).values(status="done"))
    await db.commit()
    shared = dict(board_id="board", spec_id="spec", expected_spec_edition=spec.edition,
                  obligation_refs=["fr:fr", "br:br", "ac:ac"])
    implementation = await evidence.record(store, evidence.command(
        card_id="implementation-card", **shared))
    proof = await evidence.record(store, evidence.command(
        "test", card_id="test-card", scenario_id="ts", implementation_ids=[implementation["id"]], **shared))
    await db.commit()
    return proof


async def verify_native_browser(app, tmp_path):
    """Own both disposable listeners; no access to a running user instance."""
    import asyncio
    from pathlib import Path
    import socket
    import uvicorn

    frontend = Path(__file__).resolve().parents[1] / "frontend"
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off"))
    serving = asyncio.create_task(server.serve(sockets=[listener]))
    process = None
    try:
        for _ in range(100):
            if server.started:
                break
            if serving.done():
                await serving
                raise AssertionError("Disposable REST listener exited before startup")
            await asyncio.sleep(0.05)
        assert server.started
        env = dict(os.environ, CI="1", PULSE_NATIVE_DELIVERY_BACKEND=f"http://127.0.0.1:{port}",
                   PULSE_NATIVE_BROWSER_RESULT=str(tmp_path / "browser-write.json"),
                   PLAYWRIGHT_JUNIT_OUTPUT_FILE=str(tmp_path / "browser.xml"))
        process = await asyncio.create_subprocess_exec(
            "node", "node_modules/@playwright/test/cli.js", "test",
            "--config=playwright.architecture.config.ts", "delivery-evidence.spec.ts",
            "--retries=0", "--reporter=list,junit", "--output=" + str(tmp_path / "browser"),
            cwd=frontend, env=env, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await asyncio.wait_for(process.communicate(), timeout=150)
        (tmp_path / "browser.log").write_bytes(output)
        assert process.returncode == 0, output.decode("utf-8", errors="replace")
    finally:
        if process is not None and process.returncode is None:
            process.terminate()
            await process.wait()
        server.should_exit = True
        await asyncio.wait_for(serving, timeout=10)
        listener.close()
