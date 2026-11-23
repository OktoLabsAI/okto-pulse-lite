"""Verify the retained REST deletes against persisted data and entity scopes."""

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.infra.config import configure_settings
from core.infra.storage import configure_storage
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import current_runtime_values, runtime_value_scope
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board, Card, CardDependency, Ideation, Refinement, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.adapters.storage import CommunityFileSystemStorage
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.api.router import api_router
from pulse_lite.config import CommunitySettings

from test_lite_mcp_spec_children import _draft_spec


@pytest_asyncio.fixture
async def native_client(tmp_path):
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'native-delete.db'}")
    factory = runtime.session_factory
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    owner = ActorContext("owner", "rest", actor_kind="user", board_id="work", realm_id="local")
    foreign = ActorContext("other", "rest", actor_kind="user", board_id="foreign", realm_id="local")

    async def rest_uow():
        async with uows(actor=owner) as uow:
            yield uow

    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[require_user] = lambda: owner.actor_id
    app.dependency_overrides[get_unit_of_work] = rest_uow

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id=owner.actor_id, realm_id="local"),
                Board(id="foreign", name="Foreign", owner_id=foreign.actor_id, realm_id="local"),
            ])
            await session.flush()
            for actor, suffix in ((owner, "target"), (owner, "neighbor"), (foreign, "foreign")):
                session.add(Ideation(
                    id=f"idea-{suffix}", board_id=actor.board_id, title=f"Ideation {suffix}", created_by=actor.actor_id,
                ))
                session.add(Refinement(
                    id=f"plan-{suffix}", ideation_id=f"idea-{suffix}", board_id=actor.board_id,
                    title=f"Refinement {suffix}", delivery_context="greenfield", created_by=actor.actor_id,
                ))
                session.add(_draft_spec(actor, f"spec-{suffix}"))
                session.add(Card(
                    id=f"card-{suffix}", board_id=actor.board_id, title=f"Card {suffix}", created_by=actor.actor_id,
                ))
            await session.flush()
            session.add_all([
                CardDependency(id="dependency", card_id="card-neighbor", depends_on_id="card-target"),
                Refinement(id="plan-cascade", ideation_id="idea-target", board_id="work",
                           title="Derived refinement", delivery_context="greenfield", created_by=owner.actor_id),
            ])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/") as client:
            yield client, factory
    finally:
        await runtime.engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(("collection", "prefix"), [("ideations", "idea"), ("refinements", "plan"), ("specs", "spec")])
async def test_knowledge_deletion_keeps_sibling_entries_and_respects_parent(native_client, collection, prefix):
    client, _ = native_client
    parent = f"{collection}/{prefix}-target"
    neighbor = f"{collection}/{prefix}-neighbor"
    paths = []
    for scope, title in ((parent, "Remove"), (parent, "Keep"), (neighbor, "Different parent")):
        created = await client.post(f"{scope}/knowledge", json={"title": title, "content": f"# {title}"})
        assert created.status_code == 201, created.text
        paths.append(f"{scope}/knowledge/{created.json()['id']}")
    remove, keep, other = paths
    identity = remove.rsplit("/", 1)[1]
    assert (await client.delete(f"{neighbor}/knowledge/{identity}")).status_code == 404
    assert (await client.delete(f"{collection}/{prefix}-foreign/knowledge/{identity}")).status_code == 404
    assert (await client.get(remove)).status_code == 200
    deleted = await client.delete(remove)
    assert deleted.status_code == 204, deleted.text
    assert deleted.content == b""
    assert (await client.get(remove)).status_code == 404
    assert (await client.delete(remove)).status_code == 404
    assert (await client.get(keep)).json()["content"] == "# Keep"
    assert (await client.get(other)).json()["content"] == "# Different parent"


@pytest.mark.asyncio
async def test_entity_deletion_preserves_the_rest_of_the_board(native_client):
    client, factory = native_client
    for collection, prefix, model in (
        ("cards", "card", Card), ("specs", "spec", Spec),
        ("refinements", "plan", Refinement), ("ideations", "idea", Ideation),
    ):
        assert (await client.delete(f"{collection}/{prefix}-foreign")).status_code == 404
        deleted = await client.delete(f"{collection}/{prefix}-target")
        assert deleted.status_code == 204, deleted.text
        assert deleted.content == b""
        assert (await client.delete(f"{collection}/{prefix}-target")).status_code == 404
        assert (await client.get(f"{collection}/{prefix}-neighbor")).status_code == 200
        async with factory() as session:
            session.info["realm_scope"] = RealmScope.local()
            assert await session.get(model, f"{prefix}-foreign") is not None
            assert await session.get(model, f"{prefix}-target") is None
            if model is Card:
                assert await session.get(CardDependency, "dependency") is None
            if model is Ideation:
                assert await session.get(Refinement, "plan-cascade") is None
                assert await session.get(Refinement, "plan-neighbor") is not None


@pytest.mark.asyncio
async def test_attachment_deletion_respects_card_scope_and_removes_only_its_file(native_client, tmp_path):
    client, factory = native_client
    uploads = tmp_path / "uploads"
    uows = CommunityUnitOfWorkFactory(factory)

    async def authorize(board_id):
        if board_id == "work":
            return ActorContext("fixture-agent", "mcp", actor_kind="agent", board_id=board_id, realm_id="local",
                                permissions=["board.read", "card.entity.read"])
        return None

    def open_uow(actor):
        return uows(actor=actor)

    with runtime_value_scope(current_runtime_values().copy()):
        configure_settings(CommunitySettings(data_dir=str(tmp_path / "data")))
        configure_storage(CommunityFileSystemStorage(str(uploads)))
        parent = "attachments/work/card-target"
        paths = []
        for name in ("remove", "keep"):
            created = await client.post(parent, files={"file": (f"{name}.bin", name.encode(), "application/octet-stream")})
            assert created.status_code == 201, created.text
            paths.append(f"{parent}/{created.json()['id']}")
        remove, keep = paths
        identity = remove.rsplit("/", 1)[1]

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            arguments = {"board_id": "work", "target_type": "task", "target_id": "card-target", "profile": "full"}
            result = await mcp.call_tool_mcp("pulse_read", arguments)
            assert not result.isError, result.content
            attachments = result.structuredContent["result"]["attachments"]
            assert attachments == (await client.get("cards/card-target")).json()["attachments"]
            assert {item["original_filename"] for item in attachments} == {"keep.bin", "remove.bin"}
            foreign = await mcp.call_tool_mcp("pulse_read", {**arguments, "target_id": "card-foreign"})
            assert foreign.structuredContent["error"]["code"] == "NOT_FOUND"

            assert (await client.delete(f"attachments/work/card-neighbor/{identity}")).status_code == 404
            assert (await client.delete(f"attachments/foreign/card-target/{identity}")).status_code == 404
            assert (await client.get(remove)).content == b"remove"
            deleted = await client.delete(remove)
            assert deleted.status_code == 204, deleted.text
            assert deleted.content == b""
            assert (await client.get(remove)).status_code == 404
            assert (await client.delete(remove)).status_code == 404
            assert (await client.get(keep)).content == b"keep"
            assert [path.read_bytes() for path in (uploads / "work").iterdir()] == [b"keep"]
            refreshed = await mcp.call_tool_mcp("pulse_read", arguments)
            assert [item["original_filename"] for item in refreshed.structuredContent["result"]["attachments"]] == ["keep.bin"]
