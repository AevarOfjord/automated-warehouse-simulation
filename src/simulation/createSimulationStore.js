import { SIMULATION } from '../constants.js';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';
const HEALTH_REFRESH_MS = 2000;

const PRIMARY_LAYOUT = [
  ['A', 'A', 2, 0],
  ['B', 'B', 6, 0],
  ['C', 'C', 10, 0],
  ['D', 'D', 14, 0],
  ['E', 'E', 2, 7],
  ['F', 'F', 6, 7],
  ['G', 'G', 10, 7],
  ['H', 'H', 14, 7],
  ['I', 'I', 2, 14],
  ['J', 'J', 6, 14],
];

const BUFFER_LAYOUT = [
  ['BUF1', 'BUF-1', 10, 14],
  ['BUF2', 'BUF-2', 14, 14],
];

function createStaticWarehouse() {
  return {
    width: 22,
    height: 19,
    cellSize: 24,
    canvasWidth: 528,
    canvasHeight: 456,
    dockZones: {
      outbound: {
        label: 'OUTBOUND',
        colStart: 19,
        rowStart: 0,
        width: 3,
        height: 5,
        accessCell: { col: 18, row: 2 },
        accessCells: Array.from({ length: 5 }, (_, index) => ({ col: 18, row: index })),
      },
      inbound: {
        label: 'INBOUND',
        colStart: 19,
        rowStart: 14,
        width: 3,
        height: 5,
        accessCell: { col: 18, row: 16 },
        accessCells: Array.from({ length: 5 }, (_, index) => ({ col: 18, row: 14 + index })),
      },
    },
    parkingSpots: [
      { col: 21, row: 7 },
      { col: 21, row: 8 },
      { col: 21, row: 9 },
      { col: 21, row: 10 },
      { col: 21, row: 11 },
    ],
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
    primaryRacks: PRIMARY_LAYOUT.map(([id, itemType, colStart, rowStart]) => createRackTemplate(id, id, itemType, colStart, rowStart)),
    bufferRacks: BUFFER_LAYOUT.map(([id, label, colStart, rowStart]) => createRackTemplate(id, label, '', colStart, rowStart)),
  };
}

function createPlaceholderDashboard() {
  const warehouse = createStaticWarehouse();
  const { primaryRacks, bufferRacks } = createStaticRacks();

  return {
    currentTick: 0,
    simulationSeconds: 0,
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
      robotUtilization: [],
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
