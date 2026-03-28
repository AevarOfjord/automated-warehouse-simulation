# Robot State Machine

## States

```
IDLE
 │
 │  task assigned by fleet manager
 ▼
MOVING_TO_PICKUP
 │
 │  arrived at pickup cell
 ▼
PICKING                (duration: PICKUP_DURATION_TICKS)
 │
 │  pickup complete
 ▼
MOVING_TO_DEPOSIT
 │
 │  arrived at deposit cell
 ▼
DEPOSITING             (duration: DEPOSIT_DURATION_TICKS)
 │
 │  deposit complete
 ▼
IDLE
```

---

## Robot Data Structure

```javascript
{
  id: 0,                          // 0, 1, or 2
  state: 'IDLE',
  cell: { col: 15, row: 12 },    // current grid cell
  path: [ ...cells ],             // CBS-assigned path, cells remaining
  task: null,                     // current Task object or null
  carryingPackage: null,          // Package object or null
  actionTimer: 0,                 // ticks remaining in PICKING/DEPOSITING
  totalDistanceTraveled: 0,       // cumulative cells moved (for metrics)
  tasksCompleted: 0,              // total tasks completed
  color: '#D85A30',               // robot display color
  // Animation
  pixelPos: { x: 360, y: 288 }, // current pixel position for smooth rendering
  targetPixelPos: { x, y },      // pixel position of next cell
}
```

---

## State Transition Logic

```javascript
function robotTick(robot, state) {
  switch (robot.state) {

    case 'IDLE':
      // Fleet manager will assign a task externally
      // Nothing to do here
      break;

    case 'MOVING_TO_PICKUP':
      if (robot.path.length === 0) {
        // Arrived at pickup cell
        robot.state = 'PICKING';
        robot.actionTimer = PICKUP_DURATION_TICKS;
      } else {
        advanceAlongPath(robot);
      }
      break;

    case 'PICKING':
      robot.actionTimer--;
      if (robot.actionTimer <= 0) {
        // Pick up the package
        robot.carryingPackage = claimPackage(robot.task, state);
        robot.path = getPathToDeposit(robot, state); // CBS path to deposit cell
        robot.state = 'MOVING_TO_DEPOSIT';
      }
      break;

    case 'MOVING_TO_DEPOSIT':
      if (robot.path.length === 0) {
        robot.state = 'DEPOSITING';
        robot.actionTimer = DEPOSIT_DURATION_TICKS;
      } else {
        advanceAlongPath(robot);
      }
      break;

    case 'DEPOSITING':
      robot.actionTimer--;
      if (robot.actionTimer <= 0) {
        completeTask(robot, state);
        robot.carryingPackage = null;
        robot.task = null;
        robot.state = 'IDLE';
        robot.tasksCompleted++;
      }
      break;
  }
}
```

---

## Path Advancement

```javascript
function advanceAlongPath(robot) {
  // Move one step along path every TICKS_PER_CELL ticks
  robot.moveTimer = (robot.moveTimer || 0) + 1;
  if (robot.moveTimer >= TICKS_PER_CELL) {
    robot.moveTimer = 0;
    const nextCell = robot.path.shift();
    robot.cell = nextCell;
    robot.totalDistanceTraveled++;
    robot.targetPixelPos = cellToPixel(nextCell);
  }

  // Smooth pixel interpolation for rendering
  robot.pixelPos = lerp(robot.pixelPos, robot.targetPixelPos, 0.3);
}
```

---

## Task Claim and Complete

```javascript
function claimPackage(task, state) {
  if (task.type === 'STORE') {
    // Remove from inbound dock queue
    state.inboundQueue = state.inboundQueue.filter(
      p => p.packageId !== task.packageId
    );
    return state.packages[task.packageId];
  }
  if (task.type === 'RETRIEVE' || task.type === 'REPLENISH') {
    // Clear the source slot
    storageManager.clearSlot(task.sourceSlotId);
    return state.packages[task.packageId];
  }
}

function completeTask(robot, state) {
  const task = robot.task;

  if (task.type === 'STORE' || task.type === 'REPLENISH') {
    // Place package in target slot
    storageManager.fillSlot(task.targetSlotId, robot.carryingPackage);
  }

  if (task.type === 'RETRIEVE') {
    // Package delivered to outbound dock
    state.metrics.outboundCompleted++;
    state.metrics.totalThroughput++;
    // Remove the order from outbound queue
    state.outboundQueue = state.outboundQueue.filter(
      o => o.orderId !== task.orderId
    );
    // Destroy the package
    delete state.packages[task.packageId];
  }

  task.status = 'COMPLETE';
  task.completedAt = state.currentTick;

  // Log to event log
  logEvent(state, task);

  // Trigger replenishment check
  replenishmentManager.check(state);
}
```

---

## Rendering

Robots are rendered on the Canvas as colored circles with a direction indicator. When carrying a package, a smaller colored square appears above the robot circle.

```javascript
function drawRobot(ctx, robot, cellSize) {
  const { x, y } = robot.pixelPos;
  const r = cellSize * 0.4;

  // Robot body
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = robot.color;
  ctx.fill();
  ctx.strokeStyle = darken(robot.color, 0.3);
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Robot ID label
  ctx.fillStyle = '#fff';
  ctx.font = `bold ${cellSize * 0.4}px sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(robot.id, x, y);

  // Carried package indicator
  if (robot.carryingPackage) {
    const pkgColor = ITEM_COLORS[robot.carryingPackage.itemType];
    ctx.fillStyle = pkgColor;
    ctx.fillRect(x - 5, y - r - 10, 10, 10);
    ctx.strokeStyle = darken(pkgColor, 0.4);
    ctx.lineWidth = 1;
    ctx.strokeRect(x - 5, y - r - 10, 10, 10);
  }
}
```

---

## Robot Idle Positioning

When idle, robots move to their nearest "home" cell — a designated waiting area at the intersection of the nearest main aisles. This keeps them out of the way of working robots and reduces CBS conflicts.

Home cells:
- Robot 0: col 22, row 21 (near inbound dock, bottom right aisle)
- Robot 1: col 22, row 12 (center aisle intersection)
- Robot 2: col 22, row 2  (near outbound dock, top right aisle)

When a robot becomes idle, if it is not at its home cell, the fleet manager generates a "return home" movement using single-robot A* (not CBS — idle robots yield to working robots).

---

## Constants

```javascript
const ROBOT = {
  TICKS_PER_CELL: 5,             // movement speed (0.5 sim-seconds per cell at 10 ticks/sec)
  PICKUP_DURATION_TICKS: 10,     // 1 sim-second to pick up
  DEPOSIT_DURATION_TICKS: 10,    // 1 sim-second to deposit
  PIXEL_LERP_SPEED: 0.25,        // smooth animation interpolation factor
};
```
