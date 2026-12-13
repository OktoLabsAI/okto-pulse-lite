import asyncio
from types import SimpleNamespace

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.application.use_cases.boards_crud import UpdateBoardCommand, UpdateBoardUseCase
from core.kg.interfaces.graph_errors import GraphLockContention
from core.kg.interfaces.graph_runtime_store import GraphRuntimeObservationState
from core.domain.spec_qualitative_assessment import spec_qualitative_thresholds
from core.models.schemas import BoardSettings, BoardUpdate, GuidelineCreate
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from core.services.application_kg import get_current_provider_registry
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Agent, AgentBoard, Board, ChecklistBindingRow, LiteMutationReceiptRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.design_systems import router as design_system_router
from pulse_lite.auth import LOCAL_OPERATOR_ID, LocalAuthProvider
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import local_mcp_actor, resolve_granted_board


@pytest.mark.asyncio
async def test_project_save_is_atomic_and_shares_native_board_state(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'projects.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(runtime.session_factory, settings=settings)
    registry = get_current_provider_registry()
    native_bootstrap = registry.graph_schema_manager.ensure_bootstrapped
    attempts = []
    fail_next = False

    async def observe_bootstrap(board_id):
        nonlocal fail_next
        attempts.append(board_id)
        if fail_next:
            fail_next = False
            raise GraphLockContention("test contention")
        await native_bootstrap(board_id)

    monkeypatch.setattr(registry.graph_schema_manager, "ensure_bootstrapped", observe_bootstrap)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    owner = ActorContext(LOCAL_OPERATOR_ID, "rest", actor_kind="human", realm_id="local")
    agent = local_mcp_actor(Principal(
        "creator", realm_id="local", actor_kind="agent", claims={"agent_name": "Executor"},
    ))
    legacy_flags = {"board": {"admin": {"create": False, "edit": False}}}

    async def resolve_global():
        return agent

    async def authorize(board_id):
        async with uows(actor=agent) as uow:
            return await resolve_granted_board(uow, agent, board_id)

    app = FastAPI()
    app.include_router(design_system_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=uows)
    principal = await LocalAuthProvider().authenticate(None)
    app.dependency_overrides[get_current_principal] = lambda: principal

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add_all([
                Agent(id="creator", name="Executor", created_by=owner.actor_id, api_key="test-marker", api_key_hash="test-hash",
                      permission_flags=legacy_flags),
                Board(id="foreign", name="Another owner's project", owner_id="someone", realm_id="local"),
            ])
            await session.flush()
            session.add(AgentBoard(board_id="foreign", agent_id="creator", granted_by="someone"))

        async with uows(actor=owner) as uow:
            design_payload = {"content": "Prefer accessible prompts.", "tokens": {"color": {"accent": "#154d61"}}}
            design = await uow.services.design_systems.create_design_system(
                owner.actor_id, title="House design", payload=design_payload,
            )
            guideline = await uow.services.guidelines.create_guideline(owner.actor_id, GuidelineCreate(
                title="Accessibility", content="Provide an accessible name for each control.", scope="global",
            ))
            guideline_id = guideline.id
            head = await uow.services.guidelines.policy_persistence().get_head(guideline_id=guideline_id)
            await uow.commit()

        host = build_lite_mcp_host(authorize, lambda actor: uows(actor=actor), resolve_global_actor=resolve_global)
        async with (
            Client(host) as client,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest,
        ):
            async def call(name="pulse_project_save", *, error=None, **params):
                reply = await client.call_tool_mcp(name, params)
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            creation = {"request_id": "create", "patch": {
                "name": "Project", "description": "Retained description",
                "gate_policy": {"require_task_validation": False, "min_spec_planning_completeness": 86},
                "design_system": design.id,
                "guidelines": [{
                    "action": "bind", "guideline_id": guideline_id, "revision_id": head.revision_id,
                    "priority": 1, "enforcement": "advisory", "minimum_confidence": 70,
                }],
            }}
            created, duplicate = await asyncio.gather(call(**creation), call(**creation))
            assert created == duplicate
            board_id = created["board"]["id"]
            assert attempts == [board_id]
            assert registry.graph_runtime_store.graph_state(board_id).normalized_state is (
                GraphRuntimeObservationState.PRESENT_READABLE_CANDIDATE
            )
            assert await call(**creation) == created
            assert attempts == [board_id]
            assert created["board"]["owner_id"] == owner.actor_id
            assert not created["effective_policy"]["require_task_validation"]
            assert created["effective_policy"]["min_spec_planning_completeness"] == 86
            assert created["effective_policy"]["min_spec_confidence"] == 90
            assert created["effective_policy"]["max_spec_ambiguity"] == 7
            assert "guidelines" in created["changed_fields"]
            assert (await call(**{**creation, "patch": {"name": "Reused"}}, error="CONFLICT"))["reason"] == "request_id_reused"

            async def read():
                return await call("pulse_read", board_id=board_id, target_type="board", profile="project")

            initial = await read()
            assert initial["revision"] == created["revision"]
            context = (await call("pulse_read", board_id=board_id, target_type="context"))["result"]
            assert context["design_system"]["effective"]["design_system_id"] == design.id
            assert context["effective_guidelines"][0]["id"] == guideline_id
            rule = await call("pulse_read", board_id=board_id, target_type="guideline", target_id=guideline_id)
            assert rule["result"]["content"] == "Provide an accessible name for each control."
            assert rule["revision"] == context["effective_guidelines"][0]["content_ref"]
            assert rule["result"]["content_sha256"] == context["effective_guidelines"][0]["content_sha256"]
            await call("pulse_read", board_id=board_id, target_type="guideline", target_id="missing", error="NOT_FOUND")
            for kind in ("guideline", "mention", "activity"):
                listing = await call("pulse_list", board_id=board_id, entity_type=kind, limit=2)
                assert listing["entity_type"] == kind and len(listing["items"]) <= 2
            topic = dict(board_id=board_id, kind="topic", request_id="topic-1", patch={"name": "Product"})
            saved = await call("pulse_discovery_save", **topic)
            assert saved["entity"]["board_id"] == board_id
            assert saved == await call("pulse_discovery_save", **topic)
            await call("pulse_discovery_save", **dict(topic, patch={"name": "Other"}), error="CONFLICT")
            diagram = await call("pulse_resource_save", board_id=board_id, resource_type="diagram_preview",
                                 request_id="diagram-check", mermaid="flowchart LR\n A --> B")
            assert diagram["result"]["valid"], diagram
            catalog_read = {"board_id": board_id, "target_type": "design_system", "target_id": design.id}
            full = await call("pulse_read", **catalog_read)
            assert full["result"]["payload"] == design_payload
            assert full["revision"] == full["result"]["version"] == 1
            assert full["provenance"] == [{"type": "design_system", "id": design.id}]
            design_path = f"/design-systems/{design.id}"
            native_detail = await rest.get(design_path, params={"board_id": board_id})
            assert native_detail.status_code == 200, native_detail.text
            assert native_detail.json() == full["result"]
            summary = await call("pulse_read", **catalog_read, profile="summary")
            assert summary["result"]["payload_available"] is True and "payload" not in summary["result"]
            for profile in ("detail", "legacy"):
                item = await call("pulse_read", **catalog_read, profile=profile)
                assert item["result"] == {**full["result"], "profile": profile}
            await call("pulse_read", **catalog_read, limit=1, error="VALIDATION_ERROR")
            await call("pulse_read", **{**catalog_read, "board_id": "foreign"}, error="NOT_FOUND")

            query = dict(board_id=board_id, target_type="board", target_id=board_id)
            material = (await call("pulse_next", **query))["board_material"]
            assert material["guidelines"][0]["content"] == rule["result"]["content"]
            assert material["design_system"]["payload"] == design_payload
            known = dict(query, known_material_revision=material["revision"])
            cached = (await call("pulse_next", **known))["board_material"]
            assert cached["unchanged"] and "content" not in cached["guidelines"][0]
            assert "payload" not in cached["design_system"]
            proposal = dict(board_id=board_id, expected_revision=initial["revision"], request_id="preview",
                            guideline_preview=dict(guideline_id=guideline_id, revision_id=head.revision_id,
                                                   priority=2, enforcement="advisory", minimum_confidence=70))
            preview = await call(**proposal)
            assert preview == await call(**proposal)
            assert preview["impact"]["priority"] == 2
            assert (await read())["revision"] == initial["revision"]
            scoped = await authorize(board_id)
            edit = {"board_id": board_id, "expected_revision": initial["revision"], "request_id": "update",
                    "patch": {"name": "Edited", "gate_policy": {"require_full_context_for_critical_actions": False}, "guidelines": [preview["adoption"]]}}
            edited = await call(**edit)
            assert edited == await call(**edit)
            assert edited["changed_fields"] == ["gate_policy.require_full_context_for_critical_actions", "guidelines", "name"]
            assert edited["board"]["description"] == "Retained description"
            assert not edited["effective_policy"]["require_task_validation"]
            assert (await read())["revision"] == edited["revision"]

            new_payload = {**design_payload, "components": {"button": {"label": "Required"}}}
            changed_catalog = await rest.patch(design_path, params={"board_id": board_id}, json={"payload": new_payload})
            assert changed_catalog.status_code == 200, changed_catalog.text
            updated_catalog = await call("pulse_read", **catalog_read)
            assert updated_catalog["result"]["payload"] == new_payload
            assert updated_catalog["revision"] == changed_catalog.json()["version"] == 2
            context = (await call("pulse_read", board_id=board_id, target_type="context"))["result"]
            effective = context["design_system"]["effective"]
            assert effective["pinned_version"] == 1 and effective["catalog_version"] == 2
            assert effective["version_is_current"] is False
            changed = (await call("pulse_next", **known))["board_material"]
            assert not changed["unchanged"] and changed["guidelines"][0]["priority"] == 2
            pinned = (await call("pulse_read", **catalog_read, profile="effective"))["result"]
            assert pinned == changed["design_system"]
            assert pinned["state"] == "pinned_version_unavailable" and "payload" not in pinned

            async with uows(actor=owner) as uow:
                await UpdateBoardUseCase().execute(
                    UpdateBoardCommand(board_id, BoardUpdate(
                        description="Direct native edit",
                        settings=BoardSettings(min_spec_confidence=78, min_spec_planning_completeness=91),
                    )),
                    actor=owner, uow=uow,
                )
            thresholds = spec_qualitative_thresholds((await read())["result"]["effective_policy"], planning_threshold=None)
            assert (thresholds["confidence"], thresholds["completeness"]) == (78, 91)
            stale = await call(**{**edit, "request_id": "stale"}, error="CONFLICT")
            assert stale["reason"] == "project_revision_changed"
            live = await read()
            assert live["result"]["board"]["description"] == "Direct native edit"
            patch = {"board_id": board_id, "expected_revision": live["revision"], "request_id": "rollback"}
            await call(**patch, patch={"name": "Rollback", "design_system": "missing"}, error="NOT_FOUND")
            assert await read() == live
            await call(**patch, patch={"gate_policy": {"skip_cognitive_consolidation": True}}, error="POLICY_BLOCKED")
            await call(board_id="foreign", expected_revision=initial["revision"], request_id="foreign",
                       patch={"name": "Cross-owner"}, error="NOT_FOUND")
            unbound = await call(**patch, patch={
                "design_system": None, "guidelines": [{"action": "unlink", "guideline_id": guideline_id}],
            })
            assert unbound["changed_fields"] == ["design_system", "guidelines"]
            context = (await call("pulse_read", board_id=board_id, target_type="context"))["result"]
            assert context["design_system"]["effective"] is None
            assert context["effective_guidelines"] == []

            before_race = await read()
            base_revision = before_race["revision"]
            edits = [
                {"board_id": board_id, "expected_revision": base_revision, "request_id": "race-title",
                 "patch": {"name": "Concurrent title"}},
                {"board_id": board_id, "expected_revision": base_revision, "request_id": "race-policy",
                 "patch": {"gate_policy": {"require_task_validation": True}}},
            ]
            outcomes = await asyncio.gather(*(client.call_tool_mcp("pulse_project_save", request) for request in edits))
            winner, = [index for index, response in enumerate(outcomes) if not response.isError]
            conflict = outcomes[1 - winner].structuredContent["error"]
            assert (conflict["code"], conflict["details"], conflict["retryable"]) == (
                "CONFLICT", {"reason": "project_revision_changed"}, True,
            )
            committed = outcomes[winner].structuredContent
            assert committed["revision"] != base_revision
            assert committed["changed_fields"] == (["name"] if winner == 0 else ["gate_policy.require_task_validation"])
            assert await call(**edits[winner]) == committed
            after_race = await read()
            assert after_race["revision"] == committed["revision"]
            assert after_race["result"]["board"]["name"] == ("Concurrent title" if winner == 0 else "Edited")
            assert after_race["result"]["effective_policy"]["require_task_validation"] is (winner == 1)

            await call(request_id="failed-create", patch={"name": "Discard", "design_system": "missing"}, error="NOT_FOUND")
            assert attempts == [board_id]
            fail_next = True
            recovered_request = {"request_id": "failed-create", "patch": {"name": "Valid"}}
            retry = await client.call_tool_mcp("pulse_project_save", recovered_request)
            assert retry.structuredContent["error"] == {
                "code": "CONFLICT",
                "message": "Project graph setup is pending. Retry with the same request ID and body.",
                "details": {"reason": "project_graph_initialization_pending"},
                "retryable": True,
            }
            pending_id = attempts[-1]
            async with uows(actor=agent) as uow:
                assert await uow.lite_progress.project_graph_pending(pending_id, "local")
                assert not await uow.lite_progress.project_graph_pending(pending_id, "foreign")
            assert (await call(**{**recovered_request, "patch": {"name": "Wrong"}}, error="CONFLICT"))["reason"] == "request_id_reused"
            recovered = await call(**recovered_request)
            assert recovered["board"]["id"] == pending_id
            assert attempts == [board_id, pending_id, pending_id]
            async with uows(actor=agent) as uow:
                assert not await uow.lite_progress.project_graph_pending(pending_id, "local")

        async with runtime.session_factory.begin() as session:
            checklist = await session.scalar(select(ChecklistBindingRow).where(ChecklistBindingRow.board_id == board_id))
            assert checklist.mode == "advisory"
            audit = (await session.scalars(select(ActivityLog).where(
                ActivityLog.board_id == board_id, ActivityLog.action == "board_created",
            ))).one()
            assert (audit.actor_id, audit.actor_type) == ("creator", "agent")
            assert (await session.get(Agent, "creator")).permission_flags == legacy_flags
            board = await session.get(Board, board_id)
            assert board.name == committed["board"]["name"]
            assert board.settings["require_task_validation"] is committed["effective_policy"]["require_task_validation"]
            receipts = await session.scalars(select(LiteMutationReceiptRow.request_id).where(
                LiteMutationReceiptRow.board_id == board_id,
                LiteMutationReceiptRow.request_id.in_([request["request_id"] for request in edits]),
            ))
            assert receipts.all() == [edits[winner]["request_id"]]
            assert set((await session.scalars(select(Board.name))).all()) == {
                "Another owner's project", committed["board"]["name"], "Valid",
            }
    finally:
        await runtime.engine.dispose()
