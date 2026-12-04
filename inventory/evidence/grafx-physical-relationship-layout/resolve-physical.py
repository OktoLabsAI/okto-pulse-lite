"""Exercise the installed Grafx adapter's directed relationship bindings."""
from hashlib import sha256
from importlib import import_module
from itertools import product
import json
from pathlib import Path
import sys

edition, output = sys.argv[1:]
assert edition in {"tagged", "lite"}
community, core = ("okto_pulse.community", "okto_pulse.core") if edition == "tagged" else ("pulse_lite", "core")
module_names = {
    "layout": community + ".adapters.grafx_relationship_layout",
    "manifest": community + ".adapters.grafx_schema_manifest",
    "schema": core + ".kg.schema_contract",
}
modules = {name: import_module(module) for name, module in module_names.items()}
layout, manifest, schema = (modules[name] for name in ("layout", "manifest", "schema"))
errors = import_module(core + ".kg.interfaces.graph_errors")
prefix = Path(sys.prefix).resolve()
module_digests = {}
normalized_digests = {}
for name, module in modules.items():
    source = Path(module.__file__).resolve(strict=True)
    assert source.is_relative_to(prefix)
    contents = source.read_bytes()
    module_digests[name] = sha256(contents).hexdigest()
    normalized_digests[name] = sha256(contents.replace(b"\r\n", b"\n")).hexdigest()
declared = layout.PULSE_RELATIONSHIP_LAYOUT
tables = [(entry.logical_type, entry.from_type, entry.to_type, entry.physical_table) for entry in declared.entries]
assert tables == [(table.logical_relationship, table.from_table, table.to_table, table.name)
                  for table in manifest.build_grafx_schema_manifest().relationships]
assert len({row[3] for row in tables}) == len(tables)
names = sorted({row[0] for row in tables})
nodes = list(schema.NODE_TYPES)
decisions = []
for name, origin, target in product([*names, "__unknown_r5_relationship__"], nodes, nodes):
    try:
        table = layout.resolve_relationship_table(name, origin, target)
    except errors.GraphCapabilityUnavailable as failure:
        assert failure.details == {"backend": "okto_grafx", "operation": "logical_relationship_layout",
                                   "reason": "unknown_endpoint_pair", "logical_type": name,
                                   "from_type": origin, "to_type": target}
        table = None
    decisions.append([name, origin, target, table])
assert sum(row[-1] is not None for row in decisions) == len(tables)
result = {"edition": edition, "module_sha256": module_digests, "module_sha256_lf": normalized_digests,
          "node_types": nodes,
          "physical_relationships": sorted(tables), "decisions": decisions, "original_stores_used": False}
Path(output).write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
print(edition, len(tables), "physical relationships and", len(decisions), "directed calls")

