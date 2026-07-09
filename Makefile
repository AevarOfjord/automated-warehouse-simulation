# Cross-platform Makefile (Windows + Unix).
# On Windows, prefer:  .\run.ps1   if make is missing or flaky.

NPM ?= npm
VENV_DIR ?= .venv
HOST ?= 0.0.0.0
PORT ?= 5173
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000

ifeq ($(OS),Windows_NT)
    PYTHON ?= python
    PYTHON_VENV := $(VENV_DIR)/Scripts/python.exe
    # Use PowerShell for multi-step Windows recipes (cmd chokes on bash syntax).
    PS := powershell -NoProfile -ExecutionPolicy Bypass -Command
    KILL_PORT = powershell -NoProfile -ExecutionPolicy Bypass -File scripts/kill_port.ps1 -Port
else
    SHELL := /bin/bash
    PYTHON ?= python3
    PYTHON_VENV := $(VENV_DIR)/bin/python
    KILL_PORT = fuser -k -n tcp
endif

.PHONY: help install ensure-venv run run-app front back test build clean preview \
	bench bench-backend bench-renderer experiment

help:
	@echo Available targets:
	@echo   make install  - create/update venv, pip install, npm install
	@echo   make run      - start backend + frontend together
	@echo   make run-app  - frontend only
	@echo   make front    - alias for run-app
	@echo   make preview  - production build + preview on :4173
	@echo   make back     - FastAPI backend only
	@echo   make test     - backend + frontend tests
	@echo   make build    - production frontend bundle
	@echo   make clean    - remove build artifacts
	@echo Windows tip: use  .\run.ps1  if make run is awkward

# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------

ensure-venv:
ifeq ($(OS),Windows_NT)
	$(PS) "if (-not (Test-Path '$(PYTHON_VENV)')) { Write-Host 'Creating virtual environment in $(VENV_DIR)'; & '$(PYTHON)' -m venv '$(VENV_DIR)' }"
else
	@command -v $(PYTHON) >/dev/null || { echo "Error: $(PYTHON) is required but was not found."; exit 1; }
	@if [ ! -x "$(PYTHON_VENV)" ]; then echo "Creating virtual environment in $(VENV_DIR)"; $(PYTHON) -m venv $(VENV_DIR); fi
endif

install: ensure-venv
ifeq ($(OS),Windows_NT)
	@echo Python virtual environment ready: $(VENV_DIR)
	@echo Installing/updating Python backend dependencies
	@$(PYTHON_VENV) -m pip install --upgrade pip
	@$(PYTHON_VENV) -m pip install -r requirements.txt
	@echo Installing/updating Node dependencies
	@$(NPM) install --no-audit --no-fund
else
	@command -v node >/dev/null || { echo "Error: node is required but was not found."; exit 1; }
	@command -v $(NPM) >/dev/null || { echo "Error: $(NPM) is required but was not found."; exit 1; }
	@echo "Python virtual environment ready: $(VENV_DIR)"
	@echo "Installing/updating Python backend dependencies"
	@$(PYTHON_VENV) -m pip install --upgrade pip >/dev/null
	@$(PYTHON_VENV) -m pip install -r requirements.txt
	@echo "Installing/updating Node dependencies"
	@$(NPM) install --no-audit --no-fund
endif

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

run:
ifeq ($(OS),Windows_NT)
	@echo Starting via run.ps1 (backend + frontend)
	powershell -NoProfile -ExecutionPolicy Bypass -File run.ps1
else
	@test -x "$(PYTHON_VENV)" || { echo "Error: $(VENV_DIR) is missing. Run 'make install' first."; exit 1; }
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
		"$(PYTHON_VENV)" -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT) & server_pid=$$!; \
		trap "kill $$server_pid" EXIT INT TERM; \
		$(NPM) run dev -- --host $(HOST) --port $(PORT)'
endif

run-app:
	-$(KILL_PORT) $(PORT)
	@echo Starting the Vite dev server on http://localhost:$(PORT)
	$(NPM) run dev -- --host $(HOST) --port $(PORT)

front: run-app

preview:
	-$(KILL_PORT) 4173
	@echo Building production bundle and serving on http://localhost:4173/Automated-Warehouse/
	npx vite build && npx vite preview --host $(HOST) --port 4173

back:
	-$(KILL_PORT) $(BACKEND_PORT)
	@echo Starting Python FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)
	$(PYTHON_VENV) -m uvicorn backend.app:app --host $(BACKEND_HOST) --port $(BACKEND_PORT)

# ---------------------------------------------------------------------------
# Test / build
# ---------------------------------------------------------------------------

test:
ifeq ($(OS),Windows_NT)
	@$(PYTHON_VENV) -m pytest backend/tests/ -q
	@$(NPM) run test:unit
else
	@$(NPM) test
endif

build:
	@$(NPM) run build

bench-backend: install
	@$(PYTHON_VENV) scripts/benchmark_backend.py

bench-renderer: install
	@node scripts/benchmark_renderer.mjs

bench: bench-backend bench-renderer

experiment: install
	@$(PYTHON_VENV) scripts/run_experiment.py

# ---------------------------------------------------------------------------
# Clean
# ---------------------------------------------------------------------------

clean:
ifeq ($(OS),Windows_NT)
	$(PS) "Remove-Item -Recurse -Force dist,.pytest_cache -ErrorAction SilentlyContinue; Get-ChildItem -Recurse -Directory -Filter __pycache__ backend -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue"
else
	@rm -rf dist
	@rm -rf .pytest_cache
	@find backend -type d -name __pycache__ -prune -exec rm -rf {} +
	@find backend -type f -name '*.pyc' -delete
	@rm -rf archive/native-cpp/build
endif
