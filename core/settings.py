"""Mochi's settings: avatar.toml's [config.*] tables, with what was changed in the app laid over them.

    settings = load()                         # {'player': {'avatar': ...}, 'stream': {...}, 'players': {...}, 'panel': {...}}
    save({'stream': {'width': 256}})          # checked, then kept in .mochi/settings.json; used from the next start

The file holds only what the app's Settings page may change. Anything else in a request is refused by name.
"""
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / ".mochi/settings.json"
ORDERS = ("RGB", "GRB", "BGR", "RBG", "GBR", "BRG")
whole = lambda low, high: lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high   # noqa: E731
number = lambda low, high: lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high   # noqa: E731

# What may be changed, and what a value must be.
ALLOWED = {
    "player": {"avatar": lambda v: isinstance(v, str) and len(v) <= 80},
    "stream": {"width": whole(32, 1024), "height": whole(32, 1024), "fps": whole(1, 60), "gpu": lambda v: v in ("webgpu", "webgl")},
    "players": {"most": whole(1, 8)},
    "panel": {"width": whole(1, 1024), "height": whole(1, 1024), "fps": whole(1, 60), "brightness": number(0, 1),
              "gamma": number(0.5, 4), "order": lambda v: v in ORDERS, "rotate": lambda v: v in (0, 90, 180, 270),
              "flip": lambda v: isinstance(v, bool)},
}


def check(changes):
    if not isinstance(changes, dict):
        raise ValueError("Settings are sent as tables of values")
    for table, values in changes.items():
        if table not in ALLOWED or not isinstance(values, dict):
            raise ValueError(f"There is no settings table {table!r}")
        for key, value in values.items():
            if key not in ALLOWED[table]:
                raise ValueError(f"{table} has no setting {key!r}")
            if not ALLOWED[table][key](value):
                raise ValueError(f"{table}.{key} cannot be {value!r}")
    return changes


def saved(file=FILE):
    try:
        return check(json.loads(file.read_text()))
    except (OSError, ValueError):
        return {}                              # no file yet, or one that no longer passes: the manifest's values stand


def load(manifest=ROOT / "avatar.toml", file=FILE):
    config = tomllib.loads(Path(manifest).read_text()).get("config", {})
    merged = {table: dict(config.get(table, {})) for table in ALLOWED}
    for table, values in saved(file).items():
        merged[table].update(values)
    return merged


def save(changes, file=FILE):
    kept = saved(file)
    for table, values in check(changes).items():
        kept.setdefault(table, {}).update(values)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(kept, indent=2) + "\n")
    return kept
