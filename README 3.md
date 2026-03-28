# Automated Warehouse

Autonomous warehouse fulfillment simulation with a React frontend and an in-progress native C++ simulation core. The current web app still runs on the JavaScript runtime, but the repo now includes a native `native/` core scaffold so the planner, state engine, and event model can move out of the browser cleanly.

## Features

- React + Canvas operations frontend
- Native C++ simulation core scaffold under `native/`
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
- `src/adapters/simulationRuntime.js`: runtime boundary between the web UI and whichever simulation backend is active
- `native/src/warehouse_core.cpp`: native C++ state engine scaffold and JSON snapshot emitter
- `native/src/main.cpp`: CLI smoke entrypoint for the native core
- `native/src/server_main.cpp`: tiny native HTTP server that exposes snapshots to the browser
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
make run       # start the Vite dev server
make build-native  # configure and build the C++ core
make run-native    # print a native snapshot after a few ticks
make run-native-server  # serve the native runtime on localhost:8080
```

To run the frontend against the native C++ runtime locally:

```bash
make run-native-server
VITE_SIM_RUNTIME=cpp npm run dev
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

## Migration Notes

- The original planning documents remain in `Plan/` and were used as the implementation source of truth.
- The frontend now imports a simulation adapter instead of binding directly to the JS engine. That is the seam the native runtime will replace.
- The native C++ slice now covers warehouse layout, rack/state snapshots, weighted demand generation, queue/event evolution, and an HTTP transport the browser can poll.
- Task dispatch, robot state progression, replenishment execution, and CBS are still on the JavaScript side.
- The build currently emits a bundle size warning because Recharts is included in the main client bundle; this does not block deployment, but code-splitting would be the next optimization pass.
