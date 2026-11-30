"""Exercise installed Ideation, Refinement and validation management with disposable fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import traceback
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError

sys.path.insert(0,"D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

edition, phase = sys.argv[1:3]
root = Path(__file__).resolve().parent / edition
replay = Replay(root)
replay.origin = json.loads((root/("ready-2.json" if phase=="restart" else "ready-1.json")).read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+",replay.origin)
state={}
reads={}

def call(name,path,route=None,*,method="GET",payload=None,status=200,query=None,remember=False,document=False):
    url=path
    if query:
        url+="?"+urlencode(query)
    operation="/api/v1"+(route or path)
    if status is not None and not document:
        result=replay.call(name,method,url,status,payload,operation)
    else:
        request=Request(replay.origin+"/api/v1"+url,
                        data=None if payload is None else json.dumps(payload).encode(),
                        headers={"Content-Type":"application/json"},method=method)
        try:
            response=opener.open(request,timeout=45)
        except HTTPError as exception:
            response=exception
        with response:
            encoded=response.read()
            media=response.headers.get("Content-Type","")
            if media.startswith("application/json"):
                result=json.loads(encoded)
            elif not document or response.status!=200:
                result=encoded.decode("utf-8")
            else:
                result={"document":encoded.decode("utf-8"),"headers":{
                    header:response.headers[header]
                    for header in ("Content-Type","Content-Disposition","Cache-Control","Content-Security-Policy",
                                   "X-Content-Type-Options","Referrer-Policy","X-Export-Snapshot-Fingerprint","ETag")
                    if header in response.headers}}
            replay.cases[name]={"method":method,"route":operation,"status":response.status,"body":result}
            if status is not None:
                assert response.status==status,(name,status,response.status,str(result)[:650])
    if remember:
        reads[name]={"path":path,"route":route,"method":method,"payload":payload,"query":query}
    return result

def bind(label,identity):
    assert isinstance(identity,str) and identity and identity not in replay.ids
    replay.ids[identity]=label
    state[label]=identity
    return identity

def create_idea(label,title):
    return call("ideation.create."+label, f"/boards/{state['board']}/ideations","/boards/{board_id}/ideations",
        method="POST",status=201,payload={"title":title,"description":"Fixture for installed validation.",
          "problem_statement":"A deterministic local comparison needs an authored problem.",
          "proposed_approach":"Compare immutable observations after restart.","labels":["qualified"]})

def move_idea(label,ideation,target,*,status=200,reason=None):
    mode={"status":target}
    if reason:
        mode["cancellation_reason"]=reason
    return call("ideation.move."+label,f"/ideations/{ideation}/move","/ideations/{ideation_id}/move",
        method="POST",status=status,payload=mode)

def evaluate(label,idea,*,invalid=False):
    scores={"domains":"2","domains_justification":"One local feature","ambiguity":"2",
             "ambiguity_justification":"Clarify edge cases","dependencies":"3","dependencies_justification":"Three paths"}
    if invalid:
        scores["domains"]="99"
    return call("ideation.evaluate."+label,f"/ideations/{idea}/evaluate","/ideations/{ideation_id}/evaluate",
        method="POST",status=422 if invalid else 200,payload=scores)

def resource_na(kind,identity):
    for category in ("architecture","mockup","knowledge_base"):
        call(f"fixture.{kind}.na.{category}",f"/resource-gate/{kind}/{identity}/not-applicable",
             "/resource-gate/{entity_type}/{entity_id}/not-applicable",method="POST",
             payload={"resource_type":category,"justification":"This metadata-only fixture has no applicable resource."},
             query={"board_id":state["board"]})

def new_refinement(label,idea,*,status=201):
    return call("refinement.create."+label,f"/ideations/{idea}/refinements","/ideations/{ideation_id}/refinements",
        method="POST",status=status,payload={"ideation_id":idea,"title":"Qualified refinement",
            "description":"Local review fixture.","in_scope":["Compare durable draft metadata"],"delivery_context":"greenfield"})

def cycle(kind,identity,name,*,status=200,remember=False,query=None):
    return call(f"{kind}.cycle.{name}",f"/{kind}s/{identity}/validation-cycle",f"/{kind}s/{{subject_id}}/validation-cycle",
                status=status,remember=remember,query=query)

def audit(kind,identity,result,name,*,status=200,remember=False):
    return call(f"{kind}.audit.{name}",f"/{kind}s/{identity}/validation-cycle/results/{result}/technical-audit",
          f"/{kind}s/{{subject_id}}/validation-cycle/results/{{result_id}}/technical-audit",status=status,remember=remember,
          query={"result_type":"requirement_lint" if kind=="spec" else "ambiguity_assessment"})

def quality(kind,identity,name,*,remember=False,status=200):
    return call(f"{kind}.quality.{name}",f"/{kind}s/{identity}/quality-assessments/current",
                f"/{kind}s/{{{kind}_id}}/quality-assessments/current",remember=remember,status=status,
                query={"assessment_kind":"ambiguity"})

def ambiguity(kind,identity,label,score=0):
    current=cycle(kind,identity,"before_"+label)
    fence=current["submission_fence"]
    data={"assessment_kind":"ambiguity","idempotency_key":"r5-"+kind+"-"+label,
          "expected_subject_version":fence["expected_subject_version"],
          "expected_subject_edition":fence["expected_validation_edition"],
          "expected_head_revision":fence["expected_head_revision"],
          "assessment":{"score":score,"summary":"Independent fixture ambiguity review."}}
    route=f"/{kind}s/{{{kind}_id}}/quality-assessments"
    a=call("fixture."+kind+".record_"+label,f"/{kind}s/{identity}/quality-assessments",route,
           method="POST",status=201,payload=data)
    assert a["status"]=="accepted"
    return bind(f"{kind}_receipt_{label}",a["result_id"])

MISSING="8ddb72da-dff6-4086-b7ae-66f53d00288d"

def setup():
    board=call("fixture.board","/boards",method="POST",status=201,payload={"name":"Installed stage preservation"})
    bind("board",board["id"])
    item=create_idea("primary","Durable validation design")
    bind("idea",item["id"])
    blocked=create_idea("blocked","Resource gate transition control")
    bind("blocked_idea",blocked["id"])
    spec=call("fixture.spec",f"/boards/{state['board']}/specs","/boards/{board_id}/specs",
              method="POST",status=201,payload={"title":"Requirement lint audit fixture",
                "delivery_context":"greenfield","functional_requirements":[{"text":"Render the authored status."}]})
    bind("spec",spec["id"])

def ideation_work():
    idea,blocked=state["idea"],state["blocked_idea"]
    new_refinement("before_done",idea,status=400)
    quality("ideation",idea,"empty",status=404)
    resource_na("ideation",idea)
    assert move_idea("evaluating",idea,"evaluating")["status"]=="evaluating"
    evaluate("invalid",idea,invalid=True)
    scored=evaluate("valid",idea)
    assert [scored["scope_assessment"][name] for name in ("domains","ambiguity","dependencies")]==[2,2,3]
    result=ambiguity("ideation",idea,"first")
    current=cycle("ideation",idea,"assessed")
    assert current["current_result"]["result_id"]==result
    audit("ideation",idea,result,"current",remember=True)
    audit("ideation",idea,MISSING,"missing",status=404)
    quality("ideation",idea,"current",remember=True)
    done=move_idea("done",idea,"done")
    assert done["status"]=="done"
    snapshots=call("ideation.snapshots",f"/ideations/{idea}/snapshots","/ideations/{ideation_id}/snapshots",remember=True)
    s,=snapshots
    if s.get("id"):
        bind("ideation_snapshot",s["id"])
    assert s["version"]==done["version"]
    cycle("ideation",idea,"completed",remember=True)
    assert move_idea("control_evaluating",blocked,"evaluating")["status"]=="evaluating"
    evaluate("control_valid",blocked)
    blocked_response=move_idea("resource_refused",blocked,"done",status=None)
    assert replay.cases["ideation.move.resource_refused"]["status"] in (409,500),(blocked_response,replay.cases["ideation.move.resource_refused"])
    assert call("fixture.blocked_idea",f"/ideations/{blocked}","/ideations/{ideation_id}")["status"]=="evaluating"

def refinement_work():
    refinement=new_refinement("inherited",state["idea"])
    ref=bind("refinement",refinement["id"])
    assert refinement["ideation_id"]==state["idea"] and refinement["board_id"]==state["board"]
    assert "Parent Ideation Context" in refinement["description"]
    quality("refinement",ref,"empty",status=404)
    resource_na("refinement",ref)
    url=f"/refinements/{ref}"
    route="/refinements/{refinement_id}"
    qa=call("fixture.refinement.qa",url+"/qa",route+"/qa",method="POST",status=201,
            payload={"question":"Which filter is retained?"})
    question=bind("refinement_question",qa["id"])
    expected={"unknown":"Which filter should remain persisted?","anchor":{"anchor_type":"qa","anchor_ref":question}}
    first=call("fixture.research.append",url+"/research-decisions",route+"/research-decisions",method="POST",status=201,
               payload={"idempotency_key":"qualified-rdl-entry","entry":expected})
    entry=first["entry"]
    ledger=bind("ledger",entry["ledger_id"])
    bind("ledger_entry",entry["id"])
    latest=call("refinement.research.head",url+"/research-decisions/head",route+"/research-decisions/head",
                query={"ledger_id":ledger},remember=True)
    assert latest["entry"]==entry
    call("refinement.research.missing",url+"/research-decisions/head",route+"/research-decisions/head",
         query={"ledger_id":MISSING},status=404)
    call("fixture.refinement.answer",url+f"/qa/{question}/answer",route+"/qa/{qa_id}/answer",
         method="POST",payload={"answer":"Keep the explicit filter."})
    moved=call("fixture.refinement.review",url+"/move",route+"/move",method="POST",payload={"status":"review"})
    assert moved["status"]=="review"
    result=ambiguity("refinement",ref,"first")
    audit("refinement",ref,result,"current",remember=True)
    audit("refinement",ref,MISSING,"missing",status=404)
    quality("refinement",ref,"current",remember=True)
    fresh=call("fixture.refinement.latest",url,route)
    patch={"skip_ambiguity_gate":True,"reason":"The review fixture is intentionally scoped.",
           "expected_refinement_version":fresh["version"],"expected_refinement_edition":fresh["edition"]}
    skip=call("refinement.skip.enable",url+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",payload=patch)
    bind("skip_activity",skip["activity_id"])
    assert skip["skipped"] is True
    stale=call("refinement.skip.stale",url+"/ambiguity-gate-skip",route+"/ambiguity-gate-skip",method="PATCH",
               payload={**patch,"expected_refinement_version":patch["expected_refinement_version"]+10},status=409)
    assert stale["error_code"]=="version_conflict"
    cycle("refinement",ref,"after_override",remember=True)
    snapshots=call("refinement.snapshots.empty",url+"/snapshots",route+"/snapshots")
    assert snapshots==[]
    approved=call("fixture.refinement.approved",url+"/move",route+"/move",method="POST",payload={"status":"approved"},status=None)
    assert replay.cases["fixture.refinement.approved"]["status"]==200,approved
    done=call("fixture.refinement.done",url+"/move",route+"/move",method="POST",payload={"status":"done"},status=None)
    if replay.cases["fixture.refinement.done"]["status"]!=200:
        raise ValueError(("Refinement completion not admitted",done))
    assert done["status"]=="done"
    snapshots=call("refinement.snapshots",url+"/snapshots",route+"/snapshots",remember=True)
    item,=snapshots
    if item.get("id"):
        bind("refinement_snapshot",item["id"])
    assert item["version"]==done["version"]

def spec_work():
    spec=state["spec"]
    uri=f"/specs/{spec}"
    route="/specs/{spec_id}"
    workspace={"board_id":state["board"],"subjects":[{"subject_type":"spec","subject_id":spec},
              {"subject_type":"spec","subject_id":MISSING},{"subject_type":"spec_collection","subject_id":state["board"]}]}
    before=call("workspace.before","/workspace-revisions/query",method="POST",payload=workspace)
    assert before["subjects"][0]["token"] and before["subjects"][1]["token"] is None and before["subjects"][2]["token"]
    call("workspace.no_impersonation","/workspace-revisions/query",method="POST",payload={**workspace,"actor_id":"owner"},status=422)
    for stage in ("review","approved"):
        moved=call("fixture.spec.move_"+stage,uri+"/move",route+"/move",method="POST",payload={"status":stage},status=None)
        assert replay.cases["fixture.spec.move_"+stage]["status"]==200 and moved["status"]==stage,moved
    preflight=call("fixture.spec.lint_preflight",uri+"/requirement-lint/preflight",route+"/requirement-lint/preflight")
    fence=preflight["submission_fence"]
    payload={"assessment_kind":"requirement_lint","idempotency_key":"r5-current-lint","ruleset_digest":preflight["ruleset_digest"],
             "expected_subject_version":fence["expected_subject_version"],
             "expected_subject_edition":preflight["subject_edition"],"expected_head_revision":fence["expected_head_revision"],
             "assessment":{"score":0,"summary":"No advisory lint findings in the fixture.","findings":[]}}
    saved=call("fixture.spec.lint_record",uri+"/requirement-lint",route+"/requirement-lint",method="POST",payload=payload,status=201)
    result=bind("lint_receipt",saved["result_id"])
    audit("spec",spec,result,"current",remember=True)
    audit("spec",spec,MISSING,"missing",status=404)
    after=call("workspace.after","/workspace-revisions/query",method="POST",payload=workspace,remember=True)
    assert after["subjects"][0]["token"]["revision"]>before["subjects"][0]["token"]["revision"]

if __name__=="__main__":
    groups=[setup,ideation_work,refinement_work,spec_work]
    errors={}
    if phase=="resume":
        state=json.loads((root/"state-before.json").read_bytes())
        replay.ids=json.loads((root/"ids-before.json").read_bytes())
        reads=json.loads((root/"reads-before.json").read_bytes())
        groups=groups[1:]
    if phase=="restart":
        state=json.loads((root/"state-before.json").read_bytes())
        replay.ids=json.loads((root/"ids-before.json").read_bytes())
        reads=json.loads((root/"reads-before.json").read_bytes())
        groups=[lambda: [call(label+".restart",**arguments) for label,arguments in reads.items()]]
    for group in groups:
        try:
            group()
        except Exception:
            errors[group.__name__]=traceback.format_exc()
            print(errors[group.__name__],flush=True)
    for name,value in (("raw",replay.cases),("ids",replay.ids),("state",state),("reads",reads),("errors",errors)):
        write_json(root/f"{name}-{phase}.json",value)
    print(edition,phase,len(replay.cases),"requests",len(errors),"group errors",flush=True)
