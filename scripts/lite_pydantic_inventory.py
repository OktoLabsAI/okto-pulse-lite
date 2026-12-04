"""Find module-level Pydantic model declarations in the pinned source trees."""

from __future__ import annotations

import ast
from hashlib import sha256
from importlib.util import resolve_name
import json
from pathlib import PurePosixPath


MODEL_BASES = frozenset({
    "pydantic.BaseModel", "pydantic.main.BaseModel",
    "pydantic.RootModel", "pydantic.root_model.RootModel",
    "pydantic.v1.BaseModel", "pydantic.v1.main.BaseModel",
    "pydantic.generics.GenericModel", "pydantic.v1.generics.GenericModel",
    "pydantic_settings.BaseSettings", "pydantic_settings.main.BaseSettings",
})
MODEL_FACTORIES = frozenset({"pydantic.create_model", "pydantic.main.create_model"})
ModelDeclaration = ast.ClassDef | ast.Assign | ast.AnnAssign


def qualified_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = qualified_name(node.value)
        return f"{owner}.{node.attr}" if owner else None
    if isinstance(node, ast.Subscript):
        return qualified_name(node.value)
    return None


def module_name(path: str) -> tuple[str, str]:
    relative = PurePosixPath(path).relative_to("src").with_suffix("")
    parts = relative.parts
    package = ".".join(parts[:-1])
    return (package if parts[-1] == "__init__" else ".".join(parts), package)


def scan_pydantic_models(sources: dict[tuple[str, str], bytes]) -> dict[tuple[str, str], dict[str, ModelDeclaration]]:
    """Follow named bases, re-exports and module-level factory calls without importing the application."""
    bindings: dict[str, dict[str, str]] = {}
    declarations = {}
    modules = {}
    for origin, source in sources.items():
        edition, path = origin
        name, package = module_name(path)
        module = ast.parse(source, filename=f"{edition}:{path}")
        modules[origin] = (name, module)
        lookup = bindings.setdefault(name, {})
        for node in module.body:
            if isinstance(node, ast.Import):
                for imported in node.names:
                    first = imported.name.partition(".")[0]
                    lookup[imported.asname or first] = imported.name if imported.asname else first
            elif isinstance(node, ast.ImportFrom):
                owner = resolve_name("." * node.level + (node.module or ""), package)
                for imported in node.names:
                    if imported.name != "*":
                        lookup[imported.asname or imported.name] = f"{owner}.{imported.name}"
            elif isinstance(node, ast.ClassDef):
                identity = f"{name}.{node.name}"
                lookup[node.name] = identity
                declarations[identity] = (origin, name, node)

    def resolve_export(qualified: str) -> str:
        seen = set()
        while qualified not in seen:
            if qualified in declarations or qualified in MODEL_BASES or qualified in MODEL_FACTORIES:
                return qualified
            seen.add(qualified)
            owner, _, symbol = qualified.rpartition(".")
            exported = bindings.get(owner, {}).get(symbol)
            if exported is None:
                break
            qualified = exported
        return qualified

    def resolve_base(module: str, node: ast.expr) -> str | None:
        name = qualified_name(node)
        if name is None:
            return None
        first, separator, rest = name.partition(".")
        bound = bindings[module].get(first, f"{module}.{first}")
        return resolve_export(bound + separator + rest)

    bases = {
        identity: {resolve_base(module, base) for base in node.bases}
        for identity, (_, module, node) in declarations.items()
    }
    models = set(MODEL_BASES)
    while True:
        derived = {identity for identity, parents in bases.items() if parents & models} - models
        if not derived:
            break
        models.update(derived)
    result: dict[tuple[str, str], dict[str, ModelDeclaration]] = {}
    for identity, (origin, _, node) in declarations.items():
        if identity in models:
            result.setdefault(origin, {})[node.name] = node
    for origin, (module, parsed) in modules.items():
        factories = {
            f"{module}.{node.name}"
            for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for statement in node.body if isinstance(statement, ast.Return) and isinstance(statement.value, ast.Call)
            if resolve_base(module, statement.value.func) in MODEL_FACTORIES
        }
        for node in parsed.body:
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or not isinstance(node.value, ast.Call):
                continue
            if resolve_base(module, node.value.func) not in factories | MODEL_FACTORIES:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    result.setdefault(origin, {})[target.id] = node
    return result


def compare_openapi_models(baseline: dict, candidate: dict, symbols: set[str]) -> dict:
    """Record the installed schema delta for named declarations that reach OpenAPI."""
    old = baseline["components"]["schemas"]
    new = candidate["components"]["schemas"]
    observations = {}
    for name in sorted(symbols):
        before, after = old.get(name), new.get(name)
        properties_before = (before or {}).get("properties", {})
        properties_after = (after or {}).get("properties", {})
        observations[name] = {
            "tag_sha256": sha256(json.dumps(before, sort_keys=True).encode()).hexdigest() if before is not None else None,
            "lite_sha256": sha256(json.dumps(after, sort_keys=True).encode()).hexdigest() if after is not None else None,
            "properties_added": sorted(properties_after.keys() - properties_before.keys()),
            "properties_removed": sorted(properties_before.keys() - properties_after.keys()),
            "properties_changed": sorted(
                key for key in properties_before.keys() & properties_after.keys()
                if properties_before[key] != properties_after[key]
            ),
        }
    return observations
