SHELL := /bin/bash

PYTHON ?= python3
NPM ?= npm
VENV_DIR ?= .venv
HOST ?= 0.0.0.0
PORT ?= 5173

.PHONY: help install venv run test build clean

help:
	@echo "Available targets:"
	@echo "  make install  - create/update the Python venv and install/update Node dependencies"
	@echo "  make venv     - create the Python venv and open a subshell with it activated"
	@echo "  make run      - install dependencies if needed and start the Vite dev server"
	@echo "  make test     - run the Vitest suite"
	@echo "  make build    - build the production bundle"
	@echo "  make clean    - remove generated artifacts"

$(VENV_DIR)/bin/python:
	@command -v $(PYTHON) >/dev/null || { echo "Error: $(PYTHON) is required but was not found."; exit 1; }
	@echo "Creating virtual environment in $(VENV_DIR)"
	@$(PYTHON) -m venv $(VENV_DIR)

install: $(VENV_DIR)/bin/python
	@command -v node >/dev/null || { echo "Error: node is required but was not found."; exit 1; }
	@command -v $(NPM) >/dev/null || { echo "Error: $(NPM) is required but was not found."; exit 1; }
	@echo "Python virtual environment ready: $(VENV_DIR)"
	@echo "Installing/updating Node dependencies"
	@$(NPM) install

venv: $(VENV_DIR)/bin/python
	@echo "Opening a shell with $(VENV_DIR) activated. Exit that shell to return."
	@bash -ic 'source "$(VENV_DIR)/bin/activate" && exec bash -i'

run: install
	@echo "Starting the Vite dev server on http://localhost:$(PORT)"
	@$(NPM) run dev -- --host $(HOST) --port $(PORT)

test: install
	@$(NPM) test

build: install
	@$(NPM) run build

clean:
	@rm -rf dist
