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
      width: 38,
      height: 33,
      cellSize: 24,
      canvasWidth: 912,
      canvasHeight: 792,
      truckDocks: [
        {
          id: 'RECV-1',
          label: 'R1',
          dockType: 'receiving',
          colStart: 1,
          rowStart: 30,
          width: 4,
          height: 3,
          handoffCells: [{ col: 1, row: 29 }, { col: 2, row: 29 }, { col: 3, row: 29 }, { col: 4, row: 29 }],
          serviceCells: [{ col: 1, row: 28 }, { col: 2, row: 28 }, { col: 3, row: 28 }, { col: 4, row: 28 }],
        },
      ],
      receivingDocks: [],
      shippingDocks: [],
      receivingStaging: {
        label: 'Receiving staging',
        cells: [{ col: 1, row: 27 }],
        serviceCells: [{ col: 1, row: 26 }],
      },
      chargingArea: {
        label: 'Charging',
        cells: [{ col: 13, row: 32 }, { col: 14, row: 32 }],
        serviceCells: [{ col: 13, row: 32 }],
        queueCells: [{ col: 13, row: 31 }],
      },
      maintenanceArea: {
        label: 'Maintenance',
        cells: [{ col: 23, row: 32 }, { col: 24, row: 32 }],
        serviceCells: [{ col: 23, row: 32 }],
        queueCells: [{ col: 23, row: 31 }],
      },
      oneWayAisles: [{ row: 6, colStart: 3, colEnd: 20, direction: 'west' }],
      chokePoints: [{ col: 3, row: 6 }],
      workerPriorityCrossings: [{ id: 'CROSS-RECV', label: 'Receiving crossing', cells: [{ col: 1, row: 26 }], bufferCells: [{ col: 1, row: 25 }] }],
      slowZones: [{ id: 'ZONE-PACK', label: 'Pack area', cells: [{ col: 33, row: 18 }] }],
      sharedAreas: [{ id: 'AREA-RECV-INTERFACE', label: 'Receiving interface', cells: [{ col: 1, row: 26 }] }],
      parkingSpots: [{ col: 13, row: 32 }, { col: 14, row: 32 }],
      conveyors: [
        { id: 'CONV-INBOUND', label: 'Inbound Conveyor', type: 'straight', cells: [{ col: 10, row: 23 }], direction: 'north', scanGateCell: { col: 10, row: 25 } },
        { id: 'CONV-LOOP', label: 'Loop Conveyor', type: 'loop', cells: [{ col: 2, row: 22 }] },
      ],
      bins: [{ id: 'BIN-1', label: 'Bin 1', cell: { col: 3, row: 21 }, capacity: 5, conveyorFace: { col: 3, row: 22 }, pickupFace: { col: 3, row: 20 } }],
      transferLanes: [{ id: 'LANE-PAIR-1', label: 'Transfer Lane Pair 1', lanes: [{ row: 6, colStart: 3, colEnd: 20, direction: 'west' }] }],
      humanZones: [{ id: 'HUMAN-RECV', label: 'Receiving dock zone', cells: [{ col: 1, row: 27 }] }],
      robotZones: [{ id: 'ROBOT-RACK', label: 'Rack field', cells: [{ col: 4, row: 1 }] }],
      stationInterfaces: [{ id: 'IF-RECV-CONV', label: 'Receiving → Conveyor', humanSide: [{ col: 2, row: 27 }], robotSide: [{ col: 2, row: 26 }] }],
      exceptionArea: { id: 'EXCEPTION', label: 'Exception area', cells: [{ col: 34, row: 26 }] },
    },
    dockModes: { 'RECV-1': 'idle' },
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
    dockModes: { 'RECV-1': 'delivery' },
    robots: [createRobot(0, 12, 12)],
    workers: [],
    safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 },
  };
  const currentSnapshot = {
    snapshotId: 2,
    dockModes: { 'RECV-1': 'delivery' },
    robots: [createRobot(0, 36, 24)],
    workers: [],
    safetySummary: { activeCrossingId: 'CROSS-RECV', activeCrossingLabel: 'Receiving crossing', slowZoneLoad: 1, sharedAreaBlocks: 0, workerPriorityStops: 1 },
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
      currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
      previousReceivedAtMs: 100,
      currentReceivedAtMs: 200,
    },
    createDashboardState(),
    250,
  );

  assert.equal(renderState.currentTick, 10);
  assert.equal(renderState.dockModes['RECV-1'], 'delivery');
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
        previousSnapshot: { snapshotId: 1, dockModes: { 'RECV-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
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
        previousSnapshot: { snapshotId: 1, dockModes: { 'RECV-1': 'idle' }, robots: [createRobot(0, 12, 12)], currentTick: 5, simulationSeconds: 0.5, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
        currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { activeCrossingId: null, activeCrossingLabel: '', slowZoneLoad: 0, sharedAreaBlocks: 0, workerPriorityStops: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], stagedInbound: [], outboundQueue: [] },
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
