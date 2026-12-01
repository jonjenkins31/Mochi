#!/bin/sh
# This robot supplies its packs, assets and settings; Jaeger Agent owns the application.
set -eu
cd "$(dirname "$0")"
[ -x venv/bin/python ] || ./setup.sh
exec venv/bin/python -m jaeger_agent.body.launcher --project "$PWD" --state-dir .mochi --face-binding modules.jaeger_animation "$@"
