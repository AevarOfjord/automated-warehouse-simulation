# Conveyor-First Warehouse Rebuild Plan

> **Purpose:** This document is the working rebuild template for the warehouse simulation. It records the target layout, operating model, phase boundaries, and the current implementation status so the next work can proceed without re-deciding the floorplan.

**Goal:** Rebuild the simulator around a conveyor-first warehouse where inbound handling is on the left, storage is robot-managed in the middle, and outbound flow is conveyor-driven on the right with dock workers completing final handoff at the outbound docks.

**Architecture:** Use a split-flow hall with bottom-edge docks only. Inbound workers unload at the receiving docks, turn 180 degrees, and place packages onto an L-shaped inbound conveyor. Packages pass through a label gate and inbound scan gate, enter a clockwise left-wall loop conveyor, and are assigned into generic bins. Robots pick front-most packages from bins, confirm identity, and store them in the central rack field. Later, robots retrieve packages from racks and place them onto an outbound conveyor placement band. Packages travel through a checkout gate before outbound workers remove them from the conveyor, turn 180 degrees, and place them onto the outbound docks.

**Tech Stack:** Python simulation engine, FastAPI backend, React/Vite frontend, renderer/store runtime

---

## 1. Current Status

**Status as of April 1, 2026**

- Phase 1 static layout is complete in code and covered by tests.
- Phase 2 inbound conveyor and bin mechanics are complete.
- Phase 3 robot storage flow is complete.
- Phase 4 outbound retrieval and dock flow is complete.
- Phase 5 predictive flow control is complete.
- The conveyor-first rebuild baseline is now complete across all five phases.
- The simulator now renders live Phase 2 inbound state on the floor:
  - package positions on the straight conveyor
  - package positions on the loop conveyor
  - visible `E/F/G` bin slot occupancy using the front-pick rule
- The backend snapshot now exposes exact occupied bin cells, so visible `E/F/G` slot state is part of the runtime contract rather than renderer-only inference.
- Store pickup confirmation scans are now modeled explicitly.
- Dashboard snapshots now expose package-location truth keyed by package ID.
- Dashboard and frame snapshots now expose outbound placement-band and conveyor state.
- Checkout scanning, conveyor backpressure, and worker dock unload are now modeled on the outbound side.
- The control summary now exposes predictive-flow inputs, pressure scores, critical-chain selection, and active throttling actions.
- Dock labor is now modeled with strict per-worker ownership bands instead of shared receiving/shipping station transfer logic.
- Worker snapshots now expose owned `walkCells`, `pickupCells`, `dropoffCells`, real action state, current carried package, facing, and backend-driven motion progress.

---

## 2. Target Warehouse Shape

### Hall Type

- Split-flow hall
- Bottom-edge docks only
- Inbound on the left
- Main storage in the middle
- Outbound on the right
- Two parallel transfer-lane pairs through the middle of the rack field

### Bottom Edge Layout

From left to right:

1. Receiving Dock 1
2. Receiving Dock 2
3. Charging/home row for 8 robots
4. Two-column gap
5. Two maintenance/service spots
6. Outbound Dock 1
7. Outbound Dock 2

### Major Zones

- Bottom-left: receiving docks and inbound worker unload zone
- Single worker row between receiving docks and inbound conveyor
- Left-side L-shaped inbound conveyor
- Inbound conveyor gates:
  - label gate first
  - inbound scan gate second
- Left wall: clockwise loop conveyor
- Immediately right of the loop conveyor: 18 generic bins
- Middle: main storage rack field
- Middle of the rack field: two directional transfer-lane pairs between rack levels
- Right-side outbound conveyor:
  - vertical leg at `AJ7-AJ28`
  - bottom horizontal leg at `AA28-AJ28`
- Adjacent outbound placement band:
  - `AI7-AI23`
- Checkout gate near dock handoff on the outbound conveyor
- Bottom-right: outbound dock worker unload zone and outbound docks

### Current Geometry Notes

- The loop conveyor currently runs as a square from displayed `A26` up to `A7`, across to `D7`, down to `D26`, then back to `A26`.
- The inbound conveyor is an L-shape ending at the loop merge on the left side.
- The label gate is at displayed `A28`.
- The inbound scan gate is at displayed `A27`.
- The rack field has already been shifted down and right from the earlier draft and should now be treated as fixed Phase 1 geometry.

### Modeled Elements

The baseline layout models these elements explicitly:

- `receivingDocks`
- `outboundDocks`
- `receivingStaging` as internal queue state only, not a dedicated painted floor strip
- `inboundConveyor`
- `labelGate`
- `inboundScanGate`
- `loopConveyor`
- `bins`
- `racks`
- `transferLanes`
- `outboundConveyor`
- `outboundPlacementBand`
- `checkoutGate`
- `chargingArea`
- `maintenanceArea`
- `humanZones`
- `robotZones`
- `stationInterfaces`

### Explicit Exclusions From Baseline Layout

The following are not part of the rebuild baseline:

- pack table
- pack worker station
- separate shipping conveyor
- exception area
- exception station

### Rack Field Topology

- There are 18 racks total
- Racks are arranged as 6 racks per level across 3 levels
- Each rack footprint is:
  - 1 cell wide
  - 5 cells tall
- There are 2 empty columns between neighboring racks
- Robots can access every rack from both left and right sides
- The 3 rack levels are separated by two transfer-lane pairs
- Each transfer-lane pair is 2 rows tall:
  - first row moves left
  - second row moves right
- There are no internal vertical corridors through the rack field
- The rack field remains visually regular and symmetrical

### ASCII Warehouse Map

```text
TOP
+--------------------------------------------------------------------------------------------------+
|                                                                                                  |
|  [ Loop Conveyor square ] [ 18 Generic Bins ]   [ Rack Level 1: 6 racks ]                       |
|                                                                                                  |
|                                                  [ Left-moving lane ]                            |
|                                                  [ Right-moving lane ]                           |
|                                                                                                  |
|                                                  [ Rack Level 2: 6 racks ]                       |
|                                                                                                  |
|                                                  [ Left-moving lane ]                            |
|                                                  [ Right-moving lane ]                           |
|                                                                                                  |
|  [ Inbound conveyor up-leg ]                    [ Rack Level 3: 6 racks ]   [ Outbound Conv ]   |
|  [ Inbound conveyor bottom leg ]                                         [ Placement band ]      |
|  [ Label gate at A28 ]                                                   [ Checkout gate ]       |
|  [ Scan gate at A27 ]                                                                           |
+--------------------------------------------------------------------------------------------------+
| Receiving 1 | Receiving 2 | C C C C C C C C | _ _ | M M | Outbound 1 | Outbound 2              |
+--------------------------------------------------------------------------------------------------+
BOTTOM
```

Legend:

- `C` = robot charging/home spots
- `_ _` = 2-column gap between charging and maintenance
- `M` = maintenance/service spots

### Flow Overview

```text
Receiving docks
  -> worker row
  -> inbound conveyor
  -> label gate
  -> inbound scan gate
  -> left-wall loop conveyor
  -> generic bins
  -> robots
  -> storage racks
  -> outbound placement band
  -> outbound conveyor
  -> checkout gate
  -> outbound workers
  -> outbound docks
```

---

## 3. Physical Operating Model

### Inbound Flow

1. Package arrives at a receiving dock.
2. A receiving worker picks up the package.
3. The worker turns 180 degrees.
4. The worker places the package on the inbound conveyor.
5. The package passes through the label gate.
6. The package passes through the inbound scan gate.
7. The package waits at the loop merge if the loop entry is blocked.
8. The package injects into the next open loop space when that space becomes available.
9. The controller chooses the next available bin for the package.
10. The package drops from the loop into that bin.

Inbound dock labor is now worker-owned and row-separated:

- workers move only on row `29`
- workers pick only from dock row `30`
- workers place only onto inbound conveyor row `28`
- inbound package entry cell is the exact owned conveyor cell where the worker completed the place action
- if both owned inbound conveyor cells are occupied, the worker holds the package and waits

### Bin Behavior

- There are 18 generic bins.
- Each bin holds up to 3 packages.
- The three visible package cells inside a bin are the three bin cells in that row.
- The conveyor-facing side of the bin is on the left.
- The robot pickup side is on the right.
- The robot stands in the pickup face cell immediately to the right of the bin.
- The robot only picks the front-most package.
- After a pickup, the remaining packages compact toward the pickup side by one cell.

Example:

- If a bin row contains packages in `E`, `F`, and `G`
- The robot stands in `H`
- The robot picks the package in `G`
- The package from `F` shifts to `G`
- The package from `E` shifts to `F`
- `E` becomes the next free inbound slot for loop drop-off

### Storage Flow

1. Robot picks the front package from a bin.
2. Robot performs a pickup confirmation scan before storage.
3. The controller chooses a rack slot using workload-aware and schedule-aware slotting.
4. Robot places the package into the selected rack slot.
5. At storage time, the system records:
  - package ID
  - SKU / item type
  - rack ID
  - slot ID
  - current inventory state

### Outbound Flow

1. The system receives outbound demand from stored inventory.
2. It locates matching packages in storage.
3. It selects the best package using a combined score that includes:
  - travel cost
  - congestion
  - slot quality
4. Robot retrieves the package from the rack.
5. Robot places it onto the outbound placement band.
6. The package enters the outbound conveyor.
7. The package passes through the checkout gate that scans it out of the warehouse.
8. An outbound worker picks up the package at dock handoff.
9. The worker turns 180 degrees.
10. The worker places the package onto the outbound dock.

Outbound dock labor is also worker-owned and row-separated:

- workers move only on row `29`
- workers pick only from outbound conveyor row `28`
- workers place only onto dock row `30`
- a worker may only pick a package directly in front of one of its owned pickup cells
- if that worker is busy, the package remains on the conveyor and may be taken later by a downstream worker

### Outbound Backpressure

- Dock-end behavior is a hard stop.
- If the dock handoff point is occupied, the outbound conveyor must stop.
- Backpressure should propagate upstream.
- The controller is allowed to delay outbound rack retrieval if the outbound side is predicted to jam.

### Scan Sequence

The baseline scan sequence is:

1. label gate on inbound
2. inbound system scan
3. robot pickup confirmation scan
4. outbound checkout scan

---

## 4. Staffing Model

### Fixed Roles

- 4 inbound dock workers, with 2 workers per receiving dock
- 4 outbound dock loaders, with 2 workers per outbound dock
- each worker owns exactly 3 separate 2-cell bands:
  - `walkCells`
  - `pickupCells`
  - `dropoffCells`

### Exact Worker Ownership

Inbound:

- Worker `A`
  - walk: `B29-C29`
  - pick: `B30-C30`
  - place: `B28-C28`
- Worker `S`
  - walk: `D29-E29`
  - pick: `D30-E30`
  - place: `D28-E28`
- Worker `C`
  - walk: `G29-H29`
  - pick: `G30-H30`
  - place: `G28-H28`
- Worker `R`
  - walk: `I29-J29`
  - pick: `I30-J30`
  - place: `I28-J28`

Outbound:

- Worker `J`
  - walk: `AA29-AB29`
  - pick: `AA28-AB28`
  - place: `AA30-AB30`
- Worker `T`
  - walk: `AC29-AD29`
  - pick: `AC28-AD28`
  - place: `AC30-AD30`
- Worker `M`
  - walk: `AF29-AG29`
  - pick: `AF28-AG28`
  - place: `AF30-AG30`
- Worker `Q`
  - walk: `AH29-AI29`
  - pick: `AH28-AI28`
  - place: `AH30-AI30`

### Human Role Boundaries

- Human zones are strict fixed zones.
- Humans stay only in:
  - dock unload/load areas
  - the single worker row between dock faces and conveyors
  - outbound conveyor unload area
  - clearly fenced human walkways
- Humans must never enter robot rack aisles, transfer lanes, or robot handoff corridors except at explicit interfaces.

---

## 5. Robot Model

- 8 robots total
- Single shared robot pool
- No hard inbound/outbound robot split
- 8 dedicated charging/home spots
- Charging/home spots are horizontal in one row
- Robots start the shift at those home spots
- Robots end the shift at those home spots

### Maintenance Area

- 2 maintenance/service spots
- Same row as the charging/home row
- Maintenance spots sit on the right side of the charging row
- There is a 2-column gap between the charging row and the maintenance spots

---

## 6. Safety Model

### Zone Ownership

- Human areas are strict fixed zones
- Robot areas occupy the rest of the floor
- Robot territory includes fenced station interfaces in the model, even though those overlays are not currently rendered

### Station Interfaces

- Human and robot interaction happens only at defined station boundaries
- Humans must not cross into robot travel corridors
- Transfer lanes and rack aisles remain robot-controlled
- Required baseline interfaces:
  - receiving handoff to inbound conveyor
  - loop/bin robot access edge
  - robot drop-off onto outbound conveyor
  - outbound conveyor unload edge near outbound docks

---

## 7. Inventory Model

### Core Principle

- Inventory is location-managed, not product-home-managed

### What The System Tracks

- package ID
- SKU / item type
- current inventory state
- rack and slot location when stored
- conveyor or bin location if not stored
- order assignment if allocated

### Storage Placement Policy

- Workload-aware placement
- Schedule-aware slotting
- The system should place likely-soon-to-ship packages in easier and faster locations
- Later-needed packages can be stored deeper in storage
- Current travel and congestion remain secondary factors

### Outbound Selection Policy

- When multiple packages satisfy demand, choose using a combined score
- The score should include:
  - travel time
  - congestion impact
  - slot quality / future storage value

---

## 8. Shift And Demand Model

### Shift Concept

- The simulation is treated like a shift
- The system knows the full-day inbound and outbound plan from the start
- Near-term forecast is treated as higher confidence than later forecast

### Workload Input

- Continuous time-series for global inbound and outbound rates
- Product mix is continuously varying over time
- Product mix is applied on top of the global inbound/outbound rate curves

### Product Variety

- 12 product types in v1

---

## 9. Predictive Workload Controller

### Optimization Target

- Primary objective: jam prevention
- Secondary objective: smooth, steady throughput

### Controller Inputs

- dock queue depth
- inbound conveyor occupancy
- loop occupancy
- available bin count
- bin fill levels
- robot availability
- storage backlog
- outbound conveyor occupancy
- checkout-to-dock blockage
- shift forecast
- near-term workload forecast confidence

### Allowed Actions

- hold inbound work at the dock
- slow or speed package release onto the inbound conveyor
- meter loop injection
- shift robots between stow and retrieval priorities
- delay outbound retrieval from racks

### Pressure Logic

- Use forecast mismatch scoring
- Compare expected near-term workload against current capacity and backlog
- Detect likely future jams before they occur
- If multiple jams are possible, protect the critical chain first

### Critical Chain Definition

- The critical chain is the end-to-end narrowest link
- Any of these may become the governing bottleneck:
  - dock unload
  - inbound conveyor feeder
  - loop/bin system
  - robot availability
  - outbound conveyor
  - checkout gate
  - outbound dock handoff

---

## 10. What Is Explicitly Out Of Scope For V1

- bad scans
- damaged packages
- package mismatch exceptions
- pack-table workflows
- separate shipping conveyor workflows
- exception areas or exception stations
- advanced maintenance workflows
- human movement inside robot zones

These can be added later, but they should not block the rebuild baseline.

---

## 11. Rebuild Sequence

### Phase 1: Static Layout

**Status:** Complete

Current Phase 1 baseline implemented in code:

- split-flow hall shape
- receiving docks
- outbound docks
- internal receiving queue state
- L-shaped inbound conveyor
- label gate
- inbound scan gate
- clockwise left-wall loop conveyor
- 18 bins
- rack field
- 3 rack levels with 6 racks each
- 2-cell spacing between racks
- two 2-row directional transfer-lane pairs between rack levels
- right-side outbound conveyor
- outbound placement band
- checkout gate
- charging/home row
- maintenance spots
- human-only zones
- robot-owned zones
- axis labels on all 4 sides for coordinate discussion

Explicitly excluded:

- pack table
- separate shipping conveyor
- exception area
- exception station

**Exit criteria:**

- layout renders correctly
- cells and zones are consistent
- safety boundaries are explicit in the model

### Phase 2: Inbound Conveyor And Bin Mechanics

**Status:** Complete

What Phase 2 formalized against the fixed Phase 1 geometry:

- worker dock pickup, turn, and conveyor placement at the event/model layer
- label gate and inbound scan gate event order
- loop merge timing and blocked-entry waiting
- loop-to-bin assignment using the current 18-bin stack
- bin occupancy and compaction behavior as visible `E/F/G -> F/G` shifts
- dock-side hold when persistent loop/bin saturation occurs

Implemented inside Phase 2:

- inbound packages render on the straight conveyor
- inbound packages render on the loop conveyor
- bins render per-slot occupancy using the queue order and front-pick rule
- visible bin compaction now matches the backend queue state
- backend snapshots expose exact occupied bin cells
- persistent inbound hold clears when bin capacity returns

Add:

- worker unload from dock to conveyor
- label gate behavior
- inbound scan gate behavior
- smart loop injection
- generic bin drop logic
- temporary loop recirculation
- dock-side hold on persistent saturation

**Exit criteria:**

- packages move correctly from receiving dock to bins
- labeling occurs before inbound system scan
- loop does not inject into blocked space
- bins fill and compact according to the front-pick rule
- saturation behavior is stable

### Phase 3: Robot Storage Flow

**Status:** Complete

Implemented:

- robot pickup from bins
- pickup confirmation scan
- bin compaction after pickup
- schedule-aware storage placement
- rack and slot inventory truth
- package-location lookup in dashboard snapshots keyed by package ID

**Exit criteria:**

- packages leave bins and enter storage correctly
- exact location tracking is reliable
- stored location truth is queryable by package ID

### Phase 4: Outbound Retrieval And Dock Flow

**Status:** Complete

Implemented:

- outbound demand from stored inventory
- combined-score package selection
- robot retrieval from racks
- outbound placement band handoff
- placement-band injection into the outbound conveyor
- checkout gate scan-out
- outbound worker unload from conveyor to dock
- dock hard-stop behavior
- upstream backpressure when dock-end unload is blocked
- outbound flow visibility in dashboard/frame snapshots

**Exit criteria:**

- packages travel from storage to outbound docks correctly
- checkout scan occurs before worker dock handoff
- dock blockage propagates visible upstream backpressure

### Phase 5: Predictive Flow Control

**Status:** Complete

Implemented:

- full-shift demand model
- near-term forecast weighting
- forecast mismatch pressure scoring
- critical-chain detection
- conveyor release control
- outbound retrieval delay logic
- proactive dock hold before sustained loop/bin saturation
- loop merge metering based on live outbound and loop pressure
- dynamic store-vs-retrieve task prioritization
- predictive-flow state exposed in control snapshots

**Exit criteria:**

- the system slows or rebalances before jams form
- critical-chain protection is visible and explainable

---

## 12. Baseline Verification Checklist

The rebuild is not complete until the following are verifiable:

- Static layout verification for left inbound, middle racks, right outbound, and bottom-edge dock placement
- Verification that the inbound conveyor contains both a label gate and an inbound scan gate
- Verification that the loop conveyor and 18 generic bins are positioned correctly
- Verification that each bin has capacity 3
- Verification that bins use front-pick behavior with compaction toward the pickup side
- Verification that robots scan at bin pickup and log exact rack/slot storage location
- Verification that outbound flow uses a single outbound conveyor with a checkout gate
- Verification that robots place outbound packages onto the placement band adjacent to the conveyor
- Verification that checkout scan occurs before worker unload to outbound dock
- Verification that blocked outbound dock handoff creates upstream backpressure
- Verification that no pack-table, shipping-conveyor, or exception-area behaviors remain in the baseline rebuild spec
