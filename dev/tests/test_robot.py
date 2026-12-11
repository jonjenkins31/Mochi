"""Mochi as a robot: the gate in front of every capability, dispatch to a driver, the MCP server, connecting it."""

import json
import os
import sys
from pathlib import Path

import anyio
import pytest

from robot import core

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def robot(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "STATE_DIR", tmp_path)
    return core.spec()


class Driver:
    def __init__(self): self.calls = []
    def run(self, target, op, args): self.calls.append((target, op, args)); return {"ok": True}
    def stop(self): self.calls.append("stop"); return {"ok": True}
    def status(self): return {"face": {"emotions": ["joy"]}}


def engage(robot, mode="bench"):
    core.save({"mode": mode, "estop": {"engaged": True, "reason": "test", "source": "operator"}})


def test_the_gate_checks_mode_then_emergency_stop_then_limits(robot):
    driver = Driver()
    assert core.call(robot, "look_at", {"direction": "up left"}, driver)["ok"]
    assert driver.calls == [("face", "gaze", {"direction": "up left"})]
    assert core.call(robot, "look_at", {}, driver)["ok"] and driver.calls[-1][2] == {"direction": "center"}   # default
    assert "one of" in core.call(robot, "look_at", {"direction": "behind"}, driver)["refused"]
    assert "Unknown arguments" in core.call(robot, "emote", {"emotion": "joy", "loud": 1}, driver)["refused"]
    assert "needs emotion" in core.call(robot, "emote", {}, driver)["refused"]
    assert "No capability" in core.call(robot, "fly", {}, driver)["refused"]
    engage(robot)
    assert "emergency stop" in core.call(robot, "gesture", {"name": "nod"}, driver)["refused"]   # motion: refused
    assert core.call(robot, "emote", {"emotion": "joy"}, driver)["ok"]                         # none: allowed
    engage(robot, "maintenance")
    assert "not allowed in maintenance" in core.call(robot, "emote", {"emotion": "joy"}, driver)["refused"]
    assert core.call(robot, "stop", {}, driver)["ok"] and driver.calls[-1] == "stop"            # always
    status = core.call(robot, "status", {}, driver)
    assert status["mode"] == "maintenance" and status["estop"]["engaged"] and status["face"]
    log = [json.loads(line) for line in (core.STATE_DIR / "log.jsonl").read_text().splitlines()]
    assert len(log) == 11 and sum(not e["ok"] for e in log) == 6


def test_every_capability_is_an_mcp_tool_and_calls_go_through_the_gate(robot, tmp_path):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    engage(robot)

    async def session():
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "robot" / "server.py")],
                                       env={**os.environ, "MOCHI_ROBOT_DIR": str(tmp_path)})
        async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            listed = await s.list_tools()
            refused = await s.call_tool("look_at", {"direction": "left"})
            return listed, refused

    listed, refused = anyio.run(session)
    assert [t.name for t in listed.tools] == list(robot["capabilities"])
    look = next(t for t in listed.tools if t.name == "look_at")
    assert "up left" in look.inputSchema["properties"]["direction"]["enum"]
    assert refused.isError and "emergency stop" in refused.content[0].text


def test_connect_registers_the_robot_once_and_leaves_grants_to_the_operator(tmp_path):
    from robot.__main__ import connect
    from jaeger_agent.ui import settings
    assert "connected" in connect(tmp_path)
    saved = settings.load(tmp_path / "operator.json")
    (mochi,) = [i for i in saved.integrations if i.name == "mochi"]
    assert mochi.enabled and mochi.transport == "streamable_http" and mochi.preset == "robot" and "look_at" in mochi.allowed_tools
    assert saved.avatar.pack == "jaeger"                     # a new state folder still starts as the app would
    mochi.allowed_tools.remove("look_at")
    settings.save(tmp_path / "operator.json", saved)
    assert "already connected" in connect(tmp_path)
    assert "look_at" not in [i for i in settings.load(tmp_path / "operator.json").integrations if i.name == "mochi"][0].allowed_tools


def test_the_agent_reaches_the_running_server_over_http_with_its_own_tools(tmp_path, monkeypatch):
    import socket
    import subprocess
    import time
    from jaeger_agent.core.integrations import Integration, Integrations
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, str(ROOT / "robot" / "server.py"), "--http", str(port)],
                              env={**os.environ, "MOCHI_ROBOT_DIR": str(tmp_path)})
    try:
        robot = Integrations([Integration(name="mochi", transport="streamable_http", url=f"http://127.0.0.1:{port}/mcp/",
                                          preset="robot", enabled=True, allowed_tools=["status", "look_at"])])
        for _ in range(100):
            if robot.request("mochi").get("ok"):
                break
            time.sleep(0.1)
        tools = {t.name: t for t in robot.robot_tools()}
        assert set(tools) == {"mochi_status", "mochi_look_at"} and tools["mochi_status"].side_effect == "read"
        monkeypatch.setattr(core, "STATE_DIR", tmp_path)
        engage(None)
        t = time.perf_counter()
        refused = tools["mochi_look_at"].fn(direction="left")
        assert not refused["ok"] and "emergency stop" in refused["output"]
        assert time.perf_counter() - t < 2       # the server is already running: no process per call
    finally:
        server.terminate()
        server.wait(10)
