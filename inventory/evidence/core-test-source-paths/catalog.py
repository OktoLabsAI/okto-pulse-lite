from importlib import import_module
import json
from pathlib import Path
import sys

namespace, destination = sys.argv[1:]
server = import_module(namespace + ".mcp.server")
assert Path(server.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
native = set(server._CODE_TRACEABILITY_TOOL_NAMES)
registered = {tool.name for tool in server.mcp.iter_tools()}
Path(destination).write_text(json.dumps({
    "native_names": sorted(native),
    "missing_registrations": sorted(native - registered),
    "retired_legacy_mutation_registered": "okto_pulse_classify_legacy_code_evidence" in registered,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(len(native), len(native - registered))
