#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python -m scripts.album_manager
fi
exec python3 -m scripts.album_manager
