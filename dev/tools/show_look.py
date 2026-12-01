#!/usr/bin/env python3
"""Show any look of any shipped avatar pack, drawn by the engine, in a window: the stream a robot's display would read.

    venv/bin/python dev/tools/show_look.py vita/nori_demo
    venv/bin/python dev/tools/show_look.py orbs --size 64 --emotion working
    venv/bin/python dev/tools/show_look.py --list

The window is the engine's own stream viewer. This is the runnable check until the Outputs page and pop-out players exist.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from interfaces.screen.window import open_window   # noqa: E402
from modules import jaeger_animation as face       # noqa: E402

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("look", nargs="?", help="<pack> or <pack>/<look>")
parser.add_argument("--size", type=int, default=256, help="the stream's width and height")
parser.add_argument("--fps", type=int, default=30)
parser.add_argument("--emotion", help="an emotion to hold, from what the look offers")
parser.add_argument("--list", action="store_true", help="every look that opens as a body")
args = parser.parse_args()

if args.list or not args.look:
    for row in face.pack_looks():
        print(f"{row['pack']}/{row['key']:<22} {row['adapter']:<14} {'' if row['body'] else 'not a body: ' + row['reason']}")
    sys.exit(0)

body = face.open_pack_body(args.look, width=args.size, height=args.size, fps=args.fps)
try:
    viewer = body.viewer                     # starts the look; a live look says what it offers once its page has loaded
    if args.emotion:
        import threading
        import time

        def hold():                          # sent once the look offers it, and again before it lapses, while the window is open
            while True:
                if args.emotion in body.offers["emotions"]:
                    body.control("emotion", args.emotion, 30000)
                    time.sleep(20)
                else:
                    time.sleep(0.25)
        threading.Thread(target=hold, daemon=True).start()
    open_window(viewer, title=f"{args.look} · {args.size} × {args.size}", width=640, height=680)
finally:
    body.close()
