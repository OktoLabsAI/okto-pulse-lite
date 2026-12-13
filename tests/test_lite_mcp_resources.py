from asyncio import gather
from base64 import b64encode
from hashlib import sha256
import json
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.application.use_cases.architecture_crud import (
    GetArchitectureDiagramPayloadCommand,
    GetArchitectureDiagramPayloadUseCase,
)
from core.domain.knowledge_fingerprint import knowledge_content_sha256
from core.infra.storage import configure_storage
from core.mcp import server as native_mcp
from core.models.schemas import SpecKnowledgeUpdate
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.content_ingestion import register_community_content_ingestion_resolver
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Attachment, Board, Card, Ideation, Refinement
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.adapters.storage import CommunityFileSystemStorage
from pulse_lite.api import ideations, refinements, specs
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.router import api_router
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_resources
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS
from test_kb_governance_metadata_projections import _valid_metadata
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

    app = FastAPI()
    app.include_router(api_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=uows)
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="owner", realm_id="local", actor_kind="human",
    )

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add(Board(id="work", name="Work", owner_id="owner", realm_id="local"))
            await session.flush()
            session.add(Ideation(id="resource-idea", board_id="work", title="Idea", created_by="owner"))
            await session.flush()
            session.add(Refinement(id="resource-refinement", board_id="work", ideation_id="resource-idea",
                                   title="Refinement", created_by="owner"))
            session.add(_draft_spec(actor, "spec"))
            await session.flush()
            session.add(Card(id="task", board_id="work", spec_id="spec", title="Work item", created_by="owner"))

        spec = {"type": "spec", "id": "spec"}
        card = {"type": "task", "id": "task"}
        async with (
            Client(build_lite_mcp_host(authorize, lambda resolved: uows(actor=resolved))) as client,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/") as rest,
        ):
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
            current = await read(changed)
            assert current["revision"] != changed["revision"]
            attempts = await gather(*(
                client.call_tool_mcp("pulse_resource_save", {
                    "board_id": "work", **key, "request_id": request_id,
                    "expected_revision": current["revision"], "patch": {"title": title},
                })
                for request_id, title in (("edit-left", "Left title"), ("edit-right", "Right title"))
            ))
            (winner,) = [result.structuredContent for result in attempts if not result.isError]
            (loser,) = [result.structuredContent["error"] for result in attempts if result.isError]
            assert loser["code"] == "CONFLICT"
            assert loser["details"]["reason"] == "resource_revision_changed"
            assert (await read(winner))["result"] == winner

            async with uows(actor=actor) as uow:
                assert await uow.services.spec_knowledge.delete_knowledge(key["resource_id"])
                await uow.commit()
            await call("pulse_read", target_type="resource", profile="native", target_id=key["resource_id"],
                       scope_ref=spec, resource_type="knowledge", error="NOT_FOUND")
            assert await call(**key, **edit) == changed
            reused = await call(**key, **{**edit, "patch": {"title": "Different edit"}}, error="CONFLICT")
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            await call(**key, **{**edit, "request_id": "new-edit"}, error="NOT_FOUND")

            diagram = {"id": "flow", "title": "Flow", "format": "mermaid",
                       "adapter_payload": "flowchart LR\n A --> B"}
            await call(scope_ref=spec, resource_type="diagram", request_id="unsupported-format",
                       content=[{**diagram, "format": "excalidraw_json"}],
                       patch={"title": "Unsupported"}, error="VALIDATION_ERROR")
            design = await call(
                scope_ref=spec, resource_type="diagram", request_id="flow", content=[diagram],
                patch={"title": "Delivery flow", "global_description": "The flow has two steps."},
            )
            assert design["resource"]["title"] == "Delivery flow"
            revised = await call(
                scope_ref=spec, resource_type="diagram", request_id="flow-edit", resource_id=design["resource"]["id"],
                expected_revision=design["revision"], content=[{
                    **diagram, "adapter_payload": "flowchart LR\n A --> B --> C",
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
            assert mockup["design_system_gate"] == {"mode": "off", "outcome": "not_applicable"}
            assert (await read(mockup))["result"] == {key: value for key, value in mockup.items() if key != "design_system_gate"}
            edited_mockup = await call(
                scope_ref=spec, resource_type="mockup", request_id="mockup-edit",
                resource_id=mockup["resource"]["id"], expected_revision=mockup["revision"],
                patch={"title": "Reviewed screen"},
            )
            assert edited_mockup["resource"]["title"] == "Reviewed screen"
            assert edited_mockup["preview"]["hash"] == mockup["preview"]["hash"]
            note = dict(scope_ref=spec, resource_type="mockup_annotation", request_id="annotate",
                        resource_id=mockup["resource"]["id"], expected_revision=edited_mockup["revision"],
                        text="Use an accessible name.")
            annotated = await call(**note)
            assert annotated["result"]["annotation"]["text"] == note["text"]
            assert annotated == await call(**note)
            await call(**dict(note, request_id="stale-annotation"), error="CONFLICT")
            async with uows(actor=actor) as uow:
                stored_spec = await uow.services.specs.get_spec("spec")
                assert stored_spec.screen_mockups[0]["html_content"] == "<main><h1>Summary</h1></main>"

            source = await rest.get(f"architecture/{identity}", params={"include_payloads": True})
            assert source.status_code == 200, source.text
            source_design = source.json()
            assert source_design["version"] == 2
            assert source_design["diagrams"][0]["adapter_payload"] == next_source

            copied_designs = await rest.post(
                "cards/task/copy-architecture-from-spec/spec", json={"design_ids": [identity]},
            )
            assert copied_designs.status_code == 200, copied_designs.text
            (card_design,) = copied_designs.json()
            assert card_design["source_design_id"] == source_design["id"]
            assert card_design["source_version"] == source_design["version"]
            card_design_ref = {"scope_ref": card, "resource_type": "diagram"}
            card_diagram = await call("pulse_read", **card_design_ref, target_type="resource",
                                      profile="native", target_id=card_design["id"])
            assert card_diagram["result"]["resource"]["title"] == source_design["title"]
            assert card_diagram["result"]["preview"]["content_ref"]["scope_ref"] == card
            (copied_diagram,) = card_design["diagrams"]
            payload = await rest.get(f"architecture/{card_design['id']}/diagrams/{copied_diagram['id']}/payload")
            assert payload.status_code == 200, payload.text
            assert payload.json()["payload"] == next_source
            assert payload.json()["content_hash"] == source_design["diagrams"][0]["content_hash"]
            await call("pulse_read", scope_ref=spec, resource_type="diagram", target_type="resource",
                       profile="native", target_id=card_design["id"], error="NOT_FOUND")
            await call(**card_design_ref, resource_id=card_design["id"], request_id="edit-card-diagram",
                       expected_revision=card_diagram["revision"], patch={"title": "Forbidden edit"},
                       error="VALIDATION_ERROR")
            assert await read(card_diagram["result"]) == card_diagram

            detail = await call("pulse_read", target_type="card", target_id="task", profile="detail")
            links = detail["result"]["spec_links"]
            copy_answers = dict(resource_type="copy_answers", spec_id="spec", card_id="task", request_id="copy-answers",
                                expected_spec_revision=links["spec_revision"], expected_card_revision=links["card_revision"])
            answers = await call(**copy_answers)
            assert answers["result"]["success"]
            assert answers == await call(**copy_answers)
            copied_mockups = await rest.post(
                "boards/work/specs/spec/cards/task/copy-mockups",
                json={"screen_ids": [mockup["resource"]["id"]]},
            )
            assert copied_mockups.status_code == 200, copied_mockups.text
            assert copied_mockups.json()["copied"] == 1
            stored_card = await rest.get("cards/task")
            assert stored_card.status_code == 200, stored_card.text
            (card_screen,) = stored_card.json()["screen_mockups"]
            card_mockup_ref = {"scope_ref": card, "resource_type": "mockup"}
            card_mockup = await call("pulse_read", **card_mockup_ref, target_type="resource",
                                    profile="native", target_id=card_screen["id"])
            assert card_mockup["result"]["resource"]["title"] == "Reviewed screen"
            assert card_mockup["result"]["preview"]["hash"] == edited_mockup["preview"]["hash"]
            await call(**card_mockup_ref, resource_id=card_screen["id"], request_id="edit-card-mockup",
                       expected_revision=card_mockup["revision"], patch={"title": "Forbidden edit"},
                       error="VALIDATION_ERROR")
            assert await read(card_mockup["result"]) == card_mockup

            for kind, required_ids in (
                ("architecture", {design["resource"]["id"], source_design["id"]}),
                ("mockup", {mockup["resource"]["id"]}),
            ):
                scope = {"parent_type": "spec", "parent_id": "spec", "resource_type": kind}
                cursor = {}
                seen = set()
                for _ in required_ids:
                    lite_page = await call("pulse_list", entity_type="resource", projection="full",
                                           filter=scope, limit=1, **cursor)
                    rest_page = await rest.get("resource-gate/spec/spec/effective-resources", params={
                        "board_id": "work", "resource_type": kind, "profile": "full", "limit": 1, **cursor,
                    })
                    assert rest_page.status_code == 200, rest_page.text
                    rest_projection = rest_page.json()
                    assert lite_page["total_hint"] == rest_projection["total_count"] == len(required_ids)
                    assert lite_page["next_cursor"] == rest_projection["next_cursor"]
                    (lite_item,) = lite_page["items"]
                    (rest_item,) = rest_projection["items"]
                    assert lite_item == {key: rest_item[key] for key in lite_item}
                    assert lite_item.get("body") or lite_item.get("body_omitted_reason")
                    seen.add(lite_item["representative_resource_id"])
                    cursor = {"cursor": lite_page["next_cursor"]}
                assert seen == required_ids
                assert cursor["cursor"] is None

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

            guide_uri = "pulse-lite://guides/project-resources"
            guide, = await client.read_resource(guide_uri)
            examples = re.findall(r"^```json pulse_resource_save\n(.*?)\n```", guide.text, re.M | re.S)
            payloads = [json.loads(sample) for sample in examples]
            templates = {payload["resource_type"]: payload for payload in payloads}
            preview = templates.pop("diagram_preview")
            syntax = await call(**dict(preview, board_id="work"))
            assert syntax["result"]["valid"]
            assert templates.keys() == {"diagram", "mockup", "knowledge"}
            for stage, target_id in (("ideation", "resource-idea"), ("refinement", "resource-refinement"), ("spec", "spec")):
                next_step = await call("pulse_next", target_type=stage, target_id=target_id)
                assert guide_uri in {resource["uri"] for resource in next_step["resources"]}
                for kind, template in templates.items():
                    saved = await call(**{
                        **template, "board_id": "work", "scope_ref": {"type": stage, "id": target_id},
                        "request_id": f"documented-{stage}-{kind}",
                    })
                    assert saved["resource"]["scope_ref"] == {"type": stage, "id": target_id}
                    assert (await read(saved))["result"]["resource"]["type"] == kind

            lifecycle = await call("pulse_read", target_type="spec", target_id="spec", profile="lifecycle")
            archived = await call("pulse_retire", entity_ref=spec, action="archive", request_id="archive-spec",
                                  expected_revision=lifecycle["revision"])
            assert archived["archived"]
            assert {ref["id"] for ref in archived["impacts"]} == {"spec", "task"}
            assert file == await call(**attachment)
            await call(**{**attachment, "request_id": "after-archive"}, error="NOT_FOUND")
            reused = await call(**{**attachment, "content": b64encode(b"changed").decode()}, error="CONFLICT")
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"

        async with runtime.session_factory.begin() as session:
            attachments = await session.scalars(select(Attachment).where(Attachment.card_id == "task"))
            records = {item.original_filename: item for item in attachments}
            assert set(records) == {"artifact.txt", "rollback.txt"}
            assert await storage.load(records["artifact.txt"].path) == b"artifact"
    finally:
        await runtime.engine.dispose()


@pytest.mark.asyncio
async def test_native_lite_and_rest_preserve_entity_knowledge_and_governance(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'knowledge-transports.db'}")
    settings = CommunitySettings(data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
                                 kg_embedding_mode="stub", kg_embedding_dim=8)
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(runtime.session_factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_community_content_ingestion_resolver(root=tmp_path)
    factory = CommunityUnitOfWorkFactory(runtime.session_factory)
    actor = ActorContext("author", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    native_context = SimpleNamespace(agent_id="author", agent_name="Author", realm_id="local",
                                     permissions=_BOARD_OPERATIONS)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=native_context))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: factory)

    async def assigned(board_id):
        return actor if board_id == "work" else None

    app = FastAPI()
    app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject="author", realm_id="local", actor_kind="human",
    )
    for module in (ideations, refinements, specs):
        app.include_router(module.router, prefix="/api/v1")

    content = "# Recovery notes\n\nRetry from the recorded checkpoint."
    (tmp_path / "reference.md").write_bytes(content.encode("utf-8"))
    payload = {"title": "Recovery", "description": "Read before retrying", "mime_type": "text/markdown",
               "governance_metadata": _valid_metadata()}
    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add(Board(id="work", name="Work", owner_id="author", realm_id="local"))
            await session.flush()
            session.add(Ideation(id="idea", board_id="work", title="Idea", created_by="author"))
            await session.flush()
            session.add(Refinement(id="refinement", ideation_id="idea", board_id="work", title="Refinement",
                                   created_by="author"))
            session.add(_draft_spec(actor, "spec"))

        async with (
            Client(build_lite_mcp_host(assigned, lambda resolved: factory(actor=resolved))) as lite,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest,
        ):
            for kind, parent_id in (("ideation", "idea"), ("refinement", "refinement"), ("spec", "spec")):
                path = f"/api/v1/{kind}s/{parent_id}/knowledge"
                native = await native_mcp.mcp.get_tool(f"okto_pulse_add_{kind}_knowledge")
                native_scope = {"board_id": "work", f"{kind}_id": parent_id}
                native_reply = json.loads(await native.fn(**native_scope, **payload, content_reference="reference.md"))
                assert native_reply.get("success") is True, native_reply
                plain = native_reply["knowledge"]
                assert plain["content_hash"] == knowledge_content_sha256(plain)
                posted = await rest.post(path, json={**payload, "content": content})
                assert posted.status_code == 201, posted.text
                arguments = {"board_id": "work", "scope_ref": {"type": kind, "id": parent_id},
                             "resource_type": "knowledge", "request_id": f"create-{kind}",
                             "content": content, "patch": payload}
                saved = await lite.call_tool_mcp("pulse_resource_save", arguments)
                assert not saved.isError, saved.content
                resource = saved.structuredContent["resource"]
                assert saved.structuredContent["preview"]["hash"] == sha256(content.encode()).hexdigest()
                assert (await lite.call_tool_mcp("pulse_resource_save", arguments)).structuredContent == saved.structuredContent

                identifiers = {plain["id"], posted.json()["id"], resource["id"]}
                assert len(identifiers) == 3
                fields = ("title", "description", "content", "mime_type", "governance")
                native_get = await native_mcp.mcp.get_tool(f"okto_pulse_get_{kind}_knowledge")
                for identity in identifiers:
                    detail = await rest.get(f"{path}/{identity}")
                    assert detail.status_code == 200, detail.text
                    record = detail.json()
                    assert record[f"{kind}_id"] == parent_id
                    assert record["governance_metadata"] == plain["governance"]["metadata"]
                    assert record["content_hash"] == knowledge_content_sha256(record)
                    assert {field: record[field] for field in fields} == {field: plain[field] for field in fields}
                    request = {
                        "board_id": "work", "target_type": "resource", "profile": "knowledge", "target_id": identity,
                        "scope_ref": {"type": kind, "id": parent_id},
                    }
                    read = await lite.call_tool_mcp("pulse_read", request)
                    assert not read.isError, read.content
                    expected = json.loads(await native_get.fn(**native_scope, knowledge_id=identity))
                    assert read.structuredContent["profile"] == "knowledge"
                    assert read.structuredContent["result"] == expected
                    assert read.structuredContent["provenance"] == [request["scope_ref"]]
                    assert len(read.structuredContent["revision"]) == 64

                missing = {**request, "scope_ref": {"type": kind, "id": "missing-parent"}}
                refused = await lite.call_tool_mcp("pulse_read", missing)
                assert refused.isError and refused.structuredContent["error"]["code"] == "NOT_FOUND"
                invalid_read = await lite.call_tool_mcp("pulse_read", {**request, "cursor": "next"})
                assert invalid_read.isError and invalid_read.structuredContent["error"]["code"] == "VALIDATION_ERROR"

                invalid = {**payload, "governance_metadata": {**payload["governance_metadata"], "classification": "invalid"}}
                native_error = json.loads(await native.fn(**native_scope, **invalid, content=content))
                rejected = await rest.post(path, json={**invalid, "content": content})
                assert rejected.status_code == 422 and rejected.json() == native_error
                lite_error = await lite.call_tool_mcp("pulse_resource_save", {
                    **arguments, "request_id": f"invalid-{kind}", "patch": invalid,
                })
                assert lite_error.isError
                assert lite_error.structuredContent["error"]["details"] == {
                    "reason": native_error["code"], "issues": native_error["issues"],
                }
                assert {item["id"] for item in (await rest.get(path)).json()} == identifiers
    finally:
        await runtime.engine.dispose()
