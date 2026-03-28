import { afterEach, describe, expect, it, vi } from 'vitest';
import { createCppSimulationRuntime } from '../src/adapters/cppSimulationRuntime';

function flushPromises() {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

function makeSnapshot(overrides = {}) {
  return {
    currentTick: 0,
    simulationSeconds: 0,
    warehouse: {
      width: 22,
      height: 19,
      cellSize: 24,
      canvasWidth: 528,
      canvasHeight: 456,
      dockZones: {
        outbound: { label: 'OUTBOUND', colStart: 19, rowStart: 0, width: 3, height: 5, accessCell: { col: 20, row: 1 } },
        inbound: { label: 'INBOUND', colStart: 19, rowStart: 14, width: 3, height: 5, accessCell: { col: 20, row: 16 } },
      },
      parkingSpots: [],
    },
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
    ...overrides,
  };
}

describe('createCppSimulationRuntime', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('steps the native backend and proxies control endpoints', async () => {
    const snapshots = [
      makeSnapshot({ currentTick: 0 }),
      makeSnapshot({ currentTick: 10, simulationSeconds: 1 }),
      makeSnapshot({ currentTick: 10, simulationSeconds: 1 }),
      makeSnapshot({ currentTick: 10, simulationSeconds: 1 }),
      makeSnapshot({ currentTick: 10, simulationSeconds: 1 }),
      makeSnapshot({ currentTick: 0, simulationSeconds: 0 }),
    ];
    const fetchMock = vi.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => snapshots.shift() ?? makeSnapshot(),
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const runtime = createCppSimulationRuntime();

    runtime.tick(0);
    await flushPromises();
    runtime.tick(1000);
    runtime.pause();
    runtime.resume();
    runtime.setSpeed(4);
    runtime.reset();
    await flushPromises();

    const urls = fetchMock.mock.calls.map(([url]) => url);
    expect(urls).toContain('http://127.0.0.1:8080/snapshot');
    expect(urls).toContain('http://127.0.0.1:8080/step?ticks=10');
    expect(urls).toContain('http://127.0.0.1:8080/pause');
    expect(urls).toContain('http://127.0.0.1:8080/resume');
    expect(urls).toContain('http://127.0.0.1:8080/speed?value=4');
    expect(urls).toContain('http://127.0.0.1:8080/reset');
    expect(runtime.getSpeed()).toBe(4);
    expect(runtime.isPaused()).toBe(false);
  });

  it('keeps the last snapshot when the backend request fails', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => makeSnapshot({ currentTick: 2 }),
      })
      .mockRejectedValueOnce(new Error('backend unavailable'));
    vi.stubGlobal('fetch', fetchMock);

    const runtime = createCppSimulationRuntime();

    runtime.tick(0);
    await flushPromises();
    expect(runtime.getFrameState().currentTick).toBe(2);

    runtime.tick(1000);
    await flushPromises();
    expect(runtime.getFrameState().currentTick).toBe(2);
  });
});
