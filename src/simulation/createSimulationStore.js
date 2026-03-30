import { SIMULATION } from '../constants.js';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';
const HEALTH_REFRESH_MS = 2000;
const MAX_REPLAY_HISTORY = 240;
const REPLAY_STEP_MS = 500;

const PRIMARY_LAYOUT = [
  ['A1', 'A-1', 'A', 4, 0],
  ['B1', 'B-1', 'B', 8, 0],
  ['C1', 'C-1', 'C', 12, 0],
  ['D1', 'D-1', 'D', 16, 0],
  ['E1', 'E-1', 'E', 20, 0],
  ['F1', 'F-1', 'F', 24, 0],
  ['G1', 'G-1', 'G', 28, 0],
  ['H1', 'H-1', 'H', 32, 0],
  ['A2', 'A-2', 'I', 4, 7],
  ['B2', 'B-2', 'J', 8, 7],
  ['C2', 'C-2', 'A', 12, 7],
  ['D2', 'D-2', 'B', 16, 7],
  ['E2', 'E-2', 'D', 20, 7],
  ['F2', 'F-2', 'E', 24, 7],
  ['G2', 'G-2', 'F', 28, 7],
  ['H2', 'H-2', 'G', 32, 7],
];

const BUFFER_LAYOUT = [
  ['BUF1', 'BUF-1', 36, 0],
  ['BUF2', 'BUF-2', 40, 0],
  ['BUF3', 'BUF-3', 36, 7],
  ['BUF4', 'BUF-4', 40, 7],
];

function rackLocationClass(id) {
  if (['A2', 'B2', 'C2', 'D2', 'E2', 'F2', 'G2', 'H2'].includes(id)) {
    return 'fast_pick';
  }
  if (id === 'BUF1' || id === 'BUF3') {
    return 'overflow';
  }
  if (id === 'BUF2') {
    return 'quarantine';
  }
  if (id === 'BUF4') {
    return 'exception_inventory';
  }
  return 'reserve';
}

function createStaticWarehouse() {
  const truckDocks = [
    { id: 'DOCK-1', label: 'D1', colStart: 5, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-2', label: 'D2', colStart: 13, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-3', label: 'D3', colStart: 21, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-4', label: 'D4', colStart: 29, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-5', label: 'D5', colStart: 37, rowStart: 16, width: 4, height: 3 },
  ].map((dock) => ({
    ...dock,
    handoffCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 15 })),
    serviceCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 14 })),
  }));
  const receivingStaging = {
    label: 'Receiving staging',
    cells: truckDocks.flatMap((dock) => Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 13 }))),
    serviceCells: truckDocks.flatMap((dock) => Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 12 }))),
  };
  const chargingArea = {
    label: 'Charging',
    cells: Array.from({ length: 10 }, (_, index) => ({ col: 45, row: index + 4 })),
    serviceCells: Array.from({ length: 5 }, (_, index) => ({ col: 45, row: index + 4 })),
    queueCells: Array.from({ length: 5 }, (_, index) => ({ col: 45, row: index + 9 })),
  };
  const maintenanceArea = {
    label: 'Maintenance',
    cells: Array.from({ length: 5 }, (_, index) => ({ col: 0, row: index + 7 })),
    serviceCells: Array.from({ length: 3 }, (_, index) => ({ col: 0, row: index + 7 })),
    queueCells: Array.from({ length: 2 }, (_, index) => ({ col: 0, row: index + 10 })),
  };

  return {
    width: 46,
    height: 19,
    cellSize: 24,
    canvasWidth: 1104,
    canvasHeight: 456,
    truckDocks,
    receivingStaging,
    chargingArea,
    maintenanceArea,
    oneWayAisles: [
      { row: 5, colStart: 4, colEnd: 41, direction: 'east' },
      { row: 6, colStart: 4, colEnd: 41, direction: 'west' },
    ],
    chokePoints: [
      { col: 18, row: 5 },
      { col: 18, row: 6 },
      { col: 26, row: 5 },
      { col: 26, row: 6 },
      { col: 34, row: 5 },
      { col: 34, row: 6 },
    ],
    parkingSpots: [
      ...Array.from({ length: 5 }, (_, index) => ({ col: 1, row: index })),
      ...Array.from({ length: 5 }, (_, index) => ({ col: 44, row: index + 1 })),
    ],
    storageLocationClasses: [
      { id: 'fast_pick', label: 'Fast pick' },
      { id: 'reserve', label: 'Reserve' },
      { id: 'overflow', label: 'Overflow' },
      { id: 'quarantine', label: 'Quarantine' },
      { id: 'exception_inventory', label: 'Exception inventory' },
    ],
    workerPriorityCrossings: [
      {
        id: 'CROSS-1',
        label: 'West crossing',
        cells: [11, 12, 13, 14].map((row) => ({ col: 10, row })),
        bufferCells: [11, 12, 13, 14].flatMap((row) => [{ col: 9, row }, { col: 11, row }]),
      },
      {
        id: 'CROSS-2',
        label: 'Central-west crossing',
        cells: [11, 12, 13, 14].map((row) => ({ col: 18, row })),
        bufferCells: [11, 12, 13, 14].flatMap((row) => [{ col: 17, row }, { col: 19, row }]),
      },
      {
        id: 'CROSS-3',
        label: 'Central-east crossing',
        cells: [11, 12, 13, 14].map((row) => ({ col: 26, row })),
        bufferCells: [11, 12, 13, 14].flatMap((row) => [{ col: 25, row }, { col: 27, row }]),
      },
      {
        id: 'CROSS-4',
        label: 'East crossing',
        cells: [11, 12, 13, 14].map((row) => ({ col: 34, row })),
        bufferCells: [11, 12, 13, 14].flatMap((row) => [{ col: 33, row }, { col: 35, row }]),
      },
    ],
    slowZones: [{
      id: 'ZONE-STATION',
      label: 'Station apron',
      cells: [11, 12, 13, 14].flatMap((row) => Array.from({ length: 37 }, (_, i) => ({ col: i + 4, row }))),
    }],
    sharedAreas: [{
      id: 'AREA-STATIONS',
      label: 'Worker handoff corridor',
      cells: [11, 12, 13, 14].flatMap((row) => Array.from({ length: 37 }, (_, i) => ({ col: i + 4, row }))),
    }],
  };
}

function createRackTemplate(id, label, itemType, colStart, rowStart) {
  const locationClass = rackLocationClass(id);
  return {
    id,
    label,
    itemType,
    homeItemType: itemType,
    locationClass,
    colStart,
    rowStart,
    colEnd: colStart + 1,
    rowEnd: rowStart + 4,
    stockLevel: 0,
    slots: Array.from({ length: 5 }, (_, index) => ({
      index,
      itemType,
      packageId: null,
      locationClass,
    })),
  };
}

function createStaticRacks() {
  return {
    primaryRacks: PRIMARY_LAYOUT.map(([id, label, itemType, colStart, rowStart]) => createRackTemplate(id, label, itemType, colStart, rowStart)),
    bufferRacks: BUFFER_LAYOUT.map(([id, label, colStart, rowStart]) => createRackTemplate(id, label, '', colStart, rowStart)),
  };
}

function createPlaceholderDashboard() {
  const warehouse = createStaticWarehouse();
  const { primaryRacks, bufferRacks } = createStaticRacks();
  const dockModes = Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 'idle']));

  return {
    currentTick: 0,
    simulationSeconds: 0,
    dockModes,
    warehouse,
    robots: [],
    workers: [],
    inboundQueue: [],
    stagedInbound: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    stations: [],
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
      locationClassUtilization: {
        fast_pick: 40,
        reserve: 40,
        overflow: 10,
        quarantine: 5,
        exception_inventory: 5,
      },
      stockByLocationClass: {
        fast_pick: 0,
        reserve: 0,
        overflow: 0,
        quarantine: 0,
        exception_inventory: 0,
      },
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
      dockUtilization: Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 0])),
      workflowThroughputPerHour: {},
      stationPerformance: [],
      activeExceptionEvents: 0,
      resolvedExceptionEvents: 0,
    },
    safetySummary: {
      activeCrossingId: null,
      activeCrossingLabel: '',
      slowZoneLoad: 0,
      sharedAreaBlocks: 0,
      workerPriorityStops: 0,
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
      dockApproachLoad: Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 0])),
      congestionHotspots: [],
    },
    congestionHeatmap: [],
    primaryRacks,
    bufferRacks,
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
      robotUtilization: Array.from({ length: 10 }, (_, id) => ({ id, utilization: 0 })),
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
      onTimeCompletionRate: 0,
      chargingUptime: 100,
      failureRecoveryTime: 0,
      chargingQueueDepth: 0,
      workerBottleneckTicks: 0,
      manualExceptionsHandled: 0,
      workerPriorityStops: 0,
      fleetHealthSummary: {
        ok: 10,
        low_battery: 0,
        charging: 0,
        blocked: 0,
        degraded: 0,
        offline: 0,
        maintenance: 0,
        stuck: 0,
      },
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
      slotting: {
        weightedAssignedDistance: 0,
        randomBaselineDistance: 0,
        gainPercent: 0,
        lastPolicyRefreshTick: 0,
        optimizationCadenceTicks: 60,
        stockoutRiskCount: 0,
        fastPickFillPercent: 0,
      },
    },
    eventLog: [],
  };
}

function createPlaceholderFrame(staticDashboard) {
  return {
    snapshotId: 0,
    generatedAtMs: 0,
    currentTick: 0,
    simulationSeconds: 0,
    dockModes: { ...staticDashboard.dockModes },
    robots: [],
    workers: [],
    inboundQueue: [],
    stagedInbound: [],
    outboundQueue: [],
    primaryRacks: staticDashboard.primaryRacks,
    bufferRacks: staticDashboard.bufferRacks,
    safetySummary: staticDashboard.safetySummary,
  };
}

function createPlaceholderHealth() {
  return {
    status: 'unknown',
    paused: false,
    speed: 1,
    currentTick: 0,
  };
}

function mergeRackState(staticRacks, dynamicRacks) {
  const dynamicById = new Map(dynamicRacks.map((rack) => [rack.id, rack]));
  return staticRacks.map((rack) => {
    const dynamicRack = dynamicById.get(rack.id);
    if (!dynamicRack) {
      return rack;
    }
    const dynamicSlots = new Map(dynamicRack.slots.map((slot) => [slot.index, slot]));
    return {
      ...rack,
      itemType: dynamicRack.itemType ?? rack.itemType,
      homeItemType: dynamicRack.homeItemType ?? rack.homeItemType,
      locationClass: dynamicRack.locationClass ?? rack.locationClass,
      stockLevel: dynamicRack.stockLevel,
      slots: rack.slots.map((slot) => ({
        ...slot,
        ...(dynamicSlots.get(slot.index) ?? {}),
      })),
    };
  });
}

function mergeFrameSnapshot(staticDashboard, dynamicSnapshot) {
  return {
    snapshotId: dynamicSnapshot.snapshotId,
    generatedAtMs: dynamicSnapshot.generatedAtMs,
    currentTick: dynamicSnapshot.currentTick,
    simulationSeconds: dynamicSnapshot.simulationSeconds,
    dockModes: dynamicSnapshot.dockModes ?? staticDashboard.dockModes,
    robots: dynamicSnapshot.robots,
    workers: dynamicSnapshot.workers ?? [],
    inboundQueue: dynamicSnapshot.inboundQueue,
    stagedInbound: dynamicSnapshot.stagedInbound ?? [],
    outboundQueue: dynamicSnapshot.outboundQueue,
    primaryRacks: mergeRackState(staticDashboard.primaryRacks, dynamicSnapshot.primaryRacks),
    bufferRacks: mergeRackState(staticDashboard.bufferRacks, dynamicSnapshot.bufferRacks),
    safetySummary: dynamicSnapshot.safetySummary ?? staticDashboard.safetySummary,
  };
}

function createReplayEntry(frameSnapshot, dashboardSnapshot, healthSnapshot, statusSnapshot) {
  return {
    frame: {
      previousSnapshot: frameSnapshot,
      currentSnapshot: frameSnapshot,
      previousReceivedAtMs: frameSnapshot.generatedAtMs ?? 0,
      currentReceivedAtMs: frameSnapshot.generatedAtMs ?? 0,
      lastAppliedSnapshotId: frameSnapshot.snapshotId ?? 0,
    },
    dashboard: dashboardSnapshot,
    health: healthSnapshot,
    status: statusSnapshot,
    tick: frameSnapshot.currentTick ?? dashboardSnapshot.currentTick ?? 0,
  };
}

async function fetchJson(baseUrl, path) {
  const response = await fetch(`${baseUrl}${path}`);
  if (!response.ok) {
    throw new Error(`Python runtime request failed: ${response.status} ${response.statusText}`);
  }
  return response.json();
}

function nowMs() {
  return typeof performance !== 'undefined' && typeof performance.now === 'function' ? performance.now() : Date.now();
}

function createSubscriptionSet() {
  const listeners = new Set();
  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    notify() {
      listeners.forEach((listener) => listener());
    },
  };
}

export function createSimulationStore() {
  const baseUrl = ((import.meta.env?.VITE_SIM_API_URL) ?? DEFAULT_BASE_URL).replace(/\/$/, '');
  const initialDashboard = createPlaceholderDashboard();
  const initialFrame = createPlaceholderFrame(initialDashboard);
  const initialHealth = createPlaceholderHealth();

  let dashboard = initialDashboard;
  let health = initialHealth;
  let frameState = {
    previousSnapshot: initialFrame,
    currentSnapshot: initialFrame,
    previousReceivedAtMs: 0,
    currentReceivedAtMs: 0,
    lastAppliedSnapshotId: 0,
  };
  let runtimeStatus = {
    paused: false,
    speed: 1,
    connection: 'connecting',
    started: false,
    replayActive: false,
    replayPlaying: false,
    replayIndex: -1,
    replayLength: 0,
    scenarioCatalog: {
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
    },
    scenarioId: 'normal_day',
    policyId: 'balanced',
    seed: 1337,
    comparison: null,
    comparisonInFlight: false,
  };
  let replayHistory = [];

  let frameTimer = null;
  let dashboardTimer = null;
  let healthTimer = null;
  let replayTimer = null;
  let frameInFlight = null;
  let dashboardInFlight = null;
  let healthInFlight = null;
  let scenarioCatalogInFlight = null;
  let comparisonInFlight = null;
  let pollingToken = 0;
  let controlVersion = 0;

  const frameListeners = createSubscriptionSet();
  const dashboardListeners = createSubscriptionSet();
  const healthListeners = createSubscriptionSet();
  const statusListeners = createSubscriptionSet();

  function setStatus(patch) {
    const nextStatus = { ...runtimeStatus, ...patch };
    const changed = Object.keys(nextStatus).some((key) => nextStatus[key] !== runtimeStatus[key]);
    if (!changed) {
      return;
    }
    runtimeStatus = nextStatus;
    statusListeners.notify();
  }

  function setConnection(connection) {
    setStatus({ connection });
  }

  function currentReplayEntry() {
    if (!runtimeStatus.replayActive || replayHistory.length === 0) {
      return null;
    }
    const index = Math.min(Math.max(runtimeStatus.replayIndex, 0), replayHistory.length - 1);
    return replayHistory[index] ?? null;
  }

  function applyDashboardSnapshot(snapshot) {
    dashboard = {
      ...snapshot,
      warehouse: snapshot.warehouse ?? dashboard.warehouse ?? initialDashboard.warehouse,
      controlSummary: snapshot.controlSummary ?? dashboard.controlSummary ?? initialDashboard.controlSummary,
      analyticsSummary: snapshot.analyticsSummary ?? dashboard.analyticsSummary ?? initialDashboard.analyticsSummary,
    };
    if (snapshot.controlSummary) {
      setStatus({
        scenarioId: snapshot.controlSummary.currentScenarioId ?? runtimeStatus.scenarioId,
        policyId: snapshot.controlSummary.currentPolicyId ?? runtimeStatus.policyId,
      });
    }
    dashboardListeners.notify();
  }

  function applyHealthSnapshot(snapshot) {
    health = snapshot;
    healthListeners.notify();
    setStatus({
      paused: snapshot.paused,
      speed: snapshot.speed,
    });
  }

  function applyFrameSnapshot(dynamicSnapshot) {
    const merged = mergeFrameSnapshot(initialDashboard, dynamicSnapshot);
    if (merged.snapshotId <= frameState.lastAppliedSnapshotId) {
      return false;
    }

    const receivedAtMs = nowMs();
    frameState = {
      previousSnapshot: frameState.currentSnapshot,
      currentSnapshot: merged,
      previousReceivedAtMs: frameState.currentReceivedAtMs,
      currentReceivedAtMs: receivedAtMs,
      lastAppliedSnapshotId: merged.snapshotId,
    };
    replayHistory = [...replayHistory.slice(-(MAX_REPLAY_HISTORY - 1)), createReplayEntry(merged, dashboard, health, runtimeStatus)];
    frameListeners.notify();
    return true;
  }

  function clearTimer(timerId) {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
    return null;
  }

  function clearReplayTimer() {
    replayTimer = clearTimer(replayTimer);
  }

  function scheduleFramePoll(delayMs, token) {
    frameTimer = clearTimer(frameTimer);
    frameTimer = setTimeout(() => {
      void requestFrame(token);
    }, delayMs);
  }

  function scheduleDashboardPoll(delayMs, token) {
    dashboardTimer = clearTimer(dashboardTimer);
    dashboardTimer = setTimeout(() => {
      void requestDashboard(token);
    }, delayMs);
  }

  function scheduleHealthPoll(delayMs, token) {
    healthTimer = clearTimer(healthTimer);
    healthTimer = setTimeout(() => {
      void requestHealth(token);
    }, delayMs);
  }

  function scheduleReplayStep() {
    clearReplayTimer();
    replayTimer = setTimeout(() => {
      const nextIndex = Math.min(runtimeStatus.replayIndex + 1, replayHistory.length - 1);
      if (nextIndex >= replayHistory.length - 1) {
        setStatus({ replayIndex: nextIndex, replayPlaying: false });
        clearReplayTimer();
        return;
      }
      setStatus({ replayIndex: nextIndex });
      scheduleReplayStep();
    }, REPLAY_STEP_MS);
  }

  async function requestFrame(token = pollingToken) {
    if (frameInFlight) {
      return frameInFlight;
    }
    frameInFlight = fetchJson(baseUrl, '/frame')
      .then((snapshot) => {
        if (token !== pollingToken) {
          return frameState.currentSnapshot;
        }
        applyFrameSnapshot(snapshot);
        setConnection('online');
        return frameState.currentSnapshot;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return frameState.currentSnapshot;
      })
      .finally(() => {
        frameInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleFramePoll(SIMULATION.FRAME_REFRESH_MS, token);
        }
      });

    return frameInFlight;
  }

  async function requestDashboard(token = pollingToken) {
    if (dashboardInFlight) {
      return dashboardInFlight;
    }
    dashboardInFlight = fetchJson(baseUrl, '/dashboard')
      .then((snapshot) => {
        if (token !== pollingToken) {
          return dashboard;
        }
        applyDashboardSnapshot(snapshot);
        setConnection('online');
        return dashboard;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return dashboard;
      })
      .finally(() => {
        dashboardInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleDashboardPoll(SIMULATION.DASHBOARD_REFRESH_MS, token);
        }
      });

    return dashboardInFlight;
  }

  async function requestHealth(token = pollingToken) {
    if (healthInFlight) {
      return healthInFlight;
    }
    const controlVersionAtRequest = controlVersion;
    healthInFlight = fetchJson(baseUrl, '/health')
      .then((snapshot) => {
        if (token !== pollingToken || controlVersionAtRequest < controlVersion) {
          return health;
        }
        applyHealthSnapshot(snapshot);
        setConnection('online');
        return health;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return health;
      })
      .finally(() => {
        healthInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleHealthPoll(HEALTH_REFRESH_MS, token);
        }
      });

    return healthInFlight;
  }

  async function requestScenarioCatalog() {
    if (scenarioCatalogInFlight) {
      return scenarioCatalogInFlight;
    }
    scenarioCatalogInFlight = fetchJson(baseUrl, '/scenarios')
      .then((catalog) => {
        setStatus({
          scenarioCatalog: catalog,
          scenarioId: runtimeStatus.scenarioId || catalog.defaultScenarioId,
          policyId: runtimeStatus.policyId || catalog.defaultPolicyId,
        });
        return catalog;
      })
      .catch((error) => {
        console.error(error);
        return runtimeStatus.scenarioCatalog;
      })
      .finally(() => {
        scenarioCatalogInFlight = null;
      });
    return scenarioCatalogInFlight;
  }

  function refreshAll(token = pollingToken) {
    return Promise.all([
      requestFrame(token),
      requestDashboard(token),
      requestHealth(token),
    ]);
  }

  async function sendControl(path, { paused, speed, refreshDashboardAfter = false } = {}) {
    controlVersion += 1;
    if (typeof paused === 'boolean') {
      setStatus({ paused });
    }
    if (typeof speed === 'number') {
      setStatus({ speed });
    }

    try {
      const snapshot = await fetchJson(baseUrl, path);
      applyFrameSnapshot(snapshot);
      setConnection('online');
      if (refreshDashboardAfter) {
        void requestDashboard(pollingToken);
      }
      void requestHealth(pollingToken);
      return snapshot;
    } catch (error) {
      console.error(error);
      setConnection('offline');
      throw error;
    }
  }

  function reset() {
    return sendControl('/reset', { paused: false, refreshDashboardAfter: true });
  }

  function pause() {
    return sendControl('/pause', { paused: true });
  }

  function resume() {
    return sendControl('/resume', { paused: false });
  }

  function setSpeed(speed) {
    return sendControl(`/speed?value=${speed}`, { speed });
  }

  function applyScenario({ scenarioId, seed }) {
    const nextSeed = Number(seed) || runtimeStatus.seed || 1337;
    setStatus({ scenarioId, seed: nextSeed });
    return sendControl(`/reset?scenario=${encodeURIComponent(scenarioId)}&seed=${nextSeed}`, {
      paused: false,
      refreshDashboardAfter: true,
    });
  }

  function setPolicy(policyId) {
    setStatus({ policyId });
    return sendControl(`/policy?value=${encodeURIComponent(policyId)}`, { refreshDashboardAfter: true });
  }

  async function runComparison({ scenarioId, seed, baselinePolicyId, candidatePolicyId }) {
    if (comparisonInFlight) {
      return comparisonInFlight;
    }
    setStatus({ comparisonInFlight: true });
    comparisonInFlight = fetchJson(
      baseUrl,
      `/compare?scenario=${encodeURIComponent(scenarioId)}&seed=${Number(seed) || 1337}&baseline_policy=${encodeURIComponent(baselinePolicyId)}&candidate_policy=${encodeURIComponent(candidatePolicyId)}`,
    )
      .then((comparison) => {
        setStatus({ comparison, comparisonInFlight: false });
        return comparison;
      })
      .catch((error) => {
        console.error(error);
        setStatus({ comparisonInFlight: false });
        throw error;
      })
      .finally(() => {
        comparisonInFlight = null;
      });
    return comparisonInFlight;
  }

  function enterReplay() {
    if (replayHistory.length === 0) {
      return;
    }
    setStatus({
      replayActive: true,
      replayPlaying: false,
      replayIndex: replayHistory.length - 1,
      replayLength: replayHistory.length,
    });
  }

  function exitReplay() {
    clearReplayTimer();
    setStatus({
      replayActive: false,
      replayPlaying: false,
      replayIndex: replayHistory.length - 1,
      replayLength: replayHistory.length,
    });
  }

  function setReplayIndex(index) {
    if (replayHistory.length === 0) {
      return;
    }
    clearReplayTimer();
    setStatus({
      replayActive: true,
      replayPlaying: false,
      replayIndex: Math.min(Math.max(index, 0), replayHistory.length - 1),
      replayLength: replayHistory.length,
    });
  }

  function toggleReplayPlayback() {
    if (!runtimeStatus.replayActive) {
      enterReplay();
      return;
    }
    if (runtimeStatus.replayPlaying) {
      clearReplayTimer();
      setStatus({ replayPlaying: false });
      return;
    }
    setStatus({ replayPlaying: true });
    scheduleReplayStep();
  }

  return {
    start() {
      if (runtimeStatus.started) {
        return;
      }
      pollingToken += 1;
      setStatus({ started: true, connection: 'connecting' });
      void requestScenarioCatalog();
      scheduleFramePoll(0, pollingToken);
      scheduleDashboardPoll(0, pollingToken);
      scheduleHealthPoll(0, pollingToken);
    },

    stop() {
      if (!runtimeStatus.started) {
        return;
      }
      pollingToken += 1;
      frameTimer = clearTimer(frameTimer);
      dashboardTimer = clearTimer(dashboardTimer);
      healthTimer = clearTimer(healthTimer);
      clearReplayTimer();
      setStatus({ started: false });
    },

    reset,

    applyScenario,

    pause,

    resume,

    togglePause() {
      return runtimeStatus.paused ? resume() : pause();
    },

    setSpeed,

    setPolicy,

    runComparison,

    enterReplay,

    exitReplay,

    setReplayIndex,

    toggleReplayPlayback,

    refresh() {
      return refreshAll(pollingToken);
    },

    getFrame() {
      return currentReplayEntry()?.frame ?? frameState;
    },

    getDashboard() {
      return currentReplayEntry()?.dashboard ?? dashboard;
    },

    getHealth() {
      return currentReplayEntry()?.health ?? health;
    },

    getStatus() {
      return runtimeStatus;
    },

    subscribeFrame(listener) {
      return frameListeners.subscribe(listener);
    },

    subscribeDashboard(listener) {
      return dashboardListeners.subscribe(listener);
    },

    subscribeHealth(listener) {
      return healthListeners.subscribe(listener);
    },

    subscribeStatus(listener) {
      return statusListeners.subscribe(listener);
    },
  };
}
