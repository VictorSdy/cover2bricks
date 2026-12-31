.PHONY: run stop logs dev test clean

run:    ## Build and start the app
	bash deploy.sh

stop:   ## Stop the app
	docker compose down

logs:   ## Follow the logs
	docker compose logs -f

dev:    ## Hot-reload mode (needs Node.js and Python)
	bash backend/dev.sh

test:   ## Backend tests (run `make dev` once first to create the venv)
	cd backend && venv/bin/python -m pytest -q

clean:  ## Remove this project's image and build files
	docker compose down --rmi local
	rm -rf frontend/node_modules frontend/dist backend/venv
