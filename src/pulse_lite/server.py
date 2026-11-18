"""Local HTTP and MCP adapters for the shared Workspace."""
import json
import secrets
from contextlib import asynccontextmanager
from importlib.resources import files

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from core.contracts import schema

from .resources import catalogue

LOCAL_HOSTS = ["127.0.0.1", "localhost", "[::1]"]


def authenticated(request, token):
    return secrets.compare_digest(request.headers.get("authorization", ""), "Bearer " + token)


class MCPEndpoint:
    def __init__(self, manager, token):
        self.manager = manager
        self.token = token

    async def __call__(self, scope, receive, send):
        if not authenticated(Request(scope), self.token):
            await Response("Authentication required", status_code=401)(scope, receive, send)
            return
        await self.manager.handle_request(scope, receive, send)


def create_app(workspace, token, web=None):
    root = web or files("pulse_lite").joinpath("web")
    server = Server("okto-pulse-lite")
    tools = schema("tools.json")["tools"]
    resources = catalogue()

    @server.list_tools()
    async def list_tools():
        return [types.Tool(name=item["name"], description=item["description"], inputSchema=item["inputSchema"])
                for item in tools]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        result = await run_in_threadpool(workspace.call, name, arguments, "local", "agent")
        text = types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return types.CallToolResult(content=[text], structuredContent=result, isError=result["status"] == "error")

    @server.list_resources()
    async def list_resources():
        return [types.Resource(name=item["topic"], title=item["title"], uri=item["uri"],
                               description=item["load_when"], mimeType=item["mime_type"], size=item["utf8_bytes"])
                for item in resources.values()]

    @server.read_resource()
    async def read_resource(uri):
        from mcp.server.lowlevel.helper_types import ReadResourceContents
        item = resources.get(str(uri))
        if not item:
            raise ValueError("Unknown operational resource.")
        return [ReadResourceContents(content=item["content"], mime_type=item["mime_type"],
                                     meta={"version": item["version"], "content_hash": item["sha256"]})]

    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[value for host in LOCAL_HOSTS for value in (host, host + ":*")],
        allowed_origins=["http://" + host + ":*" for host in LOCAL_HOSTS],
    )
    manager = StreamableHTTPSessionManager(server, json_response=True, stateless=True, security_settings=security)

    @asynccontextmanager
    async def lifespan(_app):
        async with manager.run():
            yield

    async def serve_ui(_request):
        response = FileResponse(root.joinpath("index.html"), headers={"Cache-Control": "no-store"})
        response.set_cookie("pulse_lite", token, httponly=True, samesite="strict")
        return response

    async def api(request):
        origin = request.headers.get("origin")
        if origin and origin != f"http://{request.headers['host']}":
            return Response(status_code=403)
        valid_cookie = secrets.compare_digest(request.cookies.get("pulse_lite", ""), token)
        if not valid_cookie and not authenticated(request, token):
            return Response(status_code=401)
        try:
            arguments = await request.json()
        except (UnicodeDecodeError, ValueError):
            return Response(status_code=400)
        return JSONResponse(await run_in_threadpool(workspace.call, request.path_params["tool"], arguments))

    routes = [Route("/", serve_ui), Route("/api/v1/tools/{tool}", api, methods=["POST"]),
              Route("/mcp", MCPEndpoint(manager, token))]
    assets = root.joinpath("assets")
    if assets.is_dir():
        routes.append(Mount("/assets", StaticFiles(directory=assets)))
    # Starlette's host matcher strips ports by splitting at the first colon.
    # Match the hostname with URL parsing so IPv6 loopback also works.
    return Starlette(routes=routes, lifespan=lifespan,
                     middleware=[Middleware(LocalHostMiddleware)])


class LocalHostMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            try:
                hostname = Request(scope).url.hostname
            except ValueError:
                hostname = None
            if hostname not in {"127.0.0.1", "localhost", "::1"}:
                await Response("Invalid host", status_code=400)(scope, receive, send)
                return
        await self.app(scope, receive, send)
