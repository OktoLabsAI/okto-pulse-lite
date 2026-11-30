from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import json, sys

repo, work, wheel_root = map(Path,sys.argv[1:4])
edition=sys.argv[4]
sys.path.insert(0,str(repo/"scripts"))
from verify_lite_standard_followups import verify_file

if edition=="lite":
 report=json.loads((repo/"inventory/r5-current-generated-frontend-review.json").read_bytes())
 selected=[report["wheel"]]
 prefixes=("core/","pulse_lite/")
else:
 report=json.loads((repo/"inventory/r5-spec-missing-link-policy-restart.json").read_bytes())
 selected=list(report["tagged_wheels"].values())
 prefixes=("okto_pulse/",)

records=[]
for proof in selected:
 wheel=verify_file(repo,proof)
 with ZipFile(wheel) as source:
   members=[name for name in source.namelist() if name.startswith(prefixes) and not name.endswith("/")]
   assert members and all((wheel_root/name).read_bytes()==source.read(name) for name in members)
 records.append({"wheel":wheel.name,"sha256":proof["sha256"],"members":len(members)})
evidence={"edition":edition,"packages":records,"original_stores_used":False}
(work/"installed.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8",newline="\n")
print(edition,sum(item["members"] for item in records), "identical installed Python package members")
