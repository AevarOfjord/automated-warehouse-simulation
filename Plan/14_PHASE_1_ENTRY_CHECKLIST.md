# Phase 1 Entry Checklist

## Purpose

This document converts the Phase 0 baseline into the first executable work package for Phase 1: Warehouse Operating Model.

Use it as the gate between baseline-definition work and implementation work. Phase 1 should not start informally; it should start against the checklist and backlog below.

## Phase 1 Goal

Replace the current package-only movement loop with a true fulfillment workflow that introduces:

- workflow stages
- station concepts
- richer inventory state
- real order objects
- measurable queue and timing semantics

## Required Phase 1 Outcomes

By the end of Phase 1, the simulator should be able to represent this simplified but explicit warehouse flow:

1. Inbound inventory arrives at a shared dock.
2. Inventory moves into receiving staging rather than directly into storage logic.
3. Inventory is assigned to a stow plan and enters a stow queue.
4. Robots transport inventory into storage.
5. Customer demand creates orders, not just outbound item requests.
6. Inventory is reserved against orders before fulfillment.
7. Fulfillment work moves through pick, pack, and ship-adjacent stages, even if the first version is simplified.

## Entry Checklist

Phase 1 may begin when these statements are true:

- [x] The target operating model is frozen in [`11_AMAZON_STYLE_SYSTEM_ROADMAP.md`](./11_AMAZON_STYLE_SYSTEM_ROADMAP.md).
- [x] The current code-backed baseline is documented in [`12_PHASE_0_BASELINE_AUDIT.md`](./12_PHASE_0_BASELINE_AUDIT.md).
- [x] The top-level metric definitions are frozen in [`13_PHASE_0_METRIC_DICTIONARY.md`](./13_PHASE_0_METRIC_DICTIONARY.md).
- [x] The first Phase 1 domain model set is explicitly chosen.
- [x] The first Phase 1 API/snapshot changes are explicitly chosen.
- [x] The first Phase 1 scenario acceptance checks are explicitly chosen.

## First Domain Model Set

Phase 1 should introduce these concepts first, in this order:

### 1. `InventoryState`

Minimum initial states:

- `received`
- `staged`
- `stored`
- `reserved`
- `picked`
- `packed`
- `shipped`

Notes:

- The first implementation can keep this lightweight.
- It should still be explicit, not inferred from ad hoc location strings.

### 2. `Order`

Minimum initial fields:

- `id`
- `priority`
- `createdAtTick`
- `status`
- `lineItems`
- `slaTick` or equivalent deadline field

Minimum initial statuses:

- `queued`
- `allocated`
- `picking`
- `packing`
- `ready_to_ship`
- `shipped`
- `exception`

### 3. `OrderLine`

Minimum initial fields:

- `itemType`
- `quantity`
- `allocatedQuantity`
- `pickedQuantity`

### 4. `Station`

Minimum initial station types:

- `receiving`
- `stow`
- `pick`
- `pack`
- `shipping`

Minimum initial fields:

- `id`
- `type`
- `cell` or zone geometry reference
- `queue`
- `serviceTimeTicks`
- `activeWorkId`

## Recommended Phase 1 Slice Order

Implement Phase 1 in slices, not as one large rewrite.

### Slice 1: Orders and inventory state

Add:

- `InventoryState`
- `Order`
- `OrderLine`
- explicit order generation instead of simple outbound request generation

Acceptance target:

- outbound demand is represented by orders with timestamps and statuses

### Slice 2: Receiving and staging

Add:

- receiving staging concept
- inbound inventory lifecycle: dock -> staging -> stow queue

Acceptance target:

- inbound inventory no longer teleports from dock logic directly into storage decisions

### Slice 3: Stations and service timing

Add:

- station entities
- basic queue and dwell-time semantics for receiving/stow/pick/pack/shipping

Acceptance target:

- queue age and station dwell become measurable, even if worker entities do not exist yet

### Slice 4: Ship-ready workflow

Add:

- packed / ready-to-ship state
- shipping staging and dock handoff semantics

Acceptance target:

- outbound completion requires passing through ship-ready workflow state, not just a direct rack-to-dock robot drop

## Minimum API Evolution For Phase 1

Phase 1 should keep public routes stable, but the snapshot shapes will need to expand.

### `/dashboard` additions

Add these first:

- `ordersSummary`
- `stations`
- `queueAges`
- `inventoryStateSummary`

### `/frame` additions

Keep frame light. Only add fields if they affect live motion or immediate visual understanding, for example:

- compact station state
- compact order-stage counters if needed for animation or live overlays

### Fields That Should Not Be Added To `/frame` Prematurely

- full order objects
- full station queue details
- historical analytics blobs

Those belong in `/dashboard` or later report surfaces.

## Phase 1 Acceptance Checks

Phase 1 is not complete unless these become testable:

### Correctness

- orders can be created and progress through explicit states
- inventory state transitions are legal and traceable
- stations can queue work and apply service timing
- no robot collision or pass-through safety regressions occur

### Scenario checks

- inbound inventory enters receiving/staging before storage
- outbound demand produces orders rather than raw item requests
- at least one order can progress through allocate -> pick -> pack -> ship-ready -> shipped

### Metrics checks

- throughput becomes more stage-aware than the current proxy
- queue age becomes measurable for at least one queue type
- on-time completion becomes measurable, even if the initial SLA model is simple

## Explicit Non-Goals For Phase 1

Do not mix these into Phase 1 unless they are absolutely required:

- battery and charger logic
- worker entities and labor modeling
- fault/maintenance modeling
- advanced traffic zoning
- adaptive slotting
- replay system
- policy plug-ins

Those belong to later phases in the roadmap.

## First Implementation Backlog

The first implementation backlog for Phase 1 should be:

1. Add new backend domain models for `Order`, `OrderLine`, and initial inventory state semantics.
2. Replace simple outbound request generation with order generation.
3. Introduce initial station structures and receiving/stow/shipping staging geometry.
4. Extend dashboard snapshots with order and station summaries.
5. Update the renderer and dashboard panels to show the new workflow state clearly.
6. Add acceptance tests for order progression, staging, station queues, and metric exposure.

## Exit Gate To Phase 2

Phase 1 should be considered done only when:

- the warehouse has explicit operational stages
- orders exist as first-class objects
- inventory state is richer than current location strings
- station timing exists
- the dashboard can explain where work is stuck

If those are not true, the project is still in Phase 1 regardless of how many supporting code changes have landed.

## Completion Record

- Status: Complete
- Completed on: 2026-03-29

### Delivered

- `Order`, `OrderLine`, and explicit inventory-state semantics were added to the backend simulation model.
- Outbound demand is now represented as orders with lifecycle state and SLA timing.
- Inbound flow now moves through receiving staging before storage assignment.
- Station entities exist for receiving, stow, pick, pack, and shipping.
- Station queues and service times are measurable and exposed in `/dashboard`.
- Ship-ready workflow is explicit: retrieve/cross-dock -> pick -> pack -> shipping -> ship.
- `/dashboard` now exposes:
  - `ordersSummary`
  - `stations`
  - `queueAges`
  - `inventoryStateSummary`
  - workflow counters and on-time completion rate
- The UI now surfaces station queue depth, queue age, order-stage counts, and workflow stage counts.

### Acceptance Evidence

- Correctness tests cover:
  - legal order progression
  - inventory-state progression
  - station queue/service processing
  - no-collision safety regression over a medium run
- Scenario tests cover:
  - inbound staging before storage
  - outbound order generation
  - one-order progression through allocate -> pick -> pack -> ship-ready -> shipped
- Metrics checks cover:
  - queue age exposure
  - on-time completion rate exposure
  - workflow-stage counters beyond the old throughput proxy
