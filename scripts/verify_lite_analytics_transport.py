"""Replay tagged Analytics reads and exports against an installed R5 wheel."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib.metadata import distribution
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from lite_baseline_inventory import BASELINES
from smoke_lite_wheel import port, wait_for_api
from verify_lite_board_settings_runtime import FLOW_SETTINGS, serve
from verify_lite_wheel import verify_installed_wheel


ANALYTICS = "/boards/{board_id}/analytics"
JSON_REPORTS = (
    "blockers", "funnel", "quality", "coverage", "validations", "spec/{spec_id}", "agents",
    "coverage/canonical", "flow-health", "flow-health/settings", "delivery-intelligence",
    "kg", "kg-effectiveness", "bug-clusters", "readiness/spec", "readiness/policy-resource",
    "entity/{entity_type}/{entity_id}",
)
CSV_REPORTS = (
    "export", "coverage/canonical/export", "flow-health/export", "delivery-intelligence/export",
    "kg/export", "kg-effectiveness/export", "readiness/spec/export", "readiness/policy-resource/export",
    "entity/{entity_type}/{entity_id}/export",
)
OPENER = build_opener(ProxyHandler({}))
ISOLATED_ENV = {
    "HOST": "127.0.0.1", "MCP_HOST": "127.0.0.1", "KG_EMBEDDING_MODE": "stub",
    "KG_CLEANUP_ENABLED": "false", "OKTO_PULSE_NO_BANNER": "1", "OKTO_PULSE_SKIP_DEMO_SEED": "1",
    "PYTHONIOENCODING": "utf-8", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
}
TAG_ENTRY = """
import sys
sys.path.insert(0, sys.argv[1])
from verify_lite_analytics_transport import verify_tag_sources
verify_tag_sources(*sys.argv[2:4])
del sys.argv[1:4]
from okto_pulse.community.cli import main
main()
"""


def verify_tag_sources(core: str, community: str) -> None:
    for edition, checkout, name in (
        ("core", core, "okto-pulse-core"), ("community", community, "okto-pulse"),
    ):
        package = distribution(name)
        assert package.version == "0.4.3"
        installed = Path(package.locate_file(f"okto_pulse/{edition}")).resolve()
        assert installed.is_relative_to(Path(sys.prefix).resolve()), installed
        source = Path(checkout) / f"src/okto_pulse/{edition}"
        expected = {file.relative_to(source) for file in source.rglob("*.py")}
        actual = {file.relative_to(installed) for file in installed.rglob("*.py")}
        assert expected == actual, (edition, expected - actual, actual - expected)
        for relative in expected:
            assert (source / relative).read_bytes() == (installed / relative).read_bytes(), relative


def isolated_environment() -> dict[str, str]:
    excluded = {
        "API_KEY", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT",
        "PUBLIC_HOST", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME",
        "OKTO_PULSE_DATA_DIR",
    }
    return {**{key: value for key, value in os.environ.items() if key.upper() not in excluded}, **ISOLATED_ENV}


@contextmanager
def tagged(python: Path, sources: dict, directory: Path, *, attempt: int = 1):
    data = directory / "data"
    if attempt == 1:
        data.mkdir()
    env = isolated_environment()
    env.update(
        DATA_DIR=str(data),
        DATABASE_URL=f"sqlite+aiosqlite:///{(data / 'pulse.db').as_posix()}",
        KG_BASE_DIR=str(directory / "kg"), UPLOAD_DIR=str(directory / "uploads"),
        METRICS_DIR=str(directory / "metrics"),
    )
    command = [str(python), "-I", "-B", "-u", "-c", TAG_ENTRY, str(Path(__file__).resolve().parent),
               *(str(path) for path in sources.values())]
    if attempt == 1:
        with (directory / "init.log").open("wb") as log:
            subprocess.run([*command, "init"], cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
                           timeout=180, check=True)
    api_port, mcp_port = port(), port()
    while api_port == mcp_port:
        mcp_port = port()
    origin = f"http://127.0.0.1:{api_port}"
    log_file = directory / ("server.log" if attempt == 1 else f"server-{attempt}.log")
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with log_file.open("wb") as log:
        process = subprocess.Popen(
            [*command, "serve", "--accept-terms", "--api-port", str(api_port), "--mcp-port", str(mcp_port)],
            cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT, **group,
        )
        try:
            wait_for_api(process, OPENER, origin, log_file, 180)
            yield origin
        finally:
            if process.poll() is None:
                process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                try:
                    process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise RuntimeError(f"Tagged server failed to stop. See {log_file}")


def http(origin: str, path: str, *, method=None, payload=None, status=200):
    content = None if payload is None else json.dumps(payload).encode()
    request = Request(origin + "/api/v1" + path, content, {"Content-Type": "application/json"}, method=method)
    try:
        response = OPENER.open(request, timeout=90)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        expected = (status,) if isinstance(status, int) else status
        assert response.status in expected, (request.get_method(), path, response.status, status, raw[:700])
        media_type = response.headers.get_content_type()
        if media_type == "text/csv":
            body = list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))
            return {"status": response.status, "content_type": media_type,
                    "attachment": response.headers["Content-Disposition"], "body": body}
        assert media_type == "application/json", (path, media_type)
        return {"status": response.status, "content_type": media_type, "body": json.loads(raw)}


def seed(origin: str) -> dict[str, str]:
    board = http(origin, "/boards", payload={"name": "=Analytics preservation"}, status=201)["body"]
    board_path = "/boards/" + board["id"]
    ideation = http(origin, board_path + "/ideations", payload={"title": "Retained analytics ideation"}, status=201)["body"]
    spec = http(origin, board_path + "/specs",
                payload={"title": "Retained analytics spec", "delivery_context": "greenfield"}, status=201)["body"]
    # Creation timestamps are rounded to seconds in SQLite. Give pagination two distinct sort keys.
    time.sleep(1.1)
    control = http(origin, board_path + "/specs",
                   payload={"title": "Control spec", "delivery_context": "greenfield"}, status=201)["body"]
    card = http(origin, board_path + "/cards",
                payload={"title": "Retained analytics task", "spec_id": spec["id"]}, status=201)["body"]
    card = card.get("card", card)
    return {"board_id": board["id"], "ideation_id": ideation["id"], "spec_id": spec["id"],
            "control_spec_id": control["id"], "card_id": card["id"]}


def requests(today) -> dict[str, tuple[str, str, int]]:
    current = urlencode({"from": today - timedelta(days=2), "to": today})
    past = urlencode({"from": "2000-01-01", "to": "2000-01-02"})
    checks = {}

    def add(name, route, *, query="", status=200):
        checks[name] = (route, query, status)

    for suffix in JSON_REPORTS + CSV_REPORTS:
        query = "" if suffix.endswith("/settings") or "entity/" in suffix else current
        add(suffix, ANALYTICS + "/" + suffix, query=query)
    add("overview", "/analytics/overview", query=current)
    add("overview export", "/analytics/overview/export", query=current)
    add("funnel outside fixture dates", ANALYTICS + "/funnel", query=past)
    add("velocity daily", ANALYTICS + "/velocity", query=current + "&granularity=day&days=3")
    add("velocity weekly", ANALYTICS + "/velocity", query=current + "&granularity=week&weeks=2")
    add("velocity invalid granularity", ANALYTICS + "/velocity", query="granularity=hour", status=400)
    add("entities first page", ANALYTICS + "/entities", query=current + "&type=spec&limit=1")
    add("entities second page", ANALYTICS + "/entities", query=current + "&type=spec&limit=1&offset=1")
    add("entities outside fixture dates", ANALYTICS + "/entities", query=past + "&type=spec")
    add("entities search bypasses dates", ANALYTICS + "/entities", query=past + "&type=spec&search=RETAINED")
    add("entities invalid type", ANALYTICS + "/entities", query="type=unsupported", status=400)
    add("entity missing", ANALYTICS + "/entity/{entity_type}/{entity_id}", query="", status=404)
    return checks


def normalize(value, replacements):
    if isinstance(value, dict):
        return {normalize(key, replacements): normalize(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize(item, replacements) for item in value]
    if isinstance(value, str):
        for before, after in replacements.items():
            value = value.replace(before, after)
        value = re.sub(r"(\d{4}-\d{2}-\d{2})T\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]00:00)?", r"\1T<time>", value)
    return value


def exercise(origin: str, checks: dict) -> tuple[dict, dict]:
    ids = seed(origin)
    defaults = http(origin, "/boards")["body"]
    for item in defaults:
        if item["name"] == "My Board":
            ids["default_board_id"] = item["id"]
    replacements = {value: f"<{name}>" for name, value in ids.items()}
    raw = {}
    for name, (route, query, status) in checks.items():
        path = route.format(**ids, entity_type="spec", entity_id="missing" if status == 404 else ids["spec_id"])
        raw[name] = http(origin, path + ("?" + query if query else ""), status=status)
    for item in raw["flow-health"]["body"]["items"]:
        event = item["current_episode"]["entry_event_id"]
        if event:
            assert item["current_episode"]["authority_ref"] == "domain-event:" + event
            replacements[event] = "<event:" + replacements[item["subject"]["id"]].strip("<>") + ">"
    observed = {name: normalize_response(result, replacements) for name, result in raw.items()}
    for name in ("flow-health", "flow-health/export"):
        normalize_flow_health_clock(observed[name])
    verify_fixture_results(observed)
    flow_path = (ANALYTICS + "/flow-health/settings").format(**ids)
    default = observed["flow-health/settings"]["body"]["settings"]
    payload = {"expected_version": default["version"], **FLOW_SETTINGS}
    saved = http(origin, flow_path, method="PATCH", payload=payload)
    assert saved["body"]["settings"] == {"version": default["version"] + 1, **FLOW_SETTINGS}
    stale = http(origin, flow_path, method="PATCH", payload=payload, status=409)
    assert stale["body"]["detail"]["code"] == "flow_health_settings_version_conflict"
    assert http(origin, flow_path) == saved
    restored = http(origin, flow_path + "/restore", payload={"expected_version": saved["body"]["settings"]["version"]})
    assert restored["body"]["settings"] == {**default, "version": default["version"] + 2}
    assert http(origin, flow_path) == restored
    policy = {name: normalize(result, replacements) for name, result in
              (("saved", saved), ("stale", stale), ("restored", restored))}
    return observed, policy


def normalize_response(result: dict, replacements: dict) -> dict:
    result = normalize(result, replacements)
    body = result["body"]
    if isinstance(body, dict) and "query_fingerprint" in body:
        assert re.fullmatch(r"[0-9a-f]{64}", body["query_fingerprint"])
        body["query_fingerprint"] = "<query_fingerprint>"
    if result["content_type"] == "text/csv" and body[0] == ["path", "json_value"]:
        for row in body[1:]:
            if row[0] == "$.query_fingerprint":
                assert re.fullmatch(r"[0-9a-f]{64}", json.loads(row[1]))
                row[1] = '"<query_fingerprint>"'
    return result


def normalize_flow_health_clock(result: dict) -> None:
    """Qualify a fresh episode's age and compare the remaining business data."""
    body = result["body"]
    if result["content_type"] == "application/json":
        for item in body["items"]:
            episode = item["current_episode"]
            age = episode["age_seconds"]
            if age is not None:
                assert type(age) is int and 0 <= age < 120, age
                episode["age_seconds"] = "<fresh_episode_age>"
        return
    for row in body[1:]:
        if re.fullmatch(r"\$\.items\[\d+\]\.current_episode\.age_seconds", row[0]):
            age = json.loads(row[1])
            if age is not None:
                assert type(age) is int and 0 <= age < 120, age
                row[1] = '"<fresh_episode_age>"'


def verify_fixture_results(observed: dict) -> None:
    funnel = observed["funnel"]["body"]
    historic_funnel = observed["funnel outside fixture dates"]["body"]
    assert [funnel[key] for key in ("ideations", "specs", "cards")] == [1, 2, 1]
    assert [historic_funnel[key] for key in ("ideations", "specs", "cards")] == [0, 0, 0]
    for name, offset, title in (
        ("entities first page", 0, "Control spec"),
        ("entities second page", 1, "Retained analytics spec"),
    ):
        page = observed[name]["body"]
        assert (page["total"], page["offset"], page["limit"]) == (2, offset, 1)
        assert [item["title"] for item in page["items"]] == [title]
    assert observed["entities outside fixture dates"]["body"]["items"] == []
    search = observed["entities search bypasses dates"]["body"]
    assert search["total"] == 1 and [item["title"] for item in search["items"]] == ["Retained analytics spec"]
    detail = observed["entity/{entity_type}/{entity_id}"]["body"]
    assert detail["spec_id"] == "<spec_id>" and detail["title"] == "Retained analytics spec"
    assert [item["title"] for item in detail["cards"]] == ["Retained analytics task"]
    export = observed["overview export"]
    assert export["attachment"].startswith('attachment; filename="analytics-overview-')
    assert ["<board_id>", "'=Analytics preservation", "1", "2", "1", "0"] in export["body"]
    for name, response in observed.items():
        if response["content_type"] == "text/csv":
            assert response["body"] and response["attachment"].endswith('.csv"'), name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag-core", type=Path, required=True)
    parser.add_argument("--tag-community", type=Path, required=True)
    parser.add_argument("--tag-python", type=Path, required=True)
    parser.add_argument("--lite-python", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    sources = {"core": args.tag_core.resolve(), "community": args.tag_community.resolve()}
    pins = {}
    for edition, source in sources.items():
        pin = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
        assert pin == BASELINES[edition][1], (edition, pin)
        assert not subprocess.check_output(["git", "-C", str(source), "status", "--porcelain", "--untracked-files=no"])
        pins[edition] = pin
    output = args.output_dir.resolve()
    output.mkdir()
    tag_dir = output / "tagged"
    lite_dir = output / "lite"
    tag_dir.mkdir()
    lite_dir.mkdir()
    wheel = verify_installed_wheel(args.wheel.resolve(), Path(__file__).resolve().parents[1],
                                   args.lite_python.absolute())
    checks = requests(datetime.now(timezone.utc).date())
    with tagged(args.tag_python.absolute(), sources, tag_dir) as origin:
        tagged_results, tagged_policy = exercise(origin, checks)
    (output / "tagged.json").write_text(json.dumps(tagged_results, indent=2) + "\n", encoding="utf-8")
    with (lite_dir / "init.log").open("wb") as log:
        subprocess.run([str(args.lite_python.absolute()), "-I", "-B", "-u", "-m", "pulse_lite.cli",
                        "init", "--home", str(lite_dir / "lite-home")],
                       cwd=lite_dir, env=isolated_environment(), stdout=log, stderr=subprocess.STDOUT,
                       timeout=180, check=True)
    with serve(args.lite_python.absolute(), lite_dir, 1):
        log = (lite_dir / "serve-1.log").read_text(encoding="utf-8", errors="replace")
        origin = re.search(r"App:\s+(http://127\.0\.0\.1:\d+)", log)[1]
        lite_results, lite_policy = exercise(origin, checks)
    (output / "lite.json").write_text(json.dumps(lite_results, indent=2) + "\n", encoding="utf-8")
    summary = {"tags": pins, "wheel_sha256": sha256(args.wheel.read_bytes()).hexdigest(),
               "wheel": wheel, "matched": [], "differences": []}
    for name, (route, query, _) in checks.items():
        outcome = "matched" if tagged_results[name] == lite_results[name] else "differences"
        summary[outcome].append({"case": name, "route": "GET:/api/v1" + route, "query": query})
    summary["flow_health_policy"] = {"tagged": tagged_policy, "lite": lite_policy, "matched": tagged_policy == lite_policy}
    (output / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Matched {len(summary['matched'])} of {len(checks)} Analytics responses.")
    if summary["differences"] or not summary["flow_health_policy"]["matched"]:
        raise SystemExit(f"Review the differences in {output / 'comparison.json'}")


if __name__ == "__main__":
    main()
