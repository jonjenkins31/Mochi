"""The text files a person edits in the app: motion scripts, scenes, character manifests and bitmaps.

    editable()            [{path, kind}]            what may be opened
    read(path)            its text
    check(path, text)     '' when it is sound, otherwise the first thing wrong with it, as a sentence
    write(path, text)     checked first; a file that does not pass is not saved

Only files of these kinds, in these folders, are ever read or written: a path from the page is checked against
both. A new file may be made in assets/mscripts, assets/bitmaps or scenes.
"""
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: glob -> kind. Order is the order the page lists them in.
PLACES = {"assets/mscripts/*.mscript": "mscript", "scenes/*.mscript": "mscript", "scenes/*.scene": "scene",
          "characters/*/mscripts/*.mscript": "mscript", "characters/*/character.yaml": "character", "assets/bitmaps/*.json": "bitmap"}
NEW_IN = {"assets/mscripts": (".mscript",), "assets/bitmaps": (".json",), "scenes": (".mscript", ".scene")}
LARGEST = 200_000


def editable():
    return [{"path": p.relative_to(ROOT).as_posix(), "kind": kind} for pattern, kind in PLACES.items() for p in sorted(ROOT.glob(pattern))]


def kind_of(relative):
    """The kind of an editable path, existing or new. ValueError when the page may not touch it."""
    if not isinstance(relative, str) or not relative or relative.startswith(("/", "~")) or "\\" in relative or ".." in Path(relative).parts:
        raise ValueError("A file is named by its path inside this project")
    path = Path(relative)
    for pattern, kind in PLACES.items():
        if path.match(pattern) and len(path.parts) == len(Path(pattern).parts):
            return kind
    raise ValueError(f"{relative} is not a file this app edits")


def read(relative):
    kind_of(relative)
    path = ROOT / relative
    if not path.is_file():
        raise ValueError(f"There is no file {relative}")
    return path.read_text(encoding="utf-8")


def check(relative, text):
    kind = kind_of(relative)
    if not isinstance(text, str) or len(text) > LARGEST:
        return "The text is too long to be one of these files"
    try:
        if kind == "bitmap":
            data = json.loads(text)
            w, h, rows = data.get("width"), data.get("height"), data.get("data")
            per_row = (w + 7) // 8 if isinstance(w, int) and w > 0 else 0
            if data.get("type") != "monochrome_packed" or not per_row or not isinstance(h, int) or h <= 0:
                return 'A bitmap is {"type": "monochrome_packed", "width", "height", "data"}'
            if not isinstance(rows, list) or len(rows) != per_row * h or not all(isinstance(b, int) and 0 <= b <= 255 for b in rows):
                return f"A {w} x {h} bitmap has {per_row * h} bytes of data, each 0 to 255"
        elif kind == "character":
            import yaml
            from jaeger_animation.characters import character_from_data
            character_from_data((ROOT / relative).parent, yaml.safe_load(text) or {}, relative)
        elif kind == "mscript":
            from jaeger_animation.procedural.mscript_engine import MscriptScript
            with tempfile.TemporaryDirectory(dir=ROOT / ".mochi") as scratch:       # the parser reads a file; resources resolve from the project
                draft = Path(scratch) / Path(relative).name
                draft.write_text(text, encoding="utf-8")
                MscriptScript(str(draft))
        elif kind == "scene":
            from jaeger_agent.core.scene import beats
            beats(text)
    except Exception as exc:  # noqa: BLE001  whatever the format's own reader says is the answer
        return str(exc) or type(exc).__name__
    return ""


def write(relative, text):
    kind_of(relative)
    path = ROOT / relative
    if not path.is_file() and Path(relative).parent.as_posix() not in NEW_IN:
        raise ValueError(f"New files are made in {', '.join(NEW_IN)}")
    wrong = check(relative, text)
    if wrong:
        raise ValueError(wrong)
    path.write_text(text, encoding="utf-8")
