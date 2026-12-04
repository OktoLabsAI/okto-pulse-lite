"""Replay three installed processes per edition against a disposable receipt policy fixture."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

root=Path.cwd()
lab=Path(__file__).parent
edition=sys.argv[1]
assert edition in {"baseline","lite"}
sys.path.insert(0,str(root / "scripts"))
sys.path.insert(0,str(lab.parent / "a03-coverage-02146596"))
from stage_replay import serve, write_json
from verify_lite_board_settings_runtime import call_tool, mcp_session

directory=lab/"baseline-final"
directory.mkdir()
home=directory/"home"
assert home.parent==directory and not home.exists()
tagged=edition=="baseline"
current=json.loads((root/"inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())
tagged_proof=json.loads((root/"inventory/r5-code-traceability-rest-replay.json").read_bytes())
wheels=list(tagged_proof["tagged_wheels"].values()) if tagged else [current["wheel"]]
opener=build_opener(ProxyHandler({}))
excerpt="return value"
digest=sha256(excerpt.encode()).hexdigest()
mode_field="receipt_content"
refusal={"code":"code_evidence_submission_failed",
         "details":{"reason":"excerpt_forbidden_by_receipt_content","receipt_content":"metadata_only"}}
all_tests={}
member_count=0
for file in wheels:
    path=Path(file["path"])
    assert sha256(path.read_bytes()).hexdigest()==file["sha256"]
    libraries=Path(sys.prefix)/"Lib/site-packages"
    with ZipFile(path) as archive:
        for member in archive.namelist():
            if member.startswith(("okto_pulse/","core/","pulse_lite/")) and member.endswith(".py"):
                assert (libraries/member).read_bytes()==archive.read(member), member
                member_count+=1

def request(method,path,data=None,token=None,expected=200):
    headers={"Content-Type":"application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    body=json.dumps(data).encode() if data is not None else None
    try:
        response=opener.open(Request(origin+"/api/v1"+path,body,headers,method=method),timeout=60)
    except HTTPError as exc:
        response=exc
    with response:
        raw=response.read()
        value=json.loads(raw) if raw else None
        status=response.status
    assert status==expected,(method,path,status,expected,value.get("detail") if isinstance(value,dict) else None)
    return value

def tagged_intent(name,fields,token,failure=None):
    match=re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)",(directory/f"serve-{phase}.log").read_bytes())
    assert match, "Missing installed tagged MCP endpoint"
    with mcp_session(match[1].decode(),token) as session:
        raw=session.rpc("tools/call",{"name":"okto_pulse_"+name,"arguments":fields})
    result=raw["structuredContent"]
    if failure:
        assert result["outcome"]=="error" and result["error_code"]==failure,(name,result)
        item=result
        return {"detail":{"code":item["error_code"],"details":{k:v for k,v in item["details"].items() if k!="remediation"}}}
    assert result["outcome"]=="success", (name,result)
    return result["data"]

def evidence_post(path,body,expected,failure=None):
    if not tagged:
        return request("POST",path,body,token,expected)
    pieces=path.split("/")
    payload={key:value for key,value in body.items() if key!="selector"}
    payload.update(board_id=pieces[2],selector_kind=body["selector"]["kind"],
                   relative_path=body["selector"]["relative_path"])
    if pieces[-1]=="supersede":
        payload["supersedes_evidence_id"]=pieces[-2]
        operation="supersede_code_evidence"
    else:
        operation="submit_code_evidence"
    return tagged_intent(operation,payload,token,failure)

def wire_outcome(status):
    return ("error" if status==409 else "success") if tagged else status

def author_receipt(board,spec,label,token,previous_receipt=None):
    route=f"/boards/{board}/code-investigations"
    intent={"subject_type":"spec","subject_id":spec["id"],"expected_subject_version":spec["version"],
            "idempotency_key":"start-"+label,"source_ref":previous_receipt["source_ref"] if previous_receipt else None}
    if tagged:
        started=tagged_intent("start_code_investigation",{"board_id":board,**intent},token)
    else:
        started=request("POST",route,intent,token,201)
    opened=started["request"]
    capabilities=opened["required_capabilities"]
    assert "safe_excerpt" in capabilities
    workspace="workspace-"+label
    submit={"contract_version":2,"challenge_token":started["challenge_token"],
            "outcome":"evidence_applicable","capabilities":capabilities,"declared_revision":"revision-"+label,
            "source_identity_digest":"a"*64,
            "workspace_state":{"workspace_state_id":workspace,"declared_dirty":False,
                "reproducibility_claim":"committed","fingerprint_algorithm":"sha256","manifest_digest":sha256(label.encode()).hexdigest(),
                "manifest_entry_count":1},
            "tooling":{"tool_id":"fixture-agent","tool_version":"1","method_id":"fixture"},
            "observed_at":datetime.now(timezone.utc).isoformat(),"idempotency_key":"receipt-"+label}
    if tagged:
        result=tagged_intent("submit_code_investigation_receipt",{"board_id":board,"request_id":opened["id"],**submit},token)
    else:
        result=request("POST",f"{route}/{opened['id']}/receipts",submit,token,201)
    receipt=result["receipt"]
    assert receipt["subject_id"]==spec["id"] and receipt["generation"]==(previous_receipt["generation"]+1 if previous_receipt else 1)
    assert receipt["acceptance_status"]=="accepted" and "safe_excerpt" in receipt["capabilities"]
    assert receipt["workspace_state"]["workspace_state_id"]==workspace
    body={"contract_version":2,"investigation_receipt_id":receipt["id"],"parent_type":"spec","parent_id":spec["id"],
          "evidence_type":"structure","claim":"The existing boundary constrains this delivery.",
          "selector":{"kind":"file","relative_path":"src/module.py"},"declared_source_content_sha256":"b"*64,
          "idempotency_key":"excerpt-original","source_role":"existing_constraint",
          "relevance_summary":"This boundary is directly relevant.","scope_relation":"It constrains the target adapter.",
          "source_origin":"Committed source baseline.",
          "baseline_provenance":{"presence":"committed_snapshot","workspace_state_id":workspace},
          "excerpt":excerpt,"excerpt_sha256":digest}
    return body, receipt

def board_policy(board):
    return request("GET",f"/boards/{board}")["settings"]["code_traceability"]

def save_mode(board,mode):
    return request("PATCH",f"/boards/{board}",{"settings":{"code_traceability":{mode_field:mode}}})["settings"]["code_traceability"]

def read_evidence(route,evidence_id):
    return request("GET",f"{route}/{evidence_id}",token=token)

def evidence_ids(route,subject):
    return {item["id"] for item in request("GET",route+"?"+urlencode({"parent_type":"spec","parent_id":subject}),token=token)["items"]}

def check_excerpt(body, expected_status):
    assert body["excerpt"]==excerpt and body["excerpt_sha256"]==digest and body["lifecycle_status"]==expected_status

phase=1
with serve(edition,directory,home,1,[]) as origin:
    control_board=request("POST","/boards",{"name":"Receipt baseline control"},expected=201)["id"]
    edited_board=request("POST","/boards",{"name":"Receipt policy edited"},expected=201)["id"]
    identity=request("POST","/agents",{"name":"Receipt policy fixture author"},expected=201)
    token=identity["reveal_once_secret"]
    boards={}
    for label,board in (("control",control_board),("edited",edited_board)):
        route=f"/boards/{board}"
        request("PATCH",route,{"settings":{"require_full_context_for_critical_actions":False,
                                    "skip_cognitive_consolidation":True}})
        policy=save_mode(board,"safe_excerpt")
        assert policy[mode_field]=="safe_excerpt"
        request("POST",f"/agents/{identity['agent']['id']}/boards/{board}",expected=201)
        spec=request("POST",route+"/specs",{"title":"Equivalent evidence subject","delivery_context":"greenfield"},expected=201)
        body,receipt=author_receipt(board,spec,label,token)
        ev=route+"/code-evidence"
        result=evidence_post(ev,body,201)
        assert result["replayed"] is False
        current_id=result["evidence"]["id"]
        before=read_evidence(ev,current_id)
        check_excerpt(before,"active")
        boards[label]={"board":board,"policy":policy,"spec":spec["id"],"route":ev,
                       "body":body,"id":current_id,"before":before,"receipt":receipt,"spec_record":spec}
    initial=boards["edited"]["policy"]
    strict=save_mode(edited_board,"metadata_only")
    assert strict=={**initial,mode_field:"metadata_only"}
    assert board_policy(control_board)==boards["control"]["policy"]
    all_tests["initial"]={"modes":{"edited":"safe_excerpt","control":"safe_excerpt"},
                          "excerpt_admission":{"edited":wire_outcome(201),"control":wire_outcome(201)},"saved_mode":"metadata_only"}
    print("Two initial excerpt submissions passed. Saved metadata_only.",flush=True)

edited=boards["edited"]
control=boards["control"]
original=edited["body"]
route=edited["route"]
id0=edited["id"]
fresh={**original,"idempotency_key":"fresh-excerpt","claim":"An extra validation uses the same source boundary."}
supersede={**original,"idempotency_key":"supersede-excerpt","claim":"Refine the approved source interpretation.",
           "supersession_reason":"Clarify the original claim."}
same_requests={"same_request":(route,original),"fresh_request":(route,fresh),
               "supersede":(route+f"/{id0}/supersede",supersede)}
phase=2
with serve(edition,directory,home,2,[]) as origin:
    assert board_policy(edited_board)==strict
    assert board_policy(control_board)==control["policy"]
    denied={}
    for label,(path,body) in same_requests.items():
        detail=evidence_post(path,body,409,refusal["code"])["detail"]
        assert detail["code"]==refusal["code"] and detail["details"]==refusal["details"]
        denied[label]={"wire_outcome":wire_outcome(409),"code":detail["code"],"reason":detail["details"]["reason"]}
    assert read_evidence(route,id0)==edited["before"] and evidence_ids(route,edited["spec"])=={id0}
    metadata={key:value for key,value in original.items() if key not in ("excerpt","excerpt_sha256")}
    metadata["idempotency_key"]="metadata-only"
    metadata_id=evidence_post(route,metadata,201)["evidence"]["id"]
    metadata_detail=read_evidence(route,metadata_id)
    assert metadata_detail.get("excerpt") is None and metadata_detail["excerpt_omitted_reason"]=="not_submitted"
    assert metadata_detail["investigation_receipt_id"]==edited["receipt"]["id"]
    still=evidence_post(control["route"],{**control["body"],"idempotency_key":"control-after-restart"},201)
    check_excerpt(read_evidence(control["route"],still["evidence"]["id"]),"active")
    restored=save_mode(edited_board,"safe_excerpt")
    assert restored==initial
    all_tests["restricted_after_restart"]={"modes":{"edited":"metadata_only","control":"safe_excerpt"},
         "refused":denied,"metadata_admission":wire_outcome(201),"metadata_reused_receipt":True,
         "historical_excerpt_unchanged":True,"control_excerpt_admission":wire_outcome(201),"saved_mode":"safe_excerpt"}
    print("After restart three excerpts refused, metadata and control excerpt accepted.",flush=True)

phase=3
with serve(edition,directory,home,3,[]) as origin:
    assert board_policy(edited_board)==restored
    assert board_policy(control_board)==control["policy"]
    same=evidence_post(*same_requests["same_request"],201)
    assert same["replayed"] is True and same["evidence"]["id"]==id0
    new=evidence_post(*same_requests["fresh_request"],201)
    fresh_id=new["evidence"]["id"]
    assert new["replayed"] is False and fresh_id not in {id0,metadata_id}
    still_requires_new_receipt=evidence_post(*same_requests["supersede"],409,"code_evidence_link_invalid")["detail"]
    assert still_requires_new_receipt["code"]=="code_evidence_link_invalid"
    assert still_requires_new_receipt["details"]["reason"]=="new_receipt_required_for_supersession"
    second_body,second_receipt=author_receipt(edited_board,edited["spec_record"],"replacement",token,edited["receipt"])
    assert second_receipt["source_ref"]==edited["receipt"]["source_ref"] and second_receipt["id"]!=edited["receipt"]["id"]
    replacement_payload={**supersede,"investigation_receipt_id":second_receipt["id"],
                         "baseline_provenance":second_body["baseline_provenance"]}
    replace=evidence_post(same_requests["supersede"][0],replacement_payload,200)
    replacement_id=replace["replacement"]["id"]
    assert replace["replayed"] is False and replacement_id not in {id0,metadata_id,fresh_id}
    predecessor=read_evidence(route,id0)
    check_excerpt(predecessor,"superseded")
    successor=read_evidence(route,replacement_id)
    check_excerpt(successor,"active")
    assert successor["supersedes_evidence_id"]==id0
    check_excerpt(read_evidence(route,fresh_id),"active")
    assert read_evidence(route,metadata_id)==metadata_detail
    assert evidence_ids(route,edited["spec"])=={id0,metadata_id,fresh_id,replacement_id}
    all_tests["restored_after_restart"]={"modes":{"edited":"safe_excerpt","control":"safe_excerpt"},
        "same_request_admission":wire_outcome(201),"same_request_replayed_original":True,"fresh_request_admission":wire_outcome(201),
        "supersede_with_same_receipt":wire_outcome(409),"retained_supersede_reason":"new_receipt_required_for_supersession",
        "supersede_with_new_receipt":wire_outcome(200),"historical_excerpt_preserved":True,"historical_status":"superseded",
        "replacement_link_persisted":True,"metadata_unchanged":True,"edited_evidence_records":4}
    print("After restoring and restarting, replay, fresh submission and supersession passed.",flush=True)

write_json(directory/"observations.json",{"edition":edition,"wheels":wheels,"byte_verified_python_members":member_count,
    "original_stores_used":False,"receipt_transport":"native_mcp" if tagged else "native_rest",
    "evidence_transport":"native_mcp_writes_rest_reads" if tagged else "native_rest","server_processes":3,"observations":all_tests})



