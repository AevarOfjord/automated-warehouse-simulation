import assert from 'node:assert/strict';
import test from 'node:test';

import {
  createRendererStats,
  createWarehouseRenderer,
  interpolateRobots,
  readRendererStats,
  renderRendererFrame,
  selectInterpolatedRenderState,
} from './createWarehouseRenderer.js';

function createCanvas() {
  const context = {
    fillStyle: '#000',
    strokeStyle: '#000',
    lineWidth: 1,
    font: '',
    textAlign: 'left',
    textBaseline: 'alphabetic',
    shadowColor: '#000',
    shadowBlur: 0,
    clearRect() {},
    fillRect() {},
    strokeRect() {},
    beginPath() {},
    moveTo() {},
    lineTo() {},
    stroke() {},
    arc() {},
    fill() {},
    save() {},
    restore() {},
    setLineDash() {},
    fillText() {},
    translate() {},
    rotate() {},
    closePath() {},
    setTransform() {},
  };

  return {
    width: 0,
    height: 0,
    style: {},
    getContext() {
      return context;
    },
  };
}

function createDashboardState() {
  return {
    warehouse: {
      width: 46,
      height: 19,
      cellSize: 24,
      canvasWidth: 1104,
      canvasHeight: 456,
      truckDocks: [
        {
          id: 'DOCK-1',
          label: 'D1',
          colStart: 5,
          rowStart: 16,
          width: 4,
          height: 3,
          handoffCells: [{ col: 5, row: 15 }, { col: 6, row: 15 }, { col: 7, row: 15 }, { col: 8, row: 15 }],
          serviceCells: [{ col: 5, row: 14 }, { col: 6, row: 14 }, { col: 7, row: 14 }, { col: 8, row: 14 }],
        },
      ],
      receivingStaging: {
        label: 'Receiving staging',
        cells: [{ col: 5, row: 13 }, { col: 6, row: 13 }, { col: 7, row: 13 }, { col: 8, row: 13 }],
        serviceCells: [{ col: 5, row: 12 }, { col: 6, row: 12 }, { col: 7, row: 12 }, { col: 8, row: 12 }],
      },
      chargingArea: {
        label: 'Charging',
        cells: [{ col: 45, row: 4 }, { col: 45, row: 5 }, { col: 45, row: 6 }, { col: 45, row: 7 }],
        serviceCells: [{ col: 45, row: 4 }, { col: 45, row: 5 }],
        queueCells: [{ col: 45, row: 6 }, { col: 45, row: 7 }],
      },
      maintenanceArea: {
        label: 'Maintenance',
        cells: [{ col: 0, row: 7 }, { col: 0, row: 8 }, { col: 0, row: 9 }, { col: 0, row: 10 }, { col: 0, row: 11 }],
        serviceCells: [{ col: 0, row: 7 }, { col: 0, row: 8 }, { col: 0, row: 9 }],
        queueCells: [{ col: 0, row: 10 }, { col: 0, row: 11 }],
      },
      oneWayAisles: [{ row: 5, colStart: 4, colEnd: 41, direction: 'east' }],
      chokePoints: [{ col: 18, row: 5 }],
      workerPriorityCrossings: [{ id: 'CROSS-1', label: 'West crossing', cells: [{ col: 10, row: 11 }], bufferCells: [{ col: 9, row: 11 }] }],
      slowZones: [{ id: 'ZONE-STATION', label: 'Station apron', cells: [{ col: 5, row: 12 }] }],
      sharedAreas: [{ id: 'AREA-STATIONS', label: 'Worker handoff corridor', cells: [{ col: 5, row: 12 }] }],
      parkingSpots: [{ col: 1, row: 0 }, { col: 44, row: 14 }],
    },
    dockModes: { 'DOCK-1': 'idle' },
    primaryRacks: [],
    bufferRacks: [],
    stagedInbound: [],
    congestionHeatmap: [],
    workers: [],
    safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 },
  };
}

function createRobot(id, x, y, targetX = x + 24) {
  return {
    id,
    color: '#d85a30',
    cell: { col: 0, row: 0 },
    plannedPath: [{ col: 0, row: 0 }, { col: 1, row: 0 }],
    pixelPos: { x, y },
    targetPixelPos: { x: targetX, y },
    task: null,
    carryingPackage: null,
    batteryState: {
      levelPercent: 80,
      status: 'working',
      dispatchable: true,
      charging: false,
    },
    health: {
      status: 'ok',
      fault: '',
      blockedTicks: 0,
      maintenanceRemainingTicks: 0,
      degraded: false,
    },
  };
}

function withGlobals(overrides, callback) {
  const previous = new Map();
  for (const [key, value] of Object.entries(overrides)) {
    previous.set(key, globalThis[key]);
    globalThis[key] = value;
  }
  try {
    callback();
  } finally {
    for (const [key, value] of previous.entries()) {
      if (value === undefined) {
        delete globalThis[key];
      } else {
        globalThis[key] = value;
      }
    }
  }
}

test('interpolateRobots blends robot positions between snapshots', () => {
  const previousSnapshot = {
    snapshotId: 1,
    dockModes: { 'DOCK-1': 'delivery' },
    robots: [createRobot(0, 12, 12)],
    workers: [],
    safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 },
  };
  const currentSnapshot = {
    snapshotId: 2,
    dockModes: { 'DOCK-1': 'pickup' },
    robots: [createRobot(0, 36, 24)],
    workers: [],
    safetySummary: { activeCrossingId: 'CROSS-1', activeCrossingLabel: 'West crossing', slowZoneLoad: 1, sharedAreaBlocks: 0, workerPriorityStops: 1 },
  };

  assert.deepEqual(interpolateRobots(previousSnapshot, currentSnapshot, 0.5)[0].pixelPos, {
    x: 24,
    y: 18,
  });
});

test('selectInterpolatedRenderState uses snapshot timing for interpolation', () => {
  const renderState = selectInterpolatedRenderState(
    {
      previousSnapshot: { snapshotId: 1, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
      currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
      previousReceivedAtMs: 100,
      currentReceivedAtMs: 200,
    },
    createDashboardState(),
    250,
  );

  assert.equal(renderState.currentTick, 10);
  assert.equal(renderState.dockModes['DOCK-1'], 'delivery');
  assert.deepEqual(renderState.robots[0].pixelPos, { x: 24, y: 12 });
});

test('renderer seam and factory api expose draw stats', () => {
  const backgroundCanvas = createCanvas();
  const foregroundCanvas = createCanvas();
  const stats = createRendererStats();
  const renderStateRef = {
    lastRackSig: '',
    lastWarehouse: null,
    lastDockModeSig: '',
  };
  const performanceStub = {
    now() {
      performanceStub.calls += 1;
      if (performanceStub.calls === 1) {
        return 0;
      }
      if (performanceStub.calls === 2) {
        return 20;
      }
      return 5;
    },
    calls: 0,
  };

  withGlobals({ performance: performanceStub }, () => {
    renderRendererFrame({
      backgroundCanvas,
      foregroundCanvas,
      frameState: {
        previousSnapshot: { snapshotId: 1, dockModes: { 'DOCK-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        previousReceivedAtMs: 100,
        currentReceivedAtMs: 200,
      },
      dashboardState: createDashboardState(),
      timestamp: 250,
      stats,
      renderStateRef,
      dpr: 1,
    });
  });

  assert.deepEqual(readRendererStats(stats), {
    framesRendered: 1,
    staticRedraws: 1,
    droppedFrames: 1,
    droppedFrameRatio: 1,
    averageDrawMs: 20,
    lastDrawMs: 20,
  });

  let rafCallback = null;
  const store = {
    getFrame() {
      return {
        previousSnapshot: { snapshotId: 1, dockModes: { 'DOCK-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        previousReceivedAtMs: 100,
        currentReceivedAtMs: 200,
        lastAppliedSnapshotId: 2,
      };
    },
    getDashboard() {
      return createDashboardState();
    },
    subscribeFrame() {
      return () => {};
    },
    subscribeDashboard() {
      return () => {};
    },
  };

  withGlobals({
    performance: { now: () => 5 },
    window: {
      devicePixelRatio: 1,
      requestAnimationFrame(callback) {
        rafCallback = callback;
        return 1;
      },
      cancelAnimationFrame() {},
    },
  }, () => {
    const renderer = createWarehouseRenderer({ backgroundCanvas, foregroundCanvas, store });
    rafCallback?.(250);
    assert.equal(renderer.readStats().framesRendered, 1);
    renderer.dispose();
  });
});
