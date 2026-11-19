"""Classify the frozen catalog and board settings using the R5 authority."""

from __future__ import annotations

import ast
import csv
from collections import defaultdict
import json
from pathlib import Path
import re

from lite_baseline_inventory import ROOT, write_csv, write_json


INVENTORY = ROOT / "inventory"
MCP_GROUPS = {
    "pulse_project_save": (),
    "pulse_list": (
        "list_my_boards", "list_by_board", "list_cards_by_status", "list_api_contracts",
        "list_test_scenarios", "list_integration_requirements", "list_observability_requirements",
        "list_business_rules", "list_architecture_designs", "list_screen_mockups", "list_attachments",
        "list_comments", "list_qa", "list_knowledge",
    ),
    "pulse_read": (
        "get_board", "get_card", "get_ideation", "get_refinement", "get_spec",
        "get_ideation_context", "get_refinement_context", "get_spec_context", "get_task_context",
        "get_ideation_history", "get_refinement_history", "get_spec_history",
        "get_board_design_system", "get_board_guidelines", "get_card_dependencies",
        "get_design_system", "get_ideation_knowledge", "get_refinement_knowledge",
        "get_spec_knowledge", "get_card_knowledge", "get_architecture_design",
        "get_traceability_report", "get_choice_responses", "get_allowed_transitions",
        "list_spec_dependencies",
    ),
    "pulse_next": (
        "list_blockers", "get_resource_gate_summary", "get_task_validation",
        "get_spec_evaluation", "get_spec_validation_cycle",
    ),
    "pulse_discovery_save": (
        "create_story", "update_story", "create_ideation", "update_ideation",
        "create_refinement", "update_refinement",
    ),
    "pulse_spec_save": ("create_spec", "update_spec"),
    "pulse_requirement_save": (
        "add_business_rule", "add_api_contract", "update_spec_api_contract",
        "add_integration_requirement", "add_observability_requirement",
    ),
    "pulse_criterion_save": (),
    "pulse_scenario_save": ("add_test_scenario", "update_test_scenario"),
    "pulse_card_save": ("create_card", "update_card"),
    "pulse_report_progress": ("update_test_scenario_status",),
    "pulse_resource_save": (
        "add_ideation_knowledge", "add_refinement_knowledge", "add_spec_knowledge",
        "add_architecture_design", "update_architecture_design", "add_screen_mockup",
        "update_screen_mockup", "upload_attachment",
    ),
    "pulse_relation_save": (
        "add_card_dependency", "remove_card_dependency", "add_spec_dependency",
        "remove_spec_dependency", "link_story_to_ideation", "link_task",
    ),
    "pulse_decision_save": ("add_decision",),
    "pulse_message_post": (
        "ask", "ask_ideation_choice_question", "ask_refinement_choice_question",
        "ask_spec_choice_question", "answer_question", "answer_ideation_question",
        "answer_refinement_question", "answer_spec_question", "add_comment",
        "add_choice_comment", "respond_to_choice",
    ),
    "pulse_transition": (
        "move_card", "move_ideation", "move_refinement", "move_spec", "move_story",
        "evaluate_ideation", "submit_spec_evaluation",
    ),
    "pulse_retire": ("archive_story", "restore_story"),
    "pulse_knowledge_search": ("kg_query_natural", "kg_get_similar_nodes"),
    "pulse_knowledge_propose": ("kg_propose_reconciliation",),
}

# Each removal below is scoped to the command that creates a formal receipt.
# Reads, historic receipts, integrity checks and optional result recording stay.
FORMAL_REMOVALS = {
    "submit_code_investigation_receipt": "R03",
    "submit_implementation_target_execution_receipt": "R03",
}


POLICY_DELTAS = {
    "allow_agent_self_answering": (
        "M03/R02", "Allow the same local actor to ask and answer. Retain historical values and authorship.",
    ),
    "reviewer_separation_mode": (
        "M04/M08/R02", "Remove mandatory reviewer separation. Preserve previous policy and audit events.",
    ),
    "require_refinement_ambiguity_gate": (
        "M08/R03", "Preserve a configured ambiguity threshold and its result. Remove formal receipt dependency.",
    ),
    "delivery_evidence_gate": (
        "M08/R03/R05", "Keep the gate and result status. Remove obligations specific to formal collection or receipts.",
    ),
    "require_test_task_for_bug": (
        "M07/M08/R06", "Stop using a Test Card as a mandatory step. Preserve Test Cards and their scenario validation.",
    ),
    "bug_test_gate_min_severity": (
        "M07/M08/R06", "Remove the mandatory Test Card requirement while preserving historical severity configuration.",
    ),
    "skip_test_evidence_global": (
        "M08/R05", "Keep checks on explicit validation results and remove any requirement for a formal collector.",
    ),
    "code_traceability.evidence_attestation": (
        "M08/R03", "Remove the mandatory signed receipt condition. Preserve evidence and provenance.",
    ),
    "code_traceability.target_resolution": (
        "M08/R03", "Preserve target resolution. Remove mandatory receipt and receipt currentness conditions.",
    ),
}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def crosswalk(routes: list[dict]) -> list[dict]:
    mcp_mapping = {}
    for destination, names in MCP_GROUPS.items():
        for name in names:
            if name in mcp_mapping:
                raise ValueError(f"Conflicting destinations for {name}")
            mcp_mapping[name] = destination
    if set(mcp_mapping) & FORMAL_REMOVALS.keys():
        raise ValueError("A removed operation cannot also be a Lite operation")
    tools = read_csv(INVENTORY / "mcp_tools.csv")
    known = {row["name"].removeprefix("okto_pulse_") for row in tools}
    if unknown := (mcp_mapping.keys() | FORMAL_REMOVALS.keys()) - known:
        raise ValueError(f"Unknown baseline tools: {sorted(unknown)}")

    rows = []
    for row in tools:
        old_tool = row["name"]
        name = old_tool.removeprefix("okto_pulse_")
        if name in mcp_mapping:
            destination = mcp_mapping[name]
            authority = "M02/R08"
            justification = "Aggregate the selected MCP behavior; preserve each existing application entry point."
        elif name in FORMAL_REMOVALS:
            destination = "FORMAL_REMOVAL"
            authority = FORMAL_REMOVALS[name]
            justification = "Remove formal receipt emission; preserve historical records and deterministic validation."
        else:
            destination = "REST/UI-only"
            authority = "M02/R08/K17"
            justification = "Retain the capability in the application and limit the delta to MCP exposure."
        matches = [
            route["id"] for route in routes
            if route["handler"] in {name, name.replace("kg_", "", 1)} or route["handler"] == row["handler"]
        ]
        rows.append({
            "id": row["id"], "old_tool": old_tool,
            "destination": destination, "authority": authority,
            "justification": justification, "origin_path": row["path"], "origin_line": row["line"],
            "schema_baseline": row["schema"], "rest_name_match_candidates": json.dumps(matches),
            "contract_verification": "PENDING implementation and equivalence tests",
        })
    write_csv(ROOT / "MCP_TOOL_CROSSWALK.csv", " ".join(rows[0]), rows)
    return rows


def board_settings_matrix(schemas: dict, snapshots: Path) -> list[dict]:
    ui_path = "frontend/src/components/board/BoardSettingsForm.tsx"
    ui_files = [
        ui_path,
        "frontend/src/components/board/deliveryGateSettings.ts",
    ]
    community = snapshots / "okto-pulse"
    ui_sources = {
        path: (community / path).read_text(encoding="utf-8").splitlines()
        for path in ui_files
    }
    rows = []
    code_references = defaultdict(list)
    tests = defaultdict(list)
    setting_names = set(schemas["BoardSettings"]["properties"]) | set(
        schemas["CodeTraceabilitySettings"]["properties"]
    )
    settings_pattern = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, setting_names))) + r")\b")
    python_sources = (
        (edition, source, path)
        for edition, name in (("core", "okto-pulse-core"), ("community", "okto-pulse"))
        for source in (snapshots / name,)
        for directory in ("src", "tests")
        for path in (source / directory).rglob("*.py")
    )
    for edition, source, file in python_sources:
        relative = file.relative_to(source).as_posix()
        references = tests if relative.startswith("tests/") else code_references
        for line, text in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
            for name in set(settings_pattern.findall(text)):
                references[name].append(f"{edition}:{relative}:{line}")

    def visit(model: str, prefix: str = "", ancestors: tuple[str, ...] = ()) -> None:
        for name, schema in schemas[model]["properties"].items():
            field = prefix + name
            refs = [
                f"{path}:{line}" for path, source in ui_sources.items()
                for line, text in enumerate(source, 1)
                if re.search(r"\b" + re.escape(name) + r"\b", text)
            ]
            authority, resulting_rule = POLICY_DELTAS.get(
                field, ("DEFAULT KEEP", "Preserve the original typed policy and behavior."),
            )
            rows.append({
                "id": f"board_setting:{field}", "setting": field,
                "schema": f"inventory/baseline-openapi.json#/components/schemas/{model}/properties/{name}",
                "baseline_contract": json.dumps(schema, ensure_ascii=False, sort_keys=True),
                "ui_references": json.dumps(refs),
                "service_reference_candidates": json.dumps(code_references[name]),
                "test_reference_candidates": json.dumps(tests[name]),
                "disposition": "KEEP" if authority == "DEFAULT KEEP" else "MODIFY",
                "authority": authority, "resulting_rule": resulting_rule, "test_evidence": "",
            })
            reference = schema.get("$ref", "").removeprefix("#/components/schemas/")
            if reference not in ancestors and schemas.get(reference, {}).get("properties"):
                visit(reference, field + ".", (*ancestors, model))

    visit("BoardSettings")
    if unknown := POLICY_DELTAS.keys() - {row["setting"] for row in rows}:
        raise ValueError(f"Settings not found in baseline schema: {sorted(unknown)}")
    gate_path = "src/okto_pulse/core/services/gate_contracts.py"
    gate_source = (snapshots / "okto-pulse-core" / gate_path).read_text(encoding="utf-8")
    for node in ast.parse(gate_source).body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Constant):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name) or not target.id.startswith("GATE_"):
                continue
            if target.id == "GATE_READINESS_SOURCE":
                continue
            gate = node.value.value
            is_human = target.id == "GATE_HUMAN_CONTROL_REQUIRED"
            rows.append({
                "id": f"gate_contract:{gate}", "setting": gate,
                "schema": f"core:{gate_path}:{node.lineno}",
                "baseline_contract": target.id,
                "ui_references": "[]",
                "service_reference_candidates": json.dumps([f"core:{gate_path}:{node.lineno}"]),
                "test_reference_candidates": "[]",
                "disposition": "MODIFY" if is_human else "KEEP",
                "authority": "M04/M08/R01/R02" if is_human else "DEFAULT KEEP",
                "resulting_rule": (
                    "Remove mandatory human and identity admission conditions. Retain historical decisions."
                    if is_human else "Preserve the deterministic gate and decision contract."
                ),
                "test_evidence": "",
            })
    write_csv(ROOT / "GATE_MATRIX.csv", " ".join(rows[0]), rows)
    return rows


def resource_inventory() -> list[dict]:
    files = read_csv(INVENTORY / "resource_candidates.csv")
    rows = [{
        "id": row["id"], "repository": row["repository"], "path": row["path"],
        "symbol": "", "kind": "file or application capability", "uri": "",
        "baseline_proof": row["git_blob"], "disposition": "KEEP", "authority": "DEFAULT KEEP",
    } for row in files]
    resources = read_json(INVENTORY / "baseline-mcp-resources.json")
    for uri, item in resources.items():
        rows.append({
            "id": f"mcp_resource:community:{uri}", "repository": "community",
            "path": "src/okto_pulse/community/adapters/resources.py",
            "symbol": item["name"], "kind": "MCP documentation exposure", "uri": uri,
            "baseline_proof": f"baseline-mcp-resources.json#/{uri}",
            "disposition": "MODIFY", "authority": "M02",
        })
    write_csv(INVENTORY / "resources.csv", " ".join(rows[0]), rows)
    return [row for row in rows if row["kind"] == "MCP documentation exposure"]


def bind_api_clients(routes: list[dict]) -> None:
    def route_key(path: str) -> str:
        return re.sub(r"\{[^{}]*\}", "{}", path)

    clients = defaultdict(list)
    for row in read_csv(INVENTORY / "frontend_api_calls.csv"):
        clients[(row["method"], route_key(row["route"]))].append(
            f'{row["path"]}:{row["line"]}#{row["owner"]}'
        )
    for route in routes:
        route["frontend_callsite_candidates"] = json.dumps(
            clients.get((route["method"], route_key(route["route"])), []),
        )
    write_csv(INVENTORY / "api_routes.csv", " ".join(routes[0]), routes)


def write_matrix(routes: list[dict], tools: list[dict], settings: list[dict], resources: list[dict]) -> None:
    matrix = read_csv(INVENTORY / "SOURCE_CHANGE_MATRIX.csv")
    fields = tuple(matrix[0])
    groups = (
        (routes, "community", lambda row: row["disposition"], lambda row: "DEFAULT KEEP",
         "Preserve the HTTP operation and its original consumers."),
        (read_csv(INVENTORY / "ui_components.csv"), "community", lambda row: row["disposition"],
         lambda row: "DEFAULT KEEP", "Preserve the Community UI surface."),
        (tools, "core", lambda row: "REMOVE" if row["destination"] == "FORMAL_REMOVAL" else "MODIFY",
         lambda row: row["authority"], "Apply the approved change to MCP exposure."),
        (settings, "core", lambda row: row["disposition"], lambda row: row["authority"],
         "Preserve or adapt the board setting as documented in GATE_MATRIX.csv."),
        (resources, "community", lambda row: row["disposition"], lambda row: row["authority"],
         "Retain source documentation with the approved MCP exposure change."),
    )
    for rows, edition, disposition, authority, justification in groups:
        for row in rows:
            matrix.append({
                "id": row["id"], "repository": row.get("repository", edition),
                "path": row.get("path") or row.get("origin_path")
                or (row["schema"].split(":")[1] if row["id"].startswith("gate_contract:")
                    else "src/okto_pulse/core/models/schemas.py"),
                "symbol": row.get("symbol") or row.get("handler") or row.get("old_tool") or row["setting"],
                "disposition": disposition(row), "authority": authority(row), "justification": justification,
            })
    ids = {row["id"] for row in matrix}
    if len(ids) != len(matrix):
        raise ValueError("Duplicate surface in change matrix")
    order = sorted(matrix, key=lambda row: row["id"])
    write_csv(ROOT / "CHANGE_MATRIX.csv", " ".join(fields), order)
    write_json(INVENTORY / "feature-preservation-coverage.json", {
        "total_inventory": len(ids),
        "status": "PENDING acceptance evidence",
        "dispositions": {
            disposition: sum(row["disposition"] == disposition for row in order)
            for disposition in ("KEEP", "MODIFY", "REMOVE", "UNDECIDED_BLOCKING")
        },
        "surfaces": {row["id"]: {"disposition": row["disposition"], "evidence": []} for row in order},
    })


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    args = parser.parse_args()
    routes = read_csv(INVENTORY / "api_routes.csv")
    bind_api_clients(routes)
    tools = crosswalk(routes)
    schemas = read_json(INVENTORY / "baseline-openapi.json")["components"]["schemas"]
    settings = board_settings_matrix(schemas, args.snapshots)
    write_matrix(routes, tools, settings, resource_inventory())
    print(f"{len(tools)} MCP tools and {len(settings)} board settings and gate contracts classified")


if __name__ == "__main__":
    main()
