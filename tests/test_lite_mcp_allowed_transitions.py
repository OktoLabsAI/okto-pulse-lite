import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.delivery_inventory import delivery_digest
from core.domain.enums import SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters import sqlalchemy_semantic_guideline_assessment as policy_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.api.allowed_transitions import AllowedTransitionsResponse
from pulse_lite.config import CommunitySettings

from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_lite_transition_discovery_preserves_registry_scope_and_policy(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'transitions.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    factory = runtime.session_factory
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    flags = ("board.read", "guidelines.assessments.read")
    actor = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=flags)
    limited = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                           permissions=("board.read",))
    denied = ActorContext("denied", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=())
    current_actor = actor

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    async def legacy_context(board_id):
        if not await authorize(board_id):
            return None
        return SimpleNamespace(
            agent_id=current_actor.actor_id, agent_name="Reader", realm_id="local",
            permissions=current_actor.permissions,
        )

    monkeypatch.setattr(native_mcp, "_get_agent_ctx", legacy_context)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    forbid_commit = AsyncMock(side_effect=AssertionError("Transition discovery must be read-only"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", forbid_commit)
    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="owner", realm_id="local"),
                Board(id="outside", name="Outside", owner_id="owner", realm_id="local"),
            ])
            await session.flush()
            spec = _draft_spec(actor, "spec", test_scenarios=[
                {"id": "scenario", "title": "Read the transition registry", "status": "ready"},
            ])
            spec.status = SpecStatus.APPROVED
            outside = _draft_spec(ActorContext("owner", "mcp", board_id="outside"), "outside-spec")
            session.add_all([spec, outside])
            await session.flush()
            policy = policy_adapter.CommunitySqlAlchemySemanticGuidelineAssessment(session)
            for kind, identity in ((PolicyEntityType.SPEC, "spec"), (PolicyEntityType.TEST_SCENARIO, "scenario")):
                await policy.record_semantic_subject_mutation(
                    board_id="work", entity_type=kind, subject_id=identity, actor_id="owner",
                    idempotency_key=f"fixture-{identity}", request_digest=delivery_digest({"id": identity}),
                    changed_at=datetime.now(timezone.utc),
                )

        # The native Policy Compliance digests include the evaluation time.
        evaluated_at = datetime.now(timezone.utc)

        class FixedPolicyClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return evaluated_at.astimezone(tz) if tz else evaluated_at.astimezone().replace(tzinfo=None)

        monkeypatch.setattr(policy_adapter, "datetime", FixedPolicyClock)
        legacy = await native_mcp.mcp.get_tool("okto_pulse_get_allowed_transitions")
        async with Client(build_lite_mcp_host(authorize, lambda principal: uows(actor=principal))) as mcp:
            async def read(kind, **selector):
                return await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": kind, "profile": "allowed_transitions", **selector,
                })

            async def same(kind, target_id=None, current_status=None):
                arguments = {key: value for key, value in {
                    "target_id": target_id, "current_status": current_status,
                }.items() if value is not None}
                response = await read(kind, **arguments)
                assert not response.isError, response.content
                payload = response.structuredContent
                expected = json.loads(await legacy.fn(
                    board_id="work", entity_type=kind, entity_id=target_id or "", current_status=current_status or "",
                ))
                assert AllowedTransitionsResponse.model_validate(expected).model_dump(mode="json") == expected
                for native, public in zip(expected["allowed_transitions"],
                                          payload["result"]["allowed_transitions"], strict=True):
                    reason = native["blocked_reason"]
                    if reason and reason.startswith("spec_validation_required:"):
                        public_reason = public["blocked_reason"]
                        assert public_reason.startswith(reason + " ")
                        assert "pulse_transition with action=validate" in public_reason
                        assert "transition_revision as expected_revision" in public_reason
                        native["blocked_reason"] = public_reason
                assert payload["result"] == expected
                return payload

            for kind, status in (
                ("story", "triage"), ("ideation", "review"), ("refinement", "review"),
                ("spec", "approved"), ("card", "validation"), ("test_scenario", "ready"),
            ):
                preview = await same(kind, current_status=status)
                assert preview["result"]["current_status"] == status
                assert preview["result"]["entity_id"] is None
                assert preview["provenance"] == [{"type": "board", "id": "work"}]
                for edge in preview["result"]["allowed_transitions"]:
                    if edge["policy_compliance"]:
                        assert edge["policy_compliance_decision"]["state"] == "policy_subject_required"
            full = await same("spec", target_id="spec", current_status="done")
            assert full["result"]["current_status"] == "approved"
            assert full["provenance"] == [{"type": "spec", "id": "spec"}]
            validated = next(e for e in full["result"]["allowed_transitions"] if e["to_status"] == "validated")
            assert validated["policy_compliance_decision"]["projection"] == "full"
            scenario = await same("test_scenario", target_id="scenario")
            assert scenario["result"]["current_status"] == "ready"
            assert scenario["provenance"] == [{"type": "test_scenario", "id": "scenario"}]
            current_actor = limited
            redacted = await same("spec", target_id="spec")
            edge = next(e for e in redacted["result"]["allowed_transitions"] if e["to_status"] == "validated")
            assert edge["policy_compliance_decision"]["projection"] == "redacted"
            assert redacted["revision"] != full["revision"]

            for reply, code in (
                (await read("spec", target_id="outside-spec"), "NOT_FOUND"),
                (await read("spec", current_status="unknown"), "VALIDATION_ERROR"),
                (await read("spec"), "VALIDATION_ERROR"),
            ):
                assert reply.isError and reply.structuredContent["error"]["code"] == code
            current_actor = denied
            blocked = await read("spec", current_status="review")
            assert blocked.isError and blocked.structuredContent["error"]["code"] == "POLICY_BLOCKED"
        forbid_commit.assert_not_awaited()
    finally:
        await runtime.engine.dispose()
