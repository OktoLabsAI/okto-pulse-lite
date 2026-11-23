from datetime import datetime

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from core.domain.architecture_adoption import ArchitectureAdoptionScope
from core.domain.realm import RealmScope
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import AmendmentHotfixRevision, Board, Card, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import amendment_revisions
from pulse_lite.api.router import api_router
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.rest_adapter import RESTAdapterContract


@pytest.mark.asyncio
async def test_rest_preserves_amendment_revision_lifecycle_and_scope(tmp_path):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'amendments.db'}")
    await initialize_current_schema(runtime.engine, current_schema_contract())
    register_community_relational_effects(settings=CommunitySettings(data_dir=str(tmp_path)))
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    principal = await LocalAuthProvider().authenticate(None)
    owner = principal.subject

    async def get_uow():
        async with uows(actor=RESTAdapterContract.actor_from_principal(principal)) as uow:
            yield uow

    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[amendment_revisions.require_principal] = lambda: principal
    app.dependency_overrides[amendment_revisions.get_unit_of_work] = get_uow
    collection = "/api/v1/boards/work/bugs/bug/amendment-revisions"

    try:
        async with runtime.session_factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id=owner, realm_id="local"),
                Board(id="other", name="Other", owner_id=owner, realm_id="local"),
            ])
            await session.flush()
            session.add(Spec(
                id="spec", title="Original", board_id="work", status="done", created_by=owner,
                architecture_adoption=ArchitectureAdoptionScope(
                    board_id="work", spec_id="spec", adopted_in_edition=1,
                    actor_id=owner, inherited_resource_ids=(),
                ).model_dump(mode="json"),
            ))
            await session.flush()
            session.add(Card(id="task", board_id="work", spec_id="spec", title="Original Task",
                             card_type="normal", status="done", created_by=owner))
            await session.flush()
            session.add(Card(id="bug", board_id="work", spec_id="spec", title="Regression",
                             card_type="bug", origin_task_id="task", severity="major", created_by=owner))

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            rejected = await client.post(collection, json={"skip_gate": True})
            assert rejected.status_code == 400, rejected.text
            assert rejected.json()["detail"]["code"] == "gate_bypass_not_allowed"
            invalid_status = await client.post(collection, json={"initial_status": "done"})
            assert invalid_status.status_code == 422, invalid_status.text
            assert invalid_status.json()["detail"]["code"] == "invalid_initial_status"

            created_response = await client.post(collection, json={
                "original_spec_id": "spec", "origin_task_ids": ["task"],
                "regression_scenario_ids": ["scenario-a"],
            })
            assert created_response.status_code == 200, created_response.text
            created = created_response.json()
            assert created["origin_bug_id"] == "bug"
            assert created["original_spec_id"] == "spec"
            assert created["origin_task_ids"] == ["task"]
            assert created["status"] == "draft" and created["lineage_state"] == "incomplete"
            assert created["eligibility"]["blocked"] is True
            revision = f"{collection}/{created['id']}"

            associate = await client.post(f"{revision}/associate", json={
                "regression_scenario_ids": ["scenario-a", "scenario-b"],
                "automated_regression_refs": ["regression:test"],
            })
            assert associate.status_code == 200, associate.text
            assert associate.json()["regression_scenario_ids"] == ["scenario-a", "scenario-b"]
            assert associate.json()["automated_regression_refs"] == ["regression:test"]

            unsupported = await client.post(f"{revision}/lifecycle", json={"coverage_confirmation": {}})
            assert unsupported.status_code == 422, unsupported.text
            assert unsupported.json()["detail"]["code"] == "invalid_request"

            terminal = await client.post(f"{revision}/lifecycle", json={"status": "cancelled"})
            assert terminal.status_code == 200, terminal.text
            assert terminal.json()["status"] == "cancelled"
            retry = await client.post(f"{revision}/lifecycle", json={"status": "cancelled"})
            assert retry.status_code == 200, retry.text
            assert datetime.fromisoformat(retry.json()["updated_at"]).replace(tzinfo=None) == (
                datetime.fromisoformat(terminal.json()["updated_at"]).replace(tzinfo=None)
            )

            late_association = await client.post(f"{revision}/associate", json={"regression_scenario_ids": ["late"]})
            assert late_association.status_code == 409, late_association.text
            assert late_association.json()["detail"]["code"] == "terminal_amendment_revision"
            assert late_association.json()["detail"]["details"]["mutation_applied"] is False

            fetched = await client.get(revision)
            assert fetched.status_code == 200, fetched.text
            assert fetched.json() == retry.json()
            assert fetched.json()["regression_scenario_ids"] == ["scenario-a", "scenario-b"]
            listed = await client.get(collection)
            assert listed.status_code == 200, listed.text
            assert listed.json()["revisions"] == [fetched.json()]
            assert listed.json()["path_b_resolution"].keys() >= {"coverage_state", "missing_links", "safe_next_actions"}

            wrong_board = await client.get(revision.replace("/work/", "/other/"))
            assert wrong_board.status_code == 404, wrong_board.text
            assert wrong_board.json()["detail"]["code"] == "bug_not_found"
            principal = Principal("outsider", realm_id="local", actor_kind="human")
            outsider = await client.get(revision)
            assert outsider.status_code == 404, outsider.text
            assert outsider.json()["detail"]["code"] == "bug_not_found"

        async with runtime.session_factory() as session:
            saved = await session.get(AmendmentHotfixRevision, created["id"])
            assert saved.created_by == owner
            assert saved.regression_scenario_ids == ["scenario-a", "scenario-b"]
    finally:
        await runtime.engine.dispose()
