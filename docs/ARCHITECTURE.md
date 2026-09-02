# Architecture

This document describes how the Automated Warehouse codebase is structured and how a simulation tick flows through the system. It is the navigation map for contributors and reviewers.

## Runtime split

The **Python backend is the only simulation authority**. The browser is a rendering and control shell.

```
Browser (React + Canvas)                    Python (FastAPI)
─────────────────────────                   ────────────────
createSimulationStore                       backend.api.app
  polls GET /frame  (~100 ms)                 lifespan → to_thread tick runner
  polls GET /dashboard (~1.5 s)               WarehouseSimulation.step_raw (budgeted)
  polls GET /health (~2 s)                  WarehouseSimulation
createWarehouseRenderer                       ├─ layout geometry (layout.py)
  RAF interpolation + draw                    ├─ domain records (records.py)
OperationsConsole / panels                    ├─ tick loop (engine.py)
Studio ROI wizard                             └─ WarehouseControlSystem
                                                (orchestration/*)
```

Simulation state is never owned by React. The store applies ordered snapshots from the API and keeps a short replay buffer for the operations console.

## Package map

| Package | Responsibility |
|---------|----------------|
| `backend/simulation/` | Physical/operational sim: layout, packages, robots, conveyors, tick loop |
| `backend/orchestration/` | WCS services: task intake, dispatch, traffic, charging, recovery, stations |
| `backend/domain/` | HTTP/API Pydantic models, scenario catalog, policy bundles |
| `backend/api/` | FastAPI routes and app lifespan |
| `backend/integration/` | Studio ROI: facility config, robot recommender, cost projection |
| `backend/analytics/` | Headless benchmarks and experiment artifacts |
| `src/simulation/` | Frontend polling store and static bootstrap warehouse |
| `src/renderers/` | Imperative canvas renderer |
| `src/components/` | Operator UI panels |
| `src/studio/` | ROI wizard UI |
| `config/` | Scenario and policy JSON catalogs |
| `Plan/` | Product roadmap and historical phase docs |

### Layout contract

- **Canonical geometry** lives in `backend/simulation/layout.py` (`GRID_WIDTH`/`HEIGHT`, docks, bins, conveyors, racks, charge cells).
- Frontend `createStaticWarehouse()` (or extracted static bootstrap) is a **bootstrap placeholder** until the first `/dashboard` response arrives. It must stay aligned with `layout.py`, not invent a second layout truth.
- Navigability is built by `build_navigability_grid()` in `layout.py`.

Current baseline layout: **36 × 27** grid, **18 racks**, **12 robots**, **2 receiving + 2 shipping docks**, **18 inbound bins**, outbound placement band at **col 34, rows 0–16**.

## Tick loop

Public entry points:

- `WarehouseSimulation.step(ticks)` — respects pause and speed multiplier  
- `WarehouseSimulation.step_raw(ticks)` — headless/pre-run; no pause/speed  

Each raw tick (`_simulation_step`) roughly:

1. Advance clock; decay congestion heat; update robot energy/health  
2. Seed shift schedule; activate inbound trucks and shipping waves  
3. `control_system.update_predictive_flow()`  
4. Advance **inbound** and **outbound** conveyor/placement flow  
5. `control_system.pre_motion_step()` (task generation, dispatch, charge policy, etc.)  
6. `advance_robots()` — motion and pickup/deposit actions  
7. `control_system.post_motion_step()`  
8. `control_system.maybe_replan()` — single replan pass after motion  
9. Periodic metrics history and task pruning  

The control system is attached at reset: `WarehouseControlSystem.attach(simulation)`.

## Snapshots and API

| Endpoint family | Purpose |
|-----------------|---------|
| `/health`, `/frame`, `/dashboard` | Live operator surface |
| `/reset`, `/pause`, `/resume`, `/speed`, `/policy` | Control |
| `/scenarios`, `/compare`, `/experiment` | Deterministic ops analytics |
| `/orchestration/snapshot` | WCS-centric contract (AnyLogic-oriented) |
| `/prerun`, `/prerun/frames` | Headless warm-start + replay payload |
| `/studio/*` | ROI analysis (separate product surface) |

`frame_snapshot` is lightweight (robots, queues, flows).  
`dashboard_snapshot` includes warehouse static structure, stations, metrics, control summary.

## Orchestration layer

`WarehouseControlSystem` composes swappable services:

- Inventory truth  
- Predictive flow control  
- Task generation  
- Fleet dispatch (workload + dispatcher + charge + recovery)  
- Traffic management / planner manager  
- Station scheduling  
- Exception handling  

Strategies are selected from policy bundles (`backend/domain/policies.py` + `config/policies/catalog.json`).

## Frontend data path

1. Store polls backend; rejects stale `snapshotId` frames  
2. Dashboard shell store subscribes coarsely so React does not re-render every frame  
3. Renderer interpolates robot/package positions between snapshots on RAF  
4. Replay/pre-run modes reuse the same frame buffer with optional faster step timing  

## Explicit non-goals (current)

- ROS / real robot hardware adapters as a runtime dependency  
- Multi-tenant auth and cloud SaaS packaging  
- AnyLogic production adapter (architecture sketched in `docs/anylogic-integration-architecture.md`)  
- Rewriting the simulator in another language  

## Modularization direction

`WarehouseSimulation` remains the **façade** for API and tests. Large internals are extracted incrementally (strangler pattern) into modules such as:

- `records.py` — domain dataclasses  
- `snapshots.py` — frame/dashboard/health builders  
- `inbound_flow.py` / `outbound_flow.py` — conveyor and dock flow  
- `robot_runtime.py` — motion tick helpers (planned)  

API routes are split under `backend/api/`:

- `state.py` — process-global simulation + prerun state  
- `routes_sim.py` — health/frame/dashboard/control/compare  
- `routes_studio.py` — ROI studio  
- `routes_prerun.py` — headless warm-start  
- `app.py` — middleware, lifespan, router include  

Frontend bootstrap layout lives in `src/simulation/staticWarehouse.js` (must match `layout.py`).

Backend tests are thematic modules under `backend/tests/` with shared `sim_test_harness.py` and `factories.py`.

See `docs/superpowers/plans/2026-07-09-senior-codebase-quality.md` and `docs/ENGINEERING_STANDARDS.md`.
