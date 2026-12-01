"""Read every Code Traceability phase selection from the installed Core."""
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys

root, output = sys.argv[1:]
prefix = Path(sys.prefix).resolve()
mod = importlib.import_module(root + ".services.code_traceability_gate")
enums = importlib.import_module(root + ".domain.enums")
main = importlib.import_module(root + ".services.main")
sources = {}
for key, module in (("selector", mod), ("enums", enums), ("service", main)):
    file = Path(module.__file__).resolve()
    assert file.is_relative_to(prefix), file
    sources[key] = sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
results = {}
for entity in ("refinement", "spec", "card"):
    status = getattr(enums, entity.capitalize() + "Status")
    subject = mod.CodeTraceabilitySubjectType(entity)
    outcomes = results[entity] = {}
    for source in status:
        for target in status:
            state = source.value + "->" + target.value
            try:
                phases = mod.phases_for_transition(subject, source.value, target.value)
            except ValueError as error:
                outcomes[state] = {"error": str(error)}
            else:
                outcomes[state] = [phase.value for phase in phases]
Path(output).write_text(json.dumps({"sources": sources, "results": results}, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
print({key: len(value) for key, value in results.items()})

