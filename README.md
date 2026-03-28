# Automated Warehouse

Local-first warehouse simulation with a React/Vite frontend and a native C++ HTTP backend. The browser is now a rendering shell only; simulation state, task flow, robot behavior, storage decisions, and planning all run in the native service under `native/`.

## Architecture

- `native/src/warehouse_core.cpp`
  Native simulation engine: warehouse layout, stock seeding, inbound/outbound event flow, task generation, robot state progression, replenishment logic, A*, CBS, metrics, and JSON snapshot generation.
- `native/src/server_main.cpp`
  Small HTTP server exposing `/health`, `/snapshot`, `/step`, `/reset`, `/pause`, `/resume`, and `/speed`.
- `src/adapters/cppSimulationRuntime.js`
  HTTP-backed runtime adapter used by the React app.
- `src/components/*`
  Canvas renderer, controls, metrics, rack status, and event log.
- `src/utils/colors.js`, `src/utils/geometry.js`
  Frontend-only rendering helpers.
- `Plan/`
  Original design documents retained as reference.

`native/build/` is disposable generated output and is ignored by git.

## Local Workflow

`make clean`

- removes generated artifacts only:
  - `dist/`
  - `native/build/`
- does not remove `.venv/` or source files

`make install`

- creates `.venv/` if missing
- installs or updates Node dependencies
- does not start the app

`make run`

- builds the native backend
- requires frontend dependencies to already exist
- starts the native backend and frontend together

Install dependencies first:

```bash
make install
```

Run the complete app locally:

```bash
make run
```

That target:

1. builds the native backend
2. starts `warehouse_server` on `http://127.0.0.1:8080`
3. starts the Vite frontend on `http://localhost:5173`

If you already have the native backend running and only want the frontend:

```bash
make run-app
```

Short aliases are also available:

```bash
make back   # native C++ backend only
make front  # frontend only
```

## Native Commands

```bash
make build-native       # configure and build the C++ backend
make run-native         # print a JSON snapshot from the native core
make run-native-server  # run the native HTTP service on port 8080
```

## Verification

Run frontend/runtime tests plus native build verification:

```bash
make test
```

Build the production frontend bundle:

```bash
make build
```

The production build is generated with a lightweight `esbuild` pipeline. React, React DOM, and Recharts are externalized through an import map so the bundle stays deterministic while the app continues to rely on the local native backend.

Clean generated artifacts:

```bash
make clean
```

## HTTP API

- `GET /health`
- `GET /snapshot`
- `GET /snapshot?step=N`
- `GET /step?ticks=N`
- `GET /reset`
- `GET /pause`
- `GET /resume`
- `GET /speed?value=X`

All control endpoints return the current full simulation snapshot so the frontend can stay stateless aside from cached frame/dashboard copies.

## Notes

- GitHub Pages deployment is no longer the primary target. The intended deployment model is local frontend + local native backend.
- The JavaScript simulation engine has been removed from the active app path. The frontend should not import anything from `src/simulation/`.
