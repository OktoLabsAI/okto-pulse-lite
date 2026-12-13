from hashlib import sha256
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator
import pytest

from pulse_lite.adapters import lite_operational_resources as resources


def test_catalog_lists_eight_metadata_entries_without_reading_markdown(monkeypatch):
    resource_dir = resources._files()
    reads = []

    class FileProbe:
        def joinpath(self, name):
            reads.append(name)
            return resource_dir.joinpath(name)

    resources.operational_resources.cache_clear()
    monkeypatch.setattr(resources, "_files", FileProbe)
    assert len(resources.operational_resources()) == 8
    assert reads == ["manifest.json"]


def test_each_guide_matches_its_contract_and_metadata():
    contract = Path(__file__).resolve().parents[1] / "contracts" / "operational-resource.schema.json"
    validator = Draft202012Validator(json.loads(contract.read_bytes()))
    for entry in resources.operational_resources():
        document = resources.read_operational_resource(entry.uri)
        validator.validate(document)
        content = document["content"].encode("utf-8")
        assert len(content) == entry.content_bytes <= entry.token_budget
        assert sha256(content).hexdigest() == entry.sha256


def test_unknown_guide_is_not_resolved_as_a_file():
    with pytest.raises(KeyError):
        resources.read_operational_resource("pulse-lite://guides/../bootstrap")


def test_specification_guide_example_matches_unified_validation_contract():
    from core.domain.spec_planning import SpecPlanningManifest
    from core.domain.spec_qualitative_assessment import SpecQualitativeAssessment
    from pulse_lite.adapters.lite_mcp_host import _schema

    guide = resources.read_operational_resource("pulse-lite://guides/specification")["content"]
    example = guide.split("Example `pulse_transition` submission", 1)[1]
    request = json.loads(example.split("```json pulse_transition\n", 1)[1].split("\n```", 1)[0])
    Draft202012Validator(_schema("pulse_transition", "input")).validate(request)
    validation = request["validation"]
    SpecPlanningManifest.model_validate(validation["expected_planning_manifest"])
    SpecQualitativeAssessment.model_validate(validation["qualitative_assessment"])
    for field in SpecQualitativeAssessment.model_fields:
        assert f"| `{field}` |" in guide


def test_all_guide_requests_match_public_tool_schemas():
    from pulse_lite.adapters.lite_mcp_host import _schema

    transition = _schema("pulse_transition", "input")
    transition_validator = Draft202012Validator(transition)
    covered = set()
    for guide in resources.operational_resources():
        content = resources.read_operational_resource(guide.uri)["content"]
        examples = re.findall(r"^```json (\w+)\n(.*?)\n```", content, re.M | re.S)
        assert len(examples) == len(re.findall(r"^```json\b", content, re.M)), guide.name
        requests = [(name, json.loads(body)) for name, body in examples]
        for name, payload in requests:
            if name.startswith("pulse_"):
                covered.add(name)
            if name == "pulse_transition":
                transition_validator.validate(payload)
            elif name == "checklist_item":
                validation = next(branch["properties"]["validation"] for branch in transition["oneOf"]
                                  if "validation" in branch["properties"])
                checklist = validation["properties"]["checklist"]
                transition_validator.evolve(schema=checklist["items"]).validate(payload)
            elif name.startswith("pulse_"):
                Draft202012Validator(_schema(name, "input")).validate(payload)
            else:
                base = next(value for tool, value in requests if tool == "pulse_transition")
                if name == "finding":
                    evidence = {**base["ambiguity_assessment"], "score": 3, "findings": [payload]}
                    transition_validator.validate({**base, "ambiguity_assessment": evidence})
                else:
                    assert name == "knowledge_resolutions"
                    transition_validator.validate({**base, "validation": {**base["validation"], **payload}})

    contracts = Path(__file__).resolve().parents[1] / "contracts" / "migration"
    assert covered == {p.name.split(".")[0] for p in contracts.glob("pulse_*.input.schema.json")}


def test_mcp_instructions_keep_pulse_operations_inside_the_connection():
    from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
    from unittest.mock import AsyncMock

    host = build_lite_mcp_host(AsyncMock(), AsyncMock())
    text = [host.instructions, *(resources.read_operational_resource(guide.uri)["content"]
                                 for guide in resources.operational_resources())]
    for instruction in text:
        assert not re.search(r"\bREST\b|/api/v\d|\bOpenAPI\b|\bBearer\b|pulse-lite test-runner|/docs\b",
                             instruction, re.I)
    assert "target_type=guideline" in host.instructions


def test_precedence_rejects_mixed_scopes_and_points_to_the_predecessor_graph():
    from pulse_lite.adapters.lite_mcp_host import _schema
    from pulse_lite.inbound.lite_mcp_next_step import primary_next_step

    validate = Draft202012Validator(_schema("pulse_relation_save", "input"))
    edge = {"board_id": "board", "source": {"type": "spec", "id": "first"},
            "target": {"type": "spec", "id": "second"}, "operation": "add", "relation_type": "precedes",
            "expected_revision": 2, "expected_edition": 1, "request_id": "link"}
    validate.validate(edge)
    assert not validate.is_valid({**edge, "target": {"type": "task", "id": "second"}})
    assert not validate.is_valid({**edge, "relation_type": "depends_on"})
    step = primary_next_step("board", {"target": edge["target"], "lifecycle": "validated", "next_actions": []},
                             [{"blocking": True, "next_action": "read_spec_dependencies"}])
    assert step["tool"] == "pulse_read"
    assert step["state"] == "blocked"
    assert step["arguments"]["target_id"] == "spec:second"
    Draft202012Validator(_schema("pulse_read", "input")).validate(step["arguments"])


def test_next_step_ambiguity_examples_match_each_advertised_branch():
    from pulse_lite.adapters.lite_mcp_host import _schema
    from pulse_lite.inbound.lite_mcp_next_step import primary_next_step

    validator = Draft202012Validator(_schema("pulse_transition", "input"))
    for kind in ("ideation", "refinement"):
        entity_ref = {"type": kind, "id": "example"}
        guide = {
            "target": entity_ref, "lifecycle": "evaluating", "next_actions": ["transition:record_ambiguity"],
            "next_transition": {
                "tool": "pulse_transition",
                "required_fields": ["request_id", "ambiguity_assessment"],
                "arguments": {"board_id": "board", "entity_ref": entity_ref,
                              "action": "record_ambiguity", "expected_revision": 123},
            },
        }
        step = primary_next_step("board", guide, [])
        assessment = step["example_fields"]["ambiguity_assessment"]
        assert ("scope" in assessment) == (kind == "ideation")
        assert assessment["findings"][0]["anchor"] == {"anchor_type": "whole_artifact"}
        request = {**step["arguments"], "request_id": "assessment-example", **step["example_fields"]}
        validator.validate(request)
        incorrect = {**request, "entity_ref": {**entity_ref, "type": "refinement" if kind == "ideation" else "ideation"}}
        assert not validator.is_valid(incorrect)


@pytest.mark.asyncio
async def test_mcp_resource_projection_matches_fallback_reads_without_eager_bodies(monkeypatch):
    from fastmcp import Client, FastMCP

    reads = []
    read_document = resources.read_operational_resource

    def observed_read(uri):
        reads.append(uri)
        return read_document(uri)

    monkeypatch.setattr(resources, "read_operational_resource", observed_read)
    host = FastMCP("Pulse Lite resources")
    resources.register_operational_resources(host)
    async with Client(host) as client:
        listed = {str(resource.uri): resource for resource in await client.list_resources()}
        assert reads == []
        assert set(listed) == {guide.uri for guide in resources.operational_resources()}
        for guide in resources.operational_resources():
            entry = listed[guide.uri]
            assert entry.mimeType == "text/markdown"
            assert entry.meta["pulseLite"]["version"] == guide.version
            assert entry.meta["pulseLite"]["sha256"] == guide.sha256
            native, = await client.read_resource(guide.uri)
            assert native.text == read_document(guide.uri)["content"]
        assert reads == [guide.uri for guide in resources.operational_resources()]
