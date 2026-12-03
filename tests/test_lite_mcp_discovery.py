import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
from jsonschema import Draft202012Validator
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, Ideation, LiteMutationReceiptRow, Topic
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import ideations as ideation_api, refinements as refinement_api, stories as story_api
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_discovery
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS, local_mcp_actor, resolve_granted_board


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
    uow_factory = CommunityUnitOfWorkFactory(factory)
    executor = local_mcp_actor(Principal("executor", realm_id="local", actor_kind="agent"))
    viewer = ActorContext("viewer", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "story.entity.read"])
    current_actor = executor

    async def resolve_actor(board_id):
        async with open_uow(current_actor) as uow:
            return await resolve_granted_board(uow, current_actor, board_id)

    def open_uow(actor):
        return uow_factory(actor=actor)

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    app = FastAPI()
    for api in (story_api, ideation_api, refinement_api):
        app.include_router(api.router)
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
                Agent(id="executor", name="Executor", created_by="issuer", api_key="executor-marker", api_key_hash="executor-hash",
                      permission_flags={"story": {"entity": {"create": False}}}),
                Agent(id="viewer", name="Viewer", created_by="issuer", api_key="viewer-marker", api_key_hash="viewer-hash"),
            ])
            await session.flush()
            session.add_all([
                Topic(id="other-topic", board_id="foreign", name="Hidden", created_by="elsewhere"),
                Ideation(id="other-idea", board_id="foreign", title="Hidden", created_by="elsewhere"),
                AgentBoard(agent_id="executor", board_id="work", granted_by="owner"),
                AgentBoard(agent_id="viewer", board_id="work", granted_by="owner"),
            ])

        async with (Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            schema = next(tool.inputSchema for tool in await mcp.list_tools() if tool.name == "pulse_discovery_save")
            assert set(schema["required"]) == {"board_id", "kind", "request_id", "patch"}
            assert schema["properties"]["board_id"]["type"] == "string"
            assert set(schema["properties"]["kind"]["enum"]) == {"story", "ideation", "refinement"}
            validator = Draft202012Validator(schema)
            draft = {"board_id": "work", "kind": "story", "request_id": "story-schema",
                     "patch": {"title": "Example", "description": "Describe the need", "topic_id": "topic"}}
            assert validator.is_valid(draft)
            assert validator.is_valid({**draft, "entity_id": "story", "expected_revision": 1})
            assert not validator.is_valid({**draft, "entity_id": "story"})
            assert not validator.is_valid({**draft, "expected_revision": 1})
            assert not validator.is_valid({**draft, "kind": "refinement"})
            assert not validator.is_valid({**draft, "patch": {"title": "Missing the Topic"}})
            assert not validator.is_valid({key: value for key, value in draft.items() if key != "board_id"})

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
            current_actor = executor
            rejected = await expect_error(
                "POLICY_BLOCKED", "pulse_discovery_save", kind="story",
                request_id="foreign-topic", patch={**story_patch, "topic_id": "other-topic"},
            )
            assert rejected["reason"] == "discovery_save_rejected"
            story = await save("story", "story", story_patch)
            story_id = story["entity"]["id"]
            assert story["entity"]["created_by"] == executor.actor_id and story["entity"]["status"] == "draft"
            assert story == await save("story", "story", story_patch)
            current_actor = ActorContext(
                executor.actor_id, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read"],
            )
            await expect_error("POLICY_BLOCKED", "pulse_discovery_save", kind="story",
                               request_id="story", patch=story_patch)
            current_actor = ActorContext(
                executor.actor_id, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "story.entity.read"],
            )
            assert story == await save("story", "story", story_patch)
            current_actor = executor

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
            assert duplicate[0]["entity"]["version"] == idea["entity"]["version"] + 1
            assert duplicate[0]["entity"]["labels"] == ["orders"]
            assert (await expect_error(
                "CONFLICT", "pulse_discovery_save", kind="ideation", request_id="idea-label", entity_id=idea_id,
                expected_revision=idea["revision"], patch={"labels": []},
            ))["reason"] == "request_id_reused"
            edits = [
                dict(kind="ideation", entity_id=idea_id, expected_revision=duplicate[0]["revision"],
                     request_id=f"idea-edit-{index}", patch={"problem_statement": statement})
                for index, statement in enumerate(("Track missing order state", "Track delayed order state"))
            ]
            attempts = await asyncio.gather(*(call("pulse_discovery_save", **edit) for edit in edits))
            winner, = [index for index, response in enumerate(attempts) if not response.isError]
            conflict = attempts[1 - winner].structuredContent["error"]
            assert (
                conflict["code"], conflict["details"], conflict["retryable"]
            ) == ("CONFLICT", {"reason": "discovery_revision_changed"}, True)
            winner_response = attempts[winner].structuredContent
            stored = await rest.get(f"/ideations/{idea_id}")
            assert stored.status_code == 200, stored.text
            assert stored.json()["problem_statement"] == edits[winner]["patch"]["problem_statement"]
            assert stored.json()["version"] == duplicate[0]["entity"]["version"] + 1
            assert winner_response == await success("pulse_discovery_save", **edits[winner])

            link = dict(source=story_ref, target={"type": "ideation", "id": idea_id},
                        relation_type="feeds_ideation", operation="add", request_id="link",
                        expected_revision=ready["revision"])
            await expect_error("NOT_FOUND", "pulse_relation_save",
                               **{**link, "target": {"type": "ideation", "id": "other-idea"}})
            linked = await success("pulse_relation_save", **link)
            assert linked == await success("pulse_relation_save", **link)
            current_actor = ActorContext(
                executor.actor_id, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "story.entity.read"],
            )
            await expect_error("POLICY_BLOCKED", "pulse_relation_save", **link)
            current_actor = ActorContext(
                executor.actor_id, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "story.entity.read", "ideation.entity.read"],
            )
            assert linked == await success("pulse_relation_save", **link)
            current_actor = executor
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
            target = {"type": "ideation", "id": idea_id}
            source_note = await success(
                "pulse_resource_save", scope_ref=target, resource_type="knowledge", request_id="idea-notes",
                content="# Order status notes", patch={"title": "Order status notes"},
            )

            refinement_patch = {
                "title": "Refine order status", "description": "Use the current state", "in_scope": ["Show status"],
                "delivery_context": "greenfield", "ideation_id": idea_id,
                "kb_ids": [source_note["resource"]["id"]],
            }
            await expect_error("NOT_FOUND", "pulse_discovery_save", request_id="foreign-parent", kind="refinement",
                               patch={**refinement_patch, "ideation_id": "other-idea"})
            early_refinement = await expect_error(
                "POLICY_BLOCKED", "pulse_discovery_save", request_id="refinement", kind="refinement",
                patch=refinement_patch,
            )
            assert early_refinement["reason"] == "refinement_ideation_not_done"
            async with factory.begin() as session:
                resources = CommunitySqlAlchemyResourceGateAdapter(session)
                for resource in ("architecture", "mockup"):
                    await resources.save_not_applicable("work", "ideation", idea_id, resource, "owner",
                                                        justification="Text change", source_channel="test")
            current_idea = await success("pulse_next", target_type="ideation", target_id=idea_id)
            command = current_idea["next_transition"]
            assert command["tool"] == "pulse_transition"
            assert command["arguments"]["action"] == "evaluate"
            assert command["required_fields"] == ["request_id"]
            assessment = {"score": 0, "summary": "The current scope defines the response.",
                          "scope": {"domains": 1, "domains_justification": "Order status.",
                                    "dependencies": 1, "dependencies_justification": "Existing order lookup."}}
            premature = await expect_error(
                "POLICY_BLOCKED", "pulse_transition", **{**command["arguments"], "action": "record_ambiguity"},
                request_id="too-early-to-assess", ambiguity_assessment=assessment,
            )
            assert premature["reason"] == "assessment_requires_evaluating"
            evaluated = await success(command["tool"], **command["arguments"], request_id="evaluate")
            locked = await expect_error(
                "POLICY_BLOCKED", "pulse_discovery_save", kind="ideation", request_id="locked", entity_id=idea_id,
                expected_revision=evaluated["revision"], patch={"description": "Rework"},
            )
            assert locked["reason"] == "subject_edit_requires_draft"
            without_authority = await success("pulse_next", target_type="ideation", target_id=idea_id)
            assert "transition:record_ambiguity" not in without_authority["next_actions"]
            async with factory.begin() as session:
                agent = await session.get(Agent, executor.actor_id)
                agent.permission_flags = {**agent.permission_flags, "spec": {"entity": {"edit_fields": True}},
                                          "ideation": {"quality": {"assess": True}}}
            command = (await success("pulse_next", target_type="ideation", target_id=idea_id))["next_transition"]
            assert command["arguments"]["action"] == "record_ambiguity"
            assert command["required_fields"] == ["request_id", "ambiguity_assessment"]
            await success(command["tool"], **command["arguments"], request_id="assessed", ambiguity_assessment=assessment)
            command = (await success("pulse_next", target_type="ideation", target_id=idea_id))["next_transition"]
            assert command["arguments"]["action"] == "complete"
            await success(command["tool"], **command["arguments"], request_id="complete")

            draft_without_scope = await save("refinement", "without-scope", {
                key: value for key, value in refinement_patch.items() if key != "in_scope"
            })
            draft_id = draft_without_scope["entity"]["id"]
            blocked = await expect_error(
                "POLICY_BLOCKED", "pulse_transition", action="evaluate", request_id="evaluate-without-scope",
                entity_ref={"type": "refinement", "id": draft_id}, expected_revision=draft_without_scope["revision"],
            )
            assert blocked["reason"] == "refinement_scope_required"
            assert blocked["field"] == "patch.in_scope"
            assert blocked["remediation"]["arguments"]["entity_id"] == draft_id
            draft_guide = await success("pulse_next", target_type="refinement", target_id=draft_id)
            assert any(item.get("repair", {}).get("fields") == ["patch.in_scope"] for item in draft_guide["pending"])
            assert "next_transition" not in draft_guide
            refinement = await save("refinement", "refinement", refinement_patch)
            assert refinement == await save("refinement", "refinement", refinement_patch)
            refinement_id = refinement["entity"]["id"]
            propagation = refinement["resource_propagation"]
            assert propagation["status"] == "created_with_resources"
            assert propagation["source"] == {"entity_type": "ideation", "entity_id": idea_id}
            assert propagation["target"] == {"entity_type": "refinement", "entity_id": refinement_id}
            assert propagation["counts"] == {"mockup": 0, "knowledge_base": 1, "architecture": 0}
            assert propagation["by_type"]["knowledge_base"] == {"status": "created_with_resources", "copied": 1}
            copied_note, = refinement["entity"]["knowledge_bases"]
            assert copied_note["id"] != source_note["resource"]["id"]
            read_note = await success(
                "pulse_read", target_type="resource", profile="native", target_id=copied_note["id"],
                scope_ref={"type": "refinement", "id": refinement_id}, resource_type="knowledge",
            )
            assert read_note["result"]["preview"]["hash"] == source_note["preview"]["hash"]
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
                    "work", "agent", executor.actor_id, "pulse_discovery_save", "refinement-edit",
                )) is None
            before_retry = await success("pulse_read", target_type="refinement", target_id=refinement_id, profile="full")
            assert before_retry["result"]["description"] == original_description
            updated = await success("pulse_discovery_save", **edit)
            assert "resource_propagation" not in updated
            assert updated["entity"]["description"] is None
            assert updated["entity"]["in_scope"] == ["Show status"]
            early_spec = await expect_error(
                "POLICY_BLOCKED", "pulse_spec_save", request_id="before-refinement-done",
                patch={"title": "Order status implementation", "refinement_id": refinement_id},
            )
            assert early_spec["reason"] == "spec_refinement_not_done"
            assert updated["revision"] != refinement["revision"]
            read = await success("pulse_read", target_type="refinement", target_id=refinement_id, profile="full")
            assert read["result"] == updated["entity"]

            agent = SimpleNamespace(
                agent_id=executor.actor_id, agent_name="Executor", realm_id="local",
                permissions=["board.read", "ideation.entity.read", "refinement.entity.read"],
            )
            with monkeypatch.context() as native_context:
                native_context.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=agent))
                native_context.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uow_factory)
                for kind, identity, extra_fields in (
                    ("ideation", idea_id, ("problem_statement", "proposed_approach", "scope_assessment", "complexity")),
                    ("refinement", refinement_id, ("ideation_id", "in_scope", "out_of_scope", "analysis", "decisions")),
                ):
                    native_tool = await native_mcp.mcp.get_tool(f"okto_pulse_get_{kind}")
                    native = json.loads(await native_tool.fn(**{"board_id": "work", f"{kind}_id": identity}))
                    assert native.get("id") == identity, native
                    response = await rest.get(f"/{kind}s/{identity}")
                    assert response.status_code == 200, response.text
                    lite = await success("pulse_read", target_type=kind, target_id=identity, profile="full")
                    assert lite["provenance"] == [{"type": kind, "id": identity}]
                    fields = ("id", "board_id", "title", "description", "status", "edition", "version",
                              "assignee_id", "created_by", "labels", *extra_fields)
                    # The native MCP DTO is a subset of the full entity shown by the newer clients.
                    for detail in (response.json(), lite["result"]):
                        assert {key: detail[key] for key in fields} == {key: native[key] for key in fields}
                        assert detail["qa_items"] == native["qa_items"]
                        assert detail["specs"] == native["specs"]
                        if kind == "ideation":
                            assert {item["id"] for item in native["refinements"]} == {draft_id, refinement_id}
                            assert {item["id"] for item in detail["refinements"]} == {draft_id, refinement_id}
                        else:
                            assert detail["ideation_id"] == idea_id
                denied = await rest.get("/ideations/other-idea")
                assert denied.status_code == 404
                native_ideation = await native_mcp.mcp.get_tool("okto_pulse_get_ideation")
                assert json.loads(await native_ideation.fn(board_id="work", ideation_id="other-idea")) == {
                    "error": "Ideation not found",
                }
                await expect_error("NOT_FOUND", "pulse_read", target_type="ideation", target_id="other-idea", profile="full")

                agent.permissions = list(_BOARD_OPERATIONS)
                writes = (
                    ("story", {
                        "topic_id": topic_ids[0], "title": "Return order", "description": "Check\nthen return",
                        "actor": "Operator", "goal": "Return an order", "benefit": "Keep stock correct",
                        "labels": ["returns"], "status": "draft",
                    }, {"topic_id": topic_ids[1], "title": "Return ordered item", "description": "Scan and return",
                        "actor": "Warehouse operator", "goal": "Return the item", "benefit": "Count stock", "labels": []}),
                    ("ideation", {
                        "title": "Return workflow", "description": "Support a return", "problem_statement": "Missing status",
                        "proposed_approach": "Persist the status", "assignee_id": executor.actor_id, "labels": ["returns"],
                    }, {"title": "Handle returns", "description": "Track a return", "problem_statement": "Store the status",
                        "proposed_approach": "Use SQLite", "assignee_id": "viewer", "labels": ["reviewed"]}),
                    ("refinement", {
                        **refinement_patch, "title": "Refine returns", "out_of_scope": ["Refunds"], "analysis": "Existing state",
                        "decisions": ["Keep local"], "assignee_id": executor.actor_id, "labels": ["returns"],
                        "architecture_propagation_mode": "reference_only",
                    }, {"title": "Plan returns", "description": "Describe the lifecycle", "in_scope": ["Track returns"],
                        "out_of_scope": ["Credit"], "analysis": "Use native service", "decisions": ["Reuse database"],
                        "delivery_context": "hybrid", "assignee_id": "viewer", "labels": ["reviewed"]}),
                )
                written = {}
                for kind, create_fields, update_fields in writes:
                    collection = "stories" if kind == "story" else f"{kind}s"
                    old_create = getattr(native_mcp, f"okto_pulse_create_{kind}")
                    native_fields = {**create_fields}
                    if kind == "story":
                        native_fields["description"] = r"Check\nthen return"
                    old = json.loads(await old_create.fn(board_id="work", **native_fields))
                    assert old.get("success"), (kind, old)
                    new = await save(kind, f"compare-create-{kind}", create_fields)
                    stable = ("title", "status") if kind == "story" else ("title", "status", "edition")
                    assert {field: old[kind][field] for field in stable} == {
                        field: new["entity"][field] for field in stable
                    }
                    if kind == "refinement":
                        old_propagation = old["resource_propagation"]
                        new_propagation = new["resource_propagation"]
                        assert old_propagation["counts"] == new_propagation["counts"]
                        assert old_propagation["source"] == new_propagation["source"]
                    old_id = old[kind]["id"]
                    new_id = new["entity"]["id"]
                    persisted = await rest.get(f"/{collection}/{old_id}")
                    assert persisted.status_code == 200, persisted.text
                    assert persisted.json()["description"] == new["entity"]["description"], kind
                    if kind != "story":
                        assert persisted.json()["version"] == new["entity"]["version"], kind
                    old_update = getattr(native_mcp, f"okto_pulse_update_{kind}")
                    old_updated = json.loads(await old_update.fn(board_id="work", **{kind + "_id": old_id}, **update_fields))
                    assert old_updated.get("success"), (kind, old_updated)
                    new_updated = await save(kind, f"compare-update-{kind}", update_fields,
                                             entity_id=new_id, expected_revision=new["revision"])
                    actual = await rest.get(f"/{collection}/{old_id}")
                    assert actual.status_code == 200, (kind, actual.text)
                    for field in update_fields:
                        assert new_updated["entity"][field] == actual.json()[field], (kind, field)
                    written[kind] = (old_id, new_id, new_updated["revision"])

                old_story, new_story, new_revision = written["story"]
                old_idea, new_idea, _ = written["ideation"]
                early_story = await expect_error(
                    "POLICY_BLOCKED", "pulse_relation_save", source={"type": "story", "id": new_story},
                    target={"type": "ideation", "id": new_idea}, relation_type="feeds_ideation",
                    operation="add", request_id="before-story-ready", expected_revision=new_revision,
                )
                assert early_story["reason"] == "story_link_requires_ready"
                for state in ("triage", "ready"):
                    moved = json.loads(await native_mcp.okto_pulse_move_story.fn(
                        board_id="work", story_id=old_story, status=state,
                    ))
                    assert moved["story"]["status"] == state, moved
                for action in ("evaluate", "complete"):
                    moved = await success("pulse_transition", entity_ref={"type": "story", "id": new_story},
                                          action=action, request_id=f"compare-{action}", expected_revision=new_revision)
                    new_revision = moved["revision"]
                old_relation = json.loads(await native_mcp.okto_pulse_link_story_to_ideation.fn(
                    board_id="work", story_id=old_story, ideation_id=old_idea,
                ))
                new_relation = await success(
                    "pulse_relation_save", source={"type": "story", "id": new_story},
                    target={"type": "ideation", "id": new_idea}, relation_type="feeds_ideation",
                    operation="add", request_id="compare-link-story", expected_revision=new_revision,
                )
                assert old_relation["link"]["story_id"] == old_story and old_relation["link"]["ideation_id"] == old_idea
                linked_story = await rest.get(f"/stories/{new_story}")
                assert linked_story.status_code == 200
                assert linked_story.json()["status"] == old_relation["story"]["status"] == "converted"
                assert linked_story.json()["ideation_links"][0]["id"] == new_relation["relation"]["id"]

            async def refinement_next():
                return await success("pulse_next", target_type="refinement", target_id=refinement_id)

            guide = await refinement_next()
            research = guide["research_decisions"]
            assert research["open_count"] == 0
            assert "transition:evaluating" in guide["next_actions"]
            assert research["save"]["tool"] == "pulse_decision_save"
            research_input = {
                **research["save"]["arguments"], "request_id": "research-status-source",
                "patch": {"unknown": "Which source owns the order status?", "status": "investigating",
                          "rationale": "Read the status contract and compare the two sources.",
                          "alternatives": ["Order record", "Status history"]},
            }
            opened = await success("pulse_decision_save", **research_input)
            assert opened["research_decision"]["content"]["anchor"] == {
                "anchor_type": "refinement", "anchor_ref": refinement_id,
            }
            guide = await refinement_next()
            assert guide["research_decisions"]["open_count"] == 1
            item, = [item for item in guide["pending"] if item["kind"] == "research_decision"]
            assert item["blocking"] is False and "Read the status contract" in item["reason"]
            assert item["command"]["arguments"]["decision_id"] == opened["research_decision"]["decision_id"]
            assert "transition:evaluating" in guide["next_actions"]
            current_actor = ActorContext(
                executor.actor_id, "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "refinement.entity.read"],
            )
            assert "research_decisions" not in await refinement_next()
            await expect_error("POLICY_BLOCKED", "pulse_read", **research["read"]["arguments"])
            current_actor = executor

            resolution = {
                **item["command"]["arguments"], "request_id": "resolve-status-source",
                "patch": {"status": "resolved", "decision": "Read the order record.",
                          "rationale": "The status contract identifies the Order as the source.",
                          "confidence": 0.9},
            }
            invalid = await expect_error("VALIDATION_ERROR", "pulse_decision_save", **resolution)
            assert invalid["reason"] == "resolved_research_evidence_required"
            resolution["patch"]["evidence_refs"] = ["docs/order-status.md"]
            resolved = await success("pulse_decision_save", **resolution)
            assert resolved["research_decision"]["head_revision"] == 2
            assert await success("pulse_decision_save", **research_input) == opened
            assert await success("pulse_decision_save", **resolution) == resolved
            listed = await success("pulse_read", **research["read"]["arguments"], limit=1)
            assert listed["result"]["items"] == [resolved["research_decision"]]
            assert (await refinement_next())["research_decisions"]["open_count"] == 0
            ledger = await rest.get(f"/refinements/{refinement_id}/research-decisions")
            assert ledger.status_code == 200, ledger.text
            entries = ledger.json()["items"]
            assert {entry["id"] for entry in entries} == {
                opened["research_decision"]["entry_id"], resolved["research_decision"]["entry_id"],
            }
            async with factory.begin() as session:
                resources = CommunitySqlAlchemyResourceGateAdapter(session)
                for resource in ("architecture", "mockup"):
                    await resources.save_not_applicable("work", "refinement", refinement_id, resource, "owner",
                                                        justification="Text change", source_channel="test")
            for action in ("evaluate", "complete"):
                await success("pulse_transition", entity_ref={"type": "refinement", "id": refinement_id},
                              action=action, request_id=f"research-refinement-{action}",
                              expected_revision=(await refinement_next())["transition_revision"])
            spec = await success("pulse_spec_save", request_id="spec-from-research", patch={
                "title": "Order status source", "description": "Read the status from the order.",
                "delivery_context": "greenfield", "refinement_id": refinement_id,
            })
            derived = await success("pulse_read", target_type="spec", target_id=spec["spec"]["id"],
                                    profile="research_decisions")
            assert derived["result"]["items"] == [resolved["research_decision"]]
    finally:
        await runtime.engine.dispose()
