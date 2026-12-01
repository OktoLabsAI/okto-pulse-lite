import asyncio

from fastmcp import Client
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.enums import SpecStatus
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from core.services import main as main_service
from core.services.critical_context_guard import CRITICAL_CONTEXT_DECISION_ACTION
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Board, LiteMutationReceiptRow, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import specs
from pulse_lite.config import CommunitySettings

from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_public_spec_evaluations_preserve_authorship_and_native_history(tmp_path, monkeypatch):
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'evaluations.db'}")
    factory = runtime.session_factory
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("writer", "mcp", actor_name="Writer", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=["*"])
    neighbor = ActorContext("neighbor", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["*"])
    principal = actor

    async def authorize(board_id):
        return principal if board_id == "work" else None

    def open_uow(current):
        return uows(actor=current)

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    app = FastAPI()
    app.include_router(specs.router)
    app.dependency_overrides[specs.require_user] = lambda: "owner"
    app.dependency_overrides[specs.get_unit_of_work] = rest_uow
    prior = {"id": "prior", "evaluator_id": "neighbor", "spec_edition": 1, "stale": True, "overall_score": 60,
             "recommendation": "request_changes", "legacy_reference": "planning-session"}

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Delivery", owner_id="owner", realm_id="local"),
                Board(id="elsewhere", name="Foreign", owner_id="other", realm_id="local"),
            ])
            await session.flush()
            target = _draft_spec(actor, "spec", edition=2, evaluations=[prior])
            target.status = SpecStatus.APPROVED
            inactive = _draft_spec(actor, "inactive")
            inactive.status = SpecStatus.DONE
            session.add_all([
                target, inactive,
                _draft_spec(ActorContext("other", "rest", board_id="elsewhere"), "foreign"),
            ])

        async with (Client(build_lite_mcp_host(authorize, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def call(tool, arguments, error=None):
                response = await mcp.call_tool_mcp(tool, {"board_id": "work", **arguments})
                assert response.isError == (error is not None), response.content
                result = response.structuredContent
                if error is not None:
                    assert result["error"]["code"] == error, result
                return result

            query = {"target_type": "spec", "target_id": "spec", "profile": "evaluations"}
            first = await call("pulse_read", query)
            assert first["result"] == (await rest.get("/specs/spec/evaluations")).json()
            assert first["result"]["evaluations"] == [{**prior, "lifecycle_state": "previous", "is_current": False}]
            await call("pulse_read", {**query, "target_id": "foreign"}, "NOT_FOUND")
            assert (await call("pulse_read", {**query, "evaluation_id": "prior"}))["result"] == {"evaluation": prior}
            await call("pulse_read", {**query, "evaluation_id": "prior", "offset": 0}, "VALIDATION_ERROR")

            opinion = {
                "breakdown_completeness": 90, "breakdown_justification": "Every requirement maps to a task.",
                "granularity": 90, "granularity_justification": "The plan has independent work units.",
                "dependency_coherence": 90, "dependency_justification": "Dependency direction is documented.",
                "test_coverage_quality": 90, "test_coverage_justification": "Critical paths have expected results.",
                "overall_score": 90, "overall_justification": "Native decomposition review is ready.",
                "recommendation": "approve",
            }
            submit = {"entity_ref": {"type": "spec", "id": "spec"}, "action": "submit_evaluation",
                      "expected_revision": first["revision"], "request_id": "submit", "evaluation": opinion}
            await call("pulse_transition", {**submit, "evaluation": {**opinion, "overall_score": 101}}, "VALIDATION_ERROR")
            closed = await call("pulse_read", {**query, "target_id": "inactive"})
            await call("pulse_transition", {**submit, "entity_ref": {"type": "spec", "id": "inactive"},
                                            "expected_revision": closed["revision"]}, "POLICY_BLOCKED")
            with monkeypatch.context() as patch:
                patch.setattr(main_service, "build_default_full_context_resolvers", lambda db: {})
                blocked = await call("pulse_transition", submit, "POLICY_BLOCKED")
            assert blocked["error"]["details"]["reason"] == "full_context_required"
            assert blocked["error"]["details"]["decision"]["outcome"] == "deny"
            assert first == await call("pulse_read", query)

            competing = {
                **submit, "request_id": "competing-submit",
                "evaluation": {**opinion, "overall_justification": "A second assessment from the same revision."},
            }
            attempts = (submit, competing)
            replies = await asyncio.gather(*(
                mcp.call_tool_mcp("pulse_transition", {"board_id": "work", **attempt}) for attempt in attempts
            ))
            assert sum(not reply.isError for reply in replies) == 1
            winner = next(index for index, reply in enumerate(replies) if not reply.isError)
            wrote = replies[winner].structuredContent
            rejected = replies[1 - winner].structuredContent["error"]
            assert (rejected["code"], rejected["details"], rejected["retryable"]) == (
                "CONFLICT", {"reason": "spec_evaluation_revision_changed"}, True,
            )
            submit = attempts[winner]
            losing_request_id = attempts[1 - winner]["request_id"]
            supported = wrote["spec_evaluation"]
            evaluation = supported["evaluation"]
            assert wrote["state"] == supported["status_before"] == supported["status_after"] == "approved"
            assert supported["state_changed"] is False
            assert (evaluation["evaluator_id"], evaluation["evaluator_type"], evaluation["spec_edition"]) == ("writer", "agent", 2)
            assert evaluation["dimensions"]["granularity"] == {"score": 90, "justification": opinion["granularity_justification"]}
            assert wrote == await call("pulse_transition", submit)
            principal = ActorContext(
                "writer", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "spec.entity.read"],
            )
            await call("pulse_read", query, "POLICY_BLOCKED")
            await call("pulse_transition", submit, "POLICY_BLOCKED")
            principal = actor
            assert wrote == await call("pulse_transition", submit)
            current = await call("pulse_read", {**query, "view": "current", "limit": 1})
            assert current["revision"] == wrote["revision"] != first["revision"]
            assert current["result"] == (await rest.get("/specs/spec/evaluations?view=current&limit=1")).json()
            previous_page = await call("pulse_read", {**query, "offset": 1, "limit": 1})
            assert previous_page["result"] == (await rest.get("/specs/spec/evaluations?offset=1&limit=1")).json()
            assert [row["id"] for row in previous_page["result"]["evaluations"]] == ["prior"]

            remove = {"entity_ref": submit["entity_ref"], "action": "delete_evaluation", "evaluation_id": evaluation["id"],
                      "request_id": "remove", "expected_revision": current["revision"]}
            principal = neighbor
            await call("pulse_transition", remove, "POLICY_BLOCKED")
            principal = actor
            conflict = await call("pulse_transition", {**remove, "expected_revision": first["revision"]}, "CONFLICT")
            assert conflict["error"]["details"]["reason"] == "spec_evaluation_revision_changed"

            from pulse_lite.inbound import lite_mcp_transition

            save = lite_mcp_transition.save_spec_evaluation

            async def corrupt_reply(*args, **kwargs):
                return {**await save(*args, **kwargs), "revision": "invalid"}

            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_transition, "save_spec_evaluation", corrupt_reply)
                rejected = await mcp.call_tool_mcp("pulse_transition", {"board_id": "work", **remove})
                assert rejected.isError
            assert current == await call("pulse_read", {**query, "view": "current", "limit": 1})
            deleted = await call("pulse_transition", remove)
            assert deleted == await call("pulse_transition", remove)
            assert deleted["deleted_evaluation_id"] == evaluation["id"]
            assert deleted["revision"] == (await call("pulse_read", query))["revision"]
            await call("pulse_read", {**query, "evaluation_id": evaluation["id"]}, "NOT_FOUND")

        async with factory() as session:
            session.info["realm_scope"] = RealmScope.local()
            stored = await session.get(Spec, "spec")
            assert stored.status == SpecStatus.APPROVED
            assert stored.evaluations == [prior]
            assert await session.get(LiteMutationReceiptRow, (
                "work", "agent", "writer", "pulse_transition", losing_request_id,
            )) is None
            audit = (await session.scalars(select(ActivityLog).where(
                ActivityLog.action == CRITICAL_CONTEXT_DECISION_ACTION, ActivityLog.actor_id == "writer",
            ))).all()
            assert sorted(event.details["outcome"] for event in audit) == ["allow", "deny"]
    finally:
        await runtime.engine.dispose()
