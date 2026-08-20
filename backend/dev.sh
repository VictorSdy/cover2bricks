#!/usr/bin/env bash
# Cover2Bricks — Dev mode (hot-reload)
# Starts backend with --reload for development
set -euo pipefail

PROJECT_DIR="$HOME/dev/python/cover2bricks"
cd "$PROJECT_DIR"

if [ ! -d "backend/venv" ]; then
    echo "Premier lancement — déploiement en cours..."
    bash deploy.sh
    echo ""
fi

source backend/venv/bin/activate
cd backend

echo "╔══════════════════════════════════════════════╗"
echo "║   Cover2Bricks — DEV MODE                     ║"
echo "║   Backend  : http://localhost:8000             ║"
echo "║   Frontend : http://localhost:5173 (vite)      ║"
echo "║   Ctrl+C pour arrêter                        ║"
echo "╚══════════════════════════════════════════════╝"

# Start uvicorn with reload
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000 &

# Start vite dev server with proxy to backend
cd "$PROJECT_DIR/frontend"
npx vite --port 5173 &

# Wait for either to exit
wait