#!/bin/sh
# Dial: vintage world radio. Runs from $DIAL_HOME (default ~/dial). Detaches; `dial --foreground` keeps it attached for logs.
cd "${DIAL_HOME:-$HOME/dial}" || exit 1
if [ "$1" = "--foreground" ]; then exec .venv/bin/python -m dial; fi
setsid -f .venv/bin/python -m dial >/dev/null 2>&1
