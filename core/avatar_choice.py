"""Which avatar Mochi wears: a name to the pack look the engine opens, and who the agent is told it is.

    resolve("vita/nori_demo")  ->  (Mochi/avatars/vita, "nori_demo")       resolve("mochi") -> (.../mochi, None: its default look)
    body_request(name, stream) ->  what the agent's Device hands the engine as the body to open
    who(name)                  ->  "You are Vita, an AI character. ..." from the pack's own character sheet

The pack is read by the engine and the persona words are the agent's; this only joins them for Mochi.
"""
from pathlib import Path

from jaeger_animation.avatar.looks import read_pack
from jaeger_animation.avatar.packs import ID, PackError

from modules.jaeger_animation import AVATARS


def resolve(name: str) -> tuple[Path, str | None]:
    pack, _, look = (name or "").partition("/")
    if not ID.fullmatch(pack) or not (AVATARS / pack / "avatar.yaml").is_file():
        raise PackError(f"No avatar pack {pack!r} in {AVATARS}. `venv/bin/python dev/tools/show_look.py --list` names them.")
    data = read_pack(AVATARS / pack)
    if look and look not in data.get("representations", {}):
        raise PackError(f"{pack} has no look {look!r}; it has {sorted(data.get('representations', {}))}")
    return AVATARS / pack, look or None


def body_request(name: str, stream: dict) -> dict:
    """stream: width, height, fps, as the app's config gives them ([config.stream])."""
    folder, look = resolve(name)
    return {"pack": folder, "representation": look, **{k: int(stream[k]) for k in ("width", "height", "fps") if k in stream},
            **({"gpu": stream["gpu"]} if stream.get("gpu") else {})}


def who(name: str) -> str:
    from jaeger_agent.body.persona import who as words   # the agent owns how a character sheet becomes instructions
    folder, _ = resolve(name)
    data = read_pack(folder)
    sheet = data.get("profiles", {}).get(data.get("default_profile"), {}).get("character", {})
    return words(sheet, sheet.get("name") or data["name"])
