#!/bin/sh
# This robot supplies its packs, assets, settings and its own screen (ui/desktop, started from Jaeger Agent's);
# Jaeger Agent is the runtime behind it.
#   ./run.sh          the desktop app (Mochi's ui/desktop on Jaeger Agent's runtime) on this project: its packs, assets,
#                     scenes and panel settings; and the robot's capability server beside it (ROBOT_INTEGRATION.md).
#                     Flags are the desktop's (--page NAME, --rich-tui, --help). State is kept in .mochi/agent.
#   ./run.sh --body   the agent in a body with no desktop around it, for a robot with no screen and for scripted
#                     runs. Flags follow --body (--avatar PACK[/LOOK], --tools full|short, --mute, --no-mic,
#                     --no-window, --script FILE, --help). State is kept in .mochi.
set -eu
cd "$(dirname "$0")"
[ -x venv/bin/python ] || ./setup.sh
if [ "${1:-}" = "--body" ]; then
  shift
  exec venv/bin/python -m jaeger_agent.body.launcher --project "$PWD" --state-dir .mochi --face-binding modules.jaeger_animation "$@"
fi
# 8795 is Mochi's own port: Jaeger Agent's own app (8791) and Jaeger Avatar (8796) can run beside it.
# The screen is ui/desktop, built when it is missing or older than its source. With no npm and no build, the
# desktop falls back to the screen inside the installed jaeger_agent package.
ui=ui/desktop
if command -v npm >/dev/null && { [ ! -f $ui/dist/index.html ] || [ -n "$(find $ui/src $ui/index.html $ui/public -newer $ui/dist/index.html -print -quit)" ]; }; then
  (cd $ui && { [ -d node_modules ] || npm ci; } && npm run build) >&2
fi
[ -f $ui/dist/index.html ] && set -- --runtime-python "$PWD/ui/python" "$@"
# The robot: its capability server (robot/server.py, ROBOT_INTEGRATION.md) runs beside the app, and is registered with
# the agent once; the operator owns its grants after that.
venv/bin/python -m robot connect "$PWD/.mochi/agent" >&2 || echo "robot: not connected (venv/bin/python -m robot connect .mochi/agent)" >&2
venv/bin/python robot/server.py --http 8797 & robot=$!
trap 'kill $robot 2>/dev/null' EXIT INT TERM
venv/bin/python -m jaeger_agent.ui.desktop --project "$PWD" --state-dir "$PWD/.mochi/agent" --port 8795 --name Mochi "$@"
