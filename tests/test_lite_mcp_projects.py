import asyncio

from fastmcp import Client
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.application.use_cases.boards_crud import UpdateBoardCommand, UpdateBoardUseCase
from core.application.use_cases.policy_governance import PreviewGuidelineImpactCommand, PreviewGuidelineImpactUseCase
from core.domain.guideline_policy import GuidelineEnforcement
from core.models.schemas import BoardUpdate, GuidelineCreate
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Agent, AgentBoard, Board, ChecklistBindingRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import local_mcp_actor, resolve_granted_board


@pytest.mark.asyncio
async def test_project_save_is_atomic_and_shares_native_board_state(tmp_path):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'projects.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(runtime.session_factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    owner = ActorContext("human", "rest", realm_id="local", permissions=["board.read", "board.admin.edit"])
    agent = local_mcp_actor(Principal(
        "creator", realm_id="local", actor_kind="agent", claims={"agent_name": "Executor"},
    ))
    legacy_flags = {"board": {"admin": {"create": False, "edit": False}}}

    async def resolve_global():
        return agent

    async def authorize(board_id):
        async with uows(actor=agent) as uow:
            return await resolve_granted_board(uow, agent, board_id)

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add_all([
                Agent(id="creator", name="Executor", created_by="human", api_key="test-marker", api_key_hash="test-hash",
                      permission_flags=legacy_flags),
                Board(id="foreign", name="Another owner's project", owner_id="someone", realm_id="local"),
            ])
            await session.flush()
            session.add(AgentBoard(board_id="foreign", agent_id="creator", granted_by="someone"))

        async with uows(actor=owner) as uow:
            design = await uow.services.design_systems.create_design_system("human", title="House design")
            guideline = await uow.services.guidelines.create_guideline("human", GuidelineCreate(
                title="Accessibility", content="Provide an accessible name for each control.", scope="global",
            ))
            guideline_id = guideline.id
            head = await uow.services.guidelines.policy_persistence().get_head(guideline_id=guideline_id)
            await uow.commit()

        host = build_lite_mcp_host(authorize, lambda actor: uows(actor=actor), resolve_global_actor=resolve_global)
        async with Client(host) as client:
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
                "gate_policy": {"require_task_validation": False},
                "design_system": design.id,
                "guidelines": [{
                    "action": "bind", "guideline_id": guideline_id, "revision_id": head.revision_id,
                    "priority": 1, "enforcement": "advisory", "minimum_confidence": 70,
                }],
            }}
            created, duplicate = await asyncio.gather(call(**creation), call(**creation))
            assert created == duplicate
            board_id = created["board"]["id"]
            assert created["board"]["owner_id"] == "human"
            assert not created["effective_policy"]["require_task_validation"]
            assert "guidelines" in created["changed_fields"]
            assert (await call(**{**creation, "patch": {"name": "Reused"}}, error="CONFLICT"))["reason"] == "request_id_reused"

            async def read():
                return await call("pulse_read", board_id=board_id, target_type="board", profile="project")

            initial = await read()
            assert initial["revision"] == created["revision"]
            context = (await call("pulse_read", board_id=board_id, target_type="context"))["result"]
            assert context["design_system"]["effective"]["design_system_id"] == design.id
            assert context["effective_guidelines"][0]["id"] == guideline_id

            scoped = await authorize(board_id)
            async with uows(actor=scoped) as uow:
                preview = await PreviewGuidelineImpactUseCase().execute(
                    PreviewGuidelineImpactCommand(board_id, guideline_id, 2, GuidelineEnforcement.ADVISORY, 70, {}, "review"),
                    actor=scoped, uow=uow,
                )
            edit = {"board_id": board_id, "expected_revision": initial["revision"], "request_id": "update",
                    "patch": {"name": "Edited", "gate_policy": {"require_full_context_for_critical_actions": False}, "guidelines": [{
                        "action": "adopt", "guideline_id": guideline_id,
                        "impact_receipt_id": preview.receipt.impact_receipt_id, "impact_digest": preview.receipt.impact_digest,
                    }]}}
            edited = await call(**edit)
            assert edited == await call(**edit)
            assert edited["changed_fields"] == ["gate_policy.require_full_context_for_critical_actions", "guidelines", "name"]
            assert edited["board"]["description"] == "Retained description"
            assert not edited["effective_policy"]["require_task_validation"]
            assert (await read())["revision"] == edited["revision"]

            board_owner = ActorContext(
                owner.actor_id, "rest", actor_kind="human", board_id=board_id,
                realm_scope=owner.realm_scope, permissions=owner.permissions,
            )
            async with uows(actor=board_owner) as uow:
                await UpdateBoardUseCase().execute(
                    UpdateBoardCommand(board_id, BoardUpdate(description="Direct native edit")),
                    actor=board_owner, uow=uow,
                )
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

            await call(request_id="failed-create", patch={"name": "Discard", "design_system": "missing"}, error="NOT_FOUND")
            await call(request_id="failed-create", patch={"name": "Valid"})

        async with runtime.session_factory.begin() as session:
            checklist = await session.scalar(select(ChecklistBindingRow).where(ChecklistBindingRow.board_id == board_id))
            assert checklist.mode == "advisory"
            audit = (await session.scalars(select(ActivityLog).where(
                ActivityLog.board_id == board_id, ActivityLog.action == "board_created",
            ))).one()
            assert (audit.actor_id, audit.actor_type) == ("creator", "agent")
            assert (await session.get(Agent, "creator")).permission_flags == legacy_flags
            assert set((await session.scalars(select(Board.name))).all()) == {"Another owner's project", "Edited", "Valid"}
    finally:
        await runtime.engine.dispose()
