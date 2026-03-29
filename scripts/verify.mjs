import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const storeModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'simulation', 'createSimulationStore.js')).href;

function runPytest() {
  const python = path.join(repoRoot, '.venv', 'bin', 'python');
  const result = spawnSync(python, ['-m', 'pytest', 'backend/tests', '-q'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(result.status, 0, `pytest failed:\n${result.stdout}\n${result.stderr}`);
}

function runVitest() {
  const result = spawnSync('node', ['--test', '--test-concurrency=1', 'src/app/createDashboardShellStore.test.js', 'src/simulation/createSimulationStore.test.js', 'src/renderers/createWarehouseRenderer.test.js'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(result.status, 0, `frontend unit tests failed:\n${result.stdout}\n${result.stderr}`);
}

function flushPromises() {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

async function runRuntimeAdapterVerification() {
  const calls = [];
  const idleDockModes = { 'DOCK-1': 'idle' };
  const frameResponses = [
    {
      snapshotId: 2,
      generatedAtMs: 2000,
      currentTick: 2,
      simulationSeconds: 0.2,
      dockModes: { 'DOCK-1': 'delivery' },
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [{ id: 'A', stockLevel: 0, slots: [] }],
      bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }],
    },
    {
      snapshotId: 1,
      generatedAtMs: 1000,
      currentTick: 1,
      simulationSeconds: 0.1,
      dockModes: { 'DOCK-1': 'idle' },
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [{ id: 'A', stockLevel: 0, slots: [] }],
      bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }],
    },
    {
      snapshotId: 3,
      generatedAtMs: 3000,
      currentTick: 3,
      simulationSeconds: 0.3,
      dockModes: { 'DOCK-1': 'pickup' },
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [{ id: 'A1', stockLevel: 0, slots: [] }],
      bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }],
    },
    {
      snapshotId: 4,
      generatedAtMs: 4000,
      currentTick: 0,
      simulationSeconds: 0,
      dockModes: idleDockModes,
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [{ id: 'A1', stockLevel: 0, slots: [] }],
      bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }],
    },
  ];
  const dashboardResponse = {
    currentTick: 3,
    simulationSeconds: 0.3,
    dockModes: idleDockModes,
    warehouse: { width: 44, height: 19, cellSize: 24, canvasWidth: 1056, canvasHeight: 456, truckDocks: [{ id: 'DOCK-1', label: 'D1', colStart: 3, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 3, row: 15 }, { col: 4, row: 15 }, { col: 5, row: 15 }, { col: 6, row: 15 }], serviceCells: [{ col: 3, row: 14 }, { col: 4, row: 14 }, { col: 5, row: 14 }, { col: 6, row: 14 }] }], parkingSpots: [] },
    primaryRacks: [],
    bufferRacks: [],
    inboundQueue: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    popularity: {},
    metrics: {
      inboundReceived: 0,
      outboundCompleted: 0,
      replenishmentsCompleted: 0,
      totalThroughput: 0,
      totalRobotDistance: 0,
      packagesInTransit: 0,
      robotsActive: 0,
      cbsConflictsResolved: 0,
      totalReplans: 0,
      avgNodesExpanded: 0,
      longestPath: 0,
      throughputHistory: [],
      bufferUtilizationHistory: [],
      robotUtilization: [],
      queueDepth: { inbound: 0, outbound: 0, waitingInbound: 0, waitingOutbound: 0 },
      racksAtThreshold: 0,
      stockSummary: { primary: 0, buffer: 0 },
      avgRobotUtilization: 0,
      slotting: { weightedAssignedDistance: 0, randomBaselineDistance: 0, gainPercent: 0 },
    },
    eventLog: [],
  };
  const healthResponses = [
    { status: 'ok', paused: false, speed: 1, currentTick: 2 },
    { status: 'ok', paused: true, speed: 1, currentTick: 2 },
    { status: 'ok', paused: false, speed: 1, currentTick: 3 },
    { status: 'ok', paused: false, speed: 4, currentTick: 3 },
    { status: 'ok', paused: false, speed: 4, currentTick: 0 },
  ];
  const fallbackFrameResponse = {
    snapshotId: 99,
    generatedAtMs: 99000,
    currentTick: 0,
    simulationSeconds: 0,
    dockModes: idleDockModes,
    robots: [],
    inboundQueue: [],
    outboundQueue: [],
    primaryRacks: [{ id: 'A1', stockLevel: 0, slots: [] }],
    bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }],
  };
  const fallbackHealthResponse = { status: 'ok', paused: false, speed: 4, currentTick: 0 };

  globalThis.fetch = async (url) => {
    const parsed = new URL(String(url));
    const pathWithQuery = `${parsed.pathname}${parsed.search}`;
    calls.push(pathWithQuery);
    return {
      ok: true,
      status: 200,
      statusText: 'OK',
      async json() {
        if (pathWithQuery === '/frame') {
          return frameResponses.shift() ?? fallbackFrameResponse;
        }
        if (pathWithQuery === '/dashboard') {
          return dashboardResponse;
        }
        if (pathWithQuery === '/health') {
          return healthResponses.shift() ?? fallbackHealthResponse;
        }
        if (pathWithQuery === '/pause') {
          return { ...fallbackFrameResponse, snapshotId: 5, generatedAtMs: 5000 };
        }
        if (pathWithQuery === '/resume') {
          return { ...fallbackFrameResponse, snapshotId: 6, generatedAtMs: 6000 };
        }
        if (pathWithQuery === '/speed?value=4') {
          return { ...fallbackFrameResponse, snapshotId: 7, generatedAtMs: 7000 };
        }
        if (pathWithQuery === '/reset') {
          return { snapshotId: 8, generatedAtMs: 8000, currentTick: 0, simulationSeconds: 0, dockModes: idleDockModes, robots: [], inboundQueue: [], outboundQueue: [], primaryRacks: [{ id: 'A', stockLevel: 0, slots: [] }], bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [] }] };
        }
        return dashboardResponse;
      },
    };
  };

  const { createSimulationStore } = await import(storeModuleUrl);
  const store = createSimulationStore();
  const appliedSnapshots = [];
  store.subscribeFrame(() => {
    appliedSnapshots.push(store.getFrame().currentSnapshot.snapshotId);
  });

  store.start();
  await new Promise((resolve) => setTimeout(resolve, 10));
  await flushPromises();
  assert(calls.includes('/frame'), 'store should poll frame snapshots');
  assert(calls.includes('/dashboard'), 'store should fetch dashboard snapshots');
  assert(calls.includes('/health'), 'store should fetch health snapshots');
  assert.equal(store.getFrame().currentSnapshot.snapshotId, 2, 'store should apply the first live frame');

  await store.refresh();
  await flushPromises();
  await store.refresh();
  await flushPromises();
  assert.equal(store.getFrame().currentSnapshot.snapshotId, 3, 'store should discard stale frame snapshots and keep the newest');

  await store.pause();
  await flushPromises();
  await store.resume();
  await flushPromises();
  await store.setSpeed(4);
  await flushPromises();
  await store.reset();
  await flushPromises();
  store.stop();

  assert(appliedSnapshots.includes(2), 'frame subscribers should receive applied snapshots');
  assert(calls.includes('/pause'), 'store should proxy pause');
  assert(calls.includes('/resume'), 'store should proxy resume');
  assert(calls.includes('/speed?value=4'), 'store should proxy speed changes');
  assert(calls.includes('/reset'), 'store should proxy reset');
}

function runImportCleanupVerification() {
  const search = spawnSync('rg', ['-n', 'cppSimulationRuntime|native/src|warehouse_server|warehouse_core', 'src', 'Makefile', 'README.md'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(search.status, 1, `unexpected native-runtime references remain:\n${search.stdout}`);
}

runPytest();
runVitest();
await runRuntimeAdapterVerification();
runImportCleanupVerification();

console.log('Backend, frontend unit, and runtime verification passed.');
