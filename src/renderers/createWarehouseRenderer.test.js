import assert from 'node:assert/strict';
import test from 'node:test';

import {
  createRendererStats,
  createWarehouseRenderer,
  drawDynamicScene,
  interpolateRobots,
  readRendererStats,
  renderRendererFrame,
  robotNeedsWhyStoppedBadge,
  selectInterpolatedRenderState,
  shouldDrawWhyStoppedBadges,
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
    activeInboundTrucks: [],
    waitingInboundTrucks: [],
    outboundBacklogSummary: { orderCount: 0, lineCount: 0, unitsByItemType: {} },
    activeShippingWaves: [],
    dockAssignments: [],
    warehouse: {
      width: 36,
      height: 33,
      cellSize: 24,
      canvasWidth: 904,
      canvasHeight: 832,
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
        cells: [],
        serviceCells: [],
      },
      chargingArea: {
        label: 'Charging',
        cells: [
          { col: 12, row: 26 }, { col: 12, row: 25 }, { col: 12, row: 24 }, { col: 12, row: 23 },
          { col: 15, row: 26 }, { col: 15, row: 25 }, { col: 15, row: 24 }, { col: 15, row: 23 },
          { col: 18, row: 26 }, { col: 18, row: 25 }, { col: 18, row: 24 }, { col: 18, row: 23 },
        ],
        serviceCells: [
          { col: 12, row: 26 }, { col: 12, row: 25 }, { col: 12, row: 24 }, { col: 12, row: 23 },
          { col: 15, row: 26 }, { col: 15, row: 25 }, { col: 15, row: 24 }, { col: 15, row: 23 },
          { col: 18, row: 26 }, { col: 18, row: 25 }, { col: 18, row: 24 }, { col: 18, row: 23 },
        ],
        queueCells: [],
      },
      maintenanceArea: {
        label: 'Maintenance',
        cells: [{ col: 22, row: 32 }, { col: 23, row: 32 }],
        serviceCells: [{ col: 22, row: 32 }, { col: 23, row: 32 }],
        queueCells: [],
      },
      oneWayAisles: [{ row: 7, colStart: 9, colEnd: 26, direction: 'west' }],
      chokePoints: [{ col: 9, row: 7 }],
      slowZones: [],
      parkingSpots: [{ col: 12, row: 26 }, { col: 12, row: 25 }],
      conveyors: [
        {
          id: 'CONV-INBOUND',
          label: 'Inbound Conveyor',
          type: 'straight',
          cells: [{ col: 0, row: 26 }, { col: 0, row: 27 }, { col: 1, row: 27 }, { col: 2, row: 27 }, { col: 3, row: 27 }, { col: 9, row: 27 }],
          direction: 'west',
          labelGateCell: { col: 0, row: 27 },
          scanGateCell: { col: 0, row: 26 },
          loopEntryCell: { col: 0, row: 25 },
        },
        { id: 'CONV-LOOP', label: 'Loop Conveyor', type: 'loop', cells: [{ col: 0, row: 25 }, { col: 0, row: 24 }, { col: 3, row: 25 }] },
        {
          id: 'CONV-OUTBOUND',
          label: 'Outbound Conveyor',
          type: 'outbound',
          cells: [{ col: 35, row: 18 }, { col: 26, row: 27 }, { col: 35, row: 27 }],
          placementCells: [{ col: 34, row: 6 }, { col: 34, row: 22 }],
          checkoutGateCell: { col: 35, row: 26 },
        },
      ],
      bins: [{ id: 'BIN-1', label: 'Bin 1', cell: { col: 4, row: 7 }, cells: [{ col: 4, row: 7 }, { col: 5, row: 7 }, { col: 6, row: 7 }], capacity: 3, conveyorFace: { col: 3, row: 7 }, pickupFace: { col: 7, row: 7 } }],
      transferLanes: [{ id: 'LANE-PAIR-1', label: 'Transfer Lane Pair 1', lanes: [{ row: 7, colStart: 9, colEnd: 26, direction: 'west' }] }],
      humanZones: [{ id: 'HUMAN-RECV', label: 'Receiving dock zone', cells: [{ col: 1, row: 27 }] }],
      robotZones: [{ id: 'ROBOT-RACK', label: 'Rack field', cells: [{ col: 4, row: 1 }] }],
      stationInterfaces: [{ id: 'IF-RECV-CONV', label: 'Receiving → Conveyor', humanSide: [{ col: 2, row: 27 }], robotSide: [{ col: 2, row: 26 }] }],
      exceptionArea: null,
    },
    inboundFlow: {
      dockHold: [],
      straightConveyor: [{ id: 'PKG-1', itemType: 'A', cell: { col: 0, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
      loopConveyor: [{ id: 'PKG-2', itemType: 'B', cell: { col: 0, row: 25 }, labeled: true, scanned: true, loopCycles: 1 }],
      bins: [{
        id: 'BIN-1',
        label: 'Bin 1',
        cell: { col: 4, row: 7 },
        capacity: 3,
        load: 2,
        queuePreview: [{ id: 'PKG-3', itemType: 'C' }, { id: 'PKG-4', itemType: 'D' }],
        occupiedSlots: [
          { id: 'PKG-3', itemType: 'C', cell: { col: 6, row: 7 } },
          { id: 'PKG-4', itemType: 'D', cell: { col: 5, row: 7 } },
        ],
      }],
      persistentHoldActive: false,
      saturationTicks: 0,
    },
    outboundFlow: {
      placementBand: [{ id: 'PKG-6', itemType: 'F', cell: { col: 34, row: 10 }, checkoutScanned: false }],
      conveyor: [{ id: 'PKG-7', itemType: 'G', cell: { col: 35, row: 18 }, checkoutScanned: true }],
      handoffBlocked: false,
      unloadCooldownTicks: 0,
    },
    dockModes: { 'RECV-1': 'idle' },
    primaryRacks: [],
    bufferRacks: [],
    stagedInbound: [],
    congestionHeatmap: [],
    workers: [],
    safetySummary: { slowZoneLoad: 0 },
  };
}

function createRobot(id, x, y, targetX = x + 24) {
  return {
    id,
    color: '#d85a30',
    cell: { col: 0, row: 0 },
    state: 'IDLE',
    plannedPath: [{ col: 0, row: 0 }, { col: 1, row: 0 }],
    pixelPos: { x, y },
    targetPixelPos: { x: targetX, y },
    assignedTaskId: null,
    task: null,
    goalCell: { col: 1, row: 0 },
    blockageReason: '',
    chargingTargetCell: null,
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

function createWorker(overrides = {}) {
  return {
    id: 'worker-recv-1a',
    name: 'Alex',
    role: 'receiver',
    stationId: 'station-receiving',
    stationType: 'receiving',
    dockId: 'RECV-1',
    cell: { col: 1, row: 28 },
    handledDockCells: [{ col: 1, row: 29 }, { col: 2, row: 29 }],
    handledConveyorCells: [{ col: 1, row: 28 }, { col: 2, row: 28 }],
    state: 'working',
    currentWorkId: 'PKG-1',
    efficiency: 1,
    utilization: 50,
    breakRemainingTicks: 0,
    manualExceptionsHandled: 0,
    ...overrides,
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
    safetySummary: { slowZoneLoad: 0 },
  };
  const currentSnapshot = {
    snapshotId: 2,
    dockModes: { 'RECV-1': 'delivery' },
    robots: [createRobot(0, 36, 24)],
    workers: [],
    safetySummary: { slowZoneLoad: 1 },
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
      currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { slowZoneLoad: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], inboundFlow: { straightConveyor: [{ id: 'PKG-5', itemType: 'E', cell: { col: 0, row: 26 }, labeled: false, scanned: true, loopCycles: 0 }], loopConveyor: [], bins: [], dockHold: [], persistentHoldActive: false, saturationTicks: 0 }, outboundFlow: { placementBand: [{ id: 'PKG-8', itemType: 'H', cell: { col: 34, row: 12 }, checkoutScanned: false }], conveyor: [], handoffBlocked: false, unloadCooldownTicks: 0 }, stagedInbound: [], outboundQueue: [] },
      previousReceivedAtMs: 100,
      currentReceivedAtMs: 200,
    },
    createDashboardState(),
    250,
  );

  assert.equal(renderState.currentTick, 10);
  assert.equal(renderState.dockModes['RECV-1'], 'delivery');
  assert.deepEqual(renderState.robots[0].pixelPos, { x: 24, y: 12 });
  assert.equal(renderState.inboundFlow.straightConveyor[0].id, 'PKG-5');
  assert.equal(renderState.outboundFlow.placementBand[0].id, 'PKG-8');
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
        currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { slowZoneLoad: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], inboundFlow: createDashboardState().inboundFlow, outboundFlow: createDashboardState().outboundFlow, stagedInbound: [], outboundQueue: [] },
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
        currentSnapshot: { snapshotId: 2, dockModes: { 'RECV-1': 'delivery' }, robots: [createRobot(0, 36, 12)], workers: [], safetySummary: { slowZoneLoad: 0 }, currentTick: 10, simulationSeconds: 1.0, inboundQueue: [], inboundFlow: createDashboardState().inboundFlow, outboundFlow: createDashboardState().outboundFlow, stagedInbound: [], outboundQueue: [] },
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

test('renderRendererFrame smooths conveyor package motion and animates workers', () => {
  const backgroundCanvas = createCanvas();
  const foregroundCanvas = createCanvas();
  const stats = createRendererStats();
  const renderStateRef = {
    lastRackSig: '',
    lastWarehouse: null,
    lastDockModeSig: '',
    packageMotion: new Map(),
    lastAnimatedTimestamp: 0,
  };
  const dashboardState = createDashboardState();
  dashboardState.workers = [createWorker()];
  dashboardState.dockModes = { 'RECV-1': 'delivery' };

  renderRendererFrame({
    backgroundCanvas,
    foregroundCanvas,
    frameState: {
      previousSnapshot: {
        snapshotId: 1,
        dockModes: { 'RECV-1': 'delivery' },
        robots: [createRobot(0, 12, 12)],
        workers: [createWorker()],
        safetySummary: { slowZoneLoad: 0 },
        currentTick: 10,
        simulationSeconds: 1.0,
        inboundQueue: [{ id: 'PKG-Q', itemType: 'A' }],
        inboundFlow: {
          ...dashboardState.inboundFlow,
          straightConveyor: [{ id: 'PKG-1', itemType: 'A', cell: { col: 0, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
        },
        outboundFlow: dashboardState.outboundFlow,
        stagedInbound: [],
        outboundQueue: [],
      },
      currentSnapshot: {
        snapshotId: 2,
        dockModes: { 'RECV-1': 'delivery' },
        robots: [createRobot(0, 36, 12)],
        workers: [createWorker()],
        safetySummary: { slowZoneLoad: 0 },
        currentTick: 20,
        simulationSeconds: 2.0,
        inboundQueue: [{ id: 'PKG-Q', itemType: 'A' }],
        inboundFlow: {
          ...dashboardState.inboundFlow,
          straightConveyor: [{ id: 'PKG-1', itemType: 'A', cell: { col: 0, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
        },
        outboundFlow: dashboardState.outboundFlow,
        stagedInbound: [],
        outboundQueue: [],
      },
      previousReceivedAtMs: 0,
      currentReceivedAtMs: 100,
    },
    dashboardState,
    timestamp: 100,
    stats,
    renderStateRef,
    dpr: 1,
  });

  const renderState = renderRendererFrame({
    backgroundCanvas,
    foregroundCanvas,
    frameState: {
      previousSnapshot: {
        snapshotId: 2,
        dockModes: { 'RECV-1': 'delivery' },
        robots: [createRobot(0, 36, 12)],
        workers: [createWorker()],
        safetySummary: { slowZoneLoad: 0 },
        currentTick: 20,
        simulationSeconds: 2.0,
        inboundQueue: [{ id: 'PKG-Q', itemType: 'A' }],
        inboundFlow: {
          ...dashboardState.inboundFlow,
          straightConveyor: [{ id: 'PKG-1', itemType: 'A', cell: { col: 0, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
        },
        outboundFlow: dashboardState.outboundFlow,
        stagedInbound: [],
        outboundQueue: [],
      },
      currentSnapshot: {
        snapshotId: 3,
        dockModes: { 'RECV-1': 'delivery' },
        robots: [createRobot(0, 60, 12)],
        workers: [createWorker()],
        safetySummary: { slowZoneLoad: 0 },
        currentTick: 30,
        simulationSeconds: 3.0,
        inboundQueue: [{ id: 'PKG-Q', itemType: 'A' }],
        inboundFlow: {
          ...dashboardState.inboundFlow,
          straightConveyor: [{ id: 'PKG-1', itemType: 'A', cell: { col: 1, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
        },
        outboundFlow: dashboardState.outboundFlow,
        stagedInbound: [],
        outboundQueue: [],
      },
      previousReceivedAtMs: 100,
      currentReceivedAtMs: 1100,
    },
    dashboardState,
    timestamp: 600,
    stats,
    renderStateRef,
    dpr: 1,
  });

  assert.ok(renderState.inboundFlow.straightConveyor[0].pixelPos.x > 12);
  assert.ok(renderState.inboundFlow.straightConveyor[0].pixelPos.x <= 36);
  assert.notDeepEqual(renderState.workers[0].pixelPos, { x: 36, y: 684 });
  assert.equal(renderState.workers[0].carryingPackage.itemType, 'A');
});


test('drawDynamicScene skips corridor fill and package lerp when quality is reduced', () => {
  const counts = { fillRect: 0 };
  const ctx = createCanvas().getContext();
  const originalFillRect = ctx.fillRect;
  ctx.fillRect = (...args) => {
    counts.fillRect += 1;
    originalFillRect(...args);
  };
  const dashboardState = createDashboardState();
  const state = {
    warehouse: dashboardState.warehouse,
    inboundQueue: [],
    stagedInbound: [],
    inboundFlow: dashboardState.inboundFlow,
    outboundFlow: dashboardState.outboundFlow,
    outboundQueue: [],
    robots: [createRobot(0, 12, 12)],
    workers: [],
    corridors: [{
      id: 'one-way-r5-west',
      kind: 'one_way',
      ownerRobotId: 0,
      cells: [{ col: 12, row: 5 }, { col: 13, row: 5 }, { col: 14, row: 5 }],
    }],
    dockModes: {},
  };

  drawDynamicScene(ctx, state, { reducedQuality: false });
  const full = counts.fillRect;
  counts.fillRect = 0;
  drawDynamicScene(ctx, state, { reducedQuality: true });
  assert.ok(full > counts.fillRect);
});


test('why-stopped badges skip when lastDrawMs is high unless paused', () => {
  assert.equal(shouldDrawWhyStoppedBadges({ paused: false, reducedQuality: true }), false);
  assert.equal(shouldDrawWhyStoppedBadges({ paused: true, reducedQuality: true }), true);
  assert.equal(shouldDrawWhyStoppedBadges({ paused: false, reducedQuality: false }), true);

  const blocked = createRobot(0, 12, 12);
  blocked.blockageReason = 'waiting for corridor one-way-r5-west-c18-20';
  blocked.health.blockedTicks = 4;
  assert.equal(robotNeedsWhyStoppedBadge(blocked), true);
  assert.equal(robotNeedsWhyStoppedBadge(createRobot(1, 24, 12)), false);

  const texts = [];
  const ctx = createCanvas().getContext();
  ctx.fillText = (label) => {
    texts.push(label);
  };
  const dashboardState = createDashboardState();
  const state = {
    warehouse: dashboardState.warehouse,
    inboundQueue: [],
    stagedInbound: [],
    inboundFlow: dashboardState.inboundFlow,
    outboundFlow: dashboardState.outboundFlow,
    outboundQueue: [],
    robots: [blocked],
    workers: [],
    corridors: [],
    dockModes: {},
  };

  texts.length = 0;
  drawDynamicScene(ctx, state, { reducedQuality: true, paused: false });
  assert.equal(texts.includes('waiting corridor'), false);

  texts.length = 0;
  drawDynamicScene(ctx, state, { reducedQuality: true, paused: true });
  assert.ok(texts.includes('waiting corridor'));
});
