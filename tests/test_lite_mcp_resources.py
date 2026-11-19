from base64 import b64encode
from hashlib import sha256
import json

from fastmcp import Client
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.application.use_cases.architecture_crud import (
    GetArchitectureDiagramPayloadCommand,
    GetArchitectureDiagramPayloadUseCase,
)
from core.infra.storage import configure_storage
from core.models.schemas import SpecKnowledgeUpdate
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Attachment, Board, Card
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.adapters.storage import CommunityFileSystemStorage
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_resources
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_lite_resource_saves_use_native_storage_and_revisions(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'resources.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    storage = CommunityFileSystemStorage(str(tmp_path / "files"))
    configure_storage(storage)
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(runtime.session_factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["*"])

    async def authorize(board_id):
        return actor if board_id == actor.board_id else None

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add(Board(id="work", name="Work", owner_id="owner", realm_id="local"))
            await session.flush()
            session.add(_draft_spec(actor, "spec"))
            await session.flush()
            session.add(Card(id="task", board_id="work", spec_id="spec", title="Work item", created_by="owner"))

        spec = {"type": "spec", "id": "spec"}
        card = {"type": "task", "id": "task"}
        async with Client(build_lite_mcp_host(authorize, lambda resolved: uows(actor=resolved))) as client:
            async def call(name="pulse_resource_save", *, error=None, **arguments):
                reply = await client.call_tool_mcp(name, {"board_id": "work", **arguments})
                if error:
                    assert reply.isError, reply.content
                    if error != "internal":
                        assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply
                assert not reply.isError, reply.content
                return reply.structuredContent

            async def read(saved):
                ref = saved["resource"]
                return await call("pulse_read", target_type="resource", profile="native", target_id=ref["id"],
                                  scope_ref=ref["scope_ref"], resource_type=ref["type"])

            knowledge = {"scope_ref": spec, "resource_type": "knowledge", "request_id": "notes",
                         "content": "# Board notes", "patch": {"title": "Notes", "description": "Original summary"}}
            noted = await call(**knowledge)
            assert noted == await call(**knowledge)
            assert (await read(noted))["result"] == noted
            assert noted["preview"]["mime_type"] == "text/markdown"
            assert noted["preview"]["hash"] == sha256(b"# Board notes").hexdigest()
            copy = {"scope_ref": spec, "resource_type": "knowledge", "request_id": "copy",
                    "content_ref": noted["preview"]["content_ref"], "patch": {"title": "Copy"}}
            copied = await call(**copy)
            assert copied["preview"]["hash"] == noted["preview"]["hash"]
            key = {"scope_ref": spec, "resource_type": "knowledge", "resource_id": noted["resource"]["id"]}
            edit = {"request_id": "edit", "expected_revision": noted["revision"], "patch": {"title": "Reviewed notes"}}
            changed = await call(**key, **edit)
            assert changed["preview"]["hash"] == noted["preview"]["hash"]
            assert changed["resource"]["description"] == "Original summary"
            assert changed["revision"] != noted["revision"]
            await call(**{**copy, "request_id": "stale-note-copy"}, error="CONFLICT")
            await call(**key, **{**edit, "request_id": "stale-note-edit"}, error="CONFLICT")
            async with uows(actor=actor) as uow:
                await uow.services.spec_knowledge.update_knowledge(
                    key["resource_id"], SpecKnowledgeUpdate(content="Updated in the native editor"),
                )
                await uow.commit()
            assert (await read(changed))["revision"] != changed["revision"]

            diagram = {"id": "flow", "title": "Flow", "format": "excalidraw_json",
                       "adapter_payload": {"elements": [], "appState": {"viewBackgroundColor": "#fff"}}}
            design = await call(
                scope_ref=spec, resource_type="diagram", request_id="flow", content=[diagram],
                patch={"title": "Delivery flow", "global_description": "The flow has two steps."},
            )
            assert design["resource"]["title"] == "Delivery flow"
            revised = await call(
                scope_ref=spec, resource_type="diagram", request_id="flow-edit", resource_id=design["resource"]["id"],
                expected_revision=design["revision"], content=[{
                    **diagram, "adapter_payload": {"elements": [], "appState": {"viewBackgroundColor": "#eee"}},
                }],
            )
            assert revised["preview"]["hash"] != design["preview"]["hash"]
            assert (await read(revised))["result"] == revised

            mermaid_source = (
                "architecture-beta\n"
                "  service api(server)[API]\n"
                "  service db(database)[Database]\n"
                "  api:R -- L:db\n"
            )
            mermaid = {
                "id": "services", "title": "Service topology", "format": "mermaid",
                "adapter_payload": mermaid_source,
            }
            authored = await call(
                scope_ref=spec, resource_type="diagram", request_id="mermaid-initial",
                content=[mermaid],
                patch={"title": "Architecture", "global_description": "API and database."},
            )
            identity = authored["resource"]["id"]
            edit_mermaid = {
                "scope_ref": spec, "resource_type": "diagram", "resource_id": identity,
                "expected_revision": authored["revision"],
            }
            invalid = await call(
                **edit_mermaid, request_id="mermaid-malformed",
                content=[{**mermaid, "adapter_payload": "architecture-beta\n api:R --"}],
                error="VALIDATION_ERROR",
            )
            assert invalid.structuredContent["error"]["details"]["reason"] == "invalid_resource_payload"
            assert (await read(authored))["result"] == authored

            next_source = 'flowchart LR\n  API["API"] --> DB["Database"]\n'
            updated = await call(
                **edit_mermaid, request_id="mermaid-revised",
                content=[{**mermaid, "adapter_payload": next_source}],
            )
            assert updated["preview"]["hash"] != authored["preview"]["hash"]
            assert (await read(updated))["result"] == updated
            assert await call(
                **edit_mermaid, request_id="mermaid-revised",
                content=[{**mermaid, "adapter_payload": next_source}],
            ) == updated

            await runtime.engine.dispose()
            async with uows(actor=actor) as uow:
                payloads = GetArchitectureDiagramPayloadUseCase()
                for version, expected in ((None, next_source), (1, mermaid_source), (2, next_source)):
                    reply = await payloads.execute(
                        GetArchitectureDiagramPayloadCommand(identity, "services", "work", version=version),
                        actor=actor, uow=uow,
                    )
                    assert reply.response.payload == expected
                    assert reply.response.format == "mermaid"
                    canonical = json.dumps(expected, ensure_ascii=False).encode("utf-8")
                    assert reply.response.size_bytes == len(canonical)
                    assert reply.response.content_hash == sha256(canonical).hexdigest()

            mockup = await call(
                scope_ref=spec, resource_type="mockup", request_id="mockup",
                content="<script>discard</script><main><h1>Summary</h1></main>", patch={"title": "Summary screen"},
            )
            assert (await read(mockup))["result"] == mockup
            edited_mockup = await call(
                scope_ref=spec, resource_type="mockup", request_id="mockup-edit",
                resource_id=mockup["resource"]["id"], expected_revision=mockup["revision"],
                patch={"title": "Reviewed screen"},
            )
            assert edited_mockup["resource"]["title"] == "Reviewed screen"
            assert edited_mockup["preview"]["hash"] == mockup["preview"]["hash"]
            async with uows(actor=actor) as uow:
                stored_spec = await uow.services.specs.get_spec("spec")
                assert stored_spec.screen_mockups[0]["html_content"] == "<main><h1>Summary</h1></main>"

            attachment = {
                "scope_ref": card, "resource_type": "attachment", "request_id": "file",
                "content": b64encode(b"artifact").decode(),
                "patch": {"filename": "artifact.txt", "mime_type": "text/plain"},
            }
            file = await call(**attachment)
            assert file == await call(**attachment)
            assert file["preview"]["hash"] == sha256(b"artifact").hexdigest()
            assert (await read(file))["result"] == file
            foreign = {**file["preview"]["content_ref"], "board_id": "foreign"}
            await call(**{key: value for key, value in attachment.items() if key not in {"content", "request_id"}},
                       content_ref=foreign, request_id="cross-board", error="NOT_FOUND")

            original = lite_mcp_resources._Resource.response

            def bad_output(self, **kwargs):
                return {**original(self, **kwargs), "revision": "invalid"}

            rollback = {**attachment, "request_id": "rollback", "patch": {
                "filename": "rollback.txt", "mime_type": "text/plain",
            }}
            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_resources._Resource, "response", bad_output)
                await call(**rollback, error="internal")
            assert not list(storage.base_dir.glob("work/*_rollback.txt"))
            await call(**rollback)

        async with runtime.session_factory.begin() as session:
            attachments = await session.scalars(select(Attachment).where(Attachment.card_id == "task"))
            records = {item.original_filename: item for item in attachments}
            assert set(records) == {"artifact.txt", "rollback.txt"}
            assert await storage.load(records["artifact.txt"].path) == b"artifact"
    finally:
        await runtime.engine.dispose()
