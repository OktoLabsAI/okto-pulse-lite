import json
from pathlib import Path
import sys
import time

from stage_replay import Replay, serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","candidate"}
root=Path(__file__).resolve().parent
directory=root/edition
home=directory/"home"
state=json.loads((directory/"state-completed.json").read_bytes())
board=state["board"]
spec=state["spec"]
base=f"/boards/{board}/specs/{spec}"
coverage=f"{base}/coverage?graph_mode=detail"
impact=base+"/decisions/dec_preview/impact"
probe=Replay(directory)
with serve(edition,directory,home,5,[]) as probe.origin:
    first=probe.call("fixture.coverage.cold","GET",coverage)
    for attempt in range(36):
        try:
            probe.call(f"fixture.board.activate.{attempt}","POST",f"/boards/{board}/runtime/activate")
        except AssertionError:
            assert probe.cases[f"fixture.board.activate.{attempt}"]["status"]==503
        projection=probe.call(f"fixture.coverage.warm.{attempt}","GET",coverage)
        trace=(projection["projection_freshness"]["state"],len(projection["items"]))
        if attempt%6==0: print(edition,attempt,trace,flush=True)
        if trace==("unknown",33):
            print(edition,"materialized coverage",trace,flush=True)
            break
        time.sleep(4)
    decision=probe.call("fixture.impact.warm","GET",impact)
    assert decision["counts"]["confirmed_link_targets"]==4
    write_json(directory/"warm-coverage.json",probe.cases)
