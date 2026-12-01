"""Complete native reads and prove the refinement override at the expected version."""
import json
import sys
import traceback
sys.argv.append("complete")
import stage_cycles as s
root=s.root
for name in ("ids","state","reads"):
    data=json.loads((root/f"{name}-finish.json").read_bytes())
    if name=="ids":
        s.replay.ids=data
    else:
        setattr(s,name,data)
previous=json.loads((root/"raw-finish.json").read_bytes())
ref=s.state["refinement"]
url=f"/refinements/{ref}"
route="/refinements/{refinement_id}"

def promote_refinement():
    board=s.state["board"]
    patch=s.call("fixture.board.policy",f"/boards/{board}","/boards/{board_id}",method="PATCH",
          payload={"settings":{"allow_agent_self_answering":True}})
    assert patch["settings"]["allow_agent_self_answering"] is True
    fresh=s.call("fixture.refinement.current_state",url,route)
    if fresh["status"]=="draft":
        question=s.state["refinement_question"]
        s.call("fixture.refinement.answer_after_policy",url+f"/qa/{question}/answer",route+"/qa/{qa_id}/answer",
               method="POST",payload={"answer":"Keep the explicit filter."})
        assert s.call("fixture.refinement.review_after_policy",url+"/move",route+"/move",method="POST",
                      payload={"status":"review"})["status"]=="review"
        s.ambiguity("refinement",ref,"first")
    assert s.state.get("refinement_receipt_first")
    result=s.state["refinement_receipt_first"]
    s.quality("refinement",ref,"current",remember=True)
    s.audit("refinement",ref,result,"current",remember=True)
    s.audit("refinement",ref,s.MISSING,"missing",status=404)
    status_now=s.call("fixture.refinement.review_state",url,route)
    assert status_now["status"]=="review"
    patch={"skip_ambiguity_gate":True,"reason":"The review fixture is intentionally scoped.",
        "expected_refinement_version":status_now["version"],"expected_refinement_edition":status_now["edition"]}
    refused=s.call("refinement.skip.before_approval",url+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",
             method="PATCH",payload=patch,status=409)
    assert refused["detail"]["error_code"]=="refinement_ambiguity_skip_status_conflict"
    approved=s.call("fixture.refinement.approved",url+"/move",route+"/move",method="POST",payload={"status":"approved"},status=None)
    assert s.replay.cases["fixture.refinement.approved"]["status"]==200 and approved["status"]=="approved",approved
    patch.update(expected_refinement_version=approved["version"],expected_refinement_edition=approved["edition"])
    stale=s.call("refinement.skip.stale",url+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",
                 payload={**patch,"expected_refinement_version":approved["version"]+10},status=409)
    assert stale["detail"]["error_code"]=="version_conflict"
    saved=s.call("refinement.skip.enable",url+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",payload=patch)
    assert saved["skipped"] is True
    s.bind("skip_activity",saved["activity_id"])
    s.cycle("refinement",ref,"after_override")
    s.audit("refinement",ref,result,"with_override",remember=True)
    assert s.call("refinement.snapshots.empty",url+"/snapshots",route+"/snapshots")==[]
    done=s.call("fixture.refinement.done",url+"/move",route+"/move",method="POST",payload={"status":"done"},status=None)
    assert s.replay.cases["fixture.refinement.done"]["status"]==200 and done["status"]=="done",done
    rows=s.call("refinement.snapshots",url+"/snapshots",route+"/snapshots",remember=True)
    item,=rows
    s.bind("refinement_snapshot",item["id"])
    assert item["version"]<=done["version"]
    s.cycle("refinement",ref,"completed",remember=True)
    s.quality("refinement",ref,"after_done",remember=True)
    s.reads.pop("refinement.quality.current",None)

def complete_reads():
    idea=s.state["idea"]
    rows=s.call("ideation.snapshots.readback",f"/ideations/{idea}/snapshots","/ideations/{ideation_id}/snapshots",remember=True)
    assert rows==previous["ideation.snapshots"]["body"]
    assert rows[0]["version"]+1==previous["ideation.move.done"]["body"]["version"]
    s.cycle("ideation",idea,"completed",remember=True)
    spec=s.state["spec"]
    body={"board_id":s.state["board"],"subjects":[{"subject_type":"spec","subject_id":spec},
          {"subject_type":"spec","subject_id":s.MISSING},{"subject_type":"spec_collection","subject_id":s.state["board"]}]}
    s.call("workspace.final","/workspace-revisions/query",method="POST",payload=body,remember=True)
    s.reads.pop("workspace.after",None)
    for name in ("refinement.audit.current","ideation.quality.current"):
        s.reads.pop(name,None)

errors={}
for work in (promote_refinement,complete_reads):
    try:
        work()
    except Exception:
        errors[work.__name__]=traceback.format_exc()
        print(errors[work.__name__],flush=True)
for name,data in (("raw",s.replay.cases),("ids",s.replay.ids),("state",s.state),("reads",s.reads),("errors",errors)):
    s.write_json(root/f"{name}-complete.json",data)
print(s.edition,len(s.replay.cases),"completion cases",len(errors),"group errors",flush=True)
