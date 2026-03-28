# Automated Warehouse

Autonomous warehouse fulfillment simulation built with React, Canvas, and plain JavaScript. The system runs entirely in the browser: inbound packages arrive, outbound orders are generated, three robots coordinate through Conflict-Based Search (CBS), and the dashboard exposes throughput, utilization, queue pressure, and replenishment behavior in real time.

## Features

- Browser-only simulation with no backend or install-time services
- 32x24 warehouse layout with a fixed alphabetical rack grid across 10 primary racks and 2 buffer racks
- Three autonomous robots executing `STORE`, `RETRIEVE`, and `REPLENISH` tasks
- Conflict-free multi-robot path planning with CBS and time-expanded A*
- Live metrics for throughput, planner load, rack occupancy, queue depth, and event history
- GitHub Pages-ready Vite build configured for `/Automated-Warehouse/`

## Architecture

- `src/simulation/warehouse.js`: warehouse geometry, rack placement, navigability grid
- `src/simulation/storageManager.js`: slot assignment, reservations, primary/buffer behavior, and popularity weighting
- `src/simulation/cbsPlanner.js`: CBS high-level search and conflict detection
- `src/simulation/robot.js`: robot state machine, pickup/deposit timing, task completion
- `src/simulation/fleetManager.js`: task generation, prioritization, assignment, replanning
- `src/simulation/simulationEngine.js`: simulation loop, event application, metrics snapshots
- `src/components/*`: canvas renderer, controls, metrics, rack cards, event log

## Algorithms

### Conflict-Based Search

The fleet manager replans all active robots together whenever assignments or goals change. A root node plans each robot independently, conflicts are detected in the joint plan, and child nodes add robot-specific constraints until the planner finds a conflict-free set of paths.

### Demand Weighting

Item popularity is randomized at startup and drives inbound/outbound demand rates. The rack layout remains fixed in alphabetical order so the warehouse stays visually legible while the metrics still show how demand concentration affects travel distance.

### Replenishment

When a primary rack drops to the replenishment threshold and matching stock exists in the buffer, the system creates low-priority replenishment work without pre-empting higher-priority outbound and inbound tasks.

## Development

```bash
npm install
npm run dev
```

Make targets are available if you want one-command setup and launch:

```bash
make install   # create/update .venv and sync npm dependencies
make venv      # open a subshell with .venv activated
make run       # start the Vite dev server without reinstalling dependencies
make clean     # remove dist and node_modules for a fresh reinstall
```

If npm install ever gets stuck or feels unusually slow, use:

```bash
make clean
make install
```

Run tests:

```bash
npm test
```

Build for production:

```bash
npm run build
```

Deploy to GitHub Pages:

```bash
npm run deploy
```

The Pages build is configured for the current repository path, so the app should publish to:

`https://aevarofjord.github.io/Automated-Warehouse/`

## Notes

- The original planning documents remain in `Plan/` and were used as the implementation source of truth.
- The build currently emits a bundle size warning because Recharts is included in the main client bundle; this does not block deployment, but code-splitting would be the next optimization pass.
