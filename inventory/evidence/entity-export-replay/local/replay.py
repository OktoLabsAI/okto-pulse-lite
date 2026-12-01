"""Run the original Entity Export UI on both packaged local editions."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import Request
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent / "helper"))
from stage_replay import opener, serve, write_json

lab = Path(__file__).resolve().parent
repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
edition = sys.argv[1]
assert edition in {"baseline", "lite"}
phase = int(sys.argv[3]) if len(sys.argv) == 4 else 1
resume = phase > 1
work = lab / (sys.argv[2] if len(sys.argv) >= 3 else edition)
assert work.resolve().is_relative_to(lab)
work.mkdir(exist_ok=resume)
catalog = repo / "inventory"
installed = json.loads((catalog / "r5-excalidraw-import-keyboard.json").read_bytes())
tagged = json.loads((catalog / "r5-bug-learning-board-restart-verification.json").read_bytes())
artifacts = {"lite": {"path": "dist/excalidraw-import/okto_pulse_lite-0.4.3-py3-none-any.whl",
                      "sha256": "c64ba34a260da3c9049276458d3a295d6c7001c4df5faccd4be188902f7b4bc5"}}
if edition == "baseline":
    artifacts = tagged["tagged_wheels"]
wheel_site = Path(sys.prefix) / "Lib/site-packages"
sources = [wheel_site.as_posix()] * 2 if edition == "lite" else []
members_verified = 0
for proof in artifacts.values():
    archive = (repo / proof["path"] if edition=="lite" else
               repo / "dist/baseline" / Path(proof["path"]).name)
    assert sha256(archive.read_bytes()).hexdigest() == proof["sha256"]
    with ZipFile(archive) as source:
        names = [name for name in source.namelist()
                 if name.startswith(("core/", "pulse_lite/", "okto_pulse/")) and not name.endswith("/")]
        assert names and all(source.read(name) == (wheel_site / name).read_bytes() for name in names)
        members_verified += len(names)

cli = "C:/Users/jpamb/AppData/Local/npm-cache/_npx/31e32ef8478fbf80/node_modules/.bin/playwright-cli.cmd"
driver = ["rtk", "proxy", cli, f"-s=r5-export-verify-{edition}"]
subject_details = {
    "story": "The operator can retrieve a stable fixture report.",
    "spec": "The preview report must preserve this exact Spec description.",
}


def api(method, path, status, payload=None):
    request = Request(origin + "/api/v1" + path, None if payload is None else json.dumps(payload).encode(),
                      {"Content-Type": "application/json"}, method=method)
    with opener.open(request, timeout=40) as response:
        assert response.status == status, (method, path, response.status)
        return json.load(response)


def read_subjects():
    fields = ("id", "title", "description", "status", "version", "edition", "topic_id", "updated_at")
    routes = {"story": "stories", "spec": "specs"}
    records = {}
    for entity, subject in subjects.items():
        row = api("GET", f"/{routes[entity]}/{subject}", 200)
        records[entity] = {field: row.get(field) for field in fields}
    return records


with serve(edition, work, work / "home", phase, sources) as origin:
    if resume:
        matched, = (row for row in api("GET", "/boards", 200) if row["name"] == "Entity export audit Board")
        board = matched["id"]
        subjects = {}
        for entity, route in (("story", "stories"), ("spec", "specs")):
            matching, = (row for row in api("GET", f"/boards/{board}/{route}", 200)["items"]
                         if row["title"] == f"Export audit {entity.capitalize()}")
            subjects[entity] = matching["id"]
    else:
        board = api("POST", "/boards", 201, {"name": "Entity export audit Board"})["id"]
        api("POST", f"/boards/{board}/runtime/activate", 200)
        topic = api("POST", f"/boards/{board}/topics", 201, {"name": "Export audit topic"})["id"]
        subjects = {
            "story": api("POST", f"/boards/{board}/stories", 201, {
                "title": "Export audit Story", "description": subject_details["story"], "topic_id": topic,
                "actor": "operator", "goal": "Retrieve the report", "benefit": "Review the current edition",
            })["id"],
            "spec": api("POST", f"/boards/{board}/specs", 201, {
                "title": "Export audit Spec", "description": subject_details["spec"], "delivery_context": "greenfield",
            })["id"],
        }
    before = read_subjects()
    preflight = {}
    for entity, subject in subjects.items():
        response = api("POST", f"/boards/{board}/entity-exports/{entity}/{subject}/preflight", 200, {"scope": "current"})
        assert response["complete_for_actor"] and set(response["formats"]) == {"markdown", "html"}, (entity, response)
        preflight[entity] = {"complete": response["complete_for_actor"], "formats": sorted(response["formats"])}
    print(edition, "native preflight accepted both entities", flush=True)
    log_path = work / f"chromium-{phase}.log"
    with log_path.open("wb") as log:
        try:
            for step in (["open", origin + "/?accept_terms=1"], ["snapshot"],
                         ["run-code", f"--filename={lab / 'browser.js'}"]):
                subprocess.run([*driver, *step], cwd=work, stdout=log, stderr=subprocess.STDOUT,
                               check=True, timeout=170)
        finally:
            subprocess.run([*driver, "close"], cwd=work, stdout=log, stderr=subprocess.STDOUT,
                           check=False, timeout=30)
    match = re.search(r"### Result\s*(\{[^\n]+\})", log_path.read_text(encoding="utf-8"))
    assert match is not None, log_path
    proof = json.loads(match[1])
    assert [(row["entity"], row["width"]) for row in proof["runs"]] == [
        (entity, width) for width in [1440, 390] for entity in ["story", "spec"]
    ]
    for row in proof["runs"]:
        entity = row["entity"]
        extension = "md" if entity == "story" else "html"
        contents = (work / f"report-{entity}-{row['width']}.{extension}").read_bytes()
        assert before[entity]["title"].encode() in contents and subject_details[entity].encode() in contents
        if entity == "spec":
            assert b"<!doctype html" in contents.lower() and b"<script" not in contents.lower()
        row["downloadBodyVerified"] = True
    assert read_subjects() == before
    proof["subject_state_unchanged"] = True
    proof["preflight"] = preflight
    proof["provenance"] = {"artifacts": artifacts, "installed_package_members": members_verified,
                           "original_stores_used": False, "edition": edition}
    write_json(work / "observations.json", proof)
    print(edition, "four named export dialogs, four downloads, unchanged source records", flush=True)
