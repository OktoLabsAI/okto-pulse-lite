"""Exercise the metric authoring delta in isolated tagged and Lite packages."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

repo, scratch, site = (Path(arg).resolve() for arg in sys.argv[1:4])
edition = sys.argv[4]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, opener, serve

directory = scratch / f"{edition}-package-r3"
directory.mkdir()
home = directory / "home"
replay = Replay(directory)
sources = [str(directory / "isolated-source-placeholder"), str(site)]
metric, = json.loads((repo / "tests/fixtures/guideline_revision_editor_contract.json").read_bytes())["response"]["revision"]["metrics"]
is_lite = edition == "lite"

with serve(edition, directory, home, 1, sources) as replay.origin:
    with opener.open(replay.origin + "/openapi.json", timeout=12) as response:
        contract = json.load(response)
    schemas = contract["components"]["schemas"]
    revision_fields = sorted(schemas["GuidelineRevisionPatchRequest"]["properties"])
    preview_fields = sorted(schemas["PreviewGuidelineImpactRequest"]["properties"])
    prefix = "/api/v1/boards/{board_id}/guidelines"
    def resolve(schema):
        return schemas[schema["$ref"].rsplit("/", 1)[-1]] if "$ref" in schema else schema

    def metrics_limit(envelope):
        aggregate = resolve(resolve(envelope)["properties"]["guidelines"]["items"])
        revision = resolve(aggregate["properties"]["revisions"]["items"])
        return revision["properties"]["metrics"].get("maxItems")

    import_schema = contract["paths"][prefix + "/import"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    export_schema = contract["paths"][prefix + "/export"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    import_ref = import_schema["$ref"]
    import_metrics_limit = metrics_limit(import_schema)
    export_metrics_limit = metrics_limit(export_schema)
    assert ("metrics" in revision_fields) is not is_lite
    assert ("proposed_metric_threshold_overrides" in preview_fields) is not is_lite
    assert (import_metrics_limit == 0) is is_lite and export_metrics_limit is None

    board = replay.call("board", "POST", "/boards", 201, {"name": "Guideline metrics audit"})["id"]
    base = f"/boards/{board}/guidelines"
    guide = replay.call("guide", "POST", base, 201, {
        "title": "Fixture guideline", "content": "Keep the original guideline revision.",
    })
    identity = guide["guideline_id"] if "guideline_id" in guide else guide["id"]
    revision_url = f"{base}/{identity}/revisions"
    export_url = base + "/export?" + urlencode({"guideline_ids": identity})
    initial = replay.call("initial", "GET", revision_url)
    assert len(initial["items"]) == 1
    first = initial["items"][0]["revision_id"]
    headings = {"idempotency_key": "fixture-title-only", "patch": {"title": "Fixture guideline revised"}}
    if is_lite:
        for name, value in (("null", None), ("empty", []), ("metric", [metric])):
            body = {**headings, "patch": {**headings["patch"], "metrics": value}}
            response = replay.call("revision-" + name, "POST", revision_url, 400, body)
            assert response["detail"]["code"] == "validation_failed"
        assert replay.call("revision-after-reject", "GET", revision_url) == initial
        written = replay.call("revision-valid", "POST", revision_url, 201, headings)
    else:
        written = replay.call("revision-valid", "POST", revision_url, 201, {
            **headings, "patch": {**headings["patch"], "metrics": [metric]},
        })
    revision = written["revision"]
    assert revision["revision_number"] == 2
    expected_metrics = [] if is_lite else [{**metric, "target_entity_types": sorted(metric["target_entity_types"])}]
    assert revision["metrics"] == expected_metrics

    global_guide = replay.call("catalog-guide", "POST", "/guidelines", 201, {
        "title": "Fixture catalog guideline", "content": "Keep global guideline configuration.",
    })
    catalog = f"{base}/{global_guide['id']}"
    preview_url = catalog + "/impact-previews"
    if not is_lite:
        replay.call("catalog-metric", "POST", catalog + "/revisions", 201, {
            "idempotency_key": "fixture-global-metric",
            "patch": {"metrics": [metric]},
        })
    preview = {"proposed_priority": 3, "proposed_enforcement": "advisory", "proposed_minimum_confidence": 81,
               "idempotency_key": "fixture-preview"}
    if is_lite:
        for name, value in (("null", None), ("empty", {}), ("override", {metric["code"]: 76})):
            response = replay.call("preview-" + name, "POST", preview_url, 400, {
                **preview, "proposed_metric_threshold_overrides": value,
            })
            assert response["detail"]["code"] == "validation_failed"
        receipt = replay.call("preview-valid", "POST", preview_url, 201, preview)["receipt"]
    else:
        receipt = replay.call("preview-valid", "POST", preview_url, 201, {
            **preview, "proposed_metric_threshold_overrides": {metric["code"]: 76},
        })["receipt"]
    assert receipt["proposed_minimum_confidence"] == 81
    assert receipt["proposed_metric_threshold_overrides"] == ({} if is_lite else {metric["code"]: 76})

    exported = replay.call("export", "GET", export_url)
    assert len(exported["guidelines"]) == 1 and len(exported["guidelines"][0]["revisions"]) == 2
    assert exported["guidelines"][0]["revisions"][-1]["metrics"] == revision["metrics"]
    if is_lite:
        with_metrics = deepcopy(exported)
        with_metrics["guidelines"][0]["revisions"][-1]["metrics"] = [metric]
        for dry_run in ("true", "false"):
            response = replay.call("metric-import-" + dry_run, "POST", base + "/import?dry_run=" + dry_run, 400, with_metrics)
            assert response["detail"]["code"] == "validation_failed"
    before_dry_import = replay.call("settled-revisions", "GET", revision_url)
    replay.call("valid-dry-import", "POST", base + "/import?dry_run=true", 200, exported)
    assert replay.call("after-dry-import", "GET", revision_url) == before_dry_import
    readback = replay.call("settled-revision-detail", "GET", f"{revision_url}/{revision['revision_id']}")["revision"]
    assert readback["metrics"] == revision["metrics"]

with serve(edition, directory, home, 2, sources) as replay.origin:
    assert replay.call("restart-revision", "GET", f"{revision_url}/{revision['revision_id']}")["revision"] == readback
    assert replay.call("restart-history", "GET", f"{revision_url}/{first}")["revision"]["metrics"] == []
    assert replay.call("restart-export", "GET", export_url)["guidelines"] == exported["guidelines"]

observations = {
    "edition": edition,
    "openapi": {"revision_fields": revision_fields, "preview_fields": preview_fields,
                "import_request_ref": import_ref, "import_metrics_limit": import_metrics_limit,
                "export_metrics_limit": export_metrics_limit},
    "http": {name: result["status"] for name, result in replay.cases.items()},
    "validation_errors": {name: result["body"]["detail"]["code"]
                          for name, result in replay.cases.items() if result["status"] == 400},
    "persistence": {"revision_count": 2, "export_metric_count": len(revision["metrics"]),
                    "retained_history": True, "equivalent_after_restart": True,
                    "minimum_confidence": 81, "effective_thresholds": receipt["proposed_metric_threshold_overrides"]},
    "original_stores_used": False,
}
(directory / "observed.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
