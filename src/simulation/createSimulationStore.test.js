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

function createRouteFetch({ frameQueue = [], dashboard, healthQueue = [], controls = {} }) {
  const calls = [];
  const fetch = async (url) => {
    const parsed = new URL(String(url));
    const route = `${parsed.pathname}${parsed.search}`;
    calls.push(route);

    if (route === '/frame') {
      return response(frameQueue.length > 0 ? frameQueue.shift() : createFrame(0));
    }
    if (route === '/dashboard') {
      return response(dashboard);
    }
    if (route === '/health') {
      return response(healthQueue.length > 0 ? healthQueue.shift() : createHealth());
    }
    if (controls[route]) {
      return response(controls[route]);
    }

    throw new Error(`Unexpected route ${route}`);
  };

  fetch.calls = calls;
  return fetch;
}

function createDashboard() {
  return {
    currentTick: 0,
    simulationSeconds: 0,
    dockModes: { 'DOCK-1': 'idle' },
    warehouse: {
      width: 44,
      height: 19,
      cellSize: 24,
      canvasWidth: 1056,
      canvasHeight: 456,
      truckDocks: [
        {
          id: 'DOCK-1',
          label: 'D1',
          colStart: 3,
          rowStart: 16,
          width: 4,
          height: 3,
          handoffCells: [{ col: 3, row: 15 }, { col: 4, row: 15 }, { col: 5, row: 15 }, { col: 6, row: 15 }],
          serviceCells: [{ col: 3, row: 14 }, { col: 4, row: 14 }, { col: 5, row: 14 }, { col: 6, row: 14 }],
        },
      ],
      parkingSpots: [],
    },
    primaryRacks: [{ id: 'A1', stockLevel: 1, slots: [{ index: 0, itemType: 'A', packageId: 'A-0' }] }],
    bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [{ index: 0, itemType: '', packageId: null }] }],
    inboundQueue: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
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

function createFrame(snapshotId, currentTick = snapshotId) {
  return {
    snapshotId,
    generatedAtMs: snapshotId * 1000,
    currentTick,
    simulationSeconds: Number((currentTick / 10).toFixed(1)),
    dockModes: { 'DOCK-1': 'delivery' },
    robots: [],
    inboundQueue: [],
    outboundQueue: [],
    primaryRacks: [{ id: 'A1', stockLevel: snapshotId, slots: [{ index: 0, itemType: 'A', packageId: `A-${snapshotId}` }] }],
    bufferRacks: [{ id: 'BUF1', stockLevel: 0, slots: [{ index: 0, itemType: '', packageId: null }] }],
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
    assert.deepEqual(store.getStatus(), {
      paused: true,
      speed: 2,
      connection: 'online',
      started: false,
    });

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
