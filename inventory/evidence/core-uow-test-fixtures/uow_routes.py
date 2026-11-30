"""Inspect the unit-of-work dependency on the installed native REST routers."""
from importlib import import_module
import json
from pathlib import Path
import sys

core, community, destination = sys.argv[1:]
get_db = import_module(f"{core}.infra.database").get_db
get_unit_of_work = import_module(f"{community}.api.deps").get_unit_of_work

result = {}
for name in ("cards", "ideations", "refinements"):
    module = import_module(f"{community}.api.{name}")
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    routes = []
    for route in module.router.routes:
        dependencies = {dep.call for dep in route.dependant.dependencies}
        routes.append({
            "path": route.path,
            "methods": sorted(route.methods),
            "uses_uow": get_unit_of_work in dependencies,
            "uses_raw_session": get_db in dependencies,
        })
    assert routes and all(not route["uses_raw_session"] for route in routes)
    result[name] = routes
Path(destination).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print({name: {"routes": len(rows), "uses_uow": sum(row["uses_uow"] for row in rows)} for name, rows in result.items()})
