from pathlib import Path
import importlib
import json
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
state=read("state-completed.json")
identifiers=read("ids-legacy.json")
board=state["board"]
spec=state["spec"]
coverage=f"/boards/{board}/specs/{spec}/coverage?graph_mode=detail"
sys.argv=[str(root/"authoring.py"),edition,"completed"]
authoring=importlib.import_module("authoring")
authoring.state=state

for phase,name in ((10,"completed"),(11,"restart")):
    path=directory/f"settled-{name}.json"
    required=("coverage.first","coverage.next","coverage.detail","impact.first","impact.next","impact.full") if name=="completed" else ("coverage.detail","impact.full")
    if path.is_file():
        if all(read(path.name)[label]["body"]["projection_freshness"]["state"]=="unknown" for label in required):
            continue
        write_json(directory/f"settled-{name}-transient.json",read(path.name))
    witness=Replay(directory)
    with serve(edition,directory,home,phase,[]) as origin:
        witness.origin=origin
        for attempt in range(40):
            activation=f"fixture.activate.{attempt}"
            try:
                witness.call(activation,"POST",f"/boards/{board}/runtime/activate")
            except AssertionError:
                assert witness.cases[activation]["status"]==503
            warm=witness.call(f"fixture.coverage.{attempt}","GET",coverage)
            if (warm["projection_freshness"]["state"],len(warm["items"]))==("unknown",33):
                break
            time.sleep(2)
        else:
            raise RuntimeError(f"{edition} graph did not reach the materialized fixture during {name}")
        cursor_rejections=[]
        transient_readbacks=[]
        for page_attempt in range(18):
            authoring.r=Replay(directory)
            authoring.r.origin=origin
            authoring.r.ids=identifiers
            authoring.reads={}
            try:
                authoring.analytics()
            except AssertionError:
                stale=[(name, row) for name,row in authoring.r.cases.items()
                       if name in {"coverage.next","impact.next"} and row["status"]==409
                       and row["body"]["detail"]["code"] in {"spec_coverage_cursor_stale","decision_impact_cursor_stale"}]
                if not stale:
                    raise
                cursor_rejections.extend(stale)
                time.sleep(2)
            else:
                states={label:authoring.r.cases[label]["body"]["projection_freshness"]["state"] for label in required}
                if all(state=="unknown" for state in states.values()):
                    break
                transient_readbacks.append(states)
                time.sleep(2)
        else:
            raise RuntimeError(f"{edition} pagination did not yield a stable checkpoint during {name}")
        write_json(directory/f"settled-{name}-cursor-rejections.json",cursor_rejections)
        write_json(directory/f"settled-{name}-transient-readbacks.json",transient_readbacks)
        assert authoring.r.cases["coverage.detail"]["body"]["projection_freshness"]["state"]=="unknown"
        assert len(authoring.r.cases["coverage.detail"]["body"]["items"])==33
        write_json(directory/f"settled-{name}.json",authoring.r.cases)
        write_json(directory/f"settled-{name}-readiness.json",witness.cases)
        print(edition,name,len(authoring.r.cases),"observations at 33 coverage items",flush=True)
