"""Validate the proposed startup configuration and source-reference metadata.

No application, initialization, migration or client configuration is executed.
Runtime acceptance scenarios in startup.json remain implementation obligations.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def main():
    startup = json.loads((ROOT / "design" / "startup.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "design" / "cli-config.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    fixture_results = []
    for fixture in startup["configuration_fixtures"]:
        valid = not list(validator.iter_errors(fixture["value"]))
        assert valid == fixture["valid"], fixture["id"]
        fixture_results.append({"id": fixture["id"], "expected_valid": fixture["valid"], "passed": True})
    validator.validate(startup["configuration"]["default"])
    assert startup["version"] == "2.0-plan"
    assert startup["mcp_resource"] is False
    assert startup["commands"]["serve"]["automatic_initialization"] is True
    assert startup["commands"]["serve"]["requires_prior_init"] is False
    assert startup["commands"]["init"]["optional"] is True
    assert startup["configuration"]["client_configuration_written"] is False
    assert startup["configuration"]["agent_profiles_seeded"] is False
    assert startup["home_selection"]["aliases"] == ["--home", "--data-dir"]
    assert len(startup["runtime_acceptance_cases"]) == 18
    assert all(case["requires_runtime_test"] for case in startup["runtime_acceptance_cases"])

    audit = startup["upstream_audit"]
    assert audit["method"] == "read_only_source_inspection"
    assert audit["cli_executed"] is False
    commit = audit["commit"]
    assert re.fullmatch(r"[a-f0-9]{40}", commit)
    document = (ROOT / "design" / "startup.md").read_text(encoding="utf-8")
    assert all(value == commit for value in re.findall(r"/blob/([^/]+)/", document))
    clone = ROOT.parent / "okto-pulse"
    source_checks = []
    for source in audit["sources"]:
        assert f"/blob/{commit}/{source['path']}#L{source['line_start']}-L{source['line_end']}" in source["url"]
        path = clone / source["path"]
        if path.is_file():
            assert 0 < source["line_start"] <= source["line_end"] <= len(path.read_text(encoding="utf-8").splitlines())
            source_checks.append({"path": source["path"], "status": "local_path_and_lines_checked"})
        else:
            source_checks.append({"path": source["path"], "status": "url_checked_local_clone_unavailable"})
    output = {
        "status": "passed", "version": "2.0-plan", "configuration_schema": "checked",
        "configuration_fixtures": fixture_results, "source_references": source_checks,
        "runtime_acceptance_cases_defined": len(startup["runtime_acceptance_cases"]),
        "runtime_acceptance_cases_executed": 0,
        "limits": ["Static configuration and document consistency only.", "No CLI process, SQLite migration, process lock, permission failure or crash recovery was exercised.", "No user home or client MCP/harness configuration was modified."],
    }
    (ROOT / "design" / "startup-validation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
