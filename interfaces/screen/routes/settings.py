"""The app's settings (core/settings.py).

    GET  /settings                              the settings in use, and which tables wait for a restart
    POST /settings {table: {key: value}}        checked, saved, and applied where they can be at once (the panel)
"""
from core import avatar_choice, settings

RESTART = ["player", "stream", "players"]


def answer(app, method, path, body):
    if path != "/settings":
        return None
    if method == "POST":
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
    return 200, {"settings": app.settings, "restart": RESTART}
