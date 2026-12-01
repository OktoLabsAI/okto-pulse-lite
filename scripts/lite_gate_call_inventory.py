"""Trace pinned gate candidates through statically named calls and interfaces."""

import ast
from collections import Counter, defaultdict, deque
import csv
from dataclasses import dataclass
import json

from lite_baseline_inventory import BASELINES, FUNCTIONS, tree_files
from lite_baseline_rest_handlers import REPORT as REST_BINDINGS, imports, reference
from lite_delivery_readiness_inventory import REPORT as DELIVERY_REVIEW
from lite_resource_gate_inventory import REPORT as RESOURCE_REVIEW
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-gate-candidate-call-paths.json"
SCOPES = (*FUNCTIONS, ast.ClassDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
PROTOCOLS = {"typing.Protocol", "typing_extensions.Protocol"}
VALIDATORS = {"pydantic.field_validator", "pydantic.model_validator", "pydantic.validator", "pydantic.root_validator"}
DIRECT_ROLES = ("gate_contracts", "rest_routes", "mcp_tools")


@dataclass(frozen=True)
class Declaration:
    edition: str
    path: str
    module: str
    symbol: str
    node: ast.FunctionDef | ast.AsyncFunctionDef
    owner: ast.ClassDef | None = None

    def location(self):
        return {"edition": self.edition, "path": self.path, "symbol": self.symbol, "line": self.node.lineno}


def module_name(path):
    return path.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def walk_scope(nodes):
    stack = list(reversed(nodes))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, SCOPES):
            stack.extend(reversed(list(ast.iter_child_nodes(node))))


def bound_names(nodes):
    names = set()
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (*FUNCTIONS, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(item.asname or item.name.split(".")[0] for item in node.names)
    return names


def module_bindings(statements, module, package):
    known = defaultdict(list)
    blocked = set()
    for statement in statements:
        if isinstance(statement, (*FUNCTIONS, ast.ClassDef)):
            known[statement.name].append(f"{module}.{statement.name}")
        elif isinstance(statement, (ast.Import, ast.ImportFrom)):
            for name, target in imports([statement], package).items():
                known[name].append(target)
        else:
            blocked.update(bound_names(walk_scope([statement])))
    return {name: options[0] for name, options in known.items() if len(options) == 1 and name not in blocked}


def pinned_declarations():
    files = {
        (edition, path): oid
        for edition, pin in BASELINES.items()
        for path, (_, oid, _) in tree_files(pin[1]).items()
        if path.startswith(f"src/okto_pulse/{edition}/") and path.endswith(".py")
    }
    contents = read_blobs(set(files.values()))
    bindings = {}
    definitions = defaultdict(list)
    for (edition, path), oid in sorted(files.items()):
        module = module_name(path)
        statements = ast.parse(contents[oid], filename=path).body
        package = module if path.endswith("/__init__.py") else module.rpartition(".")[0]
        bindings[module] = module_bindings(statements, module, package)
        for node in statements:
            if isinstance(node, FUNCTIONS):
                definitions[f"{module}.{node.name}"].append(Declaration(edition, path, module, node.name, node))
            elif isinstance(node, ast.ClassDef):
                class_rebindings = bound_names(walk_scope(
                    [statement for statement in node.body if not isinstance(statement, FUNCTIONS)]
                ))
                for method in node.body:
                    if isinstance(method, FUNCTIONS) and method.name not in class_rebindings:
                        symbol = f"{node.name}.{method.name}"
                        definitions[f"{module}.{symbol}"].append(Declaration(edition, path, module, symbol, method, node))
    unique = {}
    for name, rows in definitions.items():
        if len(rows) != 1:
            continue
        row = rows[0]
        first = row.symbol.split(".", 1)[0]
        if bindings[row.module].get(first) == f"{row.module}.{first}":
            unique[name] = row
    return unique, bindings


def qualified_name(spelling, bindings):
    base, dot, suffix = spelling.partition(".")
    return bindings[base] + (dot + suffix if dot else "") if base in bindings else None


def resolve_call(target, declarations, modules):
    seen = set()
    while target and target not in seen:
        if target in declarations:
            return target
        seen.add(target)
        prefix = target
        while prefix:
            prefix = prefix.rpartition(".")[0]
            if prefix in modules:
                break
        if not prefix:
            return None
        target = qualified_name(target[len(prefix) + 1:], modules[prefix])
    return None


def named_calls(declaration, declarations, modules):
    node = declaration.node
    scope = list(walk_scope(node.body))
    reassigned = bound_names(scope)
    positionals = node.args.posonlyargs + node.args.args
    arguments = {arg.arg for arg in positionals + node.args.kwonlyargs}
    arguments.update(arg.arg for arg in (node.args.vararg, node.args.kwarg) if arg)
    shadowed = reassigned | arguments
    owner = declaration.owner
    receiver = positionals[0].arg if owner and positionals and positionals[0].arg in {"self", "cls"} else None
    if receiver in reassigned or any(reference(d) == "staticmethod" for d in node.decorator_list):
        receiver = None
    edges = {}
    for call in scope:
        if not isinstance(call, ast.Call) or not (spelling := reference(call.func)):
            continue
        base, dot, suffix = spelling.partition(".")
        if receiver and base == receiver and dot:
            target = f"{declaration.module}.{owner.name}.{suffix}"
        else:
            target = qualified_name(spelling, modules[declaration.module]) if base not in shadowed else None
        resolved = resolve_call(target, declarations, modules)
        if resolved and resolved != f"{declaration.module}.{declaration.symbol}":
            edges[resolved] = min(edges.get(resolved, call.lineno), call.lineno)
    return edges


def structural_role(declaration, bindings):
    node = declaration.node
    decorators = {name for decorator in node.decorator_list if (name := reference(decorator))}
    if any(qualified_name(name, bindings) in VALIDATORS for name in decorators):
        return "pydantic_validator"
    if declaration.owner and any(
        qualified_name(name, bindings) in PROTOCOLS
        for base in declaration.owner.bases
        if (name := reference(base.value if isinstance(base, ast.Subscript) else base))
    ):
        body = node.body
        if ast.get_docstring(node) is not None:
            body = body[1:]
        if len(body) == 1 and (
            isinstance(body[0], ast.Pass)
            or isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and body[0].value.value is Ellipsis
        ):
            return "protocol_method"
    return None


def source_roots(root, source_report, declarations):
    roots = {"gate": [], "rest": [], "mcp": []}

    def add(kind, identity, path, symbol, line):
        name = f"{module_name(path)}.{symbol}"
        declaration = declarations.get(name)
        if declaration and declaration.path == path and line in {
            declaration.node.lineno, *(item.lineno for item in declaration.node.decorator_list),
        }:
            roots[kind].append((identity, name))

    for identity, contract in source_report["normalized_contracts"].items():
        for anchor in contract["services"]:
            if "declaration" in anchor:
                add("gate", identity, anchor["reference"].split(":")[1], anchor["declaration"], anchor["declaration_line"])
    for identity, route in json.loads((root / REST_BINDINGS).read_bytes())["routes"].items():
        source = route["source"]
        add("rest", identity, source["path"], source["symbol"], source["line"])
    with (root / "inventory/mcp_tools.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            add("mcp", row["id"], row["path"], row["handler"], int(row["line"]))
    return roots


def shortest_paths(roots, edges):
    visited = {}
    queue = deque()
    for identity, name in sorted(roots):
        if name not in visited:
            queue.append(name)
            visited[name] = (identity, None, None)
    while queue:
        caller = queue.popleft()
        identity = visited[caller][0]
        for callee, line in sorted(edges[caller].items()):
            if callee not in visited:
                visited[callee] = (identity, caller, line)
                queue.append(callee)
    return visited


def call_path(name, visited, declarations):
    if name not in visited:
        return None
    anchor, caller, line = visited[name]
    steps = []
    while caller:
        steps.append({**declarations[caller].location(), "call_line": line})
        _, caller, line = visited[caller]
    return {"anchor": anchor, "steps": list(reversed(steps))} if steps else None


def gate_candidate_call_paths(root, candidates, bindings, source_report):
    declarations, modules = pinned_declarations()
    edges = {name: named_calls(row, declarations, modules) for name, row in declarations.items()}
    roots = source_roots(root, source_report, declarations)
    paths = {kind: shortest_paths(records, edges) for kind, records in roots.items()}
    previously_reviewed = {
        key for report in (RESOURCE_REVIEW, DELIVERY_REVIEW)
        for key in json.loads((root / report).read_bytes())["semantics"]["declarations"]
    }
    remaining = {
        key: row for key, row in candidates.items()
        if key not in previously_reviewed and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)
    }
    reviewed = {}
    for identity, row in sorted(remaining.items()):
        name = f"{module_name(row['path'])}.{row['symbol'].partition('@')[0]}"
        declaration = declarations.get(name)
        if not declaration or declaration.node.lineno != int(row["line"]):
            continue
        role = structural_role(declaration, modules[declaration.module])
        witnesses = {kind: witness for kind, visited in paths.items()
                     if (witness := call_path(name, visited, declarations))}
        if witnesses or role:
            reviewed[identity] = {
                "git_blob": bindings["candidates"][identity]["git_blob"],
                "structural_role": role, "call_paths": witnesses,
            }
    return {
        "scope": "Named calls and structural roles in the pinned Python trees. Paths record the calling source and line for each step. The analysis covers uniquely named declarations and statically resolvable imports.",
        "baseline_commits": source_report["baseline_commits"],
        "counts": {"previously_without_direct_binding_or_module_review": len(remaining),
                   "added": len(reviewed), "with_call_path": sum(bool(row["call_paths"]) for row in reviewed.values()),
                   "structural_roles": dict(sorted(Counter(
                       row["structural_role"] for row in reviewed.values() if row["structural_role"]
                   ).items())), "remaining": len(remaining) - len(reviewed)},
        "candidates": reviewed,
    }


def verify_gate_candidate_call_paths(root, candidates, bindings, source_report, entries):
    replay = gate_candidate_call_paths(root, candidates, bindings, source_report)
    if json.loads((root / REPORT).read_bytes()) != replay:
        raise ValueError("Gate candidate call paths differ from the pinned declarations")
    if {key for key, entry in entries.items() if REPORT in entry["evidence"]} != replay["candidates"].keys():
        raise ValueError("Gate candidate call paths have missing or unrelated inventory links")
    return replay["counts"]
