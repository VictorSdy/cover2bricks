# Cover2Bricks — Makefile
# Docker-based commands

.PHONY: build run stop logs dev clean restart

build:            ## Build the Docker image
	docker compose build

run:              ## Deploy and start the app (handles port conflicts)
	bash deploy.sh

stop:             ## Stop the app
	docker compose down

restart:          ## Full restart (clean + deploy)
	docker compose down 2>/dev/null || true
	bash deploy.sh

logs:             ## Tail container logs
	docker compose logs -f

quick:            ## Quick start (assumes port 8000 is free)
	docker compose up -d
	@echo "→ http://localhost:8000"

dev:              ## Dev mode: hot-reload frontend (requires local Node + venv)
	@echo "Backend: http://localhost:8000 | Frontend: http://localhost:5173"
	@echo "Requires Node.js and Python venv — run 'bash backend/dev.sh'"

clean:            ## Remove all build artifacts
	docker compose down --rmi all -v 2>/dev/null || true
	docker system prune -f 2>/dev/null || true
	rm -rf frontend/node_modules frontend/dist backend/venv
	@echo "✓ Cleaned up"