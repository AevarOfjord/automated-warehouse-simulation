import { SIMULATION } from '../constants';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8080';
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

function toFrameSnapshot(snapshot) {
  return {
    currentTick: snapshot.currentTick,
    simulationSeconds: snapshot.simulationSeconds,
    warehouse: snapshot.warehouse,
    robots: snapshot.robots,
    inboundQueue: snapshot.inboundQueue,
    outboundQueue: snapshot.outboundQueue,
    primaryRacks: snapshot.primaryRacks,
    bufferRacks: snapshot.bufferRacks,
  };
}

function toDashboardSnapshot(snapshot) {
  return {
    currentTick: snapshot.currentTick,
    simulationSeconds: snapshot.simulationSeconds,
    warehouse: snapshot.warehouse,
    primaryRacks: snapshot.primaryRacks,
    bufferRacks: snapshot.bufferRacks,
    inboundQueue: snapshot.inboundQueue,
    outboundQueue: snapshot.outboundQueue,
    waitingInbound: snapshot.waitingInbound,
    waitingOutbound: snapshot.waitingOutbound,
    popularity: snapshot.popularity,
    metrics: snapshot.metrics,
    eventLog: snapshot.eventLog.slice(0, 20),
  };
}

async function fetchJson(baseUrl, path) {
  const response = await fetch(`${baseUrl}${path}`);
  if (!response.ok) {
    throw new Error(`Native runtime request failed: ${response.status} ${response.statusText}`);
  }
  return response.json();
}

export function createCppSimulationRuntime() {
  const baseUrl = ((import.meta.env?.VITE_NATIVE_SIM_URL) ?? DEFAULT_BASE_URL).replace(/\/$/, '');
  let paused = false;
  let speedMultiplier = 1;
  let lastTimestamp = null;
  let accumulatedTicks = 0;
  let inFlight = null;
  let lastFetchTimestamp = 0;
  let frameSnapshot = createPlaceholderSnapshot();
  let dashboardSnapshot = frameSnapshot;

  function commitSnapshot(nextSnapshot) {
    frameSnapshot = toFrameSnapshot(nextSnapshot);
    dashboardSnapshot = toDashboardSnapshot(nextSnapshot);
    return frameSnapshot;
  }

  function requestSnapshot(path, timestamp = 0) {
    if (!inFlight) {
      lastFetchTimestamp = timestamp;
      inFlight = fetchJson(baseUrl, path)
        .then((nextSnapshot) => commitSnapshot(nextSnapshot))
        .catch((error) => {
          console.error(error);
          return frameSnapshot;
        })
        .finally(() => {
          inFlight = null;
        });
    }
    return inFlight;
  }

  function requestControl(path, { resetClock = false, updatePaused } = {}) {
    return fetchJson(baseUrl, path)
      .then((nextSnapshot) => {
        if (resetClock) {
          lastTimestamp = null;
          accumulatedTicks = 0;
          lastFetchTimestamp = 0;
        }
        if (typeof updatePaused === 'boolean') {
          paused = updatePaused;
        }
        return commitSnapshot(nextSnapshot);
      })
      .catch((error) => {
        console.error(error);
        return frameSnapshot;
      });
  }

  return {
    tick(timestamp) {
      if (!paused && lastTimestamp !== null) {
        const elapsedMs = timestamp - lastTimestamp;
        accumulatedTicks += (elapsedMs / 1000) * TICK_RATE;
      }

      const wholeTicks = Math.floor(accumulatedTicks);
      const canPoll = timestamp - lastFetchTimestamp >= SIMULATION.FRAME_REFRESH_MS;
      if (wholeTicks > 0 && canPoll) {
        accumulatedTicks -= wholeTicks;
        requestSnapshot(`/step?ticks=${wholeTicks}`, timestamp);
      } else if (frameSnapshot.currentTick === 0 && !inFlight && canPoll) {
        requestSnapshot('/snapshot', timestamp);
      }

      lastTimestamp = timestamp;
      return frameSnapshot;
    },
    reset() {
      requestControl('/reset', { resetClock: true, updatePaused: false });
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
      requestControl('/pause', { updatePaused: true });
    },
    resume() {
      paused = false;
      requestControl('/resume', { resetClock: true, updatePaused: false });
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
      requestControl(`/speed?value=${speed}`);
    },
    getSpeed() {
      return speedMultiplier;
    },
  };
}
