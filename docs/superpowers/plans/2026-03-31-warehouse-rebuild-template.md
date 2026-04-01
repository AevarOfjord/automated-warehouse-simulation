# Conveyor-First Warehouse Rebuild Plan

> **Purpose:** This document is the target template for rebuilding the warehouse simulation from a known-good git base. It defines the desired layout, operating model, inventory truth, control logic, and phased rebuild sequence for a conveyor-first split-flow warehouse.

**Goal:** Rebuild the simulator around a simpler warehouse where inbound handling is conveyor-driven on the left, storage is robot-managed in the middle, and outbound flow is conveyor-driven on the right with dock workers completing final handoff at the outbound docks.

**Architecture:** Use a split-flow hall with bottom-edge docks only. Inbound workers unload to receiving staging and a straight inbound conveyor. Packages pass through a label gate and inbound scan gate, enter a left-wall loop conveyor, and are assigned into generic bins. Robots pick from bins, scan and store packages into the central rack field, and later retrieve packages from racks to a right-side outbound conveyor. A checkout gate scans packages out of the warehouse before outbound workers remove them from the conveyor and place them on the outbound docks. Predictive control should prevent jams before they form.

**Tech Stack:** Python simulation engine, FastAPI backend, React/Vite frontend, renderer/store runtime

---

## 1. Target Warehouse Shape

### Hall Type

- Split-flow hall
- Bottom-edge docks only
- Inbound on the left
- Main storage in the middle
- Outbound on the right
- Wide aisles and lower storage density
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
- Above receiving docks: receiving staging
- Left-side vertical run: straight inbound conveyor
- Straight inbound conveyor gates:
  - label gate first
  - inbound scan gate second
- Left wall: loop conveyor
- Immediately right of the loop conveyor: 15 generic bins
- Middle: main storage rack field
- Middle of the rack field: two directional transfer-lane pairs between rack levels
- Right-side vertical band: outbound conveyor with one checkout gate near dock handoff
- Bottom-right: outbound dock worker unload zone and outbound docks

### Modeled Elements

The rebuild baseline should explicitly model these elements:

- `receivingDocks`
- `outboundDocks`
- `receivingStaging`
- `inboundConveyor`
- `labelGate`
- `inboundScanGate`
- `loopConveyor`
- `bins`
- `racks`
- `transferLanes`
- `outboundConveyor`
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
- Robots move between rack levels by traveling around the outer rack-field edges
- The rack field should remain visually regular and symmetrical

### ASCII Warehouse Map

This is a high-level planning sketch, not a locked per-cell coordinate map:

```text
TOP
+--------------------------------------------------------------------------------------------------+
|                                                                                                  |
|  [ Loop Conveyor ] [ 15 Generic Bins ]      [ Rack Level 1: 6 racks ]                           |
|                                                                                                  |
|                                                [ Left-moving lane ]                              |
|                                                [ Right-moving lane ]                             |
|                                                                                                  |
|                                                [ Rack Level 2: 6 racks ]                         |
|                                                                                                  |
|                                                [ Left-moving lane ]                              |
|                                                [ Right-moving lane ]                             |
|                                                                                                  |
|  [ Straight Inbound Conveyor ]                [ Rack Level 3: 6 racks ]      [ Outbound Conv ]  |
|  [ Label Gate ]                                                           [ Checkout Gate ]      |
|  [ Inbound Scan Gate ]                                                                         |
|  [ Receiving Staging ]                                                                         |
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
  -> receiving staging
  -> straight inbound conveyor
  -> label gate
  -> inbound scan gate
  -> left-wall loop conveyor
  -> generic bins
  -> robots
  -> storage racks
  -> outbound retrieval
  -> right-side outbound conveyor
  -> checkout gate
  -> outbound workers
  -> outbound docks
```

---

## 2. Physical Operating Model

### Inbound Flow

1. Inbound workers unload packages from receiving docks.
2. Packages are placed into receiving staging and then onto the straight inbound conveyor.
3. Every package passes through a label gate on the straight inbound conveyor.
4. Every package then passes through an inbound scan gate that records it in system state.
5. The straight conveyor feeds into the left-wall loop conveyor.
6. Loop injection is smart:
   - packages are only injected when the target section is clear
   - if the path is blocked, the feeder waits
7. The controller chooses which free bin a passing package should enter.
8. There are 15 generic bins, each with capacity 5.
9. If no bin is available:
   - packages may continue circulating temporarily on the loop
   - if saturation persists, dock-side holding is allowed and should be used

### Bin Behavior

- All 15 bins behave the same
- Bins are generic, not product-dedicated
- Each bin holds up to 5 packages
- Robots pick from bins using one pickup face per bin
- Robots always take the package closest to the pickup position
- When a package is removed, the remaining packages in the bin compact forward

### Storage Flow

1. Robot picks a package from a bin.
2. Robot performs a pickup confirmation scan before storage.
3. The controller chooses a rack slot using workload-aware and schedule-aware slotting.
4. Robot places the package into the selected rack slot.
5. At storage time, the system records exact inventory truth as:
   - package ID
   - SKU / item type
   - rack ID
   - slot ID
   - current inventory state

### Outbound Flow

1. The system receives outbound demand from stored inventory and shift planning.
2. It locates matching packages in storage.
3. It selects the best package using a combined score that includes:
   - travel cost
   - congestion
   - slot quality
4. Robot retrieves the package from the rack.
5. Robot places it onto the right-side outbound conveyor.
6. The package passes through a checkout gate that scans it out of the warehouse.
7. Outbound dock workers remove the package from the conveyor.
8. Outbound dock workers place the package onto the outbound dock.

### Outbound Backpressure

- Dock-end behavior is a hard stop
- If the dock handoff point is occupied, the outbound conveyor must stop
- Backpressure should propagate upstream
- The controller is allowed to delay outbound rack retrieval if the outbound side is predicted to jam

### Scan Sequence

The baseline scan sequence is:

1. label gate on inbound
2. inbound system scan
3. robot pickup confirmation scan
4. outbound checkout scan

---

## 3. Staffing Model

### Fixed Roles

- 2 inbound dock workers
- 2 outbound dock loaders

### Human Role Boundaries

- Human zones are strict fixed zones
- Humans stay only in:
  - dock unload/load areas
  - receiving staging handoff area
  - outbound conveyor unload area
  - clearly fenced human walkways
- Humans must never enter robot rack aisles, transfer lanes, or robot handoff corridors except at explicit interfaces

---

## 4. Robot Model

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

## 5. Safety Model

### Zone Ownership

- Human areas are strict fixed zones
- Robot areas occupy the rest of the floor
- Robot territory includes fenced station interfaces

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

## 6. Inventory Model

### Core Principle

- Inventory is location-managed, not product-home-managed

### What The System Tracks

- package ID
- SKU / item type
- current inventory state
- rack and slot location when stored
- conveyor/bin location if not stored
- order assignment if allocated

### Storage Placement Policy

- Workload-aware placement
- Schedule-aware slotting
- The system should place likely-soon-to-ship packages in easier/faster locations
- Later-needed packages can be stored deeper in storage
- Current travel and congestion remain secondary factors

### Outbound Selection Policy

- When multiple packages satisfy demand, choose using a combined score
- The score should include:
  - travel time
  - congestion impact
  - slot quality / future storage value

---

## 7. Shift And Demand Model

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

## 8. Predictive Workload Controller

### Optimization Target

- Primary objective: jam prevention
- Secondary objective: smooth, steady throughput

### Controller Inputs

- dock queue depth
- receiving staging occupancy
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

## 9. Default Operational Priorities

### Inbound Versus Outbound Robot Work

- Outbound retrieval wins normally
- Inbound stow may preempt when loop/bin pressure is too high

### Loop Saturation Policy

- Temporary loop recirculation is allowed
- Persistent saturation should trigger dock-side holding

### Generic Bin Assignment

- The controller chooses the best free bin
- The decision may use:
  - local congestion
  - robot accessibility
  - expected downstream stow workload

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

Build only the physical map:

- split-flow hall shape
- receiving docks
- outbound docks
- receiving staging
- straight inbound conveyor
- label gate
- inbound scan gate
- left-wall loop conveyor
- 15 bins
- rack field
- 3 rack levels with 6 racks each
- 2-cell spacing between racks
- two 2-row directional transfer-lane pairs between rack levels
- right-side outbound conveyor
- checkout gate
- charging/home row
- maintenance spots
- human-only zones
- robot-owned zones
- station interfaces

Explicitly exclude:

- pack table
- separate shipping conveyor
- exception area
- exception station

**Exit criteria:**
- layout renders correctly
- cells/zones are consistent
- safety boundaries are explicit in the model

### Phase 2: Inbound Conveyor And Bin Mechanics

Add:

- worker unload onto receiving staging
- worker handoff from staging to straight inbound conveyor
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
- saturation behavior is stable

### Phase 3: Robot Storage Flow

Add:

- robot pickup from bins
- pickup confirmation scan
- bin compaction after pickup
- schedule-aware storage placement
- rack/slot inventory truth

**Exit criteria:**
- packages leave bins and enter storage correctly
- exact location tracking is reliable
- stored location truth is queryable by package ID

### Phase 4: Outbound Retrieval And Dock Flow

Add:

- outbound demand from stored inventory
- combined-score package selection
- robot retrieval from racks
- outbound conveyor placement
- checkout gate scan-out
- outbound worker unload from conveyor to dock
- dock hard-stop behavior

**Exit criteria:**
- packages travel from storage to outbound docks correctly
- checkout scan occurs before worker dock handoff
- dock blockage propagates visible upstream backpressure

### Phase 5: Predictive Flow Control

Add:

- full-shift demand model
- near-term forecast weighting
- forecast mismatch pressure scoring
- critical-chain detection
- conveyor release control
- outbound retrieval delay logic

**Exit criteria:**
- the system slows or rebalances before jams form
- critical-chain protection is visible and explainable

---

## 12. Baseline Verification Checklist

The rebuild is not complete until the following are verifiable:

- Static layout verification for left inbound, middle racks, right outbound, and bottom-edge dock placement
- Verification that the straight inbound conveyor contains both a label gate and an inbound scan gate
- Verification that the loop conveyor and 15 generic bins are positioned correctly and each bin has capacity 5
- Verification that robots scan at bin pickup and log exact rack/slot storage location
- Verification that outbound flow uses a single outbound conveyor with a checkout gate
- Verification that checkout scan occurs before worker unload to outbound dock
- Verification that blocked outbound dock handoff creates upstream backpressure
- Verification that no pack-table, shipping-conveyor, or exception-area behaviors remain in the baseline rebuild spec
