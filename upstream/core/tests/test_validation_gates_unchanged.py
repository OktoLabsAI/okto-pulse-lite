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
        "0c41955fd02e00196a975e4061938fb7bd0641d2b437690c1703f307d5403774"
    ),
}


def _function_source(file_path: Path, function_name: str) -> str:
    """Extract the source of a function (free-floating or method) by name.

    Walks the module AST until it finds the named FunctionDef/AsyncFunctionDef.
    Returns the unparsed source — comments are stripped (ast doesn't keep
    them), so the hash is robust to comment-only edits.
    """
    tree = ast.parse(file_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == function_name:
                return ast.unparse(node)
    raise LookupError(f"function {function_name!r} not found in {file_path}")


def _hash(src: str) -> str:
    return hashlib.sha256(src.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Tests — one per gate function
# ---------------------------------------------------------------------------


class TestValidationGatesUnchanged:
    def test_submit_spec_validation_has_marker_strings(self):
        """Validate the two source states and the native promotion target."""
        src = _function_source(MAIN_PY, "submit_spec_validation")
        assert SPEC_VALIDATION_SOURCE_STATES == {"review", "approved"}
        assert "spec.status.value not in SPEC_VALIDATION_SOURCE_STATES" in src
        assert "spec.status = SpecStatus.VALIDATED" in src


    def test_versioned_baseline_hashes_are_unchanged(self):
        """Fail deterministically when a protected gate changes."""
        current_hashes = {
            "submit_spec_validation": _hash(
                _function_source(MAIN_PY, "submit_spec_validation")
            ),
        }

        assert current_hashes == EXPECTED_HASHES, (
            "Validation gate(s) changed. Review the semantic gate tests and "
            "update EXPECTED_HASHES only for an intentional change."
        )
