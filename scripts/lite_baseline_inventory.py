"""Generate the R5 source census from the two pinned upstream Git trees."""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tomllib

from lite_pydantic_inventory import ModelDeclaration, scan_pydantic_models
from lite_typing_inventory import Declaration, scan_typing_contracts


ROOT = Path(__file__).resolve().parents[1]
BASELINES = {
    "core": (
        "okto-pulse-core",
        "58d9f64b18e46951eb86aecd2df38d7c6c5a99f5",
        "f6b6b93c9809271aa3b4970cabcaf1e3962be857",
    ),
    "community": (
        "okto-pulse",
        "d2bfa4d235dfc4e522fcb94588fe9640c2795cad",
        "57b9a204414dbbaf015e63895bf7bdad27fb12ef",
    ),
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def write_csv(path: Path, fields: str, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields.split(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class Inventory:
    def __init__(self) -> None:
        self.surfaces: dict[str, list[dict]] = {}

    def add(self, surface: str, repo: str, path: str, symbol: str = "", **details: object) -> None:
        key = f"{surface}:{repo}:{path}"
        if symbol:
            key += f"#{symbol}"
        self.surfaces.setdefault(surface, []).append({
            "id": key, "repository": repo, "path": path, "symbol": symbol,
            "disposition": "KEEP", **details,
        })

    def write(self, directory: Path) -> None:
        entries = [row for rows in self.surfaces.values() for row in rows]
        ids = {row["id"] for row in entries}
        if len(ids) != len(entries):
            duplicates = Counter(row["id"] for row in entries)
            raise ValueError([key for key, count in duplicates.items() if count > 1])
        for surface, rows in self.surfaces.items():
            write_csv(directory / f"{surface}.csv", " ".join(rows[0]), rows)
        matrix = [
            {field: row[field] for field in ("id", "repository", "path", "symbol", "disposition")}
            | {"authority": "DEFAULT KEEP", "justification": "Baseline preservation"}
            for row in sorted(entries, key=lambda row: row["id"])
        ]
        write_csv(
            directory / "SOURCE_CHANGE_MATRIX.csv",
            "id repository path symbol disposition authority justification", matrix,
        )
        write_json(directory / "source-census.json", {
            "counts": {name: len(rows) for name, rows in sorted(self.surfaces.items())},
            "total": len(ids),
            "dispositions": dict(Counter(row["disposition"] for row in entries)),
        })


def tree_files(ref: str) -> dict[str, tuple[str, str, int]]:
    files = {}
    for entry in git("ls-tree", "-rlz", ref).split(b"\0"):
        if not entry:
            continue
        metadata, path = entry.decode("utf-8").split("\t", 1)
        mode, kind, blob, size = metadata.split()
        if kind != "blob":
            raise ValueError(f"Unexpected tree entry {kind}: {path}")
        files[path] = (mode, blob, int(size))
    return files


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
ENUM_TYPES = frozenset({"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag", "ReprEnum"})
REVIEW_TERMS = re.compile(
    r"gate|threshold|readiness|validation|attestation|receipt|separation|approval",
    re.IGNORECASE,
)
DOMAIN_TERMS = re.compile(
    r"relationship|relation_type|precedes|lifecycle|transition|migrat|constraint|status",
    re.IGNORECASE,
)


def expression(node: ast.AST | None) -> str:
    return ast.unparse(node) if node is not None else ""


def class_fields(node: ast.ClassDef) -> str:
    fields = {}
    for item in node.body:
        if isinstance(item, ast.AnnAssign):
            fields[expression(item.target)] = {
                "annotation": expression(item.annotation), "default": expression(item.value),
            }
        elif isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("_"):
                    fields[target.id] = {"default": expression(item.value)}
    return json.dumps(fields, ensure_ascii=False)


def enum_declarations(module: ast.Module) -> dict[str, ast.ClassDef | ast.Assign | ast.AnnAssign]:
    enum_names, enum_modules = set(), set()
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "enum":
            enum_names.update(alias.asname or alias.name for alias in node.names if alias.name in ENUM_TYPES)
        elif isinstance(node, ast.Import):
            enum_modules.update(alias.asname or alias.name for alias in node.names if alias.name == "enum")

    def refers_to_enum(node: ast.expr) -> bool:
        if isinstance(node, ast.Name):
            return node.id in enum_names
        return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in enum_modules and node.attr in ENUM_TYPES)

    declarations = {}
    for node in module.body:
        if isinstance(node, ast.ClassDef) and any(refers_to_enum(base) for base in node.bases):
            declarations[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            if isinstance(node.value, ast.Call) and refers_to_enum(node.value.func):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                declarations.update((target.id, node) for target in targets if isinstance(target, ast.Name))
    return declarations


def enum_inventory_fields(node: ast.ClassDef | ast.Assign | ast.AnnAssign) -> dict:
    if isinstance(node, ast.ClassDef):
        return {"kind": "enum", "bases": json.dumps([expression(base) for base in node.bases]),
                "fields": class_fields(node), "storage_table": ""}
    return {"kind": "enum_factory", "bases": "", "storage_table": "",
            "fields": json.dumps({"expression": expression(node.value)})}


def declared_storage_table(node: ast.ClassDef) -> str:
    for item in node.body:
        if not isinstance(item, (ast.Assign, ast.AnnAssign)):
            continue
        targets = item.targets if isinstance(item, ast.Assign) else [item.target]
        if any(isinstance(target, ast.Name) and target.id == "__tablename__" for target in targets):
            if isinstance(item.value, ast.Constant) and isinstance(item.value.value, str):
                return item.value.value
    return ""


def pydantic_inventory_fields(node: ModelDeclaration) -> dict:
    if isinstance(node, ast.ClassDef):
        return {"kind": "pydantic_model", "bases": json.dumps([expression(base) for base in node.bases]),
                "fields": class_fields(node), "storage_table": ""}
    return {"kind": "pydantic_factory", "bases": "", "storage_table": "",
            "fields": json.dumps({"expression": expression(node.value)})}


def dataclass_declarations(module: ast.Module) -> list[ast.ClassDef]:
    decorators = set()
    for node in module.body:
        if isinstance(node, ast.Import):
            decorators.update(f"{name.asname or name.name}.dataclass" for name in node.names if name.name == "dataclasses")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "dataclasses":
            decorators.update(name.asname or name.name for name in node.names if name.name == "dataclass")
    return [
        node for node in module.body if isinstance(node, ast.ClassDef)
        and any(expression(decorator.func if isinstance(decorator, ast.Call) else decorator) in decorators
                for decorator in node.decorator_list)
    ]


def dataclass_inventory_fields(node: ast.ClassDef) -> dict:
    return {"kind": "dataclass", "bases": json.dumps([expression(base) for base in node.bases]),
            "fields": class_fields(node), "storage_table": ""}


def typing_domain_symbol(name: str, node: Declaration) -> str:
    if isinstance(node, (ast.Assign, ast.AnnAssign)) and DOMAIN_TERMS.search(name):
        # Retain the existing identity of assignments already in the census.
        return f"{name}@{node.lineno}"
    return name


def typing_inventory_fields(kind: str, node: Declaration) -> dict:
    bases = ""
    if isinstance(node, ast.ClassDef):
        bases = json.dumps([expression(base) for base in node.bases])
        fields = {
            "attributes": json.loads(class_fields(node)),
            "class_options": [expression(keyword) for keyword in node.keywords],
            "decorators": [expression(decorator) for decorator in node.decorator_list],
            "methods": [{
                "name": item.name, "signature": expression(item.args), "returns": expression(item.returns),
                "async": isinstance(item, ast.AsyncFunctionDef),
                "decorators": [expression(decorator) for decorator in item.decorator_list],
            } for item in node.body if isinstance(item, FUNCTIONS)],
        }
    else:
        fields = {"expression": expression(node.value)}
        if isinstance(node, ast.AnnAssign):
            fields["annotation"] = expression(node.annotation)
    return {"kind": kind, "bases": bases, "fields": json.dumps(fields, ensure_ascii=False), "storage_table": ""}


def python_inventory(
    inventory: Inventory, repo: str, path: str, source: str, models: dict[str, ModelDeclaration] | None = None,
    typing_contracts: dict[str, tuple[str, Declaration]] | None = None,
) -> None:
    module = ast.parse(source, filename=path)
    parts = PurePosixPath(path).parts
    is_tests = parts[0] == "tests"
    is_product = parts[0] == "src"
    enums = enum_declarations(module) if is_product and "enum" in source else {}
    dataclasses = set(dataclass_declarations(module)) if is_product and "dataclass" in source else set()
    if models is None:
        models = {}
    if typing_contracts is None:
        typing_contracts = {}
    if is_product:
        imports = sorted({
            node.module or "." * node.level
            for node in ast.walk(module) if isinstance(node, ast.ImportFrom)
        } | {alias.name for node in ast.walk(module) if isinstance(node, ast.Import) for alias in node.names})
        layer = parts[3] if len(parts) > 4 else "composition"
        inventory.add("architecture", repo, path, layer=layer, imports=json.dumps(imports))

    declarations = [(node.name, node) for node in module.body if isinstance(node, (*FUNCTIONS, ast.ClassDef))]
    for owner in module.body:
        if isinstance(owner, ast.ClassDef):
            declarations.extend(
                (f"{owner.name}.{node.name}", node) for node in owner.body if isinstance(node, FUNCTIONS)
            )
    seen: set[str] = set()
    for name, node in declarations:
        if name in seen:
            name = f"{name}@{node.lineno}"
        seen.add(name)
        if is_tests and isinstance(node, FUNCTIONS) and node.name.startswith("test_"):
            inventory.add(
                "test_baseline", repo, path, name, line=node.lineno, runner="pytest",
                markers=json.dumps([expression(item) for item in node.decorator_list]),
            )
        if not is_product:
            continue
        if isinstance(node, ast.ClassDef):
            table = declared_storage_table(node)
            if enums.get(node.name) is node:
                inventory.add("domain", repo, path, name, line=node.lineno, **enum_inventory_fields(node))
            elif node.name in models and models[node.name].lineno == node.lineno:
                inventory.add("domain", repo, path, name, line=node.lineno, **pydantic_inventory_fields(node))
            elif node in dataclasses:
                inventory.add("domain", repo, path, name, line=node.lineno, **dataclass_inventory_fields(node))
            elif node.name in typing_contracts and typing_contracts[node.name][1].lineno == node.lineno:
                inventory.add("domain", repo, path, name, line=node.lineno,
                              **typing_inventory_fields(typing_contracts[node.name][0], node))
            elif table or layer in {"domain", "models", "kg"} or DOMAIN_TERMS.search(name):
                inventory.add(
                    "domain", repo, path, name, line=node.lineno,
                    kind="class", bases=json.dumps([expression(base) for base in node.bases]),
                    fields=class_fields(node), storage_table=table,
                )
        if isinstance(node, FUNCTIONS) and REVIEW_TERMS.search(name):
            inventory.add(
                "gate_candidates", repo, path, name, line=node.lineno,
                signature=expression(node.args), returns=expression(node.returns),
            )
        if isinstance(node, FUNCTIONS) and DOMAIN_TERMS.search(name):
            inventory.add(
                "domain", repo, path, name, line=node.lineno, kind="function",
                bases="", fields=json.dumps({"signature": expression(node.args), "returns": expression(node.returns)}),
                storage_table="",
            )
    if is_product:
        for node in module.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if not isinstance(target, ast.Name):
                        continue
                    if enums.get(target.id) is node:
                        inventory.add("domain", repo, path, target.id, line=node.lineno, **enum_inventory_fields(node))
                    elif target.id in models and models[target.id].lineno == node.lineno:
                        inventory.add("domain", repo, path, target.id, line=node.lineno, **pydantic_inventory_fields(node))
                    elif target.id in typing_contracts and typing_contracts[target.id][1].lineno == node.lineno:
                        inventory.add("domain", repo, path, typing_domain_symbol(target.id, node), line=node.lineno,
                                      **typing_inventory_fields(typing_contracts[target.id][0], node))
                    elif DOMAIN_TERMS.search(target.id):
                        inventory.add(
                            "domain", repo, path, f"{target.id}@{node.lineno}", line=node.lineno,
                            kind="assignment", bases="", fields=json.dumps({"expression": expression(node.value)}),
                            storage_table="",
                        )


RESOURCE_PATH = re.compile(
    r"resource|attachment|mockup|diagram|guideline|design.system|knowledge|frontend/public/",
    re.IGNORECASE,
)
JS_TEST = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$")


def is_python_source(path: str) -> bool:
    return path.startswith(("src/", "tests/")) and path.endswith(".py")


def python_file_blobs() -> dict[tuple[str, str], str]:
    return {
        (repo, path): blob
        for repo, (_, pin, _) in BASELINES.items()
        for path, (_, blob, _) in tree_files(pin).items()
        if is_python_source(path)
    }


def scan_tag(inventory: Inventory, repo: str, sources: dict, models: dict, typing_contracts: dict) -> dict:
    slug, expected_commit, expected_tree = BASELINES[repo]
    ref = f"refs/tags/upstream/{repo}/v0.4.3"
    commit = git("rev-parse", f"{ref}^{{commit}}").decode().strip()
    tree = git("rev-parse", f"{ref}^{{tree}}").decode().strip()
    if (commit, tree) != (expected_commit, expected_tree):
        raise ValueError(f"Unexpected upstream identity: {repo} {commit} {tree}")
    files = tree_files(ref)
    for path, (mode, blob, size) in files.items():
        inventory.add("files", repo, path, mode=mode, git_blob=blob, bytes=size)
        relative = PurePosixPath(path)
        if RESOURCE_PATH.search(path) or relative.suffix in {".svg", ".png", ".mermaid", ".mmd", ".woff2"}:
            inventory.add("resource_candidates", repo, path, git_blob=blob)
        if not path.startswith(("src/", "tests/", "frontend/")):
            continue
        if is_python_source(path):
            raw = sources[repo, path]
            if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != blob:
                raise ValueError(f"Source bytes differ from the pinned blob: {repo}:{path}")
            python_inventory(inventory, repo, path, raw.decode("utf-8-sig"),
                             models.get((repo, path)), typing_contracts.get((repo, path)))
        elif path.startswith("frontend/") and JS_TEST.search(path):
            inventory.add("frontend_test_files", repo, path, git_blob=blob)

    def checksum(name: str) -> str:
        return hashlib.sha256(git("show", f"{ref}:{name}")).hexdigest()

    project = tomllib.loads(git("show", f"{ref}:pyproject.toml").decode())["project"]
    lock = tomllib.loads(git("show", f"{ref}:uv.lock").decode())
    locks = {"pyproject.toml": checksum("pyproject.toml"), "uv.lock": checksum("uv.lock")}
    if "frontend/package-lock.json" in files:
        locks["frontend/package-lock.json"] = checksum("frontend/package-lock.json")
        locks["frontend/package.json"] = checksum("frontend/package.json")
    return {
        "repository": f"OktoLabsAI/{slug}", "git_ref": ref,
        "git_tag_object": git("rev-parse", ref).decode().strip(),
        "git_commit": commit, "git_tree": tree,
        "files": len(files), "project_name": project["name"], "version": project["version"],
        "requires_python": project["requires-python"], "runtime_dependencies": project["dependencies"],
        "locked_packages": len(lock["package"]), "sha256": locks,
    }


def collect_source_inventory(sources: dict[tuple[str, str], bytes]) -> tuple[Inventory, dict]:
    inventory = Inventory()
    product_sources = {key: raw for key, raw in sources.items() if key[1].startswith("src/")}
    models = scan_pydantic_models(product_sources)
    typing_contracts = scan_typing_contracts(product_sources)
    versions = {
        repo: scan_tag(inventory, repo, sources, models, typing_contracts)
        for repo in BASELINES
    }
    return inventory, versions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "inventory")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sources = {
        (repo, path): (args.snapshots / BASELINES[repo][0] / path).read_bytes()
        for repo, path in python_file_blobs()
    }
    inventory, versions = collect_source_inventory(sources)
    inventory.write(args.output)
    write_json(args.output / "baseline-identity.json", {
        "origins": versions,
        "previous_lite_snapshot": git(
            "rev-parse", "refs/heads/archive/pulse-lite-r4-before-r5",
        ).decode().strip(),
    })


if __name__ == "__main__":
    main()
