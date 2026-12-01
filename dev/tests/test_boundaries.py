"""The lines this app does not cross, checked by what each file imports.

Mochi is a body: packs, playback and pixels are the engine's. If the app decodes a picture, parses a pack or steps
an adapter itself, that is a second copy of the engine that a robot without this app would not have.
"""
import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ("core", "interfaces", "modules")
#: module -> why the app must not import it. hardware/ is exempt for pixels: converting a frame for a panel is the hardware's side.
FORBIDDEN = {
    "jaeger_animation.node": "the animation node: read its stream, do not call it",
    "jaeger_animation.adapters": "decoders are the engine's business",
    "jaeger_animation.play": "the engine's own player",
    "PIL": "decoding and drawing are the engine's job (hardware/ converts for a panel)",
    "numpy": "if the app needs pixels, it is doing the engine's work",
    "yaml": "packs are read by the engine, never parsed here",
    "PySide6": "the Qt UI was retired on November 30, 2026; the app's UI is the web screen",
}


def imported(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
    return names


def test_the_app_never_does_the_engines_work():
    crossed = []
    for folder in APP:
        for path in (ROOT / folder).rglob("*.py"):
            for name in imported(path):
                for banned, why in FORBIDDEN.items():
                    if name == banned or name.startswith(banned + "."):
                        crossed.append(f"{path.relative_to(ROOT)} imports {name}: {why}")
    assert crossed == []


def test_no_file_in_the_app_has_grown_into_a_god_file():
    """One responsibility per file. 220 lines is where a file here has started doing two jobs."""
    long = {str(p.relative_to(ROOT)): n for folder in (*APP, "hardware") for p in (ROOT / folder).rglob("*.py")
            if (n := len(p.read_text().splitlines())) > 220}
    assert long == {}
