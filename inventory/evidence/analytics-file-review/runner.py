from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
from zipfile import ZipFile

from replay_lite_requirement_lint import installed_server
from replay_lite_stage_creation import OPENER, write
from verify_lite_standard_followups import verify_file


root = Path.cwd()
lab = Path(os.environ["PULSE_ANALYTICS_REVIEW_LAB"]).resolve(strict=True)
origin_runner = lab/"runtime/Scripts/python.exe"
report = json.loads((root/"inventory/r5-analytics-file-review.json").read_bytes())
wheel = verify_file(root, report["wheel"])
probe = subprocess.check_output(
    [str(origin_runner), "-I", "-B", "-c",
     'import json,sysconfig; from importlib.util import find_spec; print(json.dumps({"site":sysconfig.get_path("purelib"),"origins":{k:find_spec(k).origin for k in ("core","pulse_lite")}}))'],
    text=True, cwd=lab,
)
package = json.loads(probe)
site = Path(package["site"]).resolve(strict=True)
assert all(Path(path).is_relative_to(site) for path in package["origins"].values())
with ZipFile(wheel) as archive:
    members = [entry for entry in archive.infolist() if not entry.is_dir() and not entry.filename.endswith(".dist-info/RECORD")]
    assert all((site/entry.filename).read_bytes() == archive.read(entry) for entry in members)
    package_count = len(members)
output = lab/"installed-v3"
output.mkdir()
http = {}

def call(label, method, path, payload=None, *, expect=200, credential=None, capture=True):
    headers = {"Content-Type": "application/json"}
    if credential is not None:
        headers["Authorization"] = f"Bearer {credential}"
    request = Request(origin+"/api/v1"+path, None if payload is None else json.dumps(payload).encode(),
                      headers=headers, method=method)
    try:
        result = OPENER.open(request,timeout=100)
    except HTTPError as error:
        result = error
    with result:
        status, body = result.status, json.load(result)
    if capture:
        http[label] = {"method": method,"route":path,"status":status,"body":body}
        write(output/"http.json",http)
    if status != expect:
        detail = body.get("detail") if isinstance(body,dict) else None
        raise ValueError(f"{label} returned {status} instead of {expect}: {detail}")
    return body

def metrics(label, board, metric_type, *, query=None, expect=200, credential=None):
    params = urlencode({"metric_type":metric_type, **(query or {})})
    return call(label,"GET",f"/boards/{board}/analytics/metrics?{params}",expect=expect,credential=credential)

import sys
launcher = sys.executable
sys.executable = str(origin_runner)
try:
    with installed_server("lite",output,1) as origin:
        board = call("board","POST","/boards",{"name":"Analytics review fixture"},expect=201)["id"]
        peer = call("unassigned_board","POST","/boards",{"name":"Analytics unassigned fixture"},expect=201)["id"]
        path = f"/boards/{board}"
        spec = call("spec","POST",path+"/specs",{
            "title":"Store a note","delivery_context":"greenfield",
            "functional_requirements":[{"id":"fr_note","text":"Persist a note."}],
            "decisions":[{"id":"dec_store","title":"Local storage","rationale":"Retain the note."}],
        },expect=201)["id"]
        for number in (1,2):
            call(f"card.{number}","POST",path+"/cards",{
                "title":f"Persist note {number}","card_type":"normal","spec_id":spec,
                "functional_requirement_ids":["fr_note"],
            },expect=201)
        agent = call("agent","POST","/agents",{"name":"Disposable Analytics reader"},expect=201,capture=False)
        key = agent["reveal_once_secret"]
        call("grant","POST",f"/agents/{agent['agent']['id']}/boards/{board}",expect=201)
        for metric_type in report["observations"]["metric_statuses"]:
            metrics(f"metric.{metric_type}",board,metric_type,credential=key)
        metrics("invalid_key",board,"overview",credential="invalid-disposable-token",expect=401)
        metrics("unauthorized",board,"overview",expect=401)
        metrics("unassigned",peer,"overview",credential=key,expect=404)
        metrics("missing","00000000-0000-4000-8000-000000000099","overview",credential=key,expect=404)
        metrics("unknown_metric",board,"unknown",credential=key,expect=400)
        metrics("invalid_temporal_query",board,"canonical_coverage",query={"from_date":"2000-01-03","to_date":"2000-01-01"},credential=key,expect=400)
        today = datetime.now(timezone.utc).date()
        midnight = today.isoformat()+"T00:00:00Z"
        metrics("calendar_day",board,"funnel",query={"from_date":today.isoformat(),"to_date":today.isoformat()},credential=key)
        metrics("exclusive_midnight",board,"funnel",query={"from_date":(today-timedelta(days=1)).isoformat(),"to_date":midnight},credential=key)
        metrics("legacy_invalid_date",board,"funnel",query={"from_date":"not-a-date","to_date":"not-a-date"},credential=key)
        call("operator_canonical","GET",path+"/analytics/coverage/canonical")
finally:
    sys.executable=launcher

database, = (output/"home").rglob("pulse.db")
assert database.resolve().is_relative_to((output/"home").resolve())
with closing(sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)) as connection:
    assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
write(output/"provenance.json",{"wheel":report["wheel"],"source_commit":report["product_commit"],
      "installed_members_checked":package_count,"original_stores_used":False,"sqlite_integrity":"ok",
      "day":today.isoformat(),"source_runner_sha256":sha256(Path(__file__).read_bytes()).hexdigest()})
print(f"Captured {len(http)} Analytics responses",flush=True)
