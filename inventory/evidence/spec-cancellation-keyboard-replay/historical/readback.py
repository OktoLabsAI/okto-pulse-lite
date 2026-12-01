import json
from pathlib import Path
import re
import sys
from urllib.request import ProxyHandler, build_opener

root=Path(__file__).resolve().parent
stage=root/"candidate"
fixture=json.loads((stage/"fixture.json").read_bytes())
origin=fixture["url"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+",origin)
with build_opener(ProxyHandler({})).open(origin+"/api/v1/specs/"+fixture["draft_id"],timeout=15) as response:
    data=json.loads(response.read())
assert data["status"]=="draft"
phase=sys.argv[1]
assert phase in {"before","after"}
(stage/("spec-"+phase+".json")).write_text(json.dumps(data,sort_keys=True,indent=2)+"\n",encoding="utf8")
if phase=="after":
    assert (stage/"spec-before.json").read_bytes()==(stage/"spec-after.json").read_bytes()
print(phase, data["status"], data["version"], data["edition"])

