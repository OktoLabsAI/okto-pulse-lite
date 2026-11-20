"""Native Q&A authorship, Board access and audit behavior under Lite policy."""

from __future__ import annotations

from mcp_runtime_testing import register_mcp_test_runtime

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
import pytest
from sqlalchemy import select
from core.runtime_registry import resolve_unit_of_work_factory

pytestmark = pytest.mark.asyncio

BOARD_ID_ROLE_SEP = "board-qa-role-sep-001"
USER_ASKER = "user-asker-001"
USER_ANSWERER = "user-answerer-001"


# ---------------------------------------------------------------------------
# Helpers to create test fixtures in the DB
# ---------------------------------------------------------------------------


async def _create_board(
    db,
    board_id: str,
    allow_agent_self_answering: bool = False,
):
    """Create a Board with the current self-answering policy."""
    from sqlalchemy_test_models import Board

    settings = {
        "allow_agent_self_answering": allow_agent_self_answering,
    }
    existing = await db.get(Board, board_id)
    if existing:
        # Update settings
        existing.settings = {**(existing.settings or {}), **settings}
        await db.flush()
        return existing

    board = Board(
        id=board_id,
        name=f"Role Sep Test Board {board_id[-4:]}",
        owner_id=USER_ASKER,
        settings=settings,
    )
    db.add(board)
    await db.flush()
    return board


async def _create_spec(db, board_id: str):
    """Create a minimal Spec."""
    from sqlalchemy_test_models import Spec, SpecStatus

    spec_id = str(uuid.uuid4())
    spec = Spec(
        id=spec_id,
        board_id=board_id,
        title="Role Sep Test Spec",
        status=SpecStatus.DRAFT,
        created_by=USER_ASKER,
    )
    db.add(spec)
    await db.flush()
    return spec


async def _create_ideation(db, board_id: str):
    """Create a minimal Ideation (no Story FK required)."""
    from sqlalchemy_test_models import Ideation, IdeationStatus, IdeationComplexity

    ideation_id = str(uuid.uuid4())
    ideation = Ideation(
        id=ideation_id,
        board_id=board_id,
        title="Role Sep Test Ideation",
        status=IdeationStatus.DRAFT,
        complexity=IdeationComplexity.MEDIUM,
        created_by=USER_ASKER,
    )
    db.add(ideation)
    await db.flush()
    return ideation


async def _create_refinement(db, board_id: str, ideation_id: str):
    """Create a minimal Refinement."""
    from sqlalchemy_test_models import Refinement, RefinementStatus

    ref_id = str(uuid.uuid4())
    ref = Refinement(
        id=ref_id,
        board_id=board_id,
        ideation_id=ideation_id,
        title="Role Sep Test Refinement",
        status=RefinementStatus.DRAFT,
        created_by=USER_ASKER,
    )
    db.add(ref)
    await db.flush()
    return ref




async def _create_card(db, board_id: str):
    """Create a minimal Card."""
    from sqlalchemy_test_models import Card, CardStatus, CardType, CardPriority

    card_id = str(uuid.uuid4())
    card = Card(
        id=card_id,
        board_id=board_id,
        title="Role Sep Test Card",
        status=CardStatus.NOT_STARTED,
        card_type=CardType.NORMAL,
        priority=CardPriority.MEDIUM,
        position=0,
        created_by=USER_ASKER,
    )
    db.add(card)
    await db.flush()
    return card


@pytest.mark.parametrize("retired_value", [False, True])
async def test_board_settings_refuses_retired_role_separation(retired_value):
    from pydantic import ValidationError
    from core.models.schemas import BoardSettings

    assert "qa_require_role_separation" not in BoardSettings.model_json_schema()["properties"]
    assert "qa_require_role_separation" not in BoardSettings().model_dump()
    with pytest.raises(ValidationError, match="qa_require_role_separation_removed"):
        BoardSettings.model_validate({"qa_require_role_separation": retired_value})


def _assert_same_actor_answer(qa, answer):
    assert qa is not None
    assert qa.answer == answer
    assert qa.asked_by == qa.answered_by == USER_ASKER
    assert qa.answered_at is not None


async def test_card_qa_preserves_legacy_setting_and_records_same_actor(db_factory):
    """A Card answer keeps both actor fields and the Board's historical flag."""
    from sqlalchemy_test_models import ActivityLog, Board, QAItem
    from core.models.schemas import QAAnswer
    from core.services.main import QAService

    board_id = f"board-ac8-qa-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="What is the expected behavior?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = QAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_id, USER_ASKER, QAAnswer(answer="42")), "42")
        await db.commit()

    async with db_factory() as db:
        _assert_same_actor_answer(await db.get(QAItem, qa_id), "42")
        stored_board = await db.get(Board, board_id)
        assert stored_board.settings["allow_agent_self_answering"] is False
        denial = (
            await db.execute(
                select(ActivityLog).where(
                    ActivityLog.board_id == board_id,
                    ActivityLog.action == "qa_self_answer_denied",
                )
            )
        ).scalar_one_or_none()
        assert denial is None


async def test_spec_qa_accepts_same_actor_with_stored_allow_flag(db_factory):
    from sqlalchemy_test_models import SpecQAItem
    from core.models.schemas import SpecQAAnswer
    from core.services.main import SpecQAService

    board_id = f"board-ac8-spec-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(
            db,
            board_id,
            allow_agent_self_answering=True,
        )
        spec = await _create_spec(db, board_id)
        qa = SpecQAItem(
            id=str(uuid.uuid4()),
            spec_id=spec.id,
            question="Is this spec complete?",
            question_type="text",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = SpecQAService(db)
        result = await svc.answer_question(qa_id, USER_ASKER, SpecQAAnswer(answer="Yes"))
        _assert_same_actor_answer(result, "Yes")


# ---------------------------------------------------------------------------
# Same-actor answers for native Q&A services with the historical false flag.
# ---------------------------------------------------------------------------


async def test_card_qa_accepts_same_actor_with_legacy_false_flag(db_factory):
    from sqlalchemy_test_models import QAItem
    from core.models.schemas import QAAnswer
    from core.services.main import QAService

    board_id = f"board-ac9-qa-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="What is the expected behavior?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = QAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_id, USER_ASKER, QAAnswer(answer="42")), "42")


async def test_spec_qa_accepts_same_actor_with_legacy_false_flag(db_factory):
    from sqlalchemy_test_models import SpecQAItem
    from core.models.schemas import SpecQAAnswer
    from core.services.main import SpecQAService

    board_id = f"board-ac9-spec-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        spec = await _create_spec(db, board_id)
        qa = SpecQAItem(
            id=str(uuid.uuid4()),
            spec_id=spec.id,
            question="Is this spec complete?",
            question_type="text",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = SpecQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_id, USER_ASKER, SpecQAAnswer(answer="Yes")), "Yes")


async def test_ideation_qa_accepts_same_actor_with_legacy_false_flag(db_factory):
    from sqlalchemy_test_models import IdeationQAItem
    from core.models.schemas import IdeationQAAnswer
    from core.services.main import IdeationQAService

    board_id = f"board-ac9-ideation-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        ideation = await _create_ideation(db, board_id)
        qa = IdeationQAItem(
            id=str(uuid.uuid4()),
            ideation_id=ideation.id,
            question="Does this approach make sense?",
            question_type="text",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = IdeationQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_id, USER_ASKER, IdeationQAAnswer(answer="Yes")), "Yes")


async def test_refinement_qa_accepts_same_actor_with_legacy_false_flag(db_factory):
    from sqlalchemy_test_models import RefinementQAItem
    from core.models.schemas import RefinementQAAnswer
    from core.services.main import RefinementQAService

    board_id = f"board-ac9-ref-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        ideation = await _create_ideation(db, board_id)
        ref = await _create_refinement(db, board_id, ideation.id)
        qa = RefinementQAItem(
            id=str(uuid.uuid4()),
            refinement_id=ref.id,
            question="Is this approach technically sound?",
            question_type="text",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = RefinementQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_id, USER_ASKER, RefinementQAAnswer(answer="Yes")), "Yes")




# ---------------------------------------------------------------------------
# Multiple authors with the historical false flag.
# ---------------------------------------------------------------------------


async def test_ac10_qa_service_flag_on_different_principal_accepted(db_factory):
    """Card Q&A records a separate responder when a second actor answers."""
    from sqlalchemy_test_models import QAItem
    from core.models.schemas import QAAnswer
    from core.services.main import QAService

    board_id = f"board-ac10-qa-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="What is the expected behavior?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = QAService(db)
        # Different user answering — should succeed
        result = await svc.answer_question(qa_id, USER_ANSWERER, QAAnswer(answer="42"))
        assert result is not None
        assert result.answered_by == USER_ANSWERER


async def test_ac10_spec_qa_service_flag_on_different_principal_accepted(db_factory):
    """Spec Q&A records a separate responder when a second actor answers."""
    from sqlalchemy_test_models import SpecQAItem
    from core.models.schemas import SpecQAAnswer
    from core.services.main import SpecQAService

    board_id = f"board-ac10-spec-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        spec = await _create_spec(db, board_id)
        qa = SpecQAItem(
            id=str(uuid.uuid4()),
            spec_id=spec.id,
            question="Is this spec complete?",
            question_type="text",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        svc = SpecQAService(db)
        result = await svc.answer_question(qa_id, USER_ANSWERER, SpecQAAnswer(answer="Yes"))
        assert result is not None
        assert result.answered_by == USER_ANSWERER


# ---------------------------------------------------------------------------
# Combined check on one Board.
# ---------------------------------------------------------------------------


async def test_all_active_qa_services_record_same_actor_on_one_board(db_factory):
    from sqlalchemy_test_models import (
        QAItem, SpecQAItem, IdeationQAItem, RefinementQAItem,
    )
    from core.models.schemas import QAAnswer, SpecQAAnswer, IdeationQAAnswer, RefinementQAAnswer
    from core.services.main import (
        QAService, SpecQAService, IdeationQAService, RefinementQAService,
    )

    board_id = f"board-ac11-active-{uuid.uuid4().hex[:8]}"

    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        spec = await _create_spec(db, board_id)
        ideation = await _create_ideation(db, board_id)
        ref = await _create_refinement(db, board_id, ideation.id)

        qa_card = QAItem(id=str(uuid.uuid4()), card_id=card.id, question="Q?", asked_by=USER_ASKER)
        qa_spec = SpecQAItem(id=str(uuid.uuid4()), spec_id=spec.id, question="Q?", question_type="text", asked_by=USER_ASKER)
        qa_idea = IdeationQAItem(id=str(uuid.uuid4()), ideation_id=ideation.id, question="Q?", question_type="text", asked_by=USER_ASKER)
        qa_ref = RefinementQAItem(id=str(uuid.uuid4()), refinement_id=ref.id, question="Q?", question_type="text", asked_by=USER_ASKER)

        for obj in [qa_card, qa_spec, qa_idea, qa_ref]:
            db.add(obj)
        await db.commit()

        qa_card_id = qa_card.id
        qa_spec_id = qa_spec.id
        qa_idea_id = qa_idea.id
        qa_ref_id = qa_ref.id

    async with db_factory() as db:
        svc = QAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_card_id, USER_ASKER, QAAnswer(answer="x")), "x")

    async with db_factory() as db:
        svc = SpecQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_spec_id, USER_ASKER, SpecQAAnswer(answer="x")), "x")

    async with db_factory() as db:
        svc = IdeationQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_idea_id, USER_ASKER, IdeationQAAnswer(answer="x")), "x")

    async with db_factory() as db:
        svc = RefinementQAService(db)
        _assert_same_actor_answer(await svc.answer_question(qa_ref_id, USER_ASKER, RefinementQAAnswer(answer="x")), "x")

# ---------------------------------------------------------------------------
# Native transport boundaries and audit.
# ---------------------------------------------------------------------------


async def test_rest_card_qa_hides_questions_on_an_inaccessible_board(db_factory):
    from pulse_lite.api.qa import answer_question as answer_card_question
    from sqlalchemy_test_models import QAItem
    from core.models.schemas import QAAnswer

    board_id = f"board-out-of-scope-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="What does this Card require?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        with pytest.raises(HTTPException) as exc_info:
            await answer_card_question(
                qa_id, QAAnswer(answer="Outside the Board"), user_id=USER_ANSWERER,
                db=resolve_unit_of_work_factory().wrap(db),
            )
        assert exc_info.value.status_code == 404
        stored_qa = await db.get(QAItem, qa_id)
        assert stored_qa.answer is None
        assert stored_qa.answered_by is None


async def test_rest_card_qa_answer_records_same_actor_and_audit(db_factory):
    from pulse_lite.api.qa import answer_question as answer_card_question
    from sqlalchemy_test_models import ActivityLog, QAItem
    from core.models.schemas import QAAnswer

    board_id = f"board-rest-self-answer-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="Can the asker answer?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    async with db_factory() as db:
        result = await answer_card_question(
            qa_id, QAAnswer(answer="Use the saved value"), user_id=USER_ASKER,
            db=resolve_unit_of_work_factory().wrap(db),
        )
        _assert_same_actor_answer(result, "Use the saved value")

    async with db_factory() as db:
        _assert_same_actor_answer(await db.get(QAItem, qa_id), "Use the saved value")
        event = (
            await db.execute(
                select(ActivityLog).where(
                    ActivityLog.board_id == board_id,
                    ActivityLog.action == "question_answered",
                )
            )
        ).scalar_one()
        assert event.actor_type == "user"
        assert event.actor_id == USER_ASKER
        assert event.details == {"qa_id": qa_id, "answer": "Use the saved value"}


async def test_mcp_card_qa_answer_records_same_actor_and_audit(db_factory):
    from core.mcp import server as mcp_server
    from sqlalchemy_test_models import ActivityLog, QAItem

    board_id = f"board-mcp-self-answer-{uuid.uuid4().hex[:8]}"
    async with db_factory() as db:
        await _create_board(db, board_id)
        card = await _create_card(db, board_id)
        qa = QAItem(
            id=str(uuid.uuid4()),
            card_id=card.id,
            question="Can the MCP agent answer?",
            asked_by=USER_ASKER,
        )
        db.add(qa)
        await db.commit()
        qa_id = qa.id

    register_mcp_test_runtime(db_factory)
    ctx = SimpleNamespace(
        agent_id=USER_ASKER,
        agent_name="self-answering-test-agent",
        board_id=board_id,
        permissions=["*"],
    )
    with patch.object(
        mcp_server, "_get_agent_ctx", AsyncMock(return_value=ctx)
    ), patch.object(mcp_server, "check_permission", return_value=None):
        raw = await mcp_server.okto_pulse_answer_question.fn(
            board_id=board_id,
            qa_id=qa_id,
            answer="Use the saved value",
        )
    payload = json.loads(raw)
    assert payload["success"] is True
    assert payload["qa"] == {
        "id": qa_id, "question": "Can the MCP agent answer?",
        "answer": "Use the saved value", "answered_by": USER_ASKER,
    }

    async with db_factory() as db:
        _assert_same_actor_answer(await db.get(QAItem, qa_id), "Use the saved value")
        event = (
            await db.execute(
                select(ActivityLog).where(
                    ActivityLog.board_id == board_id,
                    ActivityLog.action == "question_answered",
                )
            )
        ).scalar_one()
        assert event.actor_type == "agent"
        assert event.actor_id == USER_ASKER
        assert event.details == {"qa_id": qa_id, "answer": "Use the saved value"}
