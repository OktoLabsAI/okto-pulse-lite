"""Verify Core test deltas limited to finding the relocated source package."""

import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from lite_relocate_sources import transform
from verify_lite_file_delta import read_blobs, verify as audit_pinned_files
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-core-test-source-path-review.json"
TEST_ROOT = "upstream/core/tests/"
HELPER = TEST_ROOT + "repository_checkout_testing.py"
RESOLVER = "src/core/application/boundary/repository_checkout.py"
CATALOG_CASE = "tests/test_contextual_code_traceability_mcp.py"
CATALOG_SELECTOR = "test_mcp_inventory_has_no_legacy_classification_mutation"
SOURCE_SYMBOL = "_AUDIT_PINNED_CORE_SOURCE"


def ast_key(node):
    return ast.dump(node, include_attributes=False)


def ast_structure(node):
    if isinstance(node, ast.AST):
        return type(node).__name__, tuple((name, ast_structure(value)) for name, value in ast.iter_fields(node))
    if isinstance(node, list):
        return tuple(map(ast_structure, node))
    return node


ANCHORS = {
    ast_key(ast.parse(f"{constructor}(__file__){resolve}.{parent}", mode="eval").body): depth
    for constructor in ("Path", "pathlib.Path")
    for resolve in ("", ".resolve()")
    for parent, depth in (("parents[1]", 1), ("parent.parent", 1), ("parents[3]", 3))
}


def source_relative_path(value: str) -> list[str]:
    parts = value.split("/")
    return parts if all(part and part not in {".", ".."} and "\\" not in part and ":" not in part for part in parts) else []


class CoreSourcePaths(ast.NodeTransformer):
    def __init__(self, tree, *, tagged):
        self.tagged = tagged
        bindings = Counter(node.id for node in ast.walk(tree)
                           if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store))
        bindings.update(node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
        self.aliases = {}
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0].id
                if bindings[name] == 1 and (depth := ANCHORS.get(ast_key(stmt.value))):
                    self.aliases[name] = depth
        self.has_helper = not bindings["core_source_for"] and any(
            isinstance(node, ast.ImportFrom) and node.module == "repository_checkout_testing"
            and any(alias.name == "core_source_for" and not alias.asname for alias in node.names)
            for node in ast.walk(tree)
        )
        self.matches = 0

    def depth(self, node):
        return self.aliases.get(node.id) if isinstance(node, ast.Name) else ANCHORS.get(ast_key(node))

    def source_path(self, parts):
        node = ast.Name(id=SOURCE_SYMBOL, ctx=ast.Load())
        for part in parts:
            node = ast.BinOp(left=node, op=ast.Div(), right=ast.Constant(value=part))
        return node

    def visit_Call(self, node):
        if (not self.tagged and self.has_helper and isinstance(node.func, ast.Name) and node.func.id == "core_source_for"
                and len(node.args) == 1 and not node.keywords and self.depth(node.args[0]) == 1):
            self.matches += 1
            return self.source_path(())
        return self.generic_visit(node)

    def visit_BinOp(self, node):
        parts = []
        base = node
        while (isinstance(base, ast.BinOp) and isinstance(base.op, ast.Div)
               and isinstance(base.right, ast.Constant) and isinstance(base.right.value, str)):
            relative = source_relative_path(base.right.value)
            if not relative:
                return self.generic_visit(node)
            parts[0:0] = relative
            base = base.left
        depth = self.depth(base)
        if self.tagged and parts[:3] == ["src", "okto_pulse", "core"] and depth == 1:
            self.matches += 1
            return self.source_path(parts[3:])
        if parts[:2] == ["src", "core"] and depth == (1 if self.tagged else 3):
            self.matches += 1
            return self.source_path(parts[2:])
        if parts and isinstance(base, ast.Call):
            relocated = self.visit(base)
            if isinstance(relocated, ast.Name) and relocated.id == SOURCE_SYMBOL:
                return self.source_path(parts)
        return self.generic_visit(node)


def normalized_paths(source: bytes, *, tagged: bool) -> tuple[str, int]:
    tree = ast.parse(transform(source))
    if any(isinstance(node, ast.Name) and node.id == SOURCE_SYMBOL for node in ast.walk(tree)):
        raise ValueError("A Core test uses the source audit marker")
    normalizer = CoreSourcePaths(tree, tagged=tagged)
    normalizer.visit(tree)
    if normalizer.matches:
        needed = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
        for parent in ast.walk(tree):
            for _, statements in ast.iter_fields(parent):
                if not isinstance(statements, list):
                    continue
                for node in tuple(statements):
                    if (isinstance(node, ast.ImportFrom) and node.module == "repository_checkout_testing"
                            and "core_source_for" not in needed):
                        node.names = [alias for alias in node.names if alias.name != "core_source_for" or alias.asname]
                        if not node.names:
                            statements.remove(node)
                    if (parent is tree and isinstance(node, ast.Assign) and len(node.targets) == 1
                            and isinstance(node.targets[0], ast.Name)
                            and node.targets[0].id in normalizer.aliases.keys() - needed):
                        statements.remove(node)
    return repr(ast_structure(tree)), normalizer.matches


def core_test_delta_rows(candidate: str) -> list[dict]:
    deltas = []
    audit_pinned_files(candidate, file_deltas=deltas)
    return [row for row in deltas if row["authority"] == "M01/R07"
            and row["candidate_path"].startswith(TEST_ROOT) and row["candidate_path"].endswith(".py")
            and row["matching_file_review"] == "false" and row["disposition"] == "MODIFY"]


def core_test_path_review(candidate: str) -> dict:
    rows = core_test_delta_rows(candidate)
    sources = read_blobs({row[key] for row in rows for key in ("baseline_blob", "candidate_blob")})
    cases = {}
    for row in rows:
        before, before_paths = normalized_paths(sources[row["baseline_blob"]], tagged=True)
        after, after_paths = normalized_paths(sources[row["candidate_blob"]], tagged=False)
        if before == after and before_paths and after_paths and row["baseline_mode"] == row["candidate_mode"]:
            cases[row["id"]] = {
                "candidate_path": row["candidate_path"], "authority": row["authority"],
                "baseline_blob": row["baseline_blob"], "candidate_blob": row["candidate_blob"],
                "normalized_ast_sha256": sha256(before.encode()).hexdigest(),
                "source_paths": {"tagged": before_paths, "lite": after_paths},
            }
    return {
        "tagged_core": BASELINES["core"][1],
        "examined_files": len(rows),
        "qualified_files": len(cases),
        "checkout_sources": {
            name: git("rev-parse", f"{candidate}:{name}").decode().strip() for name in (HELPER, RESOLVER)
        },
        "cases": dict(sorted(cases.items())),
    }


def catalog_test_source(candidate):
    tags = {"baseline": BASELINES["core"][1], "lite": candidate}
    paths = {"baseline": CATALOG_CASE, "lite": "upstream/core/" + CATALOG_CASE}
    witness = {}
    for edition, commit in tags.items():
        ref = f"{commit}:{paths[edition]}"
        source = ast.parse(git("show", ref))
        declaration, = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == CATALOG_SELECTOR]
        expected, = [
            node.comparators[0].value for node in ast.walk(declaration) if isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Call) and isinstance(node.left.func, ast.Name) and node.left.func.id == "len"
            and [node_type.id for node_type in node.left.args if isinstance(node_type, ast.Name)] == ["names"]
            and len(node.comparators) == 1 and isinstance(node.comparators[0], ast.Constant)
        ]
        witness[edition] = {"path": paths[edition], "git_blob": git("rev-parse", ref).decode().strip(), "asserted_count": expected}
    return witness


def verify_core_test_paths(root: Path, matrix: dict) -> dict:
    report = json.loads((root / REPORT).read_bytes())
    scope = report["source_review"]
    candidate = report["product_source"]
    release = json.loads((root / "inventory/r5-f16-readme-wheel-verification.json").read_bytes())
    require(candidate == release["product_source_commit"], "Core test path review refers to a different release source")
    require(scope == core_test_path_review("HEAD") == core_test_path_review(candidate),
            "Reviewed Core test source paths differ from the current pinned comparison")
    replay = report["test_execution"]
    cases = ElementTree.parse(verify_file(root, replay["junit"])).findall(".//testcase")
    case_paths = {Path(case.attrib["classname"].replace(".", "/") + ".py").as_posix() for case in cases}
    tests = {row["candidate_path"] for row in scope["cases"].values()}
    catalog_class = ("upstream/core/" + CATALOG_CASE).removesuffix(".py").replace("/", ".")
    require(replay["edition"] == "Lite" and replay["source"] == "checkout" and len(cases) == replay["passed"]
            and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case)
            and [case.attrib["name"] for case in cases if case.attrib["classname"] == catalog_class] == [CATALOG_SELECTOR]
            and case_paths == tests | {"upstream/core/" + CATALOG_CASE},
            "The relocated Core test execution differs from its qualified files")
    inventory = report["native_catalog"]
    require(inventory["test_source"] == catalog_test_source(candidate) == catalog_test_source("HEAD"),
            "The retained native catalog assertions differ from the recorded test files")
    file_id = f"files:core:{CATALOG_CASE}"
    require(matrix[file_id]["disposition"] == "MODIFY" and matrix[file_id]["authority"] == "M01/R07",
            "The native catalog test has no distribution review authority")
    verify_file(root, inventory["runner"])
    installations = json.loads((root / "inventory/r5-current-rest-qualification-gaps.json").read_bytes())["editions"]
    require(set(inventory["observations"]) == set(installations) == {"baseline", "lite"},
            "Native catalog comparison needs both installed editions")
    observed = {}
    for edition, proof in inventory["observations"].items():
        require(proof["installation"] == installations[edition], f"Unexpected native catalog runtime for {edition}")
        verify_file(root, proof["installation"])
        observed[edition] = json.loads(verify_file(root, proof["catalog"]).read_bytes())
    tagged = observed["baseline"]
    require(observed["lite"] == tagged and len(set(tagged["native_names"])) == len(tagged["native_names"]) == 26
            and not tagged["missing_registrations"] and not tagged["retired_legacy_mutation_registered"]
            and "okto_pulse_classify_legacy_code_evidence" not in tagged["native_names"]
            and inventory["test_source"]["baseline"]["asserted_count"] == 21
            and inventory["test_source"]["lite"]["asserted_count"] == 26,
            "Native Code Traceability registration differs between installed editions")
    return {"core_test_files_with_only_source_path_changes": scope["qualified_files"],
            "examined_core_test_files": scope["examined_files"], "passing_cases": len(cases),
            "matching_native_catalog_registrations": len(tagged["native_names"])}
