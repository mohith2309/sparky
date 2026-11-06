#!/bin/sh
# Developer alpha runtime; never downloads packages or changes v3 settings.
set -eu
TASK_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ ! -x "$TASK_ROOT/.maker-venv/bin/python" ]; then
  printf '%s\n' 'The isolated maker runtime is not installed. See docs/4.0-native-progress.md.' >&2
  exit 1
fi
cd "$TASK_ROOT"
exec "$TASK_ROOT/.maker-venv/bin/python" -m sparky.maker "$@"
