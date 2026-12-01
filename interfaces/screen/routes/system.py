"""What is running, performing a scene, and starting the app again.

    GET  /system                 {ready, parts: {agent, voice, hearing: {module, version, compute, model, ...}}, tools, avatar, why}
    POST /perform {script}       a scene for the avatar to perform (the agent's scene steps: say, wait, emotion, action, look...)
    POST /app/restart            the app closes and opens again with its saved settings (a newly chosen avatar is worn)
"""


def answer(app, method, path, body):
    if path == "/system" and method == "GET":
        report = app.worker.report or {}
        parts = {name: report[name] for name in ("agent", "voice", "hearing") if isinstance(report.get(name), dict)}
        return 200, {"ready": bool(app.worker.ready), "why": app.worker.why, "parts": parts,
                     "tools": (report.get("agent") or {}).get("tools"), "context": report.get("ctx"),
                     "avatar": app.config.get("look", ""), "can_restart": app.restart is not None}
    if path == "/perform" and method == "POST":
        script = body.get("script")
        if not isinstance(script, str) or not script.strip() or len(script) > 20000:
            return 400, {"error": "A scene is its steps as text"}
        if app.device is None or not app.worker.ready:
            return 503, {"error": "The agent is not ready to perform yet"}
        app.device.scene(script)
        return 200, {}
    if path == "/app/restart" and method == "POST":
        if app.restart is None:
            return 404, {"error": "This app was not started in a way it can restart itself"}
        app.restart()
        return 200, {}
    return None
