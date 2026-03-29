SHELL := /bin/bash

PYTHON ?= python3
NPM ?= npm
VENV_DIR ?= .venv
HOST ?= 0.0.0.0
PORT ?= 5173
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000

.PHONY: help install venv run run-app front back test build clean

help:
	@echo "Available targets:"
	@echo "  make install  - create/update the Python venv, install backend deps, and install/update Node dependencies"
	@echo "  make venv     - create the Python venv and open a subshell with it activated"
	@echo "  make run      - start the Python backend and frontend together"
	@echo "  make run-app  - start only the Vite frontend (expects the Python backend to already be running)"
	@echo "  make front    - alias for make run-app"
	@echo "  make back     - run the FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	@echo "  make test     - run backend and adapter verification"
	@echo "  make build    - build the production bundle"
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
	@bash -lc 'set -euo pipefail; "$(VENV_DIR)/bin/python" -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT) & server_pid=$$!; trap "kill $$server_pid" EXIT INT TERM; $(NPM) run dev -- --host $(HOST) --port $(PORT)'

run-app:
	@test -d node_modules || { echo "Error: node_modules is missing. Run 'make install' first."; exit 1; }
	@echo "Starting the Vite dev server on http://localhost:$(PORT)"
	@$(NPM) run dev -- --host $(HOST) --port $(PORT)

front: run-app

test: install
	@$(NPM) test

build: install
	@$(NPM) run build

back:
	@test -x "$(VENV_DIR)/bin/python" || { echo "Error: $(VENV_DIR) is missing. Run 'make install' first."; exit 1; }
	@echo "Starting Python FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	@$(VENV_DIR)/bin/python -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT)

clean:
	@rm -rf dist
	@rm -rf .pytest_cache
	@find backend -type d -name __pycache__ -prune -exec rm -rf {} +
	@find backend -type f -name '*.pyc' -delete
	@rm -rf archive/native-cpp/build
