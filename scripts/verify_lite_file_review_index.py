"""Reconcile file-level scope reviews with the pinned Git comparison."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, tree_files
from verify_lite_file_delta import FILE_REVIEW, destination
from verify_lite_standard_followups import require, verify_file


INDEX = "inventory/a04-file-review-index.csv"
CORE_DISTRIBUTION = "inventory/r5-core-distribution-test-deltas.json"
STRICT_AUTHORITY = "inventory/r5-product-file-authority.json"
WORKFLOWS = "inventory/r5-delivery-validation-file-deltas.json"
FILE_REPORTS = (
    CORE_DISTRIBUTION,
    "inventory/r5-distribution-boundary-deltas.json",
    "inventory/r5-community-distribution-test-deltas.json",
    "inventory/r5-accessibility-file-deltas.json",
    "inventory/r5-retained-package-deltas.json",
    "inventory/r5-guideline-metric-file-deltas.json",
    "inventory/r5-delivery-and-board-qualification.json",
    "inventory/r5-readiness-and-packaged-guides-qualification.json",
    "inventory/r5-graph-and-release-qualification.json",
    WORKFLOWS,
)
FIELDS = (
    "id", "candidate_path", "authority", "disposition", "baseline_blob", "candidate_blob",
    "review_state", "evidence",
)
REVIEW_FIELDS = {"review", "verified_behavior", "authorized_delta", "justification"}


def read_json(root, relative):
    return json.loads((root / relative).read_bytes())


def pinned_file_deltas(root, matrix):
    archive = read_json(root, STRICT_AUTHORITY)["latest_pinned_file_check"]["artifacts"]["deltas"]
    path = verify_file(root, archive)
    baselines = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files("HEAD")
    deltas = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            identity = row["id"]
            _, edition, name = identity.split(":", 2)
            target = destination(edition, name)
            mode, blob, _ = current.get(target, ("", "", 0))
            require(identity not in deltas and row["candidate_path"] == target
                    and row["disposition"] in {"MODIFY", "REMOVE"}
                    and matrix[identity]["disposition"] == row["disposition"]
                    and matrix[identity]["authority"] == row["authority"]
                    and baselines[edition][name][:2] == (row["baseline_mode"], row["baseline_blob"])
                    and (mode, blob) == (row["candidate_mode"], row["candidate_blob"]),
                    f"Stale A04 Git comparison: {identity}")
            deltas[identity] = row
    return deltas


def reported_file_reviews(value, deltas, hinted=None):
    """Read named whole-file receipts, with the before and after blobs in the same record."""
    if isinstance(value, list):
        for child in value:
            yield from reported_file_reviews(child, deltas)
    elif isinstance(value, dict):
        identity = next((value[key] for key in ("id", "matrix_id", "file_id")
                         if isinstance(value.get(key), str) and value[key].startswith("files:")), hinted)
        row = deltas.get(identity)
        before = value.get("baseline_blob", value.get("tagged_blob", value.get("before_blob")))
        after = value.get("candidate_blob", value.get("lite_blob", value.get("after_blob")))
        if (row is not None and before == row["baseline_blob"] and (after or "") == row["candidate_blob"]
                and REVIEW_FIELDS & value.keys()):
            yield identity
        for key, child in value.items():
            yield from reported_file_reviews(child, deltas, key if key.startswith("files:") else None)


def build_file_review_index(root: Path, matrix):
    deltas = pinned_file_deltas(root, matrix)
    strict = read_json(root, FILE_REVIEW)
    strict_reviews = set(reported_file_reviews(strict, deltas))
    recorded_strict = {identity for identity, row in deltas.items() if row["matching_file_review"] == "true"}
    require(strict_reviews == recorded_strict, "The consolidated file review lost a strict file receipt")
    links = defaultdict(set)
    for relative in FILE_REPORTS:
        reviewed = read_json(root, relative)
        for identity in reported_file_reviews(reviewed, deltas):
            links[identity].add(relative)
        if relative == CORE_DISTRIBUTION:
            delegated = reviewed["review"]["previous_reviews"]
            require(delegated.keys() <= deltas.keys(), "Delegated Core test review refers to an unknown delta")
            for identity, proof in delegated.items():
                require((root / proof).is_file(), f"Missing delegated Core test evidence: {identity}")
                links[identity].update((relative, proof))

    rows = []
    pending = Counter()
    for identity, delta in sorted(deltas.items()):
        record = {field: delta[field] for field in FIELDS[:-2]}
        evidence = links[identity]
        if identity in strict_reviews:
            state = "strict_file_review"
            evidence.add(FILE_REVIEW)
        elif evidence:
            state = "scoped_file_review"
        else:
            state = "review_pending"
            pending[delta["authority"]] += 1
        record.update(review_state=state, evidence=json.dumps(sorted(evidence), separators=(",", ":")))
        rows.append(record)
    counts = Counter(row["review_state"] for row in rows)
    return rows, {"changed_file_rows": len(rows), "by_review_state": dict(counts),
                  "pending_by_authority": dict(sorted(pending.items()))}


def verify_file_review_index(root: Path, matrix):
    expected, counts = build_file_review_index(root, matrix)
    with (root / INDEX).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == list(FIELDS), "Invalid A04 file index columns")
        require(list(reader) == expected, "The A04 file index differs from its source receipts")
    return counts
