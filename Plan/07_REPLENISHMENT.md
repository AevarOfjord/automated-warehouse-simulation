# Replenishment System

## Purpose

Replenishment moves packages from buffer racks to primary racks during idle periods, keeping primary racks stocked so outbound fulfillment tasks can be served quickly without routing through the buffer.

---

## Trigger Conditions

A replenishment task is generated when ALL of the following are true:

1. A primary rack's stock level is at or below `REPLENISHMENT_THRESHOLD` (default: 2)
2. The buffer racks contain at least one package of the matching item type
3. The primary rack has at least one empty slot (not all slots reserved)
4. No replenishment task already exists for this rack (pending or assigned)
5. At least one robot is idle OR all current tasks are RETRIEVE tasks (replenishment should not pre-empt inbound storage)

Condition 5 ensures replenishment only runs when robots have spare capacity — it should never delay higher-priority tasks.

---

## Replenishment Check

Called after every task completion:

```javascript
function checkReplenishment(state) {
  for (const rack of state.primaryRacks) {
    if (rack.stockLevel > REPLENISHMENT_THRESHOLD) continue;
    if (replenishTaskExistsFor(rack.id, state.tasks)) continue;

    // Find matching item in buffer
    const bufferSlot = findBufferItem(rack.itemType, state);
    if (!bufferSlot) continue;

    // Find empty slot in primary rack
    const targetSlot = findEmptySlot(rack.id, state);
    if (!targetSlot) continue;

    // Check robot availability
    const idleRobots = state.robots.filter(r => r.state === 'IDLE');
    const onlyRetrieveTasks = state.tasks
      .filter(t => t.status === 'ASSIGNED')
      .every(t => t.type === 'RETRIEVE');

    if (idleRobots.length === 0 && !onlyRetrieveTasks) continue;

    // Generate task
    createReplenishTask(rack, bufferSlot, targetSlot, state);
  }
}
```

---

## Replenishment Priority

Replenishment has the lowest priority of all three task types. The fleet manager processes task queues in this order:

1. RETRIEVE tasks (outbound fulfillment)
2. STORE tasks (inbound storage)
3. REPLENISH tasks

A replenishment task is only assigned to a robot if no higher-priority task is pending for that robot.

---

## Visual Indication

When a primary rack triggers replenishment:
- Rack border changes to pulsing yellow/amber
- A small arrow icon appears on the rack pointing toward the buffer
- The event log shows: "Replenishment triggered: Item B (rack B at 2/5)"

When the replenishment robot is moving:
- Path is drawn as a dashed amber line on the canvas
- A small "R" badge appears on the robot

When replenishment completes:
- Rack border returns to normal (green if now above threshold)
- Event log: "Replenishment complete: Item B stored in rack B-1"

---

## Buffer Drain Scenario

If the buffer is heavily used (many primary racks go low simultaneously) and buffer slots run out:

1. Inbound packages that would have gone to buffer instead join WAITING_INBOUND queue
2. Dashboard shows: "Buffer full — N packages waiting"
3. As soon as any replenishment task completes (freeing a buffer slot), a waiting inbound package is reassigned

This creates a natural feedback loop that mirrors real warehouse operations.

---

## Metrics Tracked

- Total replenishment tasks completed
- Average time from replenishment trigger to completion
- Buffer utilization over time (line chart)
- Number of times outbound was blocked waiting for replenishment

---

## Constants

```javascript
const REPLENISHMENT = {
  THRESHOLD: 2,                    // trigger when rack stock <= this
  CHECK_INTERVAL_TICKS: 10,        // check every 10 ticks (1 sim-second)
  MAX_SIMULTANEOUS_REPLENISH: 2,   // never generate more than 2 replenish tasks at once
};
```
