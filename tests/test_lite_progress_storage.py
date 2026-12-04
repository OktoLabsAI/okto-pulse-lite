import asyncio

import pytest
from sqlalchemy import event, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.application.use_cases.base import ActorContext
from core.domain.enums import SpecStatus
from core.domain.realm import RealmScope
from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore, LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_models import Base, Board, Card, LiteMutationReceiptRow, Spec
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.adapters.sqlite_verification_currentness import (
    install_verification_currentness_functions, install_verification_currentness_triggers,
)


async def install_scenario_authority(engine):
    """Add the native verification guards to metadata-only test databases."""
    @event.listens_for(engine.sync_engine, "connect")
    def register_functions(connection, _record):
        install_verification_currentness_functions(connection)

    def install(connection):
        install_verification_currentness_functions(connection.connection)
        install_verification_currentness_triggers(connection)

    async with engine.begin() as connection:
        await connection.run_sync(install)


@pytest.mark.asyncio
async def test_lite_progress_result_revision_and_receipt_commit_or_rollback_together(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'progress.db').as_posix()}")

    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    factory = async_sessionmaker(
        engine, sync_session_class=CommunitySemanticSession, expire_on_commit=False,
        info={"realm_scope": RealmScope.local()},
    )
    actor = ActorContext("author", "mcp", actor_kind="agent", board_id="board", realm_id="local")
    scope = {"board_id": "board", "spec_id": "spec", "card_id": "card"}
    request = {"actor": actor, "board_id": "board", "operation": "pulse_report_progress", "request_id": "same"}
    patch = {"criterion_id": "criterion", "status": "done"}

    async def submit(marker, *, abort=False):
        async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
            await uow.begin_write()
            store = uow.lite_progress
            cached = await store.recall(**request, request_digest=marker)
            if cached is not None:
                return cached
            authored = await store.authored_scope(board_id="board", spec_id="spec")
            assert authored is not None
            rev = await store.advance_card_revision(**scope, expected_revision=1)
            await store.record_result(
                **scope, actor=actor, kind="criterion", item_id="criterion",
                subject_digest=authored.criteria["criterion"].digest, result=patch,
            )
            view = await store.project(authored, **scope)
            response = {"revision": rev, "implementation": view.implementation.percent}
            store.remember(**request, request_digest=marker, response=response)
            if abort:
                raise RuntimeError("guide_failure")
            await uow.commit()
            return response

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory.begin() as session:
            session.add(Board(id="board", owner_id="author", name="Work", realm_id="local"))
            await session.flush()
            session.add(Spec(
                id="spec", board_id="board", title="Spec", status=SpecStatus.IN_PROGRESS,
                created_by="author", architecture_adoption={
                    "board_id": "board", "spec_id": "spec", "adopted_in_edition": 1,
                    "actor_id": "author", "inherited_resource_ids": [],
                },
                acceptance_criteria=[{"id": "criterion", "text": "Persist changes", "linked_task_ids": ["card"]}],
            ))
            await session.flush()
            session.add(Card(id="card", board_id="board", spec_id="spec", title="Card", created_by="author"))

        with pytest.raises(RuntimeError, match="guide_failure"):
            await submit("a" * 64, abort=True)
        async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
            assert (await session.get(Card, "card")).policy_version == 1
            assert await uow.lite_progress.results(board_id="board", spec_id="spec") == {}
            assert await uow.lite_progress.recall(**request, request_digest="a" * 64) is None

        commits = await asyncio.gather(submit("b" * 64), submit("b" * 64))
        assert commits == [{"revision": 2, "implementation": 100}] * 2
        with pytest.raises(LiteMutationConflict, match="request_id_reused"):
            await submit("d" * 64)
        async with factory() as session:
            assert (await session.get(Card, "card")).policy_version == 1
            assert await CommunityLiteProgressStore(session).card_revision(board_id="board", card_id="card") == 2

        with pytest.raises(IntegrityError, match="lite_progress_scope_invalid"):
            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                await uow.lite_progress.record_result(
                    **{**scope, "card_id": "unrelated"}, actor=actor, kind="criterion",
                    item_id="criterion", subject_digest="c" * 64, result=patch,
                )
        with pytest.raises(IntegrityError, match="lite_mutation_receipt_immutable"):
            async with factory.begin() as session:
                await session.execute(update(LiteMutationReceiptRow).values(response={}))
    finally:
        await engine.dispose()
