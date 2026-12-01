"""The text files a person edits in the app: motion scripts, scenes and bitmaps. (Avatar packs are made in Jaeger
Avatar and copied here unchanged; they are not edited in this app.)

    editable()            [{path, kind}]            what may be opened
    read(path)            its text
    check(path, text)     '' when it is sound, otherwise the first thing wrong with it, as a sentence
    write(path, text)     checked first; a file that does not pass is not saved

Only files of these kinds, in these folders, are ever read or written: a path from the page is checked against
both. A new file may be made in assets/mscripts, assets/bitmaps or scenes.
"""
import re
from pathlib import Path

from . import text_checks

ROOT = Path(__file__).resolve().parents[1]
#: glob -> kind. Order is the order the page lists them in.
PLACES = {"assets/mscripts/*.mscript": "mscript", "scenes/*.mscript": "mscript", "scenes/*.scene": "scene", "assets/bitmaps/*.json": "bitmap"}
NEW_IN = {"assets/mscripts": (".mscript",), "assets/bitmaps": (".json",), "scenes": (".mscript", ".scene")}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,79}")


def editable():
    return [{"path": p.relative_to(ROOT).as_posix(), "kind": kind} for pattern, kind in PLACES.items() for p in sorted(ROOT.glob(pattern))]


def kind_of(relative):
    """The kind of an editable path, existing or new. ValueError when the page may not touch it."""
    if not isinstance(relative, str) or not relative or relative.startswith(("/", "~")) or "\\" in relative or ".." in Path(relative).parts:
        raise ValueError("A file is named by its path inside this project")
    path = Path(relative)
    if not NAME.fullmatch(path.stem):
        raise ValueError("A file's name is letters, digits, spaces, dashes and underscores")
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
    """'' when the text is a sound file of its kind, otherwise the first thing wrong with it (core/text_checks.py)."""
    return text_checks.check(kind_of(relative), Path(relative).name, text)


def write(relative, text):
    kind_of(relative)
    path = ROOT / relative
    if not path.is_file() and Path(relative).parent.as_posix() not in NEW_IN:
        raise ValueError(f"New files are made in {', '.join(NEW_IN)}")
    wrong = check(relative, text)
    if wrong:
        raise ValueError(wrong)
    path.write_text(text, encoding="utf-8")
