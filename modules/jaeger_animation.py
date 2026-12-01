"""The face: how Mochi uses the animation engine (jaeger-module-animation).

Everything about the engine that is Mochi-specific lives here: where its avatar packs and its own assets are, and
which project files a page may ask to have played. The engine reads the packs, draws every look and makes the
streams; nothing here parses a pack or touches a pixel.

    pack_looks()                     every look of every shipped pack, as the engine describes it
    open_pack_body("vita/nori_demo") a look as a body with a stream
    open_asset_body("assets/math/rainbow.py")   one asset file, the same way
"""

from __future__ import annotations

import functools
import pathlib

from jaeger_animation.avatar import AssetBody, open_body
from jaeger_animation.avatar.looks import looks
from jaeger_animation.avatar.packs import ID, PackError


def project_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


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
ASSET_ROOTS = ("assets", "avatars", "scenes")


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
    path = asset_path(relative)
    if path.suffix.lower() == ".mscript":    # a script is text a person edits here: its files stay in this project, its code in these folders
        root = project_root()
        stream["params"] = {**(stream.get("params") or {}), "asset_root": str(root), "code_roots": [str(root / "assets/math"), str(AVATARS)]}
    elif path.suffix.lower() == ".py" and not path.is_relative_to(project_root().resolve() / "assets/math") and not path.is_relative_to(AVATARS.resolve()):
        raise ValueError("Code is played from assets/math and from the avatar packs only")
    return AssetBody(path, **stream)
