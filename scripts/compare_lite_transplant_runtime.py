"""Compare the pinned baseline and exact transplant over loopback."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from lite_baseline_inventory import write_json


def origin(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("The transplant probe uses disposable loopback servers")
    if parsed.path not in ("", "/") or parsed.port is None:
        raise ValueError("Pass the server origin and port")
    return value.rstrip("/")


def fetch(opener, url: str) -> bytes:
    with opener.open(url, timeout=25) as response:
        return response.read()


def mcp(
    opener, url: str, *, api_key: str | None = None, probe_board_id: str | None = None,
    probe_project_create: bool = False,
) -> dict:
    session_id = None
    protocol = None
    sequence = 0

    def call(method: str, params: dict | None = None, *, notification: bool = False) -> dict:
        nonlocal session_id, protocol, sequence
        sequence += 1
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            payload["id"] = sequence
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if session_id is not None:
            headers["Mcp-Session-Id"] = session_id
        if protocol is not None:
            headers["MCP-Protocol-Version"] = protocol
        if api_key is not None:
            headers["Authorization"] = f"Bearer {api_key}"
        request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
        with opener.open(request, timeout=25) as response:
            session_id = response.headers.get("Mcp-Session-Id") or session_id
            if notification:
                return {}
            content_type = response.headers.get_content_type()
            if content_type == "text/event-stream":
                # Stateful streams can stay open after sending the answer.
                for line in response:
                    if line.startswith(b"data:"):
                        message = json.loads(line.removeprefix(b"data:").strip())
                        if message.get("id") == sequence:
                            break
                else:
                    raise ValueError(f"No MCP response for {method}")
            else:
                message = json.loads(response.read())
        if "error" in message:
            raise ValueError(f"MCP {method} returned {message['error']}")
        return message["result"]

    handshake = call("initialize", {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "r5-transplant-check", "version": "1"},
    })
    protocol = handshake["protocolVersion"]
    call("notifications/initialized", notification=True)

    def pages(method: str, field: str) -> list:
        items = []
        params = None
        seen = set()
        while True:
            result = call(method, params)
            items.extend(result[field])
            cursor = result.get("nextCursor")
            if not cursor:
                return items
            if cursor in seen:
                raise ValueError(f"MCP {method} pagination repeated {cursor}")
            seen.add(cursor)
            params = {"cursor": cursor}

    registry = {
        "server": handshake["serverInfo"],
        "tools": sorted(pages("tools/list", "tools"), key=lambda item: item["name"]),
        "resources": sorted(pages("resources/list", "resources"), key=lambda item: item["uri"]),
    }
    if probe_board_id is not None:
        response = call("tools/call", {
            "name": "pulse_read", "arguments": {
                "board_id": probe_board_id, "target_type": "board", "profile": "project",
            },
        })
        assert not response["isError"], response
        assert response["structuredContent"]["result"]["board"]["id"] == probe_board_id
        assert len(response["structuredContent"]["revision"]) == 64
        registry["authenticated_project_read"] = True
    if probe_project_create:
        project = call("tools/call", {
            "name": "pulse_project_save", "arguments": {
                "request_id": "installed-project-graph", "patch": {"name": "MCP project smoke"},
            },
        })
        assert not project["isError"], project
        registry["created_project_id"] = project["structuredContent"]["board"]["id"]
    return registry


def compare(baseline: str, baseline_mcp: str, candidate: str, candidate_mcp: str) -> dict:
    opener = build_opener(ProxyHandler({}))
    result = {}
    for route in ("/health", "/", "/openapi.json"):
        before = fetch(opener, baseline + route)
        after = fetch(opener, candidate + route)
        if route == "/openapi.json":
            before = json.dumps(json.loads(before), sort_keys=True).encode()
            after = json.dumps(json.loads(after), sort_keys=True).encode()
        if before != after:
            raise ValueError(f"HTTP payload differs at {route}")
        result[route] = {"bytes": len(before), "sha256": hashlib.sha256(before).hexdigest()}

    before = mcp(opener, baseline_mcp + "/mcp")
    after = mcp(opener, candidate_mcp + "/mcp")
    if before != after:
        raise ValueError("MCP initialization, tool schemas or resource catalog differ")
    result["mcp"] = {
        "server": before["server"], "tools": len(before["tools"]), "resources": len(before["resources"]),
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "baseline-mcp", "candidate", "candidate-mcp"):
        parser.add_argument(f"--{name}", required=True, type=origin)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.baseline, args.baseline_mcp, args.candidate, args.candidate_mcp)
    write_json(args.output, result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
