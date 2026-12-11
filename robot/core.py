"""The robot's capability layer: what it can do (capabilities.yaml), the gate in front of every action, and the
driver that carries it out. Nothing here knows whether the robot is virtual or physical; the driver does.

The gate checks, in JP01's order: the capability exists, the current mode allows it, the emergency stop (for
safety: motion), then every parameter against its declared limits. A refusal names its reason, and every decision
is appended to the log (the robot's black box).

Mode and emergency stop live in a state file that only the operator changes (python -m robot mode|estop|release),
never the agent. ponytail: a file, because the virtual robot has no supervisor process; a physical robot reads its
supervisor's latch here instead (see dev/docs/ROBOT_INTEGRATION.md).
"""

from __future__ import annotations

import importlib
import json
import os
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
STATE_DIR = Path(os.environ.get("MOCHI_ROBOT_DIR", HERE.parent / ".mochi" / "robot"))
TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool}


class Refused(Exception):
    pass


def spec(path: Path = HERE / "capabilities.yaml") -> dict:
    return yaml.safe_load(path.read_text())


def state(robot: dict) -> dict:
    try:
        return json.loads((STATE_DIR / "state.json").read_text())
    except (OSError, ValueError):
        return {"mode": robot["default_mode"], "estop": {"engaged": False, "reason": "", "source": ""}}


def save(value: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_DIR / "state.json.tmp"
    tmp.write_text(json.dumps(value, indent=1))
    tmp.replace(STATE_DIR / "state.json")


def log(entry: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE_DIR / "log.jsonl").open("a") as f:
        f.write(json.dumps({"t": round(time.time(), 3), **entry}) + "\n")


def input_schema(capability: dict) -> dict:
    """A capability's parameters as the JSON Schema an MCP tool declares."""
    props, required = {}, []
    for name, p in (capability.get("params") or {}).items():
        prop = {"type": p["type"]}
        for key, schema_key in (("choices", "enum"), ("min", "minimum"), ("max", "maximum"), ("max_length", "maxLength"), ("default", "default")):
            if key in p:
                prop[schema_key] = p[key]
        props[name] = prop
        if "default" not in p:
            required.append(name)
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def check(robot: dict, name: str, args: dict, now: dict) -> dict:
    """The arguments, cleaned, or Refused with the reason."""
    cap = robot["capabilities"].get(name)
    if cap is None:
        raise Refused(f"No capability {name!r}; this robot has: {', '.join(robot['capabilities'])}")
    if now["mode"] not in cap["modes"]:
        raise Refused(f"{name} is not allowed in {now['mode']} mode (allowed in: {', '.join(cap['modes'])})")
    if cap["safety"] == "motion" and now["estop"]["engaged"]:
        raise Refused(f"The emergency stop is engaged ({now['estop']['reason'] or 'no reason given'}); "
                      "an operator must release it")
    params = cap.get("params") or {}
    if set(args) - set(params):
        raise Refused(f"Unknown arguments for {name}: {', '.join(sorted(set(args) - set(params)))}")
    clean = {}
    for key, p in params.items():
        value = args.get(key, p.get("default"))
        if value is None:
            raise Refused(f"{name} needs {key}")
        if not isinstance(value, TYPES[p["type"]]) or (p["type"] != "boolean" and isinstance(value, bool)):
            raise Refused(f"{key} must be a {p['type']}")
        if "choices" in p and value not in p["choices"]:
            raise Refused(f"{key} must be one of: {', '.join(map(str, p['choices']))}")
        if ("min" in p and value < p["min"]) or ("max" in p and value > p["max"]):
            raise Refused(f"{key} must be from {p.get('min')} to {p.get('max')}")
        if "max_length" in p and len(value) > p["max_length"]:
            raise Refused(f"{key} is longer than {p['max_length']} characters")
        clean[key] = value.strip() if isinstance(value, str) else value
    return clean


def call(robot: dict, name: str, args: dict | None = None, driver=None) -> dict:
    """Gate one request and hand it to the driver. Always returns a dict with ok."""
    now = state(robot)
    try:
        clean = check(robot, name, dict(args or {}), now)
    except Refused as why:
        log({"capability": name, "args": args, "mode": now["mode"], "ok": False, "refused": str(why)})
        return {"ok": False, "refused": str(why), "mode": now["mode"], "estop": now["estop"]["engaged"]}
    driver = driver or importlib.import_module(f"robot.{robot['driver']}")
    target, op = robot["capabilities"][name]["dispatch"]["target"], robot["capabilities"][name]["dispatch"]["op"]
    try:
        if target == "robot":
            out = {"mode": now["mode"], "estop": now["estop"], **driver.status()} if op == "status" else driver.stop()
        else:
            out = driver.run(target, op, clean)
    except Exception as exc:   # a driver fault is reported, not raised into the agent
        out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    out.setdefault("ok", True)
    log({"capability": name, "args": clean, "mode": now["mode"], "ok": out["ok"], **({"error": out["error"]} if "error" in out else {})})
    return out
