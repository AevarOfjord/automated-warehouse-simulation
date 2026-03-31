# Split-Flow Warehouse Rebuild Plan

> **Purpose:** This document is the target template for rebuilding the warehouse simulation from a known-good git base. It defines the desired layout, operating model, safety boundaries, control logic, and the sequence for rebuilding the system.

**Goal:** Rebuild the simulator around a cleaner split-flow warehouse with conveyor-centered inbound handling, robot-managed storage and retrieval, human-operated pack/ship areas, and predictive workload control that prevents jams before they happen.

**Architecture:** Use a split-flow hall with bottom-edge docks only. Inbound workers unload to a smart conveyor and loop feeding generic bins. Robots move packages between bins and racks, and later from racks to outbound packing flow. A predictive controller coordinates conveyors, robot priorities, worker pacing, and floater assignment using a full-shift forecast with higher confidence in the near term.

**Tech Stack:** Python simulation engine, FastAPI backend, React/Vite frontend, renderer/store runtime

---

## 1. Target Warehouse Shape

### Hall Type

- Split-flow hall
- Bottom-edge docks only
- Wide aisles and lower storage density
- Two parallel transfer lanes through the middle of the warehouse

### Bottom Edge Layout

From left to right:

1. Receiving Dock 1
2. Receiving Dock 2
3. Charging/home row for 8 robots
4. Two maintenance/service spots on the right side of the charging row, separated by a 2-column gap
5. Shipping Dock 1
6. Shipping Dock 2

### Major Zones

- Bottom-left: receiving docks and inbound worker unload zone
- Above receiving docks: straight inbound conveyor and receiving staging
- Left/center-left: inbound loop conveyor with 15 generic bins attached along one loop side
- Center-left to center: main storage rack field with wide aisles
- Middle of the rack field: two directional transfer-lane pairs between rack levels
- Right-side vertical band: pick, pack, ship stations stacked top-to-bottom
- Lower-right near pack/ship: late-stage exception area
- Bottom-right: shipping conveyor feed and shipping docks

---

## 1A. Rack Field Topology

### Rack Shape

- There are 18 racks total
- Racks are arranged as 6 racks per level across 3 levels
- Each rack is a physical 2D footprint:
  - 1 cell wide
  - 5 cells tall
- Example footprint:
  - `Rack A1` occupies column 12 and rows 4, 5, 6, 7, 8

### Rack Spacing

- There are 2 empty columns between neighboring racks
- All 6 racks in a level are equal in size and spacing
- Robots can access every rack from both left and right sides

### Level Structure

- The top rack level sits relatively high in the hall
- The 3 rack levels are separated by two transfer-lane pairs
- Each separator is 2 rows tall:
  - first row moves left
  - second row moves right
- The same lane-direction pattern is used for both separators

### Travel Structure

- There are no internal vertical corridors through the rack field
- Robots move between rack levels by traveling around the outer edges
- The rack field should remain visually regular and symmetrical

### Example Logical Topology

This is the intended pattern, not a final locked global coordinate map:

```text
Level 1 racks
  6 equal racks across

Transfer separator 1
  row A: left
  row B: right

Level 2 racks
  6 equal racks across

Transfer separator 2
  row A: left
  row B: right

Level 3 racks
  6 equal racks across
```

### Storage Intent

- All levels are part of the same storage field
- Slotting is schedule-aware and workload-aware
- Faster future retrieval should get better storage positions
- The rack topology should support this through slot quality, not through different rack shapes

### ASCII Warehouse Map

This is a high-level planning sketch, not a final per-cell coordinate map:

```text
TOP
+--------------------------------------------------------------------------------------------------+
|                                                                                                  |
|   [ Rack Level 1: 6 racks, equal spacing, 1x5 each ]                                             |
|                                                                                                  |
|   [ Left-moving lane ]                                                                           |
|   [ Right-moving lane ]                                                                          |
|                                                                                                  |
|   [ Rack Level 2: 6 racks, equal spacing, 1x5 each ]                                             |
|                                                                                                  |
|   [ Left-moving lane ]                                                                           |
|   [ Right-moving lane ]                                                                          |
|                                                                                                  |
|   [ Rack Level 3: 6 racks, equal spacing, 1x5 each ]                         [ PICK ]            |
|                                                                               [ PACK ]            |
|  [ Inbound Loop + 15 Generic Bins ]                                         [ SHIP ]            |
|  [ Straight Inbound Conveyor ]                                               [ Exception ]       |
|  [ Receiving Staging ]                                                                            |
+--------------------------------------------------------------------------------------------------+
| Receiving 1 | Receiving 2 | C C C C C C C C | _ _ | M M | Shipping 1 | Shipping 2              |
+--------------------------------------------------------------------------------------------------+
BOTTOM
```

Legend:

- `C` = robot charging/home spots (8 total in one row)
- `_ _` = 2-column gap between charging row and maintenance spots
- `M` = maintenance/service spots (2 total)

Flow overview:

```text
Receiving docks
  -> receiving staging
  -> straight inbound conveyor
  -> smart loop
  -> generic bins
  -> robots
  -> storage racks
  -> outbound retrieval
  -> outbound conveyor
  -> pack
  -> shipping conveyor
  -> shipping docks
```

---

## 2. Physical Operating Model

### Inbound Flow

1. Workers unload packages from receiving docks.
2. Packages are placed on a straight inbound conveyor.
3. The straight conveyor includes:
   - an ID labeling gate
   - a scan gate that records package identity in the system
4. The straight conveyor feeds into a loop conveyor.
5. Loop injection is smart:
   - packages are only injected when the target section is clear
   - if the path is blocked, the feeder waits
6. The controller chooses which free bin a passing package should enter.
7. There are 15 generic bins, each with capacity 5.
8. If no bin is available:
   - packages may continue circulating temporarily on the loop
   - if saturation persists, dock-side holding is allowed and should be used

### Bin Behavior

- All 15 bins behave the same
- Bins are generic, not product-dedicated
- Robots pick from bins using one pickup face per bin
- Robots always take the package furthest from the conveyor
- When a package is removed, the other packages in the bin move forward

### Storage Flow

1. Robot picks package from a bin.
2. Robot scans the package identity.
3. The controller chooses a rack slot using workload-aware, schedule-aware slotting.
4. The system stores exact inventory location as:
   - package ID
   - SKU / item type
   - rack ID
   - slot ID

### Outbound Flow

1. The system receives outbound demand from the shift schedule.
2. It locates all matching packages in storage.
3. It selects the best candidate using a combined score:
   - travel cost
   - congestion
   - slot quality
4. Robot retrieves the package from the rack.
5. Robot places it on a dedicated outbound conveyor to the packer area.
6. The outbound conveyor can hold a short queue before the pack table.
7. A worker packs the parcel and applies a shipping label.
8. The worker manually places the packed parcel on a separate shipping conveyor.
9. The shipping conveyor carries parcels to the outbound docks.
10. Outbound dock workers move parcels off the conveyor and onto the shipping docks.

### Outbound Backpressure

- Dock-end behavior is a hard stop
- If the dock handoff point is occupied, the shipping conveyor must stop
- Backpressure should propagate upstream
- The controller is allowed to delay outbound rack retrieval if the outbound side is predicted to jam

---

## 3. Staffing Model

### Fixed Roles

- 2 inbound dock workers
- 1 packer
- 1 pack assistant / floater-support role at human stations
- 2 outbound dock loaders

### Additional Floaters

- 2 floater workers
- Floaters may be reassigned dynamically
- Floaters are restricted to human-operated zones only
- Floaters must never enter robot travel areas or robot handoff areas

### Human Role Boundaries

- Human zones are strict fixed zones
- Humans stay only in:
  - dock unload/load areas
  - pack table area
  - clearly fenced human walkways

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
- Floaters and fixed human workers must not cross into robot travel corridors
- Transfer lanes and rack aisles remain robot-controlled

---

## 6. Inventory Model

### Core Principle

- Inventory is location-managed, not product-home-managed

### What The System Tracks

- package ID
- SKU / item type
- current state
- rack and slot location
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
- straight conveyor occupancy
- loop occupancy
- available bin count
- bin fill levels
- robot availability
- storage backlog
- outbound conveyor occupancy
- pack queue depth
- shipping conveyor blockage
- dock handoff blockage
- shift forecast
- near-term workload forecast confidence

### Allowed Actions

- hold inbound work at the dock
- slow or speed package release onto conveyors
- meter loop injection
- shift robots between stow and retrieval priorities
- delay outbound retrieval from racks
- influence worker pacing in simulation
- reassign floater workers among human-only areas

### Pressure Logic

- Use forecast mismatch scoring
- Compare expected near-term workload against current capacity and backlog
- Detect likely future jams before they occur
- If multiple jams are possible, protect the critical chain first

### Critical Chain Definition

- The critical chain is the end-to-end narrowest link
- Any of these may become the governing bottleneck:
  - dock unload
  - straight conveyor feeder
  - loop/bin system
  - robot availability
  - pack table
  - shipping conveyor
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
- advanced maintenance workflows
- human movement inside robot zones
- complex automated packing systems

These can be added later, but they should not block the rebuild baseline.

---

## 11. Rebuild Sequence

### Phase 1: Static Layout

Build only the physical map:

- split-flow hall shape
- receiving docks
- shipping docks
- straight inbound conveyor
- loop conveyor
- 15 bins
- rack field
- 3 rack levels with 6 racks each
- 2-cell spacing between racks
- two 2-row directional transfer-lane pairs between rack levels
- pick/pack/ship vertical band
- exception area
- charging/home row
- maintenance spots
- human-only zones
- robot-owned zones
- station interfaces

**Exit criteria:**
- layout renders correctly
- cells/zones are consistent
- safety boundaries are explicit in the model

### Phase 2: Inbound Conveyor And Bin Mechanics

Add:

- worker unload to straight conveyor
- label and scan gates
- smart loop injection
- generic bin drop logic
- temporary loop recirculation
- dock-side hold on persistent saturation

**Exit criteria:**
- inbound packages move correctly from dock to bin
- loop does not inject into blocked space
- saturation behavior is stable

### Phase 3: Robot Stow Flow

Add:

- robot pickup from bins
- package scan at pickup
- bin compaction after pickup
- schedule-aware storage placement
- rack/slot inventory truth

**Exit criteria:**
- packages leave bins and enter storage correctly
- exact location tracking is reliable

### Phase 4: Outbound Retrieval And Packing

Add:

- outbound demand from shift schedule
- combined-score package selection
- robot retrieval from racks
- outbound conveyor to pack table
- pack worker flow
- separate shipping conveyor
- dock hard-stop behavior

**Exit criteria:**
- orders can travel from storage to shipping docks
- pack/shipping backpressure propagates correctly

### Phase 5: Predictive Flow Control

Add:

- full-shift demand model
- near-term forecast weighting
- forecast mismatch pressure scoring
- critical-chain detection
- conveyor release control
- outbound retrieval delay
- floater reassignment logic
- worker pacing influence

**Exit criteria:**
- the system slows or rebalances before jams form
- critical-chain protection is visible and explainable

### Phase 6: Visualization And Dashboard

Add or refine:

- workload overlays
- conveyor occupancy views
- bin fill levels
- rack heat / slot quality visualization
- controller decisions and pressure scores
- worker and floater assignments

**Exit criteria:**
- it is easy to understand why the system is slowing, holding, or reassigning work

---

## 12. Validation Checklist

The rebuild target is complete when:

- inbound packages reliably move from dock to conveyor to loop to bins
- robots stow packages from generic bins into location-managed racks
- outbound demand retrieves from the best matching stored package
- pack and shipping flow works with separate conveyors
- dock hard-stop logic produces visible upstream backpressure
- human zones and robot zones remain separated
- the controller uses forecast-aware logic to prevent jams
- the system behaves like a coherent shift, not isolated local mechanics

---

## 13. Implementation Notes

- Keep the first rebuild behavior deterministic and explainable
- Prefer explicit state transitions over hidden heuristics
- Add complexity in the controller only after the physical flow is stable
- Do not reintroduce legacy warehouse assumptions unless they match this template
