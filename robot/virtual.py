"""Mochi's driver: the running Mochi app (./run.sh, port 8795) stands in for the hardware.

    face     the avatar it wears (POST /api/avatar/act: gaze, emotion, action)
    display  a virtual player of one of this project's assets, popped out as its own window (POST /players)

A driver is three functions: run(target, op, args), stop() and status(), each returning a dict with "ok".
A physical robot writes its own module with these three (publishing to its bus, its firmware link) and names it
in capabilities.yaml (driver:). Nothing else in robot/ changes.
"""

from __future__ import annotations

import difflib
import json
import os
import urllib.error
import urllib.request

from .core import STATE_DIR

APP = os.environ.get("MOCHI_APP_URL", "http://127.0.0.1:8795")
LOOK = {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1), "center": (0, 0)}   # as jaeger_agent.body.tools


def _app(method: str, path: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(APP + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Jaeger-Request": "1"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            value = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return {"ok": False, "error": json.load(error).get("error", str(error))}
        except ValueError:
            return {"ok": False, "error": str(error)}
    except OSError:
        return {"ok": False, "error": f"The Mochi app is not running at {APP} (start it with ./run.sh)"}
    return value if isinstance(value, dict) else {"ok": True, "value": value}


def _showing() -> str:
    try:
        return (STATE_DIR / "display.json").read_text().strip()
    except OSError:
        return ""


def _clear() -> dict:
    key = _showing()
    if key:
        _app("POST", f"/players/{key}/close", {})
        (STATE_DIR / "display.json").unlink(missing_ok=True)
    return {"ok": True, "cleared": bool(key)}


def _face() -> None:
    """The app opens its avatar when first asked about it; a robot's face is there before anyone looks.
    /api/avatar also lists every pack (about a second), so it is asked only while no avatar is attached."""
    if not _app("GET", "/api/avatar/tools").get("offers"):
        _app("GET", "/api/avatar")


def run(target: str, op: str, args: dict) -> dict:
    if target == "face":
        _face()
        if op == "gaze":
            value = [max(-1, min(1, sum(LOOK[w][i] for w in args["direction"].split()))) for i in (0, 1)]
            return _app("POST", "/api/avatar/act", {"op": "gaze", "value": value})
        return _app("POST", "/api/avatar/act", {"op": op, "value": args["emotion" if op == "emotion" else "name"]})
    if target == "display":
        if op == "clear":
            return _clear()
        listing = _app("GET", "/assets")
        if "value" not in listing:
            return listing
        paths = [row["path"] for row in listing["value"]]
        if args["asset"] not in paths:
            near = difflib.get_close_matches(args["asset"], paths, n=5, cutoff=0.3)
            return {"ok": False, "error": f"No asset {args['asset']!r}" + (f"; did you mean: {', '.join(near)}" if near else "")}
        _clear()
        opened = _app("POST", "/players", {"look": "asset:" + args["asset"], "size": 256, "fps": 30})
        key = opened.get("id") or opened.get("key")
        if not key:
            return {"ok": False, "error": opened.get("error", "The display did not open")}
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        (STATE_DIR / "display.json").write_text(str(key))
        _app("POST", f"/players/{key}/popout", {})
        return {"ok": True, "showing": args["asset"]}
    return {"ok": False, "error": f"No target {target!r}"}


def stop() -> dict:
    face = run("face", "gaze", {"direction": "center"})
    _clear()
    return {"ok": True, "stopped": ["eyes centered" if face.get("ok") else f"eyes: {face.get('error')}", "display cleared"]}


def status() -> dict:
    _face()
    tools = _app("GET", "/api/avatar/tools")
    if tools.get("ok") is False:
        return {"ok": False, "error": tools["error"]}
    offers = tools.get("offers") or {}
    return {"ok": True, "showing": _showing() and "an asset (clear_display stops it)",
            "face": {k: offers.get(k) for k in ("emotions", "actions", "reactions") if offers.get(k)}}
