"""The face — how Mochi uses the animation module.

    slot: animation          jaeger-animation fills it today
    consumes  /act/display/play, /act/display/stop
    produces  /act/display/frame, /act/display/state, /act/display/stats

Everything about this module that is MOCHI-SPECIFIC lives here: where
character packs are looked for, and what "show this expression" means
as a bus command. The engine itself stays generic — it knows sprite
cells and has never heard of "happy".

This file deliberately carries the imported provider's real name. The
manifest still binds its stable ``animation`` slot, while operators can
see immediately that Mochi integrates ``jaeger_animation`` today.
"""

from __future__ import annotations

import functools
import pathlib
from typing import Any

from jaeger_animation.characters import (   # the module owns the FORMAT
    BUILTIN_DIR, Character, CharacterError, discover_characters,
    load_character,
)
from jaeger_animation.avatar import AssetBody, open_body
from jaeger_animation.avatar.looks import looks, open_look
from jaeger_animation.expression import command_for
from jaeger_animation.avatar.packs import ID, PackError
from jaeger_os import topics

#: The capability jaeger.toml binds. Named here too so this file is a
#: complete answer to "what is the face made of".
SLOT = "animation"

#: Where a pack exported from Anima Studio lands.
PROJECT_CHARACTERS = pathlib.Path("characters")


def project_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


def roots() -> tuple[pathlib.Path, ...]:
    """Character roots, in PRECEDENCE-LAST order.

    `discover_characters` builds a dict keyed by name, so a later root
    OVERWRITES an earlier one. Built-ins therefore come first and this
    project's packs last — the reverse of how it reads, which is why
    it is spelled out. Written the intuitive way round the overlay
    silently inverts, and you edit a pack in characters/ while
    the venv copy is what plays.
    """
    return (BUILTIN_DIR, project_root() / PROJECT_CHARACTERS)


#: Every avatar pack (avatar/v1), copied from Jaeger Avatar by dev/tools/sync_avatars.py. Never edited here.
AVATARS = project_root() / "avatars"


def pack_looks() -> list[dict]:
    """Every look of every shipped avatar pack, as the engine describes it:
    {pack, key, name, format, adapter, playable, reason}. A live look (a rig)
    is listed with why the clip players cannot show it."""
    return list(_pack_looks(AVATARS))


@functools.cache   # packs change only by dev/tools/sync_avatars.py, never while the app runs; 57 YAML files cost a second to read
def _pack_looks(root: pathlib.Path) -> tuple:
    rows = []
    for manifest in sorted(root.glob("*/avatar.yaml")):
        try:
            rows += looks(manifest.parent)
        except (PackError, OSError) as exc:   # one broken pack is named in the list, it does not empty it
            rows.append({"pack": manifest.parent.name, "key": "", "name": manifest.parent.name, "format": "",
                         "adapter": "", "playable": False, "body": False, "reason": str(exc)})
    return tuple(rows)


def open_pack_body(name: str, **stream):
    """Any look of a shipped pack as a body with a stream: ``<pack>`` (its default look) or ``<pack>/<look>``.
    ``stream`` is width, height, fps. The engine draws it, clip look or live rig alike; read ``body.frames()``."""
    pack, _, key = name.partition("/")
    if not ID.fullmatch(pack):
        raise PackError(f"{pack!r} is not a pack id")
    return open_body(pack=AVATARS / pack, representation=key or None, **stream)


#: Where an asset a player or an editor's preview plays may sit: this project's own files, never a path outside it.
ASSET_ROOTS = ("assets", "characters", "avatars", "scenes", ".mochi/drafts")


def asset_path(relative: str) -> pathlib.Path:
    """A project file a page named, checked: inside one of ASSET_ROOTS, and a file. ValueError says why not."""
    if not isinstance(relative, str) or not relative or relative.startswith(("/", "~")) or "\\" in relative:
        raise ValueError("An asset is named by its path inside this project, like assets/math/rainbow.py")
    root = project_root().resolve()
    path = (root / relative).resolve()
    if not any(path.is_relative_to(root / top) for top in ASSET_ROOTS):
        raise ValueError(f"Assets are played from {', '.join(ASSET_ROOTS)}; {relative!r} is not in one of them")
    if not path.is_file():
        raise ValueError(f"There is no file {relative}")
    return path


def open_asset_body(relative: str, **stream):
    """Any asset file of this project (a math animation, GIF, video, picture, bitmap, mscript) as a body with a
    stream, the same as a look's. ``stream`` is width, height, fps, and adapter/params when the file's name is not enough."""
    return AssetBody(asset_path(relative), **stream)


def available() -> list[str]:
    """Every playable pack: the folders in characters/, then each avatar
    pack's clip-style looks as ``<pack>/<look>``."""
    return sorted(discover_characters(roots())) + [
        f"{row['pack']}/{row['key']}" for row in pack_looks() if row["playable"]]


def load(name: str) -> Character:
    """Load a pack by name, this project's copy winning. ``<pack>/<look>``
    opens a look of an avatar pack."""
    if "/" in name:
        pack, key = name.split("/", 1)
        try:
            if not ID.fullmatch(pack):
                raise PackError(f"{pack!r} is not a pack id")
            return open_look(AVATARS / pack, key)
        except (PackError, OSError) as exc:
            raise CharacterError(f"avatar look {name!r}: {exc}") from exc
    found = discover_characters(roots())
    if name not in found:
        raise CharacterError(
            f"no character pack {name!r}. Looked in: "
            f"{', '.join(str(r) for r in roots())}. "
            f"Found: {sorted(found) or 'none'}")
    return found[name]


def load_path(root: pathlib.Path | str) -> Character:
    """Validate and load one pack directly from its editable folder."""
    return load_character(root)


# ── driving it ───────────────────────────────────────────────────

def play(bus: Any, character: Character, expression: str,
         mouth: str = "") -> None:
    """Show a character state using only its manifest declaration.

    ``character/v1`` originally implemented only the common Cartesian
    sprite case (expression column x mouth row). Mochi also accepts the
    other address forms the adapters already understand: a flat cell,
    an irregular source rectangle, a clip selected by state, or params
    for a procedural asset. The artwork's physical layout therefore
    stays in YAML instead of leaking into this dispatcher.
    """
    if getattr(character, 'avatar_session', None) is not None:
        return character.avatar_session.expression(expression or character.default_expression)

    # What to play for an expression is the engine's to say (jaeger_animation.expression): every body needs it.
    adapter, asset_path, params = command_for(character, expression, mouth)
    bus.publish(topics.DisplayCommand(adapter=adapter, asset_path=asset_path, params=params))


def play_file(bus: Any, path: pathlib.Path, *, loop: bool = True) -> None:
    """Play any file the engine has an adapter for.

    ``adapter="auto"`` routes by extension INSIDE the engine, so
    nothing here needs to know about decoders — a gif, an mp4 and a
    procedural scene are all just a path.
    """
    params: dict[str, Any] = {"loop": loop}
    if path.suffix.lower() == ".mscript":
        # Character-owned scripts live at
        # characters/<pack>/mscripts/, one level deeper than the
        # legacy assets/mscripts/ directory.  Tell the adapter the stable
        # project root instead of making resource resolution depend on how
        # deeply the script happens to be stored.
        params["asset_root"] = str(project_root())
    bus.publish(topics.DisplayCommand(
        adapter="auto", asset_path=str(path), params=params))


def play_sprite_region(bus: Any, path: pathlib.Path,
                       src: list[int] | tuple[int, int, int, int]) -> None:
    """Render the exact atlas region selected by the Sprite Editor."""
    bus.publish(topics.DisplayCommand(
        adapter="sprite",
        asset_path=str(path),
        params={"src": tuple(int(value) for value in src)},
    ))


def play_bitmap(bus: Any, path: pathlib.Path, *,
                fg_rgb: tuple[int, int, int] = (255, 255, 255),
                bg_rgb: tuple[int, int, int] = (0, 0, 0)) -> None:
    """Render a packed monochrome bitmap selected by Bitmap Editor."""
    bus.publish(topics.DisplayCommand(
        adapter="bitmap",
        asset_path=str(path),
        params={"fg_rgb": tuple(fg_rgb), "bg_rgb": tuple(bg_rgb)},
    ))


def play_command(bus: Any, *, adapter: str, asset_path: str = "",
                 params: dict[str, Any] | None = None,
                 duration_ms: int = 0) -> None:
    """Publish an advanced/raw display command from Runtime Controls."""
    bus.publish(topics.DisplayCommand(
        adapter=adapter or "auto", asset_path=asset_path,
        params=dict(params or {}), duration_ms=max(0, int(duration_ms)),
    ))


def stop(bus: Any) -> None:
    bus.publish(topics.DisplayStop())


class OfflineRenderer:
    """Frames on demand, by time, with no node and no clock.

    The offline half of this slot. Every tab subscribes to
    `/act/display/frame` and lets the node do the work, which is right
    for a display and impossible for an EXPORT: a deterministic render
    has to ask for frame 431 directly rather than wait 14.4 seconds for
    it to come round.

    Lives here for the same reason `render()` lives in the TTS binding —
    `core/` is not allowed to name an engine, and should not have to.
    Swap the module in the manifest and the exporter follows it.
    """

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = int(width), int(height)
        self._open: dict[Any, Any] = {}
        #: The last frame each clip produced. `next_frame()` returns
        #: None for "nothing new", not for "black" — a still image
        #: emits once and then stops — and a display HOLDS the last
        #: frame until something replaces it.
        self._last: dict[Any, bytes] = {}
        self._table = self._adapter_classes()

    @staticmethod
    def _adapter_classes() -> dict:
        from jaeger_animation.node import AnimationNode

        node = AnimationNode(bus=None, width=1, height=1)
        node.register_default_adapters()
        return {name: type(instance)
                for name, instance in node._adapters.items()}  # noqa: SLF001

    def adapter_for(self, asset: str) -> str:
        """What `auto` means for this file — the ENGINE's answer, not a
        second extension table that could disagree with the display."""
        from jaeger_animation.node import adapter_for_path

        return adapter_for_path(asset)

    def frame(self, asset: str, into_ms: float, *, adapter: str = "auto",
              params: dict | None = None) -> bytes | None:
        """One RGBA frame, `into_ms` into `asset`."""
        if not asset:
            return None
        params = dict(params or {})
        key = (asset, str(sorted(params.items())))
        handle = self._open.get(key)
        if handle is None:
            name = adapter or "auto"
            if name == "auto":
                name = self.adapter_for(asset)
            factory = self._table.get(name)
            if factory is None:
                return None
            handle = factory()
            try:
                handle.open(asset, width=self.width, height=self.height,
                            params=params)
            except Exception:  # noqa: BLE001 — one bad clip, not a bad export
                return None
            self._open[key] = handle
        try:
            produced = handle.next_frame(max(0.0, into_ms / 1000.0))
        except Exception:  # noqa: BLE001
            return self._last.get(key)
        if produced is None:
            return self._last.get(key)
        data = bytes(produced.data)
        self._last[key] = data
        return data

    def close(self) -> None:
        for handle in self._open.values():
            try:
                handle.close()
            except Exception:  # noqa: BLE001
                pass
        self._open.clear()
        self._last.clear()


def scaling(character: Character) -> str:
    """Pixel art needs nearest-neighbour; anything else destroys it."""
    return character.render.get("scaling", "nearest")


# roots()/project_root() are deliberately NOT exported: they are how
# this imported-module integration finds packs, not something a surface calls.
__all__ = ["SLOT", "PROJECT_CHARACTERS", "Character", "CharacterError",
           "OfflineRenderer",
           "available", "load", "load_path", "play", "play_file", "stop",
           "play_sprite_region", "play_bitmap", "play_command", "scaling"]
