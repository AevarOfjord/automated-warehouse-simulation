# Amazon-Style Warehouse System Roadmap

## Purpose

This document is the master build roadmap for evolving this repository from a fleet/pathfinding simulator into a mixed human + robot warehouse operations simulator similar in spirit to an Amazon fulfillment system.

It supersedes the original browser-only planning set as the primary forward-looking reference. Older files in `Plan/legacy/` remain useful as historical subsystem notes, but new work should be organized against the phases in this roadmap.

## Product Direction

- Optimize for operations realism first, visual polish second.
- Treat the current Python backend + browser renderer architecture as the active baseline.
- Build toward a mixed human + robot warehouse model, not a pure AMR toy demo.
- Keep the simulation explainable: every task, queue, dock mode, robot state, and exception should be inspectable.
- Prefer phased evolution over rewrite-first architecture churn.

## Phase Status

| Phase | Status | Notes |
|------|--------|-------|
| Phase 0: Product Definition and System Baseline | Complete | Baseline freeze, audit, metric dictionary, and Phase 1 entry checklist are in place. |
| Phase 1: Warehouse Operating Model | Complete | Orders, inventory state, receiving/stow/pick/pack/shipping stations, queue ages, and ship-ready workflow are implemented. |
| Phase 2: Fleet and Robot Realism | Complete | Battery, charging, health/fault states, recovery, and fleet-health metrics are implemented. |
| Phase 3: Traffic, Coordination, and Congestion Control | Complete | One-way aisles, choke-point reservations, dock approach control, dynamic congestion cost, congestion analytics, and a rolling-horizon planner subsystem with active native C++ execution and Python fallback are implemented. |
| Phase 4: Storage Intelligence and Inventory Optimization | Complete | Location classes, adaptive slotting, replenishment forecasting, stockout prediction, and storage-policy metrics are implemented. |
| Phase 5: Human Workflow and Mixed Operations | Complete | Worker entities, labor-aware station processing, manual exceptions, pack delays, shared-area restrictions, worker-priority crossings, and safety/labor metrics are implemented. |
| Phase 6: Warehouse Control System Layer | Complete | Inventory truth, task generation, fleet dispatch, traffic management, station scheduling, and exception handling now run through an explicit swappable control layer with control-state snapshots. |
| Phase 7: Analytics, Operations UI, and Scenario Tools | Complete | The dashboard now includes an operations console with replay, timeline scrub, seeded scenario presets, seeded policy comparison, dock/station analytics, and scenario benchmarking support. |
| Phase 8: Production-Grade Simulation Platform | Complete | Deterministic scenario and policy catalogs, persistent experiment artifacts, structured benchmark exports, and policy plug-in metadata are implemented. |

## Current Baseline

The current system already provides:

- Python FastAPI simulation authority
- browser-based React shell with imperative canvas renderer
- 12-robot fleet simulation on a 36×27 layout (2 receiving + 2 shipping docks)
- rolling-horizon planner subsystem with an in-process native C++ adapter and Python fallback
- collision-free multi-robot routing
- dynamic dock mode exclusivity
- storage racks, replenishment, live queue/task flow, and explicit location classes
- adaptive slotting based on demand, congestion, replenishment pressure, and co-demand affinity
- stockout-risk and storage-policy summaries in the dashboard
- worker entities assigned to receiving, stow, pick, pack, shipping, and exception stations
- worker-priority crossings, slow zones, and shared-area safety restrictions
- labor-aware station flow with pack delays, manual exception routing, and exception-station recovery
- explicit warehouse control-system services for inventory truth, task generation, fleet dispatch, traffic management, station scheduling, and exception handling
- swappable control-layer architecture with zone policies, station queue state, dock occupancy state, and control-summary snapshots
- operations console tooling with replay, timeline scrub, scenario presets, policy comparison, dock utilization, and station performance analytics
- seeded scenario catalog and backend comparison routes for before/after policy evaluation
- worker, safety, and exception summaries in the dashboard and live frame snapshots
- runtime metrics, event log, and benchmark harnesses

The current system does **not** yet provide:

- real hardware adapters or ROS integration as an active runtime dependency
- native desktop tooling as a required operator surface

## Phase 0 Baseline Freeze

Phase 0 exists to remove ambiguity before implementation expands. The sections below are the frozen baseline that later phases should reference and update deliberately instead of drifting informally.

### Target Operating Model

The target warehouse is a mixed human + robot fulfillment operation with these persistent areas and responsibilities:

| Area | Purpose | Primary Actors | Notes |
|------|---------|----------------|-------|
| Shared truck docks | Truck-facing unload/load interface for receiving and shipping | trucks, robots | A dock can switch roles over time, but only serves one mode at a time. |
| Receiving staging | Temporary post-unload holding and inspection area | workers, robots | New inventory should not teleport directly into storage. |
| Stow stations | Handoff point where inventory is prepared for storage assignment | workers, robots | Phase 1 should introduce dwell time and queueing here. |
| Storage zones | Primary and reserve inventory holding areas | robots | Includes fast-pick, reserve, overflow, and exception-capable future classes. |
| Pick stations | Order-line extraction from storage flow | workers, robots | Robots feed work to stations rather than completing all fulfillment alone. |
| Pack stations | Consolidation, packing, and shipment preparation | workers | Needed for realistic order completion timing. |
| Shipping staging | Ready-to-ship buffer ahead of truck pickup | workers, robots | Separates packed inventory from truck loading. |
| Charging area | Robot energy recovery and charger queue management | robots | Required before fleet realism is considered complete. |
| Maintenance / exception area | Fault isolation, damaged goods, manual intervention | workers, technicians | Hosts blocked robots, damaged inventory, and inspection flow. |

### End-to-End Target Workflow

The intended warehouse workflow, in order, is:

1. Truck arrives at a shared dock with inbound inventory or outbound pickup demand.
2. Inbound inventory is unloaded to receiving staging and inspected.
3. Inventory is assigned to a stow plan and queued at a stow station.
4. Robots move inventory from stow/staging into storage according to slotting policy.
5. Demand creates orders with line items, priorities, and SLA windows.
6. Inventory is reserved and allocated before pick work is dispatched.
7. Robots bring required inventory to pick or pack-adjacent handoff points.
8. Workers pick, consolidate, and pack orders.
9. Packed orders move into shipping staging.
10. Robots or workers move shipment-ready orders to a shared dock for truck pickup.
11. Replenishment, exception handling, charging, and maintenance run continuously alongside the main flow.

### Target System Boundaries

- The Python backend remains the physical simulation authority.
- The browser remains the operator/developer visualization shell.
- Operational control decisions should eventually be separated from low-level motion and physics updates.
- Domain objects should become explicit over time:
  - orders
  - inventory states
  - stations
  - workers
  - robot health
  - dock assignments
  - zone policies
- Any future ROS or native desktop integration is downstream of this roadmap, not a prerequisite for it.

### Capability Matrix

| Capability Area | Current Repo Behavior | Missing Behavior | Target End-State |
|------|------------------------|------------------|------------------|
| Physical warehouse layout | Double-width grid, shared bottom docks, storage racks, parking, robot lanes | No explicit staging, station, charging, or maintenance zones | Warehouse contains modeled receiving, stow, pick, pack, shipping, charging, and exception areas |
| Dock operations | Shared docks can switch between delivery and pickup modes and expose queue visuals | No truck appointment logic, dock dwell, loading/unloading service time, or bay scheduling | Docks are scheduled resources with queue aging, occupancy, and station-side dependencies |
| Inventory flow | Packages move between dock, robot, and rack with replenishment support | No staged, reserved, allocated, packed, damaged, or inspection states | Inventory follows a realistic lifecycle with traceable state transitions |
| Order model | Outbound queue exists as simple item requests | No orders, line items, SLA windows, batching, or partial completion | Order objects drive fulfillment priority, batching, aging, and completion logic |
| Stations | None | No receiving, stow, pick, pack, or shipping stations | Stations are first-class simulated resources with dwell times and queues |
| Workers | None | No human actors, labor capacity, or handoff behavior | Mixed human + robot operation with measurable worker bottlenecks |
| Robot realism | Smooth motion, collision-free routing, tasks, carrying state, distance/utilization metrics | No battery, faults, degraded states, chargers, or maintenance downtime | Robots behave like constrained assets with recovery and charging logic |
| Traffic management | Multi-robot planning, wait preference, dock mode exclusivity, reduced churn | No aisle policies, reservations, predictive congestion handling, or zone control | Multi-layer traffic management optimizes throughput and stability at warehouse scale |
| Storage intelligence | Static rack/item mapping with replenishment and basic slotting metrics | No adaptive slotting, forecasting, or location-class strategy | Storage policy adapts to demand, congestion, and replenishment cost |
| Control system | Central simulation engine decides task generation and assignment internally | No orchestration service boundaries, policy plug-ins, or swappable controllers | WCS-style orchestration layer coordinates inventory, dispatch, stations, and exceptions |
| Analytics and replay | Live dashboard, event log, backend and renderer benchmarks | No replay, seeded scenario suite, root-cause analytics, or operational console | Reproducible scenario lab with ops-grade diagnostics and comparisons |
| Safety and failure handling | Hard no-collision routing and no head-on pass-through | No worker safety zones, E-stop behavior, blocked aisle recovery workflows, or incident metrics | Safety policy spans robots, workers, zones, and exception recovery |

### Frozen Top-Level Metrics

These metrics are the default scorecard for every future phase. A phase can add more metrics, but it should not silently redefine these.

| Metric | Definition | Current Availability | Planned Source of Truth |
|--------|------------|----------------------|-------------------------|
| Throughput | Completed customer-relevant work per simulated hour, eventually broken down by receive, stow, pick, pack, and ship | Partial: `metrics.totalThroughput`, `inboundReceived`, `outboundCompleted` | Control layer + station workflow metrics |
| On-time completion | Share of orders completed within SLA window | Missing | Order model + station/ship timestamps |
| Travel distance | Total robot path length and avoidable extra distance caused by congestion or churn | Available: `metrics.totalRobotDistance` | Fleet metrics + route stability accounting |
| Dock utilization | Fraction of time each dock is actively occupied by receiving or shipping work | Missing | Dock assignment and dock service timeline |
| Queue age | Waiting time distribution for dock, station, and order queues | Missing | Queue records with created/entered timestamps |
| Congestion | Measured contention cost: wait ticks, blocked moves, queue spillback, and path churn | Partial: replans/conflicts exist, but no persistent congestion metric | Traffic manager + scenario analytics |
| Robot utilization | Fraction of simulated time robots spend doing productive work | Available: `metrics.robotUtilization`, `avgRobotUtilization` | Fleet metrics |
| Charging uptime | Fraction of fleet time with enough charge to remain dispatchable | Missing | Battery and charger models |
| Failure recovery time | Time from fault onset to safe recovery or reassignment | Missing | Fault/event model + control layer |

### Phase 0 Implementation Notes

- Phase 0 is documentation and alignment work, not a behavior rewrite.
- The current codebase baseline informing this phase lives primarily in:
  - `backend/simulation/engine.py`
  - `backend/models.py`
  - `backend/simulation/layout.py`
  - `src/simulation/createSimulationStore.js`
  - `src/renderers/createWarehouseRenderer.js`
- Phase 0 support artifacts:
  - [`12_PHASE_0_BASELINE_AUDIT.md`](./12_PHASE_0_BASELINE_AUDIT.md)
  - [`13_PHASE_0_METRIC_DICTIONARY.md`](./13_PHASE_0_METRIC_DICTIONARY.md)
  - [`14_PHASE_1_ENTRY_CHECKLIST.md`](./14_PHASE_1_ENTRY_CHECKLIST.md)
- Work should not start in later phases unless it can be tied back to one of the capability gaps above.

## North-Star Capabilities

The target system should eventually model:

1. Inbound receiving, staging, stow, replenishment, pick, pack, ship, and exception handling.
2. Mixed human + robot operations with station dwell times, handoff delays, and safety rules.
3. Fleet realism including charging, degradation, blocked robots, and recovery behavior.
4. Multi-layer control: task generation, dispatch, traffic management, station scheduling, and exception routing.
5. Deterministic scenarios, reproducible benchmarks, and policy comparison tooling.

## Cross-Cutting Rules For Every Phase

- No robot collisions, swaps, or pass-throughs.
- Favor stable routing and low travel waste over flashy behavior.
- New realism features must remain measurable through metrics and tests.
- Public HTTP routes should stay stable unless there is a strong reason to change them.
- New simulation concepts should be introduced as explicit domain models, not ad hoc flags.
- Every phase must add:
  - correctness tests
  - scenario-level acceptance tests
  - metrics needed to judge the new behavior
  - documentation updates in this roadmap

## Phase 0: Product Definition and System Baseline

### Goal
Freeze the target operating model and establish a stable baseline so later phases are evaluated against explicit system goals instead of intuition.

### Deliverables

- Define the target warehouse workflow end to end:
  - receive
  - stage
  - stow
  - replenish
  - pick
  - pack
  - ship
  - exception handling
  - charging
  - maintenance
- Add a capability matrix with three columns:
  - current repo behavior
  - missing behavior
  - target end-state
- Freeze the top-level metrics:
  - throughput
  - on-time completion
  - travel distance
  - dock utilization
  - queue age
  - congestion
  - robot utilization
  - charging uptime
  - failure recovery time

### Exit Criteria

- Everyone working on the repo can answer what the simulator is trying to become.
- New work can be classified against a phase without ambiguity.

### Execution Note

- Phase 0 is baseline-definition work.
- It defines the target operating model, capability matrix, and top-level metrics for later phases.
- It should finish before Phase 1 implementation starts.

## Phase 1: Warehouse Operating Model

### Goal
Replace the current package-only movement loop with a true fulfillment workflow.

### Scope

- Add explicit station types:
  - receiving
  - stow
  - pick
  - pack
  - shipping
- Add service times and queueing at stations.
- Introduce domain models for:
  - `Order`
  - `OrderLine`
  - `InventoryState`
  - `DockAssignment`
- Expand inventory state beyond:
  - in rack
  - on robot
  - at dock

Target inventory states:

- received
- staged
- reserved
- allocated
- packed
- shipped
- damaged
- missing
- awaiting inspection

### Exit Criteria

- Orders flow through multiple warehouse stages instead of jumping directly from dock to rack or rack to truck.
- Queue age and station dwell become meaningful metrics.

### Completion Status

- Status: Complete
- Completed on: 2026-03-29

### Phase 1 Delivered

- Orders are first-class backend objects with:
  - `priority`
  - `status`
  - `line_items`
  - SLA timing
  - lifecycle timestamps
- Inventory state is explicit and traceable through:
  - `received`
  - `staged`
  - `stored`
  - `reserved`
  - `picked`
  - `packed`
  - `shipped`
- Receiving staging is modeled explicitly before storage assignment.
- Station entities now exist for:
  - receiving
  - stow
  - pick
  - pack
  - shipping
- Stations apply queueing and service-time semantics instead of instantaneous stage transitions.
- Outbound completion now requires progression through:
  - allocate
  - pick
  - pack
  - ship-ready
  - shipped
- `/dashboard` now exposes:
  - `ordersSummary`
  - `stations`
  - `queueAges`
  - `inventoryStateSummary`
  - stage-aware workflow metrics
- The operator UI now surfaces where work is stuck through:
  - order-stage counts
  - station queue depths
  - queue ages
  - workflow counters

### Residual Limits After Phase 1

- Worker entities do not exist yet.
- Pack/pick/stow dwell is station-level only, not labor-constrained.
- Dock service appointments and bay scheduling are not modeled yet.
- Charging, battery, and fault recovery remain Phase 2+ work.

## Phase 2: Fleet and Robot Realism

### Goal
Model robots as operational assets rather than idealized moving points.

### Scope

- Add:
  - battery state
  - charging thresholds
  - charger occupancy and charger queues
  - health/fault states
- Introduce `RobotHealth` and `BatteryState` models.
- Add fault classes:
  - blocked
  - degraded
  - offline
  - maintenance
  - stuck
  - low battery
  - missed task deadline
- Add recovery:
  - task reassignment
  - charger diversion
  - degraded throughput mode
  - rerouting around failed robots

### Exit Criteria

- The fleet can lose capacity and recover without the simulation becoming incoherent.
- Robot utilization is no longer the only meaningful fleet metric.

### Completion Status

- Status: Complete
- Completed on: 2026-03-29

### Phase 2 Delivered

- Robots now carry explicit battery state with:
  - charge level
  - charging status
  - dispatchability
- Robots now carry explicit health state with:
  - `ok`
  - `low_battery`
  - `charging`
  - `blocked`
  - `degraded`
  - `offline`
  - `maintenance`
  - `stuck`
- The warehouse now includes explicit support areas for:
  - charging
  - maintenance / exception handling
- Charger occupancy and charger queueing are modeled.
- Low-battery robots now divert to charging instead of remaining idealized dispatch assets.
- Faulted robots can release tasks and recover without collapsing the simulation.
- Recovery is measurable through:
  - charging uptime
  - failure recovery time
  - charging queue depth
  - fleet health summary counts
- Motion realism is richer through:
  - payload-dependent movement penalty
  - degraded-speed penalty
  - turn penalty
  - slow-zone movement penalty near service/support areas
- The UI now exposes live fleet-health information rather than only utilization.

### Residual Limits After Phase 2

- Battery behavior is fleet-realistic, but not yet charger-economics or thermal-physics realistic.
- Fault injection and recovery are deterministic operational abstractions, not hardware-grade diagnostics.
- Worker-aware safety rules remain Phase 5 work.
- Global congestion policy and traffic zoning remain Phase 3 work.

## Phase 3: Traffic, Coordination, and Congestion Control

### Goal
Move from collision-free routing to warehouse-scale traffic management.

### Scope

- Keep current pathfinding as the base layer.
- Add higher-level traffic rules:
  - choke-point reservations
  - dynamic congestion cost
  - dock approach control
  - aisle capacity rules
  - one-way lanes where beneficial
- Add dispatch that considers:
  - robot choice
  - path choice
  - service zone
  - timing window
- Add persistent congestion analytics and heatmaps.

### Exit Criteria

- Congestion is measured and managed, not just observed.
- Short waits beat churn-heavy detours when total system cost is lower.

### Completion Status

- Status: Complete
- Completed on: 2026-03-29

### Phase 3 Delivered

- Pathfinding remains the base layer, but it now operates under explicit traffic policy:
  - one-way aisle rules
  - choke-point reservation buffering
  - dock/service-area reservation buffering
  - dynamic congestion cell cost
- Dispatch now considers more than shortest static distance:
  - robot choice
  - path congestion
  - service-zone load
  - dock approach load
  - order urgency timing
- Dock approach control is now explicit:
  - overloaded dock approaches stop accepting more task assignments
  - dock approach load is surfaced in the dashboard
- Congestion is now persistent simulation state instead of an implicit side effect:
  - blocked moves
  - wait ticks
  - route churn
  - active choke-point reservations
  - congestion heatmap hotspots
- The browser UI now shows traffic-management state through:
  - congestion heat overlay
  - one-way aisle overlay
  - traffic metrics in the dashboard
- The planner architecture is now future-proofed for later phases:
  - engine planning calls go through a dedicated rolling-horizon planner interface
  - the active runtime can use an in-process native C++ planner implementation
  - Python fallback remains available for tests, portability, and debugging

### Residual Limits After Phase 3

- Traffic policy is warehouse-aware, but not yet globally optimized by a separate orchestration layer.
- Heatmaps are persistent and explainable, but not yet replay/timeline tools.
- Storage policy still uses static slotting; Phase 4 is the next place where congestion and slotting start to co-optimize.

## Phase 4: Storage Intelligence and Inventory Optimization

### Goal
Evolve from static slotting into adaptive storage strategy.

### Scope

- Add adaptive slotting based on:
  - demand velocity
  - replenishment burden
  - station distance
  - congestion cost
  - co-pick affinity
- Separate long-term storage optimization from real-time tasking.
- Add:
  - replenishment forecasting
  - stockout prediction
  - location classes

Target location classes:

- fast pick
- reserve
- overflow
- quarantine
- exception inventory

### Exit Criteria

- Slotting decisions are policy-driven and benchmarkable.
- Storage strategy measurably affects travel cost and station performance.

### Completion Status

- Status: Complete
- Completed on: 2026-03-29

### Phase 4 Delivered

- Storage is no longer governed by a static first-fit rack rule:
  - location classes are explicit across the warehouse
  - normal storage uses `fast_pick`, `reserve`, and `overflow`
  - special inventory locations reserve `quarantine` and `exception_inventory`
- Slotting decisions are now policy-driven:
  - demand velocity influences where inbound stock should land
  - replenishment pressure drives `fast_pick` targeting
  - station distance and current congestion affect slot scores
  - co-demand affinity influences nearby storage clustering
- Long-term storage policy is separated from moment-to-moment tasking:
  - the engine refreshes a cached storage policy on a slower cadence
  - task generation consults that policy rather than recomputing ad hoc placement intent
- Replenishment logic is now forecast-aware:
  - `fast_pick` targets are derived from predicted demand and backlog
  - replenishment prioritizes items with the highest shortfall and stockout risk
- The dashboard now exposes storage intelligence directly:
  - location-class stock distribution
  - stockout-risk summaries
  - top item storage profiles
  - slotting score, policy cadence, and `fast_pick` fill rate

### Residual Limits After Phase 4

- Storage policy is adaptive, but not yet controlled by a separate orchestration service.
- Exception and quarantine locations now exist structurally, but Phase 5 and Phase 6 still need richer workflows to use them fully.
- Co-demand affinity is currently derived from observed order sequencing rather than a richer batching or wave model.

## Phase 5: Human Workflow and Mixed Operations

### Goal
Model the human side of fulfillment rather than treating the warehouse as robot-only.

### Scope

- Add `Worker` and `Station` entities.
- Model:
  - worker station assignment
  - station dwell/service time
  - manual exceptions
  - pack delays
  - handoff bottlenecks
- Add mixed-operations safety rules:
  - slow zones
  - worker-priority crossings
  - stop buffers
  - shared-area restrictions

### Exit Criteria

- Worker bottlenecks, not just robot bottlenecks, can limit throughput.
- The sim can represent real operational tradeoffs between labor and automation.

### Completion Notes

- Completed on 2026-03-29.
- Worker entities are now first-class simulation objects with station assignment, utilization, break state, and manual-exception handling.
- Station throughput now depends on labor availability and service timing instead of being purely autonomous queue draining.
- Mixed-operations safety is now explicit through slow zones, worker-priority crossings, shared-area restrictions, and worker-priority stop accounting.
- Exception flow now includes an exception station and explicit `awaiting_inspection` inventory state before work returns to the main flow.
- Remaining human realism work moves to later phases:
  - no free-moving worker path simulation yet
  - no labor scheduling/orchestration layer yet
  - no advanced human safety analytics beyond the new runtime summaries

## Phase 6: Warehouse Control System Layer

### Goal
Separate operational decision-making from physical simulation.

### Scope

- Introduce orchestration services for:
  - inventory truth
  - task generation
  - order allocation
  - fleet dispatch
  - traffic management
  - station scheduling
  - exception handling
- Add internal domain types for:
  - `ExceptionEvent`
  - `ZonePolicy`
  - station queue state
  - dock occupancy state

### Exit Criteria

- Control decisions can be swapped or benchmarked independently from low-level simulation.
- The codebase has clear service boundaries instead of one growing simulation blob.

### Completion Notes

- Completed on 2026-03-29.
- The simulation engine now runs through a dedicated control layer rather than directly hard-wiring all orchestration decisions in the main tick loop.
- The following control services are explicit and independently swappable:
  - inventory truth
  - task generation
  - fleet dispatch
  - traffic management
  - station scheduling
  - exception handling
- Phase 6 domain types now exist in the control layer:
  - `ExceptionEvent`
  - `ZonePolicy`
  - `StationQueueState`
  - `DockOccupancyState`
- `/dashboard` now exposes a control summary so orchestration policy and queue/zone state can be inspected independently from the low-level simulation state.
- Remaining orchestration work moves to Phase 7 and Phase 8:
  - no replay/scenario console yet
  - no policy comparison workflow in the UI yet
  - no persistent run artifact system yet

## Phase 7: Analytics, Operations UI, and Scenario Tools

### Goal
Turn the dashboard into an operations console.

### Scope

- Expand UI and reporting to show:
  - queue age
  - dock utilization
  - robot battery and health
  - congestion hotspots
  - station performance
  - throughput by workflow stage
  - exception counts
- Add:
  - replay
  - timeline scrub
  - seeded scenario presets
  - before/after policy comparison

### Exit Criteria

- Operators and developers can understand why throughput changed.
- Policy changes can be compared using scenarios rather than anecdotes.

### Completion Notes

- Completed on 2026-03-29.
- The browser UI now includes an operations console rather than only a live metrics sidebar.
- Replay tooling is now available in the frontend:
  - historical snapshot capture
  - timeline scrub
  - replay playback
  - live/replay mode switching
- Seeded scenario presets are now part of the backend and frontend workflow:
  - normal day
  - inbound surge
  - outbound cutoff rush
  - replenishment starvation
  - blocked aisle
  - charger congestion
  - station slowdown
  - mixed exception burst
- Policy comparison is now exposed through seeded backend benchmarks and surfaced in the UI for before/after evaluation.
- Dock utilization, workflow-rate summaries, station performance, and exception-event counts are now exposed as first-class analytics.

## Phase 8: Production-Grade Simulation Platform

### Goal
Make the simulator a reproducible experimentation platform rather than a live demo only.

### Scope

- Add deterministic scenario definitions.
- Add structured run artifacts:
  - scenario config
  - metrics
  - event log
  - summary report
  - benchmark report
- Add policy plug-in points for:
  - dispatch
  - slotting
  - traffic control
  - station scheduling
- Prepare for future ROS/native integration without making that the current dependency path.

### Exit Criteria

- Runs are reproducible and comparable.
- New policies can be evaluated against identical seeds and scenarios.

### Completion Notes

- Completed on 2026-03-29.
- Scenario definitions are now file-backed and deterministic under `config/scenarios/catalog.json`.
- Policy bundles are now file-backed under `config/policies/catalog.json` and expose explicit plug-in IDs for:
  - dispatch
  - slotting
  - traffic control
  - station scheduling
- The backend now exposes structured experiment artifacts through:
  - `GET /experiment`
  - `scripts/run_experiment.py`
  - `npm run experiment:backend`
- Experiment artifacts now persist to `artifacts/runs/` and include:
  - scenario config
  - policy config
  - benchmark report
  - metrics
  - event log
  - control summary
  - analytics summary
  - final run summary
- Scenario and policy comparison are now reproducible against identical seeds using file-backed catalogs instead of hardcoded presets.
- The active architecture is ready for future ROS/native integration, but that is still optional and not a current dependency path.

## Domain Models To Introduce Over Time

- `Order`
- `OrderLine`
- `Station`
- `Worker`
- `RobotHealth`
- `BatteryState`
- `ExceptionEvent`
- `DockAssignment`
- `InventoryState`
- `ZonePolicy`

## Snapshot Evolution Targets

Future `/frame` and `/dashboard` snapshots should eventually expose:

- station state
- worker queues
- robot battery and health
- dock occupancy and queue age
- order lifecycle counts
- exception summaries
- congestion summaries

## Scenario Library Requirement

Minimum scenario suite to support before Phase 8 completion:

- normal day operations
- inbound-heavy receiving surge
- outbound cutoff rush
- replenishment starvation
- blocked aisle or disabled robot
- charger congestion
- station slowdown or worker bottleneck
- mixed exception burst

## Acceptance Targets

The complete roadmap is only successful if the final system demonstrates:

- no robot collisions or pass-throughs
- stable routing with low churn
- improved task realism, not just more visual elements
- measurable reduction in wasted travel
- explainable dock, station, and traffic decisions
- reproducible scenario and benchmark comparisons

## How To Use This Document

- Treat this file as the primary roadmap reference.
- When a phase is started, add implementation notes beneath that phase.
- When a phase is completed, mark it with:
  - completion date
  - major PRs or commits
  - known follow-ups
- If scope changes, update this roadmap before implementation diverges.

## Relationship To Existing Plan Files

- `Plan/legacy/00_PROJECT_OVERVIEW.md` through `Plan/legacy/10_CODING_AGENT_TASKS.md` are legacy planning documents from the earlier browser-only version of the project.
- They remain useful as historical design context.
- This file is the master reference for all new system evolution work.
