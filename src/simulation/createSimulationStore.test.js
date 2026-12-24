import assert from 'node:assert/strict';
import test from 'node:test';

import { createSimulationStore } from './createSimulationStore.js';

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function response(payload) {
  return {
    ok: true,
    status: 200,
    statusText: 'OK',
    async json() {
      return structuredClone(payload);
    },
  };
}

function createRouteFetch({ frameQueue = [], dashboard, healthQueue = [], controls = {}, scenarios = null }) {
  const calls = [];
  const fetch = async (url, options = {}) => {
    const parsed = new URL(String(url));
    const route = `${parsed.pathname}${parsed.search}`;
    calls.push(route);
    if (options.method === 'POST') {
      fetch.posts.push(route);
    }

    if (route === '/frame') {
      return response(frameQueue.length > 0 ? frameQueue.shift() : createFrame(0));
    }
    if (route === '/dashboard') {
      return response(dashboard);
    }
    if (route === '/health') {
      return response(healthQueue.length > 0 ? healthQueue.shift() : createHealth());
    }
    if (route === '/scenarios') {
      return response(scenarios ?? createScenarioCatalog());
    }
    if (controls[route]) {
      return response(controls[route]);
    }

    throw new Error(`Unexpected route ${route}`);
  };

  fetch.calls = calls;
  fetch.posts = [];
  return fetch;
}

function createScenarioCatalog() {
  return {
    defaultScenarioId: 'normal_day',
    defaultPolicyId: 'balanced',
    scenarios: [{
      id: 'normal_day',
      label: 'Normal day',
      description: 'Balanced workload',
      defaultSeed: 1337,
      parameters: { inboundMeanSeconds: 5.5, outboundMeanSeconds: 4.5 },
    }],
    policies: [{
      id: 'balanced',
      label: 'Balanced',
      description: 'Balanced tradeoffs',
      plugins: {
        dispatch: 'dispatch_balanced_v1',
        slotting: 'slotting_adaptive_v1',
        traffic: 'traffic_balanced_v1',
        stationScheduling: 'station_scheduling_balanced_v1',
      },
      tuning: {
        maxTasksInFlight: 18,
        replanMinIntervalTicks: 6,
        dockApproachLimit: 3,
        storagePolicyIntervalTicks: 60,
      },
    }],
  };
}

function createDashboard() {
  return {
    currentTick: 0,
    simulationSeconds: 0,
    dockModes: { 'DOCK-1': 'idle' },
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
      parkingSpots: [{ col: 1, row: 0 }, { col: 44, row: 14 }],
      storageLocationClasses: [{ id: 'fast_pick', label: 'Fast pick' }, { id: 'reserve', label: 'Reserve' }],
      slowZones: [{ id: 'ZONE-STATION', label: 'Station apron', cells: [{ col: 5, row: 12 }] }],
    },
    primaryRacks: [{ id: 'A1', itemType: 'A', homeItemType: 'A', locationClass: 'reserve', stockLevel: 1, slots: [{ index: 0, itemType: 'A', packageId: 'A-0', locationClass: 'reserve' }] }],
    bufferRacks: [{ id: 'BUF1', itemType: '', homeItemType: '', locationClass: 'overflow', stockLevel: 0, slots: [{ index: 0, itemType: '', packageId: null, locationClass: 'overflow' }] }],
    inboundQueue: [],
    stagedInbound: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    activeInboundTrucks: [],
    waitingInboundTrucks: [],
    outboundBacklogSummary: {
      orderCount: 0,
      lineCount: 0,
      unitsByItemType: {},
    },
    activeShippingWaves: [],
    dockAssignments: [],
    workers: [
      {
        id: 'worker-rx',
        name: 'Alex',
        role: 'receiver',
        stationId: 'station-receiving',
        stationType: 'receiving',
        cell: { col: 5, row: 12 },
        state: 'available',
        currentWorkId: null,
        efficiency: 1,
        utilization: 0,
        breakRemainingTicks: 0,
        manualExceptionsHandled: 0,
      },
    ],
    stations: [
      {
        id: 'station-receiving',
        label: 'Receiving',
        type: 'receiving',
        queueCells: [{ col: 5, row: 13 }],
        serviceCells: [{ col: 5, row: 12 }],
        queueDepth: 0,
        serviceTimeTicks: 8,
        remainingServiceTicks: 0,
        activeWorkId: null,
        activeItemType: '',
        processedCount: 0,
        queuePreview: [],
        assignedWorkerId: 'worker-rx',
        assignedWorkerName: 'Alex',
        laborState: 'available',
        queueBlockedByWorker: false,
      },
    ],
    queueAges: {
      truckInbound: 0,
      receiving: 0,
      stow: 0,
      stowReady: 0,
      outboundOrders: 0,
      pick: 0,
      pack: 0,
      shipping: 0,
      shippingReady: 0,
      exception: 0,
    },
    ordersSummary: {
      total: 0,
      backlog: 0,
      queued: 0,
      allocated: 0,
      picking: 0,
      packing: 0,
      readyToShip: 0,
      shipped: 0,
      exception: 0,
      overdue: 0,
    },
    inventoryStateSummary: {
      received: 0,
      staged: 0,
      stored: 0,
      reserved: 0,
      picked: 0,
      packed: 0,
      shipped: 0,
      awaiting_inspection: 0,
    },
    storagePolicy: {
      lastRefreshTick: 0,
      optimizationCadenceTicks: 60,
      locationClassUtilization: { reserve: 5, overflow: 5 },
      stockByLocationClass: { reserve: 1, overflow: 0 },
      stockoutRisks: [],
      itemProfiles: [],
    },
    controlSummary: {
      inventoryTruthService: 'inventory_truth_v1',
      taskGenerationService: 'task_generation_v1',
      fleetDispatchService: 'fleet_dispatch_v1',
      trafficManagementService: 'traffic_management_v1',
      stationSchedulingService: 'station_scheduling_v1',
      exceptionHandlingService: 'exception_handling_v1',
      currentScenarioId: 'normal_day',
      currentScenarioLabel: 'Normal day',
      currentPolicyId: 'balanced',
      currentPolicyLabel: 'Balanced',
      dispatchPolicyId: 'dispatch_balanced_v1',
      slottingPolicyId: 'slotting_adaptive_v1',
      trafficPolicyId: 'traffic_balanced_v1',
      stationSchedulingPolicyId: 'station_scheduling_balanced_v1',
      zonePolicies: [],
      stationQueues: [],
      dockOccupancy: [],
      openExceptions: 0,
      resolvedExceptions: 0,
    },
    analyticsSummary: {
      dockUtilization: { 'DOCK-1': 0 },
      workflowThroughputPerHour: {},
      stationPerformance: [],
      activeExceptionEvents: 0,
      resolvedExceptionEvents: 0,
    },
    safetySummary: {
      slowZoneLoad: 0,
    },
    exceptionSummary: {
      activePackages: 0,
      activeOrders: 0,
      manualExceptionsHandled: 0,
      queueDepth: 0,
    },
    trafficSummary: {
      blockedMoves: 0,
      waitTicks: 0,
      routeChurn: 0,
      activeChokeReservations: 0,
      dockApproachLoad: { 'DOCK-1': 0 },
      congestionHotspots: [],
    },
    congestionHeatmap: [],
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
      workerUtilization: [],
      queueDepth: {
        inbound: 0,
        stagedInbound: 0,
        stowQueue: 0,
        stowReady: 0,
        outbound: 0,
        pickQueue: 0,
        packQueue: 0,
        shippingQueue: 0,
        shippingReady: 0,
        exceptionQueue: 0,
        waitingInbound: 0,
        waitingOutbound: 0,
      },
      racksAtThreshold: 0,
      stockSummary: { primary: 0, buffer: 0 },
      avgRobotUtilization: 0,
      avgWorkerUtilization: 0,
      chargingUptime: 100,
      failureRecoveryTime: 0,
      chargingQueueDepth: 0,
      workerBottleneckTicks: 0,
      manualExceptionsHandled: 0,
      fleetHealthSummary: {
        ok: 1,
        low_battery: 0,
        charging: 0,
        blocked: 0,
        degraded: 0,
        offline: 0,
        maintenance: 0,
        stuck: 0,
      },
      onTimeCompletionRate: 0,
      workflowCounts: {
        received: 0,
        staged: 0,
        stowReady: 0,
        stored: 0,
        picked: 0,
        packed: 0,
        readyToShip: 0,
        shipped: 0,
        exception: 0,
      },
      slotting: { weightedAssignedDistance: 0, randomBaselineDistance: 0, gainPercent: 0, lastPolicyRefreshTick: 0, optimizationCadenceTicks: 60, stockoutRiskCount: 0, fastPickFillPercent: 0 },
    },
    eventLog: [],
  };
}

function createRobotSnapshot(id, overrides = {}) {
  return {
    id,
    color: '#d85a30',
    cell: { col: 12, row: 12 },
    state: 'IDLE',
    plannedPath: [{ col: 12, row: 12 }],
    pixelPos: { x: 300, y: 300 },
    targetPixelPos: { x: 300, y: 300 },
    assignedTaskId: null,
    task: null,
    goalCell: null,
    blockageReason: '',
    chargingTargetCell: null,
    carryingPackage: null,
    batteryState: {
      levelPercent: 92,
      status: 'ready',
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
    ...overrides,
  };
}

function createFrame(snapshotId, currentTick = snapshotId) {
  return {
    snapshotId,
    generatedAtMs: snapshotId * 1000,
    currentTick,
    simulationSeconds: Number((currentTick / 10).toFixed(1)),
    dockModes: { 'DOCK-1': 'delivery' },
    robots: [createRobotSnapshot(0)],
    workers: [],
    inboundQueue: [],
    inboundFlow: {
      dockHold: [],
      straightConveyor: [{ id: `PKG-IN-${snapshotId}`, itemType: 'A', cell: { col: 0, row: 27 }, labeled: true, scanned: false, loopCycles: 0 }],
      loopConveyor: [],
      bins: [],
      persistentHoldActive: false,
      saturationTicks: 0,
    },
    stagedInbound: [],
    outboundQueue: [],
    outboundFlow: {
      placementBand: [{ id: `PKG-OUT-${snapshotId}`, itemType: 'B', cell: { col: 34, row: 10 }, checkoutScanned: false }],
      conveyor: [],
      handoffBlocked: false,
      unloadCooldownTicks: 0,
    },
    primaryRacks: [{ id: 'A1', itemType: 'A', homeItemType: 'A', locationClass: 'reserve', stockLevel: snapshotId, slots: [{ index: 0, itemType: 'A', packageId: `A-${snapshotId}`, locationClass: 'reserve' }] }],
    bufferRacks: [{ id: 'BUF1', itemType: '', homeItemType: '', locationClass: 'overflow', stockLevel: 0, slots: [{ index: 0, itemType: '', packageId: null, locationClass: 'overflow' }] }],
    safetySummary: {
      slowZoneLoad: 0,
    },
  };
}

function createHealth(overrides = {}) {
  return {
    status: 'ok',
    paused: false,
    speed: 1,
    currentTick: 0,
    ...overrides,
  };
}

async function withFetch(fetchImpl, callback) {
  const previousFetch = globalThis.fetch;
  globalThis.fetch = fetchImpl;
  try {
    await callback();
  } finally {
    if (previousFetch === undefined) {
      delete globalThis.fetch;
    } else {
      globalThis.fetch = previousFetch;
    }
  }
}

test('createSimulationStore starts polling and stops cleanly', async () => {
  const fetch = createRouteFetch({
    frameQueue: [createFrame(1), createFrame(2), createFrame(3)],
    dashboard: createDashboard(),
    healthQueue: [createHealth(), createHealth()],
  });

  await withFetch(fetch, async () => {
    const store = createSimulationStore();
    store.start();
    await wait(25);

    assert(fetch.calls.includes('/frame'));
    assert(fetch.calls.includes('/dashboard'));
    assert(fetch.calls.includes('/health'));

    const callCountBeforeStop = fetch.calls.length;
    store.stop();
    await wait(150);
    assert.equal(fetch.calls.length, callCountBeforeStop);
  });
});

test('createSimulationStore refreshes all endpoints and rejects stale frame snapshots', async () => {
  const fetch = createRouteFetch({
    frameQueue: [createFrame(2), createFrame(1), createFrame(3)],
    dashboard: createDashboard(),
    healthQueue: [createHealth(), createHealth(), createHealth()],
  });

  await withFetch(fetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 2);

    await store.refresh();
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 2);

    await store.refresh();
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 3);
    assert.equal(store.getFrame().currentSnapshot.inboundFlow.straightConveyor[0].id, 'PKG-IN-3');
    assert.equal(store.getFrame().currentSnapshot.outboundFlow.placementBand[0].id, 'PKG-OUT-3');
    assert(fetch.calls.includes('/frame'));
    assert(fetch.calls.includes('/dashboard'));
    assert(fetch.calls.includes('/health'));
  });
});

test('createSimulationStore proxies controls while reflecting health status', async () => {
  const fetch = createRouteFetch({
    frameQueue: [createFrame(1)],
    dashboard: createDashboard(),
    healthQueue: [
      createHealth({ paused: true, speed: 2, currentTick: 1 }),
      createHealth({ paused: true, speed: 2, currentTick: 2 }),
      createHealth({ paused: false, speed: 2, currentTick: 3 }),
      createHealth({ paused: false, speed: 4, currentTick: 4 }),
    ],
    controls: {
      '/pause': createFrame(2),
      '/resume': createFrame(3),
      '/speed?value=4': createFrame(4),
    },
  });

  await withFetch(fetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    const status = store.getStatus();
    assert.equal(status.paused, true);
    assert.equal(status.speed, 2);
    assert.equal(status.connection, 'online');
    assert.equal(status.started, false);
    assert.equal(status.scenarioId, 'normal_day');
    assert.equal(status.policyId, 'balanced');

    await store.pause();
    await store.resume();
    await store.setSpeed(4);

    assert(fetch.calls.includes('/pause'));
    assert(fetch.calls.includes('/resume'));
    assert(fetch.calls.includes('/speed?value=4'));
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 4);
    assert.equal(store.getStatus().speed, 4);
    assert.equal(store.getStatus().paused, false);
  });
});

test('createSimulationStore preserves robot observability fields across refresh stale rejection and replay', async () => {
  const stalledRobot = createRobotSnapshot(0, {
    state: 'TO_DROPOFF',
    plannedPath: [{ col: 17, row: 17 }],
    assignedTaskId: 'TASK-STALL',
    task: { type: 'RETRIEVE' },
    goalCell: { col: 15, row: 17 },
    blockageReason: 'stuck in aisle',
    carryingPackage: { id: 'PKG-1', itemType: 'A' },
    batteryState: {
      levelPercent: 41,
      status: 'working',
      dispatchable: true,
      charging: false,
    },
    health: {
      status: 'blocked',
      fault: 'blocked',
      blockedTicks: 4,
      maintenanceRemainingTicks: 0,
      degraded: false,
    },
  });
  const staleRobot = createRobotSnapshot(0, {
    state: 'IDLE',
    assignedTaskId: null,
    goalCell: null,
    blockageReason: '',
  });
  const chargingRobot = createRobotSnapshot(0, {
    state: 'TO_CHARGE',
    plannedPath: [{ col: 16, row: 31 }],
    assignedTaskId: null,
    goalCell: { col: 12, row: 26 },
    blockageReason: '',
    chargingTargetCell: { col: 12, row: 26 },
    batteryState: {
      levelPercent: 18,
      status: 'low',
      dispatchable: false,
      charging: false,
    },
    health: {
      status: 'low_battery',
      fault: 'low_battery',
      blockedTicks: 0,
      maintenanceRemainingTicks: 0,
      degraded: false,
    },
  });

  const firstFrame = createFrame(2, 20);
  firstFrame.robots = [stalledRobot];
  const secondFrame = { ...createFrame(1, 10), robots: [staleRobot] };
  const thirdFrame = { ...createFrame(3, 30), robots: [chargingRobot] };
  const customFetch = createRouteFetch({
    frameQueue: [firstFrame, secondFrame, thirdFrame],
    dashboard: createDashboard(),
    healthQueue: [createHealth(), createHealth(), createHealth()],
  });

  await withFetch(customFetch, async () => {
    const store = createSimulationStore();

    await store.refresh();
    let currentRobot = store.getFrame().currentSnapshot.robots[0];
    assert.equal(currentRobot.state, 'TO_DROPOFF');
    assert.equal(currentRobot.assignedTaskId, 'TASK-STALL');
    assert.deepEqual(currentRobot.goalCell, { col: 15, row: 17 });
    assert.equal(currentRobot.blockageReason, 'stuck in aisle');
    assert.equal(currentRobot.health.blockedTicks, 4);

    await store.refresh();
    currentRobot = store.getFrame().currentSnapshot.robots[0];
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 2);
    assert.equal(currentRobot.state, 'TO_DROPOFF');
    assert.equal(currentRobot.blockageReason, 'stuck in aisle');

    await store.refresh();
    currentRobot = store.getFrame().currentSnapshot.robots[0];
    assert.equal(store.getFrame().currentSnapshot.snapshotId, 3);
    assert.equal(currentRobot.state, 'TO_CHARGE');
    assert.deepEqual(currentRobot.goalCell, { col: 12, row: 26 });
    assert.deepEqual(currentRobot.chargingTargetCell, { col: 12, row: 26 });
    assert.equal(currentRobot.health.status, 'low_battery');

    store.enterReplay();
    assert.equal(store.getStatus().replayActive, true);
    assert.equal(store.getStatus().replayLength, 2);

    store.setReplayIndex(0);
    let replayRobot = store.getFrame().currentSnapshot.robots[0];
    assert.equal(replayRobot.state, 'TO_DROPOFF');
    assert.equal(replayRobot.blockageReason, 'stuck in aisle');

    store.setReplayIndex(1);
    replayRobot = store.getFrame().currentSnapshot.robots[0];
    assert.equal(replayRobot.state, 'TO_CHARGE');
    assert.deepEqual(replayRobot.chargingTargetCell, { col: 12, row: 26 });
  });
});


test('createSimulationStore keeps static rack slots when live frame sends occupancy only', async () => {
  const frame = createFrame(1);
  frame.primaryRacks = [{ id: 'L1R1', itemType: 'A', stockLevel: 4, occupancy: 'AA___' }];
  frame.bufferRacks = [];
  const fetch = createRouteFetch({
    frameQueue: [frame],
    dashboard: createDashboard(),
    healthQueue: [createHealth()],
  });

  await withFetch(fetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    const rack = store.getFrame().currentSnapshot.primaryRacks.find((entry) => entry.id === 'L1R1');
    assert.equal(rack.stockLevel, 4);
    assert.equal(rack.occupancy, 'AA___');
    assert.ok(Array.isArray(rack.slots));
    assert.ok(rack.slots.length > 0);
    assert.equal(typeof rack.slots[0].index, 'number');
  });
});

test('createSimulationStore hud subscription ignores full frame churn until arcade hold changes', async () => {
  const heldFrame = createFrame(2);
  heldFrame.arcadeHeldRobotId = 0;
  const fetch = createRouteFetch({
    frameQueue: [createFrame(1), heldFrame],
    dashboard: createDashboard(),
    healthQueue: [createHealth(), createHealth()],
  });

  await withFetch(fetch, async () => {
    const store = createSimulationStore();
    let hudNotifies = 0;
    let frameNotifies = 0;
    store.subscribeHud(() => {
      hudNotifies += 1;
    });
    store.subscribeFrame(() => {
      frameNotifies += 1;
    });

    await store.refresh();
    assert.equal(store.getHud().arcadeHeldRobotId, null);
    const hudAfterFirst = hudNotifies;
    assert.equal(frameNotifies, 1);

    await store.refresh();
    assert.equal(store.getHud().arcadeHeldRobotId, 0);
    assert.equal(frameNotifies, 2);
    assert.equal(hudNotifies, hudAfterFirst + 1);
  });
});

test('createSimulationStore keeps the replay still while live frames keep arriving', async () => {
  const customFetch = createRouteFetch({
    frameQueue: [createFrame(1, 10), createFrame(2, 20), createFrame(3, 30)],
    dashboard: createDashboard(),
  });

  await withFetch(customFetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    await store.refresh();
    store.enterReplay();
    store.setReplayIndex(0);
    await store.refresh();

    assert.equal(store.getStatus().replayLength, 2);
    assert.equal(store.getFrame().currentSnapshot.currentTick, 10);
    store.exitReplay();
    assert.equal(store.getFrame().currentSnapshot.currentTick, 30);
  });
});

test('createSimulationStore posts the pre-run and moves clock and counters with the timeline', async () => {
  const customFetch = createRouteFetch({
    frameQueue: [createFrame(1, 10), createFrame(50, 60)],
    dashboard: createDashboard(),
    controls: {
      '/prerun?minutes=2': { frameCount: 2 },
      '/prerun/frames': {
        frames: [
          { ...createFrame(10, 5), metrics: { outboundCompleted: 1 } },
          { ...createFrame(11, 1200), metrics: { outboundCompleted: 9 }, primaryRacks: [{ id: 'A1', itemType: 'C', stockLevel: 1, occupancy: 'C' }] },
        ],
        decisions: [{ id: 'd1', tick: 3 }, { id: 'd2', tick: 900 }, { id: 'd3', tick: 1300 }],
        events: [{ id: 'e1', tick: 4 }],
      },
    },
  });

  await withFetch(customFetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    await store.startPrerun({ minutes: 2 });

    assert.deepEqual(customFetch.posts, ['/prerun?minutes=2']);
    assert.equal(store.getStatus().prerunMode, true);
    assert.deepEqual(store.getDashboard().decisionLog.map((entry) => entry.id), ['d1']);
    let notified = 0;
    store.subscribeFrame(() => { notified += 1; });
    store.setReplayIndex(1);
    assert.equal(notified, 1);
    assert.deepEqual(store.getDashboard().decisionLog.map((entry) => entry.id), ['d2', 'd1']);
    assert.deepEqual(store.getDashboard().eventLog.map((entry) => entry.id), ['e1']);
    assert.equal(store.getFrame().currentSnapshot.currentTick, 1200);
    assert.equal(store.getDashboard().metrics.outboundCompleted, 9);
    assert.equal(store.getDashboard().currentTick, 1200);
    assert.equal(store.getDashboard().primaryRacks[0].slots[0].itemType, 'C');
    assert.ok(store.getDashboard().primaryRacks[0].slots[0].packageId);

    await store.refresh();
    assert.equal(store.getStatus().replayLength, 2);
    assert.equal(store.getFrame().currentSnapshot.currentTick, 1200);
    store.exitReplay();
    assert.equal(store.getFrame().currentSnapshot.currentTick, 60);
  });
});

test('createSimulationStore reports a failed pre-run', async () => {
  const customFetch = createRouteFetch({ dashboard: createDashboard() });
  await withFetch(customFetch, async () => {
    const store = createSimulationStore();
    await store.startPrerun({ minutes: 2 });
    assert.equal(store.getStatus().prerunLoading, false);
    assert.match(store.getStatus().notice, /Pre-run failed/);
  });
});

test('createSimulationStore restarts with the chosen fleet size and drops a selected robot that is gone', async () => {
  const withRobots = (snapshotId, ids) => ({ ...createFrame(snapshotId), robots: ids.map((id) => createRobotSnapshot(id)) });
  const dashboard = createDashboard();
  const customFetch = createRouteFetch({
    frameQueue: [withRobots(1, [0, 1, 2, 3, 4])],
    dashboard: { ...dashboard, controlSummary: { ...dashboard.controlSummary, currentFleetSize: 5 } },
    controls: { '/reset?scenario=normal_day&seed=42&robots=4': withRobots(2, [0, 1, 2, 3]) },
  });

  await withFetch(customFetch, async () => {
    const store = createSimulationStore();
    await store.refresh();
    assert.equal(store.getStatus().fleetSize, 5);
    store.selectRobot(4);
    await store.applyScenario({ scenarioId: 'normal_day', seed: 42, fleetSize: 4 });
    assert.equal(store.getFrame().currentSnapshot.robots.length, 4);
    assert.equal(store.getHud().selectedRobotId, null);
    store.selectRobot(3);
    assert.equal(store.getHud().selectedRobotId, 3);
  });
});
