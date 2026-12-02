#!/usr/bin/env python3
"""Mochi. `python3 main.py` is `./run.sh`: Jaeger Agent's desktop app on this project, with the agent, its voice
and its hearing. `--body` first runs the agent in a body with no desktop (run.sh lists both sets of flags).
"""
import os
import pathlib
import sys

os.execv("/bin/sh", ["/bin/sh", str(pathlib.Path(__file__).resolve().with_name("run.sh")), *sys.argv[1:]])
