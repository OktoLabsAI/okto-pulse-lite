"""Read accepted evidence and complete the tagged workflow in the same homes."""
import json
import sys
import traceback

sys.argv.append("finish")
import stage_cycles as s
root=s.root
for name in ("ids","state","reads"):
    content=json.loads((root/f"{name}-qualified.json").read_bytes())
    if name=="ids":
        s.replay.ids=content
    else:
        setattr(s,name,content)

def finish_ideation():
    tested=s.state["idea"]
    result=s.ambiguity("ideation",tested,"first")
    assert s.cycle("ideation",tested,"assessed")["current_result"]["result_id"]==result
    s.audit("ideation",tested,result,"current",remember=True)
    s.audit("ideation",tested,s.MISSING,"missing",status=404)
    s.quality("ideation",tested,"current",remember=True)
    done=s.move_idea("done",tested,"done",status=None)
    assert s.replay.cases["ideation.move.done"]["status"]==200 and done["status"]=="done",done
    rows=s.call("ideation.snapshots",f"/ideations/{tested}/snapshots","/ideations/{ideation_id}/snapshots",remember=True)
    row,=rows
    if row.get("id"):
        s.bind("ideation_snapshot",row["id"])
    assert row["version"]==done["version"]
    s.cycle("ideation",tested,"completed",remember=True)

def resource_control():
    blocked=s.state["blocked_idea"]
    for stage in ("review","approved","evaluating"):
        moved=s.move_idea("control_"+stage,blocked,stage,status=None)
        assert s.replay.cases["ideation.move.control_"+stage]["status"]==200 and moved["status"]==stage,moved
    scores={"domains":"2","domains_justification":"One feature","ambiguity":"1",
            "ambiguity_justification":"No ambiguity remains","dependencies":"2","dependencies_justification":"Two paths"}
    s.call("fixture.control.score",f"/ideations/{blocked}/evaluate","/ideations/{ideation_id}/evaluate",method="POST",payload=scores)
    response=s.move_idea("resource_refused",blocked,"done",status=None)
    assert s.replay.cases["ideation.move.resource_refused"]["status"] in (409,500),response
    assert s.call("fixture.resource_control.read",f"/ideations/{blocked}","/ideations/{ideation_id}")["status"]=="evaluating"

errors={}
for work in (finish_ideation,s.refinement_work,resource_control):
    try:
        work()
    except Exception:
        errors[work.__name__]=traceback.format_exc()
        print(errors[work.__name__],flush=True)
for name,content in (("raw",s.replay.cases),("ids",s.replay.ids),("state",s.state),("reads",s.reads),("errors",errors)):
    s.write_json(root/f"{name}-finish.json",content)
print(s.edition,len(s.replay.cases),"finished cases",len(errors),"group errors",flush=True)
