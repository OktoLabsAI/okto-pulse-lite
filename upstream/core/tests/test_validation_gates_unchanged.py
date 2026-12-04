"""Protect the reviewed native Spec validation gate through its source AST."""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from core.domain.spec_validation import SPEC_VALIDATION_SOURCE_STATES
from repository_checkout_testing import core_source_for

MAIN_PY = core_source_for(Path(__file__).resolve().parents[1]) / "services" / "main.py"

# Reviewed against Core v0.4.3. R5 admits Review alongside Approved and
# resolves relocated imports. The other steps of the native gate stay pinned.
# Update this constant only after reviewing an intentional semantic change.
EXPECTED_HASHES = {
    "submit_spec_validation": (
        "4765296553845296d748245693ff9ba32411cac6a962f9a2387a8a0ffd6286bb"
    ),
}


def _function_node(file_path: Path, function_name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    """Find a function or method in the parsed module."""
    tree = ast.parse(file_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == function_name:
                return node
    raise LookupError(f"function {function_name!r} not found in {file_path}")


def _ast_structure(value):
    """Keep grammar fields while ignoring source locations and empty type parameters."""
    if isinstance(value, ast.AST):
        fields = ((key, _ast_structure(child)) for key, child in ast.iter_fields(value)
                  if key != "type_params" or child)
        return type(value).__name__, tuple(fields)
    if isinstance(value, list):
        return tuple(map(_ast_structure, value))
    return value


def _hash(node: ast.AST) -> str:
    return hashlib.sha256(repr(_ast_structure(node)).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Tests — one per gate function
# ---------------------------------------------------------------------------


class TestValidationGatesUnchanged:
    def test_submit_spec_validation_has_marker_strings(self):
        """Validate the two source states and the native promotion target."""
        src = ast.unparse(_function_node(MAIN_PY, "submit_spec_validation"))
        assert SPEC_VALIDATION_SOURCE_STATES == {"review", "approved"}
        assert "spec.status.value not in SPEC_VALIDATION_SOURCE_STATES" in src
        assert "spec.status = SpecStatus.VALIDATED" in src


    def test_versioned_baseline_hashes_are_unchanged(self):
        """Fail deterministically when a protected gate changes."""
        current_hashes = {
            "submit_spec_validation": _hash(
                _function_node(MAIN_PY, "submit_spec_validation")
            ),
        }

        assert current_hashes == EXPECTED_HASHES, (
            "Validation gate(s) changed. Review the semantic gate tests and "
            "update EXPECTED_HASHES only for an intentional change."
        )
