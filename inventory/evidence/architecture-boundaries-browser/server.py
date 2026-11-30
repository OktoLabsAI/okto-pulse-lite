"""Check installed Architecture state in two separate disposable data homes."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request
from zipfile import ZipFile

repo, source = map(Path, sys.argv[2:4])
edition = sys.argv[1]
assert edition in {"tagged", "lite"}
work = Path(__file__).resolve().parent / edition
home = work / "home"
assert home.resolve().is_relative_to(work.resolve())
sys.path.extend((str(repo/"scripts"), str(repo/"inventory/evidence/card-spec-historical-runners")))
from stage_replay import opener, serve, write_json
from verify_lite_standard_followups import verify_file

def api(origin, method, path, expected=200, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(origin+"/api/v1"+path, data=body, headers={"Content-Type":"application/json"}, method=method)
    try:
        reply = opener.open(request, timeout=120)
    except HTTPError as error:
        reply = error
    with reply:
        answer = json.load(reply)
        assert reply.status == expected, (method,path,reply.status,int(expected),answer)
        return answer

tagged = edition == "tagged"
source_proof = json.loads((source/"fixture.json").read_bytes())
assert source_proof["original_stores_used"] is False
if tagged:
    references = [record["proof"] for record in source_proof["packages"]]
else:
    references = [json.loads((repo/"inventory/r5-current-generated-frontend-review.json").read_bytes())["wheel"]]
packages = []
for reference in references:
    wheel = verify_file(repo, reference)
    root = Path(sys.prefix) / "Lib/site-packages"
    with ZipFile(wheel) as archive:
        names = [name for name in archive.namelist()
                 if name.startswith(("pulse_lite/", "core/", "okto_pulse/")) and not name.endswith("/")]
        assert names and all((root/name).read_bytes()==archive.read(name) for name in names), wheel
    packages.append({"sha256": reference["sha256"], "members": len(names), "filename": wheel.name})

copytree(source/"home",home)
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
api_edition = "baseline" if tagged else "lite"
initial = ["Inside module, read only", "Keep event: ready"]
changed = ["Inside module, read only", "Public: read; write, only by owner"]
subjects = {}
with serve(api_edition, work, home, 2, []) as origin:
    board = source_proof["board"]
    board_title = api(origin,"GET",f"/boards/{board}")["name"]
    for device in ("desktop", "mobile"):
        title = f"Boundary editor {device} Spec"
        spec_data = {"title":title, "delivery_context":"greenfield"}
        spec = api(origin,"POST",f"/boards/{board}/specs",201,spec_data)
        design_name = "Boundary editor architecture"
        route = f"/specs/{spec['id']}/architecture"
        design_input = {
            "title": design_name,
            "global_description": "A local service stores its own project data.",
            "entities": [{
                "name": "Project service", "entity_type": "service",
                "responsibility":"Read and write one local project.",
                "boundaries": initial,
            }],
        }
        failure = api(origin,"POST",route,409,design_input)["detail"]
        assert failure["code"] == "architecture_warning_acknowledgement_required"
        warning_keys = failure["warning_keys"]
        assert warning_keys and any(w["code"] == "entity_without_diagram" for w in failure["structured_warnings"])
        assert api(origin,"GET",route) == []
        design = api(origin,"POST",route,201,{
            **design_input,"architecture_warning_acknowledgement":{
                "accepted":True,"warning_keys":[],"statement":"Checked fixture coverage warnings.",
            },
        })
        assert design["entities"][0]["boundaries"] == initial
        subjects[device] = {"spec":title,"spec_id":spec["id"],"design":design_name,
                            "design_id":design["id"],"initial_version":design["version"],
                            "unacknowledged_create_status":409,"authoring_warning":"entity_without_diagram"}
    ready = {"edition":edition,"origin":origin,"board":board,"board_title":board_title,
             "subjects":subjects,"initial_boundaries":initial,"expected_boundaries":changed,
             "original_stores_used":False,"packages":packages}
    write_json(work/"ready.json",ready)
    print(edition,"ready",flush=True)
    signal = work/"browser.done"
    deadline = monotonic()+900
    while not signal.exists() and monotonic()<deadline: sleep(.3)
    assert signal.exists(), "Browser did not run"
    saved = {device:api(origin,"GET",f"/architecture/{case['design_id']}") for device,case in subjects.items()}

with serve(api_edition, work, home, 3, []) as origin:
    readback = {}
    for device,case in subjects.items():
        outcome = api(origin,"GET",f"/architecture/{case['design_id']}")
        assert outcome == saved[device]
        assert outcome["title"]==case["design"] and outcome["version"]==case["initial_version"]+1
        assert len(outcome["entities"])==1 and outcome["entities"][0]["name"]=="Project service"
        assert outcome["entities"][0]["boundaries"] == changed
        refusal = api(origin,"PATCH",f"/architecture/{case['design_id']}",409,{
            "expected_version":outcome["version"],"entities":outcome["entities"],
        })["detail"]
        assert refusal["code"]=="architecture_warning_acknowledgement_required"
        assert any(w["code"]=="entity_without_diagram" for w in refusal["structured_warnings"])
        assert api(origin,"GET",f"/architecture/{case['design_id']}")==outcome
        readback[device] = {
            "version":outcome["version"],"boundaries":outcome["entities"][0]["boundaries"],
            "payload_sha256":sha256(json.dumps(outcome,sort_keys=True).encode()).hexdigest(),
            "same_after_restart":outcome==saved[device],
            "unacknowledged_patch_status_after_restart":409, "refusal_preserved_version":True,
        }
    write_json(work/"restart.json",{"cases":readback,"original_stores_used":False})
    print(edition,"saved and restarted",flush=True)
