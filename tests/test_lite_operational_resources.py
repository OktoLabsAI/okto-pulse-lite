from hashlib import sha256
import json
from pathlib import Path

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
