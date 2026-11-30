"""Pair retained planning and authoring through the installed REST servers."""
import json
from pathlib import Path
import re
import sys
import time
import traceback
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError

sys.path.insert(0,"D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

edition,phase=sys.argv[1:3]
root=Path(__file__).resolve().parent/edition
r=Replay(root)
r.origin=json.loads((root/("ready-2.json" if phase=="restart" else "ready-1.json")).read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+",r.origin)
state,reads={},{}
MISSING="c2e004db-2991-4cfc-a72c-b8945bdae052"

def call(name,path,route=None,*,method="GET",data=None,status=200,query=None,remember=False):
    uri=path+("?" + urlencode(query,doseq=True) if query else "")
    req=Request(r.origin+"/api/v1"+uri,data=None if data is None else json.dumps(data).encode(),
                headers={"Content-Type":"application/json"},method=method)
    try:
        response=opener.open(req,timeout=45)
    except HTTPError as error:
        response=error
    with response:
        raw=response.read()
        media=response.headers.get("Content-Type","")
        body=json.loads(raw) if raw and ("json" in media) else raw.decode() if raw else None
        record={"method":method,"route":"/api/v1"+(route or path),"status":response.status,"body":body}
        if name.startswith(("task.options","task.history")) and response.status==200:
            record["cache_control"]=response.headers.get("Cache-Control")
    assert name not in r.cases
    r.cases[name]=record
    if status is not None:
        assert record["status"]==status,(name,status,record["status"],str(body)[:650])
    if remember:
        reads[name]=dict(path=path,route=route,method=method,data=data,query=query,status=status)
    return body

def bind(key,value):
    assert isinstance(value,str) and value and value not in r.ids,(key,value)
    r.ids[value]=key
    state[key]=value
    return value

def spec(label,body):
    res=call("fixture.spec."+label,f"/boards/{state['board']}/specs","/boards/{board_id}/specs",
             method="POST",status=201,data={"title":label,"delivery_context":"greenfield",**body})
    bind(label,res["id"])
    return res

def card(label,body):
    res=call("fixture.card."+label,f"/boards/{state['board']}/cards","/boards/{board_id}/cards",
             method="POST",status=201,data={"title":label,**body})
    obj=res.get("card",res)
    bind(label,obj["id"])
    return obj

def setup():
    b=call("fixture.board","/boards",method="POST",status=201,data={"name":"Paired planning authoring"})
    bind("board",b["id"])
    activated=call("fixture.activate",f"/boards/{b['id']}/runtime/activate","/boards/{board_id}/runtime/activate",method="POST")
    assert activated=={"board_id":b["id"],"state":"ready"}
    res=spec("spec",{
        "functional_requirements":[{"id":"fr_first","text":"Render current status."},{"id":"fr_second","text":"Preserve latest access."}],
        "acceptance_criteria":[{"id":"ac_status","text":"The status is visible."}],
        "test_scenarios":[{"id":"ts_status","title":"Status remains visible","linked_criteria":["ac_status"],
                           "given":"The reader opened the card","when":"The status changes","then":"The new status is visible"}],
        "decisions":[{"id":"dec_preview","title":"Choose passive status display",
                      "rationale":"It preserves the documented behavior.","linked_requirements":["fr_first","fr_second"]}],
    })
    assert {row["id"] for row in res["functional_requirements"]}=={"fr_first","fr_second"}
    card("task",{"spec_id":state["spec"],"functional_requirement_ids":["fr_first"]})
    card("peer_task",{"spec_id":state["spec"],"functional_requirement_ids":["fr_second"]})

def structured():
    sid=state["spec"]
    src=call("fixture.structure.source",f"/specs/{sid}","/specs/{spec_id}")
    version=src["version"]
    expected=src["project_structure_revision"]
    route="/specs/{spec_id}/structured-entities/{entity_type}"
    uri=f"/specs/{sid}/structured-entities/project_structure_node"
    data={"payload":{"id":"psn_authoring","kind":"folder","name":"authoring",
                     "classification":"as_is","state":"existing"},
          "expected_spec_version":version,"expected_structure_revision":expected,
          "idempotency_key":"r5-single-node"}
    created=call("structure.create",uri,route,method="POST",data=data)
    assert created["success"] and created["structure_revision"]==expected+1
    replayed=call("structure.replay",uri,route,method="POST",data=data)
    assert replayed=={**created,"replayed":True}
    stale=call("structure.stale",uri,route,method="POST",status=409,
               data={**data,"idempotency_key":"another-node","payload":{**data["payload"],"id":"psn_unused"}})
    new=call("fixture.structure.readback",f"/specs/{sid}","/specs/{spec_id}")
    assert new["project_structure_revision"]==expected+1
    assert [node["id"] for node in new["project_structure"]]==["psn_authoring"]

def requirements():
    board,sid,task=state["board"],state["spec"],state["first_test"]
    path=f"/boards/{board}/specs/{sid}/task-requirement-decisions"
    route="/boards/{board_id}/specs/{spec_id}/task-requirement-decisions"
    profile={"card_ids":[task]}
    options=call("task.options.initial",path+"/options",route+"/options",query=profile)
    row,=options["cards"]
    assert row["decision"]=="required" and options["can_apply"] and r.cases["task.options.initial"]["cache_control"]=="no-store"
    assert {"optional","waived","required"}<=set(options["allowed_decisions"])
    bind("initial_basis",options["basis"])
    bind("task_scope",row["scope_sha256"])
    call("task.options.bad_selection",path+"/options",route+"/options",query={"card_ids":[task,task]},status=422)
    call("task.options.foreign",path+"/options",route+"/options",query={"card_ids":[MISSING]},status=404)
    note="Paired decision note. " * 31
    data={"contract_version":"task-requirement-decision/v1","card_ids":[task],"decision":"optional",
          "basis":options["basis"],"idempotency_key":"r5-optional","note":note}
    first=call("task.apply.optional",path,route,method="POST",data=data)
    assert first["decision"]=="optional" and first["remaining_blockers"]["evaluated"] is False
    bind("optional_operation",first["operation_id"])
    bind("optional_decision",first["decision_ids"][0])
    repeated=call("task.apply.replay",path,route,method="POST",data=data)
    assert repeated=={**first,"replayed":True}
    call("task.apply.conflict",path,route,method="POST",status=409,data={**data,"decision":"waived"})
    stale=call("task.apply.stale",path,route,method="POST",status=409,data={**data,"idempotency_key":"stale"})
    assert stale["detail"]["code"]=="stale_basis"
    optional=call("task.options.optional",path+"/options",route+"/options",query=profile)
    assert optional["cards"][0]["decision"]=="optional" and optional["basis"]!=options["basis"]
    bind("optional_basis",optional["basis"])
    restored=call("task.apply.required",path,route,method="POST",
                  data={**data,"basis":optional["basis"],"idempotency_key":"r5-required","decision":"required","note":"Restore the requirement"})
    bind("required_operation",restored["operation_id"])
    bind("required_decision",restored["decision_ids"][0])
    final=call("task.options.final",path+"/options",route+"/options",query=profile,remember=True)
    bind("final_basis",final["basis"])
    assert final["cards"][0]["decision"]=="required" and final["cards"][0]["history_count"]==2
    history={"card_id":task}
    head=call("task.history.first",path+"/history",route+"/history",query={**history,"limit":1},remember=True)
    assert head["total"]==2 and head["next_before_revision"]==2
    tail=call("task.history.next",path+"/history",route+"/history",query={**history,"limit":1,"before_revision":2})
    row,=tail["items"]
    assert row["decision"]=="optional" and row["note_truncated"] and len(row["note"])==500
    item=call("task.history.record",path+"/history",route+"/history",
              query={**history,"record_id":state["optional_decision"]},remember=True)["items"][0]
    assert item["note"]==note.strip() and not item["note_truncated"]
    peer=call("task.history.peer",path+"/history",route+"/history",query={"card_id":state["peer_task"]})
    assert peer["total"]==0 and peer["items"]==[]

def analytics():
    path=f"/boards/{state['board']}/specs/{state['spec']}"
    route="/boards/{board_id}/specs/{spec_id}"
    cov=call("coverage.first",path+"/coverage",route+"/coverage",query={"limit":1})
    assert cov["authority"]=="informational"
    if cov["next_cursor"]:
        cursor=cov["next_cursor"]
        following=call("coverage.next",path+"/coverage",route+"/coverage",query={"limit":1,"cursor":cursor})
        assert following["items"] and following["items"][0]!=cov["items"][0]
    call("coverage.invalid",path+"/coverage",route+"/coverage",query={"graph_mode":"invalid"},status=422)
    call("coverage.detail",path+"/coverage",route+"/coverage",query={"graph_mode":"detail"},remember=True)
    call("coverage.missing",path.replace(state["spec"],MISSING)+"/coverage",route+"/coverage",status=404)
    first=call("impact.first",path+"/decisions/dec_preview/impact",route+"/decisions/{decision_id}/impact",query={"limit":1})
    assert first["counts"]["confirmed_link_targets"]>=2 and first["next_cursor"]
    next_page=call("impact.next",path+"/decisions/dec_preview/impact",route+"/decisions/{decision_id}/impact",
                   query={"limit":1,"cursor":first["next_cursor"]})
    assert next_page["counts"]==first["counts"] and next_page["items"][0]!=first["items"][0]
    call("impact.full",path+"/decisions/dec_preview/impact",route+"/decisions/{decision_id}/impact",remember=True)
    call("impact.missing",path+"/decisions/not-present/impact",route+"/decisions/{decision_id}/impact",status=404)

def bugs():
    bug=card("bug",{"card_type":"bug","origin_task_id":state["task"],"spec_id":state["spec"],"severity":"minor",
         "expected_behavior":"Keep the status visible","observed_behavior":"It disappeared"})
    time.sleep(1.1)
    first=card("first_test",{"card_type":"test","spec_id":state["spec"],"test_scenario_ids":["ts_status"]})
    second=card("second_test",{"card_type":"test","spec_id":state["spec"],"test_scenario_ids":["ts_status"]})
    url=f"/cards/{bug['id']}/test-tasks"
    route="/cards/{card_id}/test-tasks"
    call("tests.link.missing",url,route,method="POST",status=404,data={"test_task_id":MISSING})
    call("tests.link.not_bug",f"/cards/{state['task']}/test-tasks",route,method="POST",status=400,data={"test_task_id":first["id"]})
    for key,test in (("primary",first),("duplicate",first),("peer",second)):
        result=call("tests.link."+key,url,route,method="POST",status=201,data={"test_task_id":test["id"]})
        assert result["is_unblocked"] is True
    for case in ("once","repeat"):
        assert call("tests.unlink."+case,url+"/"+first["id"],route+"/{test_task_id}",method="DELETE",status=204) is None
    current=call("fixture.bug.final",f"/cards/{bug['id']}","/cards/{card_id}",remember=True)
    assert current["linked_test_task_ids"]==[second["id"]]

def architecture():
    target=spec("design_spec",{})
    task=target["id"]
    route="/specs/{spec_id}/architecture"
    mermaid='flowchart LR\n  Client["Client"] --> Service["Service"]\n'
    created=call("fixture.arch.create",f"/specs/{task}/architecture",route,method="POST",status=201,
                 data={"title":"Paired service diagram","global_description":"The client calls one service.",
                       "diagrams":[{"id":"service-flow","title":"Service flow","format":"mermaid",
                                    "adapter_payload":mermaid,"is_conceptual":True}]})
    design=bind("design",created["id"])
    diagram,=created["diagrams"]
    state["diagram"]=diagram["id"]
    if diagram["id"]!="service-flow":
        bind("generated_diagram",diagram["id"])
    path=f"/architecture/{design}/diagrams/{diagram['id']}/payload"
    schema="/architecture/{design_id}/diagrams/{diagram_id}/payload"
    original=call("fixture.diagram.original",path,schema)
    assert original["format"]=="mermaid" and original["payload"].strip()==mermaid.strip()
    update='flowchart LR\n  Client["Client"] --> Service["Service"] --> Storage["Storage"]\n'
    edit=call("arch.payload.update",path,schema,method="PUT",data={"format":"mermaid","payload":update,
              "expected_version":created["version"],"change_summary":"Add the storage hop"})
    assert edit["version"]==created["version"]+1
    latest=call("fixture.diagram.latest",path,schema,remember=True)
    assert latest["payload"].strip()==update.strip()
    stale=call("arch.payload.stale",path,schema,method="PUT",status=409,
          data={"format":"mermaid","payload":mermaid,"expected_version":created["version"]})
    change=call("arch.diff",f"/architecture/{design}/diff","/architecture/{design_id}/diff",
                query={"from_version":created["version"],"to_version":edit["version"]},remember=True)
    assert change["changed_fields"] and change["to_version"]==edit["version"]
    call("arch.diff.missing",f"/architecture/{design}/diff","/architecture/{design_id}/diff",status=404,
         query={"from_version":created["version"],"to_version":50})
    if edition=="candidate":
        bad='architecture-beta\n api:R --'
        refusal=call("lite.mermaid.rejected",path,schema,method="PUT",status=None,
            data={"format":"mermaid","payload":bad,"expected_version":edit["version"]})
        assert r.cases["lite.mermaid.rejected"]["status"] in (400,422),refusal
        assert call("lite.mermaid.retained",path,schema)==latest
        old=call("lite.mermaid.historic",path,schema,query={"version":created["version"]},remember=True)
        assert old==original

if __name__=="__main__":
    errors={}
    work=[setup,structured,requirements,bugs,architecture,analytics]
    if phase=="restart":
        for key in ("state","reads","ids"):
            payload=json.loads((root/f"{key}-legacy.json").read_bytes())
            if key=="ids":
                r.ids=payload
            else:
                globals()[key]=payload
        work=[lambda:[call(label+".restart",**args) for label,args in reads.items()]]
    for group in work:
        try:
            group()
        except Exception:
            errors[group.__name__]=traceback.format_exc()
            print(errors[group.__name__],flush=True)
    for key,value in (("raw",r.cases),("state",state),("ids",r.ids),("reads",reads),("errors",errors)):
        write_json(root/f"{key}-{phase}.json",value)
    print(edition,phase,len(r.cases),"observations",len(errors),"case groups need follow-up",flush=True)
