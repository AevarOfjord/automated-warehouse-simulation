# Warehouse Layout

## Grid

- Width: 32 cells
- Height: 24 cells
- Cell size (rendering): 24px per cell
- Canvas size: 768 x 576 px

Coordinate system: (col, row) with (0,0) at top-left. Col increases rightward. Row increases downward.

---

## Zones

| Zone | Position | Size | Color |
|------|----------|------|-------|
| Inbound dock | col 28-30, row 20-22 | 3x3 | Green |
| Outbound dock | col 28-30, row 1-3 | 3x3 | Blue |
| Primary racks A-J | See rack table below | 3x5 each | Item color |
| Buffer rack BUF-1 | col 25-27, row 1-5 | 3x5 | Gray |
| Buffer rack BUF-2 | col 25-27, row 7-11 | 3x5 | Gray |
| Aisles | All remaining cells | — | Light gray |
| Outer walls | Border of grid | 1 cell thick | Dark gray |

---

## Primary Rack Positions

Racks are arranged in a 3-column, 4-row grid on the left side of the warehouse. At simulation start, item types A-J are assigned to rack positions based on their randomly generated popularity scores. The most popular item goes to the rack position closest to the outbound dock (upper right of the rack area). Least popular goes furthest away (lower left).

### Rack position slots (before popularity assignment)

| Position | Col | Row | Distance to outbound dock (approx) |
|----------|-----|-----|--------------------------------------|
| P1 (closest) | 18-20 | 1-5 | ~12 cells |
| P2 | 13-15 | 1-5 | ~17 cells |
| P3 | 8-10 | 1-5 | ~22 cells |
| P4 | 18-20 | 7-11 | ~14 cells |
| P5 | 13-15 | 7-11 | ~18 cells |
| P6 | 8-10 | 7-11 | ~22 cells |
| P7 | 18-20 | 13-17 | ~17 cells |
| P8 | 13-15 | 13-17 | ~21 cells |
| P9 | 8-10 | 13-17 | ~24 cells |
| P10 (furthest) | 3-5 | 13-17 | ~28 cells |

Distance is Manhattan distance from the rack's pickup cell (front of rack, aisle-facing) to the outbound dock cell.

### ABC Slotting Assignment

At simulation start:
1. Generate random popularity weights for items A-J (uniform random 1-100, then normalize)
2. Sort items by popularity descending
3. Assign most popular item to P1, second most popular to P2, etc.
4. Store the mapping: `itemType -> rackPosition`
5. This mapping is fixed for the entire simulation run

The popularity weights are displayed in the metrics panel and determine which items are requested more frequently by the outbound event generator.

---

## Rack Structure

Each rack is a 3x5 block of cells:
- 3 cells wide (col direction)
- 5 cells tall (row direction)
- Front face (aisle-facing) is the pickup/dropoff point for robots
- Each cell = one storage slot

For a rack at (col_start, row_start):
- Slots are numbered 0-4 (top to bottom)
- Robot pickup/deposit point = (col_start + 1, row_start - 1) — the cell directly in front of the rack in the aisle
- Slot visual positions: col_start+1, rows row_start through row_start+4

Racks face the nearest aisle. All racks on the right half of the warehouse face right (toward outbound dock). All racks on the left half face right as well (toward the main aisle).

---

## Aisle Network

Main horizontal aisles (2 cells wide):
- Row 0-1 (top border aisle)
- Row 6-7 (between rack rows 1 and 2)
- Row 12-13 (between rack rows 2 and 3)
- Row 18-19 (between rack rows 3 and bottom)
- Row 22-23 (bottom border aisle)

Main vertical aisles (2 cells wide):
- Col 0-1 (left border)
- Col 6-7 (between rack column 1 and 2)
- Col 11-12 (between rack columns 2 and 3)
- Col 16-17 (between rack column 3 and buffer)
- Col 21-22 (between buffer racks and dock area)
- Col 30-31 (right border)

All aisle cells are navigable. Rack cells and wall cells are not navigable.

---

## Navigable Cell Map

A cell is navigable if:
- It is not a wall (border)
- It is not occupied by a rack (primary or buffer)
- It is not the inbound or outbound dock interior (robots enter only the front cell of each dock)

The CBS planner uses a precomputed navigability boolean grid. Build this once at simulation init and cache it.

---

## Visual Color Scheme

| Element | Color |
|---------|-------|
| Background / floor | #F5F5F0 |
| Outer walls | #2C2C2A |
| Aisle | #E8E6DF |
| Rack background | #D3D1C7 |
| Rack slot (empty) | #B4B2A9 |
| Rack slot (occupied) | Item color (see below) |
| Inbound dock | #27500A |
| Outbound dock | #0C447C |
| Buffer rack | #5F5E5A |
| Robot 0 | #D85A30 (coral) |
| Robot 1 | #1D9E75 (teal) |
| Robot 2 | #534AB7 (purple) |
| Carried package | Bright version of robot color |

### Item Type Colors

| Item | Color |
|------|-------|
| A | #E24B4A (red) |
| B | #EF9F27 (amber) |
| C | #639922 (green) |
| D | #378ADD (blue) |
| E | #D85A30 (coral) |
| F | #1D9E75 (teal) |
| G | #534AB7 (purple) |
| H | #D4537E (pink) |
| I | #888780 (gray) |
| J | #BA7517 (dark amber) |

---

## Dock Behavior

### Inbound Dock
- Position: col 29, row 21 (single cell — robot destination)
- Packages appear here as colored squares when generated
- Robot enters this cell, waits 1 simulated second (pickup animation), then carries package
- Max 3 packages queued visually at dock (stack display if more)

### Outbound Dock
- Position: col 29, row 2 (single cell — robot destination)
- Robot enters this cell, waits 1 simulated second (deposit animation), package disappears
- Completed order count increments in metrics
