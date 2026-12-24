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

test('interpolateRobots drives through corners and never across racks', () => {
  const between = (from, to, alpha) => interpolateRobots(
    { snapshotId: 1, robots: [createRobot(0, ...from)] },
    { snapshotId: 2, robots: [createRobot(0, ...to)] },
    alpha,
  )[0].pixelPos;

  assert.deepEqual(between([12, 12], [36, 12], 0.5), { x: 24, y: 12 });
  // Turned at (36, 12): first along the row, then down the column.
  assert.deepEqual(between([24, 12], [36, 24], 0.25), { x: 30, y: 12 });
  assert.deepEqual(between([24, 12], [36, 24], 0.75), { x: 36, y: 18 });
  // Moved to the maintenance bay: no drive across the map.
  assert.deepEqual(between([12, 12], [564, 636], 0.5), { x: 564, y: 636 });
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


test('drawDynamicScene skips corridor fill but keeps packages when quality is reduced', () => {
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
  assert.equal(full - counts.fillRect, state.corridors[0].cells.length);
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

// Plays belt cells at the given speed the way the app does (a frame per 100 ms, drawn at 60 fps)
// and returns every position the package was drawn at.
function playBelt(cells, { flow, ticksPerCell, speed }) {
  const range = (count, cellAt) => Array.from({ length: count }, (_, index) => cellAt(index));
  const dashboardState = createDashboardState();
  dashboardState.warehouse = {
    ...dashboardState.warehouse,
    conveyors: [
      { id: 'IN', label: 'In', type: 'straight', loopEntryCell: { col: 0, row: 5 }, cells: [{ col: 0, row: 6 }, { col: 0, row: 7 }, { col: 1, row: 7 }, { col: 2, row: 7 }] },
      {
        id: 'LOOP',
        label: 'Loop',
        type: 'loop',
        cells: [
          ...range(5, (index) => ({ col: 0, row: 5 - index })),
          ...range(3, (index) => ({ col: index, row: 0 })),
          ...range(6, (index) => ({ col: 3, row: index })),
          { col: 2, row: 5 },
          { col: 1, row: 5 },
        ],
      },
      { id: 'OUT', label: 'Out', type: 'outbound', placementCells: [{ col: 34, row: 0 }], cells: [...range(4, (row) => ({ col: 35, row })), ...range(5, (index) => ({ col: 30 + index, row: 3 }))] },
    ],
    bins: [{ id: 'BIN-1', label: 'Bin 1', cells: [{ col: 4, row: 2 }, { col: 5, row: 2 }], conveyorFace: { col: 3, row: 2 } }],
  };
  const renderStateRef = {};
  const stats = createRendererStats();
  const ticksPerSecond = 10 * speed;
  const drawn = [];
  const endMs = ((cells.length * ticksPerCell) / ticksPerSecond) * 1000 + 1000;
  for (let ms = 0; ms <= endMs; ms += 1000 / 60) {
    const tick = Math.floor(((Math.floor(ms / 100) * 100) / 1000) * ticksPerSecond);
    const target = cells[Math.min(cells.length - 1, Math.floor(tick / ticksPerCell))];
    const snapshot = {
      snapshotId: tick + 1,
      robots: [],
      workers: [],
      currentTick: tick,
      inboundQueue: [],
      outboundQueue: [],
      inboundFlow: { straightConveyor: [], loopConveyor: [], bins: [] },
      outboundFlow: { placementBand: [], conveyor: [] },
    };
    snapshot[flow[0]][flow[1]] = [{ id: 'PKG-1', itemType: 'A', cell: target }];
    stats.lastDrawMs = 0;
    const state = renderRendererFrame({
      backgroundCanvas: createCanvas(),
      foregroundCanvas: createCanvas(),
      frameState: { previousSnapshot: snapshot, currentSnapshot: snapshot, previousReceivedAtMs: 0, currentReceivedAtMs: 0 },
      dashboardState,
      timestamp: ms,
      stats,
      renderStateRef,
      dpr: 1,
    });
    const { x, y } = state[flow[0]][flow[1]][0].pixelPos;
    drawn.push({ x, y, target });
  }
  return drawn;
}

function assertOnBelt(drawn, cells) {
  const belt = new Set(cells.map((cell) => `${cell.col},${cell.row}`));
  for (const { x, y, target } of drawn) {
    const onCentreLine = Math.abs(((x - 12) % 24)) < 0.05 || Math.abs(((y - 12) % 24)) < 0.05;
    assert.ok(onCentreLine && belt.has(`${Math.floor(x / 24)},${Math.floor(y / 24)}`), `(${x}, ${y}) is off the belt`);
    const lag = Math.abs(x - (target.col * 24 + 12)) + Math.abs(y - (target.row * 24 + 12));
    assert.ok(lag <= 24 * 3, `(${x}, ${y}) trails ${JSON.stringify(target)}`);
  }
  const last = drawn[drawn.length - 1];
  assert.deepEqual([last.x, last.y], [last.target.col * 24 + 12, last.target.row * 24 + 12]);
}

test('packages follow the inbound belt, the loop and the bin lane at every speed', () => {
  const cells = [
    { col: 2, row: 7 }, { col: 1, row: 7 }, { col: 0, row: 7 }, { col: 0, row: 6 },
    ...[5, 4, 3, 2, 1, 0].map((row) => ({ col: 0, row })),
    { col: 1, row: 0 }, { col: 2, row: 0 }, { col: 3, row: 0 }, { col: 3, row: 1 }, { col: 3, row: 2 },
  ];
  // The simulation drops a package straight into the far end of a bin.
  const reported = [...cells, { col: 5, row: 2 }];
  for (const speed of [0.5, 1, 2, 4]) {
    assertOnBelt(
      playBelt(reported, { flow: ['inboundFlow', 'loopConveyor'], ticksPerCell: 5, speed }),
      [...cells, { col: 4, row: 2 }, { col: 5, row: 2 }],
    );
  }
});

test('packages follow the corner of the outbound belt at every speed', () => {
  const cells = [
    { col: 34, row: 0 }, ...[0, 1, 2, 3].map((row) => ({ col: 35, row })),
    ...[34, 33, 32, 31, 30].map((col) => ({ col, row: 3 })),
  ];
  for (const speed of [0.5, 1, 2, 4]) {
    assertOnBelt(playBelt(cells, { flow: ['outboundFlow', 'conveyor'], ticksPerCell: 10, speed }), cells);
  }
});

test('a picked up package slides onto its robot once, with no copy left behind', () => {
  const dashboardState = createDashboardState();
  const renderStateRef = {};
  const stats = createRendererStats();
  const binSlot = { id: 'PKG-3', itemType: 'C', cell: { col: 6, row: 7 } };
  const draw = (tick, occupiedSlots, carryingPackage) => {
    const snapshot = {
      snapshotId: tick,
      currentTick: tick,
      robots: [{ ...createRobot(0, 7 * 24 + 12, 7 * 24 + 12), carryingPackage }],
      workers: [],
      inboundQueue: [],
      outboundQueue: [],
      inboundFlow: { straightConveyor: [], loopConveyor: [], bins: [{ id: 'BIN-1', occupiedSlots }] },
      outboundFlow: { placementBand: [], conveyor: [] },
    };
    return renderRendererFrame({
      backgroundCanvas: createCanvas(),
      foregroundCanvas: createCanvas(),
      frameState: { previousSnapshot: snapshot, currentSnapshot: snapshot, previousReceivedAtMs: 0, currentReceivedAtMs: 0 },
      dashboardState,
      timestamp: tick * 100,
      stats,
      renderStateRef,
      dpr: 1,
    });
  };

  draw(1, [binSlot], null);
  const lifted = draw(2, [], { id: 'PKG-3', itemType: 'C' });
  assert.deepEqual(lifted.transientPackages, []);
  assert.ok(lifted.robots[0].packagePixelPos.x > 6 * 24 + 12 && lifted.robots[0].packagePixelPos.x < 7 * 24 + 12);
  const settled = draw(12, [], { id: 'PKG-3', itemType: 'C' });
  assert.deepEqual(settled.robots[0].packagePixelPos, { x: 7 * 24 + 12, y: 7 * 24 - 2 });
});

test('racks show the stock of the current frame, not of the last dashboard poll', () => {
  const dashboardState = createDashboardState();
  const rack = { id: 'R1', colStart: 13, colEnd: 13, rowStart: 0, rowEnd: 4, stockLevel: 0, slots: [{ index: 0, packageId: null }] };
  dashboardState.primaryRacks = [rack];
  const snapshot = { snapshotId: 2, robots: [], workers: [], primaryRacks: [{ id: rack.id, itemType: 'A', stockLevel: 1, occupancy: 'A' }] };
  const frame = { previousSnapshot: snapshot, currentSnapshot: snapshot, previousReceivedAtMs: 0, currentReceivedAtMs: 0 };
  const [shown] = selectInterpolatedRenderState(frame, dashboardState, 0).primaryRacks;
  assert.equal(shown.colEnd, rack.colEnd);
  assert.equal(shown.stockLevel, 1);
  assert.ok(shown.slots[0].packageId);
});

test('robots never skip ahead when a snapshot arrives early', () => {
  const dashboardState = createDashboardState();
  const renderStateRef = {};
  const stats = createRendererStats();
  // A robot at 4x speed, with uneven gaps between the snapshots.
  const arrivals = [0, 100, 200, 340, 400, 500, 560, 700, 800];
  const snapshots = arrivals.map((_, index) => {
    const travelled = index * 19.2;
    // Turns on a cell centre, as the simulation does.
    const robot = createRobot(0, 12 + Math.min(72, travelled), 12 + Math.max(0, travelled - 72));
    return { snapshotId: index + 1, currentTick: index * 4, robots: [robot], workers: [], inboundQueue: [], outboundQueue: [] };
  });
  let last = null;
  for (let ms = 110; ms <= 1000; ms += 16) {
    const index = arrivals.findLastIndex((arrival) => arrival <= ms);
    const { pixelPos } = renderRendererFrame({
      backgroundCanvas: createCanvas(),
      foregroundCanvas: createCanvas(),
      frameState: {
        previousSnapshot: snapshots[index - 1],
        currentSnapshot: snapshots[index],
        previousReceivedAtMs: arrivals[index - 1],
        currentReceivedAtMs: arrivals[index],
      },
      dashboardState,
      timestamp: ms,
      stats,
      renderStateRef,
      dpr: 1,
    }).robots[0];
    assert.ok(Math.abs(pixelPos.y - 12) < 0.02 || Math.abs(pixelPos.x - 84) < 0.02, `cut the corner at ${JSON.stringify(pixelPos)}`);
    if (last) {
      assert.ok(Math.hypot(pixelPos.x - last.x, pixelPos.y - last.y) < 12, `skipped to ${JSON.stringify(pixelPos)}`);
    }
    last = pixelPos;
  }
  assert.deepEqual(last, snapshots.at(-1).robots[0].pixelPos);
});
