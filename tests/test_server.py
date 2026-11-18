from starlette.testclient import TestClient

from core.application.workspace import Workspace
from pulse_lite.resources import catalogue
from pulse_lite.server import create_app
from pulse_lite.startup import installation


def test_browser_and_mcp_use_same_local_workspace(tmp_path):
    path, token = installation(tmp_path, create=True)
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("Okto Pulse", encoding="utf-8")
    resources = catalogue()
    app = create_app(Workspace(path, resources), token, web=web)
    with TestClient(app, base_url="http://127.0.0.1:8110") as client:
        route = "/api/v1/tools/pulse_project_save"
        request = {"name": "Workspace", "purpose": "Verify one server"}
        assert client.post(route, json=request).status_code == 401
        assert client.get("/", headers={"Host": "external.test"}).status_code == 400
        assert client.get("/").status_code == 200
        assert client.post(route, json=request, headers={"Origin": "http://external.test"}).status_code == 403
        created = client.post(route, json=request).json()["data"]["entity"]

        headers = {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"}
        request_id = 0

        def rpc(method, params=None):
            nonlocal request_id
            request_id += 1
            body = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
            response = client.post("/mcp", headers=headers, json=body)
            assert response.status_code == 200, response.text
            return response.json()["result"]

        assert client.post("/mcp", json={"method": "tools/list"}).status_code == 401
        initialized = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                        "clientInfo": {"name": "test", "version": "1"}})
        assert initialized["serverInfo"]["name"] == "okto-pulse-lite"
        tools = rpc("tools/list")["tools"]
        assert len(tools) == 19
        assert all("outputSchema" not in tool for tool in tools)
        entries = rpc("resources/list")["resources"]
        assert len(entries) == 8
        for entry in entries:
            uri = entry["uri"]
            resource = rpc("resources/read", {"uri": uri})["contents"][0]
            content = rpc("tools/call", {"name": "pulse_read", "arguments": {"ref": uri}})["structuredContent"]["data"]
            assert resource["text"] == content["content"]
            assert resource["_meta"]["content_hash"] == content["content_hash"]
        result = rpc("tools/call", {"name": "pulse_list",
                                   "arguments": {"scope_ref": "pulse-lite://workspace", "kind": "projects"}})
        assert result["structuredContent"]["data"]["items"] == [created]
