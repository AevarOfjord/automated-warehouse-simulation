# Phase 0 Baseline Audit

## Purpose

This document turns the Phase 0 baseline in [`11_AMAZON_STYLE_SYSTEM_ROADMAP.md`](./11_AMAZON_STYLE_SYSTEM_ROADMAP.md) into a code-backed audit of what the repository actually does today.

Use it for two things:

1. Confirm the real current-state before starting a later phase.
2. Avoid drifting requirements by tying claims to actual files and API surfaces.

## Current System Summary

The current repository is a local-first warehouse simulator with:

- a Python FastAPI backend as the simulation authority
- a browser-based React shell
- an imperative canvas renderer for motion and layout drawing
- a 10-robot fleet
- shared bottom-side truck docks
- rack storage, replenishment, delivery, and pickup task flow
- live dashboard metrics and event logging

It is not yet a fulfillment-operations simulator in the Amazon-style sense. It still operates as a package-flow simulator with pathfinding, rack storage, and dock interaction rather than a complete receive-stage-stow-pick-pack-ship workflow.

## Code Evidence Map

| Area | Current Behavior | Primary Files |
|------|------------------|---------------|
| API boundary | Backend exposes `/health`, `/frame`, `/dashboard`, `/reset`, `/pause`, `/resume`, `/speed` | `backend/app.py`, `backend/models.py` |
| Physical layout | Warehouse is `44x19` with 5 shared truck docks, 16 primary racks, 4 buffer racks, and 10 parking spots | `backend/simulation/layout.py` |
| Simulation core | One engine owns task generation, robot state, routing decisions, metrics, and snapshots | `backend/simulation/engine.py` |
| Routing | Prioritized planning with time-aware A* and multi-robot coordination | `backend/simulation/pathfinding.py` |
| Frontend runtime | Browser polls backend state through a dedicated store instead of React frame state | `src/simulation/createSimulationStore.js` |
| Renderer | Canvas rendering is imperative and RAF-driven | `src/renderers/createWarehouseRenderer.js` |
| App shell | React handles controls, metrics, rack status, and event log only | `src/App.jsx`, `src/app/createDashboardShellStore.js` |
| Verification | Backend tests, runtime checks, and benchmark harnesses exist | `backend/tests/test_backend.py`, `scripts/verify.mjs`, `scripts/benchmark_backend.py`, `scripts/benchmark_renderer.mjs` |

## Current Warehouse Model

### Physical Areas That Exist Today

| Area | Exists Today | Notes |
|------|--------------|-------|
| Shared truck docks | Yes | Five bottom-side docks with handoff and service cells. |
| Storage racks | Yes | Primary racks plus buffer racks. |
| Robot parking | Yes | Ten parking/home cells on the far right. |
| Receiving staging | No | Inbound packages appear directly in queue logic. |
| Stow stations | No | No station resource or service delay exists. |
| Pick stations | No | Pickups are fulfilled directly by robot task flow. |
| Pack stations | No | Packing is not modeled. |
| Shipping staging | No | Outbound flow goes to shared dock logic directly. |
| Charging area | No | No charger cells or charger queues exist. |
| Maintenance / exception area | No | No spatial fault isolation area exists. |

### Task and Inventory Flow That Exists Today

The current task model is:

1. Package appears as inbound inventory.
2. Engine decides whether to cross-dock, store, retrieve, or replenish.
3. Robot is assigned a task.
4. Robot travels to pickup cell, then to deposit cell.
5. Metrics and queue state update.

This means the current simulator already has:

- truck-facing inventory arrival and pickup demand
- robot transport
- rack storage
- replenishment
- live queue depth

It does not yet have:

- receiving inspection
- staging buffers
- station queues
- pick/pack handoff
- shipping staging
- order batching or SLA-aware order lifecycle

## Current Domain Objects

### Present in Code Today

| Concept | Current Representation | Notes |
|--------|------------------------|-------|
| Package | `PackageRecord` | Tracks item type, location, slot, robot, creation time. |
| Order request | `OrderRecord` | Only a simple outbound item request, not a real multi-line order. |
| Task | `TaskRecord` | Represents robot work units with pickup/deposit options and assignment state. |
| Robot | `RobotRecord` | Tracks cell, home, state, task, path, timers, and utilization fields. |
| Rack / slot | layout dicts + slot dicts | Storage objects are modeled, but inventory state is still coarse. |
| Dock | `truckDocks` layout metadata + `dock_modes` | Docks have geometry and live mode, but not service scheduling. |

### Missing but Explicitly Targeted by the Roadmap

- `Order`
- `OrderLine`
- `InventoryState`
- `Station`
- `Worker`
- `RobotHealth`
- `BatteryState`
- `ExceptionEvent`
- `DockAssignment`
- `ZonePolicy`

## Current API Snapshot Baseline

### `/frame`

The fast motion snapshot currently includes:

- `snapshotId`
- `generatedAtMs`
- `currentTick`
- `simulationSeconds`
- `dockModes`
- `robots`
- `inboundQueue`
- `outboundQueue`
- `primaryRacks`
- `bufferRacks`

### `/dashboard`

The slower operator snapshot currently includes:

- `warehouse`
- `dockModes`
- `primaryRacks`
- `bufferRacks`
- `inboundQueue`
- `outboundQueue`
- `waitingInbound`
- `waitingOutbound`
- `popularity`
- `metrics`
- `eventLog`

### Major Snapshot Gaps Relative To The Roadmap

- no station state
- no worker state
- no order lifecycle counts
- no dock occupancy timeline
- no queue age values
- no robot battery or health state
- no exception summaries
- no congestion heatmap or zone policy surface

## Capability Gaps By Phase

| Phase | Main Gap To Close | Why It Matters |
|------|--------------------|----------------|
| Phase 1 | Replace package-only task flow with workflow stages and station concepts | Without this, the sim cannot represent real warehouse operations. |
| Phase 2 | Add robot asset realism such as charging and faults | Without this, fleet behavior remains idealized and over-optimistic. |
| Phase 3 | Add traffic policy above route planning | Without this, congestion remains reactive rather than managed. |
| Phase 4 | Add adaptive storage logic | Without this, slotting and replenishment stay static and shallow. |
| Phase 5 | Add human workflow and mixed operations | Without this, pack/pick bottlenecks and safety tradeoffs are absent. |
| Phase 6 | Separate orchestration from physical simulation | Without this, the engine remains a single expanding control blob. |
| Phase 7 | Add operations-console analytics and scenario tools | Without this, performance changes remain hard to explain. |
| Phase 8 | Add reproducible scenario and policy platform features | Without this, the simulator remains a live demo rather than an experimentation platform. |

## Phase 1 Entry Conditions

Phase 1 should start from these assumptions:

- the backend remains the single simulation authority
- the browser remains a visualization and operator shell
- the current layout and renderer are adequate for starting workflow modeling
- new concepts should be added as domain models, not embedded as extra flags on `TaskRecord`
- Phase 1 should introduce station and order concepts without rewriting the renderer architecture

## Change-Control Rules For Later Phases

Before Phase 1 or later work is considered correct, it should answer these baseline questions:

1. Which capability gap from the roadmap is being closed?
2. Which current-state assumption in this baseline audit is being changed?
3. Which top-level metric from Phase 0 should improve or become measurable?
4. Which API or snapshot surface needs to evolve to expose the new behavior?

If a change cannot answer those questions, it is likely drifting away from the roadmap.
