from pathlib import Path
import importlib
import json
import shutil
import subprocess
import sys
import time

from stage_replay import Replay, serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","candidate"}
root=Path(__file__).resolve().parent
directory=root/edition
home=directory/"home"
def read(name):
    return json.loads((directory/name).read_bytes())

old=read("raw-completed.json")
assert old["coverage.next"]["status"]==409
assert old["coverage.next"]["body"]["detail"]["code"]=="spec_coverage_cursor_stale"
shutil.copyfile(directory/"raw-completed.json",directory/"raw-completed-with-stale-cursor.json")
with serve(edition,directory,home,3,[]) as origin:
    write_json(directory/"ready-1.json",{"origin":origin})
    sys.argv=[str(root/"authoring.py"),edition,"completed"]
    fixture=importlib.import_module("authoring")
    fixture.state=read("state-completed.json")
    identifiers=read("ids-completed.json")
    reads=read("reads-legacy.json")
    failures=[]
    for attempt in range(8):
        fixture.r=Replay(directory)
        fixture.r.origin=origin
        fixture.r.ids=identifiers
        fixture.reads=reads.copy()
        try:
            fixture.analytics()
        except AssertionError as error:
            if not any(name in fixture.r.cases and fixture.r.cases[name]["status"]==409
                       for name in ("coverage.next","impact.next")):
                raise
            failures.append(fixture.r.cases)
            time.sleep(1)
        else:
            break
    else:
        raise RuntimeError("Coverage or Decision impact cursor remained stale") 
    write_json(directory/"cursor-retries.json",failures)
    write_json(directory/"raw-completed.json",old | fixture.r.cases)
    write_json(directory/"reads-legacy.json",fixture.reads)
with serve(edition,directory,home,4,[]) as origin:
    write_json(directory/"ready-2.json",{"origin":origin})
    subprocess.run([sys.executable,"-B",str(root/"authoring.py"),edition,"restart"],cwd=root,
                   timeout=240,check=True)
assert not read("errors-restart.json")
