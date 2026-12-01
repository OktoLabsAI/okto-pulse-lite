"""Drive paired installed Card fixtures, native selection and restart readback."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sys
import sqlite3
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request
from zipfile import ZipFile

edition = sys.argv[1]
repo, source = map(Path, sys.argv[2:4])
assert edition in {"tagged","lite"}
work = Path(__file__).resolve().parent / edition
home = work / "home"
assert home.resolve().is_relative_to(work.resolve())
sys.path.extend((str(repo/"scripts"),str(repo/"inventory/evidence/card-spec-historical-runners")))
from stage_replay import opener, serve, write_json
from verify_lite_standard_followups import verify_file


def request(origin, method, path, expected=200, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(origin+"/api/v1"+path,data=data,headers={"Content-Type":"application/json"},method=method)
    try:
        res=opener.open(req,timeout=120)
    except HTTPError as exc:
        res=exc
    with res:
        value=json.load(res)
        assert res.status==expected,(method,path,res.status,expected,value)
        return value


def digest(payload):
    return sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


tagged=edition=="tagged"
source_report=json.loads((source/"fixture.json").read_bytes())
assert source_report["original_stores_used"] is False
references=(
    [row["proof"] for row in source_report["packages"]] if tagged else
    [json.loads((repo/"inventory/r5-current-generated-frontend-review.json").read_bytes())["wheel"]]
)
packages=[]
site=Path(sys.prefix)/"Lib/site-packages"
for reference in references:
    wheel=verify_file(repo,reference)
    with ZipFile(wheel) as archive:
        names=[name for name in archive.namelist()
               if name.startswith(("pulse_lite/","core/","okto_pulse/")) and not name.endswith("/")]
        assert names and all((site/name).read_bytes()==archive.read(name) for name in names)
    packages.append({"sha256":reference["sha256"],"members":len(names),"filename":wheel.name})

copytree(source/"home",home)
database,=home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
api_edition="baseline" if tagged else "lite"
expected_path="src/completion.py"
scopes={}
with serve(api_edition,work,home,2,[]) as origin:
    def api(method,path,expected=200,payload=None):
        return request(origin,method,path,expected,payload)

    board=source_report["board"]
    board_path=f"/boards/{board}"
    settings={"impact_evidence_mode":"require","delivery_evidence_gate":"advisory","require_task_validation":False,
              "skip_cognitive_consolidation":True}
    board_data=api("PATCH",board_path,200,{"settings":settings})
    assert board_data["settings"]["impact_evidence_mode"]=="require"
    spec=api("POST",board_path+"/specs",201,{"title":"Selected evidence Spec","delivery_context":"greenfield"})

    rejected=api("POST",board_path+"/cards",400,{"title":"Unsupported unlinked creation","card_type":"normal"})
    assert rejected["detail"]=="Spec 'None' not found",rejected
    for scope in ("desktop","mobile","linked"):
        title=f"Execution report {scope} Task"
        data={"title":title,"card_type":"normal","spec_id":spec["id"]}
        card=api("POST",board_path+"/cards",201,data)
        card=card.get("card",card)
        card_path=f"/cards/{card['id']}"
        actual=api("GET",card_path)
        assert actual["status"]=="not_started" and not actual.get("conclusions")
        scopes[scope]={"id":actual["id"],"title":title,"card_path":card_path,"initial":actual}

# The tagged and current public writers require a Spec. Exercise the UI for
# existing unlinked legacy Cards by seeding links and execution state in a stopped copy.
with sqlite3.connect(database, timeout=30) as conn:
    updated=conn.execute("UPDATE specs SET status='in_progress' WHERE id=? AND status='draft'",(spec["id"],))
    assert updated.rowcount==1
    execution_ids=tuple(case["id"] for case in scopes.values())
    updated=conn.execute("UPDATE cards SET status='in_progress' WHERE id IN (?,?,?) AND status='not_started'",execution_ids)
    assert updated.rowcount==3
    ids=(scopes["desktop"]["id"],scopes["mobile"]["id"])
    assert conn.execute("SELECT count(*) FROM cards WHERE id IN (?,?) AND spec_id=?",(*ids,spec["id"])).fetchone()==(2,)
    cursor=conn.execute("UPDATE cards SET spec_id=NULL WHERE id IN (?,?) AND spec_id=?",(*ids,spec["id"]))
    assert cursor.rowcount==2

with serve(api_edition,work,home,3,[]) as origin:
    for device in ("desktop","mobile"):
        record=api("GET",scopes[device]["card_path"])
        assert record["spec_id"] is None and record["status"]=="in_progress"
    linked=scopes["linked"]
    evidence_path=board_path+f"/specs/{spec['id']}/delivery-evidence"
    create_path=board_path+f"/cards/{linked['id']}/specs/{spec['id']}/delivery-evidence"
    def fetch_selection():
        result=api("GET",evidence_path)
        record,=[item for item in result["per_card"] if item["card_id"]==linked["id"]]
        return result, record

    for key in ("first","second"):
        basis, record = fetch_selection()
        api("POST",create_path,200,{
            "kind":"progress","expected_card_version":record["card_version"],
            "expected_spec_edition":basis["edition"],"idempotency_key":f"browser-delivery-{key}",
            "justification":f"Disposable {key} evidence observation.",
            "progress":{"contract_version":"delivery-progress/v2","material_change":"none",
                        "source_state":{"workspace_state":"unknown","recoverability":"unknown"},"remaining":f"Review {key} observation."},
        })
    basis,record=fetch_selection()
    observed=record["selection"]["records"]
    assert len(observed)==2 and {row["kind"] for row in observed}=={"progress"}
    selectable=[row["id"] for row in observed]
    selected, excluded=selectable
    native_selection={"expected_card_version":record["card_version"],"expected_spec_edition":basis["edition"],
                      "expected_delivery_revision":record["delivery_revision"],"record_ids":[selected]}

    public={name:{k:v for k,v in case.items() if k!="initial"} for name,case in scopes.items()}
    write_json(work/"ready.json",{"edition":edition,"origin":origin,"board":{"id":board,"title":board_data["name"]},
                                 "packages":packages,"cases":public,"synthetic_impact_path":expected_path,
                                 "unlinked_creation_status":400,"legacy_link_fixture":True,
                                 "original_stores_used":False})
    print(edition,"browser fixtures ready",flush=True)
    deadline=monotonic()+900
    while not (work/"browser.done").exists() and monotonic()<deadline:
        sleep(.3)
    assert (work/"browser.done").exists(), "Browser did not complete"

    def capture(case):
        return api("GET",case["card_path"])

    saved={device:capture(scopes[device]) for device in ("desktop","mobile")}
    for state in saved.values():
        report,=state["conclusions"]
        assert state["status"]=="validation" and report["impact_evidence"]["files"][0]["path"]==expected_path
    body={"status":"validation","completeness":100,"drift":0,
          "completeness_justification":"Checked all fixture evidence.","drift_justification":"No fixture scope drift.",
          "conclusion":"Reviewed the selected delivery evidence and recorded one synthetic changed file.",
          "impact_evidence":{"schema_version":1,"files":[{"repo":"core","path":expected_path,"change_kind":"modified"}]},
          "delivery_selection":native_selection}
    before=capture(linked)
    assert not before["conclusions"] and before["status"]=="in_progress"
    stale={**native_selection,"expected_delivery_revision":native_selection["expected_delivery_revision"]-1}
    old=api("POST",linked["card_path"]+"/move",409,{**body,"delivery_selection":stale})
    assert capture(linked)==before
    api("POST",linked["card_path"]+"/move",200,body)
    saved["linked"]=capture(linked)
    manifest=saved["linked"]["conclusions"][0]["delivery_manifest"]
    assert [row["id"] for row in manifest["records"]]==[selected]
    assert saved["linked"]["status"]=="validation"

with serve(api_edition,work,home,4,[]) as origin:
    after={scope:capture(case) for scope,case in scopes.items()}
    assert all(state==saved[scope] for scope,state in after.items())
    for device in ("desktop","mobile","linked"):
        assert after[device]["conclusions"][0]["impact_evidence"]["files"][0]["path"]==expected_path
    _, final_record=fetch_selection()
    final_records={row["id"] for row in final_record["selection"]["records"]}
    assert {selected,excluded}<=final_records
    assert api("GET",board_path)["settings"]["impact_evidence_mode"]=="require"
    write_json(work/"restart.json",{
        "original_stores_used":False,"impact_evidence_mode":"require",
        "cases":{scope:{"status":state["status"],"conclusions":len(state["conclusions"]),
                        "before_restart_sha256":digest(saved[scope]),"after_restart_sha256":digest(state),
                        "impact_file":state["conclusions"][0]["impact_evidence"]["files"][0]}
                 for scope,state in after.items()},
        "selection":{"rows_before":2,"stale_status":409,"stale_detail":old["detail"],
                     "stale_preserved_card":True,"save_status":200,
                     "sealed_ids":[selected],"excluded_id":excluded,"both_records_preserved":True,
                     "manifest_sha256":manifest["sha256"]},
    })
    print(edition,"verified selected records and report persistence",flush=True)
