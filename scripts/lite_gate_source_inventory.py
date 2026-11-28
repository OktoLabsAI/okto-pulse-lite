"""Bind Gate Matrix references to the two pinned Python source trees."""

from argparse import ArgumentParser
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from audit_lite_declarations import source_declarations
from lite_baseline_inventory import BASELINES, tree_files
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-gate-source-references.json"
SCHEMAS = "src/okto_pulse/core/models/schemas.py"


def setting_source(row, schemas, declarations, blob, lexical_names):
    model = "BoardSettings"
    *parents, field = row["setting"].split(".")
    for parent in parents:
        model = schemas[model]["properties"][parent]["$ref"].removeprefix("#/components/schemas/")
    pointer = f"inventory/baseline-openapi.json#/components/schemas/{model}/properties/{field}"
    if row["schema"] != pointer or json.loads(row["baseline_contract"]) != schemas[model]["properties"][field]:
        raise ValueError(f"Gate Matrix field does not match the tagged schema: {row['id']}")
    model_node, = declarations[model]
    fields = [
        node for node in model_node.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == field
    ]
    if len(fields) != 1:
        raise ValueError(f"Missing or ambiguous tagged Python field {model}.{field}")
    node, = fields
    return {"model": model, "field": field, "annotation": ast.unparse(node.annotation),
            "reference": f"core:{SCHEMAS}:{node.lineno}", "git_blob": blob, "lexical_lookup": field in lexical_names}


def build_gate_source_inventory(gates, candidates, tests, schemas):
    sources = {}
    for edition, pin in BASELINES.items():
        sources[edition] = {
            path: blob for path, (_, blob, _) in tree_files(pin[1]).items()
            if path.startswith(("src/", "tests/")) and path.endswith(".py")
        }
    blobs = read_blobs({blob for files in sources.values() for blob in files.values()})
    settings = {key: row for key, row in gates.items() if key.startswith("board_setting:")}
    setting_names = schemas["BoardSettings"]["properties"].keys() | schemas["CodeTraceabilitySettings"]["properties"].keys()
    mentions = {
        name: {"service_reference_candidates": set(), "test_reference_candidates": set()}
        for name in setting_names
    }
    pattern = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, setting_names))) + r")\b")
    for edition, files in sources.items():
        for path, blob in files.items():
            field = "test_reference_candidates" if path.startswith("tests/") else "service_reference_candidates"
            for line, text in enumerate(blobs[blob].decode("utf-8-sig").splitlines(), 1):
                for name in set(pattern.findall(text)):
                    mentions[name][field].add(f"{edition}:{path}:{line}")

    schema_blob = sources["core"][SCHEMAS]
    schema_declarations = source_declarations(blobs[schema_blob], SCHEMAS)
    setting_counts = {}
    for key, row in settings.items():
        name = row["setting"].rsplit(".", 1)[-1]
        verified = {}
        for field in ("service_reference_candidates", "test_reference_candidates"):
            observed = mentions[name][field] if name in mentions else set()
            references = json.loads(row[field])
            if len(references) != len(observed) or set(references) != observed:
                missing = sorted(observed - set(references))[:3]
                extra = sorted(set(references) - observed)[:3]
                raise ValueError(f"Tagged settings references differ for {key} {field}: missing {missing}, extra {extra}")
            verified[field] = len(observed)
        setting_counts[key] = {
            **verified, "field_source": setting_source(row, schemas, schema_declarations, schema_blob, setting_names),
        }

    inventory_ids = defaultdict(list)
    for identity, row in (candidates | tests).items():
        location = row["repository"], row["path"], row["symbol"], int(row["line"])
        inventory_ids[location].append(identity)
    declarations = {}
    candidate_contracts = defaultdict(set)
    observations = Counter()

    def anchor(reference, contract):
        edition, _, tail = reference.partition(":")
        path, sep, line = tail.partition(":")
        if edition not in sources or path not in sources[edition]:
            raise ValueError(f"Gate reference does not identify tagged Python source: {reference}")
        location = edition, path
        blob = sources[edition][path]
        entry = {"reference": reference, "git_blob": blob}
        if not sep:
            observations["module_anchors"] += 1
            return entry
        if not line.isdecimal() or not 1 <= int(line) <= len(blobs[blob].splitlines()):
            raise ValueError(f"Gate reference is outside the tagged source: {reference}")
        if location not in declarations:
            declarations[location] = source_declarations(blobs[blob], path)
        line_number = int(line)
        owners = [
            (node.lineno, node.end_lineno, symbol)
            for symbol, nodes in declarations[location].items()
            for node in nodes
            if node.lineno <= line_number <= node.end_lineno
        ]
        if not owners:
            raise ValueError(f"Gate reference is outside any tagged declaration: {reference}")
        start, end, symbol = max(owners, key=lambda owner: (owner[0], -owner[1], owner[2]))
        ids = sorted(inventory_ids[edition, path, symbol, start])
        for identity in ids:
            if identity in candidates:
                candidate_contracts[identity].add(contract)
        observations["declaration_anchors"] += 1
        entry.update(declaration=symbol, declaration_line=start, declaration_end=end, inventory_ids=ids)
        return entry

    normalized = {}
    for key, row in gates.items():
        if not key.startswith("gate_contract:"):
            continue
        normalized[key] = {
            "services": [anchor(ref, key) for ref in json.loads(row["service_reference_candidates"])],
            "tests": [anchor(ref, key) for ref in json.loads(row["test_reference_candidates"])],
        }

    return {
        "scope": "Exact tagged Python locations for normalized gate references and typed settings. The lexical scan covers the BoardSettings and CodeTraceabilitySettings property names in pinned Python source and tests. Nested Analytics and Flow Health fields have exact typed declarations.",
        "baseline_commits": {edition: pin[1] for edition, pin in BASELINES.items()},
        "normalized_contracts": normalized,
        "board_setting_mentions": setting_counts,
        "gate_candidate_anchors": {key: sorted(value) for key, value in sorted(candidate_contracts.items())},
        "counts": {
            "normalized_contracts": len(normalized),
            "declaration_anchors": observations["declaration_anchors"],
            "module_anchors": observations["module_anchors"],
            "board_settings": len(settings),
            "board_settings_with_lexical_lookup": sum(row["field_source"]["lexical_lookup"] for row in setting_counts.values()),
            "board_setting_service_mentions": sum(row["service_reference_candidates"] for row in setting_counts.values()),
            "board_setting_test_mentions": sum(row["test_reference_candidates"] for row in setting_counts.values()),
            "gate_candidates": len(candidates),
            "gate_candidates_with_direct_anchors": len(candidate_contracts),
        },
    }


def verify_gate_source_inventory(root, gates, candidates, tests, entries):
    schemas = json.loads((root / "inventory/baseline-openapi.json").read_bytes())["components"]["schemas"]
    actual = build_gate_source_inventory(gates, candidates, tests, schemas)
    recorded = json.loads((root / REPORT).read_bytes())
    if recorded != actual:
        raise ValueError("Gate source references differ from the pinned Python trees")
    expected = gates.keys() | actual["gate_candidate_anchors"].keys()
    linked = {key for key, entry in entries.items() if REPORT in entry["evidence"]}
    if linked != expected:
        raise ValueError("Gate source evidence is missing or attached to an unrelated inventory row")
    return actual["counts"]


def main():
    import csv

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    def read(path):
        with Path(path).open(encoding="utf-8", newline="") as stream:
            return {row["id"]: row for row in csv.DictReader(stream)}

    schemas = json.loads(Path("inventory/baseline-openapi.json").read_bytes())["components"]["schemas"]
    report = build_gate_source_inventory(
        read("GATE_MATRIX.csv"), read("inventory/gate_candidates.csv"), read("inventory/test_baseline.csv"),
        schemas,
    )
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["counts"]))


if __name__ == "__main__":
    main()
