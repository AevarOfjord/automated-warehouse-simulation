# Automated Warehouse Simulation

A production-grade fulfillment center simulator built with a Python FastAPI backend and a React + Canvas operator dashboard. The system models a mixed human + robot warehouse across the full inbound-to-ship workflow — receiving, stow, pick, pack, shipping — with a 12-robot fleet, 8 worker entities, adaptive storage intelligence, and an explicit Warehouse Control System (WCS) orchestration layer.

All eight planned system phases are complete.

> **Add a screenshot or GIF here before publishing.**  
> Run `make run`, open the app, and capture the canvas + operations console.

---

## What it models

### End-to-end fulfillment workflow

```
Truck arrives → receiving conveyor → scan/label gate → pick bins
  → stow station → storage racks
  → pick order → pick station → pack station
  → outbound conveyor → shipping dock → truck pickup
```

Replenishment, exception handling, charging, and maintenance run continuously alongside the main flow.

### Warehouse layout (36 × 27 grid)

- **18 storage racks** — 3 levels × 6 racks, 5 slots each, `reserve` location class
- **2 receiving docks + 2 shipping docks** — shared truck-facing bays at the bottom edge
- **Inbound flow** — straight conveyor → scan gate → label gate → loop conveyor → 18 pick bins
- **Outbound flow** — placement column → outbound conveyor → checkout gate → shipping workers
- **Charging** — 12 dedicated home/charge cells in three vertical stacks
- **Maintenance** — 2-spot isolation bay adjacent to charging

### Fleet — 12 robots

Explicit health and battery state. Fault classes: `ok`, `low_battery`, `charging`, `blocked`, `degraded`, `offline`, `maintenance`, `stuck`. Charger queueing and automatic fault recovery. Payload-dependent movement cost, turn penalty, slow-zone penalty.

### Workers — 8 human entities

Assigned to receiving and shipping stations. Labor availability limits throughput. Worker-priority safety rules, shared-area restrictions, and manual exception routing modeled.

### Storage intelligence

Adaptive slotting policy driven by demand velocity, replenishment pressure, station distance, congestion cost, and co-demand affinity. Stockout-risk prediction. Replenishment forecasting. Storage policy refreshes on a slow cadence and is exposed in the dashboard.

### Traffic management

One-way transfer lanes, choke-point reservations, dock approach control, dynamic congestion cell cost. Rolling-horizon planner with active native C++ extension and Python fallback. Persistent congestion heatmap.

### Warehouse Control System (WCS)

Six swappable orchestration services:

| Service | Responsibility |
|---|---|
| Inventory truth | Canonical package state |
| Task generation | Create and queue work items |
| Fleet dispatch | Assign tasks to robots |
| Traffic management | Route reservation and congestion |
| Station scheduling | Worker/station coordination |
| Exception handling | Manual exception routing and recovery |

Control state is exposed at `GET /orchestration/snapshot` as a structured contract suitable for bridging to external simulators.

### Analytics and operations console

- **Replay** with timeline scrub and playback
- **Seeded scenario presets** (normal day, inbound surge, outbound cutoff rush, replenishment starvation, blocked aisle, charger congestion, station slowdown, mixed exception burst)
- **Before/after policy comparison** — identical seeds, swappable policies
- **Dock and station performance** dashboards
- **Throughput by workflow stage**, exception counts, queue ages

### Reproducible experiments

Deterministic scenario catalog (`config/scenarios/catalog.json`) and policy bundles (`config/policies/catalog.json`). Structured run artifacts persisted to `artifacts/runs/` via `GET /experiment`. Benchmark harnesses for backend tick throughput and renderer frame budget.

---

## Studio — Automation ROI Calculator

A separate tool for evaluating whether a warehouse should automate. Given a facility configuration and shift schedule, Studio runs parallel manual-baseline and automated simulations and returns:

- recommended robot count
- projected ROI and payback period
- cost-per-order comparison (manual vs. automated)
- on-time completion rate comparison
- dock utilization and worker bottleneck deltas

Available as a multi-step web wizard (`demo.html`) or directly via the API (`POST /studio/analyze`).

---

## Architecture

```
Python FastAPI backend              Browser React shell
──────────────────────              ───────────────────
WarehouseSimulation                 createSimulationStore
  └─ WarehouseControlSystem           polls /frame      (100 ms)
       inventory_truth                polls /dashboard  (1.5 s)
       task_generation                polls /health     (2 s)
       fleet_dispatch               createWarehouseRenderer
       traffic_management             imperative RAF canvas loop
       station_scheduling           React panels
       exception_handling             OperationsConsole + replay
  └─ RollingHorizonPlanner            MetricsPanel
       native C++ extension           RobotDiagnosticsPanel
       Python fallback                RackStatusGrid + EventLog
```

The Python backend is the only simulation authority. The browser is a rendering and control shell — simulation state never lives in the frontend.

**Deeper map:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (tick loop, package boundaries, layout contract).  
**How we change code:** [docs/ENGINEERING_STANDARDS.md](docs/ENGINEERING_STANDARDS.md).

---

## Getting started

**Requires:** Python 3.11+, Node 20+

```bash
make install   # create .venv, install Python + Node deps
make run       # start FastAPI on :8000 + Vite on :5173
```

Open `http://localhost:5173/Automated-Warehouse/`

```bash
make back          # Python backend only
make front         # frontend only (needs backend running)
make test          # backend (pytest) + frontend (node --test) tests
make bench         # structured JSON benchmark reports
make experiment    # generate a persistent run artifact
```

---

## HTTP API

| Route | Description |
|---|---|
| `GET /health` | Paused state, speed, current tick |
| `GET /frame` | Robot positions, rack stock, queue snapshots |
| `GET /dashboard` | Full operational dashboard |
| `GET /orchestration/snapshot` | WCS control state |
| `GET /reset?scenario&seed&policy` | Reset with config |
| `GET /pause` / `/resume` | Simulation control |
| `GET /speed?value` | Speed multiplier (0.5×–20×) |
| `GET /policy?value` | Swap active dispatch/slotting/traffic policy |
| `GET /scenarios` | Scenario and policy catalog |
| `GET /compare?...` | Before/after policy benchmark (identical seed) |
| `GET /experiment?...` | Structured run artifact |
| `POST /studio/validate` | Pre-flight check for a facility config |
| `POST /studio/analyze` | Full ROI analysis (manual vs. automated) |
| `POST /studio/recommend` | Fast robot-count estimate |

---

## Tech stack

| Layer | Technology |
|---|---|
| Simulation engine | Python 3.11, FastAPI, uvicorn |
| Path planner | Rolling-horizon CBS; native C++ extension (Python fallback) |
| Frontend framework | React 18, Vite |
| Rendering | HTML5 Canvas, imperative RAF loop |
| UI components | Mantine |
| Tests | pytest (backend), Node built-in test runner (frontend) |
| CI | GitHub Actions |

---

## Project structure

```
backend/
  api/app.py                FastAPI routes
  simulation/
    engine.py               WarehouseSimulation — main tick loop
    layout.py               Grid, racks, conveyors, docks, zones
    pathfinding.py          Time-aware A* and prioritized multi-robot planning
    planner.py              Rolling-horizon planner interface
  orchestration/            WCS services (dispatch, traffic, charging, recovery, …)
  domain/                   Pydantic response models, policy bundles, scenario catalog
  analytics/                Benchmark harnesses and experiment artifacts
  integration/              Studio: ROI calculator, robot recommender, facility config
config/
  scenarios/catalog.json    Seeded scenario definitions
  policies/catalog.json     Policy bundle definitions (dispatch, slotting, traffic, …)
src/
  simulation/createSimulationStore.js     Polling store, replay history, control actions
  renderers/createWarehouseRenderer.js    Imperative two-layer canvas renderer
  app/createDashboardShellStore.js        Coarse React subscription adapter
  components/                             Operator dashboard panels
  studio/                                 ROI calculator wizard
scripts/
  benchmark_backend.py      Headless tick-throughput benchmark
  benchmark_renderer.mjs    Renderer frame-budget benchmark
  run_experiment.py         Persistent run artifact export
```
