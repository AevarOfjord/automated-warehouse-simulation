# Robot Orchestration Product Direction

## Summary

The right direction is to reposition this project as a robot orchestration platform for mid-size 3PL and retail distribution centers.

The product you sell is the brain:
- ingest work from external systems
- decide which robot should do what, when, and how
- manage traffic, charging, deadlock recovery, and execution state
- expose operator controls, health, KPIs, and auditability

The visual warehouse should become a separate demo and digital-twin application, not the product core.

Use this as the product assumption set:
- target customer: mid-size 3PL / retail DC
- production boundary: robot brain under the customer's WMS/WES
- the customer's WMS remains source of truth for orders, inventory, and waves
- your product owns robot execution, task orchestration, traffic, and runtime optimization

## Product Architecture

### 1. Split the system into 4 products, not 1 app

#### A. Core Orchestration Engine

This is the sellable backend.

It should own:
- task intake from upstream systems
- robot state model
- dispatch and assignment
- traffic and corridor control
- charging and battery policy
- deadlock detection and recovery
- execution state machine
- event log and audit trail
- KPI and SLA metrics

It should not depend on:
- canvas rendering
- fake warehouse geometry for core business logic
- a singleton in-process simulation loop
- a browser polling `/frame` to be meaningful

#### B. Integration Layer

This makes it deployable.

It should provide:
- WMS/WES adapters
- robot-fleet adapter interface
- scanner / conveyor / PLC / station event adapters
- webhook and message-bus ingestion
- command and event normalization

Use a stable internal command model:
- `CreateTask`
- `CancelTask`
- `RobotTelemetryUpdate`
- `StationStatusUpdate`
- `InventoryStateUpdate`
- `AcknowledgeExecution`
- `FaultRaised`
- `FaultCleared`

#### C. Operations UI

This is the operator product.

It should show:
- fleet health
- active tasks
- blocked robots
- charging state
- congestion hotspots
- SLA risk
- station backlog
- intervention queue
- playback and audit timeline

It should not be the visual warehouse-first interface. Default operator UI should be control-tower style, not a game board.

#### D. Digital Twin / Demo Environment

This is for sales, testing, and scenario design.

It should use the same orchestration APIs as production, but run against:
- simulated robots
- simulated stations
- simulated orders
- simulated congestion and events

That gives you one brain and two front doors:
- real warehouse
- visual simulator/demo

## Implementation Changes

### 1. Reframe the current repo around a “brain” boundary

Turn the current simulation-centered architecture into:
- `orchestration-core`
- `integration-adapters`
- `ops-api`
- `digital-twin-sim`
- `demo-ui`

The current `WarehouseSimulation` should stop being the core domain model. Instead:
- extract the robot orchestration logic into a domain service layer
- make the simulation one implementation of environment adapters
- make the UI consume APIs from the same orchestration service used in production

### 2. Replace tick-first architecture with event + decision architecture

Right now the system is sim-loop-driven. A sellable product should be event-driven with deterministic decision cycles.

Core runtime should process:
1. inbound events
2. state update
3. decision pass
4. command emission
5. acknowledgment / retry / escalation

The simulation can still run ticks internally, but production architecture should be based on:
- commands
- events
- state transitions
- decision snapshots

### 3. Define the real product modules

Build these as first-class services/modules:
- `Task Intake Service`
- `Execution State Service`
- `Robot Fleet Manager`
- `Traffic Manager`
- `Charge Manager`
- `Recovery Manager`
- `Optimization / Dispatch Manager`
- `Observability / Audit Service`

These are not just code folders. They should have explicit APIs and owned state.

### 4. Make warehouse geometry a plugin, not the heart of the system

The current project still thinks in terms of a specific warehouse board. That is useful for demo, but wrong for product architecture.

Production architecture should support:
- warehouse topology config
- station config
- zone config
- corridor config
- charger config
- robot capability config

Do not hardcode one facility layout as the business model.

### 5. Introduce a canonical domain model

The first productized domain model should center on:
- `Task`
- `ExecutionUnit`
- `Robot`
- `Station`
- `Zone`
- `Reservation`
- `ChargeSlot`
- `Incident`
- `WorkOrder`
- `ExecutionPlan`

Keep inventory and waves upstream-owned unless you later move into WES territory.

### 6. Keep the simulator, but demote it

The simulator should become:
- integration test harness
- benchmark harness
- customer demo surface
- scenario design surface
- pre-deployment validation tool

It should not define the production API.

## First Sellable Version

Ship v1 as:

### Product promise

“Drop-in robot orchestration software for mixed-fleet warehouse floors.”

### What it does

- accepts work from customer systems
- assigns work to robots intelligently
- avoids congestion and deadlocks
- handles charging automatically
- provides operator visibility and intervention tools
- improves throughput and robot utilization without replacing the customer's WMS

### What it does not do yet

- become the warehouse's system of record
- replace the WMS
- own full labor management
- own ERP/WMS inventory truth
- require a custom digital twin to operate

## What To Build Next

### Phase A: Product Boundary Refactor

Refactor current code so orchestration logic is separable from simulation.

Deliverables:
- orchestration service interfaces
- adapter boundary for simulated vs real robot telemetry
- state/event model instead of direct engine coupling

### Phase B: Operator-Control Product

Build a real operations console.

Deliverables:
- fleet view
- blocked/incident queue
- robot detail panel
- task timeline
- congestion/charger overview
- replay/audit

### Phase C: Integration Surface

Make the product deployable.

Deliverables:
- REST + event ingestion API
- adapter contracts for WMS/WES and robot fleet
- sandbox simulator as an adapter implementation

### Phase D: Digital Twin Packaging

Repackage current visual environment as a demo/training/sales tool.

Deliverables:
- scenario runner
- facility config import
- benchmark/replay package
- customer-facing “what-if” reports

## Test Plan

The architecture shift should be accepted only if all of these are true:
- the orchestration core can run without the visual simulator
- the simulator can drive the orchestration core through the same public interfaces used by production adapters
- task dispatch, traffic, charging, and recovery are testable without rendering
- operator UI can show state from orchestration APIs without depending on simulation internals
- at least one adapter path exists for:
  - simulated robots
  - external work intake
- benchmark scenarios still work, but now exercise the orchestration APIs rather than engine-private methods

Required scenario coverage:
- high inbound pressure
- outbound wave pressure
- charging saturation
- corridor deadlock
- robot fault and recovery
- upstream task cancellation

## Assumptions And Defaults

- Default market: mid-size 3PL / retail DC
- Default product boundary: orchestration brain under customer WMS/WES
- Default UI: operator control tower first, warehouse canvas second
- Default deployment story: local/on-prem or customer-VPC service with adapters
- Default simulator role: demo + testing + digital twin, not product core

## Hard Recommendation

Do not keep growing this as “a warehouse simulator with smarter robots.” That will stay impressive, but hard to sell.

Turn it into:
- a robot orchestration platform
- with a separate digital twin
- and a control-tower operator product

That is the version a warehouse company can actually buy.
