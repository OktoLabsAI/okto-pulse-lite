"""Bind the measured baseline REST registrations to their pinned handler source."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
import csv
from importlib.util import resolve_name
import json
from pathlib import Path
import re

from lite_baseline_inventory import BASELINES, ROOT, git, tree_files, write_json


REPORT = Path("inventory/baseline-rest-handler-bindings.json")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
SUBJECTS = {"ideations": "ideation", "refinements": "refinement", "specs": "spec"}
SERVICE_PREFIXES = ("okto_pulse.core.application.use_cases.", "okto_pulse.core.services.",
                    "okto_pulse.community.services.", "uow.")


def frontend_consumers_by_operation(dependencies: dict) -> dict[str, list[str]]:
    consumers = defaultdict(list)
    for declaration, binding in dependencies.items():
        for operation in binding["operations"]:
            consumers[operation].append(declaration)
    return {operation: sorted(owners) for operation, owners in consumers.items()}


def handler_inventory_fields(identity: str, bindings: dict) -> dict[str, str]:
    binding = bindings["routes"].get(identity)
    targets = set()
    if binding:
        pending = [entry["target"] for entry in binding["project_calls"]]
        while pending:
            target = pending.pop()
            if target not in targets:
                targets.add(target)
                helper = bindings["local_helpers"].get(target)
                if helper:
                    pending.extend(entry["target"] for entry in helper["project_calls"])
    pointer = identity.replace("~", "~0").replace("/", "~1")
    return {
        "handler_binding": f"{REPORT.name}#/routes/{pointer}" if binding else "",
        "declared_success_statuses": json.dumps(binding["success_statuses"] if binding else []),
        "success_status_basis": binding["success_status_basis"] if binding else "unpublished_framework_route",
        "source_service_references": json.dumps(sorted(target for target in targets if target.startswith(SERVICE_PREFIXES))),
        "inline_http_exception_statuses": json.dumps(sorted({
            entry["status"] for entry in binding["explicit_http_exception_statuses"]
        }) if binding else []),
    }


def reference(node: ast.AST) -> str | None:
    """Return a syntactic name, including a directly constructed receiver."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = reference(node.value)
        return f"{owner}.{node.attr}" if owner else None
    if isinstance(node, ast.Call):
        return reference(node.func)
    return None


def render_string(node: ast.AST | None, variables: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for item in node.values:
            if isinstance(item, ast.FormattedValue) and item.conversion == -1 and item.format_spec is None:
                part = variables.get(reference(item.value) or "")
            else:
                part = render_string(item, variables)
            if part is None:
                return None
            parts.append(part)
        return "".join(parts)
    return None


def methods_for(call: ast.Call) -> list[str]:
    methods = next((item.value for item in call.keywords if item.arg == "methods"), None)
    if isinstance(methods, (ast.List, ast.Tuple)):
        return [item.value for item in methods.elts if isinstance(item, ast.Constant) and isinstance(item.value, str)]
    return []


def decorated_registration(row: dict, declaration: ast.FunctionDef | ast.AsyncFunctionDef) -> dict:
    matches = []
    for decorator in declaration.decorator_list:
        if not isinstance(decorator, ast.Call) or not decorator.args:
            continue
        name = (reference(decorator.func) or "").rsplit(".", 1)[-1]
        route = render_string(decorator.args[0], {})
        if route is not None and row["route"].endswith(route) and (
            name == row["method"].lower() or name == "api_route" and row["method"] in methods_for(decorator)
        ):
            matches.append({"kind": "decorator", "registration_line": decorator.lineno, "source_route": route})
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous route decorator for {row['id']}")
    return matches[0]


def generated_registration(row: dict, declaration: ast.AST, factory: ast.AST) -> dict:
    subject = SUBJECTS.get(row["route"].split("/")[3])
    if subject is None or not isinstance(factory, FUNCTIONS) or factory.name not in {
        "_subject_routes", "_register_subject_routes",
    }:
        raise ValueError(f"Unknown generated handler: {row['id']}")
    variables = {"subject_type.value": subject}
    generated_names = {}
    registrations = []
    for node in factory.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            value = render_string(node.value, variables)
            if isinstance(target, ast.Name) and value is not None:
                variables[target.id] = value
            elif isinstance(target, ast.Attribute) and target.attr == "__name__" and isinstance(target.value, ast.Name):
                generated_names[target.value.id] = value
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        name = reference(call.func)
        if not name or not name.endswith(".add_api_route") or len(call.args) < 2:
            continue
        route = render_string(call.args[0], variables)
        if (reference(call.args[1]) == declaration.name
                and route == row["route"].removeprefix("/api/v1")
                and row["method"] in methods_for(call)):
            registrations.append({"kind": "factory", "factory": factory.name, "subject_type": subject,
                                  "registration_line": call.lineno, "source_route": route})
    if generated_names.get(declaration.name) != row["handler"] or len(registrations) != 1:
        raise ValueError(f"Generated handler name or registration cannot be reconstructed: {row['id']}")
    return registrations[0]


def imports(statements: list[ast.stmt], package: str) -> dict[str, str]:
    result = {}
    for node in statements:
        if isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            result.update({item.asname or item.name: f"{module}.{item.name}" for item in node.names if item.name != "*"})
        elif isinstance(node, ast.Import):
            for item in node.names:
                base = item.name.split(".", 1)[0]
                result[item.asname or base] = item.name if item.asname else base
    return result


def qualify(name: str, bindings: dict[str, str]) -> str | None:
    base, dot, suffix = name.partition(".")
    if base in bindings:
        return bindings[base] + (dot + suffix if dot else "")
    if base == "uow" and suffix:
        return name
    return None


def status_code(node: ast.AST | None, bindings: dict[str, str]) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    name = reference(node) if node else None
    target = qualify(name, bindings) if name else None
    if target:
        match = re.fullmatch(r"(?:fastapi|starlette)\.status\.HTTP_(\d{3})_[A-Z0-9_]+", target)
        if match:
            return int(match[1])
    return None


def handler_calls(declaration: ast.FunctionDef | ast.AsyncFunctionDef,
                  module: ast.Module, module_name: str) -> dict:
    package = module_name.rsplit(".", 1)[0]
    bindings = imports(module.body, package)
    bindings.update({node.name: f"{module_name}.{node.name}"
                     for node in module.body if isinstance(node, (*FUNCTIONS, ast.ClassDef))})
    arguments = declaration.args
    shadowed = {arg.arg for arg in arguments.posonlyargs + arguments.args + arguments.kwonlyargs}
    shadowed.update(arg.arg for arg in (arguments.vararg, arguments.kwarg) if arg)
    nodes = [node for item in declaration.body for node in ast.walk(item)]
    shadowed.update(node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store))
    bindings = {key: value for key, value in bindings.items() if key not in shadowed}
    bindings.update({key: value for key, value in imports(declaration.body, package).items() if key not in shadowed})
    calls = set()
    failures = set()
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        spelling = reference(node.func)
        target = qualify(spelling, bindings) if spelling else None
        if target and target.startswith(("okto_pulse.", "uow.")):
            calls.add((node.lineno, target))
        if target in {"fastapi.HTTPException", "fastapi.exceptions.HTTPException",
                      "starlette.exceptions.HTTPException"}:
            status = next((item.value for item in node.keywords if item.arg == "status_code"), None)
            if status is None and node.args:
                status = node.args[0]
            code = status_code(status, bindings)
            if code is not None:
                failures.add((node.lineno, code))
    return {
        "project_calls": [{"line": line, "target": target} for line, target in sorted(calls)],
        "explicit_http_exception_statuses": [{"line": line, "status": code} for line, code in sorted(failures)],
    }


def local_helpers(modules: dict[str, ast.Module], rows: dict[str, dict]) -> dict:
    definitions = {}
    for path, module in modules.items():
        name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        for node in module.body:
            if isinstance(node, FUNCTIONS):
                definitions[f"{name}.{node.name}"] = (path, name, module, node)
    pending = {entry["target"] for row in rows.values() for entry in row["project_calls"]} & definitions.keys()
    found = {}
    while pending:
        target = pending.pop()
        if target in found:
            continue
        path, module_name, module, node = definitions[target]
        calls = handler_calls(node, module, module_name)
        found[target] = {"path": path, "line": node.lineno, **calls}
        pending.update(entry["target"] for entry in calls["project_calls"] if entry["target"] in definitions)
    return dict(sorted(found.items()))


def build(routes: dict[str, dict], openapi: dict, commit: str) -> dict:
    if commit != BASELINES["community"][1]:
        raise ValueError("REST handler census requires the pinned Community tag")
    files = tree_files(commit)
    modules: dict[str, ast.Module] = {}
    counts: Counter[str] = Counter()
    rows = {}
    for identity, row in sorted(routes.items()):
        if row["repository"] != "community":
            continue
        path, line = row["path"], int(row["line"])
        if path not in modules:
            modules[path] = ast.parse(git("show", f"{commit}:{path}"), filename=path)
        module = modules[path]
        definitions = [node for node in ast.walk(module) if isinstance(node, FUNCTIONS)
                       and line == min([node.lineno, *(item.lineno for item in node.decorator_list)])]
        if len(definitions) != 1:
            raise ValueError(f"Missing or ambiguous handler source for {identity}")
        definition, = definitions
        if definition.name == row["handler"]:
            registration = decorated_registration(row, definition)
        else:
            factories = [node for node in module.body if isinstance(node, FUNCTIONS) and definition in node.body]
            if len(factories) != 1:
                raise ValueError(f"Missing handler factory for {identity}")
            registration = generated_registration(row, definition, factories[0])
        counts[registration["kind"]] += 1
        operation = openapi["paths"].get(row["openapi_path"], {}).get(row["method"].lower())
        if operation is not None:
            success = sorted(int(code) for code in operation["responses"] if code.isdecimal() and 200 <= int(code) < 400)
            status_basis = "openapi"
        else:
            success = [int(row["status"])] if row["status"].isdecimal() else []
            status_basis = "registered_status"
        if not success:
            raise ValueError(f"No declared successful response for {identity}")
        module_name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        checks = handler_calls(definition, module, module_name)
        counts["registrations_with_project_calls"] += bool(checks["project_calls"])
        counts["registrations_with_inline_http_exception_statuses"] += bool(checks["explicit_http_exception_statuses"])
        rows[identity] = {
            "source": {"path": path, "git_blob": files[path][1], "symbol": definition.name, "line": definition.lineno},
            "registration": registration,
            "success_statuses": success,
            "success_status_basis": status_basis,
            **checks,
        }
    helpers = local_helpers(modules, rows)
    return {
        "baseline_commit": commit,
        "scope": "Pinned application handlers, declared success statuses and directly spelled source calls. The same route IDs carry registered dependencies in api_routes.csv.",
        "counts": {"registrations": len(rows), "source_modules": len(modules),
                   "local_helpers": len(helpers), **dict(sorted(counts.items()))},
        "routes": rows,
        "local_helpers": helpers,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / REPORT)
    args = parser.parse_args()
    inventory = ROOT / "inventory"
    with (inventory / "api_routes.csv").open(encoding="utf-8", newline="") as stream:
        rows = {row["id"]: row for row in csv.DictReader(stream)}
    openapi = json.loads((inventory / "baseline-openapi.json").read_bytes())
    result = build(rows, openapi, BASELINES["community"][1])
    write_json(args.output, result)
    print(json.dumps(result["counts"]))


if __name__ == "__main__":
    main()
