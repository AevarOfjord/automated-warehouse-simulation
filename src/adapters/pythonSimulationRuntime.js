import { SIMULATION } from '../constants.js';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';
const TICK_RATE = 10;

function createPlaceholderSnapshot() {
  const warehouse = {
    width: 22,
    height: 19,
    cellSize: 24,
    canvasWidth: 528,
    canvasHeight: 456,
    dockZones: {
      outbound: { label: 'OUTBOUND', colStart: 19, rowStart: 0, width: 3, height: 5, accessCell: { col: 20, row: 1 } },
      inbound: { label: 'INBOUND', colStart: 19, rowStart: 14, width: 3, height: 5, accessCell: { col: 20, row: 16 } },
    },
    parkingSpots: [
      { col: 21, row: 7 },
      { col: 21, row: 8 },
      { col: 21, row: 9 },
      { col: 21, row: 10 },
      { col: 21, row: 11 },
    ],
  };

  return {
    currentTick: 0,
    simulationSeconds: 0,
    warehouse,
    robots: [],
    inboundQueue: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    primaryRacks: [],
    bufferRacks: [],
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
      slotting: {
        weightedAssignedDistance: 0,
        randomBaselineDistance: 0,
        gainPercent: 0,
      },
    },
    eventLog: [],
  };
}

async function fetchJson(baseUrl, path) {
  const response = await fetch(`${baseUrl}${path}`);
  if (!response.ok) {
    throw new Error(`Python runtime request failed: ${response.status} ${response.statusText}`);
  }
  return response.json();
}

export function createPythonSimulationRuntime() {
  const baseUrl = ((import.meta.env?.VITE_SIM_API_URL) ?? DEFAULT_BASE_URL).replace(/\/$/, '');
  let paused = false;
  let speedMultiplier = 1;
  let lastTimestamp = null;
  let accumulatedTicks = 0;
  let frameInFlight = null;
  let dashboardInFlight = null;
  let lastFrameFetchTimestamp = 0;
  let lastDashboardFetchTimestamp = 0;
  let frameSnapshot = createPlaceholderSnapshot();
  let dashboardSnapshot = frameSnapshot;

  function refreshDashboard(timestamp = 0) {
    if (!dashboardInFlight && timestamp - lastDashboardFetchTimestamp >= SIMULATION.DASHBOARD_REFRESH_MS) {
      lastDashboardFetchTimestamp = timestamp;
      dashboardInFlight = fetchJson(baseUrl, '/dashboard')
        .then((snapshot) => {
          dashboardSnapshot = snapshot;
          return snapshot;
        })
        .catch((error) => {
          console.error(error);
          return dashboardSnapshot;
        })
        .finally(() => {
          dashboardInFlight = null;
        });
    }
    return dashboardInFlight;
  }

  function requestFrame(path, timestamp = 0, { resetClock = false, updatePaused } = {}) {
    if (!frameInFlight) {
      lastFrameFetchTimestamp = timestamp;
      frameInFlight = fetchJson(baseUrl, path)
        .then((snapshot) => {
          frameSnapshot = snapshot;
          return Promise.resolve(refreshDashboard(timestamp)).then(() => frameSnapshot);
        })
        .catch((error) => {
          console.error(error);
          return frameSnapshot;
        })
        .finally(() => {
          if (resetClock) {
            lastTimestamp = null;
            accumulatedTicks = 0;
          }
          if (typeof updatePaused === 'boolean') {
            paused = updatePaused;
          }
          frameInFlight = null;
        });
    }
    return frameInFlight;
  }

  return {
    tick(timestamp) {
      if (!paused && lastTimestamp !== null) {
        const elapsedMs = timestamp - lastTimestamp;
        accumulatedTicks += (elapsedMs / 1000) * TICK_RATE;
      }

      const wholeTicks = Math.floor(accumulatedTicks);
      const canPoll = timestamp - lastFrameFetchTimestamp >= SIMULATION.FRAME_REFRESH_MS;
      if (wholeTicks > 0 && canPoll) {
        const stepTicks = Math.max(1, Math.min(wholeTicks, SIMULATION.MAX_FRAME_STEPS_PER_POLL));
        accumulatedTicks -= stepTicks;
        requestFrame(`/frame?step=${stepTicks}`, timestamp);
      } else if (frameSnapshot.currentTick === 0 && !frameInFlight && canPoll) {
        requestFrame('/frame', timestamp);
      }

      refreshDashboard(timestamp);
      lastTimestamp = timestamp;
      return frameSnapshot;
    },
    reset() {
      requestFrame('/reset', 0, { resetClock: true, updatePaused: false });
    },
    getState() {
      return dashboardSnapshot;
    },
    getFrameState() {
      return frameSnapshot;
    },
    getDashboardState() {
      return dashboardSnapshot;
    },
    pause() {
      paused = true;
      requestFrame('/pause', 0, { updatePaused: true });
    },
    resume() {
      paused = false;
      requestFrame('/resume', 0, { resetClock: true, updatePaused: false });
    },
    togglePause() {
      if (paused) {
        this.resume();
      } else {
        this.pause();
      }
      return !paused;
    },
    isPaused() {
      return paused;
    },
    setSpeed(speed) {
      speedMultiplier = speed;
      requestFrame(`/speed?value=${speed}`, 0);
    },
    getSpeed() {
      return speedMultiplier;
    },
  };
}
