"""The screen server's routes for the avatar the app wears and for its settings, kept out of serve.py.

    GET  /avatar                     who is on stage: {name, look, offers, status, state, stream}
    POST /avatar/control {op, value} a command to the avatar (the same avatar-control/v1 the agent uses)
    GET  /settings                   the settings in use, and which of them wait for a restart
    POST /settings {table: {key: value}}

See routes/__init__.py for the contract.
"""
from core import avatar_choice, settings

STATE = ("emotion", "reaction", "act", "speaking", "jaw", "gaze")


def answer(app, method, path, body):
    if path == "/avatar" and method == "GET":
        avatar = app.avatar
        if avatar is None:
            return 200, {"name": app.config["name"], "look": "", "offers": {"emotions": [], "reactions": [], "actions": []}, "status": "", "state": {}, "stream": None}
        snapshot = avatar.controller.snapshot()
        channel = getattr(avatar, "channel", None)
        return 200, {"name": avatar.name, "look": app.config.get("look", ""), "offers": avatar.manifest["capabilities"] and avatar.offers,
                     "status": getattr(avatar, "status", ""), "state": {k: snapshot[k] for k in STATE},
                     "stream": {"width": channel.width, "height": channel.height, "fps": channel.fps} if channel else None}
    if path == "/avatar/control" and method == "POST":
        if app.avatar is None:
            return 404, {"error": "No avatar is on stage"}
        return 200, app.avatar.control(body.get("op"), body.get("value"), 8000)
    if path == "/settings" and method == "GET":
        return 200, {"settings": app.settings, "restart": ["player", "stream", "players"]}
    if path == "/settings" and method == "POST":
        changes = {table: values for table, values in body.items() if table != "?"}
        try:
            wanted = (changes.get("player") or {}).get("avatar") if isinstance(changes.get("player"), dict) else None
            if wanted:
                avatar_choice.resolve(wanted)              # an avatar that is not in avatars/ is refused here, not at the next start
            settings.save(changes)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        for table, values in changes.items():
            app.settings[table].update(values)             # the panel's calibration is read from here on every frame
        return 200, {"settings": app.settings, "restart": ["player", "stream", "players"]}
    return None
