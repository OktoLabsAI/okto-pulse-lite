"""Validate the generated plan contracts without rewriting their fixtures.

This checks JSON Schema/fixtures and cross-file agreement, not a running backend.
"""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "contracts"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validator(path):
    schema = read(path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def main():
    catalog = read(BASE / "tools.json")["tools"]
    registry = read(BASE / "registry.json")
    report = read(BASE / "validation.json")
    assert len(catalog) == 19
    names = {tool["name"] for tool in catalog}
    assert len(names) == 19 and names == set(registry["tools"])
    assert "pulse_report_progress" in names
    assert not {"pulse_evidence_submit", "pulse_review_submit"}.intersection(names)
    assert all("outputSchema" not in tool for tool in catalog)
    schemas = list(BASE.glob("inputs/*.schema.json")) + list(BASE.glob("outputs/*.schema.json")) + list(BASE.glob("domain/*.schema.json")) + [BASE / "domain.schema.json"]
    for path in schemas:
        validator(path)
    for tool in catalog:
        schema = read(BASE / registry["tools"][tool["name"]]["input"])
        assert {key: value for key, value in schema.items() if key not in ("$schema", "$id")} == tool["inputSchema"], tool["name"]
    input_checks = 0
    for case in report["cases"]:
        path = BASE / registry["tools"][case["tool"]]["input"]
        actual = validator(path).is_valid(case["payload"])
        assert actual == case["expected_valid"], (case["tool"], case["case"])
        input_checks += 1
    output_checks = 0
    for case in report["output_case_results"]:
        actual = validator(BASE / "outputs" / f"{case['schema']}.schema.json").is_valid(case["payload"])
        assert actual == case["expected_valid"], (case["schema"], case["case"])
        output_checks += 1
    domain_examples = read(BASE / "examples" / "domain.json")
    for name, example in domain_examples.items():
        validator(BASE / "domain" / f"{name}.schema.json").validate(example)
        validator(BASE / "domain.schema.json").validate(example)
    domain_variants = read(BASE / "examples" / "domain-variants.json")
    for case in domain_variants:
        actual = validator(BASE / "domain" / f"{case['schema']}.schema.json").is_valid(case["payload"])
        assert actual == case["expected_valid"], (case["schema"], case["case"])
    messages = {case["case"]: case["payload"] for case in domain_variants if case["schema"] == "Message" and case["expected_valid"]}
    question = messages["question_answered_by_same_author"]
    answer = messages["answer_from_question_author"]
    assert question["kind"] == "question" and answer["kind"] == "answer"
    assert answer["reply_to"] == question["id"]
    assert all(answer[key] == question[key] for key in ("created_by", "subject_ref", "project_id"))
    by_name = {tool["name"]: tool for tool in catalog}
    assert {"evaluate", "revise"}.issubset(by_name["pulse_transition"]["inputSchema"]["properties"]["action"]["enum"])
    assert "corrects" in by_name["pulse_relation_save"]["inputSchema"]["properties"]["relation"]["enum"]
    for name in ("Discovery", "Spec"):
        assert "evaluate" in read(BASE / "domain" / f"{name}.schema.json")["properties"]["state"]["enum"]
    assert "evaluate" not in read(BASE / "domain" / "Card.schema.json")["properties"]["state"]["enum"]
    guide_schema = validator(ROOT / "design" / "guide.output.schema.json")
    output_examples = read(BASE / "examples" / "outputs.json")
    guide_checks = 0
    for name in ("GuideResult", "ProgressResult"):
        for example in output_examples[name]:
            if example["status"] == "ok":
                guide_schema.validate(example["data"] if name == "GuideResult" else example["data"]["guide"])
                guide_checks += 1
    correction_examples = [value["data"] for value in output_examples["GuideResult"] if value["status"] == "ok" and any(issue.get("correction_ref") for issue in value["data"]["pending"])]
    assert correction_examples, "Corrective routing must be represented in the generated examples."
    original = next(value for value in correction_examples if value["target"]["target_id"] == "card-1")
    assert any(action["tool"] == "pulse_next" and action["subject_id"] == "card-bug-1" for action in original["next_actions"])
    bug = next(value["data"] for value in output_examples["GuideResult"] if value["status"] == "ok" and value["data"]["target"]["target_id"] == "card-bug-1")
    assert bug["implementation"]["total"] == 1
    read_views = {example["data"]["view"] for example in output_examples["ReadResult"] if example["status"] == "ok"}
    assert read_views == {"protocol", "summary", "content", "resource_content", "content_chunk", "context", "history", "history_event", "progress", "relations"}
    budgets = {"MutationResult": 8192, "ProgressResult": 16384, "ListResult": 8192, "ReadResult": 16384, "GuideResult": 8192, "KnowledgeResult": 8192}
    sample_max_bytes = {}
    for name, examples in output_examples.items():
        sample_max_bytes[name] = max(len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) for value in examples)
        assert sample_max_bytes[name] <= budgets[name]
    result = {"status": "passed", "scope": "Offline schema, synthetic fixture and cross-contract checks; no server/SQLite/MCP transport or local-model run.",
              "tools": len(catalog), "schemas_checked": len(schemas), "input_cases": input_checks, "output_cases": output_checks,
              "domain_examples": len(domain_examples), "domain_variant_cases": len(domain_variants), "same_author_question_answer_fixture": "passed",
              "guide_interop_examples": guide_checks, "corrective_routing_examples": "passed", "read_discriminators": len(read_views),
              "sample_max_utf8_response_bytes": sample_max_bytes}
    (BASE / "validation-independent.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
