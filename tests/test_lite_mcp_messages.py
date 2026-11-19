import asyncio

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardType
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board, Card, Ideation, LiteMutationReceiptRow, Refinement
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import comments, ideations, qa, refinements, specs
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_messages

from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_native_message_threads_across_rest_and_lite_mcp(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'threads.db'}")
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
    planning = ("ideation", "refinement", "spec")
    permissions = [
        "board.read", "card.entity.read", "card.qa.ask", "card.qa.answer", "card.qa.read",
        "ideation.move.draft_to_evaluating",
        *(f"card.comments.{action}" for action in ("read", "create", "create_choice", "respond_choice")),
        *(f"{kind}.{action}" for kind in planning for action in ("entity.read", "qa.ask", "qa.ask_choice", "qa.answer", "qa.read")),
    ]
    owner = ActorContext("owner", "mcp", actor_name="Owner", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=permissions)
    reader = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "card.entity.read", "card.comments.read"])
    current_actor = owner

    async def resolve_actor(board_id):
        return current_actor if board_id == "work" else None

    def open_uow(actor):
        return uow_factory(actor=actor)

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    app = FastAPI()
    for module, prefix in ((ideations, ""), (refinements, ""), (specs, ""), (qa, "/qa"), (comments, "/comments")):
        app.include_router(module.router, prefix=prefix)
        app.dependency_overrides[module.require_user] = lambda: "owner"
        app.dependency_overrides[module.get_unit_of_work] = rest_uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Delivery", owner_id="owner", realm_id="local",
                      settings={"allow_agent_self_answering": False, "require_full_context_for_critical_actions": False}),
                Board(id="foreign", name="Other board", owner_id="elsewhere", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Ideation(id="idea", board_id="work", title="Idea", created_by="owner"),
                _draft_spec(owner, "spec"),
                Card(id="task", board_id="work", title="Task", created_by="owner"),
                Card(id="bug", board_id="work", title="Bug", card_type=CardType.BUG, created_by="owner"),
                Card(id="hidden", board_id="foreign", title="Hidden", created_by="elsewhere"),
            ])
            await session.flush()
            session.add(Refinement(id="plan", board_id="work", ideation_id="idea", title="Plan",
                                   delivery_context="greenfield", created_by="owner"))

        async with (Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def tool(name, **arguments):
                return await mcp.call_tool_mcp(name, {"board_id": "work", **arguments})

            async def success(name, **arguments):
                result = await tool(name, **arguments)
                assert not result.isError, result.content
                return result.structuredContent

            async def error(code, name, **arguments):
                result = await tool(name, **arguments)
                assert result.isError, result.content
                assert result.structuredContent["error"]["code"] == code, result.structuredContent
                return result.structuredContent["error"]["details"]

            async def read(scope, profile="questions", **page):
                return await success("pulse_read", target_type=scope["type"], target_id=scope["id"], profile=profile, **page)

            task = {"type": "task", "id": "task"}
            bug = {"type": "bug", "id": "bug"}
            await error("NOT_FOUND", "pulse_message_post", scope_ref={"type": "test", "id": "task"},
                        message_type="question", request_id="wrong-type", body="Hidden?")
            await error("NOT_FOUND", "pulse_message_post", scope_ref={"type": "task", "id": "hidden"},
                        message_type="question", request_id="other-board", body="Hidden?")
            current_actor = reader
            await error("POLICY_BLOCKED", "pulse_message_post", scope_ref=task, message_type="comment",
                        request_id="denied", body="Attempt")
            await error("POLICY_BLOCKED", "pulse_read", target_type="task", target_id="task", profile="questions")
            assert (await read(task, "discussion"))["result"]["total_hint"] == 0
            current_actor = owner

            request = dict(scope_ref=task, message_type="question", request_id="mcp-question", body="Which revision?")
            question = await success("pulse_message_post", **request)
            assert question == await success("pulse_message_post", **request)
            native = await rest.post("/qa/card/task", json={"question": "Where is the input?"})
            assert native.status_code == 201, native.text
            await error("CONFLICT", "pulse_message_post", scope_ref=task, message_type="answer",
                        request_id="stale", body="Use current", reply_to=question["message"]["id"],
                        expected_revision=question["thread_revision"])
            page = await read(task, limit=1)
            second = await read(task, limit=1, cursor=page["result"]["next_cursor"])
            assert page["revision"] == second["revision"]
            assert {page["result"]["items"][0]["id"], second["result"]["items"][0]["id"]} == {
                question["message"]["id"], native.json()["id"],
            }
            await error("NOT_FOUND", "pulse_message_post", scope_ref=bug, message_type="answer",
                        request_id="wrong-parent", reply_to=question["message"]["id"], body="Wrong card",
                        expected_revision=(await read(bug))["revision"])
            answer = dict(scope_ref=task, message_type="answer", request_id="answer", reply_to=question["message"]["id"],
                          body="Use the current revision", expected_revision=page["revision"])
            first, duplicate = await asyncio.gather(*(success("pulse_message_post", **answer) for _ in range(2)))
            assert first == duplicate
            assert first["message"]["asked_by"] == first["message"]["answered_by"] == "owner"
            assert (await read(task))["revision"] == first["thread_revision"]
            assert (await error(
                "CONFLICT", "pulse_read", target_type="task", target_id="task", profile="questions",
                limit=1, cursor=page["result"]["next_cursor"],
            ))["reason"] == "thread_revision_changed"

            choices = [
                {"id": "current", "label": "Current revision", "recommended": True, "tradeoff": "Requires refresh"},
                {"id": "previous", "label": "Previous revision"},
            ]
            for kind, identity, prefix in (
                ("ideation", "idea", "ideations"), ("refinement", "plan", "refinements"), ("spec", "spec", "specs"),
            ):
                scope = {"type": kind, "id": identity}
                text = await success("pulse_message_post", scope_ref=scope, message_type="question",
                                     request_id=f"{kind}-text", body="What changed?")
                await success("pulse_message_post", scope_ref=scope, message_type="answer",
                              request_id=f"{kind}-answer-text", body="Description", reply_to=text["message"]["id"],
                              expected_revision=text["thread_revision"])
                choice = await success("pulse_message_post", scope_ref=scope, message_type="choice",
                                       request_id=f"{kind}-choice", body="Which revision?", choices=choices)
                args = dict(scope_ref=scope, message_type="answer", request_id=f"{kind}-answer",
                            reply_to=choice["message"]["id"], expected_revision=choice["thread_revision"])
                info = await error("VALIDATION_ERROR", "pulse_message_post", **args, selected=["missing"])
                assert info["reason"] == "invalid_qa_selection"
                answered = await success("pulse_message_post", **args, selected=["current"])
                assert answered["message"]["selected"] == ["current"]
                assert answered["message"]["choices"][0] == choices[0]
                response = await rest.get(f"/{prefix}/{identity}/qa")
                assert response.status_code == 200, response.text
                assert next(item for item in response.json() if item["id"] == choice["message"]["id"])["selected"] == ["current"]

            idea = {"type": "ideation", "id": "idea"}
            pending = await success("pulse_message_post", scope_ref=idea, message_type="question",
                                    request_id="evaluation-blocker", body="What result is required?")
            guide = await success("pulse_next", target_type="ideation", target_id="idea")
            move = dict(entity_ref=idea, action="evaluate", request_id="evaluate-idea",
                        expected_revision=guide["transition_revision"])
            assert (await error("POLICY_BLOCKED", "pulse_transition", **move))["reason"] == "planning_pending_questions"
            await success("pulse_message_post", scope_ref=idea, message_type="answer",
                          request_id="resolve-evaluation-blocker", reply_to=pending["message"]["id"],
                          expected_revision=pending["thread_revision"], body="Show the active result")
            guide = await success("pulse_next", target_type="ideation", target_id="idea")
            assert (await success("pulse_transition", **{**move, "expected_revision": guide["transition_revision"]}))["state"] == "evaluating"
            assert (await error(
                "POLICY_BLOCKED", "pulse_message_post", scope_ref=idea, message_type="question",
                request_id="evaluating-question", body="Can this change?",
            ))["reason"] == "subject_edit_requires_draft"

            comment = await success("pulse_message_post", scope_ref=bug, message_type="comment",
                                    request_id="comment", body="Observed a regression")
            assert comment["message"]["content"] == "Observed a regression"
            poll = await success("pulse_message_post", scope_ref=bug, message_type="choice",
                                 request_id="poll", body="What should we verify?", choices=choices,
                                 choice_mode="multi_choice", allow_free_text=True)
            poll_response = await success(
                "pulse_message_post", scope_ref=bug, message_type="answer", reply_kind="choice_comment",
                request_id="poll-answer", reply_to=poll["message"]["id"], expected_revision=poll["thread_revision"],
                selected=["current", "previous"], body="Compare both",
            )
            assert poll_response["message"]["responses"][0]["free_text"] == "Compare both"
            poll_url = f"/comments/{poll['message']['id']}/respond"
            changed = await rest.post(poll_url, json={"selected": ["previous"]})
            assert changed.status_code == 200, changed.text
            view = await read(bug, "discussion")
            assert poll_response["thread_revision"] != view["revision"]
            assert next(item for item in view["result"]["items"] if item["id"] == poll["message"]["id"])["responses"][0]["selected"] == ["previous"]
            repeated = await rest.post(poll_url, json={"selected": ["previous"]})
            assert repeated.status_code == 200, repeated.text
            refreshed = await read(bug, "discussion")
            assert view["revision"] != refreshed["revision"]

            original_snapshot = lite_mcp_messages._thread_snapshot

            async def invalid_snapshot(*args, **kwargs):
                revision, items, count, focused = await original_snapshot(*args, **kwargs)
                return revision, items, count, {} if kwargs.get("focus") else focused

            rollback = dict(scope_ref=bug, message_type="comment", request_id="rollback", body="Atomic write")
            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_messages, "_thread_snapshot", invalid_snapshot)
                assert (await tool("pulse_message_post", **rollback)).isError
            async with factory() as session:
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_message_post", "rollback",
                )) is None
            assert (await read(bug, "discussion")) == refreshed
            saved = await success("pulse_message_post", **rollback)
            assert saved["message"]["content"] == "Atomic write"
    finally:
        await runtime.engine.dispose()
