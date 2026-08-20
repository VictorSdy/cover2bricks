#!/usr/bin/env bash
# ============================================================================
# Cover2Bricks — Deployment Script (Docker)
# Builds the Docker image and starts the app.
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "╔══════════════════════════════════════════════╗"
echo "║   Cover2Bricks — Docker Deploy               ║"
echo "╚══════════════════════════════════════════════╝"

# ── Build image ───────────────────────────────────────────────────────
echo ""
echo "▸ Building Docker image..."
docker compose build
echo "  ✓ Image built"

# ── Liberer le port 8000 ──────────────────────────────────────────────
echo ""
echo "▸ Vérification du port 8000..."
lsof -ti :8000 2>/dev/null | xargs -r kill 2>/dev/null || true
sleep 1
echo "  ✓ Port libre"

# ── Start container ───────────────────────────────────────────────────
echo ""
echo "▸ Starting container..."
docker compose up -d

# ── Health check ─────────────────────────────────────────────────────
PORT="${COVER2BRICKS_PORT:-8000}"
URL="http://localhost:$PORT"

echo ""
for i in $(seq 1 10); do
    if curl -s -o /dev/null "$URL/" 2>/dev/null; then
        # OSC 8 hyperlink for true clickability
        LINK=$'\033]8;;'"$URL"$'\033\\'"$URL"$'\033]8;;\033\\'
        echo "╔══════════════════════════════════════════════╗"
        echo "║   ✓ Cover2Bricks est prêt !                  ║"
        echo "║   $LINK"
        echo "╚══════════════════════════════════════════════╝"
        exit 0
    fi
    sleep 1
done
echo "⚠ Timeout — vérifie avec 'docker compose logs'"
exit 1