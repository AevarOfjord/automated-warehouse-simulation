# Automated Warehouse Simulation

**Server-authoritative warehouse control system + operator console** — a mixed human/robot fulfillment simulator with multi-robot traffic, swappable policies, deterministic experiments, and an automation ROI studio.

| | |
|---|---|
| **Stack** | Python 3.11 · FastAPI · React 18 · Vite · Canvas · pytest · GitHub Actions |
| **Scale** | 36×27 grid · 12 AMRs · 8 workers · 18 racks · full receive→ship flow |
| **Repo** | [github.com/AevarOfjord/automated-warehouse-simulation](https://github.com/AevarOfjord/automated-warehouse-simulation) |

**90-second click path:** corridor tint → arcade steal → influence tree → pause badge → policy A/B. Script and still of the tree: [docs/SHOWCASE.md](docs/SHOWCASE.md) · [docs/assets/influence-tree.svg](docs/assets/influence-tree.svg).

```
Truck → receive/scan → bins → stow → racks → pick/pack → outbound → ship
         (+ charge, maintenance, exceptions, replenishment)
```

### What I built (portfolio highlights)

- **Python simulation authority** with a thin React shell — browser never owns sim truth; frame/dashboard polling + RAF canvas rendering  
- **WCS-style orchestration** — inventory truth, task generation, fleet dispatch, traffic, station scheduling, exception handling  
- **Multi-robot operations** — roles (inbound/flex/outbound), battery/charging, blockage recovery, choke points, rolling-horizon planner  
- **Ops tooling** — scenario presets, seeded policy A/B compare (metrics + static frames), replay/pre-run, influence tree, robot diagnostics  
- **Studio ROI product** — facility + schedule in → robot count, payback, cost-per-order (manual vs automated)  
- **Engineering hygiene** — 176 backend + 19 frontend tests, CI, modular extract of flows/API/docs ([architecture](docs/ARCHITECTURE.md))


---

## Quick start (Windows)

`make` on Windows often fails because older Makefiles assumed Linux paths (`.venv/bin/python`, bash, `lsof`). This repo supports Windows, but the **reliable** path is PowerShell:

```powershell
# once (if deps missing)
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
npm install

# every time — backend :8000 + frontend :5173
.\run.ps1
```

Open **http://localhost:5173/Automated-Warehouse/**

**Arcade:** click a robot on the canvas, then WASD or click an adjacent cell. Esc releases it back to WCS. Corridor ownership is tinted on the floor and listed on `GET /frame` as `corridors`. The live viewer stays smooth because sim ticks run off the API event loop. Details: [docs/ARCADE_AND_CORRIDORS.md](docs/ARCADE_AND_CORRIDORS.md).

Optional with Make (requires GNU Make; now Windows-aware):

```powershell
make install
make run          # delegates to run.ps1 on Windows
make back         # backend only
make front        # frontend only
make test
```

macOS / Linux: `make install` then `make run`.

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

One-way transfer lanes, choke-point reservations, **exclusive corridor tokens (N=1 on transfer aisles)**, dock approach control, dynamic congestion cell cost. Rolling-horizon planner with active native C++ extension and Python fallback. Persistent congestion heatmap. See [docs/ARCADE_AND_CORRIDORS.md](docs/ARCADE_AND_CORRIDORS.md).

### Arcade take-over

Click a robot (or `POST /robots/{id}/take`) and drive it with WASD / click-to-adjacent cell. Release returns it to the WCS. FastAPI is the only motion authority.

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

## More commands

```bash
make install       # create .venv, install Python + Node deps
make run           # FastAPI :8000 + Vite :5173
make back          # backend only
make front         # frontend only (backend must be running)
make test          # pytest + frontend unit tests
make bench         # structured JSON benchmark reports
make experiment    # persistent run artifact
```

---

## HTTP API

| Route | Description |
|---|---|
| `GET /health` | Paused state, speed, current tick |
| `GET /frame` | Robot positions, rack stock, queue snapshots |
| `GET /dashboard` | Full operational dashboard, including typed `influences[]` |
| `GET /orchestration/snapshot` | WCS control state |
| `GET /reset?scenario&seed&policy` | Reset with config |
| `GET /pause` / `/resume` | Simulation control |
| `GET /speed?value` | Live speed multiplier (0.5×–4×; use pre-run for fast-forward) |
| `GET /policy?value` | Swap active dispatch/slotting/traffic policy |
| `GET /scenarios` | Scenario and policy catalog |
| `GET /compare?...` | Before/after policy benchmark (identical seed) |
| `GET /experiment?...` | Structured run artifact |
| `POST /studio/validate` | Pre-flight check for a facility config |
| `POST /studio/analyze` | Full ROI analysis (manual vs. automated) |
| `POST /studio/recommend` | Fast robot-count estimate |
| `POST /robots/{id}/take` | Arcade take-over (one robot) |
| `POST /robots/{id}/command` | WASD / adjacent-cell drive command |
| `POST /robots/{id}/release` | Return the robot to WCS |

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
  api/                      FastAPI app + routers (sim, studio, prerun)
  simulation/
    engine.py               WarehouseSimulation façade + tick loop
    layout.py               Canonical geometry
    records.py              Domain dataclasses
    inbound_flow.py / outbound_flow.py
    snapshots.py            Frame/dashboard builders
    pathfinding.py / planner.py
  orchestration/            WCS services
  domain/                   API models, scenarios, policies
  analytics/ / integration/ Benchmarks + Studio ROI
src/
  simulation/               Polling store + staticWarehouse bootstrap
  renderers/                Canvas renderer
  components/               Operator panels
  studio/                   ROI wizard
docs/
  ARCHITECTURE.md  ENGINEERING_STANDARDS.md  SHOWCASE.md
```
