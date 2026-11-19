import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board, Ideation, LiteMutationReceiptRow, Topic
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api import stories as story_api
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_discovery


@pytest.mark.asyncio
async def test_discovery_authoring_uses_native_records_scope_and_revisions(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'discovery.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    permissions = [
        "board.read", "topic.entity.read", "ideation.move.draft_to_evaluating", "ideation.move.evaluating_to_done",
        "story.move.draft_to_triage", "story.move.triage_to_ready", "story.links.ideation",
        *(f"{kind}.entity.{action}" for kind in ("story", "ideation", "refinement")
          for action in ("read", "create", "edit_fields", "label")),
    ]
    owner = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=permissions)
    viewer = ActorContext("viewer", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "story.entity.read"])
    current_actor = owner

    async def resolve_actor(board_id):
        return current_actor if board_id == "work" else None

    @asynccontextmanager
    async def open_uow(actor):
        async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
            yield uow

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    app = FastAPI()
    app.include_router(story_api.router)
    app.dependency_overrides[story_api.require_user] = lambda: "owner"
    app.dependency_overrides[story_api.get_unit_of_work] = rest_uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Discovery", owner_id="owner", realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
                }),
                Board(id="foreign", name="Other board", owner_id="elsewhere", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Topic(id="other-topic", board_id="foreign", name="Hidden", created_by="elsewhere"),
                Ideation(id="other-idea", board_id="foreign", title="Hidden", created_by="elsewhere"),
            ])

        async with (Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def call(name, **payload):
                return await mcp.call_tool_mcp(name, {"board_id": "work", **payload})

            async def success(name, **payload):
                result = await call(name, **payload)
                assert not result.isError, result.content
                return result.structuredContent

            async def save(kind, request_id, patch, **scope):
                return await success("pulse_discovery_save", kind=kind, request_id=request_id, patch=patch, **scope)

            async def expect_error(code, name, **payload):
                result = await call(name, **payload)
                assert result.isError, result.content
                assert result.structuredContent["error"]["code"] == code, result.structuredContent
                return result.structuredContent["error"]["details"]

            topic_ids = []
            for name in ("Intake", "Review"):
                topic = await rest.post("/boards/work/topics", json={"name": name})
                assert topic.status_code == 201, topic.text
                topic_ids.append(topic.json()["id"])
            topics = await success("pulse_list", entity_type="topic", limit=1)
            next_topics = await success("pulse_list", entity_type="topic", limit=1, cursor=topics["next_cursor"])
            assert topics["total_hint"] == next_topics["total_hint"] == 2
            assert {topics["items"][0]["id"], next_topics["items"][0]["id"]} == set(topic_ids)

            story_patch = {"topic_id": topic_ids[0], "title": "Order intake", "description": "Accept orders"}
            current_actor = viewer
            await expect_error("POLICY_BLOCKED", "pulse_discovery_save", kind="story",
                               request_id="story", patch=story_patch)
            current_actor = owner
            rejected = await expect_error(
                "POLICY_BLOCKED", "pulse_discovery_save", kind="story",
                request_id="foreign-topic", patch={**story_patch, "topic_id": "other-topic"},
            )
            assert rejected["reason"] == "discovery_save_rejected"
            story = await save("story", "story", story_patch)
            story_id = story["entity"]["id"]
            assert story["entity"]["created_by"] == "owner" and story["entity"]["status"] == "draft"
            assert story == await save("story", "story", story_patch)

            story_url = f"/stories/{story_id}"
            rest_story = await rest.patch(story_url, json={"labels": ["incoming"]})
            assert rest_story.status_code == 200, rest_story.text
            old = await expect_error(
                "CONFLICT", "pulse_discovery_save", kind="story", request_id="story-edit", entity_id=story_id,
                expected_revision=story["revision"], patch={"title": "Orders"},
            )
            assert old["reason"] == "discovery_revision_changed"
            revision = (await success("pulse_next", target_type="story", target_id=story_id))["transition_revision"]
            story = await save("story", "story-edit", {"title": "Orders"},
                               entity_id=story_id, expected_revision=revision)
            assert story["entity"]["labels"] == ["incoming"]
            assert story["entity"]["description"] == "Accept orders"
            story_ref = {"type": "story", "id": story_id}
            triage = await success("pulse_transition", entity_ref=story_ref, action="evaluate",
                                   request_id="story-triage", expected_revision=story["revision"])
            ready = await success("pulse_transition", entity_ref=story_ref, action="complete",
                                  request_id="story-ready", expected_revision=triage["revision"])

            idea = await save("ideation", "idea", {"title": "Publish order status", "description": "Public status"})
            idea_id = idea["entity"]["id"]
            duplicate = await asyncio.gather(*(
                save("ideation", "idea-label", {"labels": ["orders"]}, entity_id=idea_id,
                     expected_revision=idea["revision"])
                for _ in range(2)
            ))
            assert duplicate[0] == duplicate[1]
            assert duplicate[0]["revision"] != idea["revision"]
            assert duplicate[0]["entity"]["version"] == idea["entity"]["version"]
            assert (await expect_error(
                "CONFLICT", "pulse_discovery_save", kind="ideation", request_id="idea-label", entity_id=idea_id,
                expected_revision=idea["revision"], patch={"labels": []},
            ))["reason"] == "request_id_reused"
            link = dict(source=story_ref, target={"type": "ideation", "id": idea_id},
                        relation_type="feeds_ideation", operation="add", request_id="link",
                        expected_revision=ready["revision"])
            await expect_error("NOT_FOUND", "pulse_relation_save",
                               **{**link, "target": {"type": "ideation", "id": "other-idea"}})
            linked = await success("pulse_relation_save", **link)
            assert linked == await success("pulse_relation_save", **link)
            rest_linked = await rest.get(story_url)
            assert rest_linked.status_code == 200, rest_linked.text
            assert rest_linked.json()["status"] == "converted"
            assert rest_linked.json()["ideation_links"][0]["id"] == linked["relation"]["id"]
            assert (await success("pulse_next", target_type="story", target_id=story_id))["transition_revision"] == linked["revision"]
            current_idea = await success("pulse_next", target_type="ideation", target_id=idea_id)
            idea = await save("ideation", "idea-edit", {"proposed_approach": "Read the current state"},
                              entity_id=idea_id, expected_revision=current_idea["transition_revision"])
            assert [(edge["source_ref"], edge["relation"], edge["target_ref"]) for edge in idea["relations"]] == [
                (f"story:{story_id}", "feeds_ideation", f"ideation:{idea_id}"),
            ]

            refinement_patch = {
                "title": "Refine order status", "description": "Use the current state", "in_scope": ["Show status"],
                "delivery_context": "greenfield", "ideation_id": idea_id,
            }
            await expect_error("NOT_FOUND", "pulse_discovery_save", request_id="foreign-parent", kind="refinement",
                               patch={**refinement_patch, "ideation_id": "other-idea"})
            await expect_error("POLICY_BLOCKED", "pulse_discovery_save", request_id="refinement", kind="refinement",
                               patch=refinement_patch)
            async with factory.begin() as session:
                resources = CommunitySqlAlchemyResourceGateAdapter(session)
                for resource in ("architecture", "mockup"):
                    await resources.save_not_applicable("work", "ideation", idea_id, resource, "owner",
                                                        justification="Text change", source_channel="test")
            target = {"type": "ideation", "id": idea_id}
            evaluated = await success("pulse_transition", entity_ref=target, action="evaluate",
                                      request_id="evaluate", expected_revision=idea["revision"])
            locked = await expect_error(
                "POLICY_BLOCKED", "pulse_discovery_save", kind="ideation", request_id="locked", entity_id=idea_id,
                expected_revision=evaluated["revision"], patch={"description": "Rework"},
            )
            assert locked["reason"] == "subject_edit_requires_draft"
            await success("pulse_transition", entity_ref=target, action="complete",
                          request_id="complete", expected_revision=evaluated["revision"])

            refinement = await save("refinement", "refinement", refinement_patch)
            refinement_id = refinement["entity"]["id"]
            original_description = refinement["entity"]["description"]
            assert "Parent Ideation Context" in original_description
            assert refinement["relations"] == [{
                "source_ref": f"refinement:{refinement_id}", "target_ref": f"ideation:{idea_id}",
                "relation": "derived_from", "provenance_ref": f"refinement:{refinement_id}:ideation_id",
            }]
            edit = dict(kind="refinement", entity_id=refinement_id, request_id="refinement-edit",
                        expected_revision=refinement["revision"], patch={"description": None})
            with monkeypatch.context() as state:
                state.setattr(lite_mcp_discovery, "_relations", lambda *_: None)
                assert (await call("pulse_discovery_save", **edit)).isError
            async with factory() as session:
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_discovery_save", "refinement-edit",
                )) is None
            before_retry = await success("pulse_read", target_type="refinement", target_id=refinement_id, profile="full")
            assert before_retry["result"]["description"] == original_description
            updated = await success("pulse_discovery_save", **edit)
            assert updated["entity"]["description"] is None
            assert updated["entity"]["in_scope"] == ["Show status"]
            assert updated["revision"] != refinement["revision"]
            read = await success("pulse_read", target_type="refinement", target_id=refinement_id, profile="full")
            assert read["result"] == updated["entity"]
    finally:
        await runtime.engine.dispose()
