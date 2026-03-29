# Automated Warehouse

Local-first warehouse simulation with a React/Vite frontend and a Python FastAPI backend. The browser is now a rendering shell only; simulation state, task flow, robot behavior, storage decisions, and planning run in the Python service under `backend/`.

## Architecture

- `backend/app.py`
  FastAPI entrypoint exposing `/health`, `/frame`, `/dashboard`, `/reset`, `/pause`, `/resume`, and `/speed`.
- `backend/simulation/engine.py`
  Python simulation engine: warehouse layout, stock seeding, inbound/outbound event flow, task generation, robot state progression, replenishment logic, routing, metrics, and snapshot generation.
- `backend/simulation/pathfinding.py`
  Time-aware A* and prioritized multi-robot planning helpers.
- `backend/models.py`
  Typed FastAPI response models for frame, dashboard, and health contracts.
- `src/adapters/pythonSimulationRuntime.js`
  HTTP-backed runtime adapter used by the React app.
- `src/components/*`
  Canvas renderer, controls, metrics, rack status, and event log.
- `src/utils/colors.js`, `src/utils/geometry.js`
  Frontend-only rendering helpers.
- `Plan/`
  Original design documents retained as reference.
- `archive/native-cpp/`
  Archived C++ backend kept as reference only. It is no longer part of the active workflow.

`archive/native-cpp/build/` is disposable generated output and is ignored by git.

## Local Workflow

`make clean`

- removes generated artifacts only:
  - `dist/`
  - `archive/native-cpp/build/`
  - Python cache and pytest artifacts
- does not remove `.venv/` or source files

`make install`

- creates `.venv/` if missing
- installs or updates Python backend dependencies
- installs or updates Node dependencies
- does not start the app

`make run`

- requires dependencies to already exist
- starts the Python backend and frontend together

Install dependencies first:

```bash
make install
```

Run the complete app locally:

```bash
make run
```

That target:

1. starts the FastAPI backend on `http://127.0.0.1:8000`
2. starts the Vite frontend on `http://localhost:5173/Automated-Warehouse/`

If you already have the backend running and only want the frontend:

```bash
make run-app
```

Short aliases are also available:

```bash
make back   # Python FastAPI backend only
make front  # frontend only
```

## Verification

Run backend/runtime verification:

```bash
make test
```

Build the production frontend bundle:

```bash
make build
```

The production build is generated with a lightweight `esbuild` pipeline. React, React DOM, and Recharts are currently externalized through an import map for the frontend bundle.

Clean generated artifacts:

```bash
make clean
```

## HTTP API

- `GET /health`
- `GET /frame`
- `GET /frame?step=N`
- `GET /dashboard`
- `GET /reset`
- `GET /pause`
- `GET /resume`
- `GET /speed?value=X`

The frontend polls `frame` frequently for canvas motion and `dashboard` more slowly for metrics, rack status, and event history.

## Notes

- GitHub Pages deployment is no longer the primary target. The intended deployment model is local frontend + local Python backend.
- The JavaScript simulation engine has been removed from the active app path. The frontend should not import anything from `src/simulation/`.
- The archived C++ backend is kept under `archive/native-cpp/` as reference only and is not part of `make run`, `make back`, or the active frontend adapter.
