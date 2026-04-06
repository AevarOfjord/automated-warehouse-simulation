# Legacy Visual Warehouse

## Purpose

This folder marks the current browser-based warehouse visual stack as a legacy demo surface.

The visual work is being preserved, not discarded.

The new architectural direction is:

- AnyLogic for facility simulation
- this repository as the orchestration/control brain
- the current browser warehouse as a demo, replay, and debugging surface

## Current Visual Stack Manifest

The active visual warehouse implementation currently lives in:

- `src/App.jsx`
- `src/styles.css`
- `src/components/WarehouseCanvas.jsx`
- `src/components/OperationsConsole.jsx`
- `src/components/OperationsBoards.jsx`
- `src/components/MetricsPanel.jsx`
- `src/components/RobotDiagnosticsPanel.jsx`
- `src/components/RackStatusGrid.jsx`
- `src/components/EventLog.jsx`
- `src/renderers/createWarehouseRenderer.js`
- `src/app/createDashboardShellStore.js`
- `src/simulation/createSimulationStore.js`
- `src/adapters/simulationRuntime.js`
- `src/adapters/pythonSimulationRuntime.js`
- `src/utils/geometry.js`
- `src/utils/colors.js`

## Why it is legacy

This UI is useful for:

- local demos
- debugging
- replay
- visual validation
- stakeholder walkthroughs

It is not the right long-term architecture center for a sellable warehouse orchestration product.

## Preservation Rule

Do not delete the current visual stack while the AnyLogic integration is being designed.

Treat it as:

- a demo client
- a debugging client
- a replay client

Not as the primary source of simulation architecture.
