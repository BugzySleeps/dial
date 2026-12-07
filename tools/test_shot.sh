#!/bin/sh
# Dev aid that never touches your own Dial: separate settings, muted, and only its own window is captured/closed.
#   tools/test_shot.sh out.png [seconds] [second-shot.png second-delay]   env: DIAL_TEST_KEYS, DIAL_TUNE, DIAL_VIEW
cd "$(dirname "$0")/.." || exit 1
TMPCONF=${DIAL_TEST_CONFIG:-/tmp/dial-test-config}; mkdir -p "$TMPCONF"
XDG_CONFIG_HOME="$TMPCONF" DIAL_MUTE=1 .venv/bin/python -m dial > "${DIAL_LOG:-/dev/null}" 2>&1 &
PID=$!
sleep "${2:-6}"
ID=$(hyprctl clients -j | python3 -c "import json,sys; print([c for c in json.load(sys.stdin) if c['pid']==$PID][0]['stableId'])")
grim -T "$ID" "$1"
if [ -n "$3" ]; then sleep "$4"; grim -T "$ID" "$3"; fi
kill $PID
