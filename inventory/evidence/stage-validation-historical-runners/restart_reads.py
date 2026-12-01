"""Retain identical post-restart reads across the two installed packages."""
import json
import sys
import traceback
sys.argv.append("restart")
import stage_cycles as s
root=s.root
reads=json.loads((root/"reads-paired.json").read_bytes())
errors={}
for name,params in reads.items():
    try:
        s.call(name+".restart",**params)
    except Exception:
        errors[name]=traceback.format_exc()
        print(errors[name],flush=True)
s.write_json(root/"raw-after-restart.json",s.replay.cases)
s.write_json(root/"errors-after-restart.json",errors)
print(s.edition,len(s.replay.cases),"restart reads",len(errors),"errors",flush=True)
if errors:
    raise SystemExit(1)
