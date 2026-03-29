import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const rendererModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'renderers', 'createWarehouseRenderer.js')).href;

function createWarehouse() {
  return {
    width: 44,
    height: 19,
    cellSize: 24,
    canvasWidth: 1056,
    canvasHeight: 456,
    truckDocks: [
      { id: 'DOCK-1', label: 'D1', colStart: 3, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 3, row: 15 }, { col: 4, row: 15 }, { col: 5, row: 15 }, { col: 6, row: 15 }], serviceCells: [{ col: 3, row: 14 }, { col: 4, row: 14 }, { col: 5, row: 14 }, { col: 6, row: 14 }] },
      { id: 'DOCK-2', label: 'D2', colStart: 11, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 11, row: 15 }, { col: 12, row: 15 }, { col: 13, row: 15 }, { col: 14, row: 15 }], serviceCells: [{ col: 11, row: 14 }, { col: 12, row: 14 }, { col: 13, row: 14 }, { col: 14, row: 14 }] },
      { id: 'DOCK-3', label: 'D3', colStart: 19, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 19, row: 15 }, { col: 20, row: 15 }, { col: 21, row: 15 }, { col: 22, row: 15 }], serviceCells: [{ col: 19, row: 14 }, { col: 20, row: 14 }, { col: 21, row: 14 }, { col: 22, row: 14 }] },
      { id: 'DOCK-4', label: 'D4', colStart: 27, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 27, row: 15 }, { col: 28, row: 15 }, { col: 29, row: 15 }, { col: 30, row: 15 }], serviceCells: [{ col: 27, row: 14 }, { col: 28, row: 14 }, { col: 29, row: 14 }, { col: 30, row: 14 }] },
      { id: 'DOCK-5', label: 'D5', colStart: 35, rowStart: 16, width: 4, height: 3, handoffCells: [{ col: 35, row: 15 }, { col: 36, row: 15 }, { col: 37, row: 15 }, { col: 38, row: 15 }], serviceCells: [{ col: 35, row: 14 }, { col: 36, row: 14 }, { col: 37, row: 14 }, { col: 38, row: 14 }] },
    ],
    parkingSpots: Array.from({ length: 5 }, (_, row) => [{ col: 42, row }, { col: 43, row }]).flat(),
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
      createRack('A1', 'A-1', 'A', 2, 0),
      createRack('B1', 'B-1', 'B', 6, 0),
      createRack('C1', 'C-1', 'C', 10, 0),
      createRack('D1', 'D-1', 'D', 14, 0),
      createRack('E1', 'E-1', 'E', 18, 0),
      createRack('F1', 'F-1', 'F', 22, 0),
      createRack('G1', 'G-1', 'G', 26, 0),
      createRack('H1', 'H-1', 'H', 30, 0),
      createRack('A2', 'A-2', 'I', 2, 7),
      createRack('B2', 'B-2', 'J', 6, 7),
      createRack('C2', 'C-2', 'A', 10, 7),
      createRack('D2', 'D-2', 'B', 14, 7),
      createRack('E2', 'E-2', 'D', 18, 7),
      createRack('F2', 'F-2', 'E', 22, 7),
      createRack('G2', 'G-2', 'F', 26, 7),
      createRack('H2', 'H-2', 'G', 30, 7),
    ],
    bufferRacks: [
      createRack('BUF1', 'BUF-1', '', 34, 0),
      createRack('BUF2', 'BUF-2', '', 38, 0),
      createRack('BUF3', 'BUF-3', '', 34, 7),
      createRack('BUF4', 'BUF-4', '', 38, 7),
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

  return {
    snapshotId,
    generatedAtMs: snapshotId * 100,
    currentTick: snapshotId * 5,
    simulationSeconds: Number((snapshotId * 0.5).toFixed(1)),
    dockModes: createDockModes(inboundQueue.length, outboundQueue.length),
    robots: Array.from({ length: robotCount }, (_, index) => createRobot(index, phase, robotCount)),
    inboundQueue,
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
