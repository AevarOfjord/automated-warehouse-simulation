# Automated Warehouse

Local-first warehouse simulation with a React/Vite frontend and a Python FastAPI backend. The browser is now a rendering shell only; simulation state, task flow, robot behavior, storage decisions, and planning run in the Python service under `backend/`.

The repo is now being prepared for an AnyLogic-based future where:

- AnyLogic owns the facility simulation
- this backend owns the orchestration/control brain
- the current browser warehouse is preserved as a legacy demo surface under `legacy/visual-warehouse/`

## Architecture

- `backend/app.py`
  FastAPI entrypoint exposing `/health`, `/frame`, `/dashboard`, `/reset`, `/pause`, `/resume`, and `/speed`.
- `backend/benchmarking.py`
  Headless simulation benchmark harness for fixed-seed snapshot, planning, and tick-throughput measurements.
- `backend/experiments.py`
  Structured run-artifact builder for deterministic scenario and policy experiments.
- `backend/simulation/engine.py`
  Python simulation engine: current warehouse layout, truck-dock task flow, stock seeding, pickup/delivery generation, replenishment logic, routing, metrics, and snapshot generation.
- `backend/simulation/pathfinding.py`
  Time-aware A* and prioritized multi-robot planning helpers.
- `backend/models.py`
  Typed FastAPI response models for frame, dashboard, and health contracts.
- `backend/orchestration/adapter.py`
  AnyLogic-facing orchestration snapshot adapter over the current simulation state.
- `src/simulation/createSimulationStore.js`
  Active frontend runtime store: polling, command proxying, snapshot ordering, and subscription boundaries.
- `src/renderers/createWarehouseRenderer.js`
  Imperative two-layer canvas renderer with RAF-driven interpolation and dev-only render stats.
- `src/app/createDashboardShellStore.js`
  Coarse dashboard/status subscription adapter so React does not rerender on every simulation frame.
- `src/components/*`
  React shell components: controls, canvas mount, metrics, rack status, and event log.
- `src/adapters/*.js`
  Thin compatibility shims that now forward to the store-based runtime.
- `src/utils/colors.js`, `src/utils/geometry.js`
  Frontend-only rendering helpers.
- `scripts/benchmark_backend.py`, `scripts/benchmark_renderer.mjs`, `scripts/run_experiment.py`
  Structured JSON benchmark and experiment entrypoints for backend measurement, renderer measurement, and persistent run-artifact export.
- `Plan/`
  Planning documents, with legacy docs archived under `Plan/legacy/`. `Plan/11_AMAZON_STYLE_SYSTEM_ROADMAP.md` is the current master roadmap for evolving the simulator toward an Amazon-style mixed human + robot operations system.
- `archive/native-cpp/`
  Archived C++ backend kept as reference only. It is no longer part of the active workflow.
- `legacy/visual-warehouse/`
  Manifest and preservation notes for the current browser-based visual warehouse shell.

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

Run structured benchmark reports:

```bash
make bench
```

Or run them individually:

```bash
make bench-backend
make bench-renderer
```

Generate a persistent experiment artifact:

```bash
make experiment
```

Build the production frontend bundle:

```bash
make build
```

The production build is generated with a lightweight `esbuild` pipeline for the current React frontend.

Clean generated artifacts:

```bash
make clean
```

## HTTP API

- `GET /health`
- `GET /frame`
- `GET /frame?step=N`
- `GET /dashboard`
- `GET /orchestration/snapshot`
- `GET /reset`
- `GET /pause`
- `GET /resume`
- `GET /speed?value=X`
- `GET /scenarios`
- `GET /compare`
- `GET /policy?value=X`
- `GET /experiment`

The frontend polls `frame` frequently for canvas motion and `dashboard` more slowly for metrics, rack status, and event history.

`/orchestration/snapshot` is the new control-centric contract intended to become the bridge to external simulators such as AnyLogic.

## Notes

- GitHub Pages deployment is no longer the primary target. The intended deployment model is local frontend + local Python backend.
- `src/simulation/` is the active browser runtime boundary. React should subscribe only to coarse shell state; frame-by-frame motion belongs in the imperative renderer.
- The active warehouse layout is the current demo facility configuration. Treat it as a legacy simulation surface rather than the long-term production architecture.
- The next architecture decision gate is benchmark-driven: stay on 2D canvas while average renderer draw time remains comfortably below the frame budget and dropped-frame ratio stays low; move to WebGL only if the synthetic renderer benchmark shows the renderer is the real bottleneck.
- The archived C++ backend is kept under `archive/native-cpp/` as reference only and is not part of `make run`, `make back`, or the active frontend adapter.
