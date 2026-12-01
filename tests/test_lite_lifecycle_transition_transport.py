import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.checklist import ChecklistMode
from core.domain.enums import CardStatus, IdeationStatus, SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.critical_context import get_critical_context_read_port, register_critical_context_read_port
from core.ports.relational_application import register_relational_application_adapter
from core.services.checklist import ChecklistService
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_checklist import CommunitySqlAlchemyChecklist
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    ActivityLog, Board, Card, Ideation, LiteMutationReceiptRow, Refinement, Spec, Story, Topic,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.router import api_router
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_completion import _record_subject
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_lite_lifecycle_moves_share_current_rest_state(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'transitions.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uow_factory = CommunityUnitOfWorkFactory(factory)
    principal = await LocalAuthProvider().authenticate(None)
    owner = principal.subject
    actor = ActorContext(owner, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)

    async def authorize(board_id):
        return actor if board_id == actor.board_id else None

    def open_uow(resolved):
        return uow_factory(actor=resolved)

    app = FastAPI()
    app.include_router(api_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=uow_factory)
    app.dependency_overrides[get_current_principal] = lambda: principal
    native_actor = SimpleNamespace(agent_id=owner, agent_name="Owner", realm_id="local", permissions=None)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=native_actor))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uow_factory)

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add(Board(
                id="work", name="Lifecycle", owner_id=owner, realm_id="local",
                settings={
                    "require_full_context_for_critical_actions": False,
                    "skip_cognitive_consolidation": True,
                    "skip_task_requirement_link_gate_global": True,
                    "require_spec_validation": False,
                    "auto_validate": True,
                },
            ))
            await session.flush()
            checklist = ChecklistService()
            binding = checklist.prepare_binding(board_id="work", mode=ChecklistMode.ADVISORY, current_binding=None)
            await checklist.apply_binding(binding, previous_binding=None, persistence=CommunitySqlAlchemyChecklist(session))
            session.add_all([
                Topic(id="topic", board_id="work", name="Intake", created_by=owner),
                Ideation(id="ideation", board_id="work", title="Idea", created_by=owner),
                Ideation(id="legacy-score", board_id="work", title="Legacy score", created_by=owner,
                         status=IdeationStatus.EVALUATING),
                Ideation(id="source", board_id="work", title="Source", created_by=owner, status=IdeationStatus.DONE),
                _draft_spec(actor, "unclassified"),
                Card(id="card", board_id="work", title="Standalone card", created_by=owner),
                Card(id="anchor", board_id="work", title="First card", created_by=owner,
                     status=CardStatus.IN_PROGRESS, position=0),
            ])
            await session.flush()
            for card_id in ("card", "anchor"):
                await _record_subject(session, board="work", kind=PolicyEntityType.CARD, identity=card_id, change="seed")
            session.add_all([
                Story(id="story", board_id="work", topic_id="topic", title="Story",
                      description="Record the intake", created_by=owner),
                Refinement(id="refinement", board_id="work", ideation_id="source", title="Refinement",
                           created_by=owner, delivery_context="greenfield", in_scope=["Preserve lifecycle"]),
            ])

        async with (Client(build_lite_mcp_host(authorize, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def success(name, **arguments):
                result = await mcp.call_tool_mcp(name, {"board_id": "work", **arguments})
                assert not result.isError, result.content
                return result.structuredContent

            async def transition(kind, action, entity_id=None):
                identity = entity_id or kind
                current = await success("pulse_next", target_type=kind, target_id=identity)
                payload = {
                    "entity_ref": {"type": kind, "id": identity}, "action": action,
                    "request_id": f"{kind}-{action}", "expected_revision": current["transition_revision"],
                }
                return payload, await success("pulse_transition", **payload)

            async def post(path, payload, *, status_code=200):
                result = await rest.post(f"/api/v1/{path}", json=payload)
                assert result.status_code == status_code, result.text
                return result.json()

            story_payload, story = await transition("story", "evaluate")
            assert story["state"] == "triage"
            assert (await post("stories/story/move", {"status": "ready"}))["status"] == "ready"
            assert await success("pulse_transition", **story_payload) == story
            stale = await mcp.call_tool_mcp("pulse_transition", {
                "board_id": "work", **story_payload, "request_id": "story-stale",
            })
            assert stale.isError
            assert stale.structuredContent["error"]["details"]["reason"] == "transition_revision_changed"

            _, idea = await transition("ideation", "evaluate")
            assert idea["state"] == "evaluating"
            scores = {
                "domains": "1", "domains_justification": "One feature\\nOne module",
                "ambiguity": "2", "ambiguity_justification": "Confirm edge cases",
                "dependencies": "3", "dependencies_justification": "Three integrations",
            }
            body = {**scores, "domains_justification": "One feature\nOne module"}
            rejected = await rest.post("/api/v1/ideations/ideation/evaluate", json={**body, "domains": "99"})
            assert rejected.status_code == 422, rejected.text
            scored = await post("ideations/ideation/evaluate", {
                **body, "findings": [{
                    "finding_key": "edge-cases", "category_code": "edge_failure_handling",
                    "severity": "medium", "confidence": 0.9, "deterministic": False,
                    "title": "Confirm edge cases", "detail": "Define how retries terminate.",
                    "anchor": {"anchor_type": "whole_artifact"},
                }],
            })
            legacy = json.loads(await native_mcp.okto_pulse_evaluate_ideation.fn(
                board_id="work", ideation_id="legacy-score", **scores,
            ))
            for field in ("complexity", "scope_assessment"):
                assert scored[field] == legacy[field]
            assert scored["status"] == "evaluating"
            for dimension, score in (("domains", 1), ("ambiguity", 2), ("dependencies", 3)):
                assert scored["scope_assessment"][dimension] == score
                assert scored["scope_assessment"][f"{dimension}_justification"] == body[f"{dimension}_justification"]
            cancelled = await post("ideations/ideation/move", {
                "status": "cancelled", "cancellation_reason": "Out of scope",
            })
            assert cancelled["status"] == "cancelled"
            assert cancelled["cancellation_reason"] == "Out of scope"

            _, refinement = await transition("refinement", "evaluate")
            assert refinement["state"] == "evaluating"
            assert (await post("refinements/refinement/move", {"status": "draft"}))["status"] == "draft"

            unclassified = await success("pulse_next", target_type="spec", target_id="unclassified")
            blocked = await mcp.call_tool_mcp("pulse_transition", {
                "board_id": "work", "entity_ref": {"type": "spec", "id": "unclassified"}, "action": "start",
                "request_id": "unclassified-start", "expected_revision": unclassified["transition_revision"],
            })
            assert blocked.isError
            assert blocked.structuredContent["error"]["details"]["reason"] == "code_delivery_context_required"
            created = await post(
                "boards/work/specs", {"title": "Spec", "delivery_context": "greenfield"}, status_code=201,
            )
            spec_id = created["id"]
            initial_spec = await success("pulse_next", target_type="spec", target_id=spec_id)
            assert initial_spec["lifecycle"] == "draft"
            assert any(gate["id"].startswith("spec.in_progress.") for gate in initial_spec["gates"])
            assert "transition:review" not in initial_spec["next_actions"]
            async with factory.begin() as session:
                session.info["realm_scope"] = RealmScope.local()
                (await session.get(Spec, "unclassified")).status = SpecStatus.REVIEW
            planning = await rest.get("/api/v1/boards/work/specs", params={"workflow_status": "draft"})
            assert planning.status_code == 200, planning.text
            assert {item["id"] for item in planning.json()["items"]} == {"unclassified", spec_id}
            native_draft = await rest.get("/api/v1/boards/work/specs", params={"status": "draft"})
            assert native_draft.status_code == 200, native_draft.text
            assert [item["id"] for item in native_draft.json()["items"]] == [spec_id]

            _, card = await transition("task", "start", entity_id="card")
            assert card["state"] == "in_progress"
            async with factory() as session:
                session.info["realm_scope"] = RealmScope.local()
                assert (await session.get(Card, "anchor")).position < (await session.get(Card, "card")).position
            card = await post("cards/card/move", {"status": "in_progress", "position": 0})
            assert (card["status"], card["position"]) == ("in_progress", 0)
            async with factory() as session:
                session.info["realm_scope"] = RealmScope.local()
                assert (await session.get(Card, "card")).position == 0
                assert (await session.get(Card, "anchor")).position > 0

            settings_response = await rest.patch("/api/v1/boards/work", json={
                "settings": {"require_full_context_for_critical_actions": True},
            })
            assert settings_response.status_code == 200, settings_response.text
            current = await success("pulse_next", target_type="spec", target_id=spec_id)

            async def unavailable_context(session, **scope):
                assert scope["board_id"] == "work" and scope["entity_id"] == spec_id
                session.add(ActivityLog(
                    board_id="work", action="fixture_request_side_effect",
                    actor_type="agent", actor_id=owner, actor_name="Fixture",
                ))
                raise RuntimeError("private fixture resolver failure")

            request_id = "spec-denied-context"
            context_request = {
                "entity_ref": {"type": "spec", "id": spec_id},
                "action": "cancel", "reason": "End the fixture", "request_id": request_id,
                "expected_revision": current["transition_revision"],
            }
            native_reader = get_critical_context_read_port()
            register_critical_context_read_port(SimpleNamespace(resolve_full_context=unavailable_context))
            try:
                denied = await mcp.call_tool_mcp("pulse_transition", {"board_id": "work", **context_request})
            finally:
                register_critical_context_read_port(native_reader)
            assert denied.isError
            error = denied.structuredContent["error"]
            assert error["code"] == "POLICY_BLOCKED"
            assert error["details"]["reason"] == "full_context_unavailable"
            assert "private fixture" not in json.dumps(error)
            async with factory() as session:
                events = (await session.scalars(select(ActivityLog).where(
                    ActivityLog.board_id == "work",
                    ActivityLog.action == "critical_context_guard_decision",
                    ActivityLog.details["outcome"].as_string() == "deny",
                ))).all()
                event, = events
                assert event.details == error["details"]["decision"]
                assert event.details["entity_id"] == spec_id
                assert "context_fingerprint" not in event.details
                assert await session.scalar(select(ActivityLog.id).where(
                    ActivityLog.action == "fixture_request_side_effect",
                )) is None
                assert await session.scalar(select(LiteMutationReceiptRow).where(
                    LiteMutationReceiptRow.request_id == request_id,
                )) is None
            current_spec = await rest.get(f"/api/v1/specs/{spec_id}")
            assert current_spec.status_code == 200, current_spec.text
            assert current_spec.json()["status"] == "draft"

            recovered = await success("pulse_transition", **context_request)
            assert recovered["state"] == "cancelled"
            assert await success("pulse_transition", **context_request) == recovered
            async with factory() as session:
                allowed = (await session.scalars(select(ActivityLog).where(
                    ActivityLog.board_id == "work",
                    ActivityLog.action == "critical_context_guard_decision",
                    ActivityLog.details["entity_id"].as_string() == spec_id,
                    ActivityLog.details["reason"].as_string() == "full_context_resolved",
                ))).all()
                allowed_event, = allowed
                assert allowed_event.details["context_profile"] == "full"
                assert allowed_event.details["context_fingerprint"]
    finally:
        await runtime.engine.dispose()
