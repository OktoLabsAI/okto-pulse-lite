from test_workspace import call


def test_strict_schemas_rule_preservation_and_self_answer(call):
    project = call("project_save", name="Authoring", purpose="Use one local identity",
                   rules=[{"level": "required", "statement": "Read the local repository"}])["entity"]
    scope = {"project_id": project["id"]}
    call("project_save", id=project["id"], expected_revision=1, name="Updated", purpose="Same rules")
    assert call("read", ref=project["ref"])["entity"]["rules"][0]["level"] == "required"
    call("project_save", id=project["id"], expected_revision=2, name="Updated", purpose="Same rules", rules=[])
    assert call("read", ref=project["ref"])["entity"]["rules"] == []
    call("project_save", name="Rejected", purpose="Legacy gates", approval="yes", error="invalid_arguments")
    assert call("list", scope_ref="pulse-lite://workspace", kind="projects")["page"]["total"] == 1

    idea = call("discovery_save", **scope, title="Indicator", problem="Missing visibility", kind="ideation")["entity"]
    call("transition", **scope, target_type="discovery", target_id=idea["id"], expected_revision=1,
         action="complete", error="invalid_transition")
    call("transition", **scope, target_type="discovery", target_id=idea["id"], expected_revision=1, action="evaluate")
    question = call("message_post", **scope, subject_ref=idea["ref"],
                    kind="question", text="Which events are relevant?")["entity"]
    call("message_post", **scope, subject_ref=idea["ref"], kind="answer", text="Missing reference",
         reply_to="nonexistent", error="dangling_reference")
    answer = call("message_post", **scope, subject_ref=idea["ref"], kind="answer",
                  text="Only delivery events", reply_to=question["id"])["entity"]
    saved_question = call("read", ref=question["ref"])["entity"]
    saved_answer = call("read", ref=answer["ref"])["entity"]
    assert saved_question["answered"] is True
    assert saved_question["created_by"] == saved_answer["created_by"]
    assert len(call("list", scope_ref=idea["ref"], kind="messages")["items"]) == 2
    assert call("read", ref=idea["ref"])["entity"]["state"] == "evaluate"


def test_pinned_project_resources_and_knowledge_proposals(call):
    project = call("project_save", name="Knowledge", purpose="Retain exact sources")["entity"]
    scope = {"project_id": project["id"]}
    spec = call("spec_save", **scope, title="Indicator", purpose="Delivery", scope="Board",
                delivery_context="brownfield")["entity"]
    fields = {"owner_ref": project["ref"], "kind": "knowledge", "title": "Delivery checklist"}
    first = call("resource_save", **scope, **fields, content="# Initial workflow")["entity"]
    second = call("resource_save", **scope, **fields, id=first["id"], expected_revision=1, content="# Revised workflow")["entity"]
    pinned = second["ref"] + "/revisions/2"
    call("relation_save", **scope, source_ref=spec["ref"], target_ref=pinned, relation="uses_resource")
    call("resource_save", **scope, **fields, id=first["id"], expected_revision=2, content="# Newer workflow")
    assert call("read", ref=pinned)["entity"]["content"] == "# Revised workflow"
    assert call("read", ref=spec["ref"], section="relations")["relations"][0]["target_ref"] == pinned

    guide = call("next", **scope, target_type="spec", target_id=spec["id"])
    proposal = call("knowledge_propose", **scope, source_ref=spec["ref"], target_ref=first["ref"],
                    kind="impacts", rationale="Delivery guidance")["entity"]
    call("transition", **scope, target_type=proposal["entity_type"], target_id=proposal["id"],
         expected_revision=proposal["revision"], action="apply")
    assert call("next", **scope, target_type="spec", target_id=spec["id"]) == guide
    hits = call("knowledge_search", **scope, query="Indicator", layer="working")["hits"]
    assert next(hit for hit in hits if hit["source"]["id"] == spec["id"])["related_refs"] == [first["ref"]]


def test_relationships_reject_cross_project_references_without_writes(call):
    first = call("project_save", name="First", purpose="Independent scope")["entity"]
    second = call("project_save", name="Second", purpose="Independent scope")["entity"]
    specs = [call("spec_save", project_id=project["id"], title="Delivery", purpose="Visibility",
                  scope="Show status", delivery_context="greenfield")["entity"] for project in (first, second)]
    call("relation_save", project_id=first["id"], source_ref=specs[0]["ref"],
         target_ref=specs[1]["ref"], relation="depends_on", error="scope_mismatch")
    assert call("list", scope_ref=first["ref"], kind="relations")["items"] == []
    assert call("list", scope_ref=second["ref"], kind="relations")["items"] == []
