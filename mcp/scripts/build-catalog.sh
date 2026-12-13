#!/usr/bin/env bash
# Regenerate mcp/src/bizloop_mcp/catalog.json from the backend. Run after any API change.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
backend="$here/../../backend"
py="${PYTHON:-$backend/.venv/bin/python}"
[ -x "$py" ] || py=python3
out="$here/../src/bizloop_mcp/catalog.json"
cd "$backend"
DJANGO_DEBUG=1 LOG_LEVEL=ERROR "$py" "$here/build_catalog.py" > "$out.tmp" 2>/dev/null
mv "$out.tmp" "$out"
echo "wrote $out"
