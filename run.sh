#!/bin/sh
# Mochi: ./run.sh opens Mochi in its own window (the face on the stage, a chat beside it), with the agent, its voice
# and its hearing. The first run sets up the venv (./setup.sh). Flags go to mochi_live.py: --browser, --no-window,
# --avatar PACK[/LOOK], --tools full|short, --mute, --no-mic, --duplex half|quasi, --help.
set -eu
cd "$(dirname "$0")"
[ -x venv/bin/python ] || ./setup.sh
exec venv/bin/python mochi_live.py "$@"
