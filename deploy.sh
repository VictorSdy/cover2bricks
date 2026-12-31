#!/usr/bin/env bash
# Build the image, start the app and wait until it answers.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Fails with a clear Docker message if another program already uses the port
docker compose up -d --build --wait --wait-timeout 60
echo "Cover2Bricks is ready: http://$(docker compose port cover2bricks 8000 | sed 's/^0\.0\.0\.0/localhost/')"
