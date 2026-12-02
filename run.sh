#!/bin/sh
# This robot supplies its packs, assets and settings; Jaeger Agent owns the application.
#   ./run.sh          Jaeger Agent's desktop app on this project: its packs, assets, scenes and panel settings.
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
exec venv/bin/python -m jaeger_agent.ui.desktop --project "$PWD" --state-dir "$PWD/.mochi/agent" --port 8795 --name Mochi "$@"
