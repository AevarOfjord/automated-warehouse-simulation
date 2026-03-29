import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const rendererModuleUrl = pathToFileURL(path.join(repoRoot, 'src', 'renderers', 'createWarehouseRenderer.js')).href;

function createWarehouse() {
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
      createRack('A', 'A', 'A', 2, 0),
      createRack('B', 'B', 'B', 6, 0),
      createRack('C', 'C', 'C', 10, 0),
      createRack('D', 'D', 'D', 14, 0),
      createRack('E', 'E', 'E', 2, 7),
      createRack('F', 'F', 'F', 6, 7),
      createRack('G', 'G', 'G', 10, 7),
      createRack('H', 'H', 'H', 14, 7),
      createRack('I', 'I', 'I', 2, 14),
      createRack('J', 'J', 'J', 6, 14),
    ],
    bufferRacks: [
      createRack('BUF1', 'BUF-1', '', 10, 14),
      createRack('BUF2', 'BUF-2', '', 14, 14),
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
  const colors = ['#d85a30', '#1d9e75', '#4c49c9', '#b5397b', '#0f6f8f'];
  return colors[index % colors.length];
}

function createRobot(robotId, phase, robotCount) {
  const lane = robotId % 10;
  const band = Math.floor(robotId / 10);
  const travelWidth = 18;
  const travelHeight = 16;
  const offset = (phase + robotId * 3) % (travelWidth * 2);
  const col = offset < travelWidth ? offset : travelWidth * 2 - offset;
  const row = (2 + lane + band * 3) % travelHeight;
  const nextCol = Math.min(18, col + 1);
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
      { col: Math.min(18, nextCol + 1), row },
    ],
    pixelPos: { x, y },
    targetPixelPos: { x: nextX, y },
    task: robotId % 7 === 0 ? { type: 'REPLENISH' } : { type: robotCount > 40 ? 'RETRIEVE' : 'STORE' },
    carryingPackage: robotId % 4 === 0 ? { id: `PKG-${robotId}`, itemType: String.fromCharCode(65 + (robotId % 10)) } : null,
  };
}

function createSnapshot(snapshotId, phase, robotCount) {
  return {
    snapshotId,
    generatedAtMs: snapshotId * 100,
    currentTick: snapshotId * 5,
    simulationSeconds: Number((snapshotId * 0.5).toFixed(1)),
    robots: Array.from({ length: robotCount }, (_, index) => createRobot(index, phase, robotCount)),
    inboundQueue: Array.from({ length: Math.min(5, Math.ceil(robotCount / 20)) }, (_, index) => ({
      id: `IN-${snapshotId}-${index}`,
      itemType: String.fromCharCode(65 + ((snapshotId + index) % 10)),
    })),
    outboundQueue: Array.from({ length: Math.min(5, Math.ceil(robotCount / 25)) }, (_, index) => ({
      id: `OUT-${snapshotId}-${index}`,
      itemType: String.fromCharCode(65 + ((snapshotId + index + 3) % 10)),
    })),
  };
}

function runScenario(robotCount, rendererApi) {
  const { createRendererStats, readRendererStats, renderRendererFrame } = rendererApi;
  const stats = createRendererStats();
  const renderStateRef = {
    lastRackSig: '',
    lastWarehouse: null,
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
