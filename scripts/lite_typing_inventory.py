"""Find module-level Python typing contracts without importing product modules."""

from __future__ import annotations

import ast
from copy import deepcopy
from importlib.util import resolve_name

from lite_pydantic_inventory import module_name, qualified_name


TYPING_NAMES = {
    "TypedDict": "typed_dict",
    "NamedTuple": "named_tuple",
    "Protocol": "protocol",
    "NewType": "new_type",
    "TypeAlias": "type_alias",
    "TypeAliasType": "type_alias",
}
CONSTRUCTS = {
    f"{package}.{name}": kind
    for package in ("typing", "typing_extensions")
    for name, kind in TYPING_NAMES.items()
} | {"collections.namedtuple": "named_tuple"}
TYPING_KINDS = frozenset(TYPING_NAMES.values())
Declaration = ast.ClassDef | ast.Assign | ast.AnnAssign
OPTIONAL_PORT_PARAMETERS = {
    "domain:core:src/okto_pulse/core/kg/interfaces/graph_query_execution.py#GraphQueryExecution":
        ("scope", "existing_only"),
    "domain:core:src/okto_pulse/core/ports/application_services.py#ApplicationServiceCatalog":
        ("propagate_effective_resources_to_spec", "native_knowledge"),
}


def optional_port_extension(identity: str, original: ast.ClassDef) -> ast.ClassDef:
    """Construct the exact authorized signature delta for a pinned protocol."""
    method_name, parameter = OPTIONAL_PORT_PARAMETERS[identity]
    expected = deepcopy(original)
    method, = [item for item in expected.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
               and item.name == method_name]
    method.args.kwonlyargs.append(ast.arg(arg=parameter, annotation=ast.Name(id="bool", ctx=ast.Load())))
    method.args.kw_defaults.append(ast.Constant(value=False))
    if parameter == "existing_only":
        docstring = method.body[0].value
        anchor = "        Callers must drain the owned worker"
        if docstring.value.count(anchor) != 1:
            raise ValueError("Pinned graph scope docstring changed")
        explanation = "        An existing-only query may read a prepared graph without creating one.\n"
        docstring.value = docstring.value.replace(anchor, explanation + anchor)
    return expected


def scan_typing_contracts(
    sources: dict[tuple[str, str], bytes],
) -> dict[tuple[str, str], dict[str, tuple[str, Declaration]]]:
    """Resolve imported names, registered factories and TypedDict inheritance."""
    modules = {}
    bindings: dict[str, dict[str, str]] = {}
    for origin, source in sources.items():
        name, package = module_name(origin[1])
        module = ast.parse(source, filename=origin[1])
        modules[origin] = name, module
        lookup = bindings.setdefault(name, {})
        for node in module.body:
            if isinstance(node, ast.Import):
                for item in node.names:
                    first = item.name.partition(".")[0]
                    lookup[item.asname or first] = item.name if item.asname else first
            elif isinstance(node, ast.ImportFrom):
                owner = resolve_name("." * node.level + (node.module or ""), package)
                for item in node.names:
                    if item.name != "*":
                        lookup[item.asname or item.name] = f"{owner}.{item.name}"
            elif isinstance(node, ast.ClassDef):
                lookup[node.name] = f"{name}.{node.name}"

    def resolve(module: str, node: ast.expr) -> str:
        name = qualified_name(node)
        if name is None:
            return ""
        first, dot, rest = name.partition(".")
        qualified = bindings[module].get(first, f"{module}.{first}") + dot + rest
        seen = set()
        while qualified not in CONSTRUCTS and qualified not in seen:
            seen.add(qualified)
            owner, _, symbol = qualified.rpartition(".")
            binding = bindings.get(owner, {}).get(symbol)
            if binding is None:
                break
            qualified = binding
        return qualified

    result: dict[tuple[str, str], dict[str, tuple[str, Declaration]]] = {}
    class_bases = {}
    typed_dicts = set()
    for origin, (module, parsed) in modules.items():
        for node in parsed.body:
            if isinstance(node, ast.ClassDef):
                parents = [resolve(module, base) for base in node.bases]
                kind = next((CONSTRUCTS[parent] for parent in parents if parent in CONSTRUCTS), None)
                if kind is not None:
                    result.setdefault(origin, {})[node.name] = kind, node
                    if kind == "typed_dict":
                        typed_dicts.add(f"{module}.{node.name}")
                class_bases[f"{module}.{node.name}"] = origin, node, set(parents)
                continue
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            if isinstance(node, ast.AnnAssign) and CONSTRUCTS.get(resolve(module, node.annotation)) == "type_alias":
                kind = "type_alias"
            elif isinstance(node.value, ast.Call):
                kind = CONSTRUCTS.get(resolve(module, node.value.func))
            else:
                kind = None
            if kind is not None:
                targets = node.targets if isinstance(node, ast.Assign) else (node.target,)
                for target in targets:
                    if isinstance(target, ast.Name):
                        result.setdefault(origin, {})[target.id] = kind, node
                        if kind == "typed_dict":
                            typed_dicts.add(f"{module}.{target.id}")

    while True:
        derived = {
            identity for identity, (_, _, parents) in class_bases.items()
            if parents & typed_dicts and identity not in typed_dicts
        }
        if not derived:
            break
        for identity in derived:
            origin, node, _ = class_bases[identity]
            result.setdefault(origin, {})[node.name] = "typed_dict", node
        typed_dicts.update(derived)
    return result
