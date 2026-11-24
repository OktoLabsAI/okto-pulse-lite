import json

import pytest

from core.domain.realm import RealmScope
from core.mcp import server as legacy
from pulse_lite.adapters.sqlalchemy_models import Card, Comment, Ideation, Refinement

from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports  # noqa: F401


async def _native(name, **arguments):
    tool = getattr(legacy, f"okto_pulse_{name}")
    return json.loads(await tool.fn(board_id="work", **arguments))


async def _seed(actor, factory):
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add_all([
            Ideation(id="thread-idea", board_id="work", title="Idea", created_by=actor.actor_id),
            _draft_spec(actor, "thread-spec"),
            Card(id="thread-card", board_id="work", title="Card", created_by=actor.actor_id),
        ])
        await session.flush()
        session.add(Refinement(id="thread-plan", board_id="work", ideation_id="thread-idea",
                               title="Plan", delivery_context="greenfield", created_by=actor.actor_id))
        session.add(Comment(id="foreign-poll", card_id="foreign", author_id=actor.actor_id,
                            content="Other Board", comment_type="choice", choices=[{"id": "other", "label": "Other"}]))


@pytest.mark.asyncio
async def test_planning_conversations_and_filters_match_native_mcp(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    await _seed(actor, factory)

    async def call(tool, **request):
        response = await mcp.call_tool_mcp(tool, {"board_id": "work", **request})
        assert not response.isError, response.content
        return response.structuredContent

    for kind, identity, prefix in (
        ("card", "thread-card", "qa/card"),
        ("ideation", "thread-idea", "ideations"),
        ("refinement", "thread-plan", "refinements"),
        ("spec", "thread-spec", "specs"),
    ):
        scope = {"type": kind, "id": identity}
        read = {"target_type": kind, "target_id": identity, "profile": "questions"}
        old_question = await _native("ask", target_type=kind, parent_id=identity, question="What was saved?")
        assert old_question.get("success"), old_question
        new_question = await call("pulse_message_post", scope_ref=scope, message_type="question",
                                  request_id=f"{kind}-question", body="What was saved?")
        assert new_question["message"]["question"] == old_question["qa"]["question"]
        assert new_question["message"]["asked_by"] == old_question["qa"]["asked_by"]

        old_answer_name = "answer_question" if kind == "card" else f"answer_{kind}_question"
        old_scope = {} if kind == "card" else {f"{kind}_id": identity}
        old_answer = await _native(old_answer_name, **old_scope, qa_id=old_question["qa"]["id"], answer="The draft")
        assert old_answer.get("success"), old_answer
        current = await call("pulse_read", **read)
        new_answer = await call("pulse_message_post", scope_ref=scope, message_type="answer",
                                request_id=f"{kind}-text-answer", reply_to=new_question["message"]["id"],
                                expected_revision=current["revision"], body="The draft")
        for field in ("question", "answer", "answered_by"):
            assert new_answer["message"][field] == old_answer["qa"][field]
        if kind == "card":
            continue

        old_options = [{"label": "Carry forward", "recommended": True, "tradeoff": "One version"}]
        options = [{"id": "opt_0", **old_options[0]}]
        old_choice = await _native(f"ask_{kind}_choice_question", **old_scope, question="Which version?",
                                   options=old_options, question_type="single_choice", allow_free_text=True)
        assert old_choice.get("success"), old_choice
        new_choice = await call("pulse_message_post", scope_ref=scope, message_type="choice",
                                request_id=f"{kind}-one-option", choice_mode="single_choice",
                                body="Which version?", choices=options, allow_free_text=True)
        for field in ("question_type", "choices", "allow_free_text"):
            assert new_choice["message"][field] == old_choice["qa"][field]

        old_selected = await _native(old_answer_name, **old_scope, qa_id=old_choice["qa"]["id"], selected=["opt_0"])
        assert old_selected.get("success"), old_selected
        filtered = await call("pulse_read", **read, qa_filter={"status": "open"})
        assert {row["id"] for row in filtered["result"]["items"]} == {new_choice["message"]["id"]}
        new_selected = await call("pulse_message_post", scope_ref=scope, message_type="answer",
                                  request_id=f"{kind}-choice-answer", selected=["opt_0"],
                                  reply_to=new_choice["message"]["id"], expected_revision=filtered["revision"])
        for field in ("question_type", "answer", "selected", "answered_by"):
            assert new_selected["message"][field] == old_selected["qa"][field]

        filters = {"status": "answered", "asked_by": actor.actor_id}
        old_rows = await _native("list_qa", entity_type=kind, entity_id=identity, filters=filters)
        first = await call("pulse_read", **read, qa_filter=filters, limit=2)
        cursor = first["result"]["next_cursor"]
        second = await call("pulse_read", **read, qa_filter=filters, limit=2, cursor=cursor)
        assert first["revision"] == second["revision"] == new_selected["thread_revision"]
        assert first["result"]["total_hint"] == old_rows["count"] == 4
        rows = first["result"]["items"] + second["result"]["items"]
        assert [row["created_at"] for row in rows] == sorted(row["created_at"] for row in rows)
        by_id = {row["id"]: row for row in rows}
        assert len(by_id) == len(rows) == 4
        assert {row["id"] for row in old_rows["qa_items"]} == by_id.keys()
        assert sum(row["answer"] is None for row in rows) == 2
        for old in old_rows["qa_items"]:
            assert old == {field: by_id[old["id"]][field] for field in old}
        response = await rest.get(f"/api/v1/{prefix}/{identity}/qa")
        assert response.status_code == 200, response.text
        assert {row["id"]: row for row in response.json()} == by_id
        bad = await mcp.call_tool_mcp("pulse_read", {"board_id": "work", **read, "cursor": cursor})
        assert bad.isError and bad.structuredContent["error"]["details"]["reason"] == "invalid_thread_cursor"
        assert not (await call("pulse_read", **read, qa_filter={"status": "unanswered"}))["result"]["items"]
        assert not (await call("pulse_read", **read, qa_filter={"asked_by": "other"}))["result"]["items"]


@pytest.mark.asyncio
async def test_card_comments_and_choice_response_lookup_match_native_mcp(validation_transports):
    mcp, _, actor, factory, _ = validation_transports
    await _seed(actor, factory)

    async def call(tool, **request):
        response = await mcp.call_tool_mcp(tool, {"board_id": "work", **request})
        assert not response.isError, response.content
        return response.structuredContent

    card = {"type": "card", "id": "thread-card"}
    read = {"target_type": "card", "target_id": card["id"], "profile": "discussion"}
    old_comment = await _native("add_comment", card_id=card["id"], content="A draft was saved")
    new_comment = await call("pulse_message_post", scope_ref=card, message_type="comment",
                             request_id="post-comment", body="A draft was saved")
    assert old_comment.get("success"), old_comment
    for field in ("content", "author_id"):
        assert old_comment["comment"][field] == new_comment["message"][field]

    choices = [{"label": "The draft", "recommended": False, "tradeoff": None}]
    old_poll = await _native("add_choice_comment", card_id=card["id"], question="Which copy?",
                             options=choices, comment_type="multi_choice", allow_free_text=True)
    assert old_poll.get("success"), old_poll
    new_poll = await call("pulse_message_post", scope_ref=card, message_type="choice",
                          request_id="post-poll", body="Which copy?", choices=[{"id": "opt_0", **choices[0]}],
                          choice_mode="multi_choice", allow_free_text=True)
    for field in ("comment_type", "content", "choices", "allow_free_text"):
        assert old_poll["comment"][field] == new_poll["message"][field]

    old_answer = await _native("respond_to_choice", comment_id=old_poll["comment"]["id"],
                               selected=["opt_0"], free_text="Keep a copy")
    assert old_answer.get("success"), old_answer
    focus = {"target_type": "choice_comment", "target_id": new_poll["message"]["id"], "profile": "choice_responses"}
    initial = await call("pulse_read", **focus)
    assert initial["result"]["response_count"] == 0
    assert initial["provenance"] == [card]
    new_answer = await call("pulse_message_post", scope_ref=card, message_type="answer",
                            request_id="answer-poll", reply_kind="choice_comment", reply_to=focus["target_id"],
                            selected=["opt_0"], body="Keep a copy", expected_revision=initial["revision"])
    assert new_answer["message"]["responses"][0]["selected"] == old_answer["comment"]["responses"][0]["selected"]
    assert new_answer["message"]["responses"][0]["free_text"] == old_answer["comment"]["responses"][0]["free_text"]

    old = await _native("get_choice_responses", comment_id=focus["target_id"])
    current = await call("pulse_read", **focus)
    message = current["result"]["message"]
    assert message == new_answer["message"]
    assert current["result"]["response_count"] == old["response_count"] == 1
    assert message["content"] == old["question"]
    for field in ("id", "comment_type", "choices", "allow_free_text", "responses"):
        assert message[field] == old[field]
    discussion = await call("pulse_read", **read)
    assert discussion["revision"] == current["revision"] == new_answer["thread_revision"]
    old_comments = await _native("list_comments", card_id=card["id"])
    by_id = {row["id"]: row for row in discussion["result"]["items"]}
    assert {item["id"] for item in old_comments} == by_id.keys()
    for item in old_comments:
        for field in ("content", "author_id", "comment_type"):
            assert item[field] == by_id[item["id"]][field]

    errors = []
    for comment_id in ("foreign-poll", "missing", new_comment["message"]["id"]):
        result = await mcp.call_tool_mcp("pulse_read", {"board_id": "work", **focus, "target_id": comment_id})
        assert result.isError and result.structuredContent["error"]["code"] == "NOT_FOUND"
        errors.append(result.structuredContent)
    assert errors[0] == errors[1] == errors[2]
