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
from pulse_lite.inbound.lite_mcp_spec_children import _WRITERS

from test_skm_spec_dependency_persistence import _database, _register_effect_ports


def _draft_spec(actor, spec_id, **fields):
    return Spec(
        id=spec_id, board_id=actor.board_id, title=spec_id, status=SpecStatus.DRAFT, created_by=actor.actor_id,
        architecture_adoption=ArchitectureAdoptionScope(
            board_id=actor.board_id, spec_id=spec_id, adopted_in_edition=1,
            actor_id=actor.actor_id, inherited_resource_ids=(),
        ).model_dump(mode="json"),
        execution_contract=new_execution_contract(
            board_id=actor.board_id, spec_id=spec_id, edition=1, actor_id=actor.actor_id, origin="new_spec",
        ),
        **fields,
    )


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
            session.add(_draft_spec(
                actor, "spec",
                functional_requirements=[{"id": "fr_observe", "text": "Observe the saved record", "status": "active"}],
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
                error = refused.structuredContent["error"]
                assert (error["code"], error["details"], error["retryable"]) == (
                    "VALIDATION_ERROR", {"reason": "response_contract_mismatch"}, False,
                )
            async with factory() as session:
                spec = await session.get(Spec, "spec")
                assert spec.version == 4
                assert spec.test_scenarios[0]["then"] == "The value appears"
                assert await session.get(LiteMutationReceiptRow, (
                    "board", "agent", "author", "pulse_scenario_save", "scenario-edit",
                )) is None

            edits = (scenario_edit, {
                **scenario_edit, "request_id": "competing-scenario-edit",
                "patch": {**scenario_edit["patch"], "then": "The rival value appears"},
            })
            results = await asyncio.gather(*(save("scenario", **attempt) for attempt in edits))
            winner, = [index for index, result in enumerate(results) if not result.isError]
            edited = results[winner]
            error = results[1 - winner].structuredContent["error"]
            assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                "CONFLICT", "spec_revision_changed", True,
            )
            scenario_edit = edits[winner]
            assert edited.structuredContent["revision"] == 5
            assert edited.structuredContent["scenario"]["notes"] == ""
            assert edited.structuredContent["scenario"]["given"] == "A record"
            assert edited.structuredContent["scenario"]["then"] == scenario_edit["patch"]["then"]
            async with factory() as session:
                spec = await session.get(Spec, "spec")
                assert spec.version == 5
                assert spec.test_scenarios[0]["then"] == scenario_edit["patch"]["then"]
                assert await session.get(LiteMutationReceiptRow, (
                    "board", "agent", "author", "pulse_scenario_save", edits[1 - winner]["request_id"],
                )) is None
            reused = await save("scenario", **{**scenario_edit, "patch": {"then": "A different result"}})
            assert reused.isError
            error = reused.structuredContent["error"]
            assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                "CONFLICT", "request_id_reused", False,
            )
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

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Spec, "spec")).archived = True
                await uow.commit()
            for kind, original, arguments in (
                ("criterion", created, criterion_input),
                ("scenario", extension, {
                    **scenario_input, "expected_revision": appended.structuredContent["revision"],
                    "request_id": "scenario-append",
                }),
            ):
                archived_replay = await save(kind, **arguments)
                assert not archived_replay.isError, archived_replay.content
                assert archived_replay.structuredContent == original.structuredContent
                fresh = await save(kind, **{**arguments, "request_id": "after-archive"})
                assert fresh.isError and fresh.structuredContent["error"]["code"] == "NOT_FOUND"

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


@pytest.mark.asyncio
async def test_mcp_saves_typed_requirements_and_preserves_the_decision_chain(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "lite-spec-authoring.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_structured_spec_store(CommunitySqlAlchemyStructuredSpecStore())
    entity_types = ("functional_requirement", "technical_requirement", "business_rule", "api_contract",
                    "integration_requirement", "observability_requirement", "decision")
    permissions = [
        "board.read", "spec.entity.read", "spec.structured_entity.decision.supersede",
        *(f"spec.structured_entity.{entity_type}.{operation}"
          for entity_type in entity_types for operation in ("create", "update")),
    ]
    actor = ActorContext("author", "mcp", actor_kind="agent", board_id="board", realm_id="local",
                         permissions=permissions)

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
            session.add_all([
                _draft_spec(actor, "spec"),
                _draft_spec(actor, "other", decisions=[
                    {"id": "dec_other", "title": "Other", "rationale": "Separate context"},
                ]),
            ])
            await session.flush()
            session.add_all([
                Card(id="card", board_id="board", spec_id="spec", title="Implement", created_by=actor.actor_id),
                Card(id="other-card", board_id="board", spec_id="other", title="Separate", created_by=actor.actor_id),
            ])

        async with Client(build_lite_mcp_host(authorize, open_uow)) as client:
            async def require(kind, **arguments):
                return await client.call_tool_mcp("pulse_requirement_save", {
                    "board_id": "board", "spec_id": "spec", "kind": kind, **arguments,
                })

            async def compete(tool, original, competing_patch, **scope):
                contender = {**original, "request_id": f"{original['request_id']}-competing", "patch": competing_patch}

                async def invoke(arguments):
                    return await client.call_tool_mcp(tool, {"board_id": "board", **scope, **arguments})

                results = await asyncio.gather(invoke(original), invoke(contender))
                attempts = list(zip((original, contender), results, strict=True))
                (winner, committed), = [pair for pair in attempts if not pair[1].isError]
                (loser, conflict), = [pair for pair in attempts if pair[1].isError]
                error = conflict.structuredContent["error"]
                assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                    "CONFLICT", "spec_revision_changed", True,
                )
                assert committed.structuredContent["revision"] == original["expected_revision"] + 1
                changed_payload = await invoke({**loser, "request_id": winner["request_id"]})
                assert changed_payload.isError
                error = changed_payload.structuredContent["error"]
                assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                    "CONFLICT", "request_id_reused", False,
                )
                replay = await invoke(winner)
                assert not replay.isError, replay.content
                assert replay.structuredContent == committed.structuredContent
                async with factory() as session:
                    spec = await session.get(Spec, "spec")
                    assert spec.version == committed.structuredContent["revision"]
                    for arguments, has_receipt in ((winner, True), (loser, False)):
                        receipt = await session.get(LiteMutationReceiptRow, (
                            "board", "agent", "author", tool, arguments["request_id"],
                        ))
                        assert (receipt is not None) is has_receipt
                return winner, committed

            no_revision = await require("functional", request_id="no-revision", patch={"text": "Example"})
            assert no_revision.isError
            invalid_api = await require("api_contract", request_id="bad-http", expected_revision=1,
                                        patch={"method": "NOT A VERB", "path": "/delivery"})
            assert invalid_api.structuredContent["error"]["code"] == "VALIDATION_ERROR"
            foreign_card = await require("functional", request_id="bad-card", expected_revision=1,
                                         patch={"text": "Read", "linked_task_ids": ["other-card"]})
            assert foreign_card.structuredContent["error"]["code"] == "VALIDATION_ERROR"

            authored = {}
            revision = 1
            kinds = ("functional", "technical", "business_rule", "api_contract", "integration", "observability")
            for kind in kinds:
                patch = {
                    "functional": lambda: {
                        "text": "Summarize delivery", "linked_task_ids": ["card"], "locale": "en",
                        "verification": {"mode": "explicit", "required_profiles": ["functional"]},
                    },
                    "technical": lambda: {"title": "Storage", "text": "Persist locally"},
                    "business_rule": lambda: {
                        "title": "Access", "rule": "Read only your board", "when": "Reading a board",
                        "then": "Limit to own board", "linked_requirements": [authored["functional"]["id"]],
                    },
                    "api_contract": lambda: {
                        "method": "GET", "path": "/delivery",
                        "linked_rules": [authored["business_rule"]["id"]],
                    },
                    "integration": lambda: {
                        "title": "Board events", "integration_type": "event",
                        "linked_api_contracts": [authored["api_contract"]["id"]],
                    },
                    "observability": lambda: {
                        "title": "Reads", "signal_type": "metric", "metric_name": "board_reads",
                        "linked_integration_requirements": [authored["integration"]["id"]],
                    },
                }[kind]()
                result = await require(kind, request_id=f"create-{kind}", expected_revision=revision, patch=patch)
                assert not result.isError, (kind, result.content)
                assert result.structuredContent["revision"] == revision + 1
                item = result.structuredContent["requirement"]
                for field in patch.keys() - {"verification"}:
                    assert item[field] == patch[field]
                revision += 1
                edit = {"requirement_id": item["id"], "request_id": f"edit-{kind}",
                        "expected_revision": revision, "patch": {"notes": "Reviewed"}}
                edit, changed = await compete(
                    "pulse_requirement_save", edit, {"notes": "Reviewed with changes"}, spec_id="spec", kind=kind,
                )
                assert changed.structuredContent["requirement"] == {**item, **edit["patch"]}
                if kind == "functional":
                    functional_edit, functional_reply = edit, changed.structuredContent
                authored[kind] = changed.structuredContent["requirement"]
                revision += 1

            async def decide(**arguments):
                return await client.call_tool_mcp("pulse_decision_save", {
                    "board_id": "board", "scope_ref": {"type": "spec", "id": "spec"}, **arguments,
                })

            created = await decide(
                request_id="decision", expected_revision=revision,
                patch={"title": "Persist in SQLite", "rationale": "Use local storage",
                       "linked_requirements": [authored["technical"]["id"]]},
            )
            assert not created.isError, created.content
            first = created.structuredContent["decision"]
            revision += 1
            changed = await decide(decision_id=first["id"], request_id="edit-decision", expected_revision=revision,
                                   patch={"alternatives_considered": ["External service"]})
            assert not changed.isError, changed.content
            first = changed.structuredContent["decision"]
            revision += 1

            successor = {
                "request_id": "supersede", "expected_revision": revision,
                "patch": {"title": "Keep storage local", "rationale": "Simplify setup",
                          "supersedes_decision_id": first["id"], "linked_task_ids": ["card"]},
            }
            rejected = await decide(**{
                **successor, "patch": {**successor["patch"], "supersedes_decision_id": "dec_other"},
            })
            assert rejected.structuredContent["error"]["code"] == "NOT_FOUND"
            actor.permissions = [p for p in permissions if p != "spec.structured_entity.decision.supersede"]
            denied = await decide(**successor)
            assert denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            actor.permissions = permissions

            write_decision = _WRITERS["decision"]

            async def malformed_projection(*args):
                response = await write_decision(*args)
                return {**response, "decision": {}}

            with monkeypatch.context() as context:
                context.setitem(_WRITERS, "decision", malformed_projection)
                failed = await decide(**successor)
                assert failed.isError
                error = failed.structuredContent["error"]
                assert (error["code"], error["details"], error["retryable"]) == (
                    "VALIDATION_ERROR", {"reason": "response_contract_mismatch"}, False,
                )
            async with factory() as session:
                spec = await session.get(Spec, "spec")
                assert spec.version == revision and spec.decisions[0]["status"] == "active"
                assert await session.get(LiteMutationReceiptRow, (
                    "board", "agent", "author", "pulse_decision_save", "supersede",
                )) is None

            successor, superseded = await compete(
                "pulse_decision_save", successor, {**successor["patch"], "rationale": "Reduce setup dependencies"},
                scope_ref={"type": "spec", "id": "spec"},
            )
            assert superseded.structuredContent["supersedes"] == first["id"]
            assert superseded.structuredContent["decision"]["linked_task_ids"] == ["card"]
            assert superseded.structuredContent["decision"]["rationale"] == successor["patch"]["rationale"]
            new_revision = superseded.structuredContent["revision"]
            assert new_revision == revision + 1
            fork = await decide(**{**successor, "expected_revision": new_revision, "request_id": "fork"})
            assert fork.structuredContent["error"]["details"]["reason"] == "decision_not_active"
            rewrite = await decide(decision_id=first["id"], request_id="rewrite", expected_revision=new_revision,
                                   patch={"supersedes_decision_id": superseded.structuredContent["decision"]["id"]})
            assert rewrite.isError

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Spec, "spec")).archived = True
                await uow.commit()
                archived_revision = (await session.get(Spec, "spec")).version

            requirement_replay = await require("functional", **functional_edit)
            assert not requirement_replay.isError, requirement_replay.content
            assert requirement_replay.structuredContent == functional_reply
            decision_replay = await decide(**successor)
            assert not decision_replay.isError, decision_replay.content
            assert decision_replay.structuredContent == superseded.structuredContent
            fresh = await decide(**{**successor, "request_id": "after-archive", "expected_revision": archived_revision})
            assert fresh.isError and fresh.structuredContent["error"]["code"] == "NOT_FOUND"

        async with factory() as session:
            spec = await session.get(Spec, "spec")
            assert spec.version == archived_revision and spec.edition == 1
            assert spec.decisions == [{**first, "status": "superseded"}, superseded.structuredContent["decision"]]
            assert spec.functional_requirements[0]["verification"]["mode"] == "explicit"
            assert spec.observability_requirements[0]["linked_integration_requirements"] == [authored["integration"]["id"]]
    finally:
        await engine.dispose()
