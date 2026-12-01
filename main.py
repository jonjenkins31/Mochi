#!/usr/bin/env python3
"""Mochi. `python3 main.py` is `./run.sh`: the app in its own window, with the agent, its voice and its hearing.

Flags are Jaeger Agent's robot launcher's (--avatar PACK[/LOOK], --tools full|short, --mute, --no-mic, --browser, --no-window, --help).
"""
import os
import pathlib
import sys

os.execv("/bin/sh", ["/bin/sh", str(pathlib.Path(__file__).resolve().with_name("run.sh")), *sys.argv[1:]])
