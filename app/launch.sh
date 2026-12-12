#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="/usr/bin/python3"
if [ ! -x "$PY" ]; then PY="python3"; fi
exec "$PY" "$ROOT_DIR/app/server.py" "$@"
