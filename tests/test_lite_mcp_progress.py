import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastmcp import Client
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from jsonschema import Draft202012Validator
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.architecture_adoption import ArchitectureAdoptionScope
from core.domain.enums import CardStatus, CardType, SpecStatus
from core.domain.execution_contract import new_execution_contract
from core.domain.realm import RealmScope
from core.events import publish as event_publish
from core.events.types import CardMoved, StructuredSpecEntityCreated
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from core.ports.spec_resource_propagation import register_spec_resource_propagation_store
from core.ports.structured_spec import register_structured_spec_store
from pulse_lite.adapters.lite_mcp_host import _schema, build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Board, Card, DomainEventRow, LiteMutationReceiptRow, LiteProgressResultRow, Spec
from pulse_lite.adapters.sqlalchemy_spec_resource_propagation import CommunitySqlAlchemySpecResourcePropagationStore
from pulse_lite.adapters.sqlalchemy_structured_spec import CommunitySqlAlchemyStructuredSpecStore
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound import lite_mcp_progress
from pulse_lite.inbound.lite_mcp_next_step import card_next_step
from pulse_lite.api import scope_progress as scope_api
from pulse_lite.api import specs as specs_api

from test_lite_progress_storage import install_scenario_authority
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


def test_blocked_automated_scenario_does_not_hide_recoverable_static_proof():
    automated = {"id": "automated", "verification_method": "automated_test", "external_runners": []}
    static = {"id": "static", "verification_method": "static_analysis"}
    work = {
        "context_accessible": True,
        "verification_setup": lite_mcp_progress._verification_setup({"automated"}, {}, False, board_id="board"),
        "scenarios": [automated, static],
        "reporting": {"tool": "pulse_report_progress", "arguments": {"expected_spec_revision": 3}},
    }
    guide = {"target": {"type": "task", "id": "task"}, "lifecycle": "in_progress", "work": work}
    pending = [
        {"kind": "scenario_blocked", "blocking": True, "source_ref": {"type": "scenario", "id": row["id"]}}
        for row in work["scenarios"]
    ]
    missing_runner = card_next_step("board", guide, pending[:1])
    assert missing_runner["state"] == "blocked"
    assert "pulse_report_progress" in missing_runner["instruction"]
    assert "work.verification_setup" in missing_runner["instruction"]
    assert "test-runner --project" not in missing_runner["instruction"]
    assert "verification.manifest_ref" in missing_runner["instruction"]
    work["reporting"]["arguments"].update(board_id="board", card_id="task", expected_revision=4)
    request = card_next_step("board", guide, pending[:1])
    assert request["tool"] == "pulse_project_save" and request["state"] == "blocked"
    runner_request = request["arguments"]
    runner_request["request_id"] = "runner-request"
    runner_request["runner_request"]["source_ref"] = "external:product"
    runner_schema = Draft202012Validator(_schema("pulse_project_save", "input"))
    runner_schema.validate(runner_request)
    runner_request["runner_request"]["command"] = "run"
    assert not runner_schema.is_valid(runner_request)
    assert work["verification_setup"]["scenarios_to_check"] == ["automated"]
    assert "Board ID board." in work["verification_setup"]["instruction"]
    assert "pulse_report_progress" in work["verification_setup"]["instruction"]

    observed = card_next_step("board", guide, pending)
    assert observed["tool"] == "pulse_report_progress"
    assert 'method="static_analysis"' in observed["instruction"]
    assert observed["required_fields"] == ["request_id", "scenario_results"]

    automated["external_runners"] = [{"runner_ref": "registered-runner",
        "test_selector": "tests/pulse/spec-demo/test_scenarios.py::PulseScenarios.test_scenario_automated"}]
    replay = card_next_step("board", guide, pending[:1])
    assert replay["tool"] == "pulse_report_progress"
    assert "verification.inline_replay" in replay["instruction"]
    assert automated["external_runners"][0]["test_selector"] in replay["instruction"]
    example = replay["example_fields"]["scenario_results"][0]
    assert example["validated_revision"] == 3
    assert example["scenario_id"] == "automated"
    inline_replay = example["verification"]["inline_replay"]
    assert inline_replay["runner_ref"] == "registered-runner"
    request = {
        "board_id": "board", "card_id": "task", "request_id": "example", "expected_revision": 5,
        **replay["arguments"], **replay["example_fields"],
    }
    validator = Draft202012Validator(_schema("pulse_report_progress", "input"))
    inline_replay["revision"] = "a" * 38
    assert not validator.is_valid(request)
    inline_replay["revision"] = "a" * 40
    validator.validate(request)
    inline_replay["observation"] = "A reported outcome"
    assert not validator.is_valid(request)
    example["verification"]["inline_replay"] = {"steps": [{
        "name": "read item", "path": "/api/v1/items", "expected_status": 200,
        "assertions": [{"name": "check response", "kind": "body_contains", "expected": "items"}],
    }]}
    validator.validate(request)


@pytest.mark.asyncio
async def test_report_commits_the_same_guide_as_next_and_preserves_scope(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("pulse_lite.adapters.sqlalchemy_lite_progress._PROGRESS_BATCH_SIZE", 1)
    engine, factory = await _database(tmp_path / "lite-mcp-progress.db")
    await install_scenario_authority(engine)
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_structured_spec_store(CommunitySqlAlchemyStructuredSpecStore())
    register_spec_resource_propagation_store(CommunitySqlAlchemySpecResourcePropagationStore())
    permissions = ["board.read", "card.entity.read", "spec.entity.read", "card.conclusion.write", "spec.tests.execute", "spec.rules.read"]
    progress_permissions = [
        *permissions, "spec.tests.read", "spec.contracts.read",
        "spec.integration_requirements.read", "spec.observability_requirements.read",
    ]
    actor = ActorContext("operator", "mcp", actor_kind="agent", board_id="board", realm_id="local",
                         permissions=permissions)

    async def resolve_actor(board_id):
        return actor if board_id == actor.board_id else None

    @asynccontextmanager
    async def open_uow(resolved):
        async with factory() as session, CommunityUnitOfWork(session, actor=resolved) as uow:
            yield uow

    async def rest_uow():
        async with open_uow(ActorContext("operator", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    rest = FastAPI()
    rest.include_router(specs_api.router, prefix="/api/v1")
    rest.include_router(scope_api.router, prefix="/api/v1")
    rest.dependency_overrides[specs_api.require_user] = lambda: "operator"
    rest.dependency_overrides[specs_api.get_unit_of_work] = rest_uow
    rest.dependency_overrides[scope_api.require_principal] = lambda: Principal(
        subject="operator", realm_id="local", actor_kind="human",
        claims={"permissions": progress_permissions},
    )
    rest.dependency_overrides[scope_api.get_read_unit_of_work] = rest_uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add(Board(id="board", name="Work", owner_id="operator", realm_id="local"))
            session.add(Board(id="other", name="Other", owner_id="elsewhere", realm_id="local"))
            await session.flush()
            session.add(Spec(
                id="spec", board_id="board", title="Work specification", status=SpecStatus.IN_PROGRESS,
                functional_requirements=[], technical_requirements=[], business_rules=[],
                api_contracts=[], integration_requirements=[], observability_requirements=[], decisions=[],
                execution_contract=new_execution_contract(
                    board_id="board", spec_id="spec", edition=1, actor_id="operator", origin="new_spec",
                ),
                created_by="operator", acceptance_criteria=[
                    {"id": "criterion", "text": "Save the item", "linked_task_ids": ["task"]},
                    {"id": "unowned", "text": "Retain the original"},
                ], test_scenarios=[{
                    "id": "shared", "title": "Save", "given": "An active item",
                    "when": "It is saved", "then": "It is persisted",
                    "linked_criteria": ["criterion"], "linked_task_ids": ["test"],
                }], architecture_adoption=ArchitectureAdoptionScope(
                    board_id="board", spec_id="spec", adopted_in_edition=1,
                    actor_id="operator", inherited_resource_ids=(),
                ).model_dump(mode="json"),
            ))
            for identity, board_id, status, archived in (
                ("second", "board", SpecStatus.DRAFT, False),
                ("archived", "board", SpecStatus.IN_PROGRESS, True),
                ("cancelled", "board", SpecStatus.CANCELLED, False),
                ("foreign", "other", SpecStatus.IN_PROGRESS, False),
            ):
                session.add(Spec(
                    id=identity, board_id=board_id, title=identity, status=status, archived=archived,
                    created_by="operator", acceptance_criteria=[{"id": f"{identity}-criterion", "text": "Other item"}],
                    technical_requirements=[{"id": "tr-second", "text": "Use durable storage"}] if identity == "second" else [],
                    functional_requirements=[{"id": "fr-second", "text": "Save state"}] if identity == "second" else [],
                    test_scenarios=[{
                        "id": f"{identity}-scenario", "title": "Other scenario", "given": "An item",
                        "when": "It changes", "then": "The change is visible",
                    }], architecture_adoption=ArchitectureAdoptionScope(
                        board_id=board_id, spec_id=identity, adopted_in_edition=1,
                        actor_id="operator", inherited_resource_ids=(),
                    ).model_dump(mode="json"),
                ))
            await session.flush()
            session.add_all([
                Card(id="task", board_id="board", spec_id="spec", title="Save", created_by="operator",
                     status=CardStatus.IN_PROGRESS, test_scenario_ids=["shared"]),
                Card(id="unlinked", board_id="board", spec_id="second", title="Set up storage", created_by="operator"),
                Card(id="test", board_id="board", spec_id="spec", title="Test save", created_by="operator",
                     status=CardStatus.NOT_STARTED, card_type=CardType.TEST),
            ])

        async with (
            Client(build_lite_mcp_host(resolve_actor, open_uow)) as client,
            AsyncClient(transport=ASGITransport(app=rest), base_url="http://testserver") as rest_client,
        ):
            class RunnerDirectory:
                async def scoped_runner_refs(self, *, board_id, spec_id, scenario_ids):
                    assert board_id == "board"
                    return {}, False

            monkeypatch.setattr(lite_mcp_progress, "resolve_test_evidence_execution_issuer", RunnerDirectory)

            async def guide(kind, identity, **paging):
                return await client.call_tool_mcp("pulse_next", {
                    "board_id": "board", "target_type": kind, "target_id": identity, **paging,
                })

            async def report(card_id="task", **arguments):
                return await client.call_tool_mcp("pulse_report_progress", {
                    "board_id": "board", "card_id": card_id, **arguments,
                })

            before = await guide("task", "task", limit=1)
            assert not before.isError, before.content
            snapshot = before.structuredContent
            assert snapshot["lifecycle"] == "in_progress"
            assert snapshot["phase"] == "execution"
            assert (await guide("task", "task")).structuredContent["completion"] == {"state": "pending"}
            planning = (await guide("spec", "second")).structuredContent
            assert planning["phase"] == "planning"
            assert planning["completion"] == {"state": "pending"}
            assert planning["metrics"]["validation"]["total"] == 1
            assert {
                (item["source_ref"]["type"], item["source_ref"]["id"])
                for item in planning["validation_report"]["remaining_work"]
                if item["action"] in {"link_business_rule_to_requirement", "link_task_to_requirement"}
            } == {
                ("technical_requirement", "tr-second"), ("task", "unlinked"), ("functional_requirement", "fr-second"),
            }
            assert "validate_spec" in planning["next_actions"]
            assert all(item["kind"] == "transition_blocked" or item["next_action"] == "validate_spec"
                       for item in planning["pending"])
            technical = next(item for item in planning["validation_report"]["remaining_work"]
                             if item["source_ref"]["id"] == "tr-second")
            assert technical["arguments"]["target"] == {"type": "technical_requirement", "id": "tr-second"}
            assert "report_scenario_result" not in planning["next_actions"]
            actor.permissions = progress_permissions
            setup = (await guide("spec", "second")).structuredContent["verification_setup"]
            assert setup["scenarios_to_check"] == ["second-scenario"]
            assert setup["runner_lookup"] == "checked"
            actor.permissions = permissions
            orphan = (await guide("task", "unlinked")).structuredContent
            assert orphan["pending"][0]["kind"] == "task_requirement_link_required"
            assert orphan["next_actions"][0] == "link_task_to_requirement"
            assert "transition:in_progress" not in orphan["next_actions"]
            assert snapshot["metrics"]["implementation"]["percent"] == 0
            assert snapshot["metrics"]["validation"]["percent"] == 0
            cursor = snapshot["next_cursor"]
            assert cursor
            second = await guide("task", "task", cursor=cursor, limit=1)
            assert not second.isError and second.structuredContent["pending"] != snapshot["pending"]
            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                spec_row = await session.get(Spec, "second")
                spec_row.business_rules = [{
                    "id": "br-second", "title": "Save without losing state", "linked_requirements": ["fr-second"],
                }]
                await uow.commit()
            revised_plan = await guide("spec", "second")
            assert not revised_plan.isError, revised_plan.content
            revised = revised_plan.structuredContent
            still_missing = revised["validation_report"]["remaining_work"]
            repair = revised["next_step"]
            if repair.get("tool"):
                assert len(repair["required_fields"]) == len(set(repair["required_fields"]))
                assert set(repair["required_fields"]).isdisjoint(repair["arguments"])
            assert any(item["source_ref"] == {"type": "business_rule", "id": "br-second"}
                       and item["action"] == "link_task_to_requirement" for item in still_missing)
            assert all(item["source_ref"]["type"] != "functional_requirement" for item in still_missing)
            version = snapshot["revision"]
            spec_revision = snapshot["spec_revision"]
            arguments = {
                "request_id": "report-1", "expected_revision": version, "expected_spec_revision": spec_revision,
                "criterion_results": [{"criterion_id": "criterion", "status": "done"}],
                "scenario_results": [{"scenario_id": "shared", "status": "passed", "validated_revision": spec_revision}],
                "summary": "Saved and checked.",
            }
            actor.permissions = [permission for permission in permissions if permission != "spec.tests.execute"]
            denied = await report(**arguments)
            assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"

            actor.permissions = progress_permissions
            unauthorized = await report(**{**arguments, "criterion_results": [{"criterion_id": "unowned", "status": "done"}]})
            assert unauthorized.isError and unauthorized.structuredContent["error"]["code"] == "NOT_FOUND"

            invalid_checkpoint = await report(
                expected_revision=version, expected_spec_revision=spec_revision, request_id="invalid-commit",
                summary="Committed work.", checkpoint={
                    "material_change": "unknown", "remaining": "Run the test.",
                    "source_state": {"workspace_state": "clean", "recoverability": "declared_commit"},
                },
            )
            error = invalid_checkpoint.structuredContent["error"]
            assert error["details"]["reason"] == "checkpoint_source_state_invalid"
            assert "external_workspace" in error["message"]

            native_guide = lite_mcp_progress._guide

            async def malformed(*args, **kwargs):
                return {**await native_guide(*args, **kwargs), "unexpected": True}

            with monkeypatch.context() as context:
                context.setattr(lite_mcp_progress, "_guide", malformed)
                rejected = await report(**arguments)
                assert rejected.isError
            async with factory() as session:
                assert (await session.get(Card, "task")).policy_version == version
                assert (await session.get(Card, "test")).policy_version == 1
                assert (await session.scalars(select(LiteMutationReceiptRow))).all() == []

            committed = await report(**arguments)
            assert not committed.isError, committed.content
            payload = committed.structuredContent
            assert payload["card_revision"] == version + 1
            assert payload["committed_results"]["summary"] == arguments["summary"]
            assert payload["next"]["lifecycle"] == "in_progress"
            assert payload["next"]["metrics"]["implementation"]["percent"] == 100
            assert payload["next"]["metrics"]["validation"]["percent"] == 100
            assert payload["next"] == (await guide("task", "task")).structuredContent
            assert payload == (await report(**arguments)).structuredContent
            reused = await report(**{**arguments, "summary": "Different request"})
            assert reused.isError and reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            stale_cursor = await guide("task", "task", cursor=cursor, limit=1)
            assert stale_cursor.isError and stale_cursor.structuredContent["error"]["code"] == "CONFLICT"
            shared = await guide("test", "test")
            assert not shared.isError, shared.content
            assert shared.structuredContent["revision"] == 2
            assert shared.structuredContent["metrics"]["validation"] == {"completed": 1, "total": 1, "percent": 100}
            spec = await guide("spec", "spec")
            assert not spec.isError, spec.content
            assert spec.structuredContent["metrics"]["implementation"] == {"completed": 1, "total": 2, "percent": 50}
            assert spec.structuredContent["metrics"]["validation"]["total"] == 1
            scope_path = "/api/v1/boards/board/specs/spec/scope-progress"
            scope_view = await rest_client.get(scope_path)
            assert scope_view.status_code == 200, scope_view.text
            view = scope_view.json()
            assert view["implementation"] == spec.structuredContent["metrics"]["implementation"]
            task_summaries = await rest_client.get(scope_path, params={"include_card_implementation": True, "limit": 1})
            assert task_summaries.status_code == 200, task_summaries.text
            assert task_summaries.json()["card_implementation"] == {
                "task": payload["next"]["metrics"]["implementation"],
            }
            assert task_summaries.json()["card_verification"] == {
                "task": payload["next"]["metrics"]["verified"], "test": shared.structuredContent["metrics"]["verified"],
            }
            assert task_summaries.json()["card_verification"]["task"] == {"completed": 0, "total": 1, "percent": 0}
            assert view["validation"] == spec.structuredContent["metrics"]["validation"]
            assert view["spec_revision"] == spec.structuredContent["spec_revision"]
            assert [(item["id"], item["status"]) for item in view["items"]] == [
                ("criterion", "done"), ("unowned", "unassigned"), ("shared", "passed"),
                ("card:task:checkpoint", "pending"),
            ]
            assert view["verified"]["completed"] == 0
            assert next(item for item in view["items"] if item["id"] == "shared")["blocking"]
            criteria_details = await rest_client.get(scope_path, params={"item_kind": "criterion", "limit": 1})
            assert criteria_details.status_code == 200, criteria_details.text
            criteria_page = criteria_details.json()
            assert criteria_page["implementation"] == view["implementation"]
            assert [item["kind"] for item in criteria_page["items"]] == ["criterion"]
            assert criteria_page["next_cursor"]
            scenarios_details = await rest_client.get(scope_path, params={"item_kind": "scenario"})
            assert scenarios_details.status_code == 200, scenarios_details.text
            assert [item["id"] for item in scenarios_details.json()["items"]] == ["shared"]
            crossed = await rest_client.get(scope_path, params={
                "item_kind": "scenario", "cursor": criteria_page["next_cursor"],
            })
            assert crossed.status_code == 409, crossed.text
            task_progress_params = {"card_id": "task", "include_requirements": True}
            task_progress = await rest_client.get(scope_path, params=task_progress_params)
            assert task_progress.status_code == 200, task_progress.text
            requirements = task_progress.json()["requirement_progress"]
            assert requirements is not None
            assert requirements == payload["next"]["work"]["requirement_progress"]
            assert [(item["ref"], item["implementation"], item["verification"]) for item in requirements["items"]] == [
                ("ac:criterion", "reported", "pending"),
            ]
            spec_progress = await rest_client.get(scope_path, params={"include_requirements": True, "limit": 1})
            assert spec_progress.status_code == 200, spec_progress.text
            spec_requirements = spec_progress.json()["requirement_progress"]["items"]
            assert next(item for item in spec_requirements if item["ref"] == "ac:criterion") == requirements["items"][0]
            unowned = next(item for item in spec_requirements if item["ref"] == "ac:unowned")
            assert (unowned["implementation"], unowned["verification"]) == ("blocked", "waiting")
            first = (await rest_client.get(scope_path, params={"limit": 1})).json()
            second_page = (await rest_client.get(scope_path, params={
                "cursor": first["next_cursor"], "limit": 1,
            })).json()
            assert second_page["items"] == view["items"][1:2]
            assert second_page["snapshot_id"] == first["snapshot_id"] == view["snapshot_id"]
            test_scope = (await rest_client.get(scope_path, params={"card_id": "test"})).json()
            assert test_scope["implementation"] == {"completed": 0, "total": 0, "percent": "unknown"}
            assert test_scope["validation"] == view["validation"]
            assert test_scope["revision"] == shared.structuredContent["revision"]
            assert (await rest_client.get(scope_path.replace("/specs/spec/", "/specs/other/"), params={
                "card_id": "task",
            })).status_code == 404
            board_path = "/api/v1/boards/board/scope-progress"
            response = await rest_client.get(board_path, params={"limit": 1})
            assert response.status_code == 200, response.text
            board_page = response.json()
            assert board_page["total_specs"] == 2
            assert board_page["implementation"] == {"completed": 1, "total": 3, "percent": 33}
            assert board_page["validation"] == {"completed": 1, "total": 2, "percent": 50}
            assert [item["spec_id"] for item in board_page["specs"]] == ["second"]
            board_second = (await rest_client.get(board_path, params={"cursor": board_page["next_cursor"]})).json()
            assert [item["spec_id"] for item in board_second["specs"]] == ["spec"]
            assert board_second["snapshot_id"] == board_page["snapshot_id"]
            board_guide = await guide("board", "board", limit=1)
            assert not board_guide.isError, board_guide.content
            guide_data = board_guide.structuredContent
            assert guide_data["metrics"] == {phase: board_page[phase] for phase in ("implementation", "validation")}
            assert guide_data["revision"] == board_page["revision"]
            assert guide_data["total_pending"] == 2
            assert guide_data["pending"][0]["source_ref"] == {"type": "spec", "id": "second"}
            assert (await rest_client.get(board_path.replace("/board/", "/other/"))).status_code == 404
            crossed = await rest_client.get(board_path, params={"cursor": guide_data["next_cursor"]})
            assert crossed.status_code == 409
            actor.permissions = [permission for permission in permissions if permission != "card.entity.read"]
            unreadable = await guide("board", "board")
            assert unreadable.isError
            actor.permissions = progress_permissions

            # The same scenario is one result head. Both Cards cannot submit
            # independently at the version that preceded the shared result.
            competing = {
                "expected_revision": 2, "expected_spec_revision": spec_revision,
                "scenario_results": arguments["scenario_results"],
            }
            race = await asyncio.gather(
                report("task", **competing, request_id="from-task"),
                report("test", **competing, request_id="from-test"),
            )
            success, = [item for item in race if not item.isError]
            conflict, = [item for item in race if item.isError]
            assert success.structuredContent["card_revision"] == 3
            assert conflict.structuredContent["error"]["details"]["reason"] == "card_revision_changed"

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                spec_row = await session.get(Spec, "spec")
                original_scenario = dict(spec_row.test_scenarios[0])
                spec_row.acceptance_criteria = [
                    *spec_row.acceptance_criteria, {"id": "additional", "text": "Show the saved item"},
                ]
                spec_row.test_scenarios = [{**spec_row.test_scenarios[0], "then": "It returns with its name"}]
                await uow.commit()

            changed = await guide("spec", "spec")
            assert not changed.isError, changed.content
            changed = changed.structuredContent
            assert changed["spec_revision"] > spec_revision
            assert changed["metrics"]["implementation"] == {"completed": 1, "total": 3, "percent": 33}
            assert changed["metrics"]["validation"] == {"completed": 0, "total": 1, "percent": 0}
            assert "scenario_stale" in {item["kind"] for item in changed["pending"]}
            outdated = await rest_client.get(scope_path, params={"cursor": first["next_cursor"]})
            assert outdated.status_code == 409
            assert outdated.json()["detail"]["code"] == "progress_cursor_stale"
            recomputed = (await rest_client.get(scope_path)).json()
            assert recomputed["validation"] == changed["metrics"]["validation"]
            scenario_state = next(item for item in recomputed["items"] if item["id"] == "shared")
            assert scenario_state["status"] == "stale"
            outdated_board = await rest_client.get(board_path, params={"cursor": board_page["next_cursor"]})
            assert outdated_board.status_code == 409
            current_board = (await rest_client.get(board_path)).json()
            assert current_board["revision"] != board_page["revision"]
            assert current_board["implementation"] == {"completed": 1, "total": 4, "percent": 25}
            assert current_board["validation"] == {"completed": 0, "total": 2, "percent": 0}
            obsolete = await report(**{**competing, "expected_revision": 3}, request_id="old-scope")
            assert obsolete.isError and obsolete.structuredContent["error"]["details"]["reason"] == "spec_revision_changed"

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                spec_row = await session.get(Spec, "spec")
                spec_row.test_scenarios = [original_scenario]
                await uow.commit()
            restored = (await guide("spec", "spec")).structuredContent
            assert restored["metrics"]["validation"] == changed["metrics"]["validation"]
            assert "scenario_stale" in {item["kind"] for item in restored["pending"]}
            restored_scope = (await rest_client.get(scope_path)).json()
            restored_board = (await rest_client.get(board_path)).json()
            assert restored_scope["validation"] == restored["metrics"]["validation"]
            assert restored_board["validation"] == current_board["validation"]
            assert (await report(**arguments)).structuredContent == payload

            human_revision = (await guide("task", "task")).structuredContent["revision"]
            human_update = {
                "request_id": "human-progress", "expected_revision": human_revision,
                "expected_spec_revision": restored["spec_revision"], "summary": "Reopened the save criterion.",
                "criterion_results": [{"criterion_id": "criterion", "status": "pending"}],
                "checkpoint": {
                    "material_change": "none", "remaining": "Recheck saving.",
                    "source_state": {"workspace_state": "unknown", "recoverability": "unknown"},
                },
            }
            human_report = await rest_client.post("/api/v1/boards/board/cards/task/progress", json=human_update)
            assert human_report.status_code == 200, human_report.text
            human_payload = human_report.json()
            assert human_payload["committed_results"]["checkpoint_id"]
            assert human_payload["next"]["work"]["requirement_progress"] == (
                await guide("task", "task")
            ).structuredContent["work"]["requirement_progress"]
            pending_requirements = (await rest_client.get(scope_path, params=task_progress_params)).json()["requirement_progress"]
            assert pending_requirements["items"][0]["implementation"] == "pending"
            assert pending_requirements["items"][0]["verification"] == "waiting"
            assert not (await report(
                request_id="report-again", expected_revision=human_report.json()["card_revision"],
                expected_spec_revision=restored["spec_revision"], criterion_results=arguments["criterion_results"],
            )).isError

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                card = await session.get(Card, "task")
                card.status = CardStatus.DONE
                spec_row = await session.get(Spec, "spec")
                spec_row.current_validation_id = "original-evaluation"
                spec_row.validations = [{"id": "original-evaluation", "outcome": "success", "edition": spec_row.edition}]
                existing_criteria = spec_row.acceptance_criteria
                existing_scenarios = spec_row.test_scenarios
                completed = datetime.now(timezone.utc) - timedelta(minutes=1)
                await event_publish(CardMoved(
                    board_id="board", actor_id=actor.actor_id, card_id="task", spec_id="spec",
                    from_status="in_progress", to_status="done", occurred_at=completed,
                ), session=session)
                await uow.commit()

            async with AsyncClient(transport=ASGITransport(app=rest), base_url="http://testserver") as rest_client:
                path = "/api/v1/specs/spec"
                initial = await rest_client.get(path)
                assert initial.status_code == 200, initial.text
                initial = initial.json()
                revision, edition = initial["version"], initial["edition"]

                criteria_path = f"{path}/structured-entities/acceptance_criterion"
                criterion = {"text": "Check the saved value with a fresh read", "linked_task_ids": ["task"]}
                missing_revision = await rest_client.post(criteria_path, json={"payload": criterion})
                assert missing_revision.status_code == 409, missing_revision.text
                created = await rest_client.post(criteria_path, json={
                    "payload": criterion, "expected_spec_version": revision,
                })
                assert created.status_code == 200, created.text
                criterion_id = created.json()["entity_id"]
                assert created.json()["spec_version"] == revision + 1
                refused_edit = await rest_client.patch(f"{criteria_path}/{criterion_id}", json={
                    "payload": {"text": "Replace a criterion"}, "expected_spec_version": revision + 1,
                })
                assert refused_edit.status_code == 409, refused_edit.text

                base = (await rest_client.get(path)).json()
                originals = base["test_scenarios"]
                scenario = {
                    "id": "new-scenario", "title": "Fresh read", "given": "The value was saved",
                    "when": "I read it again", "then": "The saved value is present", "scenario_type": "integration",
                    "status": "draft", "linked_criteria": [criterion_id], "linked_task_ids": ["task"],
                }
                fence = {"expected_spec_version": base["version"], "expected_scenario_snapshot": base["scenario_snapshot"]}
                refused_replacement = await rest_client.patch(path, json={
                    **fence, "test_scenarios": [{**originals[0], "title": "Replace the earlier scenario"}, scenario],
                })
                assert refused_replacement.status_code == 409, refused_replacement.text
                refused_proof = await rest_client.patch(path, json={
                    **fence, "test_scenarios": [*originals, {**scenario, "evidence": {"replay_command": "example"}}],
                })
                assert refused_proof.status_code == 422, refused_proof.text
                appended = await rest_client.patch(path, json={**fence, "test_scenarios": [*originals, scenario]})
                assert appended.status_code == 200, appended.text
                assert appended.json()["edition"] == edition and appended.json()["status"] == "in_progress"
                assert appended.json()["version"] == base["version"] + 1
                stale_write = await rest_client.patch(path, json={**fence, "test_scenarios": [*originals, scenario]})
                assert stale_write.status_code == 409, stale_write.text

            async with factory() as session:
                stored = await session.get(Spec, "spec")
                assert stored.acceptance_criteria[:-1] == existing_criteria
                assert stored.test_scenarios[:-1] == existing_scenarios
                assert stored.current_validation_id == "original-evaluation"
                scenario_events = await session.scalars(select(DomainEventRow).where(
                    DomainEventRow.event_type == StructuredSpecEntityCreated.event_type,
                    DomainEventRow.payload_json["entity_id"].as_string() == "new-scenario",
                ))
                assert len(scenario_events.all()) == 1

            done_guide = await guide("task", "task")
            assert not done_guide.isError, done_guide.content
            done_payload = done_guide.structuredContent
            assert done_payload["metrics"]["implementation"] == {"completed": 1, "total": 2, "percent": 50}
            revisions = {
                "expected_revision": done_payload["revision"], "expected_spec_revision": done_payload["spec_revision"],
            }
            old_scenario = await report(**revisions, request_id="old-scenario-done",
                scenario_results=[{"scenario_id": "shared", "status": "passed", "validated_revision": done_payload["spec_revision"]}])
            assert old_scenario.isError and old_scenario.structuredContent["error"]["details"]["reason"] == "progress_reopen_required"
            new_scenario = await report(**revisions, request_id="new-scenario-done",
                scenario_results=[{"scenario_id": "new-scenario", "status": "passed", "validated_revision": done_payload["spec_revision"]}])
            assert not new_scenario.isError, new_scenario.content
            assert new_scenario.structuredContent["next"]["lifecycle"] == "done"
            assert new_scenario.structuredContent["next"]["metrics"]["validation"]["percent"] == 50

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Spec, "spec")).archived = True
                (await session.get(Card, "task")).archived = True
                await uow.commit()
            archived_replay = await report(**arguments)
            assert not archived_replay.isError, archived_replay.content
            assert archived_replay.structuredContent == payload
            fresh = await report(**{**arguments, "request_id": "after-archive"})
            assert fresh.isError and fresh.structuredContent["error"]["code"] == "NOT_FOUND"
            reused = await report(**{**arguments, "summary": "Different request after archive"})
            assert reused.isError and reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            actor.permissions = [permission for permission in permissions if permission != "spec.tests.execute"]
            denied = await report(**arguments)
            assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"

            actor.permissions = progress_permissions
            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Spec, "spec")).archived = False
                (await session.get(Card, "task")).archived = False
                await uow.commit()

            async with AsyncClient(transport=ASGITransport(app=rest), base_url="http://testserver") as rest_client:
                unlink = await rest_client.post("/api/v1/specs/spec/unlink-card/task")
                assert unlink.status_code == 200, unlink.text
                detached_replay = await report(**arguments)
                assert not detached_replay.isError, detached_replay.content
                assert detached_replay.structuredContent == payload
                changed_request = await report(**{**arguments, "summary": "Different request after unlink"})
                assert changed_request.isError and changed_request.structuredContent["error"] == {
                    "code": "CONFLICT", "message": "Use a new request ID for different contents.",
                    "details": {"reason": "request_id_reused"}, "retryable": False,
                }
                fresh = await report(**{**arguments, "request_id": "while-unlinked"})
                assert fresh.isError
                assert fresh.structuredContent["error"]["details"]["reason"] == "progress_spec_required"

                actor.permissions = [permission for permission in progress_permissions if permission != "spec.entity.read"]
                denied = await report(**arguments)
                assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
                actor.permissions = progress_permissions

                async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                    await uow.begin_write()
                    (await session.get(Spec, "second")).status = SpecStatus.IN_PROGRESS
                    await uow.commit()

                relink = await rest_client.post("/api/v1/specs/second/link-card/task")
                assert relink.status_code == 200, relink.text
                relinked_replay = await report(**arguments)
                assert not relinked_replay.isError, relinked_replay.content
                assert relinked_replay.structuredContent == payload

            async with factory() as session:
                assert (await session.get(Card, "task")).spec_id == "second"
                assert not (await session.scalars(select(LiteProgressResultRow).where(
                    LiteProgressResultRow.spec_id == "second",
                ))).all()
                keys = set(await session.scalars(select(LiteMutationReceiptRow.request_id)))
                assert keys.isdisjoint({"while-unlinked", "after-archive", "old-scope"})
    finally:
        await engine.dispose()
