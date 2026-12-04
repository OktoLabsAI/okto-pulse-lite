"""Replay installed semantic exceptions and verify their persisted history."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

stage = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
assert sys.argv[1] in {"baseline", "lite"} and phase in {"initial", "restart", "extended"}
fixture = json.loads((stage / "fixture.json").read_bytes())
origin = json.loads((stage / f"ready-{2 if phase == 'restart' else 1}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
opener = build_opener(ProxyHandler({}))
cases = {}
state = {}
boards = "/boards/{board_id}"
skips = boards + "/semantic-guideline-skips"
skip_detail = skips + "/{skip_id}"
waiver = boards + "/policy-waivers/{waiver_id}"
missing = "00000000-0000-4000-a000-000000000099"

def save(name, value):
    (stage / (name + ".json")).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

def call(name, method, template, *, fields, query=None, data=None, key=None, status=200):
    url = origin + "/api/v1" + template.format(**fields)
    if query:
        url += "?" + urlencode(query)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    req = Request(url, None if data is None else json.dumps(data).encode(), headers, method=method)
    try:
        response = opener.open(req, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        result = None
        if raw:
            result = json.loads(raw) if "json" in response.headers.get("Content-Type", "") else raw.decode("utf8")
        cases[name] = {"method": method, "route": "/api/v1" + template, "status": response.status, "body": result}
    print(name, cases[name]["status"], flush=True)
    assert status is None or status == cases[name]["status"], (name, status, cases[name])
    return result

def skip_workflow():
    fields = fixture["skip"]
    initial_list = call("skip.empty", "GET", skips, fields=fields)
    assert initial_list["items"] == []
    data = {"subject_type": "ideation", "subject_id": fields["subject_id"],
            "expected_subject_version": 1, "binding_id": fields["binding_id"],
            "reason": "Use the explicit, scoped exception for this Ideation."}
    call("skip.stale_subject", "POST", skips, fields=fields, data={**data, "expected_subject_version": 2},
         key="skip-stale", status=None)
    call("skip.create", "POST", skips, fields=fields, data=data, key="skip-create", status=409)
    call("skip.after_rejected_create", "GET", skips, fields=fields)
    historical = fixture["history"]
    before = call("skip.historical_active", "GET", skip_detail,
                  fields={**historical, "skip_id": historical["replacement_skip_id"]})
    call("skip.peer", "GET", skip_detail,
         fields={**historical, "board_id": fields["board_id"]}, status=None)
    revocation = {"expected_skip_revision": 1, "reason": "Restore the default scope requirement.",
                  "idempotency_key": "try-skip-revoke"}
    call("skip.revoke_stale", "POST", skip_detail + "/revoke",
         fields={**historical, "skip_id": historical["replacement_skip_id"]},
         data={**revocation, "expected_skip_revision": 2, "idempotency_key": "skip-revoke-stale"}, status=None)
    call("skip.revoke", "POST", skip_detail + "/revoke",
         fields={**historical, "skip_id": historical["replacement_skip_id"]}, data=revocation, status=409)
    assert call("skip.after_rejected_revoke", "GET", skip_detail,
                fields={**historical, "skip_id": historical["replacement_skip_id"]}) == before
    state["skip_id"] = historical["skip_id"]
    state["replacement_skip_id"] = historical["replacement_skip_id"]


def now():
    return datetime.now(timezone.utc).isoformat()

def waiver_intent(fields, label, *, rev=1):
    return {"expected_waiver_revision": rev, "idempotency_key": "waiver-" + label,
            "evidence_refs": fields["evidence_refs"],
            "reason": {"approve": "The bounded independent review accepts the exception.",
                       "reject": "The independent review declines this fixture exception.",
                       "revoke": "The review exception is withdrawn after verification."}[label]}

def waiver_workflow():
    fields = fixture["review"]
    call("waiver.requested", "GET", waiver, fields=fields, query={"evaluated_at": now()})
    approve = {**waiver_intent(fields, "approve"), "decision": "approve"}
    call("waiver.review_stale", "POST", waiver + "/review", fields=fields,
         data={**approve, "expected_waiver_revision": 2, "idempotency_key": "waiver-review-stale"}, status=None)
    reviewed = call("waiver.approve", "POST", waiver + "/review", fields=fields, data=approve)
    assert reviewed["status"] == "approved" and reviewed["waiver_revision"] == 2
    assert call("waiver.approve_replay", "POST", waiver + "/review", fields=fields,
                data=approve) == {**reviewed, "replayed": True}
    call("waiver.review_conflict", "POST", waiver + "/review", fields=fields,
         data={**approve, "reason": "A conflicting amendment."}, status=None)
    eval_stamp = now()
    verify = {"expected_waiver_revision": 2, "evaluated_at": eval_stamp, "idempotency_key": "waiver-revalidate"}
    call("waiver.revalidate_stale", "POST", waiver + "/revalidate", fields=fields,
         data={**verify, "expected_waiver_revision": 1, "idempotency_key": "waiver-revalidate-stale"}, status=None)
    call("waiver.revalidate", "POST", waiver + "/revalidate", fields=fields, data=verify, status=500)
    call("waiver.after_rejected_revalidate", "GET", waiver, fields=fields, query={"evaluated_at": now()})
    revoke = waiver_intent(fields, "revoke", rev=2)
    call("waiver.revoke_stale", "POST", waiver + "/revoke", fields=fields,
         data={**revoke, "expected_waiver_revision": 1, "idempotency_key": "waiver-revoke-stale"}, status=None)
    revoked = call("waiver.revoke", "POST", waiver + "/revoke", fields=fields, data=revoke)
    assert revoked["status"] == "revoked" and revoked["waiver_revision"] == 3
    assert call("waiver.revoke_replay", "POST", waiver + "/revoke", fields=fields,
                data=revoke) == {**revoked, "replayed": True}

    rejected = fixture["reject"]
    decline = {**waiver_intent(rejected, "reject"), "decision": "reject"}
    outcome = call("waiver.reject", "POST", waiver + "/review", fields=rejected, data=decline)
    assert outcome["status"] == "rejected" and outcome["waiver_revision"] == 2
    call("waiver.peer", "POST", waiver + "/review",
         fields={**fields, "board_id": rejected["board_id"]}, data=approve, status=None)
    state["evaluated_at"] = now()
    state["revalidate"] = verify

def reads():
    if "skip_id" in state:
        skip_reads()
    waiver_reads()

def skip_reads():
    fields = {**fixture["history"], "skip_id": state["skip_id"]}
    call("final.skip.revoked", "GET", skip_detail, fields=fields)
    call("final.skip.active", "GET", skip_detail, fields={**fields, "skip_id": state["replacement_skip_id"]})
    call("final.skip.active_list", "GET", skips, fields=fields, query={"status": "active", "projection": "full"})
    call("final.skip.revoked_list", "GET", skips, fields=fields, query={"status": "revoked", "projection": "full"})
    head = call("final.skip.page_one", "GET", skips, fields=fields, query={"limit": 1})
    cursor = head.get("next_cursor")
    if cursor:
        call("final.skip.page_two", "GET", skips, fields=fields, query={"limit": 1, "cursor": cursor})
def waiver_reads():
    for label in ("review", "reject"):
        selected = fixture[label]
        call(f"final.{label}.detail", "GET", waiver, fields=selected, query={"evaluated_at": state["evaluated_at"]})
        call(f"final.{label}.events", "GET", waiver + "/events", fields=selected)

try:
    if phase == "initial":
        skip_workflow()
        save("state", state)
        waiver_workflow()
        save("state", state)
    else:
        state.update(json.loads((stage / "state.json").read_bytes()))
    reads()
finally:
    save(phase, {"cases": cases, "state": state})

