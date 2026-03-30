# Warehouse Automation Simulation — Project Overview

> Historical note: this document describes the original browser-only project concept. For current forward-looking planning, use [`../11_AMAZON_STYLE_SYSTEM_ROADMAP.md`](../11_AMAZON_STYLE_SYSTEM_ROADMAP.md) as the master reference.

## Purpose

A browser-based, fully autonomous warehouse fulfillment simulation demonstrating multi-robot coordination, conflict-free path planning, ABC slotting optimization, and proactive inventory replenishment. Built as a portfolio project targeting warehouse automation and autonomous systems engineering roles.

The simulation runs continuously with no user input required. Packages arrive at the inbound dock and are automatically stored. Outbound orders are automatically generated and fulfilled. Three robots coordinate using Conflict-Based Search (CBS) to navigate without collisions. The user controls simulation speed and watches the system operate.

Everything runs in the browser. No install, no server. Hosted on GitHub Pages — shareable via a single URL.

---

## Documents in This Repository

| File | Contents |
|------|----------|
| `00_PROJECT_OVERVIEW.md` | This file |
| `01_WAREHOUSE_LAYOUT.md` | Grid, rack positions, zones, coordinate system |
| `02_STORAGE_SYSTEM.md` | Primary racks, buffer racks, ABC slotting, slot management |
| `03_EVENT_SYSTEM.md` | Inbound/outbound event generation, queues, priority |
| `04_FLEET_MANAGER.md` | Task allocation, robot assignment, priority logic |
| `05_CBS_PLANNER.md` | Conflict-Based Search algorithm — full specification |
| `06_ROBOT_STATE_MACHINE.md` | Per-robot states, transitions, animation |
| `07_REPLENISHMENT.md` | Buffer rack logic, replenishment triggers, thresholds |
| `08_FRONTEND.md` | React architecture, Canvas rendering, UI components |
| `09_METRICS.md` | Live metrics, charts, event log |
| `10_CODING_AGENT_TASKS.md` | Explicit task list for coding agent |

---

## System Summary

### Physical Layout
- 32x24 cell grid
- 10 primary racks (A-J), each holding one item type, 5 slots each
- 2 buffer racks (BUF-1, BUF-2), mixed item types, 5 slots each
- Inbound dock — lower right
- Outbound dock — upper right
- Aisles 2 cells wide between all racks

### Robots
- 3 identical differential-drive robots
- Each runs an independent state machine
- All coordinated by the fleet manager via CBS

### Item Types
- 10 item types: A through J
- Each has a dedicated primary rack
- Popularity scores assigned randomly at simulation start (used for ABC slotting)

### Task Types (priority order)
1. Outbound fulfillment — retrieve item from storage, deliver to outbound dock
2. Inbound storage — collect item from inbound dock, store in primary or buffer rack
3. Replenishment — move item from buffer rack to primary rack (background task)

### Key Algorithms
- Conflict-Based Search (CBS) — optimal multi-agent pathfinding
- ABC slotting — primary rack positions assigned by item popularity
- Greedy nearest-robot assignment — fleet manager assigns tasks to closest available robot
- Proactive replenishment — triggered when primary rack drops below threshold

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| UI framework | React 18 |
| Rendering | HTML5 Canvas API |
| Simulation engine | JavaScript (runs entirely in browser) |
| Path planning | CBS implemented in JavaScript |
| State management | React useReducer + useRef |
| Charts | Recharts |
| Hosting | GitHub Pages |
| Build tool | Vite |

No backend. No WebSocket. No ROS2. Pure client-side JavaScript.

---

## Repository Structure

```
warehouse-sim/
├── README.md
├── index.html
├── package.json
├── vite.config.js
├── docs/
│   └── (all .md planning files)
├── src/
│   ├── main.jsx
│   ├── App.jsx
│   ├── simulation/
│   │   ├── warehouse.js
│   │   ├── eventGenerator.js
│   │   ├── storageManager.js
│   │   ├── fleetManager.js
│   │   ├── cbsPlanner.js
│   │   ├── robot.js
│   │   ├── replenishment.js
│   │   └── simulationEngine.js
│   ├── components/
│   │   ├── WarehouseCanvas.jsx
│   │   ├── MetricsPanel.jsx
│   │   ├── EventLog.jsx
│   │   ├── SpeedControl.jsx
│   │   └── RackStatus.jsx
│   └── utils/
│       ├── pathfinding.js
│       ├── geometry.js
│       └── colors.js
└── public/
    └── favicon.ico
```

---

## Definition of Done

1. Simulation runs continuously and autonomously with no user input
2. Three robots navigate without ever occupying the same cell simultaneously
3. Inbound packages are stored in correct primary racks (or buffer if full)
4. Outbound orders are fulfilled from correct primary racks (or buffer if primary empty)
5. Replenishment runs automatically during idle periods
6. Speed control works from 0.5x to 20x
7. Live metrics update in real time
8. Hosted on GitHub Pages and accessible via URL
9. README explains the system, algorithms, and design decisions
