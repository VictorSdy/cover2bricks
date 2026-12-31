#!/usr/bin/env bash
# Development mode with hot reload: backend on :8000, frontend on :5173.
# If the Docker version already uses port 8000: BACKEND_PORT=8001 bash backend/dev.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export BACKEND_PORT="${BACKEND_PORT:-8000}"

[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q -r requirements-dev.txt
[ -d ../frontend/node_modules ] || (cd ../frontend && npm ci)

trap 'kill $(jobs -p) 2>/dev/null' EXIT
venv/bin/python -m uvicorn main:app --reload --host 127.0.0.1 --port "$BACKEND_PORT" &
(cd ../frontend && exec npx vite --port 5173) &

# Stop both as soon as one exits
wait -n
