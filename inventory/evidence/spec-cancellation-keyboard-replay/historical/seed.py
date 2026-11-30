import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

root=Path(__file__).resolve().parent
stage=root/sys.argv[1]
origin=json.loads((stage/"ready-1.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+",origin)
opener=build_opener(ProxyHandler({}))
def call(method,path,data=None):
    req=Request(origin+"/api/v1"+path,None if data is None else json.dumps(data).encode(),
                {"Content-Type":"application/json"},method=method)
    try:
        response=opener.open(req,timeout=45)
    except HTTPError as exc:
        response=exc
    with response:
        raw=response.read()
        result=json.loads(raw) if raw and "json" in response.headers.get("Content-Type","") else None
        print(method,path,response.status,flush=True)
        return response.status,result
def required(method,path,status,data=None):
    code,result=call(method,path,data)
    assert code==status,(method,path,code,result)
    return result
board=required("POST","/boards",201,{"name":"Spec editor keyboard fixture"})["id"]
required("POST",f"/boards/{board}/runtime/activate",200)
settings=required("PATCH",f"/boards/{board}",200,{"settings":{
    "require_spec_validation":False,"require_full_context_for_critical_actions":False,
    "skip_cognitive_consolidation":True,
}})["settings"]
assert not settings["require_spec_validation"]
spec=required("POST",f"/boards/{board}/specs",201,{"title":"Keyboard legacy result fixture","delivery_context":"greenfield"})
sid=spec["id"]
transition=call("POST",f"/specs/{sid}/move",{"status":"review"})
draft=required("POST",f"/boards/{board}/specs",201,{
    "title":"Keyboard draft editor fixture","delivery_context":"greenfield",
    "functional_requirements":[{"id":"fr_read","text":"The reader can inspect the durable note."}],
    "decisions":[{"id":"dec_note","title":"Keep a plain note","rationale":"Records stay readable."}],
})
target=required("POST",f"/boards/{board}/specs",201,{"title":"Keyboard target fixture","delivery_context":"greenfield"})
review=call("GET",f"/specs/{sid}/allowed-transitions")
specs={"url":origin,"board_id":board,"review_id":sid,"review_status":transition[1]["status"],
       "review_allowed":review,"draft_id":draft["id"],"target_id":target["id"]}
(stage/"fixture.json").write_text(json.dumps(specs,indent=2)+"\n",encoding="utf8")
print(specs,flush=True)

