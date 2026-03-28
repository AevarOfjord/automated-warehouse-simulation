import { GRID } from '../constants';
import { manhattanDistance } from '../utils/geometry';

const PRIMARY_RACK_LAYOUT = [
  { positionId: 'P1', colStart: 18, rowStart: 1 },
  { positionId: 'P2', colStart: 13, rowStart: 1 },
  { positionId: 'P3', colStart: 8, rowStart: 1 },
  { positionId: 'P4', colStart: 18, rowStart: 7 },
  { positionId: 'P5', colStart: 13, rowStart: 7 },
  { positionId: 'P6', colStart: 8, rowStart: 7 },
  { positionId: 'P7', colStart: 18, rowStart: 13 },
  { positionId: 'P8', colStart: 13, rowStart: 13 },
  { positionId: 'P9', colStart: 8, rowStart: 13 },
  { positionId: 'P10', colStart: 3, rowStart: 13 },
];

const BUFFER_RACK_LAYOUT = [
  { id: 'BUF1', label: 'BUF-1', colStart: 25, rowStart: 1 },
  { id: 'BUF2', label: 'BUF-2', colStart: 25, rowStart: 7 },
];

function createRackGeometry(definition, dockCell) {
  const width = 3;
  const height = 5;
  const colEnd = definition.colStart + width - 1;
  const rowEnd = definition.rowStart + height - 1;
  const centerCol = definition.colStart + 1;
  const slotCells = Array.from({ length: height }, (_, index) => ({
    col: centerCol,
    row: definition.rowStart + index,
  }));

  return {
    ...definition,
    width,
    height,
    colEnd,
    rowEnd,
    centerCol,
    slotCells,
    distanceToOutbound: manhattanDistance(slotCells[2], dockCell),
  };
}

function createNavigabilityGrid(primaryRackPositions, bufferRackPositions, dockCells) {
  const grid = Array.from({ length: GRID.HEIGHT }, (_, row) =>
    Array.from({ length: GRID.WIDTH }, (_, col) => row > 0 && row < GRID.HEIGHT - 1 && col > 0 && col < GRID.WIDTH - 1),
  );

  const footprints = [...primaryRackPositions, ...bufferRackPositions];
  for (const rack of footprints) {
    for (let row = rack.rowStart; row <= rack.rowEnd; row += 1) {
      for (let col = rack.colStart; col <= rack.colEnd; col += 1) {
        grid[row][col] = false;
      }
    }
    for (const slotCell of rack.slotCells) {
      grid[slotCell.row][slotCell.col] = true;
    }
  }

  for (let row = 1; row <= 3; row += 1) {
    for (let col = 28; col <= 30; col += 1) {
      grid[row][col] = false;
    }
  }
  for (let row = 20; row <= 22; row += 1) {
    for (let col = 28; col <= 30; col += 1) {
      grid[row][col] = false;
    }
  }

  for (const dockCell of Object.values(dockCells)) {
    grid[dockCell.row][dockCell.col] = true;
  }

  return grid;
}

export function createWarehouse() {
  const dockCells = {
    outbound: { col: 29, row: 2 },
    inbound: { col: 29, row: 21 },
  };

  const primaryRackPositions = PRIMARY_RACK_LAYOUT.map((definition) =>
    createRackGeometry(definition, dockCells.outbound),
  ).sort((a, b) => a.distanceToOutbound - b.distanceToOutbound);

  const bufferRackPositions = BUFFER_RACK_LAYOUT.map((definition) =>
    createRackGeometry(definition, dockCells.outbound),
  );

  const navigabilityGrid = createNavigabilityGrid(primaryRackPositions, bufferRackPositions, dockCells);
  const slotLookup = new Set(
    [...primaryRackPositions, ...bufferRackPositions]
      .flatMap((rack) => rack.slotCells)
      .map((cell) => `${cell.col},${cell.row}`),
  );
  const aisleCells = [];

  for (let row = 0; row < GRID.HEIGHT; row += 1) {
    for (let col = 0; col < GRID.WIDTH; col += 1) {
      if (navigabilityGrid[row][col] && !slotLookup.has(`${col},${row}`) && !(col === dockCells.inbound.col && row === dockCells.inbound.row) && !(col === dockCells.outbound.col && row === dockCells.outbound.row)) {
        aisleCells.push({ col, row });
      }
    }
  }

  return {
    width: GRID.WIDTH,
    height: GRID.HEIGHT,
    cellSize: GRID.CELL_SIZE,
    canvasWidth: GRID.CANVAS_WIDTH,
    canvasHeight: GRID.CANVAS_HEIGHT,
    navigabilityGrid,
    primaryRackPositions,
    bufferRackPositions,
    rackFootprints: [...primaryRackPositions, ...bufferRackPositions],
    docks: dockCells,
    aisleCells,
  };
}
