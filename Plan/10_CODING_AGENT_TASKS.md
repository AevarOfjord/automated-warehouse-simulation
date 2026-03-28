# Coding Agent Task List

Work through tasks in order. Do not skip ahead. Each task builds on the previous one. Read the referenced .md file before starting each task — it contains the full specification.

---

## Task 1 — Project Scaffold

**Reference:** `08_FRONTEND.md`

Create the project structure:

```bash
npm create vite@latest warehouse-sim -- --template react
cd warehouse-sim
npm install recharts
npm install --save-dev gh-pages
```

Create all files and directories from the repository structure in `00_PROJECT_OVERVIEW.md`. Files can be empty stubs at this stage — just create the correct structure.

Set up `vite.config.js` with `base: '/warehouse-sim/'`.

Set up `package.json` with the deploy script.

**Acceptance criteria:**
- `npm run dev` starts the dev server with no errors
- A blank white page loads in the browser

---

## Task 2 — Warehouse Grid and Layout

**Reference:** `01_WAREHOUSE_LAYOUT.md`

Implement `src/simulation/warehouse.js`:

```javascript
export function createWarehouse() {
  // Returns the complete warehouse data structure:
  // - navigability grid (32x24 boolean array)
  // - rack definitions (positions, pickup cells, slot cells)
  // - dock cell positions
  // - aisle cell positions
}
```

Implement `src/utils/geometry.js`:
```javascript
export function cellToPixel(col, row, cellSize=24) { ... }
export function manhattanDistance(a, b) { ... }
export function isNavigable(col, row, navigabilityGrid) { ... }
```

Implement `WarehouseCanvas.jsx` with static rendering only (no robots yet):
- Draw floor, walls, rack outlines, dock zones, aisle areas
- Draw rack labels (A-J, BUF-1, BUF-2)
- Draw dock labels ("INBOUND", "OUTBOUND")
- Use color scheme from `01_WAREHOUSE_LAYOUT.md`

**Acceptance criteria:**
- Warehouse renders correctly at 768x576px
- 10 primary racks visible in correct positions
- 2 buffer racks visible near top-right
- Inbound dock bottom-right, outbound dock top-right
- All aisles clearly visible between racks

---

## Task 3 — A* Pathfinding (Single Robot)

**Reference:** `05_CBS_PLANNER.md` (low-level planner section)

Implement `src/utils/pathfinding.js`:

```javascript
export function aStar(start, goal, navigabilityGrid, constraints = []) {
  // Time-expanded A* as specified in 05_CBS_PLANNER.md
  // Returns array of {col, row} cells from start to goal
  // Returns null if no path exists
}
```

Write unit tests (in a `__tests__` folder or inline) that verify:
- Simple straight-line path found
- Path correctly routes around a wall/rack
- Returns null when goal is unreachable
- Respects constraints (does not visit constrained cell at constrained time)

**Acceptance criteria:**
- aStar finds correct paths in all test cases
- Path never enters a non-navigable cell
- Constraints are respected

---

## Task 4 — CBS Planner (Multi-Robot)

**Reference:** `05_CBS_PLANNER.md` (full algorithm)

Implement `src/simulation/cbsPlanner.js`:

```javascript
export function CBS(robots, goals, navigabilityGrid) {
  // Full CBS implementation as specified in 05_CBS_PLANNER.md
  // robots: array of {id, cell}
  // goals: object {robotId: goalCell}
  // Returns: object {robotId: path} or null
}
```

Key helper functions to implement in the same file:
- `findFirstConflict(paths)` — vertex and edge conflict detection
- `MinHeap` class — priority queue for CBS open list
- `sumPathLengths(paths)` — cost function

Write tests for conflict detection:
- Two robots on same cell at same time → conflict detected
- Two robots swapping positions → edge conflict detected
- Three robots, no conflicts → null returned
- Three robots, one conflict → correct robot pair identified

**Acceptance criteria:**
- CBS returns conflict-free paths for 3 robots in all test cases
- No two robots occupy the same cell at the same time in returned paths
- No swap conflicts in returned paths
- Runs in under 50ms for typical warehouse scenarios

---

## Task 5 — ABC Slotting and Storage Manager

**Reference:** `02_STORAGE_SYSTEM.md`

Implement `src/simulation/storageManager.js`:

```javascript
export function createStorageManager(warehouse) {
  // Returns object with methods:
  // initABCSlotting() → assigns items to rack positions by popularity
  // findStorageSlot(itemType) → finds best empty slot for incoming item
  // findItemSlot(itemType) → finds a slot containing this item type
  // findBufferItem(itemType) → finds this item type in buffer racks
  // findEmptySlotInRack(rackId) → finds empty slot in specific rack
  // reserveSlot(slotId, packageId) → marks slot as reserved
  // fillSlot(slotId, package) → marks slot as occupied with package
  // clearSlot(slotId) → marks slot as empty
  // getStockLevel(rackId) → count of occupied slots in rack
}
```

Implement popularity-weighted random item selection as specified in `03_EVENT_SYSTEM.md`.

**Acceptance criteria:**
- ABC slotting assigns most popular items to closest rack positions to outbound dock
- `findStorageSlot` returns buffer slot when primary rack is full
- `findStorageSlot` returns null when both primary and buffer are full
- `findItemSlot` correctly retrieves from primary before buffer
- Slot reservation prevents double-assignment

---

## Task 6 — Robot State Machines

**Reference:** `06_ROBOT_STATE_MACHINE.md`

Implement `src/simulation/robot.js`:

```javascript
export function createRobot(id, startCell, color) {
  return {
    id, color,
    state: 'IDLE',
    cell: startCell,
    path: [],
    task: null,
    carryingPackage: null,
    actionTimer: 0,
    moveTimer: 0,
    totalDistanceTraveled: 0,
    tasksCompleted: 0,
    pixelPos: cellToPixel(startCell.col, startCell.row),
    targetPixelPos: cellToPixel(startCell.col, startCell.row),
  };
}

export function robotTick(robot, state) {
  // Full state machine as specified in 06_ROBOT_STATE_MACHINE.md
}
```

Add robot rendering to `WarehouseCanvas.jsx`:
- Colored circle with ID label
- Smooth pixel interpolation between cells
- Carried package indicator
- Path visualization (translucent lines)

**Acceptance criteria:**
- Robot spawns at correct start cell
- Robot moves smoothly along a manually assigned path
- State transitions correctly through IDLE → MOVING → PICKING → MOVING → DEPOSITING → IDLE
- Carried package indicator appears and disappears correctly

---

## Task 7 — Event Generator

**Reference:** `03_EVENT_SYSTEM.md`

Implement `src/simulation/eventGenerator.js`:

```javascript
export function createEventGenerator(popularity) {
  // Returns object with methods:
  // tick(currentTick) → returns array of new events generated this tick
  // Uses Poisson process (exponential distribution) for timing
  // Uses weighted random selection by popularity
}
```

**Acceptance criteria:**
- Inbound events generated at approximately 1 per 8 simulated seconds
- Outbound events generated at approximately 1 per 6 simulated seconds
- Item type distribution matches popularity weights (verify by running 1000 sim-seconds and checking histogram)

---

## Task 8 — Fleet Manager

**Reference:** `04_FLEET_MANAGER.md`

Implement `src/simulation/fleetManager.js`:

```javascript
export function fleetManagerTick(state) {
  // 1. Generate STORE tasks from inbound queue
  // 2. Generate RETRIEVE tasks from outbound queue
  // 3. Assign pending tasks to idle robots (greedy nearest)
  // 4. Trigger CBS replan when assignments change
  // 5. Check and generate replenishment tasks
}
```

**Acceptance criteria:**
- RETRIEVE tasks always assigned before STORE tasks
- REPLENISH tasks only assigned when no higher-priority tasks pending
- Nearest robot always selected for each task
- CBS replanning triggered after each new assignment
- No task double-assigned to two robots

---

## Task 9 — Replenishment Manager

**Reference:** `07_REPLENISHMENT.md`

Implement `src/simulation/replenishment.js`:

```javascript
export function checkReplenishment(state) {
  // Check all primary racks
  // Generate REPLENISH tasks as specified in 07_REPLENISHMENT.md
}
```

**Acceptance criteria:**
- Replenishment triggered when rack drops to or below threshold (2)
- Replenishment only runs when buffer has matching item
- No duplicate replenishment tasks for same rack
- Replenishment correctly moves item from buffer slot to primary rack slot

---

## Task 10 — Simulation Engine Integration

**Reference:** `08_FRONTEND.md` (SimulationEngine section)

Implement `src/simulation/simulationEngine.js` — the main loop that:
1. Calls event generator
2. Calls fleet manager
3. Ticks all robots
4. Checks replenishment
5. Updates all metrics
6. Returns updated state

Integrate into `App.jsx` using `requestAnimationFrame` as specified in `08_FRONTEND.md`.

Implement speed control (0.5x, 1x, 2x, 5x, 10x, 20x) and pause/resume.

**Acceptance criteria:**
- Simulation runs continuously without user input
- All three robots work autonomously
- Speed control changes simulation rate correctly
- Pause stops simulation, resume continues from same state
- No performance issues at 20x speed (60fps maintained)

---

## Task 11 — Metrics Panel and Event Log

**Reference:** `09_METRICS.md`

Implement `MetricsPanel.jsx`, `RackStatusGrid.jsx`, and `EventLog.jsx` as specified in `09_METRICS.md`.

Key metrics to display:
- Throughput chart (Recharts LineChart, rolling 60-second window)
- Per-robot utilization bars
- Queue depth (inbound, outbound, waiting counts)
- CBS conflicts resolved and replan count
- Running task counters

**Acceptance criteria:**
- All metrics update in real time
- Throughput chart shows smooth line
- Rack status grid shows correct stock levels with color coding
- Event log shows last 50 events, newest first
- Replenishment indicators appear correctly on racks

---

## Task 12 — Polish and Deploy

1. Add initial stock to warehouse at startup (2 packages per primary rack)
2. Add 3 packages to inbound queue at startup
3. Verify no visual glitches at any speed setting
4. Add README.md with:
   - Project description
   - Live demo link
   - Algorithm explanations (CBS, ABC slotting, replenishment)
   - Architecture diagram
   - Screenshot or GIF
5. Deploy to GitHub Pages: `npm run deploy`
6. Verify live URL works and simulation loads correctly

**Acceptance criteria:**
- Live URL accessible in browser with no install
- Simulation starts immediately on page load
- Looks professional — clean layout, readable fonts, consistent colors
- README explains the project clearly for a technical recruiter

---

## Task Order Summary

| Task | Priority | Depends On |
|------|----------|------------|
| 1 — Scaffold | CRITICAL | Nothing |
| 2 — Grid + Canvas | CRITICAL | Task 1 |
| 3 — A* pathfinding | CRITICAL | Task 2 |
| 4 — CBS planner | CRITICAL | Task 3 |
| 5 — Storage manager | HIGH | Task 2 |
| 6 — Robot state machine | HIGH | Tasks 3, 4 |
| 7 — Event generator | HIGH | Task 5 |
| 8 — Fleet manager | HIGH | Tasks 4, 5, 6, 7 |
| 9 — Replenishment | MEDIUM | Tasks 5, 8 |
| 10 — Simulation integration | HIGH | Tasks 6, 7, 8 |
| 11 — Metrics + UI | MEDIUM | Task 10 |
| 12 — Polish + Deploy | LOW | All above |

Start with Task 1. The CBS planner (Task 4) is the hardest — budget extra time for it.
