"""Replay the supported Approved-stage assessment and audited override on both editions."""
import atexit
import json
import sys
sys.argv.append("paired")
import stage_cycles as s
root=s.root
atexit.register(lambda: s.write_json(root/"raw-paired-last-attempt.json",s.replay.cases))
for key in ("state","ids","reads"):
    data=json.loads((root/f"{key}-complete.json").read_bytes())
    if key=="ids":
        s.replay.ids=data
    else:
        setattr(s,key,data)
for name in list(s.reads):
    if name.startswith("refinement.") and not name.startswith("refinement.research."):
        s.reads.pop(name)
s.bind("quality_refinement",s.new_refinement("validation",s.state["idea"])["id"])
ref=s.state["quality_refinement"]
uri=f"/refinements/{ref}"
route="/refinements/{refinement_id}"
s.resource_na("refinement",ref)
s.quality("refinement",ref,"empty",status=404)
review=s.call("fixture.refinement.pair_review",uri+"/move",route+"/move",method="POST",payload={"status":"review"})
assert review["status"]=="review"
details={"skip_ambiguity_gate":True,"reason":"An audited exception for the controlled fixture.",
         "expected_refinement_version":review["version"],"expected_refinement_edition":review["edition"]}
rejected=s.call("refinement.skip.before_approval",uri+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",payload=details,status=409)
assert rejected["detail"]=={"error_code":"refinement_ambiguity_skip_status_conflict","retryable":False}
approved=s.call("fixture.refinement.pair_approved",uri+"/move",route+"/move",method="POST",payload={"status":"approved"})
assert approved["status"]=="approved"
details.update(expected_refinement_version=approved["version"],expected_refinement_edition=approved["edition"])
receipt=s.ambiguity("refinement",ref,"paired_final")
s.quality("refinement",ref,"approved")
s.audit("refinement",ref,receipt,"approved")
s.audit("refinement",ref,s.MISSING,"missing",status=404)
invalid=s.call("refinement.skip.stale",uri+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",
 payload={**details,"expected_refinement_version":approved["version"]+10},status=409)
assert invalid["detail"]["error_code"]=="version_conflict"
enabled=s.call("refinement.skip.enable",uri+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",payload=details)
assert enabled["skipped"] is True
s.bind("paired_skip_activity",enabled["activity_id"])
s.cycle("refinement",ref,"after_override")
assert s.call("refinement.snapshots.empty",uri+"/snapshots",route+"/snapshots")==[]
done=s.call("fixture.refinement.pair_done",uri+"/move",route+"/move",method="POST",payload={"status":"done"})
assert done["status"]=="done"
items=s.call("refinement.snapshots",uri+"/snapshots",route+"/snapshots",remember=True)
snapshot,=items
s.bind("paired_refinement_snapshot",snapshot["id"])
assert snapshot["version"]==done["version"]
s.audit("refinement",ref,receipt,"with_override",remember=True)
s.cycle("refinement",ref,"completed",remember=True)
s.quality("refinement",ref,"after_done",remember=True)
spec=s.state["spec"]
body={"board_id":s.state["board"],"subjects":[{"subject_type":"spec","subject_id":spec},
       {"subject_type":"spec","subject_id":s.MISSING},{"subject_type":"spec_collection","subject_id":s.state["board"]}]}
s.call("workspace.final","/workspace-revisions/query",method="POST",payload=body,remember=True)
for name,data in (("raw",s.replay.cases),("ids",s.replay.ids),("state",s.state),("reads",s.reads)):
    s.write_json(root/f"{name}-paired.json",data)
print(s.edition,len(s.replay.cases),"Approved-stage refinement and audit cases",flush=True)
