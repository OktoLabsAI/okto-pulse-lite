"""Generate the Pulse Lite construction-plan contracts; this is not a server.

Python 3.11+, jsonschema. Inputs are intentionally small. Complete output and
domain contracts live in a separate validation registry, not copied into the
default tools/list input catalog. Backend invariants are documented separately.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "contracts"
VERSION = "2.0-plan"
DIALECT = "https://json-schema.org/draft/2020-12/schema"


def text(maximum=4000, minimum=1, description=None):
    result = {"type": "string", "minLength": minimum, "maxLength": maximum}
    if description:
        result["description"] = description
    return result


def enum(*values):
    return {"type": "string", "enum": list(values)}


def const(value):
    return {"type": "string", "const": value}


def nullable(schema):
    result = deepcopy(schema)
    if "enum" in result:
        result["enum"] = [*result["enum"], None]
    kind = result.get("type")
    if isinstance(kind, str):
        result["type"] = [kind, "null"]
        return result
    return {"anyOf": [result, {"type": "null"}]}


def array(item, maximum=20, minimum=0, unique=False):
    result = {"type": "array", "items": deepcopy(item), "minItems": minimum, "maxItems": maximum}
    if unique:
        result["uniqueItems"] = True
    return result


def obj(properties, optional=()):
    return {"type": "object", "properties": deepcopy(properties),
            "required": [key for key in properties if key not in optional],
            "additionalProperties": False}


def ref(name):
    return {"$ref": "#/$defs/" + name}


ID = text(128)
REF = text(1024, description="Copy a Pulse-issued reference. It does not execute content or grant filesystem/network access.")
REV = {"type": "integer", "minimum": 1}
STAMP = {"type": "string", "format": "date-time"}
TITLE = text(240)
REQUEST = text(128, 8, "Optional replay key. Reuse only with the same request after an uncertain response.")
LIMIT = {"type": "integer", "minimum": 1, "maximum": 20, "default": 10}
CURSOR = text(4096)
TYPES = ["project", "discovery", "spec", "requirement", "criterion", "scenario", "card", "resource", "relation", "message", "decision", "knowledge_proposal", "progress_report"]
RULES = array(obj({"statement": text(1500), "level": enum("required", "advisory")}), 8)
IMPL_STATUS = enum("not_started", "in_progress", "done")
RESULT_STATUS = enum("not_run", "passed", "failed", "blocked")

D: dict[str, dict] = {}
SAMPLES: dict[str, Any] = {}
TOOLS: dict[str, dict] = {}
INPUT_EXAMPLES: dict[str, list[dict]] = {}
CUSTOM_INVALIDS: list[tuple[str, str, dict]] = []


def entity(kind, props, state_values=("active", "retired")):
    return obj({
        "entity_type": const(kind), "id": ID, "project_id": ID, "ref": REF,
        "revision": REV, "state": enum(*state_values),
        "archived": {"type": "boolean"} if kind in ("project", "discovery", "spec", "card") else {"type": "boolean", "const": False},
        "created_at": STAMP, "updated_at": STAMP, "created_by": ID,
        **props,
    })


def meta(kind, identifier=None, state="active"):
    identifier = identifier or kind + "-1"
    collection = {"discovery": "discoveries", "criterion": "criteria", "knowledge_proposal": "proposals", "progress_report": "progress"}.get(kind, kind + "s")
    path = "pulse-lite://projects/project-1" if kind == "project" else f"pulse-lite://projects/project-1/{collection}/{identifier}"
    return {"entity_type": kind, "id": identifier, "project_id": "project-1", "ref": path,
            "revision": 1, "state": state, "archived": False, "created_at": "2026-11-18T12:00:00Z",
            "updated_at": "2026-11-18T12:00:00Z", "created_by": "agent-local"}


def save(props, project=True, optional=()):
    fields = {"project_id": ID} if project else {}
    fields.update({"id": ID, "expected_revision": REV, "request_id": REQUEST, **props})
    schema = obj(fields, optional=("id", "expected_revision", "request_id", *optional))
    schema.update({"if": {"required": ["id"]},
                   "then": {"required": ["expected_revision"]},
                   "else": {"not": {"required": ["expected_revision"]}}})
    return schema


def register(name, description, schema, examples, output="MutationResult"):
    TOOLS[name] = {"name": name, "description": description, "inputSchema": schema}
    INPUT_EXAMPLES[name] = examples
    OUTPUT_NAMES[name] = output


OUTPUT_NAMES: dict[str, str] = {}


def definitions_and_inputs():
    D["EntitySummary"] = obj({"entity_type": enum(*TYPES), "id": ID, "project_id": ID, "ref": REF,
                              "title": text(240, 0), "revision": REV,
                              "state": enum("active", "draft", "evaluate", "not_started", "in_progress", "blocked", "done", "cancelled", "retired", "open", "applied", "dismissed", "recorded"),
                              "archived": {"type": "boolean"}})
    D["Project"] = entity("project", {"name": TITLE, "purpose": text(),
        "repository_paths": array(text(1024), 8, unique=True), "rules": RULES}, ("active",))
    SAMPLES["Project"] = {**meta("project", "project-1"), "name": "Example local project", "purpose": "Recover access",
                           "repository_paths": [], "rules": [{"statement": "Do not log reset tokens.", "level": "required"}]}
    register("pulse_project_save", "Write one small project record. Rules take effect directly; no approval workflow. Omit id/revision to create; update needs both. Optional fields omitted on update are preserved. Paths are informative, not filesystem grants.",
             save({"name": TITLE, "purpose": text(), "repository_paths": array(text(1024), 8, unique=True), "rules": RULES}, project=False, optional=("repository_paths", "rules")),
             [{"name": "Example local project", "purpose": "Recover access", "repository_paths": [], "rules": []}])

    D["Discovery"] = entity("discovery", {"kind": enum("ideation", "refinement"), "title": TITLE,
        "problem": text(), "approach": nullable(text()), "scope": nullable(text()), "source_id": nullable(ID)},
        ("draft", "evaluate", "done", "cancelled"))
    SAMPLES["Discovery"] = {**meta("discovery", state="draft"), "kind": "ideation", "title": "Credential recovery",
        "problem": "A user can lose access.", "approach": None, "scope": "Reset credentials", "source_id": None}
    discovery = save({"kind": enum("ideation", "refinement"), "title": TITLE, "problem": text(), "approach": nullable(text()),
                      "scope": nullable(text()), "source_id": nullable(ID)}, optional=("approach", "scope", "source_id"))
    discovery["allOf"] = [{"if": {"properties": {"kind": {"const": "refinement"}}, "required": ["kind"]},
                           "then": {"required": ["source_id"], "properties": {"source_id": {"type": "string"}}},
                           "else": {"properties": {"source_id": {"type": "null"}}}}]
    D["Discovery"]["allOf"] = deepcopy(discovery["allOf"])
    register("pulse_discovery_save", "Write an Ideation or optional Refinement. Refinement names its Ideation; Ideation has source_id=null. Create omits id/revision; update requires both. Brownfield observations can be concise source-linked notes/resources.", discovery,
             [{"project_id": "project-1", "kind": "ideation", "title": "Credential recovery", "problem": "Lost credentials",
               "approach": None, "scope": "Reset credentials", "source_id": None},
              {"project_id": "project-1", "kind": "refinement", "title": "Inspect existing reset flow", "problem": "Unknown current expiry",
               "approach": "Read auth/reset.py and relevant tests; record findings", "scope": "Reset credentials", "source_id": "discovery-1"}])

    spec_fields = {"title": TITLE, "purpose": text(), "scope": text(), "out_of_scope": array(text(500), 8),
                   "delivery_context": enum("brownfield", "greenfield", "hybrid"), "source_id": nullable(ID)}
    D["Spec"] = entity("spec", spec_fields, ("draft", "evaluate", "in_progress", "done", "cancelled"))
    spec_example = {"title": "Reset credentials", "purpose": "Recover access", "scope": "Email reset flow",
                    "out_of_scope": ["Account registration"], "delivery_context": "brownfield", "source_id": None}
    SAMPLES["Spec"] = {**meta("spec", state="draft"), **spec_example}
    register("pulse_spec_save", "Write the Spec header and scope only. Other records stay independently identified. Omit source_id for direct authoring. Create omits id/revision; update requires both. Optional fields omitted on update are preserved.", save(spec_fields, optional=("out_of_scope", "source_id")),
             [{"project_id": "project-1", **spec_example}])

    requirement_fields = {"spec_id": ID, "kind": enum("functional", "technical", "business_rule", "integration", "observability"), "statement": text()}
    D["Requirement"] = entity("requirement", requirement_fields)
    requirement_example = {"spec_id": "spec-1", "kind": "functional", "statement": "Reject reset links after expiry."}
    SAMPLES["Requirement"] = {**meta("requirement"), **requirement_example}
    register("pulse_requirement_save", "Write one typed, testable requirement. Specialized API/observability subcontracts are outside Lite. Create omits id/revision; update requires both. Semantic edits invalidate related recorded progress as specified by the model.", save(requirement_fields), [{"project_id": "project-1", **requirement_example}])

    criterion_fields = {"requirement_id": ID, "statement": text()}
    D["Criterion"] = entity("criterion", {**criterion_fields, "spec_id": ID, "card_id": nullable(ID),
        "implementation_status": IMPL_STATUS, "last_report_ref": nullable(REF)})
    SAMPLES["Criterion"] = {**meta("criterion"), "requirement_id": "requirement-1", "statement": "An expired link returns an expired-link response.",
                             "spec_id": "spec-1", "card_id": "card-1", "implementation_status": "not_started", "last_report_ref": None}
    register("pulse_criterion_save", "Write one acceptance criterion. At most one Card owns implementation via implements; unassigned criteria remain visible in Spec pending work. Cancelling the owner does not release ownership. Status uses report_progress. Create omits id/revision; update requires both.", save(criterion_fields),
             [{"project_id": "project-1", "requirement_id": "requirement-1", "statement": "An expired link returns an expired-link response."}])

    scenario_fields = {"spec_id": ID, "title": TITLE, "criterion_ids": array(ID, 8, 1, unique=True),
                       "given": text(), "when": text(), "then": text(), "method": enum("automated", "inspection")}
    D["Scenario"] = entity("scenario", {**scenario_fields, "validation_status": enum("not_run", "passed", "failed", "blocked", "stale"),
        "last_report_ref": nullable(REF), "last_reported_status": nullable(RESULT_STATUS)})
    scenario_example = {"spec_id": "spec-1", "title": "Expired link", "criterion_ids": ["criterion-1"],
                        "given": "A link beyond expiry", "when": "It is submitted", "then": "The request is rejected", "method": "automated"}
    SAMPLES["Scenario"] = {**meta("scenario"), **scenario_example, "validation_status": "not_run", "last_report_ref": None, "last_reported_status": None}
    register("pulse_scenario_save", "Write a Spec-owned scenario linked to criteria. No Test Card or separate scenario owner. Its result is reported through an eligible Card; relevant edits make older results stale. Create omits id/revision; update requires both.", save(scenario_fields), [{"project_id": "project-1", **scenario_example}])

    defect = obj({"expected": text(2000), "observed": text(2000), "reproduce": text(2000)})
    card_fields = {"spec_id": ID, "title": TITLE, "objective": text(), "kind": enum("task", "bug"), "defect": nullable(defect)}
    D["Card"] = entity("card", {**card_fields, "blocked_reason": nullable(text(2000))},
                       ("not_started", "in_progress", "blocked", "done", "cancelled"))
    card_schema = save(card_fields, optional=("defect",))
    card_schema["allOf"] = [{"if": {"properties": {"kind": {"const": "bug"}}, "required": ["kind"]},
                             "then": {"required": ["defect"], "properties": {"defect": {"type": "object"}}},
                             "else": {"properties": {"defect": {"type": "null"}}}}]
    D["Card"]["allOf"] = deepcopy(card_schema["allOf"])
    D["Card"]["allOf"].append({"if": {"properties": {"state": {"const": "blocked"}}}, "then": {"properties": {"blocked_reason": {"type": "string"}}}})
    card_example = {"spec_id": "spec-1", "title": "Reject expired reset links", "objective": "Implement the expiry response", "kind": "task", "defect": None}
    SAMPLES["Card"] = {**meta("card", state="not_started"), **card_example, "blocked_reason": None}
    register("pulse_card_save", "Write a Task or Bug. Criteria are allocated with implements; scenarios derive from criterion links. Lifecycle is separate from recorded completion percentages. Create omits id/revision; update requires both.", card_schema,
             [{"project_id": "project-1", **card_example}, {"project_id": "project-1", **{**card_example, "kind": "bug", "defect": {"expected": "Expired link rejected", "observed": "Expired link accepted", "reproduce": "Submit a stale link"}}}])

    resource_fields = {"owner_ref": REF, "kind": enum("knowledge", "mockup", "architecture_diagram"),
                       "title": TITLE, "content": text(16000), "source_refs": array(text(1024), 8, unique=True)}
    D["Resource"] = entity("resource", {**resource_fields, "format": enum("markdown", "html", "mermaid"), "content_revision": REV})
    D["Resource"]["allOf"] = [{"if": {"properties": {"kind": {"const": kind}}}, "then": {"properties": {"format": {"const": fmt}}}} for kind, fmt in [("knowledge", "markdown"), ("mockup", "html"), ("architecture_diagram", "mermaid")]]
    resource_example = {"owner_ref": "pulse-lite://projects/project-1/specs/spec-1", "kind": "knowledge", "title": "Existing authentication behavior",
                        "content": "Observed auth/reset.py and tests/test_reset.py. Expiry is currently unchecked.", "source_refs": ["repo:auth/reset.py"]}
    SAMPLES["Resource"] = {**meta("resource"), **resource_example, "format": "markdown", "content_revision": 1}
    register("pulse_resource_save", "Write bounded Markdown knowledge, HTML mockup or Mermaid diagram. New content creates a resource revision; uses_resource pins it. Source references are informative and never fetched/executed implicitly. Create omits id/revision; update requires both.", save(resource_fields, optional=("source_refs",)),
             [{"project_id": "project-1", **resource_example}, {"project_id": "project-1", **{**resource_example, "kind": "architecture_diagram", "content": "flowchart TD\n UI --> API"}},
              {"project_id": "project-1", **{**resource_example, "kind": "mockup", "content": "<main><h1>Link expired</h1></main>"}}])

    relation_fields = {"source_ref": REF, "target_ref": REF, "relation": enum("depends_on", "implements", "corrects", "uses_resource", "constrains")}
    relation_schema = save(relation_fields)
    relation_schema["allOf"] = [{"if": {"properties": {"relation": {"const": "uses_resource"}}, "required": ["relation"]},
                                 "then": {"properties": {"target_ref": {"pattern": r"/revisions/[1-9][0-9]*$"}}}}]
    D["Relation"] = entity("relation", relation_fields)
    D["Relation"]["allOf"] = deepcopy(relation_schema["allOf"])
    relation_example = {"source_ref": "pulse-lite://projects/project-1/cards/card-1", "target_ref": "pulse-lite://projects/project-1/criteria/criterion-1", "relation": "implements"}
    SAMPLES["Relation"] = {**meta("relation"), **relation_example}
    register("pulse_relation_save", "Write a typed edge. implements assigns a criterion to one Card. corrects links a Bug to an original criterion in its Spec without changing ownership. uses_resource pins /revisions/n. Server validates endpoints/scope/cycles. Create omits id/revision; update requires both.", relation_schema,
             [{"project_id": "project-1", **relation_example}, {"project_id": "project-1", "source_ref": relation_example["source_ref"], "target_ref": "pulse-lite://projects/project-1/resources/resource-1/revisions/1", "relation": "uses_resource"},
              {"project_id": "project-1", "source_ref": "pulse-lite://projects/project-1/cards/card-bug-1", "target_ref": "pulse-lite://projects/project-1/criteria/criterion-1", "relation": "corrects"}])

    message_fields = {"subject_ref": REF, "kind": enum("note", "question", "answer"), "text": text(6000), "reply_to": nullable(ID)}
    message_schema = obj({"project_id": ID, "request_id": REQUEST, **message_fields}, optional=("request_id", "reply_to"))
    message_schema.update({"if": {"properties": {"kind": {"const": "answer"}}, "required": ["kind"]},
                           "then": {"required": ["reply_to"], "properties": {"reply_to": {"type": "string"}}}, "else": {"properties": {"reply_to": {"type": "null"}}}})
    D["Message"] = entity("message", {**message_fields, "answered": {"type": "boolean"}}, ("active",))
    D["Message"].update({key: deepcopy(message_schema[key]) for key in ("if", "then", "else")})
    message_example = {"subject_ref": "pulse-lite://projects/project-1/specs/spec-1", "kind": "question", "text": "Should old reset links stop working?", "reply_to": None}
    SAMPLES["Message"] = {**meta("message"), **message_example, "answered": False}
    register("pulse_message_post", "Append a note, question or answer. reply_to must identify an existing question in the same subject/project. The same author may ask and answer. Identity/time are automatic; no profile or reviewer gate. Messages do not set progress percentages.", message_schema,
             [{"project_id": "project-1", **message_example}, {"project_id": "project-1", **{**message_example, "kind": "answer", "text": "Yes, the requirement says so.", "reply_to": "message-1"}}])

    decision_fields = {"spec_id": ID, "title": TITLE, "choice": text(2000), "rationale": text(), "context": nullable(text(2000)),
                       "alternatives": array(text(1000), 4), "requirement_ids": array(ID, 8, unique=True)}
    D["Decision"] = entity("decision", decision_fields)
    decision_example = {"spec_id": "spec-1", "title": "Use expiring reset tokens", "choice": "Short-lived random tokens", "rationale": "Bound the exposure window",
                        "context": "Existing account store", "alternatives": ["Reusable reset link"], "requirement_ids": ["requirement-1"]}
    SAMPLES["Decision"] = {**meta("decision"), **decision_example}
    register("pulse_decision_save", "Write a design decision and its rationale. Decisions have no autonomous verification gate; testable behavior belongs in requirements/criteria/scenarios. Create omits id/revision; update requires both.", save(decision_fields, optional=("context", "alternatives", "requirement_ids")), [{"project_id": "project-1", **decision_example}])

    proposal_fields = {"kind": enum("impacts", "contradicts", "supersedes"), "source_ref": REF, "target_ref": REF,
                       "rationale": text(2000), "supporting_refs": array(REF, 8, unique=True)}
    D["KnowledgeProposal"] = entity("knowledge_proposal", {**proposal_fields, "disposition_note": nullable(text(2000))}, ("open", "applied", "dismissed"))
    proposal_example = {"kind": "impacts", "source_ref": "pulse-lite://projects/project-1/decisions/decision-1",
                        "target_ref": "pulse-lite://projects/project-1/requirements/requirement-1", "rationale": "Token choice constrains expiry behavior", "supporting_refs": []}
    SAMPLES["KnowledgeProposal"] = {**meta("knowledge_proposal", state="open"), **proposal_example, "disposition_note": None}
    register("pulse_knowledge_propose", "Record a semantic impact, contradiction or supersession proposal. Apply/dismiss through pulse_transition; no human approval requirement. A proposal alone neither edits source artifacts nor changes progress.",
             obj({"project_id": ID, "request_id": REQUEST, **proposal_fields}, optional=("request_id", "supporting_refs")), [{"project_id": "project-1", **proposal_example}])

    implementation_item = obj({"criterion_id": ID, "status": IMPL_STATUS, "note": text(1000)}, optional=("note",))
    validation_item = obj({"scenario_id": ID, "status": RESULT_STATUS, "note": text(1000), "command": text(1000)}, optional=("note", "command"))
    progress = obj({"project_id": ID, "card_id": ID, "expected_revision": REV, "request_id": REQUEST,
                    "implementation": array(implementation_item, 20), "validation": array(validation_item, 20),
                    "summary": {**text(2000), "pattern": r"\S"}, "files_changed": array(text(1024), 20, unique=True)},
                   optional=("request_id", "implementation", "validation", "summary", "files_changed"))
    progress["anyOf"] = [{"required": ["implementation"], "properties": {"implementation": {"minItems": 1}}},
                          {"required": ["validation"], "properties": {"validation": {"minItems": 1}}},
                          {"required": ["summary"]}]
    D["ImplementationUpdate"] = implementation_item
    D["ValidationUpdate"] = validation_item
    D["ProgressReport"] = entity("progress_report", {"card_id": ID, "card_revision_before": REV,
        "card_revision_after": REV, "implementation": array(ref("ImplementationUpdate"), 20),
        "validation": array(ref("ValidationUpdate"), 20), "summary": nullable(text(2000)),
        "files_changed": array(text(1024), 20, unique=True), "source": enum("agent", "user", "harness")}, ("recorded",))
    D["ProgressReport"]["anyOf"] = [
        {"properties": {"implementation": {"minItems": 1}}},
        {"properties": {"validation": {"minItems": 1}}},
        {"properties": {"summary": {"type": "string", "pattern": r"\S"}}},
    ]
    report_example = {"project_id": "project-1", "card_id": "card-1", "expected_revision": 1,
        "implementation": [{"criterion_id": "criterion-1", "status": "done"}],
        "validation": [{"scenario_id": "scenario-1", "status": "passed", "command": "pytest tests/test_reset.py"}],
        "summary": "Expiry behavior implemented and tested.", "files_changed": ["auth/reset.py", "tests/test_reset.py"]}
    SAMPLES["ProgressReport"] = {**meta("progress_report", state="recorded"), "card_id": "card-1", "card_revision_before": 1,
        "card_revision_after": 2, "implementation": report_example["implementation"], "validation": report_example["validation"],
        "summary": report_example["summary"], "files_changed": report_example["files_changed"], "source": "agent"}
    register("pulse_report_progress", "Report owned criteria or active Bug corrects links; validate related scenarios. Patches require Spec in_progress; summary-only is a note. Current Card revision required. Apply implementation then validation atomically. Server computes percentages; Passed may precede Done. No receipts/reviewer.", progress,
             [report_example, {"project_id": "project-1", "card_id": "card-1", "expected_revision": 2, "summary": "Resuming local work."},
              {"project_id": "project-1", "card_id": "card-1", "expected_revision": 2, "validation": [{"scenario_id": "scenario-1", "status": "blocked", "note": "Local test database is unavailable."}]},
              {"project_id": "project-1", "card_id": "card-bug-1", "expected_revision": 3,
               "implementation": [{"criterion_id": "criterion-bug-1", "status": "done"}, {"criterion_id": "criterion-1", "status": "done"}],
               "validation": [{"scenario_id": "scenario-1", "status": "passed"}],
               "summary": "Fixed own correction scope and original criterion linked by corrects."}], output="ProgressResult")

    transition = obj({"project_id": ID, "target_type": enum(*[x for x in TYPES if x not in ("message", "progress_report")]),
        "target_id": ID, "expected_revision": REV, "request_id": REQUEST,
        "action": enum("evaluate", "revise", "start", "block", "resume", "complete", "reopen", "cancel", "archive", "restore", "apply", "dismiss"), "reason": text(2000)}, optional=("request_id", "reason"))
    transition["allOf"] = [{"if": {"properties": {"action": {"enum": ["block", "cancel"]}}, "required": ["action"]}, "then": {"required": ["reason"]}},
        {"if": {"properties": {"action": {"enum": ["evaluate", "revise"]}}, "required": ["action"]}, "then": {"properties": {"target_type": {"enum": ["discovery", "spec"]}}}}]
    register("pulse_transition", "Change lifecycle. Discovery: draft→evaluate→done. Spec: draft→evaluate→in_progress→done. revise returns evaluate→draft; Card has no evaluate. Same actor may perform all stages; no roles or approval. block/cancel need reason. Server checks state/revision.", transition,
             [{"project_id": "project-1", "target_type": "card", "target_id": "card-1", "expected_revision": 2, "action": "start"},
              {"project_id": "project-1", "target_type": "knowledge_proposal", "target_id": "knowledge_proposal-1", "expected_revision": 1, "action": "apply"},
              {"project_id": "project-1", "target_type": "discovery", "target_id": "discovery-1", "expected_revision": 1, "action": "evaluate"},
              {"project_id": "project-1", "target_type": "spec", "target_id": "spec-1", "expected_revision": 2, "action": "revise"}])

    register("pulse_retire", "Retire one leaf or relation while preserving history. It removes that item from applicable counts without marking it implemented or passed. Backend refuses dangling active links; no cascade is implicit. Restore uses pulse_transition.",
        obj({"project_id": ID, "target_type": enum("requirement", "criterion", "scenario", "decision", "resource", "relation"),
             "target_id": ID, "expected_revision": REV, "request_id": REQUEST, "reason": text(2000)}, optional=("request_id",)),
        [{"project_id": "project-1", "target_type": "criterion", "target_id": "criterion-1", "expected_revision": 2, "reason": "Scope was explicitly reduced."}])

    register("pulse_list", "List bounded summaries in the given scope. A page is not the whole population. scope_ref=pulse-lite://workspace lists projects; use project or entity refs for children.",
        obj({"scope_ref": REF, "kind": enum("projects", "discoveries", "specs", "cards", "requirements", "criteria", "scenarios", "resources", "decisions", "messages", "relations", "proposals", "progress"), "cursor": CURSOR, "limit": LIMIT}, optional=("cursor", "limit")),
        [{"scope_ref": "pulse-lite://workspace", "kind": "projects"}, {"scope_ref": "pulse-lite://projects/project-1/specs/spec-1", "kind": "criteria", "limit": 10}], output="ListResult")

    register("pulse_read", "Read typed content, context, history, progress or relations. Protocol URIs return exact full protocol text/hash. Paged responses state completeness; read remaining pages when needed. References never execute content or fetch arbitrary network URLs.",
        obj({"ref": REF, "section": {**enum("summary", "content", "context", "history", "progress", "relations"), "default": "content"}, "cursor": CURSOR, "limit": LIMIT}, optional=("section", "cursor", "limit")),
        [{"ref": "pulse-lite://projects/project-1/cards/card-1", "section": "context"}, {"ref": "pulse-lite://protocol/progress@2.0-plan"}], output="ReadResult")

    register("pulse_next", "List what remains on a Spec or Card, with server-calculated implementation and validation percentages. No approval stage. Reports inactive/unknown explicitly and pages all pending items. A percentage is recorded progress, not proof of code correctness.",
        obj({"project_id": ID, "target_type": enum("spec", "card"), "target_id": ID, "cursor": CURSOR,
             "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5}}, optional=("cursor", "limit")),
        [{"project_id": "project-1", "target_type": "card", "target_id": "card-1"}, {"project_id": "project-1", "target_type": "spec", "target_id": "spec-1", "limit": 5}], output="GuideResult")

    register("pulse_knowledge_search", "Search project Working/Canonical facts with bounded results. Mandatory task obligations come from deterministic context, not top-k retrieval. Return projection revision/health; indexing failure is not empty success.",
        obj({"project_id": ID, "query": text(1000), "layer": enum("working", "canonical", "both"), "cursor": CURSOR, "limit": LIMIT}, optional=("cursor", "limit")),
        [{"project_id": "project-1", "query": "reset token expiry decisions", "layer": "both"}], output="KnowledgeResult")


def import_guide():
    path = ROOT / "design" / "guide.output.schema.json"
    if not path.exists():
        raise SystemExit(f"Guide contract must be generated first: {path}")
    guide = json.loads(path.read_text(encoding="utf-8"))
    local_defs = guide.pop("$defs", {})
    guide.pop("$schema", None)
    guide.pop("$id", None)

    def rewrite(value):
        if isinstance(value, dict):
            return {key: ("#/$defs/Guide_" + child[len("#/$defs/"):] if key == "$ref" and isinstance(child, str) and child.startswith("#/$defs/") else rewrite(child)) for key, child in value.items()}
        if isinstance(value, list):
            return [rewrite(child) for child in value]
        return value
    for name, value in local_defs.items():
        D["Guide_" + name] = rewrite(value)
    D["Guide"] = rewrite(guide)
    D["MetricPair"] = obj({"implementation": D["Guide"]["properties"]["implementation"],
                            "validation": D["Guide"]["properties"]["validation"]})
    D["GuideTarget"] = obj({"project_id": ID, "target_type": enum("spec", "card"), "target_id": ID})


def make_outputs():
    domains = ["Project", "Discovery", "Spec", "Requirement", "Criterion", "Scenario", "Card", "Resource", "Relation", "Message", "Decision", "KnowledgeProposal", "ProgressReport"]
    D["Entity"] = {"oneOf": [ref(name) for name in domains]}
    D["Page"] = obj({"returned": {"type": "integer", "minimum": 0, "maximum": 20},
                     "total": {"type": ["integer", "null"], "minimum": 0}, "has_more": {"type": "boolean"},
                     "next_cursor": nullable(CURSOR), "total_is_exact": {"type": "boolean"}})
    D["Page"]["allOf"] = [
        {"if": {"properties": {"has_more": {"const": True}}}, "then": {"properties": {"next_cursor": {"type": "string"}}}, "else": {"properties": {"next_cursor": {"type": "null"}}}},
        {"if": {"properties": {"total_is_exact": {"const": True}}}, "then": {"properties": {"total": {"type": "integer"}}}, "else": {"properties": {"total": {"type": "null"}}}},
    ]
    D["Error"] = obj({"code": enum("not_found", "invalid_arguments", "revision_conflict", "request_id_conflict", "scope_mismatch", "invalid_relation", "dependency_cycle", "criterion_already_assigned", "item_not_in_card_scope", "duplicate_item", "pending_work", "inactive_target", "invalid_transition", "dangling_reference", "payload_too_large", "cursor_expired", "projection_unavailable", "internal_error"),
        "message": text(1200), "retryable": {"type": "boolean"}, "field": nullable(text(200)), "current_revision": nullable(REV)})
    D["Failure"] = obj({"status": const("error"), "data": {"type": "null"}, "error": ref("Error")})
    D["MutationData"] = obj({"entity": ref("EntitySummary"), "revision": REV, "replayed": {"type": "boolean"},
                              "metrics": nullable(ref("MetricPair")), "next_target": nullable(ref("GuideTarget"))})
    D["ProgressSummary"] = obj({"id": ID, "ref": REF, "card_id": ID, "recorded_at": STAMP, "source": enum("agent", "user", "harness"),
        "implementation_updates": {"type": "integer", "minimum": 0, "maximum": 20}, "validation_updates": {"type": "integer", "minimum": 0, "maximum": 20},
        "summary_excerpt": nullable(text(400)), "summary_has_more": {"type": "boolean"}})
    D["ProgressData"] = obj({"report": ref("ProgressSummary"), "revision": REV, "replayed": {"type": "boolean"}, "guide": ref("Guide")})
    D["ListData"] = obj({"scope_ref": REF, "items": array(ref("EntitySummary")), "page": ref("Page")})
    D["HistoryEntry"] = obj({"id": ID, "subject_ref": REF, "at": STAMP, "actor_id": ID,
        "action": enum("created", "updated", "transitioned", "retired", "restored", "progress_reported", "result_invalidated", "proposal_applied", "proposal_dismissed"),
        "before_revision": nullable(REV), "after_revision": REV, "changed_fields": array(text(64), 10, unique=True),
        "note_excerpt": nullable(text(400)), "note_has_more": {"type": "boolean"}, "detail_ref": REF})
    D["HistoryEvent"] = deepcopy(D["HistoryEntry"])
    for field in ("note_excerpt", "note_has_more", "detail_ref"):
        D["HistoryEvent"]["properties"].pop(field)
        D["HistoryEvent"]["required"].remove(field)
    D["HistoryEvent"]["properties"]["note"] = nullable(text(2000))
    D["HistoryEvent"]["required"].append("note")
    D["ProtocolBody"] = obj({"view": const("protocol"), "ref": REF, "version": text(64),
                              "content_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"}, "content": text(16000)})
    D["SummaryBody"] = obj({"view": const("summary"), "entity": ref("EntitySummary"), "metrics": nullable(ref("MetricPair")),
                             "related_refs": array(REF, 12, unique=True), "full_content": const("read_content")})
    D["ContentBody"] = obj({"view": const("content"), "entity": ref("Entity")})
    D["TextChunk"] = obj({"text": text(12000, 0), "unit": const("unicode_codepoint"),
        "start": {"type": "integer", "minimum": 0}, "end": {"type": "integer", "minimum": 0},
        "total": {"type": "integer", "minimum": 0}, "has_more": {"type": "boolean"}, "next_cursor": nullable(CURSOR)})
    D["TextChunk"]["if"] = {"properties": {"has_more": {"const": True}}}
    D["TextChunk"]["then"] = {"properties": {"next_cursor": {"type": "string"}}}
    D["TextChunk"]["else"] = {"properties": {"next_cursor": {"type": "null"}}}
    resource_metadata = deepcopy(D["Resource"])
    resource_metadata["properties"].pop("content")
    resource_metadata["required"].remove("content")
    D["ResourceMetadata"] = resource_metadata
    D["ResourceContentBody"] = obj({"view": const("resource_content"), "resource": ref("ResourceMetadata"), "chunk": ref("TextChunk")})
    D["ContentChunkBody"] = obj({"view": const("content_chunk"), "ref": REF, "document_kind": enum("entity", "history_event"),
        "revision": REV, "format": const("json"),
        "document_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"}, "chunk": ref("TextChunk")})
    D["ContextBody"] = obj({"view": const("context"), "target": ref("EntitySummary"),
        "project": ref("EntitySummary"), "spec": nullable(ref("EntitySummary")), "context_revision": REV,
        "items": array(ref("EntitySummary")), "page": ref("Page"), "protocol_refs": array(REF, 4, unique=True),
        "detail_policy": const("read_all_obligations_before_execution")})
    D["HistoryBody"] = obj({"view": const("history"), "subject_ref": REF, "entries": array(ref("HistoryEntry")), "page": ref("Page")})
    D["HistoryEventBody"] = obj({"view": const("history_event"), "event": ref("HistoryEvent")})
    D["ProgressBody"] = obj({"view": const("progress"), "subject_ref": REF, "reports": array(ref("ProgressSummary"), 10), "page": ref("Page")})
    D["RelationsBody"] = obj({"view": const("relations"), "subject_ref": REF, "relations": array(ref("Relation")), "page": ref("Page")})
    D["ReadData"] = {"oneOf": [ref(name) for name in ("ProtocolBody", "SummaryBody", "ContentBody", "ResourceContentBody", "ContentChunkBody", "ContextBody", "HistoryBody", "HistoryEventBody", "ProgressBody", "RelationsBody")]}
    D["KnowledgeHit"] = obj({"source": ref("EntitySummary"), "layer": enum("working", "canonical"), "excerpt": text(1600),
        "score": {"type": "number", "minimum": 0}, "related_refs": array(REF, 8, unique=True)})
    D["ProjectionState"] = obj({"status": enum("current", "updating", "unavailable"), "revision": nullable(REV), "source_revision": REV})
    D["KnowledgeData"] = obj({"project_id": ID, "query": text(1000), "layer": enum("working", "canonical", "both"),
        "projection": ref("ProjectionState"), "hits": array(ref("KnowledgeHit")), "page": ref("Page")})
    for name, data in [("MutationResult", "MutationData"), ("ProgressResult", "ProgressData"), ("ListResult", "ListData"), ("ReadResult", "ReadData"), ("GuideResult", "Guide"), ("KnowledgeResult", "KnowledgeData")]:
        D[name] = {"oneOf": [obj({"status": const("ok"), "data": ref(data)}), ref("Failure")]}


def refs(value):
    if isinstance(value, dict):
        if "$ref" in value:
            yield value["$ref"]
        for child in value.values():
            yield from refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from refs(child)


def portable(schema, name):
    pending = list(refs(schema))
    used = set()
    while pending:
        pointer = pending.pop()
        if not pointer.startswith("#/$defs/"):
            raise ValueError("Only local references allowed: " + pointer)
        key = pointer.removeprefix("#/$defs/")
        if key in used:
            continue
        if key not in D:
            raise KeyError(key)
        used.add(key)
        pending.extend(refs(D[key]))
    result = {"$schema": DIALECT, "$id": f"urn:pulse-lite:{VERSION}:{name}", **deepcopy(schema)}
    if used:
        result["$defs"] = {key: deepcopy(D[key]) for key in sorted(used)}
    return result


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def domain_variants():
    """Small R2 shape cases; existence/scope/lifecycle rules are service checks."""
    cases = []
    def add(schema, case, payload, valid=True):
        cases.append({"schema": schema, "case": case, "payload": payload, "expected_valid": valid})
    for name in ("Discovery", "Spec"):
        add(name, "evaluate_state", {**SAMPLES[name], "state": "evaluate"})
    add("Card", "card_has_no_evaluate_state", {**SAMPLES["Card"], "state": "evaluate"}, False)
    add("Card", "blocked_card_has_reason", {**SAMPLES["Card"], "state": "blocked", "blocked_reason": "Local dependency unavailable."})
    add("Card", "blocked_card_cannot_lack_reason", {**SAMPLES["Card"], "state": "blocked"}, False)
    add("Card", "bug_card_with_own_correction_scope", {**SAMPLES["Card"], "id": "card-bug-1",
        "ref": "pulse-lite://projects/project-1/cards/card-bug-1", "kind": "bug",
        "defect": {"expected": "Expired links remain rejected", "observed": "A regression accepts expired links", "reproduce": "Submit the previously failing regression case"}})
    add("Criterion", "bug_owns_its_correction_criterion", {**SAMPLES["Criterion"], "id": "criterion-bug-1",
        "ref": "pulse-lite://projects/project-1/criteria/criterion-bug-1", "card_id": "card-bug-1",
        "statement": "The regression is fixed and expired links are rejected again."})
    add("Relation", "corrects_edge", {**SAMPLES["Relation"], "id": "relation-corrects-1",
        "ref": "pulse-lite://projects/project-1/relations/relation-corrects-1", "relation": "corrects",
        "source_ref": "pulse-lite://projects/project-1/cards/card-bug-1"})
    add("Relation", "unknown_correction_alias", {**SAMPLES["Relation"], "relation": "fixes"}, False)
    question = {**SAMPLES["Message"], "answered": True}
    answer = {**meta("message", "message-answer-1"), "subject_ref": question["subject_ref"], "kind": "answer",
        "text": "Yes. I checked the stated requirement and existing behavior.", "reply_to": question["id"], "answered": False}
    add("Message", "question_answered_by_same_author", question)
    add("Message", "answer_from_question_author", answer)
    add("Message", "answer_has_no_profile_field", {**answer, "profile": "evaluator"}, False)
    add("Scenario", "shared_original_and_correction_scenario", {**SAMPLES["Scenario"], "criterion_ids": ["criterion-1", "criterion-bug-1"]})
    add("ProgressReport", "empty_report_cannot_be_persisted", {**SAMPLES["ProgressReport"], "implementation": [], "validation": [], "summary": None}, False)
    add("ProgressReport", "whitespace_report_cannot_be_persisted", {**SAMPLES["ProgressReport"], "implementation": [], "validation": [], "summary": "  \n "}, False)
    return cases


def output_examples():
    """Examples cover every read discriminator and every success/error family."""
    import runpy
    progress_model = runpy.run_path(str(ROOT / "reference" / "progress.py"))
    state = {"spec": {"id": "spec-1", "project_id": "project-1", "revision": 2, "status": "in_progress", "archived": False},
             "cards": [{"id": "card-1", "revision": 2, "status": "in_progress", "archived": False}],
             "requirements": [{"id": "requirement-1"}],
             "criteria": [{"id": "criterion-1", "requirement_id": "requirement-1", "card_id": "card-1", "implementation": "done"}],
             "scenarios": [{"id": "scenario-1", "criterion_ids": ["criterion-1"], "result": "passed", "stale": False}]}
    guide = progress_model["build_guide"](state, target_type="card", target_id="card-1")
    metrics = {key: guide[key] for key in ("implementation", "validation")}
    def summary(name):
        sample = SAMPLES[name]
        return {key: sample[key] for key in ("entity_type", "id", "project_id", "ref", "revision", "state", "archived")} | {"title": sample.get("title", sample.get("name", sample.get("statement", sample["id"])))[:240]}
    def page(n=1):
        return {"returned": n, "total": n, "has_more": False, "next_cursor": None, "total_is_exact": True}
    def chunk(body):
        return {"text": body, "unit": "unicode_codepoint", "start": 0, "end": len(body), "total": len(body), "has_more": False, "next_cursor": None}
    report = {"id": "progress_report-1", "ref": SAMPLES["ProgressReport"]["ref"], "card_id": "card-1", "recorded_at": "2026-11-18T12:00:00Z", "source": "agent",
              "implementation_updates": 1, "validation_updates": 1, "summary_excerpt": "Expiry behavior implemented and tested.", "summary_has_more": False}
    history = {"id": "history-1", "subject_ref": SAMPLES["Card"]["ref"], "at": "2026-11-18T12:00:00Z", "actor_id": "agent-local",
               "action": "progress_reported", "before_revision": 1, "after_revision": 2, "changed_fields": ["criterion.implementation_status", "scenario.validation_status"],
               "note_excerpt": "Expiry behavior implemented and tested.", "note_has_more": False, "detail_ref": SAMPLES["Card"]["ref"] + "/history/history-1"}
    event = {key: value for key, value in history.items() if key not in ("note_excerpt", "note_has_more", "detail_ref")} | {"note": history["note_excerpt"]}
    resource = {key: value for key, value in SAMPLES["Resource"].items() if key != "content"}
    encoded = compact(SAMPLES["Spec"])
    read_views = [
        {"view": "protocol", "ref": "pulse-lite://protocol/progress@2.0-plan", "version": VERSION,
         "content_hash": hashlib.sha256(b"Read the guide, perform the work, then report the result.").hexdigest(), "content": "Read the guide, perform the work, then report the result."},
        {"view": "summary", "entity": summary("Card"), "metrics": metrics, "related_refs": [SAMPLES["Spec"]["ref"]], "full_content": "read_content"},
        {"view": "resource_content", "resource": resource, "chunk": chunk(SAMPLES["Resource"]["content"])},
        {"view": "content_chunk", "ref": SAMPLES["Spec"]["ref"], "document_kind": "entity", "revision": 1, "format": "json", "document_hash": hashlib.sha256(encoded.encode()).hexdigest(), "chunk": chunk(encoded)},
        {"view": "context", "target": summary("Card"), "project": summary("Project"), "spec": summary("Spec"), "context_revision": 2,
         "items": [summary(name) for name in ("Requirement", "Criterion", "Scenario", "Resource")], "page": page(4), "protocol_refs": ["pulse-lite://protocol/execution@2.0-plan"], "detail_policy": "read_all_obligations_before_execution"},
        {"view": "history", "subject_ref": SAMPLES["Card"]["ref"], "entries": [history], "page": page()},
        {"view": "history_event", "event": event},
        {"view": "progress", "subject_ref": SAMPLES["Card"]["ref"], "reports": [report], "page": page()},
        {"view": "relations", "subject_ref": SAMPLES["Card"]["ref"], "relations": [SAMPLES["Relation"]], "page": page()},
    ] + [{"view": "content", "entity": sample} for sample in SAMPLES.values()] + [
        {"view": "content", "entity": case["payload"]} for case in domain_variants() if case["expected_valid"]]
    examples = {
        "MutationResult": [{"entity": summary("Card"), "revision": 1, "replayed": False, "metrics": metrics, "next_target": {"project_id": "project-1", "target_type": "card", "target_id": "card-1"}}],
        "ProgressResult": [{"report": report, "revision": 2, "replayed": False, "guide": guide}],
        "ListResult": [{"scope_ref": "pulse-lite://workspace", "items": [summary("Project")], "page": page()}],
        "ReadResult": read_views,
        "GuideResult": [guide],
        "KnowledgeResult": [{"project_id": "project-1", "query": "reset token expiry", "layer": "both", "projection": {"status": "current", "revision": 2, "source_revision": 2},
             "hits": [{"source": summary("Decision"), "layer": "working", "excerpt": "Short-lived random tokens bound the exposure window.", "score": 1.0, "related_refs": [SAMPLES["Requirement"]["ref"]]}], "page": page()}],
    }
    unknown = deepcopy(state)
    unknown["population_available"] = False
    inactive = deepcopy(state)
    inactive["cards"][0]["archived"] = True
    pending = deepcopy(state)
    pending["criteria"][0]["implementation"] = "not_started"
    pending["scenarios"][0]["result"] = "not_run"
    for variant in (unknown, inactive, pending):
        examples["GuideResult"].append(progress_model["build_guide"](variant, target_type="card", target_id="card-1", limit=1))
    correction = deepcopy(state)
    correction["cards"][0].update({"status": "done", "kind": "task"})
    correction["cards"].append({"id": "card-bug-1", "revision": 1, "status": "in_progress", "archived": False, "kind": "bug"})
    correction["criteria"].append({"id": "criterion-bug-1", "requirement_id": "requirement-1", "card_id": "card-bug-1", "implementation": "not_started"})
    correction["scenarios"][0].update({"criterion_ids": ["criterion-1", "criterion-bug-1"], "result": "failed"})
    correction["relations"] = [{"id": "relation-corrects-1", "kind": "corrects", "status": "active",
        "source_ref": "pulse-lite://projects/project-1/cards/card-bug-1", "target_ref": "pulse-lite://projects/project-1/criteria/criterion-1"}]
    original_guide = progress_model["build_guide"](correction, target_type="card", target_id="card-1")
    correction_ref = "pulse-lite://projects/project-1/cards/card-bug-1"
    assert any(issue.get("correction_ref") == correction_ref for issue in original_guide["pending"]), "Corrective fixture must expose the Bug route."
    assert any(action["tool"] == "pulse_next" and action["subject_id"] == "card-bug-1" for action in original_guide["next_actions"]), "Corrective action must name the Bug."
    bug_guide = progress_model["build_guide"](correction, target_type="card", target_id="card-bug-1")
    assert bug_guide["implementation"]["total"] == 1, "Bug denominator must retain its own criterion scope."
    spec_guide = progress_model["build_guide"](correction, target_type="spec", target_id="spec-1")
    assert spec_guide["implementation"]["total"] == 2 and spec_guide["validation"]["total"] == 1, "Spec must deduplicate the shared scenario."
    examples["GuideResult"].extend([original_guide, bug_guide, spec_guide])
    evaluating_spec = deepcopy(state)
    evaluating_spec["spec"]["status"] = "evaluate"
    examples["GuideResult"].append(progress_model["build_guide"](evaluating_spec, target_type="spec", target_id="spec-1"))
    failure = {"status": "error", "data": None, "error": {"code": "revision_conflict", "message": "Read the current Card and retry the intended update.", "retryable": True, "field": "expected_revision", "current_revision": 2}}
    wrapped = {name: [{"status": "ok", "data": value} for value in values] + [deepcopy(failure)] for name, values in examples.items()}
    return wrapped


def main():
    definitions_and_inputs()
    import_guide()
    make_outputs()
    assert len(TOOLS) == 19
    assert "pulse_review_submit" not in TOOLS and "pulse_evidence_submit" not in TOOLS
    validators = {}
    all_schemas = []
    registry = {}
    for name, tool in TOOLS.items():
        input_schema = portable(tool["inputSchema"], name + ":input")
        write(OUT / "inputs" / f"{name}.schema.json", input_schema)
        validators[name] = Draft202012Validator(input_schema, format_checker=FormatChecker())
        all_schemas.append(input_schema)
        out_name = OUTPUT_NAMES[name]
        registry[name] = {"input": f"inputs/{name}.schema.json", "output": f"outputs/{out_name}.schema.json"}
    for name in sorted(set(OUTPUT_NAMES.values())):
        schema = portable(D[name], name)
        write(OUT / "outputs" / f"{name}.schema.json", schema)
        all_schemas.append(schema)
    domain_names = ["Project", "Discovery", "Spec", "Requirement", "Criterion", "Scenario", "Card", "Resource", "Relation", "Message", "Decision", "KnowledgeProposal", "ProgressReport"]
    for name in domain_names:
        schema = portable(D[name], name)
        write(OUT / "domain" / f"{name}.schema.json", schema)
        all_schemas.append(schema)
    domain_union = portable(D["Entity"], "domain")
    write(OUT / "domain.schema.json", domain_union)
    all_schemas.append(domain_union)
    write(OUT / "registry.json", {"contract_version": VERSION, "default_mcp_output_schema_advertisement": False,
        "output_schema_note": "Schemas remain enforced by the server. Host may still transform/include outputs; measure actual prompt separately. Registry is not injected into model context.",
        "response_utf8_byte_budgets": {"pulse_next": 8192, "pulse_report_progress": 16384, "pulse_list": 8192, "pulse_read": 16384, "pulse_knowledge_search": 8192, "other_mutations": 8192},
        "budget_note": "Budgets apply to compact UTF-8 JSON structuredContent, excluding MCP transport wrappers. Adapter reduces page/chunk size without hiding totals or silently dropping content. JSON Schema maxLength counts codepoints, not bytes.",
        "tools": registry})
    catalog = sorted(TOOLS.values(), key=lambda tool: tool["name"])
    write(OUT / "tools.json", {"contract_version": VERSION, "tools": catalog})
    for schema in all_schemas:
        Draft202012Validator.check_schema(schema)

    cases = []
    def check(tool, name, payload, valid):
        errors = list(validators[tool].iter_errors(payload))
        actual = not errors
        row = {"tool": tool, "case": name, "expected_valid": valid, "actual_valid": actual,
               "passed": actual == valid, "payload": payload}
        if errors:
            row["first_error"] = errors[0].message[:400]
        cases.append(row)
        assert row["passed"], row

    for tool, samples in INPUT_EXAMPLES.items():
        for index, sample in enumerate(samples):
            check(tool, f"valid_{index + 1}", sample, True)
        base = samples[0]
        check(tool, "reject_arbitrary_extra_fields", {**base, "human_approved": True}, False)
        required = validators[tool].schema.get("required", [])
        if required:
            missing = deepcopy(base)
            missing.pop(required[0], None)
            check(tool, "reject_missing_required_field", missing, False)
        if tool.endswith("_save"):
            updated = {**base, "id": "existing-entity-1", "expected_revision": 3}
            check(tool, "valid_update_with_revision", updated, True)
            check(tool, "reject_update_without_revision", {**base, "id": "existing-entity-1"}, False)
            check(tool, "reject_create_with_revision", {**base, "expected_revision": 3}, False)

    sample = INPUT_EXAMPLES["pulse_report_progress"][0]
    check("pulse_report_progress", "reject_percent_input", {**sample, "implementation_percent": 100}, False)
    check("pulse_report_progress", "reject_receipt_input", {**sample, "receipt_ref": "pretend-receipt"}, False)
    check("pulse_report_progress", "reject_empty_report", {"project_id": "project-1", "card_id": "card-1", "expected_revision": 1, "implementation": [], "validation": []}, False)
    check("pulse_report_progress", "reject_whitespace_only_report", {"project_id": "project-1", "card_id": "card-1", "expected_revision": 1, "summary": " \n "}, False)
    check("pulse_report_progress", "reject_derived_stale_as_input", {**sample, "validation": [{"scenario_id": "scenario-1", "status": "stale"}]}, False)
    check("pulse_report_progress", "reject_oversized_batch", {**sample, "implementation": [{"criterion_id": f"criterion-{n}", "status": "done"} for n in range(21)]}, False)
    check("pulse_report_progress", "permit_validation_without_implementation_claim", {"project_id": "project-1", "card_id": "card-1", "expected_revision": 1, "validation": [{"scenario_id": "scenario-1", "status": "passed"}]}, True)
    check("pulse_transition", "reject_approval_action", {**INPUT_EXAMPLES["pulse_transition"][0], "action": "approve"}, False)
    check("pulse_transition", "reject_waiver_action", {**INPUT_EXAMPLES["pulse_transition"][0], "action": "waive"}, False)
    check("pulse_transition", "block_requires_reason", {**INPUT_EXAMPLES["pulse_transition"][0], "action": "block"}, False)
    for action in ("evaluate", "revise"):
        check("pulse_transition", "card_has_no_" + action, {**INPUT_EXAMPLES["pulse_transition"][0], "action": action}, False)
    check("pulse_transition", "reject_profile_assignment", {**INPUT_EXAMPLES["pulse_transition"][0], "profile": "evaluator"}, False)
    check("pulse_relation_save", "resource_reference_requires_revision", {**INPUT_EXAMPLES["pulse_relation_save"][1], "target_ref": "pulse-lite://projects/project-1/resources/resource-1"}, False)
    check("pulse_relation_save", "reject_removed_verifies_edge", {**INPUT_EXAMPLES["pulse_relation_save"][0], "relation": "verifies"}, False)
    check("pulse_relation_save", "reject_unregistered_fixes_alias", {**INPUT_EXAMPLES["pulse_relation_save"][2], "relation": "fixes"}, False)
    check("pulse_discovery_save", "refinement_requires_source", {**INPUT_EXAMPLES["pulse_discovery_save"][1], "source_id": None}, False)
    check("pulse_card_save", "bug_requires_defect", {**INPUT_EXAMPLES["pulse_card_save"][0], "kind": "bug"}, False)
    check("pulse_message_post", "answer_requires_question", {**INPUT_EXAMPLES["pulse_message_post"][1], "reply_to": None}, False)
    for field, value in (("actor_id", "different-evaluator"), ("created_by", "agent-local"), ("created_at", "2026-11-18T12:00:00Z"), ("role", "reviewer")):
        check("pulse_message_post", "reject_caller_supplied_" + field, {**INPUT_EXAMPLES["pulse_message_post"][1], field: value}, False)
    check("pulse_next", "reject_page_limit_11", {**INPUT_EXAMPLES["pulse_next"][0], "limit": 11}, False)
    optional_sets = {"pulse_project_save": ("repository_paths", "rules"), "pulse_discovery_save": ("approach", "scope", "source_id"),
        "pulse_spec_save": ("out_of_scope", "source_id"), "pulse_card_save": ("defect",),
        "pulse_resource_save": ("source_refs",), "pulse_decision_save": ("context", "alternatives", "requirement_ids"),
        "pulse_knowledge_propose": ("supporting_refs",), "pulse_message_post": ("reply_to",)}
    for tool, keys in optional_sets.items():
        minimum = {key: value for key, value in INPUT_EXAMPLES[tool][0].items() if key not in keys}
        check(tool, "valid_minimum_without_empty_optional_fields", minimum, True)
        INPUT_EXAMPLES[tool].append(minimum)
        if tool.endswith("_save"):
            check(tool, "valid_update_preserves_omitted_optional_fields", {**minimum, "id": "existing-entity-1", "expected_revision": 3}, True)
    for tool, field in (("pulse_discovery_save", "source_id"), ("pulse_card_save", "defect"), ("pulse_message_post", "reply_to")):
        conditional = deepcopy(INPUT_EXAMPLES[tool][1])
        conditional.pop(field)
        check(tool, "reject_missing_conditionally_required_field", conditional, False)
    domain_checks = []
    for name in domain_names:
        schema = portable(D[name], name)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        valid = validator.is_valid(SAMPLES[name])
        assert valid, (name, list(validator.iter_errors(SAMPLES[name])))
        domain_checks.append({"entity": name, "passed": valid})
    domain_cases = []
    for case in domain_variants():
        validator = Draft202012Validator(portable(D[case["schema"]], case["schema"]), format_checker=FormatChecker())
        valid = validator.is_valid(case["payload"])
        row = {**case, "actual_valid": valid, "passed": valid == case["expected_valid"]}
        assert row["passed"], row
        domain_cases.append(row)

    output_cases = []
    outputs = output_examples()
    def check_output(name, case_name, payload, expected_valid):
        validator = Draft202012Validator(portable(D[name], name), format_checker=FormatChecker())
        errors = list(validator.iter_errors(payload))
        valid = not errors
        row = {"schema": name, "case": case_name, "expected_valid": expected_valid, "actual_valid": valid,
               "passed": valid == expected_valid, "payload": payload}
        if errors:
            row["first_error"] = errors[0].message[:400]
        output_cases.append(row)
        assert row["passed"], row
    for name, samples in outputs.items():
        for index, sample in enumerate(samples):
            check_output(name, f"valid_{index + 1}", sample, True)
        check_output(name, "reject_arbitrary_output", {"status": "ok", "data": {"freeform": True}}, False)
        check_output(name, "reject_success_with_error", {**samples[0], "error": {}}, False)
        check_output(name, "reject_unknown_error_code", {"status": "error", "data": None, "error": {"code": "anything", "message": "Bad", "retryable": False, "field": None, "current_revision": None}}, False)
    bad_cursor = deepcopy(outputs["ListResult"][0])
    bad_cursor["data"]["page"]["has_more"] = True
    check_output("ListResult", "reject_more_without_cursor", bad_cursor, False)
    bad_chunk = deepcopy(next(value for value in outputs["ReadResult"] if value.get("data", {}).get("view") == "resource_content"))
    bad_chunk["data"]["chunk"]["start"] = -1
    check_output("ReadResult", "reject_negative_chunk_offset", bad_chunk, False)
    bad_percent = deepcopy(outputs["GuideResult"][1])
    bad_percent["data"]["implementation"]["percent"] = 100
    check_output("GuideResult", "unknown_cannot_claim_hundred_percent", bad_percent, False)
    for metric, fields in (("implementation", ("done",)), ("validation", ("passed", "failed", "blocked", "not_run", "stale"))):
        for field in fields:
            null_count = deepcopy(outputs["GuideResult"][0])
            null_count["data"][metric][field] = None
            check_output("GuideResult", f"known_{metric}_{field}_cannot_be_null", null_count, False)
    for case in domain_cases:
        if not case["expected_valid"]:
            check_output("ReadResult", "reject_domain_" + case["case"], {"status": "ok", "data": {"view": "content", "entity": case["payload"]}}, False)
    removed_permission = deepcopy(outputs["ReadResult"][-1])
    removed_permission["error"]["code"] = "permission_denied"
    check_output("ReadResult", "no_rbac_permission_error_in_domain", removed_permission, False)
    correction_output = deepcopy(next(value for value in outputs["GuideResult"] if value["status"] == "ok" and any(issue.get("correction_ref") for issue in value["data"]["pending"])))
    next(issue for issue in correction_output["data"]["pending"] if issue.get("correction_ref"))["correction_ref"] = "pulse-lite://projects/project-1/specs/spec-1"
    check_output("GuideResult", "correction_ref_must_identify_a_card", correction_output, False)

    write(OUT / "examples" / "inputs.json", INPUT_EXAMPLES)
    write(OUT / "examples" / "domain.json", SAMPLES)
    write(OUT / "examples" / "domain-variants.json", domain_cases)
    write(OUT / "examples" / "outputs.json", outputs)
    write(OUT / "validation.json", {"scope": "JSON Schema documents and synthetic examples only; no database, HTTP/MCP server, code execution capture, authentication or local-model benchmark.",
        "schemas_checked": len(all_schemas), "input_cases": len(cases), "passed": sum(row["passed"] for row in cases), "failed": sum(not row["passed"] for row in cases),
        "output_cases": len(output_cases), "output_passed": sum(row["passed"] for row in output_cases), "output_failed": sum(not row["passed"] for row in output_cases),
        "domain_examples": domain_checks, "domain_case_results": domain_cases, "cases": cases, "output_case_results": output_cases})
    catalog_text = compact(catalog)
    write(OUT / "measurements.json", {"tools": len(catalog), "catalog_utf8_bytes": len(catalog_text.encode()),
        "catalog_sha256": hashlib.sha256(catalog_text.encode()).hexdigest(),
        "measurement": "Compact sorted-key array of names, descriptions and inputSchemas; excludes response schemas, prompts, wrappers and actual model tokenizer.",
        "sum_input_schema_utf8_bytes": sum(len(compact(t["inputSchema"]).encode()) for t in catalog),
        "output_schema_files": {name: len(compact(portable(D[name], name)).encode()) for name in sorted(set(OUTPUT_NAMES.values()))}})
    print(json.dumps({"tools": len(catalog), "schemas_checked": len(all_schemas), "input_cases": len(cases), "output_cases": len(output_cases), "domain_examples": len(domain_checks), "domain_variant_cases": len(domain_cases), "catalog_utf8_bytes": len(catalog_text.encode())}, indent=2))


if __name__ == "__main__":
    main()
