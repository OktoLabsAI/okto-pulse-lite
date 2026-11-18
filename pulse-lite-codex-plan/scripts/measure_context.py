"""Measure this plan's exact catalogue and resources; never a model benchmark."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
from pathlib import Path

import tiktoken

ROOT = Path(__file__).resolve().parents[1]


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def main():
    encoder = tiktoken.get_encoding("cl100k_base")
    tools = json.loads((ROOT / "contracts/tools.json").read_text(encoding="utf-8"))["tools"]
    serialized = compact(tools)
    execution_names = {"pulse_list", "pulse_read", "pulse_next", "pulse_message_post", "pulse_report_progress", "pulse_transition"}
    execution = [tool for tool in tools if tool["name"] in execution_names]
    assert len(execution) == 6
    resources = {}
    for path in sorted((ROOT / "resources").glob("*.md")):
        body = path.read_text(encoding="utf-8")
        resources[path.stem] = {"utf8_bytes": len(body.encode("utf-8")), "reference_tokens_cl100k_base": len(encoder.encode(body)), "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}
    outputs = {}
    for path in sorted((ROOT / "contracts/outputs").glob("*.schema.json")):
        body = compact(json.loads(path.read_text(encoding="utf-8")))
        outputs[path.stem] = {"utf8_bytes": len(body.encode("utf-8")), "reference_tokens_cl100k_base": len(encoder.encode(body))}
    result = {
        "version": "2.0-plan", "measurement_kind": "Static serialized-schema and document reference-token count",
        "tokenizer": "cl100k_base", "tiktoken_version": importlib.metadata.version("tiktoken"),
        "serialization": "UTF-8 JSON compact separators, ensure_ascii=False, sort_keys=True; catalogue is an array of name/description/inputSchema records.",
        "full_catalog": {"tool_count": len(tools), "utf8_bytes": len(serialized.encode("utf-8")), "reference_tokens_cl100k_base": len(encoder.encode(serialized)), "sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest()},
        "optional_execution_subset": {"tool_count": len(execution), "names": sorted(execution_names), "utf8_bytes": len(compact(execution).encode("utf-8")), "reference_tokens_cl100k_base": len(encoder.encode(compact(execution))), "status": "Measurement of a six-tool host-filtered subset only; no dynamic routing/tool-filter feature is implemented by this plan. Full product still exposes19 tools."},
        "per_tool": [{"name": tool["name"], "utf8_bytes": len(compact(tool).encode("utf-8")), "reference_tokens_cl100k_base": len(encoder.encode(compact(tool)))} for tool in tools],
        "resources": resources,
        "resources_total": {"count": len(resources), "utf8_bytes": sum(x["utf8_bytes"] for x in resources.values()), "reference_tokens_cl100k_base": sum(x["reference_tokens_cl100k_base"] for x in resources.values())},
        "bootstrap_plus_activity": {name: {"utf8_bytes": resources["bootstrap"]["utf8_bytes"] + value["utf8_bytes"], "reference_tokens_cl100k_base": resources["bootstrap"]["reference_tokens_cl100k_base"] + value["reference_tokens_cl100k_base"]} for name, value in resources.items() if name != "bootstrap"},
        "output_schemas_separate_from_default_catalog": outputs,
        "excluded_costs": ["MCP/host wrappers and injected instructions", "outputSchema if a host adds it", "project context and retrieved sources", "tool-result tokens", "retries and repeated calls", "actual target-model tokenizer", "latency/quality/local-model execution"],
        "interpretation": "These are reproducible size proxies. They do not establish an inference speedup, task success rate or actual session context load."
    }
    target = ROOT / "evaluation/context-measurements.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("full_catalog", "optional_execution_subset", "resources_total")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
