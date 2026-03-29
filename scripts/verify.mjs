import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const runtimeModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'adapters', 'pythonSimulationRuntime.js')).href;

function runPytest() {
  const python = path.join(repoRoot, '.venv', 'bin', 'python');
  const result = spawnSync(python, ['-m', 'pytest', 'backend/tests', '-q'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(result.status, 0, `pytest failed:\n${result.stdout}\n${result.stderr}`);
}

function flushPromises() {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

async function runRuntimeAdapterVerification() {
  const calls = [];
  const responses = {
    '/frame': {
      currentTick: 0,
      simulationSeconds: 0,
      warehouse: { width: 22, height: 19, cellSize: 24, canvasWidth: 528, canvasHeight: 456, dockZones: { inbound: { label: 'INBOUND' }, outbound: { label: 'OUTBOUND' } }, parkingSpots: [] },
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [],
      bufferRacks: [],
    },
    '/frame?step=3': {
      currentTick: 3,
      simulationSeconds: 0.3,
      warehouse: { width: 22, height: 19, cellSize: 24, canvasWidth: 528, canvasHeight: 456, dockZones: { inbound: { label: 'INBOUND' }, outbound: { label: 'OUTBOUND' } }, parkingSpots: [] },
      robots: [],
      inboundQueue: [],
      outboundQueue: [],
      primaryRacks: [],
      bufferRacks: [],
    },
    '/dashboard': {
      currentTick: 3,
      simulationSeconds: 0.3,
      warehouse: { width: 22, height: 19, cellSize: 24, canvasWidth: 528, canvasHeight: 456, dockZones: { inbound: { label: 'INBOUND' }, outbound: { label: 'OUTBOUND' } }, parkingSpots: [] },
      primaryRacks: [],
      bufferRacks: [],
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
    },
  };

  globalThis.fetch = async (url) => {
    const parsed = new URL(String(url));
    const pathWithQuery = `${parsed.pathname}${parsed.search}`;
    calls.push(pathWithQuery);
    return {
      ok: true,
      status: 200,
      statusText: 'OK',
      async json() {
        return responses[pathWithQuery] ?? responses['/dashboard'];
      },
    };
  };

  const { createPythonSimulationRuntime } = await import(runtimeModuleUrl);
  const runtime = createPythonSimulationRuntime();
  runtime.tick(0);
  await flushPromises();
  runtime.tick(1000);
  runtime.tick(2000);
  await flushPromises();
  runtime.pause();
  await flushPromises();
  runtime.resume();
  await flushPromises();
  runtime.setSpeed(4);
  await flushPromises();
  runtime.reset();
  await flushPromises();

  assert(calls.includes('/frame?step=3'), 'runtime should advance the simulation through capped frame steps');
  assert(calls.includes('/dashboard'), 'runtime should fetch dashboard snapshots');
  assert(calls.includes('/pause'), 'runtime should proxy pause');
  assert(calls.includes('/resume'), 'runtime should proxy resume');
  assert(calls.includes('/speed?value=4'), 'runtime should proxy speed changes');
  assert(calls.includes('/reset'), 'runtime should proxy reset');
}

function runImportCleanupVerification() {
  const search = spawnSync('rg', ['-n', 'cppSimulationRuntime|native/src|warehouse_server|warehouse_core', 'src', 'Makefile', 'README.md'], {
    cwd: repoRoot,
    encoding: 'utf8',
  });

  assert.equal(search.status, 1, `unexpected native-runtime references remain:\n${search.stdout}`);
}

runPytest();
await runRuntimeAdapterVerification();
runImportCleanupVerification();

console.log('Python backend verification passed.');
