"""Build the eight versioned operating-resource metadata records.

This package describes a proposed server; it does not install MCP resources.
Run from any working directory. Optional token counts are a comparison proxy,
never measured context consumption of a local model or client.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = "2.0-plan"
TOPICS = {
    "bootstrap": {
        "title": "Orientation and bounded context",
        "trigger": "Session initialization or protocol version change.",
        "primary_tools": ["pulse_list", "pulse_read", "pulse_next"],
    },
    "discovery": {
        "title": "Discovery and investigation",
        "trigger": "Recording Ideation, Refinement or an actual open question.",
        "primary_tools": ["pulse_discovery_save", "pulse_message_post"],
    },
    "specification": {
        "title": "Structured specification and decomposition",
        "trigger": "Defining requirements, criteria, scenarios, Cards or their links.",
        "primary_tools": ["pulse_spec_save", "pulse_requirement_save", "pulse_criterion_save", "pulse_scenario_save", "pulse_card_save", "pulse_decision_save", "pulse_relation_save"],
    },
    "execution": {
        "title": "Card execution and lifecycle",
        "trigger": "Starting, continuing or completing implementation work.",
        "primary_tools": ["pulse_transition"],
    },
    "progress": {
        "title": "Reported implementation and validation",
        "trigger": "Reporting item results or interpreting percentages, invalidation or shared scenarios.",
        "primary_tools": ["pulse_report_progress"],
    },
    "project-resources": {
        "title": "Project rules and reusable content",
        "trigger": "Editing project configuration, Knowledge, HTML mockups or Mermaid references.",
        "primary_tools": ["pulse_project_save", "pulse_resource_save", "pulse_retire"],
    },
    "knowledge": {
        "title": "Knowledge layers and semantic proposals",
        "trigger": "Retrieving existing knowledge or proposing semantic relationships.",
        "primary_tools": ["pulse_knowledge_search", "pulse_knowledge_propose"],
    },
    "recovery": {
        "title": "Conflict recovery and resumption",
        "trigger": "Revision conflict, uncertain write response, interruption or inactive work.",
        "primary_tools": [],
    },
}


def uri(topic: str) -> str:
    return f"pulse-lite://protocol/{topic}@{VERSION}"


def main() -> None:
    try:
        import tiktoken
        encoder = tiktoken.get_encoding("cl100k_base")
    except (ImportError, OSError, ValueError):
        encoder = None
    records = []
    for topic, config in TOPICS.items():
        path = ROOT / f"{topic}.md"
        content = path.read_bytes()
        body = content.decode("utf-8")
        record = {
            "topic": topic,
            "uri": uri(topic),
            "version": VERSION,
            "title": config["title"],
            "path": path.name,
            "mime_type": "text/markdown",
            "sha256": hashlib.sha256(content).hexdigest(),
            "utf8_bytes": len(content),
            "whitespace_words": len(body.split()),
            "reference_tokens_cl100k_base": len(encoder.encode(body)) if encoder else None,
            "required_resources": [] if topic == "bootstrap" else [uri("bootstrap")],
            "load_when": config["trigger"],
            "primary_tools": config["primary_tools"],
            "tool_names_mentioned": sorted(set(re.findall(r"\bpulse_[a-z_]+\b", body))),
        }
        records.append(record)
    by_topic = {record["topic"]: record for record in records}
    manifest = {
        "$schema": "./manifest.schema.json",
        "manifest_version": VERSION,
        "contract_status": "implementation_plan_not_installed",
        "resource_count": len(records),
        "global_tool_count": sum(len(record["primary_tools"]) for record in records),
        "tools_catalog_path": "../contracts/tools.json",
        "resource_path_base": "manifest_directory",
        "hash_algorithm": "sha256_exact_utf8_bytes",
        "loading": {
            "initial": [uri("bootstrap")],
            "activity_rule": "Load only the activity needed now; progress, knowledge and recovery are on demand. Cached bootstrap need not be loaded again.",
            "automatic_transitive_load": False,
            "native_resource_read": "resources/read exact URI returns the versioned UTF-8 body.",
            "tool_fallback": "pulse_read with the exact protocol URI returns the identical body and metadata.",
            "links_are_content": False,
            "all_bodies_in_tools_list": False,
            "protocol_cache_key": ["uri", "version", "sha256"],
            "mutable_entity_cache": "Entity revisions are separate from protocol hashes; re-read changed work.",
        },
        "size_budget": {
            "per_resource_max_utf8_bytes": 5000,
            "all_resource_bodies_max_utf8_bytes": 28000,
            "bootstrap_plus_one_max_utf8_bytes": 8000,
            "rationale": "Small activity guidance and bounded calls reduce context load for local models; actual target-tokenizer and client behavior still require measurement.",
            "measurement_scope": "Exact UTF-8 bytes and whitespace words. Optional cl100k_base counts are reference-token counts, not target-model tokens, hidden client metadata, latency or a successful local-model benchmark.",
        },
        "resources": records,
        "tool_to_primary_resource": {tool: record["uri"] for record in records for tool in record["primary_tools"]},
        "totals": {
            "utf8_bytes": sum(record["utf8_bytes"] for record in records),
            "whitespace_words": sum(record["whitespace_words"] for record in records),
            "reference_tokens_cl100k_base": sum(record["reference_tokens_cl100k_base"] for record in records) if encoder else None,
            "bootstrap_plus_activity_utf8_bytes": {topic: by_topic["bootstrap"]["utf8_bytes"] + record["utf8_bytes"] for topic, record in by_topic.items() if topic != "bootstrap"},
            "bootstrap_plus_activity_reference_tokens_cl100k_base": {topic: by_topic["bootstrap"]["reference_tokens_cl100k_base"] + record["reference_tokens_cl100k_base"] for topic, record in by_topic.items() if topic != "bootstrap"} if encoder else None,
        },
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"resources": len(records), "tools": manifest["global_tool_count"], "totals": manifest["totals"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
