import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const nativeExecutable = path.join(repoRoot, 'native', 'build', 'warehouse_core');
const runtimeModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'adapters', 'cppSimulationRuntime.js')).href;

function flushPromises() {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

function runNativeSnapshotVerification() {
  const output = execFileSync(nativeExecutable, ['--ticks', '40'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });
  const snapshot = JSON.parse(output);

  assert(snapshot.currentTick >= 40, 'native snapshot should advance simulation time');
  assert.equal(snapshot.warehouse.dockZones.inbound.label, 'INBOUND');
  assert.equal(snapshot.robots.length, 5, 'native snapshot should expose 5 robots');
  assert(Array.isArray(snapshot.primaryRacks), 'primary racks should be present');
  assert(Array.isArray(snapshot.bufferRacks), 'buffer racks should be present');
  assert(Array.isArray(snapshot.eventLog), 'event log should be present');
  assert(typeof snapshot.metrics.queueDepth.inbound === 'number', 'queue depth should be numeric');
  assert(snapshot.robots.some((robot) => robot.plannedPath.length > 1), 'at least one robot should have a routed path');
}

async function runRuntimeAdapterVerification() {
  const calls = [];
  const snapshots = [
    {
      currentTick: 0,
      simulationSeconds: 0,
      warehouse: { width: 22, height: 19, cellSize: 24, canvasWidth: 528, canvasHeight: 456, dockZones: { inbound: { label: 'INBOUND' }, outbound: { label: 'OUTBOUND' } }, parkingSpots: [] },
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
        slotting: { weightedAssignedDistance: 0, randomBaselineDistance: 0, gainPercent: 0 },
      },
      eventLog: [],
    },
    {
      currentTick: 10,
      simulationSeconds: 1,
      warehouse: { width: 22, height: 19, cellSize: 24, canvasWidth: 528, canvasHeight: 456, dockZones: { inbound: { label: 'INBOUND' }, outbound: { label: 'OUTBOUND' } }, parkingSpots: [] },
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
        slotting: { weightedAssignedDistance: 0, randomBaselineDistance: 0, gainPercent: 0 },
      },
      eventLog: [],
    },
  ];

  globalThis.fetch = async (url) => {
    calls.push(String(url));
    return {
      ok: true,
      status: 200,
      statusText: 'OK',
      async json() {
        return snapshots.shift() ?? snapshots[0];
      },
    };
  };

  const { createCppSimulationRuntime } = await import(runtimeModuleUrl);
  const runtime = createCppSimulationRuntime();

  runtime.tick(0);
  await flushPromises();
  runtime.tick(1000);
  runtime.pause();
  runtime.resume();
  runtime.setSpeed(4);
  runtime.reset();
  await flushPromises();

  assert(calls.includes('http://127.0.0.1:8080/snapshot'), 'runtime should request an initial snapshot');
  assert(calls.includes('http://127.0.0.1:8080/step?ticks=10'), 'runtime should advance native simulation ticks');
  assert(calls.includes('http://127.0.0.1:8080/pause'), 'runtime should proxy pause');
  assert(calls.includes('http://127.0.0.1:8080/resume'), 'runtime should proxy resume');
  assert(calls.includes('http://127.0.0.1:8080/speed?value=4'), 'runtime should proxy speed changes');
  assert(calls.includes('http://127.0.0.1:8080/reset'), 'runtime should proxy reset');
}

function runImportCleanupVerification() {
  const targets = ['src'];
  if (existsSync(path.join(repoRoot, 'tests'))) {
    targets.push('tests');
  }

  const search = spawnSync('rg', ['-n', 'src/simulation/|\\.\\./simulation/|\\./simulation/', ...targets], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(search.status, 1, `unexpected simulation import references:\n${search.stdout}`);
}

runNativeSnapshotVerification();
await runRuntimeAdapterVerification();
runImportCleanupVerification();

console.log('Native/backend verification passed.');
