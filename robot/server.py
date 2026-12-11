"""The robot's capability server: capabilities.yaml as MCP tools, every call through the gate (core.py).

A robot's capability server is a long-running service on the robot, so it serves HTTP (MCP streamable HTTP) on
this machine only, and Jaeger Agent connects to it by URL (a connection with preset "robot"): each capability the
operator grants becomes the agent's own tool, <robot>_<capability>. ./run.sh starts it beside the app.

    venv/bin/python robot/server.py --http 8797    # http://127.0.0.1:8797/mcp/
    venv/bin/python robot/server.py                # stdio, one session (tests, other MCP hosts)

ponytail: stdio works too, but Jaeger Agent opens a session per call, and starting Python with the MCP SDK for each
call took 2.4 to 4.8 s; over HTTP the server is already running.
"""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anyio  # noqa: E402
import mcp.types as types  # noqa: E402
from mcp.server.lowlevel import Server  # noqa: E402
from mcp.server.stdio import stdio_server  # noqa: E402

from robot import core  # noqa: E402


def tools(robot: dict) -> list[types.Tool]:
    return [types.Tool(name=name, description=cap["summary"], inputSchema=core.input_schema(cap),
                       annotations=types.ToolAnnotations(readOnlyHint=cap["dispatch"]["op"] == "status"))
            for name, cap in robot["capabilities"].items()]


def main() -> None:
    robot = core.spec()
    server = Server(robot["robot"], instructions="A robot's capabilities; call status first to learn valid names.")

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return tools(robot)

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
        out = await anyio.to_thread.run_sync(core.call, robot, name, arguments or {})
        if not out.get("ok"):
            raise ValueError(json.dumps(out))   # the SDK returns it as an error result, its text intact
        return [types.TextContent(type="text", text=json.dumps(out))]

    if "--http" in sys.argv:
        serve_http(server, int(sys.argv[sys.argv.index("--http") + 1]))
        return

    async def serve():
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    anyio.run(serve)


def serve_http(server: Server, port: int) -> None:
    import uvicorn
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from starlette.applications import Starlette
    from starlette.routing import Mount

    manager = StreamableHTTPSessionManager(app=server, stateless=True, json_response=True)

    async def handle(scope, receive, send):
        await manager.handle_request(scope, receive, send)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with manager.run():
            yield

    app = Starlette(routes=[Mount("/mcp", app=handle)], lifespan=lifespan)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")   # this machine only


if __name__ == "__main__":
    main()
