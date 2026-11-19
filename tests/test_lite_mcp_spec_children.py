import asyncio
from contextlib import asynccontextmanager

from fastmcp import Client
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.architecture_adoption import ArchitectureAdoptionScope
from core.domain.enums import SpecStatus
from core.domain.execution_contract import new_execution_contract
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from core.ports.structured_spec import register_structured_spec_store
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore
from pulse_lite.adapters.sqlalchemy_models import Board, Card, DomainEventRow, LiteMutationReceiptRow, Spec
from pulse_lite.adapters.sqlalchemy_structured_spec import CommunitySqlAlchemyStructuredSpecStore
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork

from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_mcp_authors_spec_children_with_revision_and_atomic_replay(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "lite-child-writes.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_structured_spec_store(CommunitySqlAlchemyStructuredSpecStore())
    permissions = [
        "board.read", "spec.entity.read", "spec.tests.create", "spec.tests.edit",
        "spec.structured_entity.acceptance_criterion.create", "spec.structured_entity.acceptance_criterion.update",
    ]
    actor = ActorContext("author", "mcp", actor_kind="agent", board_id="board", realm_id="local", permissions=permissions)

    async def authorize(board_id):
        return actor if board_id == actor.board_id else None

    @asynccontextmanager
    async def open_uow(resolved):
        async with factory() as session, CommunityUnitOfWork(session, actor=resolved) as uow:
            yield uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add(Board(id="board", name="Work", owner_id=actor.actor_id, realm_id="local"))
            await session.flush()
            session.add(Spec(
                id="spec", board_id="board", title="Spec", status=SpecStatus.DRAFT, created_by=actor.actor_id,
                functional_requirements=[{"id": "fr_observe", "text": "Observe the saved record", "status": "active"}],
                architecture_adoption=ArchitectureAdoptionScope(
                    board_id="board", spec_id="spec", adopted_in_edition=1,
                    actor_id=actor.actor_id, inherited_resource_ids=(),
                ).model_dump(mode="json"),
                execution_contract=new_execution_contract(
                    board_id="board", spec_id="spec", edition=1, actor_id=actor.actor_id, origin="new_spec",
                ),
            ))
            await session.flush()
            session.add(Card(id="card", board_id="board", spec_id="spec", title="Implement", created_by=actor.actor_id))

        async with Client(build_lite_mcp_host(authorize, open_uow)) as client:
            async def save(kind, **arguments):
                return await client.call_tool_mcp(f"pulse_{kind}_save", {
                    "board_id": "board", "spec_id": "spec", **arguments,
                })

            requirement_links = [{"requirement_type": "functional_requirement", "requirement_id": "fr_observe"}]
            criterion_input = {
                "request_id": "criterion-create", "expected_revision": 1,
                "patch": {
                    "text": "The stored value is visible", "title": "Visible", "linked_task_ids": ["card"],
                    "verification_profile": "functional", "requirement_links": requirement_links,
                },
            }
            actor.permissions = [p for p in permissions if p != "spec.structured_entity.acceptance_criterion.create"]
            denied = await save("criterion", **criterion_input)
            assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            actor.permissions = permissions
            created = await save("criterion", **criterion_input)
            assert not created.isError, created.content
            criterion = created.structuredContent["criterion"]
            assert created.structuredContent["revision"] == 2
            assert created.structuredContent["ownership"] == [{"type": "card", "id": "card"}]
            assert criterion["requirement_links"][0]["requirement_id"] == "fr_observe"
            assert (await save("criterion", **criterion_input)).structuredContent == created.structuredContent
            reused = await save("criterion", **{**criterion_input, "patch": {"text": "Different payload"}})
            assert reused.isError and reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            changed = await save(
                "criterion", criterion_id=criterion["id"], request_id="criterion-edit",
                expected_revision=2, patch={"notes": "Use a fresh read."},
            )
            assert not changed.isError, changed.content
            assert changed.structuredContent["revision"] == 3
            assert changed.structuredContent["criterion"] == {**criterion, "notes": "Use a fresh read."}

            scenario_input = {
                "request_id": "scenario-create", "expected_revision": 3,
                "patch": {
                    "title": "Read the saved record", "given": "A record", "when": "I read it",
                    "then": "The value appears", "linked_criteria": [criterion["id"]],
                    "linked_task_ids": ["card"], "notes": "Use the same board.",
                },
            }
            scenario_created = await save("scenario", **scenario_input)
            assert not scenario_created.isError, scenario_created.content
            scenario_id = scenario_created.structuredContent["scenario"]["id"]
            assert scenario_created.structuredContent["linked_cards"] == ["card"]
            assert scenario_created.structuredContent["revision"] == 4
            assert scenario_created.structuredContent["scenario"]["status"] == "draft"
            assert (await save("scenario", **scenario_input)).structuredContent == scenario_created.structuredContent
            scenario_edit = {
                "scenario_id": scenario_id, "request_id": "scenario-edit", "expected_revision": 4,
                "patch": {"clear": ["notes"], "then": "The current value appears"},
            }

            async def malformed_projection(*args, **kwargs):
                return None

            with monkeypatch.context() as context:
                context.setattr(CommunityLiteProgressStore, "scenario_card_links", malformed_projection)
                refused = await save("scenario", **scenario_edit)
                assert refused.isError
            async with factory() as session:
                spec = await session.get(Spec, "spec")
                assert spec.version == 4
                assert spec.test_scenarios[0]["then"] == "The value appears"
                assert await session.get(LiteMutationReceiptRow, (
                    "board", "agent", "author", "pulse_scenario_save", "scenario-edit",
                )) is None

            edited = await save("scenario", **scenario_edit)
            assert not edited.isError, edited.content
            assert edited.structuredContent["revision"] == 5
            assert edited.structuredContent["scenario"]["notes"] == ""
            assert edited.structuredContent["scenario"]["given"] == "A record"
            assert edited.structuredContent["scenario"]["then"] == "The current value appears"
            stale = await save("scenario", **{**scenario_edit, "request_id": "stale"})
            assert stale.isError and stale.structuredContent["error"]["code"] == "CONFLICT"

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                spec = await session.get(Spec, "spec")
                spec.status = SpecStatus.IN_PROGRESS
                await uow.commit()
                execution_revision = spec.version

            appended = await save("criterion", request_id="criterion-append", expected_revision=execution_revision,
                                  patch={"text": "Record the author"})
            assert not appended.isError, appended.content
            extension = await save("scenario", **{
                **scenario_input, "expected_revision": appended.structuredContent["revision"], "request_id": "scenario-append",
            })
            assert not extension.isError, extension.content
            sealed = await save("scenario", **{
                **scenario_edit, "expected_revision": extension.structuredContent["revision"], "request_id": "requires-draft",
            })
            assert sealed.isError and sealed.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            attempts = await asyncio.gather(*(
                save("criterion", request_id=request_id, expected_revision=extension.structuredContent["revision"],
                     patch={"text": "One update wins"})
                for request_id in ("competing-first", "competing-second")
            ))
            committed, = [result for result in attempts if not result.isError]
            conflict, = [result for result in attempts if result.isError]
            assert committed.structuredContent["revision"] == extension.structuredContent["revision"] + 1
            assert conflict.structuredContent["error"]["details"]["reason"] == "spec_revision_changed"

        async with factory() as session:
            spec = await session.get(Spec, "spec")
            assert spec.status == SpecStatus.IN_PROGRESS and spec.edition == 1
            assert len(spec.test_scenarios) == 2
            assert spec.test_scenarios[0]["id"] == scenario_id
            events = await session.scalars(select(DomainEventRow).where(
                DomainEventRow.event_type == "structured_entity.created",
                DomainEventRow.payload_json["entity_type"].as_string() == "test_scenario",
            ))
            event, = events.all()
            assert event.payload_json["entity_id"] == extension.structuredContent["scenario"]["id"]
    finally:
        await engine.dispose()
