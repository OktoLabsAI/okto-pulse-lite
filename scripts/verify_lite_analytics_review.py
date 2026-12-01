"""Verify the installed Analytics review and its retained frontend tests."""

import re
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from lite_baseline_inventory import git, tree_files
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_task_threshold_labels import read_frontend_suites


def verify_analytics_review_replay(root, report, threshold):
    replay = report["qualified_replay"]

    def read(proof):
        return read_json(verify_file(root, proof))

    wheel = verify_file(root, report["wheel"])
    verify_file(root, replay["runner"])
    provenance = read(replay["provenance"])
    with ZipFile(wheel) as package:
        count = sum(not member.is_dir() and not member.filename.endswith(".dist-info/RECORD")
                    for member in package.infolist())
    require(provenance["wheel"] == report["wheel"] and provenance["source_commit"] == report["product_commit"]
            and provenance["installed_members_checked"] == count and provenance["original_stores_used"] is False
            and provenance["sqlite_integrity"] == "ok" and provenance["source_runner_sha256"] == replay["runner"]["sha256"],
            "The Analytics replay used unexpected installed bytes or stores")
    log = verify_file(root, replay["serve_log"]).read_bytes()
    started = set(re.findall(rb"Started server process \[(\d+)\]", log))
    stopped = set(re.findall(rb"Finished server process \[(\d+)\]", log))
    require(len(started) == 1 and started == stopped, "The Analytics replay lacks a complete installed server lifecycle")
    calls = read(replay["runtime"])
    original = report["observations"]
    board = calls["board"]["body"]["id"]
    peer = calls["unassigned_board"]["body"]["id"]
    require(board != peer, "The unassigned Analytics fixture must use a second board")

    def metric(label, name, status, target=board):
        call = calls[label]
        route = urlsplit(call["route"])
        query = parse_qs(route.query)
        require(call["method"] == "GET" and call["status"] == status
                and route.path == f"/boards/{target}/analytics/metrics" and query.get("metric_type") == [name],
                f"Unexpected installed Analytics request or result for {label}")
        return call["body"], query

    for name, status in original["metric_statuses"].items():
        metric(f"metric.{name}", name, status)
    for label, status, target in (("invalid_key", 401, board), ("unauthorized", 401, board),
                                  ("unassigned", 404, peer), ("missing", 404, "00000000-0000-4000-8000-000000000099")):
        expected = original[label] if status == 401 else original["restricted_boards"][label]
        require(metric(label, "overview", status, target)[0] == expected, f"Analytics access denial changed for {label}")
    for label, name in (("unknown_metric", "unknown"), ("invalid_temporal_query", "canonical_coverage")):
        require(metric(label, name, 400)[0] == original[label], f"Analytics validation changed for {label}")
    day = provenance["day"]
    for label, field, dates in (
        ("calendar_day", "calendar_day_tasks", {"from_date": [day], "to_date": [day]}),
        ("exclusive_midnight", "exclusive_midnight_tasks", {"to_date": [day+"T00:00:00Z"]}),
        ("legacy_invalid_date", "legacy_invalid_date_tasks", {"from_date": ["not-a-date"], "to_date": ["not-a-date"]}),
    ):
        body, query = metric(label, "funnel", 200)
        require(all(query.get(key) == value for key, value in dates.items()) and body["cards"] == original["windows"][field],
                f"Analytics UTC window or legacy fallback changed for {label}")

    def obligation_rows(body):
        rows = [row for group in body["coverage"] for row in group["rows"]]
        by_id = {row["identity"]["obligation_id"]: row for row in rows}
        require(len(rows) == 2 and by_id.keys() == {"fr_note", "dec_store"},
                "The Analytics fixture returned unexpected or repeated obligations")
        return by_id

    agent = obligation_rows(calls["metric.canonical_coverage"]["body"])
    operator = calls["operator_canonical"]
    require(operator["route"] == f"/boards/{board}/analytics/coverage/canonical" and operator["status"] == 200
            and operator["method"] == "GET" and obligation_rows(operator["body"]) == agent,
            "Agent and operator Analytics disagree about the seeded obligations")
    spec = calls["spec"]["body"]["id"]
    cards = {calls[f"card.{index}"]["body"]["card"]["id"] for index in (1, 2)}
    for name, field in (("fr_note", "requirement_row"), ("dec_store", "decision_row")):
        row = agent[name]
        expected = original[field]
        require(set(row) == set(original["inherited_obligation_fields"])
                and row["identity"] == {**expected["identity"], "spec_id": spec}
                and all(row[key] == expected[key] for key in ("state", "applicable", "covered", "skip", "reason")),
                f"Analytics changed the inherited obligation contract for {name}")
    requirement, decision = agent["fr_note"], agent["dec_store"]
    require(len(requirement["evidence"]) == len(cards)
            and {item["parent_card_id"] for item in requirement["evidence"]} == cards
            and requirement["authority_ref"] == f"spec:{spec}:edition:1:functional_requirements:fr_note"
            and all(item["source_ref"] == f"card:{item['parent_card_id']}" and item["relation_type"] == "implements"
                    and item["eligibility"] == "eligible" and item["obligation"] == requirement["identity"]
                    for item in requirement["evidence"])
            and decision["evidence"] == [] and decision["authority_ref"] is None,
            "Analytics changed the linked Task witness or the unavailable Decision")

    negative = read(replay["before_review_failure"])
    audit = read(replay["before_review_file_audit"])
    blocked = {row["candidate_path"] for row in report["files"]}
    previous = "b48e885097ea9acbe428cdac7834ec2b615fe655"
    require(negative["candidate_commit"] == audit["candidate_commit"] == previous and negative["exit_code"] == 1
            and set(negative["diagnostic"].splitlines()[1:]) == blocked
            and {row["candidate_path"] for row in audit["analytics_files_requiring_review"]} == blocked,
            "The Analytics file guard did not reject the five historical unreviewed deltas")

    qualification = threshold["release_qualification"]["frontend_replay"]
    run = qualification["runs"]["threshold"]
    require(run["commit"] == report["product_commit"], "Analytics frontend proof comes from another revision")
    verify_file(root, qualification["loader"])
    suites, _ = read_frontend_suites(root, run["full"])
    tree = tree_files(run["commit"])
    overridden = git("diff", "--name-only", run["commit"], qualification["reference_checkout"], "--", "frontend")
    require(run["overrides"] == {path: tree[path][1] for path in overridden.decode().splitlines()},
            "The Analytics frontend proof was collected with different revision overrides")
    selected = {path for path in tree if path.startswith("frontend/src/components/analytics/")
                and path.endswith((".test.ts", ".test.tsx"))}
    selected.add("frontend/src/components/code-traceability/__tests__/ScopeProgressPanel.test.tsx")
    require(replay["frontend_test_blobs"] == {path: tree[path][1] for path in selected}
            and all(run["overrides"].get(path, tree[path][1]) == tree[path][1] for path in selected),
            "The Analytics frontend selection differs from the reviewed test source")
    cases = [case for path in sorted(selected) for case in suites[path.removeprefix("frontend/")]]
    frontend = report["frontend"]
    require(len(selected) == frontend["files"] and len(cases) == frontend["passed"]
            and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case),
            "The retained Analytics and Scope Progress suites did not pass")
