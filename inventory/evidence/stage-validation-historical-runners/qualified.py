"""Resume with the common review and approval path and add entity-export round trips."""
import json
import sys
import traceback

sys.argv.append("qualified")
import stage_cycles as s
root=s.root
s.state=json.loads((root/"state-resume.json").read_bytes())
s.replay.ids=json.loads((root/"ids-resume.json").read_bytes())
s.reads=json.loads((root/"reads-resume.json").read_bytes())

def admit(label,identity):
    for stage in ("review","approved","evaluating"):
        r=s.move_idea(f"{label}_{stage}",identity,stage,status=None)
        assert s.replay.cases[f"ideation.move.{label}_{stage}"]["status"]==200 and r["status"]==stage,(stage,r)

def qualify_ideas():
    main=s.create_idea("shared","Durable validation shared path")
    tested=s.bind("common_idea",main["id"])
    s.state["idea"]=tested
    control=s.create_idea("shared_control","Shared resource gate control")
    blocked=s.bind("common_blocked_idea",control["id"])
    s.state["blocked_idea"]=blocked
    s.quality("ideation",tested,"shared_empty",status=404)
    s.resource_na("ideation",tested)
    admit("main",tested)
    s.evaluate("shared_invalid",tested,invalid=True)
    score=s.evaluate("shared_valid",tested)
    assert [score["scope_assessment"][key] for key in ("domains","ambiguity","dependencies")]==[2,2,3]
    result=s.ambiguity("ideation",tested,"first")
    assert s.cycle("ideation",tested,"assessed")["current_result"]["result_id"]==result
    s.audit("ideation",tested,result,"current",remember=True)
    s.audit("ideation",tested,s.MISSING,"missing",status=404)
    s.quality("ideation",tested,"current",remember=True)
    done=s.move_idea("done",tested,"done",status=None)
    assert done["status"]=="done",done
    rows=s.call("ideation.snapshots",f"/ideations/{tested}/snapshots","/ideations/{ideation_id}/snapshots",remember=True)
    snapshot,=rows
    if snapshot.get("id"):
        s.bind("ideation_snapshot",snapshot["id"])
    assert snapshot["version"]==done["version"]
    s.cycle("ideation",tested,"completed",remember=True)
    admit("resource_control",blocked)
    payload={"domains":"2","domains_justification":"One feature","ambiguity":"1",
             "ambiguity_justification":"No ambiguity remains","dependencies":"2","dependencies_justification":"Two paths"}
    scored=s.call("fixture.control.score",f"/ideations/{blocked}/evaluate","/ideations/{ideation_id}/evaluate",method="POST",payload=payload)
    refusal=s.move_idea("resource_refused",blocked,"done",status=None)
    assert s.replay.cases["ideation.move.resource_refused"]["status"] in (409,500,400),refusal
    assert s.call("fixture.resource_control.read",f"/ideations/{blocked}","/ideations/{ideation_id}")["status"]=="evaluating"

def entity_exports():
    fixture=s.create_idea("export","Export layout proof")
    entity=s.bind("export_idea",fixture["id"])
    prefix=f"/boards/{s.state['board']}/entity-exports/ideation/{entity}"
    route="/boards/{board_id}/entity-exports/{entity_type}/{entity_id}"
    base={"scope":"current","sections":["base"]}
    def preflight(name,*,remember=False):
        return s.call("export.preflight."+name,prefix+"/preflight",route+"/preflight",method="POST",
                      payload=base,remember=remember)
    old=preflight("initial")
    assert old["identity"]["entity_id"]==entity and old["formats"]==["markdown","html"]
    new_title="Export layout proof revised"
    changed=s.call("fixture.export.change",f"/ideations/{entity}","/ideations/{ideation_id}",
                   method="PATCH",payload={"title":new_title})
    assert changed["title"]==new_title
    stale=s.call("export.download.stale",prefix+"/download",route+"/download",method="POST",status=409,
        payload={**base,"format":"markdown","expected_snapshot_fingerprint":old["snapshot_fingerprint"]})
    assert stale["detail"]["code"]=="entity_export_snapshot_changed"
    current=preflight("current",remember=True)
    token=current["snapshot_fingerprint"]
    stale_token=stale["detail"]["details"]["current_snapshot_fingerprint"]
    assert token==stale_token!=old["snapshot_fingerprint"]
    s.bind("old_export_fingerprint",old["snapshot_fingerprint"])
    s.bind("export_fingerprint",token)
    for fmt in ("markdown","html"):
        result=s.call("export.download."+fmt,prefix+"/download",route+"/download",method="POST",document=True,
               payload={**base,"format":fmt,"expected_snapshot_fingerprint":token})
        assert new_title in result["document"]
        assert result["headers"]["X-Export-Snapshot-Fingerprint"]==token
        assert result["headers"]["Cache-Control"]=="private, no-store"
        assert "attachment" in result["headers"]["Content-Disposition"]
        if fmt=="html":
            assert result["headers"]["Content-Security-Policy"]
            assert "<script" not in result["document"]
    s.call("export.preflight.missing",prefix.replace(entity,s.MISSING)+"/preflight",route+"/preflight",
           method="POST",payload=base,status=404)

def workspace_final():
    spec=s.state["spec"]
    body={"board_id":s.state["board"],"subjects":[{"subject_type":"spec","subject_id":spec},
          {"subject_type":"spec","subject_id":s.MISSING},{"subject_type":"spec_collection","subject_id":s.state["board"]}]}
    r=s.call("workspace.final","/workspace-revisions/query",method="POST",payload=body,remember=True)
    assert r["subjects"][1]["token"] is None

errors={}
for case in [qualify_ideas,s.refinement_work,entity_exports,workspace_final]:
    try:
        case()
    except Exception:
        errors[case.__name__]=traceback.format_exc()
        print(errors[case.__name__],flush=True)
for key,value in (("raw",s.replay.cases),("reads",s.reads),("state",s.state),("ids",s.replay.ids),("errors",errors)):
    s.write_json(root/f"{key}-qualified.json",value)
print(s.edition,len(s.replay.cases),"updated qualification cases",len(errors),"fixture errors",flush=True)
