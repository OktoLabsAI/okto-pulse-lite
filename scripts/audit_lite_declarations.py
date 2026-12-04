"""Replay pinned Python domain and gate declarations in files with source deltas."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from collections.abc import Iterable
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, FUNCTIONS, git, tree_files, write_csv
from lite_relocate_sources import transform
from verify_lite_file_delta import (
    SOURCE_PROOFS,
    committed_csv,
    destination,
    read_blobs,
    source_preservation_scope,
)


DECLARATION_TABLES = ("domain", "gate_candidates")
DECLARATION_RESULTS = "inventory/r5-pinned-declaration-results.csv"
REVIEW_RECONCILIATION = "inventory/r5-current-declaration-review-reconciliation.json"
HISTORICAL_DECLARATION_REVIEWS = tuple(f"inventory/r5-{area}-declaration-review.json"
                                       for area in ("boundary", "lifecycle", "resource"))
DECLARATION_FOLLOWUPS = {
    "inventory/r5-guideline-review-admission-verification.json": ("source_inventory", "reviewed"),
    "inventory/r5-spec-validation-race-and-replay-verification.json": ("matrix_rows",),
}
DECLARATION_REVIEW_TESTS = {
    "core": [
        "upstream/core/tests/test_quality_assessment_lifecycle.py",
        "upstream/core/tests/test_spec_validation_composition.py::test_replay_requires_current_read_authority",
        "upstream/core/tests/test_spec_validation_composition.py::test_replay_after_reopening_returns_original_without_promoting",
    ],
    "community": [
        "tests/test_lite_review_policy.py", "tests/test_skb31_semantic_guideline_v2_transport.py",
        "tests/test_lite_completion.py::test_lite_completion_uses_current_scope_for_rest_and_mcp",
        "tests/test_lite_validation_transport.py::test_spec_validation_cycle_and_history_across_transports",
    ],
}
DECLARATION_FIELDS = (
    "id", "baseline_blob", "baseline_line", "candidate_path", "candidate_blob",
    "candidate_line", "observed",
)
DECLARATION_OUTCOMES = {
    "unchanged_declaration", "changed_declaration", "missing_declaration",
    "missing_destination", "ambiguous_declaration",
}
DECLARATION_DESTINATIONS = {
    "domain:core:src/okto_pulse/core/services/story_permissions.py#status_value": "src/core/domain/story_permissions.py",
    "domain:core:src/okto_pulse/core/services/board_governance.py#BoardGovernanceSettings": "src/core/application/board_policy.py",
    **dict.fromkeys((
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_build_cognitive_readiness_service",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_content_section_metadata",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_recent_validations",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_record_value",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_reviewer_executed_card",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_select_application_record",
        "gate_candidates:core:src/okto_pulse/core/mcp/server.py#_gate_select_dependencies",
    ), "src/core/mcp/entity_context.py"),
}


def declaration_evidence_ids(results: Iterable[dict], matrix: dict[str, dict]) -> set[str]:
    return {
        row["id"] for row in results
        if row["observed"] == "unchanged_declaration" and source_preservation_scope(matrix[row["id"]])
    }


def declaration_destination(row: dict) -> str:
    return DECLARATION_DESTINATIONS.get(row["id"], destination(row["repository"], row["path"]))


def source_declarations(source: bytes, path: str) -> dict[str, list[ast.stmt]]:
    module = ast.parse(source, filename=path)
    declarations = defaultdict(list)
    for node in module.body:
        if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            declarations[node.name].append(node)
            if isinstance(node, ast.ClassDef):
                for method in node.body:
                    if isinstance(method, FUNCTIONS):
                        declarations[f"{node.name}.{method.name}"].append(method)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    declarations[target.id].append(node)
    return declarations


def compare_declaration(
    row: dict, before: dict[str, list[ast.stmt]], after: dict[str, list[ast.stmt]] | None,
) -> tuple[str, str]:
    name = row["symbol"].partition("@")[0]
    line = int(row["line"])
    originals = before.get(name, [])
    pinned = [node for node in originals if node.lineno == line]
    if len(pinned) != 1:
        raise ValueError(f"Cannot identify pinned declaration {row['id']} at line {line}")
    if after is None:
        return "missing_destination", ""
    candidates = after.get(name, [])
    if not candidates:
        return "missing_declaration", ""
    if len(originals) != 1 or len(candidates) != 1:
        return "ambiguous_declaration", ""
    [found] = candidates
    observed = "unchanged_declaration" if ast.dump(pinned[0]) == ast.dump(found) else "changed_declaration"
    return observed, str(found.lineno)


def audit(commit: str) -> list[dict]:
    trees = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files(commit)
    whole_files = {row["id"] for row in committed_csv(commit, SOURCE_PROOFS)}
    rows = [
        row for category in DECLARATION_TABLES for row in committed_csv(commit, f"inventory/{category}.csv")
        if f"files:{row['repository']}:{row['path']}" not in whole_files
    ]
    original_files = {
        (row["repository"], row["path"]): trees[row["repository"]][row["path"]][1] for row in rows
    }
    candidate_paths = {declaration_destination(row) for row in rows}
    candidate_files = {path: current[path][1] for path in candidate_paths if path in current}
    blobs = read_blobs(set(original_files.values()) | set(candidate_files.values()))
    original_index = {
        (edition, path): source_declarations(transform(blobs[oid]), path)
        for (edition, path), oid in original_files.items()
    }
    candidate_index = {
        path: source_declarations(blobs[oid], path) for path, oid in candidate_files.items()
    }
    result = []
    for row in sorted(rows, key=lambda row: row["id"]):
        key = row["repository"], row["path"]
        target = declaration_destination(row)
        observed, candidate_line = compare_declaration(row, original_index[key], candidate_index.get(target))
        result.append({
            "id": row["id"], "baseline_blob": original_files[key], "baseline_line": row["line"],
            "candidate_path": target, "candidate_blob": candidate_files.get(target, ""),
            "candidate_line": candidate_line, "observed": observed,
        })
    return result


def reconcile_declaration_reviews(root, matrix, results, candidate="HEAD"):
    historical = {}
    for path in HISTORICAL_DECLARATION_REVIEWS:
        report = json.loads((root / path).read_bytes())
        for identity, row in report["reviewed_declarations"].items():
            if identity in historical:
                raise ValueError(f"Duplicate historical review for {identity}")
            historical[identity] = (path, row)

    tree = tree_files(candidate)
    followups = defaultdict(list)
    for path, keys in DECLARATION_FOLLOWUPS.items():
        report = json.loads((root / path).read_bytes())
        commit = report["source_commit"]
        reviewed_tree = tree_files(commit)
        for key in keys:
            report = report[key]
        for identity in historical.keys() & set(report):
            target = results[identity]["candidate_path"]
            followups[identity].append((path, commit, reviewed_tree[target][1]))

    def ast_for(identity, path, blob, line=None):
        if blob not in indexes:
            indexes[blob] = source_declarations(blobs[blob], path)
        symbol = identity.partition("#")[2].partition("@")[0]
        nodes = indexes[blob].get(symbol, [])
        if line is not None:
            nodes = [node for node in nodes if node.lineno == int(line)]
        if len(nodes) != 1:
            raise ValueError(f"Missing or ambiguous reviewed declaration {identity} in {blob}")
        return ast.dump(nodes[0])

    blobs = read_blobs({row["candidate_blob"] for identity, (_, prior) in historical.items()
                        for row in (prior, results[identity]) if row["candidate_line"]}
                       | {blob for records in followups.values() for _, _, blob in records})
    indexes = {}
    reconciled = {}
    for identity, (path, prior) in sorted(historical.items()):
        row = results[identity]
        target = row["candidate_path"]
        classification = matrix[identity]
        if (row["baseline_blob"] != prior["baseline_blob"] or row["baseline_line"] != prior["baseline_line"]
                or target != prior["candidate_path"] or row["candidate_blob"] != tree.get(target, (None, ""))[1]
                or classification["disposition"] not in {"MODIFY", "REMOVE"}
                or classification["authority"] != prior["authority"]):
            raise ValueError(f"Historical declaration review scope or current Git source differs: {identity}")
        current = ast_for(identity, target, row["candidate_blob"], row["candidate_line"]) if row["candidate_line"] else None
        before = ast_for(identity, target, prior["candidate_blob"], prior["candidate_line"]) if prior["candidate_line"] else None
        record = {"prior_review": path, "prior_review_blob": prior["candidate_blob"],
                  "current_blob": row["candidate_blob"], "authority": classification["authority"],
                  "outcome": "same_reviewed_declaration"}
        if before != current:
            matches = [(later, commit, blob) for later, commit, blob in followups[identity]
                       if current == ast_for(identity, target, blob)]
            if len(matches) != 1:
                raise ValueError(f"Changed declaration has no exact later reviewed revision: {identity}")
            later, commit, blob = matches[0]
            record.update(outcome="matches_later_review", later_review=later, later_review_commit=commit, later_review_blob=blob)
        reconciled[identity] = record
    return reconciled


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true", help="Replay the comparison and reject unreviewed KEEP differences.")
    args = parser.parse_args()
    commit = git("rev-parse", "--verify", "--end-of-options", f"{args.candidate}^{{commit}}").decode().strip()
    matrix = {row["id"]: row for row in committed_csv(commit, "CHANGE_MATRIX.csv")}
    if any(matrix[identity]["disposition"] != "MODIFY" for identity in DECLARATION_DESTINATIONS):
        raise SystemExit("Each explicit declaration relocation requires a MODIFY entry.")
    results = audit(commit)
    if args.output:
        write_csv(args.output, " ".join(DECLARATION_FIELDS), results)
    if args.check and committed_csv(commit, DECLARATION_RESULTS) != results:
        raise SystemExit("The committed declaration comparison differs from the Git replay.")
    keep_deltas = [
        row["id"] for row in results
        if row["observed"] != "unchanged_declaration" and matrix[row["id"]]["disposition"] == "KEEP"
    ]
    print(json.dumps({
        "checked": len(results),
        "outcomes": dict(Counter(row["observed"] for row in results)),
        "source_evidence_eligible": len(declaration_evidence_ids(results, matrix)),
        "keep_deltas_requiring_semantic_review": len(keep_deltas),
    }))
    if args.check and keep_deltas:
        raise SystemExit(f"Unreviewed KEEP declaration changes: {', '.join(keep_deltas)}")


if __name__ == "__main__":
    main()
