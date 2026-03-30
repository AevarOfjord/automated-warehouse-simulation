# Fleet Manager

## Overview

The fleet manager is the central coordinator. Every simulation tick it inspects the task queues, determines what needs to be done, selects the best robot for each task, and dispatches assignments. It does NOT control robot movement — it only assigns tasks. Robots execute tasks independently via their state machines.

---

## Task Types

```javascript
// Inbound storage task
{
  id: 'task_001',
  type: 'STORE',
  packageId: 'pkg_0042',
  itemType: 'C',
  pickupCell: { col: 29, row: 21 },  // inbound dock
  depositCell: { col: 14, row: 3 },  // target rack slot cell
  targetSlotId: 'C-2',
  assignedRobotId: null,
  status: 'PENDING' | 'ASSIGNED' | 'COMPLETE',
  createdAt: 1234,
  assignedAt: null,
  completedAt: null,
}

// Outbound fulfillment task
{
  id: 'task_002',
  type: 'RETRIEVE',
  orderId: 'ord_0019',
  itemType: 'A',
  packageId: 'pkg_0011',
  pickupCell: { col: 19, row: 4 },   // source rack slot cell
  depositCell: { col: 29, row: 2 },  // outbound dock
  sourceSlotId: 'A-0',
  assignedRobotId: null,
  status: 'PENDING' | 'ASSIGNED' | 'COMPLETE',
  createdAt: 1235,
  assignedAt: null,
  completedAt: null,
}

// Replenishment task
{
  id: 'task_003',
  type: 'REPLENISH',
  itemType: 'B',
  packageId: 'pkg_0033',
  pickupCell: { col: 26, row: 2 },   // buffer rack slot cell
  depositCell: { col: 14, row: 8 },  // primary rack slot cell
  sourceSlotId: 'BUF1-2',
  targetSlotId: 'B-1',
  assignedRobotId: null,
  status: 'PENDING' | 'ASSIGNED' | 'COMPLETE',
  createdAt: 1236,
  assignedAt: null,
  completedAt: null,
}
```

---

## Fleet Manager Main Loop

Runs every simulation tick:

```javascript
function fleetManagerTick(state) {
  // 1. Check for newly idle robots
  const idleRobots = state.robots.filter(r => r.state === 'IDLE');
  if (idleRobots.length === 0) return; // nothing to do

  // 2. Build prioritized task list
  const pendingTasks = [
    ...state.tasks.filter(t => t.status === 'PENDING' && t.type === 'RETRIEVE'),
    ...state.tasks.filter(t => t.status === 'PENDING' && t.type === 'STORE'),
    ...state.tasks.filter(t => t.status === 'PENDING' && t.type === 'REPLENISH'),
  ];

  if (pendingTasks.length === 0) return;

  // 3. Assign tasks to idle robots (greedy nearest)
  const assignedRobotIds = new Set();
  for (const task of pendingTasks) {
    const availableRobots = idleRobots.filter(r => !assignedRobotIds.has(r.id));
    if (availableRobots.length === 0) break;

    const bestRobot = nearestRobot(availableRobots, task.pickupCell);
    assignTask(task, bestRobot);
    assignedRobotIds.add(bestRobot.id);
  }

  // 4. Re-run CBS planner for all active robots
  replanAllRobots(state);
}
```

---

## Nearest Robot Selection

```javascript
function nearestRobot(robots, targetCell) {
  return robots.reduce((best, robot) => {
    const dist = manhattanDistance(robot.cell, targetCell);
    return dist < manhattanDistance(best.cell, targetCell) ? robot : best;
  });
}

function manhattanDistance(a, b) {
  return Math.abs(a.col - b.col) + Math.abs(a.row - b.row);
}
```

Manhattan distance is used for assignment decisions (fast). CBS uses true pathfinding distances for actual routing.

---

## Task Generation

### STORE task generation
Triggered when: inbound queue has packages AND storage has available slots

```javascript
function generateStoreTasks(state) {
  for (const pkg of state.inboundQueue) {
    if (taskAlreadyExists(pkg.packageId)) continue;

    const targetSlot = storageManager.findStorageSlot(pkg.itemType);
    if (!targetSlot) continue; // all slots full, package waits

    // Reserve the slot immediately to prevent double-assignment
    storageManager.reserveSlot(targetSlot.id, pkg.packageId);

    createTask({
      type: 'STORE',
      packageId: pkg.packageId,
      itemType: pkg.itemType,
      pickupCell: INBOUND_DOCK_CELL,
      depositCell: targetSlot.cell,
      targetSlotId: targetSlot.id,
    });
  }
}
```

### RETRIEVE task generation
Triggered when: outbound queue has orders AND matching stock exists

```javascript
function generateRetrieveTasks(state) {
  for (const order of state.outboundQueue) {
    if (taskAlreadyExists(order.orderId)) continue;

    const sourceSlot = storageManager.findItemSlot(order.itemType);
    if (!sourceSlot) continue; // out of stock, order waits

    // Reserve the slot (mark as being retrieved)
    storageManager.reserveSlot(sourceSlot.id, null);

    createTask({
      type: 'RETRIEVE',
      orderId: order.orderId,
      itemType: order.itemType,
      packageId: sourceSlot.packageId,
      pickupCell: sourceSlot.cell,
      depositCell: OUTBOUND_DOCK_CELL,
      sourceSlotId: sourceSlot.id,
    });
  }
}
```

### REPLENISH task generation
Triggered when: a primary rack is at or below threshold AND buffer has matching item AND no robot is already replenishing this rack AND no pending store task will fill this rack

```javascript
function generateReplenishTasks(state) {
  for (const rack of state.primaryRacks) {
    if (rack.stockLevel > REPLENISHMENT_THRESHOLD) continue;
    if (replenishTaskExistsFor(rack.id)) continue;

    const bufferSlot = storageManager.findBufferItem(rack.itemType);
    if (!bufferSlot) continue;

    const targetSlot = storageManager.findEmptySlotInRack(rack.id);
    if (!targetSlot) continue;

    storageManager.reserveSlot(bufferSlot.id, null);
    storageManager.reserveSlot(targetSlot.id, bufferSlot.packageId);

    createTask({
      type: 'REPLENISH',
      itemType: rack.itemType,
      packageId: bufferSlot.packageId,
      pickupCell: bufferSlot.cell,
      depositCell: targetSlot.cell,
      sourceSlotId: bufferSlot.id,
      targetSlotId: targetSlot.id,
    });
  }
}
```

---

## CBS Replanning Trigger

CBS replanning is triggered whenever:
- A new task is assigned to a robot
- A robot completes a task and becomes idle
- A robot's path is blocked (detected during execution)

Replanning computes conflict-free paths for ALL currently active robots simultaneously. See `05_CBS_PLANNER.md` for algorithm details.

---

## Constants

```javascript
const FLEET = {
  ROBOT_COUNT: 3,
  REPLAN_ON_CONFLICT: true,
  MAX_TASKS_IN_FLIGHT: 9,        // 3 tasks per robot max
  ASSIGNMENT_INTERVAL_TICKS: 5,  // re-check assignments every 5 ticks
};
```
