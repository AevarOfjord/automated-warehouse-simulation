import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const rendererModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'renderers', 'createWarehouseRenderer.js')).href;

function createWarehouse() {
  return {
    width: 46,
    height: 19,
    cellSize: 24,
    canvasWidth: 1104,
    canvasHeight: 456,
    truckDocks: [
      { id: 'DOCK-1', label: 'D1', colStart: 5, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 5, row: 15 }, { col: 6, row: 15 }, { col: 7, row: 15 }, { col: 8, row: 15 }], serviceCells: [{ col: 5, row: 14 }, { col: 6, row: 14 }, { col: 7, row: 14 }, { col: 8, row: 14 }] },
      { id: 'DOCK-2', label: 'D2', colStart: 13, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 13, row: 15 }, { col: 14, row: 15 }, { col: 15, row: 15 }, { col: 16, row: 15 }], serviceCells: [{ col: 13, row: 14 }, { col: 14, row: 14 }, { col: 15, row: 14 }, { col: 16, row: 14 }] },
      { id: 'DOCK-3', label: 'D3', colStart: 21, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 21, row: 15 }, { col: 22, row: 15 }, { col: 23, row: 15 }, { col: 24, row: 15 }], serviceCells: [{ col: 21, row: 14 }, { col: 22, row: 14 }, { col: 23, row: 14 }, { col: 24, row: 14 }] },
      { id: 'DOCK-4', label: 'D4', colStart: 29, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 29, row: 15 }, { col: 30, row: 15 }, { col: 31, row: 15 }, { col: 32, row: 15 }], serviceCells: [{ col: 29, row: 14 }, { col: 30, row: 14 }, { col: 31, row: 14 }, { col: 32, row: 14 }] },
      { id: 'DOCK-5', label: 'D5', colStart: 37, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 37, row: 15 }, { col: 38, row: 15 }, { col: 39, row: 15 }, { col: 40, row: 15 }], serviceCells: [{ col: 37, row: 14 }, { col: 38, row: 14 }, { col: 39, row: 14 }, { col: 40, row: 14 }] },
    ],
    receivingStaging: {
      label: 'Receiving staging',
      cells: [
        { col: 5, row: 13 }, { col: 6, row: 13 }, { col: 7, row: 13 }, { col: 8, row: 13 },
        { col: 13, row: 13 }, { col: 14, row: 13 }, { col: 15, row: 13 }, { col: 16, row: 13 },
        { col: 21, row: 13 }, { col: 22, row: 13 }, { col: 23, row: 13 }, { col: 24, row: 13 },
        { col: 29, row: 13 }, { col: 30, row: 13 }, { col: 31, row: 13 }, { col: 32, row: 13 },
        { col: 37, row: 13 }, { col: 38, row: 13 }, { col: 39, row: 13 }, { col: 40, row: 13 },
      ],
      serviceCells: [
        { col: 5, row: 12 }, { col: 6, row: 12 }, { col: 7, row: 12 }, { col: 8, row: 12 },
        { col: 13, row: 12 }, { col: 14, row: 12 }, { col: 15, row: 12 }, { col: 16, row: 12 },
        { col: 21, row: 12 }, { col: 22, row: 12 }, { col: 23, row: 12 }, { col: 24, row: 12 },
        { col: 29, row: 12 }, { col: 30, row: 12 }, { col: 31, row: 12 }, { col: 32, row: 12 },
        { col: 37, row: 12 }, { col: 38, row: 12 }, { col: 39, row: 12 }, { col: 40, row: 12 },
      ],
    },
    chargingArea: {
      label: 'Charging',
      cells: Array.from({ length: 10 }, (_, index) => ({ col: 45, row: index + 4 })),
      serviceCells: Array.from({ length: 5 }, (_, index) => ({ col: 45, row: index + 4 })),
      queueCells: Array.from({ length: 5 }, (_, index) => ({ col: 45, row: index + 9 })),
    },
    maintenanceArea: {
      label: 'Maintenance',
      cells: Array.from({ length: 5 }, (_, index) => ({ col: 0, row: index + 7 })),
      serviceCells: Array.from({ length: 3 }, (_, index) => ({ col: 0, row: index + 7 })),
      queueCells: Array.from({ length: 2 }, (_, index) => ({ col: 0, row: index + 10 })),
    },
    oneWayAisles: [
      { row: 5, colStart: 4, colEnd: 41, direction: 'east' },
      { row: 6, colStart: 4, colEnd: 41, direction: 'west' },
    ],
    chokePoints: [{ col: 18, row: 5 }, { col: 26, row: 5 }, { col: 34, row: 5 }],
    parkingSpots: [
      ...Array.from({ length: 5 }, (_, index) => ({ col: 1, row: index + 7 })),
      ...Array.from({ length: 5 }, (_, index) => ({ col: 44, row: index + 7 })),
    ],
  };
}

function createRack(id, label, itemType, colStart, rowStart) {
  return {
    id,
    label,
    itemType,
    colStart,
    rowStart,
    colEnd: colStart + 1,
    rowEnd: rowStart + 4,
    stockLevel: 2,
    slots: Array.from({ length: 5 }, (_, index) => ({
      index,
      itemType,
      packageId: index < 2 ? `${id}-${index}` : null,
    })),
  };
}

function createDashboardState() {
  return {
    warehouse: createWarehouse(),
    primaryRacks: [
      createRack('A1', 'A-1', 'A', 4, 0),
      createRack('B1', 'B-1', 'B', 8, 0),
      createRack('C1', 'C-1', 'C', 12, 0),
      createRack('D1', 'D-1', 'D', 16, 0),
      createRack('E1', 'E-1', 'E', 20, 0),
      createRack('F1', 'F-1', 'F', 24, 0),
      createRack('G1', 'G-1', 'G', 28, 0),
      createRack('H1', 'H-1', 'H', 32, 0),
      createRack('A2', 'A-2', 'I', 4, 7),
      createRack('B2', 'B-2', 'J', 8, 7),
      createRack('C2', 'C-2', 'A', 12, 7),
      createRack('D2', 'D-2', 'B', 16, 7),
      createRack('E2', 'E-2', 'D', 20, 7),
      createRack('F2', 'F-2', 'E', 24, 7),
      createRack('G2', 'G-2', 'F', 28, 7),
      createRack('H2', 'H-2', 'G', 32, 7),
    ],
    bufferRacks: [
      createRack('BUF1', 'BUF-1', '', 36, 0),
      createRack('BUF2', 'BUF-2', '', 40, 0),
      createRack('BUF3', 'BUF-3', '', 36, 7),
      createRack('BUF4', 'BUF-4', '', 40, 7),
    ],
  };
}

function createNoopContext() {
  return {
    fillStyle: '#000',
    strokeStyle: '#000',
    lineWidth: 1,
    font: '',
    textAlign: 'left',
    textBaseline: 'alphabetic',
    shadowColor: '#000',
    shadowBlur: 0,
    clearRect() {},
    fillRect() {},
    strokeRect() {},
    beginPath() {},
    moveTo() {},
    lineTo() {},
    stroke() {},
    arc() {},
    fill() {},
    save() {},
    restore() {},
    setLineDash() {},
    fillText() {},
    translate() {},
    rotate() {},
    closePath() {},
    setTransform() {},
  };
}

function createCanvas() {
  const context = createNoopContext();
  return {
    width: 0,
    height: 0,
    style: {},
    getContext() {
      return context;
    },
  };
}

function robotColor(index) {
  const colors = ['#d85a30', '#1d9e75', '#4c49c9', '#b5397b', '#0f6f8f', '#cc7a22', '#2277a3', '#7b4db3', '#2f8c4f', '#a34258'];
  return colors[index % colors.length];
}

function createRobot(robotId, phase, robotCount) {
  const lane = robotId % 10;
  const band = Math.floor(robotId / 10);
  const travelWidth = 40;
  const travelHeight = 16;
  const offset = (phase + robotId * 3) % (travelWidth * 2);
  const col = offset < travelWidth ? offset : travelWidth * 2 - offset;
  const row = (2 + lane + band * 3) % travelHeight;
  const nextCol = Math.min(43, col + 1);
  const x = col * 24 + 12;
  const y = row * 24 + 12;
  const nextX = nextCol * 24 + 12;

  return {
    id: robotId,
    color: robotColor(robotId),
    cell: { col, row },
    plannedPath: [
      { col, row },
      { col: nextCol, row },
      { col: Math.min(43, nextCol + 1), row },
    ],
    pixelPos: { x, y },
    targetPixelPos: { x: nextX, y },
    task: robotId % 7 === 0 ? { type: 'REPLENISH' } : { type: robotCount > 40 ? 'RETRIEVE' : 'STORE' },
    carryingPackage: robotId % 4 === 0 ? { id: `PKG-${robotId}`, itemType: String.fromCharCode(65 + (robotId % 10)) } : null,
    batteryState: {
      levelPercent: Math.max(12, 100 - robotId * 3),
      status: robotId % 11 === 0 ? 'low' : 'working',
      dispatchable: robotId % 13 !== 0,
      charging: robotId % 17 === 0,
    },
    health: {
      status: robotId % 19 === 0 ? 'degraded' : 'ok',
      fault: robotId % 23 === 0 ? 'offline' : '',
      blockedTicks: 0,
      maintenanceRemainingTicks: 0,
      degraded: robotId % 19 === 0,
    },
  };
}

function createDockModes(inboundCount, outboundCount) {
  const docks = ['DOCK-1', 'DOCK-2', 'DOCK-3', 'DOCK-4', 'DOCK-5'];
  const dockModes = Object.fromEntries(docks.map((dockId) => [dockId, 'idle']));
  let cursor = 0;
  let deliveryNeeded = Math.min(docks.length, Math.ceil(inboundCount / 4));
  let pickupNeeded = Math.min(docks.length - deliveryNeeded, Math.ceil(outboundCount / 4));

  while (deliveryNeeded > 0 && cursor < docks.length) {
    dockModes[docks[cursor]] = 'delivery';
    cursor += 1;
    deliveryNeeded -= 1;
  }
  while (pickupNeeded > 0 && cursor < docks.length) {
    dockModes[docks[cursor]] = 'pickup';
    cursor += 1;
    pickupNeeded -= 1;
  }

  return dockModes;
}

function createSnapshot(snapshotId, phase, robotCount) {
  const inboundQueue = Array.from({ length: Math.min(15, Math.ceil(robotCount / 12)) }, (_, index) => ({
    id: `IN-${snapshotId}-${index}`,
    itemType: String.fromCharCode(65 + ((snapshotId + index) % 10)),
  }));
  const outboundQueue = Array.from({ length: Math.min(15, Math.ceil(robotCount / 14)) }, (_, index) => ({
    id: `OUT-${snapshotId}-${index}`,
    itemType: String.fromCharCode(65 + ((snapshotId + index + 3) % 10)),
  }));
  const stagedInbound = Array.from({ length: Math.min(12, Math.ceil(robotCount / 20)) }, (_, index) => ({
    id: `STAGE-${snapshotId}-${index}`,
    itemType: String.fromCharCode(65 + ((snapshotId + index + 6) % 10)),
  }));

  return {
    snapshotId,
    generatedAtMs: snapshotId * 100,
    currentTick: snapshotId * 5,
    simulationSeconds: Number((snapshotId * 0.5).toFixed(1)),
    dockModes: createDockModes(inboundQueue.length, outboundQueue.length),
    robots: Array.from({ length: robotCount }, (_, index) => createRobot(index, phase, robotCount)),
    inboundQueue,
    stagedInbound,
    outboundQueue,
  };
}

function runScenario(robotCount, rendererApi) {
  const { createRendererStats, readRendererStats, renderRendererFrame } = rendererApi;
  const stats = createRendererStats();
  const renderStateRef = {
    lastRackSig: '',
    lastWarehouse: null,
    lastDockModeSig: '',
  };
  const backgroundCanvas = createCanvas();
  const foregroundCanvas = createCanvas();
  const dashboardState = createDashboardState();
  const iterations = 240;
  const scenarioStartedMs = performance.now();

  for (let index = 1; index <= iterations; index += 1) {
    const frameState = {
      previousSnapshot: createSnapshot(index - 1, index - 1, robotCount),
      currentSnapshot: createSnapshot(index, index, robotCount),
      previousReceivedAtMs: (index - 1) * 100,
      currentReceivedAtMs: index * 100,
      lastAppliedSnapshotId: index,
    };

    renderRendererFrame({
      backgroundCanvas,
      foregroundCanvas,
      frameState,
      dashboardState,
      timestamp: index * 100 + 50,
      stats,
      renderStateRef,
      dpr: 1,
    });
  }

  return {
    robotCount,
    iterations,
    scenarioElapsedMs: performance.now() - scenarioStartedMs,
    ...readRendererStats(stats),
  };
}

const previousWindow = globalThis.window;
globalThis.window = {
  devicePixelRatio: 1,
};

const rendererApi = await import(rendererModuleUrl);
const scenarios = [5, 25, 50, 100].map((robotCount) => runScenario(robotCount, rendererApi));

if (previousWindow === undefined) {
  delete globalThis.window;
} else {
  globalThis.window = previousWindow;
}

console.log(JSON.stringify({
  renderer: '2d-canvas-imperative',
  scenarios,
}, null, 2));
