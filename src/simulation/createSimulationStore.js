import { SIMULATION } from '../constants.js';

// Optional chaining: Node unit tests load this module without Vite's import.meta.env.
const DEFAULT_BASE_URL = import.meta.env?.VITE_API_URL ?? 'http://127.0.0.1:8000';
const HEALTH_REFRESH_MS = 2000;
const MAX_REPLAY_HISTORY = 240;
const REPLAY_STEP_MS = 500;

// 18 racks — 3 levels × 6 racks, at cols [13,16,19,22,25,28], row starts [0,7,14].
// Item types are assigned dynamically by the backend; racks carry no static item type.
const PRIMARY_LAYOUT = [
  ['L1R1', 'L1-R1', '', 13, 0],
  ['L1R2', 'L1-R2', '', 16, 0],
  ['L1R3', 'L1-R3', '', 19, 0],
  ['L1R4', 'L1-R4', '', 22, 0],
  ['L1R5', 'L1-R5', '', 25, 0],
  ['L1R6', 'L1-R6', '', 28, 0],
  ['L2R1', 'L2-R1', '', 13, 7],
  ['L2R2', 'L2-R2', '', 16, 7],
  ['L2R3', 'L2-R3', '', 19, 7],
  ['L2R4', 'L2-R4', '', 22, 7],
  ['L2R5', 'L2-R5', '', 25, 7],
  ['L2R6', 'L2-R6', '', 28, 7],
  ['L3R1', 'L3-R1', '', 13, 14],
  ['L3R2', 'L3-R2', '', 16, 14],
  ['L3R3', 'L3-R3', '', 19, 14],
  ['L3R4', 'L3-R4', '', 22, 14],
  ['L3R5', 'L3-R5', '', 25, 14],
  ['L3R6', 'L3-R6', '', 28, 14],
];

// No buffer racks in the current layout; the backend's BUFFER_LAYOUT is empty.
const BUFFER_LAYOUT = [];

function rackLocationClass(_id) {
  return 'reserve';
}

function createStaticWarehouse() {
  // 12 dedicated charging/home spots — 3 vertical stacks at cols 12, 15, 18.
  const chargeHomeCells = [
    { col: 12, row: 26 }, { col: 12, row: 25 }, { col: 12, row: 24 }, { col: 12, row: 23 },
    { col: 15, row: 26 }, { col: 15, row: 25 }, { col: 15, row: 24 }, { col: 15, row: 23 },
    { col: 18, row: 26 }, { col: 18, row: 25 }, { col: 18, row: 24 }, { col: 18, row: 23 },
  ];

  // 2 receiving docks (left) + 2 shipping docks (right), all at row 24.
  const truckDocks = [
    { id: 'RECV-1', label: 'R1', dockType: 'receiving', colStart: 1,  rowStart: 24, width: 4, height: 3 },
    { id: 'RECV-2', label: 'R2', dockType: 'receiving', colStart: 6,  rowStart: 24, width: 4, height: 3 },
    { id: 'SHIP-1', label: 'S1', dockType: 'shipping',  colStart: 26, rowStart: 24, width: 4, height: 3 },
    { id: 'SHIP-2', label: 'S2', dockType: 'shipping',  colStart: 31, rowStart: 24, width: 4, height: 3 },
  ].map((dock) => ({
    ...dock,
    handoffCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 23 })),
    serviceCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 22 })),
  }));

  return {
    width: 36,
    height: 27,
    cellSize: 24,
    canvasWidth: 904,
    canvasHeight: 688,
    truckDocks,
    receivingStaging: { label: 'Receiving staging', cells: [], serviceCells: [] },
    chargingArea: {
      label: 'Charging',
      cells: chargeHomeCells,
      serviceCells: chargeHomeCells,
      queueCells: [],
    },
    maintenanceArea: {
      label: 'Maintenance',
      cells: [{ col: 22, row: 26 }, { col: 23, row: 26 }],
      serviceCells: [{ col: 22, row: 26 }, { col: 23, row: 26 }],
      queueCells: [],
    },
    // Two transfer-lane pairs: row 5/6 and row 12/13.
    oneWayAisles: [
      { row: 5,  colStart: 12, colEnd: 29, direction: 'west' },
      { row: 6,  colStart: 12, colEnd: 29, direction: 'east' },
      { row: 12, colStart: 12, colEnd: 29, direction: 'west' },
      { row: 13, colStart: 12, colEnd: 29, direction: 'east' },
    ],
    // Transfer-lane entry/exit choke points (full list comes from backend).
    chokePoints: [
      { col: 12, row: 5  }, { col: 12, row: 6  }, { col: 29, row: 5  }, { col: 29, row: 6  },
      { col: 12, row: 12 }, { col: 12, row: 13 }, { col: 29, row: 12 }, { col: 29, row: 13 },
    ],
    parkingSpots: chargeHomeCells,
    storageLocationClasses: [{ id: 'reserve', label: 'Reserve' }],
    slowZones: [],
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
    activeInboundTrucks: [],
    waitingInboundTrucks: [],
    outboundBacklogSummary: {
      orderCount: 0,
      lineCount: 0,
      unitsByItemType: {},
    },
    activeShippingWaves: [],
    dockAssignments: [],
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
      robotUtilization: Array.from({ length: 12 }, (_, id) => ({ id, utilization: 0 })),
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
      fleetHealthSummary: {
        ok: 12,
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
    inboundFlow: staticDashboard.inboundFlow,
    stagedInbound: [],
    outboundQueue: [],
    outboundFlow: staticDashboard.outboundFlow,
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
    inboundFlow: dynamicSnapshot.inboundFlow ?? staticDashboard.inboundFlow,
    stagedInbound: dynamicSnapshot.stagedInbound ?? [],
    outboundQueue: dynamicSnapshot.outboundQueue,
    outboundFlow: dynamicSnapshot.outboundFlow ?? staticDashboard.outboundFlow,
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
    prerunLoading: false,
    prerunMode: false,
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
    const stepMs = runtimeStatus.prerunMode ? 100 : REPLAY_STEP_MS;
    replayTimer = setTimeout(() => {
      const nextIndex = Math.min(runtimeStatus.replayIndex + 1, replayHistory.length - 1);
      if (nextIndex >= replayHistory.length - 1) {
        setStatus({ replayIndex: nextIndex, replayPlaying: false });
        clearReplayTimer();
        return;
      }
      setStatus({ replayIndex: nextIndex });
      scheduleReplayStep();
    }, stepMs);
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

  async function startPrerun({ minutes = 5, scenario, seed, policy } = {}) {
    if (runtimeStatus.prerunLoading) return;
    setStatus({ prerunLoading: true });
    try {
      const params = new URLSearchParams({ minutes: String(minutes) });
      if (scenario) params.set('scenario', scenario);
      if (seed) params.set('seed', String(seed));
      if (policy) params.set('policy', policy);

      await fetchJson(baseUrl, `/prerun?${params}`);
      const result = await fetchJson(baseUrl, '/prerun/frames');

      const loadedFrames = (result.frames ?? []).map((f, i) => {
        const t = i * 100;
        const entry = { ...f, generatedAtMs: t };
        return {
          frame: {
            previousSnapshot: entry,
            currentSnapshot: entry,
            previousReceivedAtMs: t,
            currentReceivedAtMs: t,
            lastAppliedSnapshotId: f.snapshotId ?? i,
          },
          dashboard,
          health,
          status: runtimeStatus,
          tick: f.currentTick ?? 0,
        };
      });

      replayHistory = loadedFrames;
      setStatus({
        prerunLoading: false,
        prerunMode: true,
        replayActive: true,
        replayPlaying: false,
        replayIndex: 0,
        replayLength: loadedFrames.length,
      });
    } catch (error) {
      console.error('Pre-run failed:', error);
      setStatus({ prerunLoading: false });
    }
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
      prerunMode: false,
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

    startPrerun,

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
