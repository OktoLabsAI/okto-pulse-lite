"""Inventory wire contracts from pinned Community and installed Lite OpenAPI documents."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from lite_baseline_matrix import (
    REQUIREMENT_LINT_ADMISSION_AUTHORITY, REQUIREMENT_LINT_WRITE_ROUTE_IDS, REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY,
)

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
ANNOTATIONS = {"title", "description", "examples", "example", "summary", "externalDocs", "deprecated"}
SCHEMA_MAPS = {"properties", "patternProperties", "dependentSchemas", "headers", "$defs"}
LITERAL_FIELDS = {"const", "default", "enum", "dependentRequired"}
ASPECTS = {"request": ("parameters", "requestBody"), "response": ("responses",), "security": ("security",)}


def rest_wire_authority(identity, authority):
    if identity in REQUIREMENT_LINT_WRITE_ROUTE_IDS and authority == (
        f"{REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY}/{REQUIREMENT_LINT_ADMISSION_AUTHORITY}"
    ):
        return REQUIREMENT_LINT_WRITE_WIRE_AUTHORITY
    return authority


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def wire_value(value, schemas, ancestors=()):
    if isinstance(value, list):
        return [wire_value(item, schemas, ancestors) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, child in value.items():
        if key == "$ref" or key in ANNOTATIONS:
            continue
        if key in SCHEMA_MAPS:
            result[key] = {name: wire_value(schema, schemas, ancestors) for name, schema in child.items()}
        elif key in LITERAL_FIELDS:
            result[key] = child
        else:
            result[key] = wire_value(child, schemas, ancestors)
    if "$ref" not in value:
        return result
    reference = value["$ref"]
    prefix = "#/components/schemas/"
    if not reference.startswith(prefix):
        raise ValueError(f"Unsupported OpenAPI reference {reference!r}")
    name = reference.removeprefix(prefix)
    if name in ancestors:
        return {"recursive_reference_depth": len(ancestors) - ancestors.index(name), **result}
    return {**wire_value(schemas[name], schemas, (*ancestors, name)), **result}


def operations(document):
    result = {}
    schemas = document["components"]["schemas"]
    for path, routes in document["paths"].items():
        for method, operation in routes.items():
            if method not in HTTP_METHODS:
                continue
            parameters = {}
            for param in (*routes.get("parameters", ()), *operation.get("parameters", ())):
                parameters[f"{param['in']}:{param['name']}"] = param
            contract = {**operation, "security": operation.get("security", document.get("security", []))}
            if parameters:
                contract["parameters"] = parameters
            result[f"{method.upper()}:{path}"] = {
                name: wire_value({key: contract[key] for key in keys if key in contract}, schemas)
                for name, keys in ASPECTS.items()
            }
    return result


def path_child(path, part):
    return path + "/" + str(part).replace("~", "~0").replace("/", "~1")


def describe(value, *, complete):
    encoded = canonical(value)
    if complete or len(encoded) <= 360:
        return value
    return {"canonical_sha256": sha256(encoded).hexdigest(), "canonical_bytes": len(encoded)}


def differences(before, after, *, path="", complete=False):
    if before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        keys = sorted(before.keys() | after.keys())
        changes = []
        for key in keys:
            pointer = path_child(path, key)
            if key not in before:
                changes.append({"path": pointer, "candidate": describe(after[key], complete=complete)})
            elif key not in after:
                changes.append({"path": pointer, "baseline": describe(before[key], complete=complete)})
            else:
                changes.extend(differences(before[key], after[key], path=pointer, complete=complete))
        return changes
    if (isinstance(before, list) and isinstance(after, list) and len(before) == len(after)
            and not path.endswith(("/enum", "/required", "/default", "/const"))):
        return [delta for index, (left, right) in enumerate(zip(before, after))
                for delta in differences(left, right, path=path_child(path, index), complete=complete)]
    return [{"path": path, "baseline": describe(before, complete=complete),
             "candidate": describe(after, complete=complete)}]


def compare(baseline, candidate, matrix, *, complete=False):
    before, after = operations(baseline), operations(candidate)
    shared = before.keys() & after.keys()
    # FastAPI retains converters in registered routes and omits them in OpenAPI.
    routes = {}
    for identity, row in matrix.items():
        if not identity.startswith(("api_routes:community:", "api_routes:lite:")):
            continue
        key = re.sub(r"\{(\w+):[^}]+\}", r"{\1}", identity)
        if key in routes:
            raise ValueError(f"Ambiguous OpenAPI matrix mapping {key!r}")
        routes[key] = row
    changes = {}
    for operation in sorted(shared):
        if before[operation] == after[operation]:
            continue
        identity = f"api_routes:community:{operation}"
        row = routes.get(identity, {})
        changes[operation] = {
            "matrix_id": row.get("id", identity), "disposition": row.get("disposition"),
            "authority": rest_wire_authority(identity, row.get("authority")),
            "wire": differences(before[operation], after[operation], complete=complete),
        }
    additions = {}
    for operation in sorted(after.keys() - before.keys()):
        identity = f"api_routes:lite:{operation}"
        row = routes.get(identity, {})
        additions[operation] = {
            "matrix_id": row.get("id", identity), "disposition": row.get("disposition"), "authority": row.get("authority"),
            "wire_sha256": sha256(canonical(after[operation])).hexdigest(),
        }
    schemes = differences(baseline["components"].get("securitySchemes", {}),
                          candidate["components"].get("securitySchemes", {}), complete=complete)
    return {
        "method": "Dereference schema components and compare request, response and security wire objects. Ignore documentation annotations and parameter ordering.",
        "counts": {"baseline": len(before), "candidate": len(after), "retained": len(shared),
                   "wire_equal": len(shared) - len(changes), "wire_changed": len(changes)},
        "retained_operations": {key: routes.get(f"api_routes:community:{key}", {}).get("id") for key in sorted(shared)},
        "missing_baseline_rows": sorted(key for key in before if f"api_routes:community:{key}" not in routes),
        "removed_operations": sorted(before.keys() - after.keys()),
        "added_operations": additions,
        "changed_operations": changes,
        "changed_security_schemes": schemes,
        "unclassified_deltas": sorted(key for group in (changes, additions) for key, value in group.items()
                                      if value["disposition"] != "MODIFY"),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help="OpenAPI JSON served by the installed Lite application")
    parser.add_argument("--baseline", type=Path, default=Path("inventory/baseline-openapi.json"))
    parser.add_argument("--matrix", type=Path, default=Path("CHANGE_MATRIX.csv"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--complete", action="store_true", help="Include every changed subtree without digest substitution")
    args = parser.parse_args()
    with args.matrix.open(encoding="utf-8-sig", newline="") as handle:
        matrix = {row["id"]: row for row in csv.DictReader(handle)}
    baseline, candidate = args.baseline.read_bytes(), args.candidate.read_bytes()
    baseline_doc, candidate_doc = json.loads(baseline), json.loads(candidate)
    result = compare(baseline_doc, candidate_doc, matrix, complete=args.complete)
    result["openapi_sha256"] = {"baseline": sha256(baseline).hexdigest(), "candidate": sha256(candidate).hexdigest()}
    result["openapi_canonical_sha256"] = {
        "baseline": sha256(canonical(baseline_doc)).hexdigest(),
        "candidate": sha256(canonical(candidate_doc)).hexdigest(),
    }
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({**result["counts"], "added": len(result["added_operations"]),
                      "removed": len(result["removed_operations"]), "unclassified": result["unclassified_deltas"]}))
    if any(result[key] for key in ("missing_baseline_rows", "removed_operations",
                                  "changed_security_schemes", "unclassified_deltas")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
