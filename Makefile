SHELL := /bin/bash

PYTHON ?= python3
NPM ?= npm
VENV_DIR ?= .venv
HOST ?= 0.0.0.0
PORT ?= 5173
NATIVE_DIR ?= native
NATIVE_BUILD_DIR ?= $(NATIVE_DIR)/build

.PHONY: help install venv run run-app front back test build build-native run-native run-native-server clean

help:
	@echo "Available targets:"
	@echo "  make install  - create/update the Python venv and install/update Node dependencies only"
	@echo "  make venv     - create the Python venv and open a subshell with it activated"
	@echo "  make run      - build the native backend, then start the backend and frontend together"
	@echo "  make run-app  - start only the Vite frontend (expects the native backend to already be running)"
	@echo "  make front    - alias for make run-app"
	@echo "  make back     - alias for make run-native-server"
	@echo "  make test     - run the Vitest suite"
	@echo "  make build    - build the production bundle"
	@echo "  make build-native - configure and build the C++ simulation core"
	@echo "  make run-native   - run the C++ simulation core smoke executable"
	@echo "  make run-native-server - run the native C++ HTTP simulation server on port 8080"
	@echo "  make clean    - remove generated build artifacts only (dist and native/build)"

$(VENV_DIR)/bin/python:
	@command -v $(PYTHON) >/dev/null || { echo "Error: $(PYTHON) is required but was not found."; exit 1; }
	@echo "Creating virtual environment in $(VENV_DIR)"
	@$(PYTHON) -m venv $(VENV_DIR)

install: $(VENV_DIR)/bin/python
	@command -v node >/dev/null || { echo "Error: node is required but was not found."; exit 1; }
	@command -v $(NPM) >/dev/null || { echo "Error: $(NPM) is required but was not found."; exit 1; }
	@echo "Python virtual environment ready: $(VENV_DIR)"
	@echo "Installing/updating Node dependencies"
	@$(NPM) install --no-audit --no-fund

venv: $(VENV_DIR)/bin/python
	@echo "Opening a shell with $(VENV_DIR) activated. Exit that shell to return."
	@bash -ic 'source "$(VENV_DIR)/bin/activate" && exec bash -i'

run: build-native
	@test -d node_modules || { echo "Error: node_modules is missing. Run 'make install' first."; exit 1; }
	@echo "Starting native C++ simulation server and Vite frontend"
	@bash -lc 'set -euo pipefail; "$(NATIVE_BUILD_DIR)/warehouse_server" --port 8080 & server_pid=$$!; trap "kill $$server_pid" EXIT INT TERM; $(NPM) run dev -- --host $(HOST) --port $(PORT)'

run-app:
	@test -d node_modules || { echo "Error: node_modules is missing. Run 'make install' first."; exit 1; }
	@echo "Starting the Vite dev server on http://localhost:$(PORT)"
	@$(NPM) run dev -- --host $(HOST) --port $(PORT)

front: run-app

test: install build-native
	@$(NPM) test

build: install
	@$(NPM) run build

build-native:
	@command -v cmake >/dev/null || { echo "Error: cmake is required but was not found."; exit 1; }
	@echo "Configuring native C++ simulation core"
	@cmake -S $(NATIVE_DIR) -B $(NATIVE_BUILD_DIR)
	@echo "Building native C++ simulation core"
	@cmake --build $(NATIVE_BUILD_DIR)

run-native: build-native
	@echo "Running native C++ simulation core snapshot"
	@$(NATIVE_BUILD_DIR)/warehouse_core --ticks 5

run-native-server: build-native
	@echo "Starting native C++ simulation server on http://127.0.0.1:8080"
	@$(NATIVE_BUILD_DIR)/warehouse_server --port 8080

back: run-native-server

clean:
	@rm -rf dist
	@rm -rf $(NATIVE_BUILD_DIR)
