import { GRID } from '../constants';
import { manhattanDistance } from '../utils/geometry';

const PRIMARY_RACK_LAYOUT = [
  { itemType: 'A', positionId: 'A', colStart: 3, rowStart: 2 },
  { itemType: 'B', positionId: 'B', colStart: 7, rowStart: 2 },
  { itemType: 'C', positionId: 'C', colStart: 11, rowStart: 2 },
  { itemType: 'D', positionId: 'D', colStart: 15, rowStart: 2 },
  { itemType: 'E', positionId: 'E', colStart: 3, rowStart: 9 },
  { itemType: 'F', positionId: 'F', colStart: 7, rowStart: 9 },
  { itemType: 'G', positionId: 'G', colStart: 11, rowStart: 9 },
  { itemType: 'H', positionId: 'H', colStart: 15, rowStart: 9 },
  { itemType: 'I', positionId: 'I', colStart: 3, rowStart: 16 },
  { itemType: 'J', positionId: 'J', colStart: 7, rowStart: 16 },
];

const BUFFER_RACK_LAYOUT = [
  { id: 'BUF1', label: 'BUF-1', positionId: 'BUF1', colStart: 11, rowStart: 16 },
  { id: 'BUF2', label: 'BUF-2', positionId: 'BUF2', colStart: 15, rowStart: 16 },
];

function createRackGeometry(definition, dockCell) {
  const width = 2;
  const height = 5;
  const colEnd = definition.colStart + width - 1;
  const rowEnd = definition.rowStart + height - 1;
  const centerCol = definition.colStart;
  const slotCells = Array.from({ length: height }, (_, index) => ({
    col: centerCol,
    row: definition.rowStart + index,
  }));
  const slotAccessCells = slotCells.map((slotCell) => [
    { col: definition.colStart - 1, row: slotCell.row },
    { col: colEnd + 1, row: slotCell.row },
  ]);

  return {
    ...definition,
    width,
    height,
    colEnd,
    rowEnd,
    centerCol,
    slotAccessCells,
    slotCells,
    distanceToOutbound: manhattanDistance(slotAccessCells[2][1], dockCell),
  };
}

function createNavigabilityGrid(primaryRackPositions, bufferRackPositions, dockZones) {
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
    for (const accessPair of rack.slotAccessCells) {
      for (const accessCell of accessPair) {
        grid[accessCell.row][accessCell.col] = true;
      }
    }
  }

  for (const zone of Object.values(dockZones)) {
    for (let row = zone.rowStart; row < zone.rowStart + zone.height; row += 1) {
      for (let col = zone.colStart; col < zone.colStart + zone.width; col += 1) {
        grid[row][col] = true;
      }
    }
    grid[zone.accessCell.row][zone.accessCell.col] = true;
  }

  return grid;
}

export function createWarehouse() {
  const dockZones = {
    outbound: {
      label: 'OUTBOUND',
      colStart: 20,
      rowStart: 2,
      width: 3,
      height: 5,
      accessCell: { col: 21, row: 3 },
    },
    inbound: {
      label: 'INBOUND',
      colStart: 20,
      rowStart: 16,
      width: 3,
      height: 5,
      accessCell: { col: 21, row: 18 },
    },
  };
  const dockCells = {
    outbound: dockZones.outbound.accessCell,
    inbound: dockZones.inbound.accessCell,
  };

  const primaryRackPositions = PRIMARY_RACK_LAYOUT.map((definition) =>
    createRackGeometry(definition, dockCells.outbound),
  );

  const bufferRackPositions = BUFFER_RACK_LAYOUT.map((definition) =>
    createRackGeometry(definition, dockCells.outbound),
  );

  const navigabilityGrid = createNavigabilityGrid(primaryRackPositions, bufferRackPositions, dockZones);
  const aisleCells = [];

  for (let row = 0; row < GRID.HEIGHT; row += 1) {
    for (let col = 0; col < GRID.WIDTH; col += 1) {
      if (navigabilityGrid[row][col]) {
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
    dockZones,
    aisleCells,
  };
}
