SHELL := /bin/bash

PYTHON ?= python3
NPM ?= npm
VENV_DIR ?= .venv
HOST ?= 0.0.0.0
PORT ?= 5173
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000

# Platform-specific paths and commands.
ifeq ($(OS),Windows_NT)
    PYTHON_VENV := $(VENV_DIR)/Scripts/python.exe
    KILL_PORT    = powershell -NoProfile -ExecutionPolicy Bypass -File scripts/kill_port.ps1 -Port
else
    PYTHON_VENV := $(VENV_DIR)/bin/python
    KILL_PORT    = fuser -k -n tcp
endif

.PHONY: help install venv run run-app front back test build clean bench bench-backend bench-renderer experiment

help:
	@echo "Available targets:"
	@echo "  make install  - create/update the Python venv, install backend deps, and install/update Node dependencies"
	@echo "  make venv     - create the Python venv and open a subshell with it activated"
	@echo "  make run      - start the Python backend and frontend together"
	@echo "  make run-app  - start only the Vite frontend (expects the Python backend to already be running)"
	@echo "  make front    - alias for make run-app (dev build)"
	@echo "  make preview  - production build + preview server on :4173 (use this for demos)"
	@echo "  make back     - run the FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	@echo "  make test     - run backend, unit, and adapter verification"
	@echo "  make build    - build the production bundle"
	@echo "  make bench    - run backend and renderer benchmark reports"
	@echo "  make bench-backend  - run the Python simulation benchmark"
	@echo "  make bench-renderer - run the synthetic renderer benchmark"
	@echo "  make experiment - generate a structured backend experiment artifact"
	@echo "  make clean    - remove generated build artifacts only"

$(VENV_DIR)/bin/python:
	@command -v $(PYTHON) >/dev/null || { echo "Error: $(PYTHON) is required but was not found."; exit 1; }
	@echo "Creating virtual environment in $(VENV_DIR)"
	@$(PYTHON) -m venv $(VENV_DIR)

install: $(VENV_DIR)/bin/python
	@command -v node >/dev/null || { echo "Error: node is required but was not found."; exit 1; }
	@command -v $(NPM) >/dev/null || { echo "Error: $(NPM) is required but was not found."; exit 1; }
	@echo "Python virtual environment ready: $(VENV_DIR)"
	@echo "Installing/updating Python backend dependencies"
	@$(VENV_DIR)/bin/python -m pip install --upgrade pip >/dev/null
	@$(VENV_DIR)/bin/python -m pip install -r requirements.txt
	@echo "Installing/updating Node dependencies"
	@$(NPM) install --no-audit --no-fund

venv: $(VENV_DIR)/bin/python
	@echo "Opening a shell with $(VENV_DIR) activated. Exit that shell to return."
	@bash -ic 'source "$(VENV_DIR)/bin/activate" && exec bash -i'

run:
	@test -x "$(VENV_DIR)/bin/python" || { echo "Error: $(VENV_DIR) is missing. Run 'make install' first."; exit 1; }
	@test -d node_modules || { echo "Error: node_modules is missing. Run 'make install' first."; exit 1; }
	@echo "Starting Python FastAPI backend and Vite frontend"
	@bash -lc 'set -euo pipefail; \
		clear_port() { \
			local port="$$1"; \
			local pids; \
			pids="$$(lsof -tiTCP:$$port -sTCP:LISTEN || true)"; \
			if [[ -n "$$pids" ]]; then \
				echo "Stopping existing listener(s) on port $$port: $$pids"; \
				kill $$pids 2>/dev/null || true; \
				sleep 1; \
				pids="$$(lsof -tiTCP:$$port -sTCP:LISTEN || true)"; \
				if [[ -n "$$pids" ]]; then \
					echo "Force stopping listener(s) on port $$port: $$pids"; \
					kill -9 $$pids 2>/dev/null || true; \
				fi; \
			fi; \
		}; \
		clear_port $(BACKEND_PORT); \
		clear_port $(PORT); \
		"$(VENV_DIR)/bin/python" -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT) & server_pid=$$!; \
		trap "kill $$server_pid" EXIT INT TERM; \
		$(NPM) run dev -- --host $(HOST) --port $(PORT)'

run-app:
	-$(KILL_PORT) $(PORT)
	@echo "Starting the Vite dev server on http://localhost:$(PORT)"
	$(NPM) run dev -- --host $(HOST) --port $(PORT)

front: run-app

preview:
	-$(KILL_PORT) 4173
	@echo "Building production bundle and serving on http://localhost:4173/Automated-Warehouse/"
	npx vite build && npx vite preview --host $(HOST) --port 4173

test: install
	@$(NPM) test

build: install
	@$(NPM) run build

bench-backend: install
	@$(NPM) run bench:backend

bench-renderer: install
	@$(NPM) run bench:renderer

bench: bench-backend bench-renderer

experiment: install
	@$(NPM) run experiment:backend

back:
	-$(KILL_PORT) $(BACKEND_PORT)
	@echo "Starting Python FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	$(PYTHON_VENV) -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT)

clean:
	@rm -rf dist
	@rm -rf .pytest_cache
	@find backend -type d -name __pycache__ -prune -exec rm -rf {} +
	@find backend -type f -name '*.pyc' -delete
	@rm -rf archive/native-cpp/build
