"""Verify REST test fixtures bound to the native unit-of-work dependency."""

import ast
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from lite_relocate_sources import transform
from verify_lite_core_test_paths import ast_structure
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-core-uow-test-fixture-review.json"
FIXTURES = {
    "cards": "tests/test_r01a_cards_crud_uow.py",
    "ideations": "tests/test_r01a_ideations_uow.py",
    "refinements": "tests/test_r01a_refinements_uow.py",
}


def adapted_fixture(source: bytes) -> str:
    expected = transform(source).decode()
    replacements = {
        "from core.infra.database import get_db, get_session_factory\n": (
            "from core.infra.database import get_session_factory\n"
            "from core.runtime_registry import resolve_unit_of_work_factory\n"
        ),
        "    async def _override_db():\n": "    async def _override_uow():\n",
        "            yield session\n": "            yield resolve_unit_of_work_factory().wrap(session)\n",
        "    app.dependency_overrides[get_db] = _override_db\n": (
            "    app.dependency_overrides[get_unit_of_work] = _override_uow\n"
        ),
    }
    dependency = "from pulse_lite.api.deps import get_unit_of_work\n"
    if dependency not in expected:
        anchor = "from pulse_lite.api.ideations import router as ideations_router\n"
        replacements[anchor] = anchor + dependency
    for before, after in replacements.items():
        require(expected.count(before) == 1, f"Tagged fixture statement is missing or duplicated: {before.strip()}")
        expected = expected.replace(before, after)
    return expected


def fixture_source_review(candidate, matrix):
    witnesses = {}
    for surface, path in FIXTURES.items():
        identity = f"files:core:{path}"
        row = matrix[identity]
        require(row["disposition"] == "MODIFY" and row["authority"] == "M01/R07",
                f"Unit-of-work fixture has no distribution authority for {surface}")
        target = "upstream/core/" + path
        tagged = f"{BASELINES['core'][1]}:{path}"
        lite = f"{candidate}:{target}"
        expected = ast_structure(ast.parse(adapted_fixture(git("show", tagged))))
        source = ast.parse(git("show", lite))
        require(expected == ast_structure(source), f"Unexpected unit-of-work fixture change for {surface}")
        tests = sorted(node.name for node in source.body
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"))
        witnesses[surface] = {
            "matrix_id": identity,
            "candidate_path": target,
            "baseline_blob": git("rev-parse", tagged).decode().strip(),
            "lite_blob": git("rev-parse", lite).decode().strip(),
            "fixture_adjusted_ast_sha256": sha256(repr(expected).encode()).hexdigest(),
            "test_selectors": tests,
        }
    return witnesses


def verify_uow_test_fixtures(root: Path, matrix: dict) -> dict:
    report = json.loads((root / REPORT).read_bytes())
    release = json.loads((root / "inventory/r5-f16-readme-wheel-verification.json").read_bytes())
    require(report["product_source"] == release["product_source_commit"]
            and report["fixtures"] == fixture_source_review("HEAD", matrix)
            == fixture_source_review(report["product_source"], matrix),
            "Unit-of-work fixture proofs differ from the pinned source comparison")
    execution = report["execution"]
    cases = ElementTree.parse(verify_file(root, execution["junit"])).findall(".//testcase")
    require(len(cases) == execution["passed"]
            and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case),
            "Unit-of-work fixture execution did not pass all recorded cases")
    expected = set()
    for fixture in report["fixtures"].values():
        module = fixture["candidate_path"].removesuffix(".py").replace("/", ".")
        expected.update((module, name) for name in fixture["test_selectors"])
    require({(case.attrib["classname"], case.attrib["name"].split("[", 1)[0]) for case in cases} == expected,
            "Unit-of-work fixture execution did not exercise every retained test")

    archive = json.loads((root / "inventory/r5-current-rest-qualification-gaps.json").read_bytes())
    verify_file(root, report["router_probe"])
    observed = {}
    require(report["routers"].keys() == archive["editions"].keys(), "Missing installed unit-of-work router evidence")
    for edition, proof in report["routers"].items():
        require(proof["installation"] == archive["editions"][edition], f"Incorrect installed router evidence for {edition}")
        verify_file(root, proof["installation"])
        sources = json.loads(verify_file(root, proof["routes"]).read_bytes())
        require(sources.keys() == FIXTURES.keys(), f"Unexpected native routers for {edition}")
        observed[edition] = {}
        for name, routes in sources.items():
            bindings = {
                (route["path"], tuple(route["methods"]))
                for route in routes
                if route["uses_uow"] is True and route["uses_raw_session"] is False
            }
            require(routes and len(routes) == len(bindings), f"Missing unit-of-work dependency for {edition} {name}")
            observed[edition][name] = bindings
    require(observed["baseline"] == observed["lite"], "Retained native unit-of-work route bindings differ")
    return {"files": len(FIXTURES), "passing_cases": len(cases),
            "native_routes_per_edition": sum(map(len, observed["lite"].values()))}
