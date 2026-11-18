"""Cross-check the build-plan handoff, not the future Pulse Lite application."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TOOLS = {
    "pulse_project_save", "pulse_list", "pulse_read", "pulse_next", "pulse_discovery_save", "pulse_spec_save",
    "pulse_requirement_save", "pulse_criterion_save", "pulse_scenario_save", "pulse_card_save", "pulse_resource_save",
    "pulse_relation_save", "pulse_message_post", "pulse_report_progress", "pulse_transition", "pulse_knowledge_search",
    "pulse_knowledge_propose", "pulse_retire", "pulse_decision_save"
}


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def main():
    checks = []
    required = ["PLAN.md", "README.md", "IMPLEMENTATION_HANDOFF.md", "design/decisions.json", "design/lifecycle.json",
                "design/provenance.json", "design/reuse-map.json", "design/progress-rules.json", "design/progress-semantics.md",
                "implementation/phases.json", "implementation/tasks.json", "implementation/tasks.schema.json",
                "design/startup.md", "design/startup.json", "design/cli-config.schema.json", "design/CHANGELOG_R2.md",
                "design/CHANGELOG_R3.md", "design/REPOSITORY_LAYOUT.md", "design/repository-layout.json",
                "tests/acceptance-matrix.json", "evaluation/benchmark.json", "contracts/README.md"]
    assert all((ROOT / name).is_file() for name in required)
    checks.append("All normative handoff files exist")
    json_files = sorted(ROOT.rglob("*.json"))
    for path in json_files:
        json.loads(path.read_text(encoding="utf-8"))
    schemas = sorted(ROOT.rglob("*.schema.json"))
    for path in schemas:
        Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
    checks.append(f"All JSON parses and {len(schemas)} JSON Schema documents are structurally valid")
    tools = read("contracts/tools.json")["tools"]
    registry = read("contracts/registry.json")
    names = {tool["name"] for tool in tools}
    assert len(tools) == 19 and names == EXPECTED_TOOLS == set(registry["tools"])
    assert not registry["default_mcp_output_schema_advertisement"]
    assert all("outputSchema" not in tool for tool in tools)
    for name, paths in registry["tools"].items():
        assert (ROOT / "contracts" / paths["input"]).is_file()
        assert (ROOT / "contracts" / paths["output"]).is_file()
    checks.append("Exactly19 typed public tools and complete input/output mapping; output unions absent from default prompt catalogue")
    forbidden = {"payload", "issuer", "receipt", "receipt_id", "proof", "reviewer_id", "human_approval", "human_approved", "actor_id", "base_ref", "percent", "percentage"}
    for tool in tools:
        for node in walk(tool["inputSchema"]):
            assert not forbidden.intersection(node.get("properties", {})), tool["name"]
            if node.get("type") == "object" and "properties" in node:
                assert node.get("additionalProperties") is False, tool["name"]
    report_schema = read("contracts/inputs/pulse_report_progress.schema.json")
    assert "stale" not in report_schema["properties"]["validation"]["items"]["properties"]["status"]["enum"]
    checks.append("Inputs are closed typed objects without generic payload, human/receipt authority or model-supplied percentages")
    lifecycle = read("design/lifecycle.json")
    transition = read("contracts/inputs/pulse_transition.schema.json")
    target_types = set(transition["properties"]["target_type"]["enum"])
    actions = set(transition["properties"]["action"]["enum"])
    for row in lifecycle["transitions"]:
        assert row["target"] in target_types and row["action"] in actions
        entity_name = {"knowledge_proposal": "KnowledgeProposal"}.get(row["target"], row["target"].title())
        entity_schema = read(f"contracts/domain/{entity_name}.schema.json")
        states = set(entity_schema["properties"]["state"]["enum"])
        assert set(row["from"]) <= states
        assert row["to"] == "preserve" or row["to"] in states
    assert set(lifecycle["retirement"]["targets"]) == set(read("contracts/inputs/pulse_retire.schema.json")["properties"]["target_type"]["enum"])
    checks.append("Lifecycle actions, targets and state enums agree with domain/command contracts")
    assert set(read("contracts/domain/Discovery.schema.json")["properties"]["state"]["enum"]) == {"draft", "evaluate", "done", "cancelled"}
    assert set(read("contracts/domain/Spec.schema.json")["properties"]["state"]["enum"]) == {"draft", "evaluate", "in_progress", "done", "cancelled"}
    assert {"evaluate", "revise"} <= actions
    assert "corrects" in read("contracts/inputs/pulse_relation_save.schema.json")["properties"]["relation"]["enum"]
    assert "correction_ref" in read("design/guide.output.schema.json")["$defs"]["Issue"]["properties"]
    checks.append("R2 evaluate/revise states and explicit corrective routing exist without a new tool")
    guide_schema = Draft202012Validator(read("design/guide.output.schema.json"))
    guide_output = Draft202012Validator(read("contracts/outputs/GuideResult.schema.json"))
    progress_output = Draft202012Validator(read("contracts/outputs/ProgressResult.schema.json"))
    report_example = next(example["data"] for example in read("contracts/examples/outputs.json")["ProgressResult"] if example["status"] == "ok")
    guide_count = 0
    for path in sorted((ROOT / "design/guide-examples").glob("*.json")):
        guide = json.loads(path.read_text(encoding="utf-8"))
        guide_schema.validate(guide)
        guide_output.validate({"status": "ok", "data": guide})
        progress_output.validate({"status": "ok", "data": {**report_example, "guide": guide}})
        for action in guide["next_actions"]:
            assert action["tool"] is None or action["tool"] in names
        guide_count += 1
    checks.append(f"All{guide_count} reference guides validate as bodies and in both tool envelopes")
    manifest = read("resources/manifest.json")
    assert manifest["resource_count"] == 8 and manifest["global_tool_count"] == 19
    assert set(manifest["tool_to_primary_resource"]) == names
    for resource in manifest["resources"]:
        content = (ROOT / "resources" / resource["path"]).read_bytes()
        assert len(content) == resource["utf8_bytes"]
        assert hashlib.sha256(content).hexdigest() == resource["sha256"]
    checks.append("Eight protocol resource bodies/hashes and complete tool-to-resource mapping agree")
    phase_rows = read("implementation/phases.json")["phases"]
    phases = {phase["id"]: phase for phase in phase_rows}
    visited = set()
    visiting = set()
    def visit(key):
        assert key not in visiting, "Phase cycle"
        if key in visited:
            return
        visiting.add(key)
        for dependency in phases[key]["depends_on"]:
            assert dependency in phases
            visit(dependency)
        visiting.remove(key)
        visited.add(key)
    for key in phases:
        visit(key)
    acceptances = read("tests/acceptance-matrix.json")["cases"]
    assert len({case["id"] for case in acceptances}) == len(acceptances)
    assert all(case["phase"] in phases for case in acceptances)
    checks.append(f"{len(phases)} acyclic construction phases and{len(acceptances)} uniquely identified product acceptance cases")
    task_doc = read("implementation/tasks.json")
    Draft202012Validator(read("implementation/tasks.schema.json")).validate(task_doc)
    task_rows = task_doc["tasks"]
    tasks = {row["id"]: row for row in task_rows}
    assert len(tasks) == len(task_rows)
    task_visited, task_visiting = set(), set()
    def visit_task(key):
        assert key not in task_visiting, "Task dependency cycle"
        if key in task_visited:
            return
        task_visiting.add(key)
        for dependency in tasks[key]["depends_on"]:
            assert dependency in tasks
            visit_task(dependency)
        task_visiting.remove(key)
        task_visited.add(key)
    for key in tasks:
        assert tasks[key]["phase"] in phases
        visit_task(key)
    acceptance_by_id = {case["id"]: case for case in acceptances}
    covered = set()
    for row in task_rows:
        for case_id in row["acceptance_ids"]:
            assert case_id in acceptance_by_id
            assert acceptance_by_id[case_id]["phase"] == row["phase"]
            covered.add(case_id)
    assert covered == set(acceptance_by_id)
    checks.append(f"{len(tasks)} acyclic implementation tasks map all product acceptance cases to the correct phase")
    layout = read("design/repository-layout.json")
    assert layout["plan_revision"] == "R3" and layout["contract_version"] == "2.0-plan"
    project_layout = layout["python_project"]
    assert project_layout["root_manifest"] == "pyproject.toml"
    assert project_layout["project_count"] == project_layout["distribution_count"] == project_layout["wheel_count_per_release_target"] == 1
    assert project_layout["internal_import_packages"] == ["core", "pulse_lite"]
    assert project_layout["independent_core_install"] is False and project_layout["core_dependency_declaration"] is False
    assert project_layout["legacy_runtime_dependencies"] == []
    assert layout["frontend_build"]["private"] is True and layout["frontend_build"]["separate_product"] is False
    assert layout["packaging"]["must_test_outside_checkout"] is True
    assert layout["packaging"]["editable_core_install_allowed"] is False
    assert layout["packaging"]["pythonpath_hack_allowed"] is False
    target_paths = [path for task in task_rows for path in task["artifacts"]] + [path for phase in phase_rows for path in phase["artifacts"]]
    for prefix in layout["superseded_target_prefixes"]:
        assert not any(path.startswith(prefix) for path in target_paths), prefix
    for path in layout["forbidden_project_layouts"]:
        assert path not in target_paths
    assert "src/core/storage/migrations/" in target_paths and "migrations/" not in target_paths
    assert "src/core/contracts/schemas/" in target_paths
    assert any(path.startswith("src/core/application/") for path in target_paths)
    assert any(path.startswith("src/core/domain/") for path in target_paths)
    assert "src/pulse_lite/composition.py" in target_paths and "src/pulse_lite/transport/mcp.py" in target_paths
    assert {f"MONOREPO-{i:02d}" for i in range(1, 6)} <= covered
    assert read("design/decisions.json")["plan_revision"] == read("design/provenance.json")["plan_revision"] == "R3"
    reuse = read("design/reuse-map.json")
    assert reuse["plan_revision"] == "R3"
    assert reuse["strategy"]["layout_contract"] == "design/repository-layout.json"
    for component in reuse["components"]:
        for path in component["implementation_targets"]:
            assert not any(path.startswith(prefix) for prefix in layout["superseded_target_prefixes"])
    checks.append("R3 single-project monorepo, src/core destinations, one distribution and five mapped packaging/import acceptance cases are consistent")
    startup = read("design/startup.json")
    config_validator = Draft202012Validator(read("design/cli-config.schema.json"))
    config_validator.validate(startup["configuration"]["default"])
    for fixture in startup["configuration_fixtures"]:
        assert config_validator.is_valid(fixture["value"]) is fixture["valid"], fixture["id"]
    assert startup["mcp_resource"] is False
    assert startup["commands"]["serve"]["automatic_initialization"] is True
    assert startup["commands"]["serve"]["requires_prior_init"] is False
    assert startup["configuration"]["client_configuration_written"] is False
    assert startup["configuration"]["agent_profiles_seeded"] is False
    checks.append(f"Startup rules and {len(startup['configuration_fixtures'])} configuration fixtures agree; runtime startup cases remain unexecuted")
    contract_check = read("contracts/validation-independent.json")
    resource_check = read("resources/validation.json")
    reference_check = read("tests/progress-reference-results.json")
    assert contract_check["status"] == resource_check["status"] == "passed"
    assert reference_check["failures"] == reference_check["errors"] == 0
    assert reference_check["passed"] == reference_check["tests_run"]
    lifecycle_check = read("tests/lifecycle-reference-results.json")
    assert lifecycle_check["failures"] == lifecycle_check["errors"] == 0
    assert lifecycle_check["passed"] == lifecycle_check["tests_run"]
    checks.append("Independent contract, resource, progress and lifecycle-reference reports are successful")
    body = (ROOT / "PLAN.md").read_text(encoding="utf-8")
    samples = re.findall(r"```json\n(.*?)\n```", body, flags=re.S)
    for sample in samples:
        obj = json.loads(sample)
        input_name = "pulse_report_progress" if "implementation" in obj or "validation" in obj else "pulse_next"
        Draft202012Validator(read(f"contracts/inputs/{input_name}.schema.json")).validate(obj)
    assert "cursor_stale" not in body
    checks.append(f"{len(samples)} JSON call examples in the plan validate against the actual tool schemas")
    measures = read("evaluation/context-measurements.json")
    compact = json.dumps(tools, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert len(compact) == measures["full_catalog"]["utf8_bytes"]
    assert hashlib.sha256(compact).hexdigest() == measures["full_catalog"]["sha256"]
    assert measures["resources_total"]["utf8_bytes"] == sum(item["utf8_bytes"] for item in manifest["resources"])
    checks.append("Context-size measurements correspond to the final catalogue and resource bodies")
    result = {"status": "passed", "version": "2.0-plan", "plan_revision": "R3", "scope": "Static package consistency and focused reference behavior; no production backend or local-model execution.",
              "checks": checks, "tools": len(tools), "resources": len(manifest["resources"]), "all_schema_documents": len(schemas),
              "contract_schema_documents": contract_check["schemas_checked"], "input_cases": contract_check["input_cases"], "output_cases": contract_check["output_cases"],
              "domain_examples": contract_check["domain_examples"], "domain_variants": contract_check.get("domain_variant_cases", 0),
              "guide_examples": guide_count, "reference_tests": reference_check["tests_run"] + lifecycle_check["tests_run"],
              "progress_reference_tests": reference_check["tests_run"], "lifecycle_reference_tests": lifecycle_check["tests_run"],
              "startup_config_fixtures": len(startup["configuration_fixtures"]),
              "startup_runtime_cases_defined_not_run": len(startup["runtime_acceptance_cases"]),
              "implementation_tasks": len(tasks),
              "python_projects_planned": project_layout["project_count"], "distributions_planned": project_layout["distribution_count"],
              "internal_core_path": "src/core", "monorepo_acceptance_cases_defined_not_run": 5,
              "reference_execution_note": "R3 changes the repository implementation layout. Existing semantic-reference test reports are retained from the unchanged R2 reference files; the R3 package consistency checks run separately.",
              "product_acceptance_cases_defined_not_run": len(acceptances), "phases": len(phases),
              "not_verified": ["A running HTTP/MCP server", "SQLite transactions and persistent idempotency", "Complete lifecycle/dependency implementation", "Installed UI and offline packaging", "Actual harness behavior", "Local-model correctness, tokens or latency"]}
    (ROOT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
