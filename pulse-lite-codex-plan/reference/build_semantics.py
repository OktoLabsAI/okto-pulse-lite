"""Generate the guide schema and declarative semantic rules for the build plan."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "design"


def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def integer(nullable=False, minimum=0, maximum=None):
    value = {"type": ["integer", "null"] if nullable else "integer", "minimum": minimum}
    if maximum is not None:
        value["maximum"] = maximum
    return value


def string(maximum=128, nullable=False):
    return {"type": ["string", "null"] if nullable else "string", "minLength": 1, "maxLength": maximum}


def enum(*values):
    return {"type": "string", "enum": list(values)}


def main():
    entity = enum("spec", "card", "requirement", "criterion", "scenario")
    metric = obj({"status": enum("known", "unknown", "not_applicable"), "total": integer(True), "done": integer(True), "percent": integer(True, maximum=100)})
    validation = obj({"status": enum("known", "unknown", "not_applicable"), "total": integer(True), "passed": integer(True), "failed": integer(True), "blocked": integer(True), "not_run": integer(True), "stale": integer(True), "percent": integer(True, maximum=100)})
    for schema in (metric, validation):
        schema["if"] = {"properties": {"status": {"const": "known"}}}
        known_counts = {key: integer() for key in schema["properties"] if key not in {"status", "percent", "total"}}
        schema["then"] = {"properties": {"total": integer(minimum=1), "percent": integer(maximum=100), **known_counts}}
        schema["else"] = {"properties": {"percent": {"type": "null"}}}
    tools = ["pulse_project_save", "pulse_list", "pulse_read", "pulse_next", "pulse_discovery_save", "pulse_spec_save", "pulse_requirement_save", "pulse_criterion_save", "pulse_scenario_save", "pulse_card_save", "pulse_resource_save", "pulse_relation_save", "pulse_message_post", "pulse_report_progress", "pulse_transition", "pulse_knowledge_search", "pulse_knowledge_propose", "pulse_retire", "pulse_decision_save"]
    issue = obj({"id": string(260), "phase": enum("structure", "dependency", "implementation", "validation"),
                 "code": enum("criterion_missing", "criterion_unassigned", "criterion_owner_inactive", "scenario_missing", "requirement_without_criteria", "scenario_without_active_criteria", "implementation_not_started", "implementation_in_progress", "validation_not_run", "validation_failed", "validation_blocked", "validation_stale", "validation_scope_missing", "dependency_pending", "card_completion_pending", "scope_unknown"),
                 "subject_type": entity, "subject_id": string(), "summary": string(400), "detail_ref": string(512)})
    issue["properties"]["correction_ref"] = {"type": "string", "pattern": "^pulse-lite://projects/[^/]+/cards/[^/]+$", "maxLength": 512,
                                             "description": "Optional explicit route to an active Bug linked by corrects. It does not remove this pending item or change its metric contribution."}
    action = obj({"kind": enum("author", "implement", "validate", "inspect", "wait", "transition"), "subject_type": entity,
                  "subject_id": string(), "tool": {"type": ["string", "null"], "enum": tools + [None]},
                  "summary": string(400), "context_ref": string(512),
                  "resource_uri": {"type": "string", "pattern": "^pulse-lite://protocol/[a-z-]+@2\\.0-plan$", "maxLength": 160}})
    target = obj({"project_id": string(), "target_type": enum("spec", "card"), "target_id": string(), "spec_id": string(), "revision": integer(minimum=1), "workflow_status": string(32), "archived": {"type": "boolean"}})
    page = obj({"returned": integer(maximum=10), "has_more": {"type": "boolean"}, "next_cursor": string(2048, True)})
    page["if"] = {"properties": {"has_more": {"const": True}}}
    page["then"] = {"properties": {"next_cursor": {"type": "string"}}}
    page["else"] = {"properties": {"next_cursor": {"type": "null"}}}
    output = obj({"contract_version": {"const": "pulse-lite-guide/2.0", "type": "string"}, "target": {"$ref": "#/$defs/Target"},
                  "status": enum("pending", "complete", "unknown", "inactive"),
                  "implementation": {"$ref": "#/$defs/ImplementationMetric"}, "validation": {"$ref": "#/$defs/ValidationMetric"},
                  "pending_count": integer(True), "pending": {"type": "array", "items": {"$ref": "#/$defs/Issue"}, "maxItems": 10},
                  "next_actions": {"type": "array", "items": {"$ref": "#/$defs/Action"}, "maxItems": 3}, "page": {"$ref": "#/$defs/Page"}})
    output["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    output["$id"] = "urn:pulse-lite:2.0-plan:guide-output"
    output["$defs"] = {"Target": target, "ImplementationMetric": metric, "ValidationMetric": validation, "Issue": issue, "Action": action, "Page": page}
    output["description"] = "Server-calculated progress and remaining work. Percentages express recorded coverage, not effort, human approval or independent proof. Cross-field equations, complete/inactive meaning and pagination consistency are domain invariants."
    rules = {
        "version": "2.0-plan", "status": "Normative build-plan semantics; pure reference examples do not implement the production backend.",
        "source_of_truth": "Current structured criteria/scenarios and accepted direct progress reports; no formal receipt, mandatory reviewer or human approval.",
        "ownership": {"criterion": "At most one responsible Card, via implements relation. Missing owner stays in Spec scope and becomes a diagnostic.", "scenario": "Spec-owned; references one or more criteria. No scenario owner or Test Card.", "card_validation": "Unique active scenarios related to any criterion owned by the Card.", "spec_validation": "All unique active Spec scenarios, including those attached to unassigned criteria.", "cancelled_card": "Does not silently remove its active criteria/scenarios from Spec denominators. Unfinished criteria with an inactive owner require resume or reassignment."},
        "metrics": {"implementation": "floor(100 * done_criteria / active_applicable_criteria)", "validation": "floor(100 * current_passed_scenarios / active_applicable_scenarios)", "meaning": "Item coverage with equal weight, not estimated effort or independent proof.", "aggregation": "Count unique IDs at Spec scope; never average Card percentages.", "independence": "A passed scenario is admitted even when related implementation is not done; TDD and partial reporting are valid. Validation may exceed implementation.", "partial_implementation": "not_started and in_progress contribute zero to numerator, remain in denominator.", "validation_outcomes": "failed, blocked, not_run and derived stale contribute zero to passed numerator and remain in denominator.", "zero_active_scope": "For an active target: status unknown, total 0, percent null and a structural diagnostic; never fabricated0%/100%.", "unknown_population": "If complete population cannot be read, counts and percentages that require it are null. The guide reports unknown.", "inactive_scope": "Guide status inactive; no automatic execution actions. Existing counts may remain visible; an empty inactive population is not_applicable, never complete."},
        "completion": {"condition": "implementation.percent=100 AND validation.percent=100 AND no structural/dependency/implementation/validation pending diagnostics", "structural_note": "A criterion without a scenario stays pending even when all existing scenarios passed. 100% of existing scenarios does not establish full validation design coverage.", "workflow_note": "Stored lifecycle status is separate. A Card guide may be complete before its explicit complete transition. Spec completion additionally requires all non-cancelled, non-archived Cards done. No human approval. A material change may make a stored Done target pending again; the build plan defines explicit reopen behavior.", "inactive_note": "Cancelled or archived-overlay targets never become complete just because current work is not applicable."},
        "report": {"implementation_statuses": ["not_started", "in_progress", "done"], "validation_statuses": ["not_run", "passed", "failed", "blocked"], "stale": "Derived only; agent does not submit stale or a trust flag.", "patch_semantics": "Omitted/empty arrays leave that dimension unchanged. At least one update or non-empty summary. Each subject occurs once per array; max20 items per dimension.", "transaction": "Validate every item and Card revision first; apply all or nothing. Apply implementation changes first, then validation results from the same report.", "concurrency": "expected_revision is the current Card integer revision. Reports and relevant changes increment affected Card revisions, including other Cards sharing a touched scenario.", "latest": "Latest accepted report item is current; earlier observations stay in history. Arrival order is serialized by revision, not model timestamps.", "metadata": "Server adds timestamp, actor/session identity and record ID. Agent supplies no receipt producer, provenance signature or arbitrary percent.", "request_id": "Optional idempotency key. Exact replay is a no-op and returns the earlier operation reference; same key with another payload conflicts. Current-state snapshot is not overwritten by replay."},
        "invalidation": {"status_change": "Any actual implementation-state change invalidates prior results of associated scenarios.", "no_op": "Repeating the same implementation state, or changing only a report summary, does not invalidate prior results.", "criterion_meaning": "Relevant criterion/requirement content change resets its implementation to not_started and makes related prior scenario results stale.", "scenario_meaning": "Scenario behavior/method/criteria-link change makes its prior result stale, without resetting unrelated implementation.", "ownership_change": "Owner reassignment resets that criterion and stales related results; both old/new affected Cards receive revision bumps.", "same_report": "A validation result supplied after implementation updates in the same atomic report is current.", "external_code": "No mandatory code watcher. The agent must report rework or set relevant scenarios to not_run after code changes. Repeating in_progress when already in_progress is a no-op, so use not_run for the affected validation results.", "integration": "Optional harness capture may help, but metrics always describe the registered state; no autonomous detection is claimed."},
        "scope_changes": {"retire": "Only explicit retirement removes an item from the active denominator; preserve history. Removing a requirement/card never silently removes dependent obligations.", "new_item": "New criteria/scenarios enter the denominator immediately with not_started/not_run state.", "duplicate_links": "Duplicate associations cannot increase numerator or denominator.", "retire_scenario": "Retiring the last scenario of an active criterion creates scenario_missing, so coverage cannot be manufactured by deleting failed results."},
        "guide": {"input": ["project_id", "target_type", "target_id", "limit?", "cursor?"], "output_schema": "design/guide.output.schema.json", "limits": {"pending_page": 10, "next_actions": 3, "proposed_utf8_bytes": 8192}, "snapshot": "Compute totals and diagnostics in one consistent DB read before paginating. Cursor binds project/target/current scope revision/limit/offset. Changed scope returns cursor_expired and asks a fresh read.", "pending_count": "Count of distinct diagnostic entries across the full target, not a progress numerator and not page length.", "actions": "Guidance only; no operation execution, reservation or approval. External implementation/test execution has tool=null and points to harness work."},
        "reference_limits": ["The pure fixture model does not run MCP, SQL transactions, authentication, filesystem monitoring, a model or actual tests.", "Lifecycle/dependency handling beyond current target status is specified in the build plan; fixture data models only a focused progress slice.", "Detailed content/read schemas and domain CRUD are owned by the contract package."]
    }
    rules["metrics"]["applicability"] = "Applicable means active, not retired, and in the selected scope. There is no waiver/exemption status. Cancelling a Card does not retire its criteria."
    rules["metrics"]["zero_active_scope"] = "For an active target: metric status unknown, total 0, percent null and a structural diagnostic; never fabricated 0% or 100%."
    rules["completion"]["action"] = "The guide suggests the next legal lifecycle action: Spec draft -> evaluate, evaluate -> start/revise, in_progress -> complete when covered. A Card may complete directly from not_started/in_progress/blocked while its Spec is in_progress and actual conditions are met; completion clears blocked_reason. Reports never auto-transition lifecycle."
    rules["report"]["input"] = "Required: project_id, card_id, expected_revision. Optional: implementation[0..20], validation[0..20], summary[1..2000], files_changed[0..20], request_id[8..128]. At least one update or non-empty summary; files_changed alone is not a progress report."
    rules["report"]["notes"] = "Each implementation/validation item may carry a note[1..1000]; a validation item may carry a command[1..1000]. These are reported context, not proof fields or executable commands."
    rules["report"]["replay_scope"] = "Production keys by identity, tool, project and request_id. Exact replay returns the original response snapshot with replayed=true; its guide need not be current if work advanced. Re-read mutable work before continuing. Replay never restores an older persisted state. The pure reference models only state preservation, not the transport wrapper."
    rules["scope_changes"]["retire_scenario"] = "Retiring the last scenario of an active criterion creates scenario_missing. Explicit scope changes can change percentages; the guide describes the remaining active scope and history preserves what was retired."
    rules["guide"]["budget"] = "The proposed 8192-byte UTF-8 response cap needs runtime byte budgeting, not only maxItems. Return fewer pending items/actions and shorter generated summaries as needed, while preserving totals, status, pending_count and a next cursor. Never drop a diagnostic silently. The pure reference checks its examples, not every maximal string combination."
    rules["guide"]["initial_structure"] = "For a Spec without any active requirement or criterion, criterion_missing first suggests pulse_requirement_save. A criterion cannot be created without its required requirement_id."
    rules["guide"]["reopen"] = "A done Card with material implementation/structure work not routed to an explicit active corrective Bug suggests reopen. Validation-only pending work may be executed/reported on done while the Spec is in_progress. A done Spec requires reopen before new execution. The guide never changes lifecycle automatically."
    rules["guide"]["correction_ref"] = "An Issue may include correction_ref pointing to an eligible active Bug linked by corrects. Its subject/detail_ref remain the original item; the corresponding action points to the Bug. Pending counts and percentages are never hidden or normalized by routing. Multiple eligible Bugs are ordered by stable ID; the first is suggested without assigning exclusive ownership."
    rules["guide"]["lifecycle_actions"] = "A draft Spec with structural gaps suggests only authoring/useful inspection; once structure is ready it suggests evaluate. An evaluate Spec suggests revise for structural/material edits, otherwise start. complete is suggested only from an eligible lifecycle state. Evaluation is a handoff signal, not an author/identity check."
    rules["report"]["eligibility"] = "A normal Card reports its own criteria and related scenarios. An active Bug additionally reports original active criteria explicitly linked by active corrects relations in the same Spec, and scenarios related to either own or corrective criteria. Ownership never transfers."
    rules["report"]["done_card"] = "With its Spec in_progress, a done Card may submit validation-only or unchanged-implementation reports without reopening. A real implementation-state change through that done Card requires reopen. An active Bug can make that change through explicit corrects without reopening the historical Card."
    rules["report"]["revision_fanout"] = "Accepted reports advance the reporter, owners of changed/reported criteria, other eligible correctors whose guides changed, owners related to affected scenarios, and the Spec. This includes a historical Card even when the corrected criterion has no scenario."
    rules["scope_changes"]["while_in_progress"] = "Adding a Task, Bug, criterion or Scenario never moves an in_progress Spec back to draft/evaluate. New Cards start not_started; new criteria not_started; new scenarios not_run. Existing unrelated item states and report history remain intact."
    rules["scope_changes"]["bug_creation"] = "Creating a Bug or corrects relation does not invent a failed scenario or reset an original criterion. Failures and material changes must be reported or recorded separately."
    rules["corrective_work"] = {
        "relation": "corrects: Bug Card -> original Criterion, same Spec. Optional for Bugs without an identified original; required only for deterministic routing to a separate Bug.",
        "ownership": "The historical implements owner remains. The Bug has its own repair criteria via implements; no second owner is assigned to the original criterion.",
        "active_route": "Only non-archived Bugs in not_started, in_progress or blocked, with an active corrects link to an active original criterion, provide a route. No free-text inference.",
        "bug_metrics": "Implementation and validation percentages use the Bug's own criteria and their related scenarios only. Original criteria/scenarios assumed through corrects are additional pending obligations, deduplicated by diagnostic identity, not additional metric denominators.",
        "completion": "A Bug can complete only when its own metrics are known 100% and all current pending obligations of the originals explicitly assumed through corrects are resolved. No corrects link is required for a Bug with no identified original.",
        "route_removal": "Cancelling, archiving or completing the Bug, or retiring corrects, removes that route. Original pending work remains visible. No status/result changes are fabricated when a route disappears.",
        "history": "Corrective reporting may restore current original results while the historical Card remains done. Earlier observations and completion history are preserved."
    }
    rules["evaluation"] = {
        "discovery": "draft -> evaluate -> done; revise evaluate -> draft; cancel from draft/evaluate; reopen done/cancelled -> draft.",
        "spec": "draft -> evaluate -> in_progress -> done; revise evaluate -> draft; start only evaluate; complete only in_progress; cancel from nonterminal states; reopen done/cancelled -> in_progress.",
        "meaning": "evaluate signals that a version is ready for examination or handoff. The same agent may evaluate, revise, answer its own questions, implement and validate. No RBAC or authorship segregation.",
        "frozen_material": "Material contents of a Discovery/Spec and its evaluated tree cannot be edited while evaluate. Use revise to draft first. Presentation metadata, notes, questions and answers remain available.",
        "cards": "Cards have no evaluate state or obligatory evaluation step."
    }
    rules["reference_limits"] = ["The pure fixtures do not run MCP, SQL transactions, transport authentication, filesystem monitoring, a model or project tests.", "Lifecycle predicates and corrective routing are executable references. Full cross-Spec dependency graphs, database persistence, access transport and adaptive byte pagination remain implementation requirements.", "Detailed content/read schemas and domain CRUD are owned by the contract package."]
    DESIGN.mkdir(parents=True, exist_ok=True)
    for filename, value in [("guide.output.schema.json", output), ("progress-rules.json", rules)]:
        (DESIGN / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"schema": str(DESIGN / "guide.output.schema.json"), "rules": str(DESIGN / "progress-rules.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
