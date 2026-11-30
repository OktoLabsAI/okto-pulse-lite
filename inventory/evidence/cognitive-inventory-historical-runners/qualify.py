from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

edition, phase = sys.argv[1:]
root = Path(__file__).resolve().parent
directory = root / edition
home = (directory / "home").resolve(strict=True)
assert home.is_relative_to(root)
origin = json.loads((directory / f"ready-{phase}.json").read_bytes())["origin"]
opener = build_opener(ProxyHandler({}))
legacy = json.loads((directory / "legacy-probe.json").read_bytes())["legacy_empty"]["board"]
materialized = json.loads((directory / "fixture.json").read_bytes())["board"]
generation = "00000000-1111-4000-8000-000000000004"
task = "task:00000000-1111-4000-8000-000000000003"
spec = "spec:00000000-1111-4000-8000-000000000002"
missing = "00000000-1111-4000-8000-000000000001"
host, core = ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")
adapter = import_module(host + ".adapters.rebuild_audit_storage")
native = import_module(core + ".kg.rebuild_audit")
for module in (adapter, native):
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve() / "Lib/site-packages")
store = native.CognitiveConsolidationItemStore(
    artifact_store=adapter.CommunityFileSystemRebuildAuditArtifactStore(home))

def call(path, board=legacy, **options):
    query = urlencode({"board_id": board, **options})
    request = Request(origin + "/api/v1" + path + "?" + query, method="GET")
    try:
        response = opener.open(request, timeout=45)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)

def ledger_digest():
    record = store.load_record(legacy, generation)
    return sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()

if phase == "1":
    rows = tuple({"artifact_type": source_ref.split(":")[0], "source_ref": source_ref, "content_hash": key * 64}
                 for source_ref, key in ((task, "a"), (spec, "b")))
    marker = store.materialize_from_marker(
        board_id=legacy, kg_generation_id=generation, event_ref="evt-cognitive-inventory-fixture",
        source_set=rows, recorded_at="2026-01-01T00:00:00+00:00")
    assert marker.item_count == 2, marker
    row = next(item for item in store.list_items(legacy, generation) if item.source_ref == task)
    row = store.update_item(board_id=legacy, kg_generation_id=generation, item_id=row.item_id,
                            new_status="skipped", updated_by_agent_id="fixture-writer", outcome_type="no_action_required",
                            reason_code="no_reusable_learning", justification="Synthetic no-action closeout",
                            actor="fixture-writer")
    assert row.status == "skipped"

before = ledger_digest()
health_status, health = call("/kg/health")
assert health_status == 200 and health["metric_status"] == "available"
assert health["materialization_state"] == "not_materialized" and health["source_count"] == 0
path = "/kg/cognitive-effectiveness/inventory"
cases = {
    "inventory": (200, legacy, {}),
    "matching_filter": (200, legacy, {"artifact_id": spec}),
    "include_candidate_logs": (200, legacy, {"artifact_id": spec, "include_candidate_logs": "true"}),
    "unknown_filter": (200, legacy, {"artifact_id": "spec:" + missing}),
    "working": (200, legacy, {"graph_layer": "working"}),
    "all": (200, legacy, {"graph_layer": "all"}),
    "invalid_filter": (400, legacy, {"artifact_id": "invalid"}),
    "invalid_layer": (400, legacy, {"graph_layer": "invalid"}),
    "missing_board": (404, missing, {}),
    "materialized_metrics_unavailable": (503, materialized, {}),
}
capture = {}
for name, (expected, board, options) in cases.items():
    status, body = call(path, board, **options)
    print(name, status, len(body.get("artifacts", [])), flush=True)
    assert status == expected, (name, expected, status, body)
    if expected == 200:
        timestamp = datetime.fromisoformat(body.pop("generated_at"))
        assert timestamp.utcoffset() is not None and abs((timestamp - datetime.now(timezone.utc)).total_seconds()) < 180
        assert body.pop("board_id") == legacy
        assert body["read_only"] is True
        assert body["graph_layer"] == options.get("graph_layer", "canonical")
        assert body["artifact_filter"] == options.get("artifact_id")
    capture[name] = {"status": status, "body": body}

full = capture["inventory"]["body"]
expected_rows = {task: "no_action_required", spec: "extracted_candidate"}
for name in ("inventory", "working", "all"):
    body = capture[name]["body"]
    assert {r["artifact_ref"]: r["state"] for r in body["artifacts"]} == expected_rows
    assert all(r["evidence_source"] == "consolidation_item" and r["confidence"] == "observed" for r in body["artifacts"])
    assert body["totals"]["no_action_required"] == body["totals"]["extracted_candidate"] == 1
filtered = capture["matching_filter"]["body"]["artifacts"]
assert [r["artifact_ref"] for r in filtered] == [spec]
assert capture["include_candidate_logs"]["body"]["artifacts"] == [dict(filtered[0], candidate_log_refs=[])]
assert "candidate_log_refs" not in filtered[0]
assert capture["unknown_filter"]["body"]["artifacts"] == []
assert all(value == 0 for value in capture["unknown_filter"]["body"]["totals"].values())
assert capture["materialized_metrics_unavailable"]["body"]["detail"]["error"] == "kg_metric_unavailable"
assert before == ledger_digest()
result = {"health": {key: health[key] for key in ("metric_status", "materialization_state", "source_count", "classification_reason")},
          "ledger_unchanged": True, "cases": capture}
(directory / f"qualified-{phase}.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
if phase == "2":
    assert result == json.loads((directory / "qualified-1.json").read_bytes())

