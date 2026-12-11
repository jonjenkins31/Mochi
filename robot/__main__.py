"""The operator's side of the robot: its mode, its emergency stop, and connecting it to the agent.

    venv/bin/python -m robot status              mode, emergency stop, capabilities
    venv/bin/python -m robot mode bench|teleop|maintenance
    venv/bin/python -m robot estop "reason"      engage the emergency stop (motion capabilities are refused)
    venv/bin/python -m robot release             release it (only here: never by the agent, never on its own)
    venv/bin/python -m robot call look_at '{"direction": "left"}'   one capability, as the agent would call it
    venv/bin/python -m robot connect STATE_DIR   register the capability server with Jaeger Agent (run.sh does this)
    venv/bin/python robot/server.py --http 8797  the capability server itself (run.sh starts it)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import core

PORT = 8797   # Mochi's app is 8795, Jaeger Avatar 8796
URL = f"http://127.0.0.1:{PORT}/mcp/"


def connect(state_dir: Path) -> str:
    """Add the robot as an integration in the agent's settings, once. Its grants are the operator's from then on:
    a capability added to capabilities.yaml later is granted in the app, not here."""
    from jaeger_agent.ui import settings
    from jaeger_agent.core.integrations import Integration

    robot = core.spec()
    path = Path(state_dir) / "operator.json"
    if path.exists():
        current = settings.load(path)
    else:   # a new state folder starts as the app would start it (the project's name and avatar), plus the robot
        from jaeger_agent.ui.project import first_settings
        current = first_settings(Path(__file__).resolve().parent.parent, "Mochi")
        path.parent.mkdir(parents=True, exist_ok=True)
    found = next((i for i in current.integrations if i.name == robot["robot"]), None)
    if found is not None:
        if (found.transport, found.url, found.preset) == ("streamable_http", URL, "robot"):
            return f"{robot['robot']} is already connected (grants are changed in the app's Connections)"
        # Where the robot listens is the robot's to say; what the agent may do stays the operator's (grants kept).
        current.integrations[current.integrations.index(found)] = found.model_copy(
            update={"transport": "streamable_http", "url": URL, "command": "", "args": [], "preset": "robot"})
        settings.save(path, current)
        return f"{robot['robot']} connection moved to {URL} (grants kept)"
    current.integrations.append(Integration(
        name=robot["robot"], transport="streamable_http", url=URL, enabled=True,
        allowed_tools=list(robot["capabilities"]), preset="robot", timeout_s=20))
    settings.save(path, current)
    return f"{robot['robot']} connected at {URL}: {len(robot['capabilities'])} capabilities granted"


def main(argv: list[str]) -> int:
    robot = core.spec()
    now = core.state(robot)
    verb, rest = (argv[0], argv[1:]) if argv else ("status", [])
    if verb == "status":
        print(json.dumps({"robot": robot["robot"], "mode": now["mode"], "estop": now["estop"],
                          "capabilities": {n: c["modes"] for n, c in robot["capabilities"].items()}}, indent=1))
    elif verb == "mode" and rest and rest[0] in robot["modes"]:
        now["mode"] = rest[0]
        if rest[0] == "maintenance":   # as JP01: entering maintenance engages the stop; leaving it does not release it
            now["estop"] = {"engaged": True, "reason": "maintenance", "source": "operator"}
        core.save(now)
        core.log({"operator": "mode", "mode": rest[0]})
        print(f"mode {rest[0]}" + (" (emergency stop engaged)" if now["estop"]["engaged"] else ""))
    elif verb == "estop":
        now["estop"] = {"engaged": True, "reason": " ".join(rest) or "operator", "source": "operator"}
        core.save(now)
        core.log({"operator": "estop", "reason": now["estop"]["reason"]})
        print("emergency stop engaged")
    elif verb == "release":
        now["estop"] = {"engaged": False, "reason": "", "source": "operator"}
        core.save(now)
        core.log({"operator": "release"})
        print("emergency stop released")
    elif verb == "call" and rest:
        print(json.dumps(core.call(robot, rest[0], json.loads(rest[1]) if len(rest) > 1 else {}), indent=1))
    elif verb == "connect" and rest:
        print(connect(Path(rest[0])))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
