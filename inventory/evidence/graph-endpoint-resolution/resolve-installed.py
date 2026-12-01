"""Enumerate directed endpoint resolution in an installed Core package."""
from hashlib import sha256
from importlib import import_module
from itertools import product
import json
from pathlib import Path
import sys

role, output = sys.argv[1:]
assert role in {"tagged", "lite"}
prefix = {"tagged": "okto_pulse.core", "lite": "core"}[role]
schema = import_module(prefix + ".kg.schema_contract")
source = Path(schema.__file__).resolve()
assert source.is_relative_to(Path(sys.prefix).resolve() / "Lib/site-packages")
node_types = list(schema.NODE_TYPES)
names = sorted({entry[0] for entry in (*schema.REL_TYPES, *schema.MULTI_REL_TYPES)})
declared = {name: list(schema.relationship_endpoint_pairs(name)) for name in names}
assert len(node_types) == 11 and len(names) == 16 and sum(map(len, declared.values())) == 85
outcomes = []
for name, first, second in product([*names, "__unknown_r5_relationship__"], [None, *node_types], [None, *node_types]):
    pairs = declared.get(name, [])
    allowed = (first, second) in pairs or (first is None and second is None and len(pairs) == 1)
    try:
        result = schema.resolve_relationship_endpoint_pair(name, from_type=first, to_type=second)
    except ValueError as error:
        assert not allowed, (name, first, second, str(error))
        outcomes.append((name, first, second, "denied", str(error)))
    else:
        assert allowed and result == (pairs[0] if first is None else (first, second))
        outcomes.append((name, first, second, "resolved", result))
raw = json.dumps({"schema": schema.SCHEMA_VERSION, "node_types": node_types, "pairs": declared, "results": outcomes},
                 separators=(",", ":"), ensure_ascii=False).encode()
destination = Path(output)
destination.write_bytes(raw)
print(json.dumps({
    "edition": role, "package_module_sha256": sha256(source.read_bytes()).hexdigest(),
    "result_sha256": sha256(raw).hexdigest(), "cases": len(outcomes),
    "resolved": sum(row[3] == "resolved" for row in outcomes),
    "denied": sum(row[3] == "denied" for row in outcomes),
}))
