import { SIMULATION } from '../constants.js';

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';
const TICK_RATE = 10;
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

function mergeFrameSnapshot(staticSnapshot, dynamicSnapshot) {
  return {
    ...staticSnapshot,
    currentTick: dynamicSnapshot.currentTick,
    simulationSeconds: dynamicSnapshot.simulationSeconds,
    robots: dynamicSnapshot.robots,
    inboundQueue: dynamicSnapshot.inboundQueue,
    outboundQueue: dynamicSnapshot.outboundQueue,
    primaryRacks: mergeRackState(staticSnapshot.primaryRacks, dynamicSnapshot.primaryRacks),
    bufferRacks: mergeRackState(staticSnapshot.bufferRacks, dynamicSnapshot.bufferRacks),
  };
}

function createPlaceholderSnapshot() {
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

async function fetchJson(baseUrl, path) {
  const response = await fetch(`${baseUrl}${path}`);
  if (!response.ok) {
    throw new Error(`Python runtime request failed: ${response.status} ${response.statusText}`);
  }
  return response.json();
}

/**
 * Build a robot-id → pixelPos map from a snapshot for interpolation purposes.
 */
function extractPositions(snapshot) {
  const positions = new Map();
  for (const robot of snapshot.robots) {
    positions.set(robot.id, robot.pixelPos);
  }
  return positions;
}

/**
 * Produce an interpolated snapshot between `from` and `to` snapshots.
 *
 * Uses proper delta-time linear interpolation: alpha=0 → `from` positions,
 * alpha=1 → `to` positions. This is correct and lag-free regardless of frame
 * rate, unlike the previous exponential-decay approach which fell 30% behind
 * at 60 fps.
 */
function interpolateSnapshot(fromSnapshot, toSnapshot, alpha) {
  if (!fromSnapshot || fromSnapshot.currentTick === 0 || fromSnapshot.robots.length !== toSnapshot.robots.length) {
    return toSnapshot;
  }

  const clampedAlpha = Math.min(1.0, Math.max(0.0, alpha));
  const fromPositions = extractPositions(fromSnapshot);

  const robots = toSnapshot.robots.map((robot) => {
    const fromPos = fromPositions.get(robot.id);
    if (!fromPos) return robot;
    return {
      ...robot,
      pixelPos: {
        x: Number((fromPos.x + (robot.pixelPos.x - fromPos.x) * clampedAlpha).toFixed(2)),
        y: Number((fromPos.y + (robot.pixelPos.y - fromPos.y) * clampedAlpha).toFixed(2)),
      },
    };
  });

  return { ...toSnapshot, robots };
}

export function createPythonSimulationRuntime() {
  const baseUrl = ((import.meta.env?.VITE_SIM_API_URL) ?? DEFAULT_BASE_URL).replace(/\/$/, '');
  const staticSnapshot = createPlaceholderSnapshot();
  let paused = false;
  let speedMultiplier = 1;
  let lastTimestamp = null;
  let accumulatedTicks = 0;
  let frameInFlight = null;
  let dashboardInFlight = null;
  let lastFrameFetchTimestamp = 0;
  let lastDashboardFetchTimestamp = 0;

  // Current and previous backend snapshots for linear interpolation
  let frameSnapshot = staticSnapshot;
  let prevFrameSnapshot = staticSnapshot;
  let snapshotArrivedAt = 0;        // timestamp when frameSnapshot was received
  let prevSnapshotArrivedAt = 0;    // timestamp when prevFrameSnapshot was received

  let dashboardSnapshot = staticSnapshot;

  function refreshDashboard(timestamp = 0) {
    if (!dashboardInFlight && timestamp - lastDashboardFetchTimestamp >= SIMULATION.DASHBOARD_REFRESH_MS) {
      lastDashboardFetchTimestamp = timestamp;
      dashboardInFlight = fetchJson(baseUrl, '/dashboard')
        .then((snapshot) => {
          dashboardSnapshot = {
            ...snapshot,
            warehouse: snapshot.warehouse ?? staticSnapshot.warehouse,
          };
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
          const merged = mergeFrameSnapshot(staticSnapshot, snapshot);
          // Shift current → previous; record when the new snapshot arrived
          prevFrameSnapshot = frameSnapshot;
          prevSnapshotArrivedAt = snapshotArrivedAt;
          frameSnapshot = merged;
          snapshotArrivedAt = performance.now();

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

      // Compute how far we are through the current poll interval.
      // alpha = 0 at the moment the snapshot arrived, 1 at one full interval later.
      const pollInterval = snapshotArrivedAt > prevSnapshotArrivedAt
        ? snapshotArrivedAt - prevSnapshotArrivedAt
        : SIMULATION.FRAME_REFRESH_MS;
      const elapsed = performance.now() - snapshotArrivedAt;
      const alpha = Math.min(1.0, elapsed / pollInterval);

      return interpolateSnapshot(prevFrameSnapshot, frameSnapshot, alpha);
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
