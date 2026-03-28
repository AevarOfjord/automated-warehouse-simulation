# Metrics and Event Log

## Live Metrics

All metrics update every simulation tick and are displayed in the MetricsPanel component.

### Throughput Chart
- X axis: simulation time (rolling 60-second window)
- Y axis: packages processed per minute (outbound completions)
- Line chart, updates every 5 simulation seconds
- Shows throughput trend over time — should stabilize around (60 / OUTBOUND_MEAN_INTERVAL) packages/min

### Robot Utilization
Per robot, displayed as a horizontal bar:
```
utilization = (ticks_in_non_idle_states / total_ticks_elapsed) * 100
```
Target: all three robots at 60-80% utilization in steady state. If one robot is consistently at 100%, tasks are not being distributed evenly — check assignment logic.

### Queue Depth
- Inbound queue: count of packages at inbound dock waiting for pickup
- Outbound queue: count of orders waiting to be fulfilled
- Waiting inbound: count blocked due to full storage
- Waiting outbound: count blocked due to empty stock

High waiting counts indicate the system is under stress. This is expected during bursts — the simulation should recover.

### CBS Metrics
- Total conflicts detected (vertex + edge)
- Total replanning events
- Average CBS tree nodes expanded per replan
- Longest path found (cells)

These numbers tell the story of how hard the planner is working. Interesting to mention in interviews: "the CBS planner resolved an average of X conflicts per minute while maintaining zero robot collisions."

### Storage Overview
- Total packages in primary racks: N/50
- Total packages in buffer racks: N/10
- Packages in transit (on robots): 0-3
- Racks at replenishment threshold: count

### Task Counters (running totals)
- Inbound packages received
- Outbound orders fulfilled
- Replenishment tasks completed
- Total robot distance traveled (cells)

---

## Rack Status Grid

12 cards, one per rack, displayed below the canvas:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Rack A    Rack B    Rack C    Rack D    Rack E    Rack F                │
│ Item: A   Item: B   Item: C   Item: D   Item: E   Item: F               │
│ ████░ 4/5 ███░░ 3/5 ██░░░ 2/5 █████ 5/5 ░░░░░ 0/5 ████░ 4/5            │
│ Pop: #1   Pop: #3   Pop: #7   Pop: #2   Pop: #8   Pop: #4               │
│                     [REPL]             [EMPTY!]                         │
└─────────────────────────────────────────────────────────────────────────┘
```

Each card shows:
- Rack ID and assigned item type
- Stock level bar (5 segments)
- Stock count (N/5)
- Popularity rank (#1 = most popular)
- Status badge: [REPL] = replenishment pending, [EMPTY!] = zero stock / orders blocked

Buffer racks (BUF-1, BUF-2) show:
- Total occupancy (N/5)
- Item type breakdown (e.g. "A:2 C:1 G:2")

---

## Event Log

Scrolling feed of the 50 most recent events, newest at top:

```
[12:34.5]  R1 → Retrieved Item A from A-2 → outbound dock  ✓
[12:33.1]  R0 → Stored Item C at C-3
[12:32.8]  Replenishment: Item E triggered (rack at 1/5)
[12:32.1]  Outbound order: Item A (ord_0089)
[12:31.4]  Inbound arrival: Item C (pkg_0142)
[12:30.9]  R2 → Replenish: moved Item E from BUF1-2 to E-1
[12:29.3]  WARNING: Rack E empty — outbound order ord_0085 queued
[12:28.7]  R0 → Retrieved Item B from B-0 → outbound dock  ✓
```

Color coding:
- White: normal events
- Green: task completions
- Amber: replenishment events
- Red: warnings (empty stock, full buffer)
- Blue: new arrivals/orders

---

## Simulation Info Bar

Displayed above the canvas:

```
Sim time: 00:04:32  |  Speed: 5x  |  Packages in: 47  |  Packages out: 41  |  Robots: 3 active
```

---

## End-of-Session Summary (optional, Week 4)

When user clicks "Export Results", generate a JSON summary:

```javascript
{
  simulationDuration: 600,          // sim-seconds
  throughput: {
    inbound: 74,
    outbound: 68,
    replenishments: 23,
  },
  robotStats: [
    { id: 0, utilization: 0.82, distanceTraveled: 1240, tasksCompleted: 31 },
    { id: 1, utilization: 0.71, distanceTraveled: 1050, tasksCompleted: 27 },
    { id: 2, utilization: 0.68, distanceTraveled: 980,  tasksCompleted: 26 },
  ],
  cbsStats: {
    conflictsResolved: 147,
    totalReplans: 84,
    avgNodesExpanded: 12.3,
  },
  slottingStats: {
    popularityRanking: { A: 1, D: 2, B: 3, ... },
    avgOutboundTravelDistance: 14.2,   // cells
    estimatedRandomTravelDistance: 18.7, // cells (baseline)
    slottingEfficiencyGain: '24%',
  },
}
```

The slotting efficiency gain is the headline number — it demonstrates that the ABC slotting optimization measurably reduced robot travel time compared to random rack assignment.
