from hashlib import sha256
import json

import pytest

from core.domain.realm import RealmScope
from core.mcp import server as legacy
from core.models.schemas import mockup_collection_snapshot
from pulse_lite.adapters.sqlalchemy_models import Board, BoardDesignSystem, Card, DesignSystem, Ideation, Refinement, Story, Topic

from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports  # noqa: F401


async def _native(name, **arguments):
    return json.loads(await getattr(legacy, f"okto_pulse_{name}").fn(board_id="work", **arguments))


async def _lite(mcp, name, **arguments):
    response = await mcp.call_tool_mcp(name, {"board_id": "work", **arguments})
    assert not response.isError, response.content
    return response.structuredContent


@pytest.mark.asyncio
async def test_architecture_authoring_and_retained_reads_match_native_mcp(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add(_draft_spec(actor, "architecture-draft"))
    scope = {"type": "spec", "id": "architecture-draft"}
    parent = {"parent_type": "spec", "parent_id": scope["id"]}
    collection = f"/api/v1/specs/{scope['id']}/architecture"
    fields = {"title": "Storage contract", "global_description": "Records are saved before being displayed."}
    base = "/api/v1/architecture"
    contract = await rest.get("/api/v1/boards/work/architecture/schema")
    assert contract.status_code == 200
    assert contract.json() == await _native("get_architecture_design_schema")

    previous = await _native("validate_architecture_design_payload", **parent, **fields)
    critique = await rest.post(f"{base}/validate", json=fields)
    assert critique.status_code == 200, critique.text
    assert previous["mode"] == "create" and previous["valid"]
    assert critique.json() == {field: previous[field] for field in critique.json()}
    committed = await _native("validate_architecture_design_payload", **parent, **fields, commit=True, include_design=True)
    created_by_rest = await rest.post(collection, json=fields)
    assert committed.get("committed") and created_by_rest.status_code == 201, (committed, created_by_rest.text)
    for field in (*fields, "entities", "interfaces", "diagrams", "version"):
        assert committed["architecture_design"][field] == created_by_rest.json()[field]

    original = await _native("add_architecture_design", **parent, **fields)
    assert original.get("success"), original
    previous_id = original["architecture_design"]["id"]
    save = {"scope_ref": scope, "resource_type": "diagram", "request_id": "design-empty", "content": [], "patch": fields}
    first = await _lite(mcp, "pulse_resource_save", **save)
    assert await _lite(mcp, "pulse_resource_save", **save) == first
    identity = first["resource"]["id"]
    endpoint = f"{base}/{identity}"
    current = await rest.get(endpoint, params={"include_payloads": True})
    compared = {*fields, "entities", "interfaces", "diagrams", "version"}
    assert current.status_code == 200
    assert {field: current.json()[field] for field in compared} == {
        field: original["architecture_design"][field] for field in compared
    }

    patch = {"global_description": "The board records the result before displaying it."}
    old_edit = await _native("update_architecture_design", design_id=previous_id, expected_version=1, **patch)
    assert old_edit.get("success"), old_edit
    edited = await _lite(mcp, "pulse_resource_save", scope_ref=scope, resource_type="diagram", request_id="design-edit",
                         resource_id=identity, expected_revision=first["revision"], patch=patch)
    assert edited["resource"]["description"] == old_edit["architecture_design"]["global_description"]
    assert edited["revision"] != first["revision"]

    native_import = {"title": "Data flow", "diagram_type": "other", "expected_version": 2,
                     "description": "An editable diagram", "order_index": 0, "change_summary": "Add a diagram"}
    scene = {"elements": [], "appState": {"viewBackgroundColor": "#fff"}}
    old_import = await _native("import_excalidraw_architecture_diagram", design_id=previous_id,
                               payload_json=scene, **native_import)
    imported = await rest.post(f"{endpoint}/diagrams/import-excalidraw", json={**native_import, "payload": scene})
    assert old_import.get("success"), old_import
    assert imported.status_code == 200, imported.text
    diagram, = imported.json()["diagrams"]
    old_diagram, = old_import["architecture_design"]["diagrams"]
    for field in ("title", "diagram_type", "description", "order_index", "format"):
        assert diagram[field] == old_diagram[field]

    payload = await rest.get(f"{endpoint}/diagrams/{diagram['id']}/payload")
    old_dump = await _native("dump_architecture_diagram", design_id=identity, diagram_id=diagram["id"])
    assert old_dump.get("success") and payload.status_code == 200, (old_dump, payload.text)
    assert json.loads(old_dump["dump"]) == payload.json()["payload"]
    for field in ("design_id", "diagram_id", "format", "payload"):
        assert payload.json()[field] == old_dump[field]

    for include in (False, True):
        direct = await rest.get(endpoint, params={"include_payloads": str(include).lower()})
        native = await _native("get_architecture_design", design_id=identity, include_payloads=include)
        assert direct.status_code == 200 and direct.json() == native["architecture_design"]
    parent_list = await rest.get(collection)
    old_list = await _native("list_architecture_designs", **parent)
    assert parent_list.status_code == 200 and old_list.get("success")
    assert {row["id"]: row for row in parent_list.json()} == {row["id"]: row for row in old_list["architecture_designs"]}
    hydrated = await _native("list_architecture_designs", **parent, include_payloads=True)
    bodies = {}
    for row in parent_list.json():
        full = await rest.get(f"{base}/{row['id']}", params={"include_payloads": "true"})
        assert full.status_code == 200
        bodies[row["id"]] = full.json()
    assert bodies == {row["id"]: row for row in hydrated["architecture_designs"]}

    query = {"limit": 1, "offset": 0, "include_clean": True, "parent_type_filter": "spec"}
    old_report = await _native("list_architecture_propagation_report", **query)
    report = await rest.get(f"{base}/propagation-report", params=query | {"board_id": "work", "include_clean": "true"})
    assert report.status_code == 200 and old_report == {"success": True, **report.json()}, report.text
    stale = await rest.delete(endpoint, params={"expected_version": 1})
    assert stale.status_code == 409, stale.text
    assert (await rest.delete(endpoint, params={"expected_version": imported.json()["version"]})).status_code == 204
    assert (await rest.get(endpoint)).status_code == 404


@pytest.mark.asyncio
async def test_mockup_direct_pages_and_design_gate_match_native_mcp(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        board = await session.get(Board, "work")
        board.settings = {**board.settings, "design_system_gate_mode": "advisory"}
        session.add_all([
            DesignSystem(id="mockup-ds", title="Mockup design", version=2, owner_id=actor.actor_id),
            Topic(id="mockup-topic", board_id="work", name="Mockup", created_by=actor.actor_id),
            _draft_spec(actor, "mockup-spec"),
            Ideation(id="mockup-ideation", board_id="work", title="Idea", created_by=actor.actor_id),
        ])
        await session.flush()
        session.add_all([
            BoardDesignSystem(board_id="work", design_system_id="mockup-ds", design_system_version=2),
            Story(id="mockup-story", board_id="work", topic_id="mockup-topic", title="Story",
                  description="A source screen", created_by=actor.actor_id),
            Refinement(id="mockup-refinement", board_id="work", ideation_id="mockup-ideation", title="Refinement",
                       delivery_context="greenfield", created_by=actor.actor_id),
            Card(id="mockup-card", board_id="work", spec_id="mockup-spec", title="Implement UI", created_by=actor.actor_id),
        ])

    async def compare_page(kind, identity, *, screen_type="", include_content=False, offset=0, limit=50):
        old = await _native("list_screen_mockups", entity_id=identity, entity_type=kind, screen_type=screen_type,
                            include_content=include_content, offset=offset, limit=limit)
        current = await _lite(
            mcp, "pulse_list", entity_type="resource", projection="native", offset=offset, limit=limit,
            filter={"parent_type": kind, "parent_id": identity, "resource_type": "mockup",
                    "screen_type": screen_type, "include_content": include_content},
        )
        assert current == {
            "items": old["screens"], "total_hint": old["total"], "next_cursor": None,
            "mockup_page": {field: old[field] for field in ("entity_type", "entity_id", "offset", "limit")},
        }
        return current

    for kind in ("story", "ideation", "refinement", "spec"):
        identity = f"mockup-{kind}"
        scope = {"type": kind, "id": identity}
        old = await _native("add_screen_mockup", entity_type=kind, entity_id=identity, title="Placeholder")
        assert old.get("success"), old
        args = {"scope_ref": scope, "resource_type": "mockup", "request_id": f"empty-{kind}",
                "content": "", "patch": {"title": "Placeholder"}}
        created = await _lite(mcp, "pulse_resource_save", **args)
        assert created["design_system_gate"] == old["design_system_gate"]
        assert created["design_system_gate"]["outcome"] == "warning"
        assert created["preview"]["hash"] == sha256(b"").hexdigest()
        assert await _lite(mcp, "pulse_resource_save", **args) == created
        assert (await compare_page(kind, identity, screen_type="page", limit=1))["total_hint"] == 2
        page = await compare_page(kind, identity, screen_type="page", offset=1, limit=1, include_content=True)
        assert not page["items"][0]["has_html_content"] and page["items"][0]["html_content"] == ""

    screen = created["resource"]["id"]
    html = "<script>discard</script><main>Order details</main>"
    old_screen = old["screen"]["id"]
    design_ref = {"design_system_ref": "mockup-ds", "design_system_version": 2,
                  "design_system_evidence": {"tokens": ["surface", "text"]}}
    old = await _native("update_screen_mockup", entity_id=identity, screen_id=old_screen,
                        screen_type="modal", html_content=html, **design_ref)
    assert old.get("success"), old
    edit = {
        "scope_ref": scope, "resource_type": "mockup", "request_id": "modal", "resource_id": screen,
        "expected_revision": created["revision"], "content": html, "patch": {"screen_type": "modal", **design_ref},
    }
    stale = await mcp.call_tool_mcp("pulse_resource_save", {"board_id": "work", **edit})
    assert stale.isError and stale.structuredContent["error"]["code"] == "CONFLICT"
    current = await _lite(mcp, "pulse_read", target_type="resource", target_id=screen, profile="native",
                          scope_ref=scope, resource_type="mockup")
    edited = await _lite(
        mcp, "pulse_resource_save", **{**edit, "expected_revision": current["revision"]},
    )
    assert edited["design_system_gate"] == old["design_system_gate"]
    assert edited["design_system_gate"]["outcome"] == "pass"
    visible = await compare_page("spec", identity, screen_type="modal")
    assert len(visible["items"]) == 2 and all("html_content" not in row for row in visible["items"])
    full = await compare_page("spec", identity, screen_type="modal", include_content=True)
    assert [row["html_content"] for row in full["items"]] == ["<main>Order details</main>"] * 2
    assert all(row["design_system_ref"] == {"design_system_id": "mockup-ds", "version": 2}
               and row["design_system_evidence"] == design_ref["design_system_evidence"] for row in full["items"])

    old_note = await _native("annotate_mockup", entity_id=identity, screen_id=old_screen, text="Show the selected order")
    annotation = await rest.post(f"/api/v1/boards/work/spec/{identity}/screen-mockups/{screen}/annotations",
                                 json={"text": "Show the selected order"})
    assert annotation.status_code == 201, annotation.text
    assert old_note.get("success"), old_note
    assert {field: annotation.json()["annotation"][field] for field in ("text", "author_id")} == {
        field: old_note["annotation"][field] for field in ("text", "author_id")
    }
    assert any(row["annotations"] == [annotation.json()["annotation"]]
               for row in (await compare_page("spec", identity, screen_type="modal"))["items"])
    copy = await rest.post(f"/api/v1/boards/work/specs/{identity}/cards/mockup-card/copy-mockups", json={"screen_ids": [screen]})
    assert copy.status_code == 200 and copy.json()["copied"] == 1, copy.text
    card = await compare_page("card", "mockup-card", include_content=True)
    assert card["items"][0]["html_content"] == "<main>Order details</main>"
    copied_again = await _native("copy_mockups_to_card", spec_id=identity, card_id="mockup-card", screen_ids=[screen])
    same_copy = await rest.post(f"/api/v1/boards/work/specs/{identity}/cards/mockup-card/copy-mockups",
                                json={"screen_ids": [screen]})
    assert same_copy.status_code == 200 and same_copy.json() == copied_again, same_copy.text

    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        board = await session.get(Board, "work")
        board.settings = {**board.settings, "design_system_gate_mode": "blocking"}
    rejected = await mcp.call_tool_mcp("pulse_resource_save", {"board_id": "work", **args, "request_id": "blocked"})
    assert rejected.isError and rejected.structuredContent["error"]["code"] == "POLICY_BLOCKED"
    details = rejected.structuredContent["error"]["details"]
    assert details["reason"] == "design_system_required" and details["expected_design_system_id"] == "mockup-ds"
    assert (await compare_page("spec", identity))["total_hint"] == 2

    for kind in ("story", "ideation", "refinement", "spec"):
        identity = f"mockup-{kind}"
        collection = "stories" if kind == "story" else f"{kind}s"
        endpoint = f"/api/v1/{collection}/{identity}"
        before = await rest.get(endpoint)
        assert before.status_code == 200, before.text
        payload = before.json()
        old_id, new_id = (item["id"] for item in payload["screen_mockups"])
        removed = await _native("delete_screen_mockup", entity_type=kind, entity_id=identity, screen_id=old_id)
        assert removed == {"success": True, "screen_id": old_id}
        after = (await rest.get(endpoint)).json()
        assert [item["id"] for item in after["screen_mockups"]] == [new_id]
        patch = {"screen_mockups": []}
        if kind == "spec":
            patch.update(
                expected_spec_version=after["version"],
                expected_mockup_snapshot=mockup_collection_snapshot(
                    board_id="work", spec_id=identity, edition=after["edition"], mockups=after["screen_mockups"],
                ),
            )
        emptied = await rest.patch(endpoint, json=patch)
        assert emptied.status_code == 200, emptied.text
        assert (await compare_page(kind, identity))["items"] == []
    assert (await compare_page("card", "mockup-card", include_content=True))["total_hint"] == 1
