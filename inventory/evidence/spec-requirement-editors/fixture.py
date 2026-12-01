"""Seed native Spec fixtures and verify browser-written requirements after restart."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from urllib.request import Request

root, work = map(Path,sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged","lite"}
runtime = "baseline" if edition == "tagged" else "lite"
sys.path.insert(0,str(root/"inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, opener, serve, write_json

work.mkdir()
home = work/"home"
assert home.resolve().is_relative_to(work.resolve()) and not home.exists()
board_name = "Requirement editor audit"
values = {
    "fr_title":"Retrieve a saved note",
    "fr_text":"Show the exact note after reopening.",
    "ir_title":"Read the notes endpoint",
    "ir_text":"Return the stored note through the local service.",
    "ir_provider":"Notes service",
    "ir_consumer":"Notes viewer",
    "ir_endpoint":"/fixture/notes/{id}",
    "ir_method":"GET",
    "ir_data":{"request":{"id":"note-id"},"response":{"text":"stored text"}},
    "or_title":"Record note retrieval count",
    "or_text":"Count successful note reads in the local service.",
    "or_target":"Notes service",
    "or_metric":"note_reads_total",
    "or_threshold":"Count every successful read",
    "tr_text":"Keep the existing text encoding.",
    "tr_edited":"Keep the existing UTF-8 text encoding.",
}
collections = ("functional_requirements","integration_requirements","observability_requirements","technical_requirements")

def state(case):
    with opener.open(Request(origin+"/api/v1/specs/"+case["spec"]),timeout=65) as response:
        spec = json.load(response)
    return {**{field:spec.get(field) or [] for field in collections},
            "version":spec["version"],"status":spec["status"],"edition":spec["edition"]}

with serve(runtime,work,home,1,[]) as origin:
    api = Replay(work)
    api.origin = origin
    board = api.call("board","POST","/boards",201,{"name":board_name})["id"]
    cases = {}
    for device in ("desktop","mobile"):
        title = "Requirement editors "+device
        task_title = "Implement note retrieval "+device
        spec = api.call(device+".spec","POST",f"/boards/{board}/specs",201,
                        {"title":title,"delivery_context":"greenfield"})["id"]
        response = api.call(device+".task","POST",f"/boards/{board}/cards",201,
                            {"title":task_title,"card_type":"normal","spec_id":spec})
        case = {"title":title,"spec":spec,"task":(response.get("card") or response)["id"],"task_title":task_title}
        case["initial"] = state(case)
        assert all(not case["initial"][key] for key in collections)
        cases[device] = case
    write_json(work/"ready.json",{"edition":edition,"origin":origin,"board_name":board_name,"board":board,
                                 "cases":cases,"values":values,"original_stores_used":False})
    deadline = monotonic()+600
    while not (work/"browser.done").is_file():
        assert monotonic()<deadline,"Browser requirements did not finish"
        sleep(0.25)
    saved = {name:state(case) for name,case in cases.items()}
    for name,result in saved.items():
        fr, = result["functional_requirements"]
        ir, = result["integration_requirements"]
        observation, = result["observability_requirements"]
        tr, = result["technical_requirements"]
        assert fr["title"] == values["fr_title"] and fr["text"] == values["fr_text"]
        assert ir["title"] == values["ir_title"] and ir["description"] == values["ir_text"]
        assert ir["integration_type"] == "api" and ir["linked_requirements"] == [fr["id"]]
        assert ir["provider"] == values["ir_provider"] and ir["consumer"] == values["ir_consumer"]
        assert ir["endpoint"] == values["ir_endpoint"] and ir["method"] == values["ir_method"]
        assert ir["data_contract"] == values["ir_data"]
        assert observation["title"] == values["or_title"] and observation["description"] == values["or_text"]
        assert observation["signal_type"] == "metric" and observation["linked_requirements"] == [fr["id"]]
        assert observation["linked_integration_requirements"] == [ir["id"]]
        assert observation["target"] == values["or_target"] and observation["metric_name"] == values["or_metric"]
        assert observation["threshold"] == values["or_threshold"]
        assert tr["text"] == values["tr_edited"] and tr["linked_task_ids"] == [cases[name]["task"]]
        initial = cases[name]["initial"]
        assert result["status"] == "draft" and result["edition"] == initial["edition"]
        assert result["version"] in {initial["version"]+5,initial["version"]+6}
        assert len({row["id"] for row in (fr,ir,observation,tr)}) == 4

with serve(runtime,work,home,2,[]) as origin:
    reopened = {name:state(case) for name,case in cases.items()}
assert reopened == saved
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as db:
    assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
write_json(work/"observed.json",{"edition":edition,"cases":cases,"saved":saved,"reopened":reopened,
                                 "integrity":"ok","original_stores_used":False})
