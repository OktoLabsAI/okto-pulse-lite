import json
from pathlib import Path
import runpy
import sys
root=Path("D:/tmp/r5qa-5ff971bc/catalog-gates-2f61e11f")
file=root/"catalog_replay.py"
namespace={"__name__":"catalog_replay_probe","__file__": str(file)}
sys.argv=[str(file),sys.argv[1],"1"]
code=file.read_text(encoding="utf-8").split("groups = [public_files", 1)[0]
exec(compile(code, str(file), "exec"), namespace)
local=namespace["root"]
replay=namespace["replay"]
replay.cases=json.loads((local/"raw-1.json").read_bytes())
replay.ids=json.loads((local/"ids-1.json").read_bytes())
state=json.loads((local/"state-1.json").read_bytes())
failed=json.loads((local/"errors-1.json").read_bytes())
assert set(failed)=={"gates"}
assert replay.cases["checklist.history.invalid"]["status"]==400
assert replay.cases["checklist.history.invalid"]["body"]["detail"]["error_code"]=="invalid_pagination"
call=namespace["call"]
board=state["gate_board"]
spec=state["gate_spec"]
admission="/boards/"+board+"/settings/resource-gate"
admission_route="/boards/{board_id}/settings/resource-gate"
coverage="/resource-gate/specs/"+spec+"/task-coverage?board_id="+board
coverage_route="/resource-gate/specs/{spec_id}/task-coverage"
for name, enabled in (("on", True), ("off", False)):
    changed=call("resource.configure."+name, "PATCH", admission, payload={"require_spec_resource_task_coverage": enabled}, template=admission_route)
    assert changed["settings"]["require_spec_resource_task_coverage"] is enabled
    observed=call("resource.coverage."+name, "GET", coverage, template=coverage_route)
    assert observed["enabled"] is enabled
write=namespace["write_json"]
write(local/"raw-1-complete.json", replay.cases)
write(local/"validation-1-complete.json", {"checklist_invalid_pagination_status": 400, "resource_gate_modes_read": ["on", "off"], "validation_errors": []})
print(local.name, len(replay.cases), "requests with assertions")
