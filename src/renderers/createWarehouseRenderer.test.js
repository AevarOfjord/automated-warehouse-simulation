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
      width: 44,
      height: 19,
      cellSize: 24,
      canvasWidth: 1056,
      canvasHeight: 456,
      truckDocks: [
        {
          id: 'DOCK-1',
          label: 'D1',
          colStart: 3,
          rowStart: 16,
          width: 4,
          height: 3,
          handoffCells: [{ col: 3, row: 15 }, { col: 4, row: 15 }, { col: 5, row: 15 }, { col: 6, row: 15 }],
          serviceCells: [{ col: 3, row: 14 }, { col: 4, row: 14 }, { col: 5, row: 14 }, { col: 6, row: 14 }],
        },
      ],
      parkingSpots: [],
    },
    dockModes: { 'DOCK-1': 'idle' },
    primaryRacks: [],
    bufferRacks: [],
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
  };
  const currentSnapshot = {
    snapshotId: 2,
    dockModes: { 'DOCK-1': 'pickup' },
    robots: [createRobot(0, 36, 24)],
  };

  assert.deepEqual(interpolateRobots(previousSnapshot, currentSnapshot, 0.5)[0].pixelPos, {
    x: 24,
    y: 18,
  });
});

test('selectInterpolatedRenderState uses snapshot timing for interpolation', () => {
  const renderState = selectInterpolatedRenderState(
    {
      previousSnapshot: { snapshotId: 1, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], outboundQueue: [] },
      currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], outboundQueue: [] },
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
        previousSnapshot: { snapshotId: 1, dockModes: { 'DOCK-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], outboundQueue: [] },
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
        previousSnapshot: { snapshotId: 1, dockModes: { 'DOCK-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'DOCK-1': 'delivery' }, robots: [createRobot(0, 36, 12)], currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], outboundQueue: [] },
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
