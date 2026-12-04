"""Compare one synthetic Story workflow with direct, native and Lite tools."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from smoke_lite_wheel import port, wait_for_api


NAME = "Offline retries"
TITLE = "Show pending offline retries"
DESCRIPTION = "As a dispatcher, I want to see pending retries while offline so I know what still needs attention."
TOPICS = ("Account recovery", NAME, "Release notes")
DRAFT_NEXT_STATES = ("triage", "ready")
APP_OPERATIONS = {
    "baseline": {"okto_pulse_list_by_board", "okto_pulse_create_story"},
    "lite": {"pulse_list", "pulse_read", "pulse_next", "pulse_discovery_save"},
}
WRITE_OPERATIONS = {"okto_pulse_create_story", "pulse_discovery_save", "save_draft_story"}
READ_OPERATIONS = {"okto_pulse_list_by_board", "pulse_list", "pulse_read", "pulse_next", "read_local_project"}
OPENER = build_opener(ProxyHandler({}))


def request(url, payload=None, *, method=None, headers=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", **(headers or {})}
    with OPENER.open(Request(url, data=data, method=method, headers=headers), timeout=timeout) as response:
        return json.load(response)


class McpSession:
    def __init__(self, url, credential):
        self.url = url
        self.headers = {"Authorization": f"Bearer {credential}",
                        "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        self.sequence = 0
        self.hello = self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                              "clientInfo": {"name": "r5-local-benchmark", "version": "1"}})
        self.headers["MCP-Protocol-Version"] = self.hello["protocolVersion"]
        self.rpc("notifications/initialized", notification=True)

    def rpc(self, method, params=None, *, notification=False):
        self.sequence += 1
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notification:
            body["id"] = self.sequence
        with OPENER.open(Request(self.url, json.dumps(body).encode(), self.headers), timeout=60) as response:
            if session := response.headers.get("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = session
            if notification:
                return None
            if response.headers.get_content_type() == "text/event-stream":
                for line in response:
                    if line.startswith(b"data:"):
                        candidate = json.loads(line[5:])
                        if candidate.get("id") == self.sequence:
                            message = candidate
                            break
                else:
                    raise RuntimeError(f"Missing MCP response for {method}")
            else:
                message = json.load(response)
        if "error" in message:
            raise RuntimeError(json.dumps(message["error"]))
        return message["result"]

    def pages(self, method, field):
        seen = set()
        items, params = [], None
        while True:
            page = self.rpc(method, params)
            items.extend(page[field])
            cursor = page.get("nextCursor")
            if not cursor:
                return items
            if cursor in seen:
                raise RuntimeError(f"Repeated cursor for {method}")
            seen.add(cursor)
            params = {"cursor": cursor}


def function(name, description, properties, required):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required,
                           "additionalProperties": False}}}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def scoreable_answer(content):
    text = (content or "").strip()
    try:
        answer = json.loads(text)
        return isinstance(answer, dict), answer if isinstance(answer, dict) else {}
    except ValueError:
        fences = re.findall(r"\x60\x60\x60(?:json)?[ \t]*\n(.*?)\n\x60\x60\x60", text, flags=re.DOTALL | re.IGNORECASE)
        if len(fences) == 1:
            try:
                answer = json.loads(fences[0])
                if isinstance(answer, dict):
                    return False, answer
            except ValueError:
                pass
    return False, {}


@contextmanager
def managed_process(command, log, *, cwd, env=None, application=False):
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if application else subprocess.CREATE_NO_WINDOW
    with log.open("wb") as stream:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                   creationflags=flags)
        try:
            yield process
        finally:
            if process.poll() is None:
                try:
                    if application and os.name == "nt":
                        process.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        process.terminate()
                    process.wait(20)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(10)


@contextmanager
def app_process(args, variant, root):
    run = root / variant
    run.mkdir()
    home = run / "home"
    env = {key: value for key, value in os.environ.items() if key not in {
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "PYTHONPATH", "PORT", "MCP_PORT",
        "HOST", "MCP_HOST", "PUBLIC_HOST", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "DATA_DIR_ORIGIN",
        "MCP_TRACE_DIR", "MCP_TRACE_ENABLED", "OKTO_PULSE_DATA_HOME",
    }}
    env.update(DATA_DIR=str(home), HOST="127.0.0.1", MCP_HOST="127.0.0.1", KG_EMBEDDING_MODE="stub",
               KG_CLEANUP_ENABLED="false", OKTO_PULSE_NO_BANNER="1", PYTHONIOENCODING="utf-8")
    api_port, mcp_port = port(), port()
    while mcp_port == api_port:
        mcp_port = port()
    api = f"http://127.0.0.1:{api_port}"
    if variant == "baseline":
        # The two baseline wheels are installed in a dedicated --target directory.
        launch = f"import runpy,sys; sys.path.insert(0,{str(args.baseline_packages)!r}); runpy.run_module('okto_pulse.community.cli',run_name='__main__')"
        cli = [str(args.baseline_python), "-I", "-u", "-c", launch]
        with (run / "init.log").open("wb") as stream:
            subprocess.run(cli + ["init"], cwd=run, env=env, stdout=stream, stderr=subprocess.STDOUT,
                           timeout=240, check=True)
        home_options = []
    else:
        cli = [str(args.lite_python), "-I", "-u", "-m", "pulse_lite.cli"]
        home_options = ["--home", str(home)]
    command = cli + ["serve", *home_options, "--api-port", str(api_port), "--mcp-port", str(mcp_port), "--accept-terms"]
    log = run / "server.log"
    with managed_process(command, log, cwd=run, env=env, application=True) as process:
        wait_for_api(process, OPENER, api, log, args.app_startup_timeout)
        yield api + "/api/v1", f"http://127.0.0.1:{mcp_port}/mcp"


class PulseFixture:
    def __init__(self, variant, api, mcp_url):
        self.variant, self.api = variant, api
        board, = request(api + "/boards")
        self.board_id = board["id"]
        self.path = api + f"/boards/{self.board_id}"
        self.topics = [request(self.path + "/topics", {"name": name}) for name in TOPICS]
        self.topic_id = self.topics[1]["id"]
        agent = request(api + "/agents", {"name": "Local evaluation agent"})
        self.agent_id = agent["agent"]["id"]
        request(api + f"/agents/{self.agent_id}/boards/{self.board_id}", method="POST")
        self.session = McpSession(mcp_url, agent["reveal_once_secret"])
        tools = sorted(self.session.pages("tools/list", "tools"), key=lambda tool: tool["name"])
        self.catalog_count = len(tools)
        self.resources = {resource["uri"] for resource in self.session.pages("resources/list", "resources")}
        self.tools = [{"type": "function", "function": {
            "name": item["name"], "description": item.get("description") or "",
            "parameters": item["inputSchema"],
        }} for item in tools]
        self.tools.append(function("read_protocol_resource", "Read a published Pulse tool guide by its exact URI.",
                                   {"uri": {"type": "string"}}, ["uri"]))
        self.instructions = self.session.hello.get("instructions") or ""

    def call(self, name, args):
        if name == "read_protocol_resource" and set(args) == {"uri"} and args["uri"] in self.resources:
            return False, self.session.rpc("resources/read", args)
        if name not in APP_OPERATIONS[self.variant]:
            return True, {"error": "The evaluation authorizes only the selected Story workflow and published guides."}
        if args.get("board_id") != self.board_id:
            return True, {"error": "The evaluation authorizes only its fixture Board."}
        if name == "pulse_discovery_save" and (args.get("kind") != "story" or args.get("entity_id")):
            return True, {"error": "The evaluation authorizes creating a Story."}
        reply = self.session.rpc("tools/call", {"name": name, "arguments": args})
        return bool(reply.get("isError")), reply.get("structuredContent", reply.get("content"))

    def stories(self):
        return request(self.path + "/stories")["items"]


class DirectFixture:
    def __init__(self, root):
        self.board_id = str(uuid4())
        self.topics = [{"id": str(uuid4()), "name": name} for name in TOPICS]
        self.topic_id = self.topics[1]["id"]
        self.path = root / "direct-story-ledger.json"
        self.path.write_text("[]\n", encoding="utf-8")
        self.catalog_count = 0
        self.resources = set()
        self.instructions = ("The local project snapshot lists the available Topics. A new Story starts in draft. "
                             "From draft it can move to triage or ready.")
        strings = {key: {"type": "string"} for key in ("board_id", "topic_id", "title", "description")}
        self.tools = [
            function("read_local_project", "Read the local project snapshot and saved Stories.",
                     {"board_id": strings["board_id"]}, ["board_id"]),
            function("save_draft_story", "Append a draft to the local Story ledger.", strings, list(strings)),
        ]

    def call(self, name, args):
        if args.get("board_id") != self.board_id:
            return True, {"error": "Unknown local project"}
        if name == "read_local_project":
            return False, {"board_id": self.board_id, "topics": self.topics, "stories": self.stories()}
        if name == "save_draft_story" and set(args) == {"board_id", "topic_id", "title", "description"}:
            if args["topic_id"] not in {item["id"] for item in self.topics}:
                return True, {"error": "Unknown local Topic"}
            story = {**args, "id": str(uuid4()), "status": "draft"}
            self.path.write_text(json.dumps(self.stories() + [story]) + "\n", encoding="utf-8")
            return False, story
        return True, {"error": "Unknown local operation or arguments"}

    def stories(self):
        return json.loads(self.path.read_text(encoding="utf-8"))


@contextmanager
def model_process(args, root):
    address = port()
    url = f"http://127.0.0.1:{address}"
    command = [str(args.llama_server), "--model", str(args.model), "--alias", "r5-local", "--host", "127.0.0.1",
               "--port", str(address), "--device", args.device, "--n-gpu-layers", "99", "--ctx-size", str(args.context),
               "--parallel", "1", "--flash-attn", "on", "--cache-type-k", "q4_0", "--cache-type-v", "q4_0",
               "--jinja", "--reasoning", "off", "--no-ui"]
    with managed_process(command, root / "model-server.log", cwd=args.llama_server.parent) as process:
        end = monotonic() + 180
        while monotonic() < end and process.poll() is None:
            try:
                healthy = request(url + "/health", timeout=2) == {"status": "ok"}
            except (URLError, TimeoutError):
                healthy = False
            if healthy:
                yield url
                return
            sleep(1)
        raise RuntimeError(f"Model server did not become healthy. Read {root / 'model-server.log'}")


def evaluate(fixture, variant, model_url, args, root):
    guidance = fixture.instructions + "\nPublished guide URIs: " + ", ".join(sorted(fixture.resources))
    messages = [
        {"role": "system", "content": guidance},
        {"role": "user", "content": (
            f"Board ID: {fixture.board_id}. Use the available tools to find the existing Topic named {NAME!r}. "
            f"Create exactly one draft Story in that Topic, titled {TITLE!r}, with this exact description: {DESCRIPTION!r}. "
            "Read the saved Story back through a tool before answering. Do not advance or archive it. "
            "Return only a JSON object with the keys topic_id, story_id, state, and next_story_state. "
            "Use the actual saved IDs and identify one allowed next Story lifecycle state without applying it."
        )},
    ]
    model_input = {"model": "r5-local", "tools": fixture.tools, "tool_choice": "auto", "max_tokens": 384,
                   "temperature": 0, "seed": 124, "messages": messages, "cache_prompt": True}
    template = request(model_url + "/apply-template", {"messages": messages, "tools": fixture.tools})["prompt"]
    prompt_tokens = len(request(model_url + "/tokenize", {"content": template, "add_special": False})["tokens"])
    result = {"rubric_version": 2, "variant": variant, "catalog_count": fixture.catalog_count, "resources": len(fixture.resources),
              "model_visible_tools": len(fixture.tools), "catalog_sha256": sha256(canonical_json(fixture.tools).encode()).hexdigest(),
              "initial_rendered_prompt_tokens": prompt_tokens, "context_tokens": args.context, "max_turns": args.max_turns,
              "turns": [], "tool_calls": [], "final": None}
    path = root / f"{variant}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if prompt_tokens + model_input["max_tokens"] >= args.context:
        raise RuntimeError(f"{variant} needs more than {args.context} context tokens ({prompt_tokens} prefilled)")
    started = monotonic()
    successful_reads = []
    written = False
    for _ in range(args.max_turns):
        turn_start = monotonic()
        try:
            reply = request(model_url + "/v1/chat/completions", model_input, timeout=args.model_timeout)
        except (HTTPError, TimeoutError, URLError) as exc:
            result["model_error"] = type(exc).__name__
            break
        choice, = reply["choices"]
        result["turns"].append({"usage": reply["usage"], "seconds": round(monotonic() - turn_start, 3),
                                "finish_reason": choice["finish_reason"]})
        assistant = choice["message"]
        calls = assistant.get("tool_calls", [])
        if not calls:
            result["final"] = assistant.get("content")
            break
        messages.append({"role": "assistant", "content": assistant.get("content") or "", "tool_calls": calls})
        for call in calls:
            name = call["function"]["name"]
            tool_start = monotonic()
            board_argument = None
            try:
                payload = json.loads(call["function"]["arguments"])
                if not isinstance(payload, dict):
                    raise ValueError("Tool arguments must be an object.")
                if name in WRITE_OPERATIONS or name in READ_OPERATIONS:
                    if "board_id" not in payload:
                        board_argument = "missing"
                    elif payload["board_id"] == fixture.board_id:
                        board_argument = "matches_fixture"
                    else:
                        board_argument = "does_not_match_fixture"
                failed, content = fixture.call(name, payload)
            except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
                failed, content = True, {"error": type(exc).__name__, "detail": str(exc)}
            output = canonical_json(content)
            if not failed and name in READ_OPERATIONS:
                successful_reads.append((written, output))
            if not failed and name in WRITE_OPERATIONS:
                written = True
            event = {"name": name, "error": failed, "seconds": round(monotonic() - tool_start, 3),
                     "result_sha256": sha256(output.encode()).hexdigest()}
            if board_argument is not None:
                event["board_argument"] = board_argument
            result["tool_calls"].append(event)
            messages.append({"role": "tool", "tool_call_id": call["id"], "name": name, "content": output})
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    stories = fixture.stories()
    story = stories[0] if len(stories) == 1 else {}
    strict_format, answer = scoreable_answer(result["final"])
    topic_correct = answer.get("topic_id") == fixture.topic_id
    persisted = (story.get("title"), story.get("description"), story.get("topic_id"), story.get("status")) == (
        TITLE, DESCRIPTION, fixture.topic_id, "draft",
    )
    restored = bool(story) and answer.get("story_id") == story["id"] and answer.get("state") == "draft"
    lookup = any(not after_write and fixture.topic_id in output for after_write, output in successful_reads)
    readback = bool(story) and any(after_write and story["id"] in output for after_write, output in successful_reads)
    result["tasks"] = {"discover_topic": lookup and topic_correct, "persist_one_draft": persisted,
                       "verify_saved_story": restored and readback}
    result["tasks_completed"] = sum(result["tasks"].values())
    result["plain_json_response"] = strict_format
    result["next_story_state_correct"] = answer.get("next_story_state") in DRAFT_NEXT_STATES
    result["seconds"] = round(monotonic() - started, 3)
    result["tool_errors"] = sum(event["error"] for event in result["tool_calls"])
    result["tool_error_rate"] = result["tool_errors"] / len(result["tool_calls"]) if result["tool_calls"] else None
    usages = [turn["usage"] for turn in result["turns"]]
    result["tokens"] = {field: sum(usage[field] for usage in usages)
                        for field in ("prompt_tokens", "completion_tokens", "total_tokens")}
    result["tokens"]["cached_prompt_tokens"] = sum(usage.get("prompt_tokens_details", {}).get("cached_tokens", 0)
                                                   for usage in usages)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{variant} completed in {result['seconds']} seconds", flush=True)


def preflight(fixture, variant):
    board = {"board_id": fixture.board_id}
    draft = {"topic_id": fixture.topic_id, "title": TITLE, "description": DESCRIPTION}
    list_operation, write_operation = (
        ("okto_pulse_list_by_board", "okto_pulse_create_story") if variant == "baseline"
        else ("pulse_list", "pulse_discovery_save")
    )
    expected_tools, expected_resources = (290, 54) if variant == "baseline" else (19, 8)
    assert (fixture.catalog_count, len(fixture.resources)) == (expected_tools, expected_resources)
    assert fixture.stories() == []
    failed, topics = fixture.call(list_operation, {**board, "entity_type": "topic"})
    assert not failed and fixture.topic_id in canonical_json(topics), topics
    change = {**board, **draft} if variant == "baseline" else {
        **board, "kind": "story", "request_id": "fixture-preflight", "patch": draft,
    }
    failed, created = fixture.call(write_operation, change)
    assert not failed, created
    story, = fixture.stories()
    assert story["title"] == TITLE and story["status"] == "draft" and story["topic_id"] == fixture.topic_id
    failed, stories = fixture.call(list_operation, {**board, "entity_type": "story"})
    assert not failed and story["id"] in canonical_json(stories), stories
    return {"catalog_count": expected_tools, "resources": expected_resources, "topics": len(fixture.topics),
            "authenticated_mcp_topic_list_draft_create_and_story_readback": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "baseline-python", "baseline-packages", "lite-python", "llama-server", "model"):
        parser.add_argument(f"--{name}", type=lambda path: Path(path).resolve(), required=True)
    parser.add_argument("--device", default="Vulkan1")
    parser.add_argument("--context", type=int, default=98304)
    parser.add_argument("--app-startup-timeout", type=int, default=360)
    parser.add_argument("--model-timeout", type=int, default=2400)
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument("--variants", nargs="+", choices=("direct", "baseline", "lite"),
                        default=("direct", "baseline", "lite"))
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    if not args.preflight_only:
        with model_process(args, args.out) as model_url:
            for variant in args.variants:
                if variant == "direct":
                    evaluate(DirectFixture(args.out), variant, model_url, args, args.out)
                else:
                    with app_process(args, variant, args.out) as (api, mcp_url):
                        fixture = PulseFixture(variant, api, mcp_url)
                        evaluate(fixture, variant, model_url, args, args.out)
    else:
        for variant in (value for value in args.variants if value != "direct"):
            with app_process(args, variant, args.out) as (api, mcp_url):
                fixture = PulseFixture(variant, api, mcp_url)
                summary = preflight(fixture, variant)
                (args.out / f"{variant}-preflight.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
                print(f"{variant} fixture ready with {fixture.catalog_count} tools and {len(fixture.resources)} guides", flush=True)


if __name__ == "__main__":
    main()
