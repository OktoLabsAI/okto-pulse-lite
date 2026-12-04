"""BG-01.1 — Board governance settings and resolver."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select


pytestmark = pytest.mark.asyncio


USER_ID = "bg-01-user"


async def _create_board(db, *, settings: dict | None = None):
    from sqlalchemy_test_models import Board

    board = Board(
        id=f"bg-board-{uuid.uuid4().hex[:8]}",
        name="BG Board",
        owner_id=USER_ID,
        settings=settings,
    )
    db.add(board)
    await db.flush()
    return board


async def test_defaults_resolve_without_mutating_stored_settings(db_factory):
    from sqlalchemy_test_models import Board
    from core.models.schemas import BoardSettings
    from core.services.board_governance import BoardGovernanceService

    assert BoardSettings().allow_agent_self_answering is True
    assert BoardSettings().require_full_context_for_critical_actions is True

    async with db_factory() as db:
        board = await _create_board(db, settings={})
        board_id = board.id
        await db.commit()

    async with db_factory() as db:
        resolved = await BoardGovernanceService(db).resolve(board_id)
        assert resolved.allow_agent_self_answering is True
        assert resolved.require_full_context_for_critical_actions is True
        assert resolved.settings["allow_agent_self_answering"] is True
        assert resolved.settings["require_full_context_for_critical_actions"] is True

        stored = await db.get(Board, board_id)
        assert stored is not None
        assert stored.settings == {}


async def test_null_settings_resolve_to_safe_defaults(db_factory):
    from core.services.board_governance import BoardGovernanceService

    async with db_factory() as db:
        board = await _create_board(db, settings=None)
        board_id = board.id
        await db.commit()

    async with db_factory() as db:
        resolved = await BoardGovernanceService(db).resolve(board_id)
        assert resolved.allow_agent_self_answering is True
        assert resolved.require_full_context_for_critical_actions is True


async def test_legacy_self_answer_setting_remains_readable_without_blocking_authorship(db_factory):
    from sqlalchemy_test_models import Board
    from core.services.board_governance import BoardGovernanceService

    historical = {"allow_agent_self_answering": False}
    async with db_factory() as db:
        board = await _create_board(db, settings=historical)
        board_id = board.id
        await db.commit()

    async with db_factory() as db:
        resolved = await BoardGovernanceService(db).resolve(board_id)
        assert resolved.allow_agent_self_answering is True
        assert resolved.settings["allow_agent_self_answering"] is False
        BoardGovernanceService.authorize_qa_answer(
            resolved.settings, asked_by=USER_ID, answered_by=USER_ID,
        )
        stored = await db.get(Board, board_id)
        assert stored is not None
        assert stored.settings == historical


@pytest.mark.parametrize("retired_value", [False, True])
async def test_retired_role_separation_is_refused_without_mutating_settings(db_factory, retired_value):
    from pydantic import ValidationError
    from sqlalchemy_test_models import Board
    from core.services.board_governance import BoardGovernanceService

    async with db_factory() as db:
        board = await _create_board(db, settings={"qa_require_role_separation": retired_value})
        board_id = board.id
        await db.commit()
    async with db_factory() as db:
        with pytest.raises(ValidationError, match="qa_require_role_separation_removed"):
            await BoardGovernanceService(db).resolve(board_id)
        stored = await db.get(Board, board_id)
        assert stored.settings == {"qa_require_role_separation": retired_value}


async def test_board_update_merges_partial_governance_settings_and_logs_safe_event(db_factory):
    from sqlalchemy_test_models import ActivityLog, Board
    from core.models.schemas import BoardUpdate
    from core.services.main import BoardService

    async with db_factory() as db:
        board = await _create_board(
            db,
            settings={
                "skip_test_coverage_global": True,
                "require_full_context_for_critical_actions": True,
            },
        )
        board_id = board.id
        await db.commit()

    async with db_factory() as db:
        service = BoardService(db)
        update = BoardUpdate.model_validate(
            {"settings": {"require_full_context_for_critical_actions": False}}
        )
        updated = await service.update_board(board_id, USER_ID, update)
        assert updated is not None
        await db.commit()

    async with db_factory() as db:
        stored = await db.get(Board, board_id)
        assert stored is not None
        assert stored.settings["skip_test_coverage_global"] is True
        assert stored.settings["allow_agent_self_answering"] is True
        assert stored.settings["require_full_context_for_critical_actions"] is False

        rows = (
            await db.execute(
                select(ActivityLog)
                .where(
                    ActivityLog.board_id == board_id,
                    ActivityLog.action == "board_governance_setting_changed",
                )
                .order_by(ActivityLog.created_at.asc())
            )
        ).scalars().all()
        assert len(rows) == 1
        details = rows[0].details
        assert details == {
            "metric_name": "board_governance_setting_changed_total",
            "board_id": board_id,
            "actor_id": USER_ID,
            "setting_key": "require_full_context_for_critical_actions",
            "old_effective_value": True,
            "new_effective_value": False,
            "surface": "board_patch",
            "outcome": "changed",
        }


async def test_board_settings_no_longer_expose_retired_cognitive_inference_config():
    from core.models.schemas import BoardSettings

    assert "cognitive_llm_config" not in BoardSettings.model_fields
    assert "cognitive_llm_config" not in BoardSettings.model_json_schema()["properties"]
    assert "cognitive_llm_config" not in BoardSettings().model_dump()


@pytest.mark.parametrize("retired_value", [None, {}, {"provider": "openai", "model": "x"}])
async def test_removed_cognitive_inference_settings_are_refused_without_conversion(retired_value):
    from pydantic import ValidationError
    from core.models.schemas import BoardSettings

    settings = {"cognitive_llm_config": retired_value}
    with pytest.raises(ValidationError, match="cognitive_llm_config_removed"):
        BoardSettings.model_validate(settings)
    assert settings == {"cognitive_llm_config": retired_value}
