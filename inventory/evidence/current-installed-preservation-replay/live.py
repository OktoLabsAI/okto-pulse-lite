"""Recheck REST, MCP and bundled assets on the current installed wheel."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import Request
from zipfile import ZipFile

from jsonschema import Draft202012Validator

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import opener, serve, write_json

repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
lab = Path(__file__).resolve().parent
sys.path.insert(0, str(repo / "scripts"))
from release_mcp_smoke import McpClient
from smoke_lite_wheel import verify_registry

candidate = json.loads((repo / "inventory/r5-task-threshold-labels-verification.json").read_bytes())
wheel = Path(candidate["wheel"]["path"])
assert sha256(wheel.read_bytes()).hexdigest() == candidate["wheel"]["sha256"]
installed = Path(sys.prefix) / "Lib" / "site-packages"
prefix = "pulse_lite/frontend_dist/"
with ZipFile(wheel) as archive:
    members = [name for name in archive.namelist()
               if name.startswith(("core/", "pulse_lite/")) and not name.endswith("/")]
    assert all((installed / name).read_bytes() == archive.read(name) for name in members)
    packaged = {name.removeprefix(prefix): archive.read(name) for name in members if name.startswith(prefix)}
    guides = json.loads(archive.read("pulse_lite/resources/lite/manifest.json"))["resources"]
manifest = json.loads(packaged.pop("pulse-frontend-contract.json"))
assert set(packaged) == {item["path"] for item in manifest["files"]}


def api(method, path, expect, body=None):
    req = Request(base + "/api/v1" + path, None if body is None else json.dumps(body).encode(),
                  {"Content-Type": "application/json"}, method=method)
    with opener.open(req, timeout=30) as response:
        assert response.status == expect, (method, path, response.status)
        data = response.read()
        return json.loads(data) if data else None


work = lab / "live-home"
work.mkdir()
with serve("lite", work, work / "home", 1, []) as base:
    seen_assets = {}
    for item in manifest["files"]:
        path = item["path"]
        data = packaged[path]
        assert len(data) == item["size"] and sha256(data).hexdigest() == item["sha256"]
        if path == "index.html":
            data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                b"</head>", b'  <script src="/config.js"></script>\n</head>',
            )
        with opener.open(base + "/" + ("" if path == "index.html" else path), timeout=15) as response:
            assert response.status == 200 and response.read() == data, path
        seen_assets[path] = {"manifest_sha256": item["sha256"], "served_sha256": sha256(data).hexdigest()}
    assert len(seen_assets) == 79
    print("Current wheel served all 79 bundled assets", flush=True)

    framework = {}
    for route in ("/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"):
        for method in ("GET", "HEAD"):
            with opener.open(Request(base + route, method=method), timeout=15) as response:
                assert response.status == 200, (route, method, response.status)
                body = response.read()
                framework[f"{method}:{route}"] = response.status
                if method == "HEAD":
                    assert not body
                elif route == "/openapi.json":
                    (lab / "served-openapi.json").write_bytes(body)
                    openapi = json.loads(body)

    board = api("POST", "/boards", 201, {"name": "Authorized Runtime Audit"})["id"]
    other = api("POST", "/boards", 201, {"name": "Unassigned Runtime Audit"})["id"]
    agent = api("POST", "/agents", 201, {"name": "Release MCP Guide Audit"})
    api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", 201)
    startup = (work / "serve-1.log").read_bytes()
    target = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", startup)
    assert target
    secret = agent["reveal_once_secret"]
    client = McpClient(target[1].decode(), secret)
    client.client.headers.pop("X-API-Key")
    client.client.headers["Authorization"] = "Bearer " + secret
    try:
        protocol = client.rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "current-release-audit", "version": "1"},
        })
        client.client.headers["MCP-Protocol-Version"] = protocol["protocolVersion"]
        client.rpc("notifications/initialized", {}, notification=True)
        tools = client.pages("tools/list", "tools")
        resources = client.pages("resources/list", "resources")
        verify_registry({"tools": tools, "resources": resources})
        write_json(lab / "live-mcp.json", {"tools": tools, "resources": resources})
        validator = Draft202012Validator(next(tool["outputSchema"] for tool in tools if tool["name"] == "pulse_read"))
        advertised = {resource["uri"]: resource for resource in resources}
        findings = {}
        for guide in guides:
            uri = guide["uri"]
            metadata = advertised[uri]["_meta"]["pulseLite"]
            assert (metadata["sha256"], metadata["version"]) == (guide["sha256"], guide["version"])
            contents, = client.rpc("resources/read", {"uri": uri})["contents"]
            fallback = client.rpc("tools/call", {"name": "pulse_read", "arguments": {
                "board_id": board, "target_type": "resource", "target_id": uri,
            }})
            assert not fallback.get("isError"), uri
            validator.validate(fallback["structuredContent"])
            result = fallback["structuredContent"]["result"]
            assert result["content"] == contents["text"], uri
            encoded = result["content"].encode("utf-8")
            assert sha256(encoded).hexdigest() == guide["sha256"] and len(encoded) == guide["content_bytes"]
            findings[uri] = {"version": guide["version"], "bytes": len(encoded),
                             "sha256": guide["sha256"], "identical_tool_fallback": True}
        denied = client.rpc("tools/call", {"name": "pulse_read", "arguments": {
            "board_id": other, "target_type": "resource", "target_id": guides[0]["uri"],
        }})
        assert denied.get("isError") and denied["structuredContent"]["error"]["code"] == "NOT_FOUND"
    finally:
        client.client.close()

record = {
    "wheel_sha256": candidate["wheel"]["sha256"],
    "wheel_source_commit": candidate["source_commit"],
    "openapi_canonical_sha256": sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest(),
    "framework_http": framework, "public_tools": sorted(tool["name"] for tool in tools),
    "published_and_fallback_resources": findings, "unassigned_board_fallback_refused": True,
    "served_frontend_assets": seen_assets, "verified_package_members": len(members),
    "original_stores_used": False,
}
write_json(lab / "live.json", record)
print(f"Verified {len(framework)} docs responses and {len(findings)} paired guide reads", flush=True)


