import { SIMULATION } from '../constants.js';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';
const HEALTH_REFRESH_MS = 2000;

const PRIMARY_LAYOUT = [
  ['A1', 'A-1', 'A', 2, 0],
  ['B1', 'B-1', 'B', 6, 0],
  ['C1', 'C-1', 'C', 10, 0],
  ['D1', 'D-1', 'D', 14, 0],
  ['E1', 'E-1', 'E', 18, 0],
  ['F1', 'F-1', 'F', 22, 0],
  ['G1', 'G-1', 'G', 26, 0],
  ['H1', 'H-1', 'H', 30, 0],
  ['A2', 'A-2', 'I', 2, 7],
  ['B2', 'B-2', 'J', 6, 7],
  ['C2', 'C-2', 'A', 10, 7],
  ['D2', 'D-2', 'B', 14, 7],
  ['E2', 'E-2', 'D', 18, 7],
  ['F2', 'F-2', 'E', 22, 7],
  ['G2', 'G-2', 'F', 26, 7],
  ['H2', 'H-2', 'G', 30, 7],
];

const BUFFER_LAYOUT = [
  ['BUF1', 'BUF-1', 34, 0],
  ['BUF2', 'BUF-2', 38, 0],
  ['BUF3', 'BUF-3', 34, 7],
  ['BUF4', 'BUF-4', 38, 7],
];

function createStaticWarehouse() {
  const truckDocks = [
    { id: 'DOCK-1', label: 'D1', colStart: 3, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-2', label: 'D2', colStart: 11, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-3', label: 'D3', colStart: 19, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-4', label: 'D4', colStart: 27, rowStart: 16, width: 4, height: 3 },
    { id: 'DOCK-5', label: 'D5', colStart: 35, rowStart: 16, width: 4, height: 3 },
  ].map((dock) => ({
    ...dock,
    handoffCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 15 })),
    serviceCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 14 })),
  }));

  return {
    width: 44,
    height: 19,
    cellSize: 24,
    canvasWidth: 1056,
    canvasHeight: 456,
    truckDocks,
    parkingSpots: Array.from({ length: 5 }, (_, row) => [{ col: 42, row }, { col: 43, row }]).flat(),
  };
}

function createRackTemplate(id, label, itemType, colStart, rowStart) {
  return {
    id,
    label,
    itemType,
    colStart,
    rowStart,
    colEnd: colStart + 1,
    rowEnd: rowStart + 4,
    stockLevel: 0,
    slots: Array.from({ length: 5 }, (_, index) => ({
      index,
      itemType,
      packageId: null,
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
    inboundQueue: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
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
      queueDepth: { inbound: 0, outbound: 0, waitingInbound: 0, waitingOutbound: 0 },
      racksAtThreshold: 0,
      stockSummary: { primary: 0, buffer: 0 },
      avgRobotUtilization: 0,
      slotting: { weightedAssignedDistance: 0, randomBaselineDistance: 0, gainPercent: 0 },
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
    inboundQueue: [],
    outboundQueue: [],
    primaryRacks: staticDashboard.primaryRacks,
    bufferRacks: staticDashboard.bufferRacks,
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
    inboundQueue: dynamicSnapshot.inboundQueue,
    outboundQueue: dynamicSnapshot.outboundQueue,
    primaryRacks: mergeRackState(staticDashboard.primaryRacks, dynamicSnapshot.primaryRacks),
    bufferRacks: mergeRackState(staticDashboard.bufferRacks, dynamicSnapshot.bufferRacks),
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
  };

  let frameTimer = null;
  let dashboardTimer = null;
  let healthTimer = null;
  let frameInFlight = null;
  let dashboardInFlight = null;
  let healthInFlight = null;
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

  function applyDashboardSnapshot(snapshot) {
    dashboard = {
      ...snapshot,
      warehouse: snapshot.warehouse ?? dashboard.warehouse ?? initialDashboard.warehouse,
    };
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
    frameListeners.notify();
    return true;
  }

  function clearTimer(timerId) {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
    return null;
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

  return {
    start() {
      if (runtimeStatus.started) {
        return;
      }
      pollingToken += 1;
      setStatus({ started: true, connection: 'connecting' });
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
      setStatus({ started: false });
    },

    reset,

    pause,

    resume,

    togglePause() {
      return runtimeStatus.paused ? resume() : pause();
    },

    setSpeed,

    refresh() {
      return refreshAll(pollingToken);
    },

    getFrame() {
      return frameState;
    },

    getDashboard() {
      return dashboard;
    },

    getHealth() {
      return health;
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
