"""Check resource hashes, names, budgets, acyclic prerequisites and contracts.

These static checks do not prove installed MCP resource loading or runtime
behavior. Use --allow-missing-contracts only while assembling the design.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED_TOPICS = {"bootstrap", "discovery", "specification", "execution", "progress", "project-resources", "knowledge", "recovery"}
REMOVED_TOOLS = {"pulse_review_submit", "pulse_evidence_submit"}


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def check_acyclic(graph):
    visited, active = set(), set()
    def visit(node):
        if node in active:
            raise AssertionError(f"Mandatory loading cycle: {node}")
        if node in visited:
            return
        active.add(node)
        for dependency in graph[node]:
            assert dependency in graph, f"Unknown mandatory resource: {dependency}"
            visit(dependency)
        active.remove(node)
        visited.add(node)
    for node in graph:
        visit(node)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tools", type=Path)
    parser.add_argument("--allow-missing-contracts", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    resources = manifest["resources"]
    tools = set(manifest["tool_to_primary_resource"])
    assert len(resources) == manifest["resource_count"] == 8
    assert {record["topic"] for record in resources} == EXPECTED_TOPICS
    assert len(tools) == manifest["global_tool_count"] == 19
    assert not REMOVED_TOOLS.intersection(tools)
    assert manifest["contract_status"] == "implementation_plan_not_installed"
    assert manifest["loading"]["automatic_transitive_load"] is False
    assert manifest["loading"]["all_bodies_in_tools_list"] is False
    version = manifest["manifest_version"]
    uris = {record["uri"] for record in resources}
    assert len(uris) == 8
    mentioned = set()
    primary_tools = []
    checks = []
    for record in resources:
        path = (ROOT / record["path"]).resolve()
        assert path.parent == ROOT, "Resource paths must be confined to the package"
        content = path.read_bytes()
        body = content.decode("utf-8")
        assert hashlib.sha256(content).hexdigest() == record["sha256"], f"Hash drift: {path.name}"
        assert len(content) == record["utf8_bytes"]
        assert len(body.split()) == record["whitespace_words"]
        assert f"Version: {version}." in body
        assert record["uri"] == f"pulse-lite://protocol/{record['topic']}@{version}"
        assert f"URI: {record['uri']}" in body
        assert record["version"] == version
        names = set(re.findall(r"\bpulse_[a-z_]+\b", body))
        assert names == set(record["tool_names_mentioned"])
        assert names <= tools, f"Undeclared tool names: {sorted(names-tools)}"
        links = set(re.findall(r"pulse-lite://protocol/[a-z-]+@[a-zA-Z0-9.\-]+", body))
        assert links <= uris, f"Unresolved protocol URI: {sorted(links-uris)}"
        assert len(content) <= manifest["size_budget"]["per_resource_max_utf8_bytes"]
        mentioned |= names
        primary_tools.extend(record["primary_tools"])
        for tool in record["primary_tools"]:
            assert manifest["tool_to_primary_resource"][tool] == record["uri"]
        checks.append(f"{record['topic']}: hash, size, version, names and URI integrity")
    assert mentioned == tools, f"Tools absent from all operating guidance: {sorted(tools-mentioned)}"
    assert len(primary_tools) == len(set(primary_tools)) == 19
    check_acyclic({record["uri"]: record["required_resources"] for record in resources})
    assert sum(record["utf8_bytes"] for record in resources) == manifest["totals"]["utf8_bytes"]
    assert manifest["totals"]["utf8_bytes"] <= manifest["size_budget"]["all_resource_bodies_max_utf8_bytes"]
    assert max(manifest["totals"]["bootstrap_plus_activity_utf8_bytes"].values()) <= manifest["size_budget"]["bootstrap_plus_one_max_utf8_bytes"]
    checks.append("Exactly eight resources, nineteen tools, complete primary mapping, budgets and no mandatory loading cycle")

    catalog_path = args.tools or ROOT / manifest["tools_catalog_path"]
    contract_status = "not_checked_missing"
    if catalog_path.exists():
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        entries = catalog["tools"] if isinstance(catalog, dict) else catalog
        catalog_names = {entry["name"] for entry in entries}
        assert catalog_names == tools, f"Tool catalogue drift: {sorted(catalog_names ^ tools)}"
        by_name = {entry["name"]: entry for entry in entries}
        report = by_name["pulse_report_progress"]["inputSchema"]
        assert "expected_revision" in report["properties"]
        assert "expected_revision" in report["required"]
        report_enums = [set(node["enum"]) for node in walk(report) if "enum" in node]
        assert {"not_started", "in_progress", "done"} in report_enums
        assert {"not_run", "passed", "failed", "blocked"} in report_enums
        scenario = by_name["pulse_scenario_save"]["inputSchema"]
        assert any("criterion_ids" in node.get("properties", {}) for node in walk(scenario))
        transition = by_name["pulse_transition"]["inputSchema"]
        assert any({"apply", "dismiss", "evaluate", "revise"} <= set(node.get("enum", [])) for node in walk(transition))
        relation = by_name["pulse_relation_save"]["inputSchema"]
        assert "corrects" in relation["properties"]["relation"]["enum"]
        expected_states = {
            "Discovery": {"draft", "evaluate", "done", "cancelled"},
            "Spec": {"draft", "evaluate", "in_progress", "done", "cancelled"},
            "Card": {"not_started", "in_progress", "blocked", "done", "cancelled"},
        }
        for entity, states in expected_states.items():
            entity_path = catalog_path.parent / "domain" / f"{entity}.schema.json"
            entity_schema = json.loads(entity_path.read_text(encoding="utf-8"))
            assert set(entity_schema["properties"]["state"]["enum"]) == states
        project = by_name["pulse_project_save"]["inputSchema"]
        assert {"rules", "repository_paths"} <= set(project["properties"])
        assert not {"rules", "repository_paths"}.intersection(project["required"])
        forbidden = {"base_ref", "issuer", "reviewer_id", "human_approval", "approval_mode", "signed_receipt", "proof_ledger"}
        for entry in entries:
            for node in walk(entry["inputSchema"]):
                assert not forbidden.intersection(node.get("properties", {})), f"Removed protocol fields in {entry['name']}"
        checks.append("Nineteen input contracts and lifecycle states agree with report states, scenario coverage, evaluate/revise, corrects, proposal disposition and optional project rules")
        contract_status = "checked"
    else:
        assert args.allow_missing_contracts, f"Missing input contract catalogue: {catalog_path}"
    try:
        import jsonschema
        jsonschema.Draft202012Validator(json.loads((ROOT / "manifest.schema.json").read_text())).validate(manifest)
        checks.append("Manifest validates against manifest.schema.json")
        manifest_schema_status = "checked"
        read_path = catalog_path.parent / "outputs" / "ReadResult.schema.json"
        if read_path.exists():
            read_schema = json.loads(read_path.read_text(encoding="utf-8"))
            definitions = read_schema["$defs"]
            assert {"Page", "TextChunk", "ContentChunkBody", "ResourceContentBody", "ContextBody", "ProtocolBody"} <= set(definitions)
            assert {"has_more", "next_cursor"} <= set(definitions["TextChunk"]["properties"])
            assert {"has_more", "next_cursor"} <= set(definitions["Page"]["properties"])
            assert definitions["ContextBody"]["properties"]["detail_policy"]["const"] == "read_all_obligations_before_execution"
            validator = jsonschema.Draft202012Validator(read_schema)
            for record in resources:
                body = (ROOT / record["path"]).read_text(encoding="utf-8")
                response = {"status": "ok", "data": {"view": "protocol", "ref": record["uri"], "version": version,
                            "content_hash": record["sha256"], "content": body}}
                validator.validate(response)
                assert len(json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) <= 16384
            checks.append("Eight exact protocol payloads validate against ReadResult and fit 16KiB; bounded context/page/chunk contracts are present")
            read_contract_status = "checked"
        else:
            assert args.allow_missing_contracts, f"Missing read output contract: {read_path}"
            read_contract_status = "not_checked_missing"
    except ImportError:
        manifest_schema_status = "not_checked_jsonschema_unavailable"
        read_contract_status = "not_checked_jsonschema_unavailable"
    output = {"status": "passed", "resource_count": 8, "tool_count": 19, "contracts": contract_status,
              "manifest_schema": manifest_schema_status, "read_output_contract": read_contract_status, "checks": checks,
              "limits": ["Static design checks only; no installed MCP host exercised.", "Native resource and pulse_read body parity must be tested in the implementation.", "No target local model, tokenizer, quantization or end-to-end latency benchmark has been run."]}
    (ROOT / "validation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
