import os

import pytest

from core.application.workspace import Workspace
from core.contracts import registry, validator
from pulse_lite.resources import catalogue
from pulse_lite.startup import configuration, installation, locked


@pytest.fixture
def call(tmp_path):
    with locked(tmp_path):
        path, _ = installation(tmp_path, create=True)
        configuration(tmp_path, create=True)
    workspace = Workspace(path, catalogue())

    def run(tool, *, error=None, **arguments):
        name = "pulse_" + tool
        response = workspace.call(name, arguments)
        validator(registry()[name]["output"]).validate(response)
        if error:
            assert response["status"] == "error", response
            assert response["error"]["code"] == error, response
            return response["error"]
        assert response["status"] == "ok", response
        return response["data"]

    return run


def test_workspace_execution_and_report_retry(call):
    def save(tool, **fields):
        return call(tool + "_save", **fields)["entity"]

    def move(item, action, **fields):
        return call("transition", project_id=item["project_id"], target_type=item["entity_type"],
                    target_id=item["id"], expected_revision=read(item)["revision"], action=action, **fields)

    def read(item):
        return call("read", ref=item["ref"])["entity"]

    project = save("project", name="Lite board", purpose="Ship an indicator")
    common = {"project_id": project["id"]}
    idea = save("discovery", **common, title="Indicator", problem="Visibility", kind="ideation")
    assert move(idea, "evaluate")["entity"]["state"] == "evaluate"
    idea_content_fields = {"title": "Indicator", "problem": "Improved visibility", "kind": "ideation"}
    call("discovery_save", **common, id=idea["id"], expected_revision=2,
         **idea_content_fields, error="invalid_transition")
    move(idea, "revise")
    save("discovery", **common, id=idea["id"], expected_revision=3, **idea_content_fields)
    move(idea, "evaluate")
    assert move(idea, "complete")["entity"]["state"] == "done"
    assert move(idea, "reopen")["entity"]["state"] == "draft"
    assert move(idea, "cancel", reason="Captured in another ideation")["entity"]["state"] == "cancelled"
    assert move(idea, "reopen")["entity"]["state"] == "draft"
    move(idea, "evaluate")
    assert move(idea, "cancel", reason="Superseded while in evaluation")["entity"]["state"] == "cancelled"
    assert call("read", ref=idea["ref"], section="history")["entries"][0]["action"] == "transitioned"

    spec = save("spec", **common, title="Delivery indicator", purpose="Visibility", scope="Display indicator",
                delivery_context="greenfield", source_id=idea["id"])
    scope = common | {"spec_id": spec["id"]}
    initial = call("next", **common, target_type="spec", target_id=spec["id"])
    assert initial["implementation"]["percent"] is None
    assert initial["validation"]["percent"] is None
    assert initial["next_actions"][0]["tool"] == "pulse_requirement_save"
    move(spec, "start", error="invalid_transition")

    req = save("requirement", **scope, kind="functional", statement="An indicator appears on delivery")
    criterion = save("criterion", **common, requirement_id=req["id"], statement="Show delivered")
    card = save("card", **scope, title="Implement indicator", objective="Display delivered", kind="task")
    save("relation", **common, source_ref=card["ref"], target_ref=criterion["ref"], relation="implements")
    scenario = save("scenario", **scope, title="Shows delivered", criterion_ids=[criterion["id"]],
                    given="A board", when="Delivery completes", then="Shows delivered", method="inspection")
    move(spec, "evaluate")
    move(spec, "complete", error="invalid_transition")
    move(spec, "start")
    move(card, "start")

    revision = read(card)["revision"]
    report = {"card_id": card["id"], "expected_revision": revision, "request_id": "record-2026-01",
              "implementation": [{"criterion_id": criterion["id"], "status": "done"}],
              "validation": [{"scenario_id": scenario["id"], "status": "passed"}]}
    result = call("report_progress", **common, **report)
    assert result["guide"]["implementation"]["percent"] == 100
    assert result["guide"]["validation"]["percent"] == 100
    assert call("report_progress", **common, **report)["replayed"] is True
    assert move(card, "complete")["entity"]["state"] == "done"
    assert move(spec, "complete")["entity"]["state"] == "done"
    assert len(call("list", scope_ref=card["ref"], kind="progress")["items"]) == 1
    call("card_save", **scope, title="New scope", objective="Expand board", kind="task", error="invalid_transition")
    assert call("read", ref=card["ref"], section="progress")["reports"][0]["id"] == result["report"]["id"]
    events = call("read", ref=card["ref"], section="history")["entries"]
    assert events[0]["action"] == "transitioned"
    assert call("read", ref=events[0]["detail_ref"])["view"] == "history_event"
    context = call("read", ref=card["ref"], section="context")
    assert {row["id"] for row in context["items"]} >= {req["id"], criterion["id"], scenario["id"]}
    canonical = call("knowledge_search", project_id=project["id"], query="Delivery indicator", layer="canonical")
    assert any(hit["source"]["id"] == spec["id"] and "/revisions/" in hit["source"]["ref"] for hit in canonical["hits"])
    move(spec, "reopen")
    assert read(spec)["state"] == "in_progress"
    save("spec", **common, id=spec["id"], expected_revision=read(spec)["revision"],
         title="Second revision", purpose="A different purpose", scope="Revised scope", delivery_context="greenfield")
    after = call("knowledge_search", project_id=project["id"], query="Delivery indicator", layer="canonical")
    assert {hit["source"]["ref"] for hit in after["hits"]} == {hit["source"]["ref"] for hit in canonical["hits"]}


@pytest.mark.parametrize("uri", catalogue())
def test_operational_reference_has_exact_hash(call, uri):
    from hashlib import sha256

    body = call("read", ref=uri)
    assert body["content_hash"] == sha256(body["content"].encode()).hexdigest()


def test_home_precedence_and_concurrent_init_lock(tmp_path, monkeypatch):
    from pulse_lite.config import resolve_home
    from pulse_lite.startup import db_path

    chosen = tmp_path / "choice"
    monkeypatch.setenv("PULSE_LITE_HOME", os.fspath(tmp_path / "environment"))
    assert resolve_home([str(chosen)]) == chosen.resolve()
    with pytest.raises(ValueError):
        resolve_home([str(chosen), str(tmp_path / "different")])
    with locked(chosen):
        db, first_token = installation(chosen, create=True)
        assert db == db_path(chosen)
        assert configuration(chosen, create=True)["port"] == 8110
        with pytest.raises(ValueError):
            with locked(chosen):
                pass
        _, second_token = installation(chosen, create=True)
        assert first_token == second_token


def test_content_chunks_preserve_utf8_and_cursor_revisions(call):
    from core.contracts import json_bytes

    project = call("project_save", name="Board", purpose="Test resource storage")["entity"]
    content = "✦♻🛠" * 4_800
    fields = {"project_id": project["id"], "owner_ref": project["ref"], "title": "Large",
              "kind": "knowledge", "content": content}
    resource = call("resource_save", **fields)["entity"]
    sections = []
    cursor = None
    while True:
        data = call("read", ref=resource["ref"], **({"cursor": cursor} if cursor else {}))
        assert len(json_bytes({"status": "ok", "data": data})) <= 16_384
        assert data["view"] == "resource_content"
        assert data["chunk"]["start"] == sum(map(len, sections))
        sections.append(data["chunk"]["text"])
        cursor = data["chunk"]["next_cursor"]
        if not cursor:
            break
    assert "".join(sections) == content
    first = call("read", ref=resource["ref"])["chunk"]["next_cursor"]
    call("resource_save", **(fields | {"content": "Changed"}), id=resource["id"], expected_revision=resource["revision"])
    call("read", ref=resource["ref"], cursor=first, error="cursor_expired")
    assert call("read", ref=resource["ref"] + "/revisions/1")["resource"]["content_revision"] == 1
