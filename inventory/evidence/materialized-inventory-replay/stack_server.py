"""Replay the native stage Knowledge and Q&A APIs on two isolated test homes."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

ROOT = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
WORK = Path(__file__).resolve().parent
PINNED = ROOT.parent / "pinned"
sys.path.insert(0, str(ROOT / "scripts"))
from smoke_lite_wheel import port, wait_for_api

stages = {"ideations": "ideation", "refinements": "refinement", "specs": "spec"}
content = "# Release constraints\n\nOnly fixture data belongs in this replay."
opener = build_opener(ProxyHandler({}))


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class Replay:
    def __init__(self, directory):
        self.directory = directory
        self.cases = {}
        self.ids = {}

    def remember(self, label, value):
        UUID(value)
        assert value not in self.ids
        self.ids[value] = label
        return value

    def call(self, name, method, path, expect=200, payload=None, route=None):
        request = Request(self.origin + "/api/v1" + path, method=method)
        if payload is not None:
            request.data = json.dumps(payload).encode()
            request.add_header("Content-Type", "application/json")
        try:
            response = opener.open(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            record = {"method": method, "route": route, "status": response.status,
                      "body": json.loads(raw) if raw else None}
        assert name not in self.cases
        self.cases[name] = record
        assert record["status"] == expect, (name, expect, record)
        return record["body"]

    def fixtures(self, home):
        board = self.call("fixture.board", "POST", "/boards", 201, {"name": "Stage evidence replay"})
        board_id = self.remember("board", board["id"])
        ids = {}
        for label in ("main", "peer"):
            ideation = self.call(f"fixture.{label}.ideation", "POST", f"/boards/{board_id}/ideations", 201,
                                 {"title": f"Ideation {label}"})
            spec = self.call(f"fixture.{label}.spec", "POST", f"/boards/{board_id}/specs", 201,
                             {"title": f"Spec {label}", "delivery_context": "greenfield"})
            ids[label] = {
                "ideations": self.remember(f"ideation:{label}", ideation["id"]),
                "specs": self.remember(f"spec:{label}", spec["id"]),
                "refinements": self.remember(f"refinement:{label}", str(uuid4())),
            }
        databases = list(home.rglob("pulse.db"))
        assert len(databases) == 1, list(home.glob("*"))
        database, = databases
        assert database.resolve().is_relative_to(home.resolve())
        with sqlite3.connect(database, timeout=30) as db:
            db.execute("PRAGMA foreign_keys=ON")
            for stage_ids in ids.values():
                ideation_id = stage_ids["ideations"]
                owner, = db.execute("SELECT created_by FROM ideations WHERE id = ?", (ideation_id,)).fetchone()
                db.execute(
                    """INSERT INTO refinements
                       (id, ideation_id, board_id, title, status, edition, version, created_by, delivery_context)
                       VALUES (?, ?, ?, ?, 'draft', 1, 1, ?, 'greenfield')""",
                    (stage_ids["refinements"], ideation_id, board_id, "Refinement fixture", owner),
                )
        return ids

    def exercise(self, fixtures):
        persisted = {}
        missing = "00000000-0000-4000-a000-000000000002"
        for stage, singular in stages.items():
            ids = {label: stage_ids[stage] for label, stage_ids in fixtures.items()}
            template = f"/api/v1/{stage}/{{{singular}_id}}"
            for label, parent_id in ids.items():
                path = f"/{stage}/{parent_id}"
                for kind in ("knowledge", "qa"):
                    result = self.call(f"{stage}.{label}.{kind}.empty", "GET", f"{path}/{kind}",
                                       route=f"{template}/{kind}")
                    assert result == [], result

            knowledge_ids = {}
            for label, parent_id in ids.items():
                path = f"/{stage}/{parent_id}"
                kb = self.call(f"{stage}.{label}.knowledge.create", "POST", f"{path}/knowledge", 201,
                               {"title": f"Constraints {label}", "description": f"Notes for {label}",
                                "content": content, "mime_type": "text/markdown"},
                               route=f"{template}/knowledge")
                kb_id = self.remember(f"{singular}:{label}:knowledge", kb["id"])
                knowledge_ids[label] = kb_id
                qa = self.call(f"{stage}.{label}.qa.create", "POST", f"{path}/qa", 201,
                               {"question": f"What is the limit for {label}?", "question_type": "text"},
                               route=f"{template}/qa")
                self.remember(f"{singular}:{label}:qa", qa["id"])
                reads = {
                    "knowledge.list": (f"{path}/knowledge", f"{template}/knowledge"),
                    "knowledge.detail": (f"{path}/knowledge/{kb_id}", f"{template}/knowledge/{{knowledge_id}}"),
                    "qa.list": (f"{path}/qa", f"{template}/qa"),
                }
                for case, (uri, route) in reads.items():
                    name = f"{stage}.{label}.{case}"
                    body = self.call(name, "GET", uri, route=route)
                    if case == "knowledge.list":
                        item, = body
                        assert item["id"] == kb_id and "content" not in item
                        assert item["title"] == f"Constraints {label}"
                    if case == "knowledge.detail":
                        assert body["content"] == content
                        assert {k: v for k, v in body.items() if k != "created_at"} == {
                            k: v for k, v in kb.items() if k != "created_at"
                        }
                        assert datetime.fromisoformat(body["created_at"]).replace(tzinfo=None) == (
                            datetime.fromisoformat(kb["created_at"]).replace(tzinfo=None)
                        )
                    if case == "qa.list":
                        assert body == [qa] and qa["question"] == f"What is the limit for {label}?"
                    persisted[name] = (uri, route, body)

            for kind in ("knowledge", "qa"):
                self.call(f"{stage}.{kind}.missing_parent", "GET", f"/{stage}/{missing}/{kind}", 404,
                          route=f"{template}/{kind}")
            self.call(f"{stage}.knowledge.wrong_parent", "GET",
                      f"/{stage}/{ids['peer']}/knowledge/{knowledge_ids['main']}", 404,
                      route=f"{template}/knowledge/{{knowledge_id}}")
            self.call(f"{stage}.knowledge.missing_parent_detail", "GET",
                      f"/{stage}/{missing}/knowledge/{knowledge_ids['main']}", 404,
                      route=f"{template}/knowledge/{{knowledge_id}}")
        return persisted

    def normalize(self, value, key=""):
        if isinstance(value, dict):
            return {key: self.normalize(child, key) for key, child in value.items()}
        if isinstance(value, list):
            return [self.normalize(child, key) for child in value]
        if isinstance(value, str):
            if key in {"created_at", "updated_at", "asked_at", "answered_at"}:
                timestamp = datetime.fromisoformat(value)
                assert timestamp.year >= 2025
                return {"generated_timestamp": True, "aware": timestamp.utcoffset() is not None}
            for generated_id, label in self.ids.items():
                value = value.replace(generated_id, f"<{label}>")
        return value


@contextmanager
def serve(edition, directory, home, phase, sources):
    env = os.environ.copy()
    for key in (
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "API_KEY",
        "PYTHONPATH", "PYTHONHOME", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
    ):
        env.pop(key, None)
    env.update(HOST="127.0.0.1", MCP_HOST="127.0.0.1", KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
               OKTO_PULSE_NO_BANNER="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1",
               OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home))
    code = f"""
import importlib, sys
from pathlib import Path
sys.path[:0] = {sources!r}
entry = {'okto_pulse.community.cli' if edition == 'baseline' else 'pulse_lite.cli'!r}
cli = importlib.import_module(entry)
assert Path(cli.__file__).resolve().is_relative_to(Path({(sources[1] if sources else str(Path(sys.prefix)))!r}))
print("loaded", cli.__file__, flush=True)
import logging
for logger in ("core.services.kg_health_service", "okto_pulse.core.services.kg_health_service"):
    logging.getLogger(logger).setLevel(logging.DEBUG)


import sys, importlib, threading, time, traceback
prefix = 'okto_pulse.core' if entry.startswith('okto_pulse.') else 'core'
target = importlib.import_module(prefix + '.kg.global_discovery.layer_parity').collect_digest_layer_mismatch_inputs.__code__
traced = set(('_call_runtime', '_acquire_live_snapshot', 'revalidate_snapshot', 'acquire_global_route',
              '_resolve_global_snapshot', '_resolve_active_generation', 'read_active_generation',
              '_active_global_generation', 'admit_grafx_route', 'execute', 'health_query_timeout',
              '_read_active_pointer', '_read_manifest', '_require_no_alias', '_require_expected_path',
              '_protected_children', 'hash_storage_tree', 'inspect_global_route'))
local = threading.local()
def start_step(code, offset):
    if code is target:
        local.calls = []
        local.stack = []
        local.started = time.monotonic()
    elif getattr(local, 'stack', None) is not None and code.co_name in traced:
        local.stack.append((code, time.monotonic()))
def end_step(code, offset, result=None):
    stack = getattr(local, 'stack', None)
    if code is target and stack is not None:
        total = (time.monotonic() - local.started) * 1000
        print('digest_parity_timings', round(total, 2), local.calls, flush=True)
        local.stack = None
    elif stack and stack[-1][0] is code:
        _, started = stack.pop()
        elapsed = (time.monotonic() - started) * 1000
        if elapsed >= 1:
            local.calls.append((code.co_name, code.co_filename.rsplit('/', 1)[-1], code.co_firstlineno, round(elapsed, 2)))
def record_raise(code, offset, error):
    if code is target:
        detail = getattr(error, 'details', None) or dict()
        stack = [(item.name, item.lineno) for item in traceback.extract_tb(error.__traceback__)]
        print('digest_parity_stack', type(error).__name__, detail.get('reason'), stack, flush=True)
monitor = sys.monitoring
monitor.use_tool_id(4, 'r5_digest_stack')
monitor.register_callback(4, monitor.events.PY_START, start_step)
monitor.register_callback(4, monitor.events.PY_RETURN, end_step)
monitor.register_callback(4, monitor.events.PY_UNWIND, end_step)
monitor.register_callback(4, monitor.events.RAISE, record_raise)
monitor.set_events(4, monitor.events.PY_START | monitor.events.PY_RETURN | monitor.events.PY_UNWIND | monitor.events.RAISE)
cli.main()
"""
    args = [sys.executable, "-I", "-B", "-u", "-c", code]
    home_args = [] if edition == "baseline" else ["--home", str(home)]
    if phase == 1 and edition == "baseline":
        with (directory / "init.log").open("wb") as log:
            subprocess.run([*args, "init"], cwd=directory, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=240, check=True)
    api, mcp = port(), port()
    while mcp == api:
        mcp = port()
    origin = f"http://127.0.0.1:{api}"
    log_path = directory / f"serve-{phase}.log"
    with log_path.open("wb") as log:
        child = subprocess.Popen(
            [*args, "serve", *home_args, "--api-port", str(api), "--mcp-port", str(mcp), "--accept-terms"],
            cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            wait_for_api(child, opener, origin, log_path, startup_timeout=240)
            yield origin
        finally:
            if child.poll() is None:
                child.send_signal(signal.CTRL_BREAK_EVENT)
                try:
                    child.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                    raise


def run(edition):
    directory = WORK / (sys.argv[2] if len(sys.argv) > 2 else edition)
    directory.mkdir()
    home = directory / "home"
    sources = []
    replay = Replay(directory)
    try:
        with serve(edition, directory, home, 1, sources) as replay.origin:
            fixtures = replay.fixtures(home)
            persisted = replay.exercise(fixtures)
        with serve(edition, directory, home, 2, sources) as replay.origin:
            for name, (uri, route, before) in persisted.items():
                after = replay.call(f"{name}.restart", "GET", uri, route=route)
                assert after == before, (name, before, after)
        witnessed = {name: case for name, case in replay.cases.items() if case["route"] is not None}
        write_json(directory / "normalized.json", replay.normalize(witnessed))
        print(f"{edition}: {len(witnessed)} HTTP cases, {len(persisted)} restart reads")
    finally:
        write_json(directory / "raw.json", replay.cases)
        write_json(directory / "generated-identifiers.json", replay.ids)


if __name__ == "__main__":
    run(sys.argv[1])

