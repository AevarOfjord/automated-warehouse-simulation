import { EVENTS, GRID, ROBOT, SIMULATION } from '../constants.js';
import { COLORS, ITEM_COLORS, darken, withAlpha } from '../utils/colors.js';
import { racksFromOccupancy } from '../simulation/racksFromOccupancy.js';
import { beltRoute } from './beltRoutes.js';

const FRAME_BUDGET_MS = 1000 / 60;
const AXIS_MARGIN = 20;
const PLAYFIELD_WIDTH = GRID.WIDTH * GRID.CELL_SIZE;
const PLAYFIELD_HEIGHT = GRID.HEIGHT * GRID.CELL_SIZE;
const OUTBOUND_PACKAGE_PIXELS_PER_SECOND = (GRID.CELL_SIZE * EVENTS.TICK_RATE * 0.5) / ROBOT.TICKS_PER_CELL;
const INBOUND_PACKAGE_PIXELS_PER_SECOND = OUTBOUND_PACKAGE_PIXELS_PER_SECOND * 2;
// A package this far behind the simulation speeds up. It stays on the belt instead of cutting a corner.
const PACKAGE_CATCH_UP_PIXELS = GRID.CELL_SIZE * 1.5;
// A larger step is a restart or a jump on the replay timeline, not movement.
const MAX_ANIMATED_TICK_STEP = 40;
const MAX_INTERPOLATED_PIXELS = GRID.CELL_SIZE * 2;
// A robot that recovers from a fault is moved to the maintenance bay in one step. It fades in there.
const ROBOT_MOVED_PIXELS = GRID.CELL_SIZE * 4;
const ROBOT_FADE_MS = 700;
const HANDOFF_PIXELS_PER_SECOND = GRID.CELL_SIZE * 6;
const WORKER_CYCLE_MS = 950;
const PACKAGE_TRANSITION_GRACE_MS = 220;
const LOCATION_CLASS_COLORS = {
  fast_pick: '#D8A32C',
  reserve: '#7A7A73',
};

function cellCenter(cell) {
  return {
    x: cell.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2,
    y: cell.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2,
  };
}

function moveToward(source, target, maxDistance) {
  const dx = target.x - source.x;
  const dy = target.y - source.y;
  const distance = Math.hypot(dx, dy);
  if (distance <= maxDistance || distance === 0) {
    return { x: target.x, y: target.y };
  }
  const scale = maxDistance / distance;
  return {
    x: Number((source.x + dx * scale).toFixed(2)),
    y: Number((source.y + dy * scale).toFixed(2)),
  };
}

function interpolatePoint(source, target, alpha) {
  return {
    x: Number((source.x + (target.x - source.x) * alpha).toFixed(2)),
    y: Number((source.y + (target.y - source.y) * alpha).toFixed(2)),
  };
}

function clamp01(value) {
  return Math.max(0, Math.min(1, value));
}

function hashText(value = '') {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return hash;
}

function cellKey(cell) {
  return `${cell.col},${cell.row}`;
}

function columnLabel(index) {
  let value = index + 1;
  let label = '';
  while (value > 0) {
    const remainder = (value - 1) % 26;
    label = String.fromCharCode(65 + remainder) + label;
    value = Math.floor((value - 1) / 26);
  }
  return label;
}

function drawGrid(ctx) {
  ctx.strokeStyle = withAlpha('#000000', 0.05);
  ctx.lineWidth = 1;
  for (let col = 0; col <= GRID.WIDTH; col += 1) {
    const x = col * GRID.CELL_SIZE;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, PLAYFIELD_HEIGHT);
    ctx.stroke();
  }
  for (let row = 0; row <= GRID.HEIGHT; row += 1) {
    const y = row * GRID.CELL_SIZE;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(PLAYFIELD_WIDTH, y);
    ctx.stroke();
  }

  for (let row = 0; row < GRID.HEIGHT; row += 1) {
    for (let col = 0; col < GRID.WIDTH; col += 1) {
      const x = col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
      const y = row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
      ctx.beginPath();
      ctx.arc(x, y, 1.5, 0, Math.PI * 2);
      ctx.fillStyle = withAlpha('#000000', 0.12);
      ctx.fill();
    }
  }
}

function drawAxisLabels(ctx) {
  ctx.save();
  ctx.fillStyle = withAlpha(COLORS.textSecondary, 0.78);
  ctx.font = '700 10px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  for (let col = 0; col < GRID.WIDTH; col += 1) {
    const x = AXIS_MARGIN + col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    ctx.fillText(columnLabel(col), x, AXIS_MARGIN / 2);
    ctx.fillText(columnLabel(col), x, AXIS_MARGIN + PLAYFIELD_HEIGHT + AXIS_MARGIN / 2);
  }

  for (let row = 0; row < GRID.HEIGHT; row += 1) {
    const y = AXIS_MARGIN + row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const label = String(row + 1);
    ctx.fillText(label, AXIS_MARGIN / 2, y);
    ctx.fillText(label, AXIS_MARGIN + PLAYFIELD_WIDTH + AXIS_MARGIN / 2, y);
  }
  ctx.restore();
}

function drawAisleBands(ctx, transferLanes = []) {
  ctx.save();
  ctx.fillStyle = withAlpha(COLORS.transferLane, 0.10);
  for (const lanePair of transferLanes) {
    for (const band of lanePair.lanes ?? []) {
      ctx.fillRect(
        band.colStart * GRID.CELL_SIZE,
        band.row * GRID.CELL_SIZE,
        (band.colEnd - band.colStart + 1) * GRID.CELL_SIZE,
        GRID.CELL_SIZE,
      );
    }
  }
  ctx.restore();
}

function drawConveyors(ctx, conveyors = []) {
  ctx.save();
  for (const conveyor of conveyors) {
    const color = conveyor.type === 'loop'
      ? COLORS.loopConveyor
      : conveyor.type === 'outbound'
        ? COLORS.outbound
        : COLORS.conveyor;
    for (const cell of conveyor.cells ?? []) {
      ctx.fillStyle = withAlpha(color, 0.22);
      ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
      ctx.strokeStyle = withAlpha(color, 0.45);
      ctx.lineWidth = 1;
      ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
    }
    for (const cell of conveyor.placementCells ?? []) {
      ctx.strokeStyle = withAlpha(color, 0.5);
      ctx.lineWidth = 1.5;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(cell.col * GRID.CELL_SIZE + 3, cell.row * GRID.CELL_SIZE + 3, GRID.CELL_SIZE - 6, GRID.CELL_SIZE - 6);
    }
    ctx.setLineDash([]);
    if (conveyor.labelGateCell) {
      const gate = conveyor.labelGateCell;
      ctx.strokeStyle = withAlpha(COLORS.highlight, 0.85);
      ctx.lineWidth = 2;
      ctx.strokeRect(gate.col * GRID.CELL_SIZE + 2, gate.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
    }
    if (conveyor.scanGateCell) {
      const sc = conveyor.scanGateCell;
      ctx.strokeStyle = withAlpha(COLORS.inbound, 0.7);
      ctx.lineWidth = 2;
      ctx.strokeRect(sc.col * GRID.CELL_SIZE + 2, sc.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
    }
    if (conveyor.checkoutGateCell) {
      const gate = conveyor.checkoutGateCell;
      ctx.strokeStyle = withAlpha(COLORS.outbound, 0.85);
      ctx.lineWidth = 2;
      ctx.strokeRect(gate.col * GRID.CELL_SIZE + 2, gate.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
    }

    const labelCell = conveyor.cells?.[0];
    if (labelCell) {
      ctx.fillStyle = withAlpha(COLORS.textPrimary, 0.65);
      ctx.font = '700 9px "Avenir Next", "Trebuchet MS", sans-serif';
      // Near the right edge the label has to run left to stay on the map.
      const alignRight = labelCell.col > GRID.WIDTH - 5;
      ctx.textAlign = alignRight ? 'right' : 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(
        conveyor.label,
        (labelCell.col + (alignRight ? 1 : 0)) * GRID.CELL_SIZE + (alignRight ? -3 : 3),
        labelCell.row * GRID.CELL_SIZE + 3,
      );
    }
  }
  ctx.restore();
}

function drawBins(ctx, bins = []) {
  ctx.save();
  for (const bin of bins) {
    const cells = bin.cells?.length ? bin.cells : [bin.cell];
    for (const cell of cells) {
      ctx.fillStyle = withAlpha(COLORS.bin, 0.28);
      ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
      ctx.strokeStyle = withAlpha(COLORS.bin, 0.6);
      ctx.lineWidth = 1.5;
      ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
    }

    ctx.fillStyle = withAlpha(COLORS.textPrimary, 0.55);
    ctx.font = '600 8px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const labelCell = cells[Math.floor(cells.length / 2)] ?? cells[0];
    ctx.fillText(
      bin.label.replace('Bin ', 'B'),
      labelCell.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2,
      labelCell.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2,
    );

    if (bin.pickupFace) {
      const pickup = bin.pickupFace;
      ctx.strokeStyle = withAlpha(COLORS.loopConveyor, 0.65);
      ctx.lineWidth = 1.5;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(
        pickup.col * GRID.CELL_SIZE + 3,
        pickup.row * GRID.CELL_SIZE + 3,
        GRID.CELL_SIZE - 6,
        GRID.CELL_SIZE - 6,
      );
      ctx.setLineDash([]);
    }
  }
  ctx.restore();
}

function drawTransferLanes(ctx, transferLanes = []) {
  ctx.save();
  for (const pair of transferLanes) {
    for (const lane of pair.lanes ?? []) {
      const y = (lane.row + 0.5) * GRID.CELL_SIZE;
      ctx.strokeStyle = withAlpha(COLORS.transferLane, 0.35);
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo((lane.colStart + 0.5) * GRID.CELL_SIZE, y);
      ctx.lineTo((lane.colEnd + 0.5) * GRID.CELL_SIZE, y);
      ctx.stroke();

      const arrowCol = lane.direction === 'east' ? lane.colEnd : lane.colStart;
      const direction = lane.direction === 'east' ? 1 : -1;
      const ax = (arrowCol + 0.5) * GRID.CELL_SIZE;
      ctx.beginPath();
      ctx.moveTo(ax, y);
      ctx.lineTo(ax - 6 * direction, y - 4);
      ctx.lineTo(ax - 6 * direction, y + 4);
      ctx.closePath();
      ctx.fillStyle = withAlpha(COLORS.transferLane, 0.45);
      ctx.fill();
    }
  }
  ctx.restore();
}

function drawZoneOverlays(ctx, humanZones = [], robotZones = []) {
  ctx.save();
  for (const zone of humanZones) {
    for (const cell of zone.cells ?? []) {
      ctx.fillStyle = withAlpha(COLORS.humanZone, 0.10);
      ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    }
  }
  for (const zone of robotZones) {
    for (const cell of zone.cells ?? []) {
      ctx.fillStyle = withAlpha(COLORS.robotZone, 0.06);
      ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    }
  }
  ctx.restore();
}

function drawStationInterfaces(ctx, interfaces = []) {
  ctx.save();
  for (const iface of interfaces) {
    for (const cell of [...(iface.humanSide ?? []), ...(iface.robotSide ?? [])]) {
      ctx.strokeStyle = withAlpha(COLORS.stationInterface, 0.45);
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(cell.col * GRID.CELL_SIZE + 2, cell.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
    }
    const labelCell = iface.humanSide?.[0] ?? iface.robotSide?.[0];
    if (labelCell) {
      ctx.fillStyle = withAlpha(COLORS.textSecondary, 0.6);
      ctx.font = '600 7px "Avenir Next", "Trebuchet MS", sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'bottom';
      ctx.fillText(iface.label, labelCell.col * GRID.CELL_SIZE + 2, labelCell.row * GRID.CELL_SIZE - 1);
    }
  }
  ctx.setLineDash([]);
  ctx.restore();
}

function drawExceptionArea(ctx, area) {
  if (!area) {
    return;
  }
  ctx.save();
  for (const cell of area.cells ?? []) {
    ctx.fillStyle = withAlpha(COLORS.exceptionArea, 0.14);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha(COLORS.exceptionArea, 0.35);
    ctx.lineWidth = 1;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
  }
  const labelCell = area.cells?.[0];
  if (labelCell) {
    ctx.fillStyle = withAlpha(COLORS.textPrimary, 0.65);
    ctx.font = '700 9px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(area.label, labelCell.col * GRID.CELL_SIZE + 3, labelCell.row * GRID.CELL_SIZE + 3);
  }
  ctx.restore();
}

function drawReceivingStaging(ctx, receivingStaging) {
  if (!receivingStaging) {
    return;
  }

  receivingStaging.cells.forEach((cell) => {
    ctx.fillStyle = withAlpha(COLORS.inbound, 0.16);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha('#ffffff', 0.28);
    ctx.lineWidth = 1.2;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
  });

  receivingStaging.serviceCells.forEach((cell) => {
    ctx.fillStyle = withAlpha(COLORS.truckLaneDelivery, 0.12);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha(COLORS.textSecondary, 0.3);
    ctx.lineWidth = 1.2;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 2, cell.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
  });
}

function drawSupportZone(ctx, zone, fillColor, accentColor) {
  if (!zone) {
    return;
  }

  zone.cells.forEach((cell) => {
    ctx.fillStyle = withAlpha(fillColor, 0.12);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
  });

  zone.serviceCells.forEach((cell) => {
    ctx.fillStyle = withAlpha(accentColor, 0.2);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha('#ffffff', 0.32);
    ctx.lineWidth = 1.2;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
  });

  (zone.queueCells ?? []).forEach((cell) => {
    ctx.strokeStyle = withAlpha(accentColor, 0.5);
    ctx.lineWidth = 1.2;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 3, cell.row * GRID.CELL_SIZE + 3, GRID.CELL_SIZE - 6, GRID.CELL_SIZE - 6);
  });

  const labelAnchor = zone.cells[0] ?? zone.serviceCells?.[0];
  if (!labelAnchor) {
    return;
  }
  ctx.fillStyle = withAlpha(COLORS.textPrimary, 0.7);
  ctx.font = '700 10px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillText(zone.label, labelAnchor.col * GRID.CELL_SIZE + 4, labelAnchor.row * GRID.CELL_SIZE + 4);
}

function drawOneWayAisles(ctx, aisles = []) {
  ctx.save();
  aisles.forEach((aisle) => {
    ctx.strokeStyle = withAlpha(COLORS.textSecondary, 0.24);
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo((aisle.colStart + 0.5) * GRID.CELL_SIZE, (aisle.row + 0.5) * GRID.CELL_SIZE);
    ctx.lineTo((aisle.colEnd + 0.5) * GRID.CELL_SIZE, (aisle.row + 0.5) * GRID.CELL_SIZE);
    ctx.stroke();

    const arrowCol = aisle.direction === 'east' ? aisle.colEnd : aisle.colStart;
    const direction = aisle.direction === 'east' ? 1 : -1;
    const x = (arrowCol + 0.5) * GRID.CELL_SIZE;
    const y = (aisle.row + 0.5) * GRID.CELL_SIZE;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x - 6 * direction, y - 4);
    ctx.lineTo(x - 6 * direction, y + 4);
    ctx.closePath();
    ctx.fillStyle = withAlpha(COLORS.textSecondary, 0.32);
    ctx.fill();
  });
  ctx.restore();
}

function drawTruckDock(ctx, dock, mode = 'idle') {
  const handoffColor = mode === 'delivery'
    ? COLORS.inbound
    : mode === 'pickup'
      ? COLORS.outbound
      : COLORS.truckLanePickup;
  const serviceColor = mode === 'delivery'
    ? COLORS.truckLaneDelivery
    : mode === 'pickup'
      ? COLORS.truckLanePickup
      : COLORS.truckLaneDelivery;
  const modeLabel = mode === 'delivery' ? 'Delivery' : mode === 'pickup' ? 'Pickup' : 'Idle';

  ctx.fillStyle = COLORS.truckDock;
  ctx.fillRect(dock.colStart * GRID.CELL_SIZE, dock.rowStart * GRID.CELL_SIZE, GRID.CELL_SIZE * dock.width, GRID.CELL_SIZE * dock.height);

  dock.handoffCells.forEach((cell) => {
    ctx.fillStyle = withAlpha(handoffColor, mode === 'idle' ? 0.16 : 0.22);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha('#ffffff', 0.35);
    ctx.lineWidth = 1.5;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 1, cell.row * GRID.CELL_SIZE + 1, GRID.CELL_SIZE - 2, GRID.CELL_SIZE - 2);
  });

  dock.serviceCells.forEach((cell) => {
    ctx.fillStyle = withAlpha(serviceColor, mode === 'idle' ? 0.14 : 0.18);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    ctx.strokeStyle = withAlpha(COLORS.textSecondary, 0.42);
    ctx.lineWidth = 1.5;
    ctx.strokeRect(cell.col * GRID.CELL_SIZE + 2, cell.row * GRID.CELL_SIZE + 2, GRID.CELL_SIZE - 4, GRID.CELL_SIZE - 4);
  });

  ctx.fillStyle = withAlpha('#ffffff', 0.88);
  ctx.font = '700 12px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(
    dock.id,
    (dock.colStart + dock.width / 2) * GRID.CELL_SIZE,
    (dock.rowStart + dock.height / 2) * GRID.CELL_SIZE - 9,
  );
  ctx.font = '600 9px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.fillText(
    modeLabel,
    (dock.colStart + dock.width / 2) * GRID.CELL_SIZE,
    (dock.rowStart + dock.height / 2) * GRID.CELL_SIZE + 8,
  );
}

function drawRack(ctx, rack) {
  const x = rack.colStart * GRID.CELL_SIZE;
  const y = rack.rowStart * GRID.CELL_SIZE;
  const width = (rack.colEnd - rack.colStart + 1) * GRID.CELL_SIZE;
  const height = (rack.rowEnd - rack.rowStart + 1) * GRID.CELL_SIZE;
  const slotFill = rack.itemType ? withAlpha(ITEM_COLORS[rack.itemType], 0.14) : withAlpha(COLORS.bufferRack, 0.25);
  const classColor = LOCATION_CLASS_COLORS[rack.locationClass] ?? COLORS.highlight;

  ctx.fillStyle = rack.itemType ? slotFill : withAlpha(COLORS.bufferRack, 0.55);
  ctx.fillRect(x, y, width, height);
  ctx.strokeStyle = rack.stockLevel <= 2 && rack.itemType ? COLORS.highlight : classColor;
  ctx.lineWidth = rack.stockLevel <= 2 && rack.itemType ? 3 : 2;
  ctx.strokeRect(x + 1, y + 1, width - 2, height - 2);

  ctx.fillStyle = withAlpha(classColor, 0.12);
  ctx.fillRect(x + 2, y + 2, width - 4, 10);

  for (const slot of rack.slots) {
    const slotSize = Math.min(GRID.CELL_SIZE - 8, width - 14);
    const slotX = x + width / 2 - slotSize / 2;
    const slotY = y + slot.index * GRID.CELL_SIZE + (GRID.CELL_SIZE - slotSize) / 2;
    ctx.fillStyle = slot.packageId ? ITEM_COLORS[slot.itemType] : COLORS.rackSlotEmpty;
    ctx.fillRect(slotX, slotY, slotSize, slotSize);
    ctx.strokeStyle = withAlpha('#000000', 0.2);
    ctx.strokeRect(slotX, slotY, slotSize, slotSize);
  }

  const labelX = x + width / 2;
  // Racks on the top row have no free cell above them, so their label goes below.
  const labelY = y < GRID.CELL_SIZE ? y + height + 9 : y - 8;
  ctx.fillStyle = COLORS.textPrimary;
  ctx.font = '700 11px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(rack.label ?? rack.id, labelX, labelY);
}

function drawParkingSpots(ctx, parkingSpots) {
  ctx.save();
  ctx.strokeStyle = withAlpha(COLORS.textSecondary, 0.45);
  ctx.fillStyle = withAlpha('#ffffff', 0.65);
  ctx.lineWidth = 1.5;

  parkingSpots.forEach((spot) => {
    const x = spot.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const y = spot.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  });

  ctx.restore();
}

function orderedDockCells(truckDocks, dockModes, key, mode) {
  const queueCells = [];
  for (const dock of truckDocks) {
    if ((dockModes?.[dock.id] ?? 'idle') !== mode) {
      continue;
    }
    queueCells.push(...dock[key]);
  }
  return queueCells;
}

// Packages without a cell are still in the truck.
function drawDockQueue(ctx, items) {
  for (const item of items) {
    if (item.cell) {
      drawPackageMarker(ctx, item, item.itemType, { inset: 6 });
    }
  }
}

function drawOutboundOrders(ctx, orders, truckDocks, dockModes) {
  const openCells = new Map(truckDocks
    .filter((dock) => dockModes[dock.id] === 'pickup')
    .map((dock) => [dock.id, [...dock.handoffCells]]));
  orders.forEach((order) => {
    const queueCell = openCells.get(order.targetDockId)?.shift();
    if (!queueCell) {
      return;
    }
    const centerX = queueCell.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const centerY = queueCell.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;

    ctx.beginPath();
    ctx.arc(centerX, centerY, 7, 0, Math.PI * 2);
    ctx.fillStyle = withAlpha('#ffffff', 0.92);
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = ITEM_COLORS[order.itemType];
    ctx.stroke();

    ctx.fillStyle = COLORS.outbound;
    ctx.font = '700 10px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(order.itemType, centerX, centerY + 0.5);
  });
}

function drawStagedInbound(ctx, items, receivingStaging) {
  const queueCells = receivingStaging?.cells ?? [];
  items.slice(0, queueCells.length).forEach((item, index) => {
    const queueCell = queueCells[index];
    const cellX = queueCell.col * GRID.CELL_SIZE;
    const cellY = queueCell.row * GRID.CELL_SIZE;
    const boxSize = 12;
    const x = cellX + (GRID.CELL_SIZE - boxSize) / 2;
    const y = cellY + (GRID.CELL_SIZE - boxSize) / 2;

    ctx.fillStyle = ITEM_COLORS[item.itemType];
    ctx.fillRect(x, y, boxSize, boxSize);
    ctx.strokeStyle = withAlpha('#000000', 0.25);
    ctx.strokeRect(x, y, boxSize, boxSize);
  });
}

function drawPackageMarker(ctx, marker, itemType, { inset = 6, rounded = false } = {}) {
  if (!marker || !itemType) {
    return;
  }

  const size = GRID.CELL_SIZE - inset * 2;
  const center = marker.pixelPos ?? cellCenter(marker.cell ?? marker);
  const x = center.x - size / 2;
  const y = center.y - size / 2;

  ctx.fillStyle = ITEM_COLORS[itemType] ?? COLORS.textSecondary;
  if (rounded) {
    ctx.beginPath();
    ctx.arc(center.x, center.y, size / 2, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.fillRect(x, y, size, size);
  }
  ctx.strokeStyle = withAlpha('#000000', 0.25);
  ctx.lineWidth = 1;
  if (rounded) {
    ctx.beginPath();
    ctx.arc(center.x, center.y, size / 2, 0, Math.PI * 2);
    ctx.stroke();
  } else {
    ctx.strokeRect(x, y, size, size);
  }
}

function drawInboundFlow(ctx, inboundFlow, warehouse) {
  if (!inboundFlow || !warehouse) {
    return;
  }

  ctx.save();

  for (const pkg of inboundFlow.straightConveyor ?? []) {
    drawPackageMarker(ctx, pkg, pkg.itemType, { inset: 6 });
  }

  for (const pkg of inboundFlow.loopConveyor ?? []) {
    drawPackageMarker(ctx, pkg, pkg.itemType, { inset: 7 });
  }

  const runtimeBinsById = new Map((inboundFlow.bins ?? []).map((bin) => [bin.id, bin]));
  for (const binDef of warehouse.bins ?? []) {
    const runtime = runtimeBinsById.get(binDef.id);
    if (!runtime) {
      continue;
    }
    const occupiedSlots = runtime.occupiedSlots?.length
      ? runtime.occupiedSlots
      : (runtime.queuePreview ?? []).map((item, index) => ({
          ...item,
          cell: (binDef.cells ?? [])[Math.max(0, (binDef.cells ?? []).length - 1 - index)],
        }));
    for (const item of occupiedSlots) {
      const cell = item.cell;
      if (!cell || !item) {
        continue;
      }
      drawPackageMarker(ctx, item, item.itemType, { inset: 7 });
    }
  }

  ctx.restore();
}

function drawOutboundFlow(ctx, outboundFlow) {
  if (!outboundFlow) {
    return;
  }

  ctx.save();
  for (const pkg of outboundFlow.placementBand ?? []) {
    drawPackageMarker(ctx, pkg, pkg.itemType, { inset: 7 });
  }
  for (const pkg of outboundFlow.conveyor ?? []) {
    drawPackageMarker(ctx, pkg, pkg.itemType, { inset: 7, rounded: true });
  }
  ctx.restore();
}

function drawTransientPackages(ctx, packages = []) {
  if (!packages.length) {
    return;
  }
  ctx.save();
  for (const pkg of packages) {
    drawPackageMarker(ctx, pkg, pkg.itemType, { inset: 7 });
  }
  ctx.restore();
}

function drawPaths(ctx, robots) {
  for (const robot of robots) {
    const path = robot.plannedPath;
    if (!path || path.length < 2) {
      continue;
    }

    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.lineWidth = robot.task?.type === 'REPLENISH' ? 2 : 3;
    if (robot.task?.type === 'REPLENISH') {
      ctx.setLineDash([6, 6]);
    }

    for (let index = 1; index < path.length; index += 1) {
      const previous = path[index - 1];
      const current = path[index];
      const alpha = 0.42 - (index - 1) * 0.03;
      ctx.beginPath();
      ctx.strokeStyle = withAlpha(robot.color, Math.max(0.14, alpha));
      ctx.moveTo(previous.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2, previous.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2);
      ctx.lineTo(current.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2, current.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2);
      ctx.stroke();
    }
    ctx.restore();
  }
}

function drawWorkers(ctx, workers = []) {
  ctx.save();
  for (const worker of workers) {
    const center = worker.pixelPos ?? cellCenter(worker.cell);
    const x = center.x;
    const y = center.y;
    const facingAngle = worker.facingAngle ?? -Math.PI / 2;
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fillStyle = worker.state === 'on_break' ? COLORS.warning : worker.state === 'working' ? COLORS.outbound : COLORS.textSecondary;
    ctx.fill();
    ctx.strokeStyle = withAlpha('#ffffff', 0.8);
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.font = '700 8px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(worker.name.slice(0, 1), x, y + 0.5);

    ctx.beginPath();
    ctx.arc(x + Math.cos(facingAngle) * 4.5, y + Math.sin(facingAngle) * 4.5, 1.8, 0, Math.PI * 2);
    ctx.fill();

    if (worker.carryingPackage?.itemType) {
      drawPackageMarker(
        ctx,
        {
          pixelPos: worker.packagePixelPos ?? carriedPackagePixelPos(worker),
        },
        worker.carryingPackage.itemType,
        { inset: 7 },
      );
    }
  }
  ctx.restore();
}

function drawCorridors(ctx, corridors = []) {
  ctx.save();
  for (const corridor of corridors) {
    const owned = corridor.ownerRobotId != null;
    const fill = corridor.kind === 'one_way' ? '#6A7F9A' : '#0C447C';
    ctx.fillStyle = withAlpha(fill, owned ? 0.16 : 0.07);
    for (const cell of corridor.cells ?? []) {
      ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
    }
    if (owned && (corridor.cells ?? []).length) {
      const first = corridor.cells[0];
      ctx.fillStyle = withAlpha('#0C447C', 0.9);
      ctx.font = '700 9px "Avenir Next", "Trebuchet MS", sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(`R${corridor.ownerRobotId}`, first.col * GRID.CELL_SIZE + 2, first.row * GRID.CELL_SIZE + 2);
    }
  }
  ctx.restore();
}

export function shouldDrawWhyStoppedBadges({ paused = false, reducedQuality = false } = {}) {
  return Boolean(paused) || !reducedQuality;
}

export function robotNeedsWhyStoppedBadge(robot) {
  return Boolean(robot?.blockageReason) || (robot?.health?.blockedTicks ?? 0) > 0;
}

function shortStopReason(robot, paused) {
  const reason = robot.blockageReason || '';
  if (reason) {
    if (reason.includes('corridor')) {
      return 'waiting corridor';
    }
    if (reason.includes('yielding')) {
      return 'yielding';
    }
    return reason.length > 22 ? `${reason.slice(0, 20)}…` : reason;
  }
  if ((robot.health?.blockedTicks ?? 0) > 0) {
    return 'blocked';
  }
  return paused ? 'paused' : 'waiting';
}

function drawWhyStoppedBadges(ctx, robots, { paused = false, reducedQuality = false } = {}) {
  if (!shouldDrawWhyStoppedBadges({ paused, reducedQuality })) {
    return;
  }
  ctx.save();
  ctx.font = '700 9px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'bottom';
  for (const robot of robots) {
    if (!robotNeedsWhyStoppedBadge(robot) && !paused) {
      continue;
    }
    if (!robotNeedsWhyStoppedBadge(robot)) {
      continue;
    }
    const { x, y } = robot.pixelPos ?? { x: 0, y: 0 };
    const label = shortStopReason(robot, paused);
    ctx.fillStyle = withAlpha('#1a1a1a', 0.78);
    ctx.fillRect(x - 34, y - 28, 68, 12);
    ctx.fillStyle = '#fff8e8';
    ctx.fillText(label, x, y - 18);
  }
  ctx.restore();
}

function drawRobotHighlights(ctx, robots, { selectedRobotId = null, hoverRobotIds = [] } = {}) {
  const highlighted = new Set(
    [selectedRobotId, ...(hoverRobotIds ?? [])].filter((id) => id != null),
  );
  if (highlighted.size === 0) {
    return;
  }
  ctx.save();
  for (const robot of robots) {
    if (!highlighted.has(robot.id) || !robot.pixelPos) {
      continue;
    }
    const hover = (hoverRobotIds ?? []).includes(robot.id);
    const { x, y } = robot.pixelPos;
    ctx.beginPath();
    ctx.arc(x, y, GRID.CELL_SIZE * 0.58, 0, Math.PI * 2);
    ctx.strokeStyle = hover ? withAlpha('#d85a30', 0.95) : withAlpha('#0c447c', 0.85);
    ctx.lineWidth = hover ? 4 : 2.5;
    ctx.setLineDash(hover ? [] : [4, 3]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = withAlpha(hover ? '#d85a30' : '#0c447c', hover ? 0.16 : 0.08);
    ctx.fill();
  }
  ctx.restore();
}

function drawCongestionHeatmap(ctx, heatmap = []) {
  ctx.save();
  heatmap.forEach((cell) => {
    const alpha = Math.max(0.08, Math.min(0.35, (cell.intensity ?? 0) * 0.35));
    ctx.fillStyle = withAlpha(COLORS.outbound, alpha);
    ctx.fillRect(cell.col * GRID.CELL_SIZE, cell.row * GRID.CELL_SIZE, GRID.CELL_SIZE, GRID.CELL_SIZE);
  });
  ctx.restore();
}

function drawGoalMarkers(ctx, robots) {
  ctx.save();
  for (const robot of robots) {
    const goal = robot.goalCell ?? robot.plannedPath?.[robot.plannedPath.length - 1];
    if (!goal) {
      continue;
    }
    const x = goal.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const y = goal.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;

    ctx.beginPath();
    ctx.arc(x, y, 6.5, 0, Math.PI * 2);
    ctx.fillStyle = withAlpha('#ffffff', 0.88);
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = withAlpha(robot.color, 0.95);
    ctx.stroke();
  }
  ctx.restore();
}

function drawRobots(ctx, robots) {
  for (const robot of robots) {
    const { x, y } = robot.pixelPos;
    const batteryLevel = robot.batteryState?.levelPercent ?? 100;
    const healthStatus = robot.health?.status ?? 'ok';
    const healthStroke = healthStatus === 'ok'
      ? darken(robot.color, 0.25)
      : healthStatus === 'charging'
        ? COLORS.inbound
        : healthStatus === 'low_battery'
          ? COLORS.highlight
          : COLORS.outbound;

    ctx.save();
    ctx.globalAlpha = robot.opacity ?? 1;
    ctx.save();
    ctx.shadowColor = withAlpha(robot.color, 0.35);
    ctx.shadowBlur = 14;
    ctx.beginPath();
    ctx.arc(x, y, GRID.CELL_SIZE * 0.38, 0, Math.PI * 2);
    ctx.fillStyle = robot.color;
    ctx.fill();
    ctx.lineWidth = robot.arcadeHeld ? 3.5 : 2;
    ctx.strokeStyle = robot.arcadeHeld ? '#ffffff' : healthStroke;
    ctx.stroke();
    ctx.restore();

    ctx.fillStyle = '#fff';
    ctx.font = '700 12px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(`R${robot.id}`, x, y + 1);

    if (robot.carryingPackage) {
      const box = robot.packagePixelPos ?? { x, y: y - 14 };
      ctx.fillStyle = ITEM_COLORS[robot.carryingPackage.itemType];
      ctx.fillRect(box.x - 6, box.y - 6, 12, 12);
      ctx.strokeStyle = withAlpha('#000000', 0.25);
      ctx.strokeRect(box.x - 6, box.y - 6, 12, 12);
    }

    if (robot.task?.type === 'REPLENISH') {
      ctx.fillStyle = COLORS.highlight;
      ctx.beginPath();
      ctx.arc(x + 14, y - 14, 8, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = COLORS.textPrimary;
      ctx.font = '700 10px "Avenir Next", "Trebuchet MS", sans-serif';
      ctx.fillText('R', x + 14, y - 13);
    }

    ctx.fillStyle = withAlpha('#0b1620', 0.48);
    ctx.fillRect(x - 10, y + 13, 20, 4);
    ctx.fillStyle = batteryLevel <= 20 ? COLORS.outbound : batteryLevel <= 35 ? COLORS.highlight : COLORS.inbound;
    ctx.fillRect(x - 10, y + 13, Math.max(2, (20 * batteryLevel) / 100), 4);
    ctx.restore();
  }
}

function rackSignature(primaryRacks, bufferRacks) {
  return [...primaryRacks, ...bufferRacks]
    .map((rack) => `${rack.locationClass}:${rack.stockLevel}:${rack.itemType}:${rack.slots.map((slot) => (slot.packageId ? slot.itemType : '_')).join('')}`)
    .join('|');
}

function extractPositions(snapshot) {
  const positions = new Map();
  for (const robot of snapshot.robots) {
    positions.set(robot.id, robot.pixelPos);
  }
  return positions;
}

function moveAlongRoute(position, route, pixels) {
  let current = position;
  let left = pixels;
  while (route.length && left > 0) {
    const next = cellCenter(route[0]);
    const distance = Math.hypot(next.x - current.x, next.y - current.y);
    current = moveToward(current, next, left);
    if (distance > left) {
      break;
    }
    left -= distance;
    route.shift();
  }
  return current;
}

function routeLength(position, route) {
  let length = 0;
  let from = position;
  for (const cell of route) {
    const to = cellCenter(cell);
    length += Math.hypot(to.x - from.x, to.y - from.y);
    from = to;
  }
  return length;
}

// motionMap holds, per package, the drawn position, the last cell the simulation reported
// and the cells still to pass on the way there.
function animatePackages(entries, warehouse, motionMap, deltaSeconds, pixelsPerSecond) {
  return entries.map((entry) => {
    const known = motionMap.get(entry.id);
    let pixelPos = known ? { x: known.x, y: known.y } : cellCenter(entry.cell);
    const route = known?.route ?? [];
    if (known && (!known.cell || cellKey(known.cell) !== cellKey(entry.cell))) {
      route.push(...beltRoute(warehouse, known.cell, entry.cell));
    }
    const catchUp = Math.max(1, routeLength(pixelPos, route) / PACKAGE_CATCH_UP_PIXELS);
    pixelPos = moveAlongRoute(pixelPos, route, pixelsPerSecond * catchUp * deltaSeconds);
    motionMap.set(entry.id, { ...pixelPos, cell: entry.cell, route });
    return {
      ...entry,
      pixelPos,
    };
  });
}

// Packages move at the pace of the simulation, whatever speed or replay step is chosen.
function trackPace(renderStateRef, tick, timestamp) {
  const last = renderStateRef.pace;
  if (!last) {
    renderStateRef.pace = { tick, timestamp, factor: 1 };
    return { factor: 1, jumped: false };
  }
  const ticks = tick - last.tick;
  if (!ticks) {
    return { factor: last.factor, jumped: false };
  }
  const jumped = ticks < 0 || ticks > MAX_ANIMATED_TICK_STEP;
  const seconds = (timestamp - last.timestamp) / 1000;
  // After a pause the elapsed time says nothing about the speed.
  const measured = !jumped && seconds > 0 && seconds < 1 ? ticks / seconds / EVENTS.TICK_RATE : last.factor;
  const factor = last.factor + (measured - last.factor) * 0.3;
  renderStateRef.pace = { tick, timestamp, factor };
  return { factor, jumped };
}

function carriedPackagePixelPos(worker) {
  const center = worker.pixelPos ?? cellCenter(worker.cell);
  const facingAngle = worker.facingAngle ?? -Math.PI / 2;
  return {
    x: center.x + Math.cos(facingAngle) * 12,
    y: center.y + Math.sin(facingAngle) * 12,
  };
}

// Snapshots arrive unevenly. When one comes early, drive on from the drawn position instead of skipping ahead.
function glideRobots(renderState, renderStateRef, deltaSeconds) {
  const motion = renderStateRef.robotMotion ?? new Map();
  renderStateRef.robotMotion = motion;
  return renderState.robots.map((robot) => {
    const goal = renderState.snapshotPositions?.get(robot.id);
    const known = motion.get(robot.id);
    if (!goal) {
      return robot;
    }
    const jumped = known && Math.abs(goal.x - known.goal.x) + Math.abs(goal.y - known.goal.y) > MAX_INTERPOLATED_PIXELS;
    if (!known || jumped) {
      const { x, y } = robot.pixelPos;
      // First sight is already part of the way to its goal.
      const route = [cornerBetween({ x, y }, goal), goal].filter(Boolean);
      motion.set(robot.id, { x, y, goal, route, snapshotId: renderState.snapshotId });
      return robot;
    }
    if (known.snapshotId !== renderState.snapshotId) {
      known.route.push(...[cornerBetween(known.goal, goal), goal].filter(Boolean));
      known.goal = goal;
      known.snapshotId = renderState.snapshotId;
    }
    let left = 0;
    let from = known;
    for (const point of known.route) {
      left += Math.hypot(point.x - from.x, point.y - from.y);
      from = point;
    }
    const deltaMs = deltaSeconds * 1000;
    let budget = left * Math.min(1, deltaMs / Math.max(1, renderState.msToNextSnapshot + deltaMs));
    let position = { x: known.x, y: known.y };
    while (known.route.length) {
      const [next] = known.route;
      const distance = Math.hypot(next.x - position.x, next.y - position.y);
      if (distance > budget + 0.01) {
        position = moveToward(position, next, budget);
        break;
      }
      position = { x: next.x, y: next.y };
      budget -= distance;
      known.route.shift();
    }
    known.x = position.x;
    known.y = position.y;
    return { ...robot, pixelPos: position };
  });
}

function fadeInMovedRobots(robots, renderStateRef, timestamp) {
  const seen = renderStateRef.robotSightings ?? new Map();
  renderStateRef.robotSightings = seen;
  return robots.map((robot) => {
    const last = seen.get(robot.id);
    const { x, y } = robot.pixelPos;
    const moved = last && Math.hypot(x - last.x, y - last.y) > ROBOT_MOVED_PIXELS;
    const movedAt = moved ? timestamp : last?.movedAt;
    seen.set(robot.id, { x, y, movedAt });
    return movedAt === undefined || timestamp - movedAt >= ROBOT_FADE_MS
      ? robot
      : { ...robot, opacity: (timestamp - movedAt) / ROBOT_FADE_MS };
  });
}

function animateInboundFlow(inboundFlow, warehouse, motionMap, visiblePackageIds, deltaSeconds, pace) {
  if (!inboundFlow || !warehouse) {
    return inboundFlow;
  }

  const straightConveyor = animatePackages(
    inboundFlow.straightConveyor ?? [],
    warehouse,
    motionMap,
    deltaSeconds,
    INBOUND_PACKAGE_PIXELS_PER_SECOND * pace,
  );
  straightConveyor.forEach((pkg) => visiblePackageIds.add(pkg.id));

  const loopConveyor = animatePackages(
    inboundFlow.loopConveyor ?? [],
    warehouse,
    motionMap,
    deltaSeconds,
    INBOUND_PACKAGE_PIXELS_PER_SECOND * pace,
  );
  loopConveyor.forEach((pkg) => visiblePackageIds.add(pkg.id));

  const runtimeBinsById = new Map((inboundFlow.bins ?? []).map((bin) => [bin.id, bin]));
  const bins = (inboundFlow.bins ?? []).map((runtimeBin) => {
    const binDef = (warehouse.bins ?? []).find((entry) => entry.id === runtimeBin.id);
    const occupiedSlots = runtimeBin.occupiedSlots?.length
      ? runtimeBin.occupiedSlots
      : (runtimeBin.queuePreview ?? []).map((item, index) => ({
          ...item,
          cell: (binDef?.cells ?? [])[Math.max(0, (binDef?.cells ?? []).length - 1 - index)],
        }));
    const animatedSlots = animatePackages(
      occupiedSlots,
      warehouse,
      motionMap,
      deltaSeconds,
      INBOUND_PACKAGE_PIXELS_PER_SECOND * pace,
    );
    animatedSlots.forEach((pkg) => visiblePackageIds.add(pkg.id));
    return {
      ...runtimeBin,
      occupiedSlots: animatedSlots,
    };
  });

  return {
    ...inboundFlow,
    straightConveyor,
    loopConveyor,
    bins: bins.length ? bins : Array.from(runtimeBinsById.values()),
  };
}

function animateOutboundFlow(outboundFlow, warehouse, motionMap, visiblePackageIds, deltaSeconds, pace) {
  if (!outboundFlow) {
    return outboundFlow;
  }

  const pixelsPerSecond = OUTBOUND_PACKAGE_PIXELS_PER_SECOND * pace;
  const placementBand = animatePackages(outboundFlow.placementBand ?? [], warehouse, motionMap, deltaSeconds, pixelsPerSecond);
  const conveyor = animatePackages(outboundFlow.conveyor ?? [], warehouse, motionMap, deltaSeconds, pixelsPerSecond);
  placementBand.forEach((pkg) => visiblePackageIds.add(pkg.id));
  conveyor.forEach((pkg) => visiblePackageIds.add(pkg.id));

  return {
    ...outboundFlow,
    placementBand,
    conveyor,
  };
}

function activeQueueCells(items, truckDocks, dockModes, mode) {
  return new Set(
    orderedDockCells(truckDocks, dockModes, 'handoffCells', mode)
      .slice(0, items.length)
      .map((cell) => cellKey(cell)),
  );
}

function workerWorkloadActive(worker, renderState) {
  const dockMode = renderState.dockModes?.[worker.dockId];
  if (worker.state === 'working' || worker.state === 'waiting_handoff' || worker.currentWorkId) {
    return true;
  }
  if (worker.state === 'on_break') {
    return false;
  }

  if (worker.stationType === 'receiving') {
    if (dockMode !== 'delivery') {
      return false;
    }
    return Boolean(
      renderState.inboundQueue?.length
      || renderState.stagedInbound?.length
      || renderState.inboundFlow?.dockHold?.length
      || renderState.inboundFlow?.straightConveyor?.length,
    );
  }

  if (dockMode !== 'pickup') {
    return false;
  }
  return Boolean(
    renderState.outboundQueue?.length
    || renderState.outboundFlow?.placementBand?.length
    || renderState.outboundFlow?.conveyor?.length,
  );
}

function workerCarriedItemType(worker, renderState) {
  if (worker.currentPackage?.itemType) {
    return worker.currentPackage.itemType;
  }
  if (worker.stationType === 'receiving') {
    const source = renderState.inboundQueue?.[0]
      ?? renderState.inboundFlow?.dockHold?.[0]
      ?? renderState.inboundFlow?.straightConveyor?.[renderState.inboundFlow.straightConveyor.length - 1];
    return source?.itemType ?? '';
  }
  const source = renderState.outboundFlow?.conveyor?.[renderState.outboundFlow.conveyor.length - 1]
    ?? renderState.outboundFlow?.placementBand?.[0]
    ?? renderState.outboundQueue?.[0];
  return source?.itemType ?? '';
}

function facingToAngle(facing) {
  if (facing === 'east') {
    return 0;
  }
  if (facing === 'south') {
    return Math.PI / 2;
  }
  if (facing === 'west') {
    return Math.PI;
  }
  return -Math.PI / 2;
}

function workerFacingAngle(worker) {
  const progress = clamp01(worker.actionProgress ?? 0);
  if (worker.currentAction === 'turn_with_package') {
    const start = worker.stationType === 'receiving' ? Math.PI / 2 : -Math.PI / 2;
    const end = worker.stationType === 'receiving' ? -Math.PI / 2 : Math.PI / 2;
    return start + (end - start) * progress;
  }
  if (worker.currentAction === 'turn_empty') {
    const start = worker.stationType === 'receiving' ? -Math.PI / 2 : Math.PI / 2;
    const end = worker.stationType === 'receiving' ? Math.PI / 2 : -Math.PI / 2;
    return start + (end - start) * progress;
  }
  return facingToAngle(worker.facing);
}

function usesBackendWorkerMotion(worker) {
  return Boolean(worker?.pixelPos && worker?.currentAction);
}

function animateWorkers(workers, renderState, timestamp) {
  if ((workers ?? []).every((worker) => usesBackendWorkerMotion(worker))) {
    return (workers ?? []).map((worker) => ({
      ...worker,
      facingAngle: workerFacingAngle(worker),
      carryingPackage: worker.currentPackage ?? null,
    }));
  }
  const receivingQueueCells = activeQueueCells(renderState.inboundQueue ?? [], renderState.warehouse.truckDocks, renderState.dockModes ?? {}, 'delivery');
  const shippingQueueCells = activeQueueCells(renderState.outboundQueue ?? [], renderState.warehouse.truckDocks, renderState.dockModes ?? {}, 'pickup');

  return (workers ?? []).map((worker) => {
    const basePos = cellCenter(worker.cell);
    if (worker.state === 'on_break') {
      return {
        ...worker,
        pixelPos: basePos,
        facingAngle: Math.PI / 2,
        carryingPackage: null,
      };
    }

    const dockCells = worker.handledDockCells?.length ? worker.handledDockCells : [worker.cell];
    const serviceCells = worker.handledConveyorCells?.length ? worker.handledConveyorCells : [worker.cell];
    const pairCount = Math.max(1, Math.min(dockCells.length, serviceCells.length));
    const phaseSeed = hashText(worker.id) / 997;
    const cycleValue = timestamp / WORKER_CYCLE_MS + phaseSeed;
    const cycleIndex = Math.floor(cycleValue);
    const phase = cycleValue - cycleIndex;
    const defaultPairIndex = cycleIndex % pairCount;
    const queueCells = worker.stationType === 'receiving' ? receivingQueueCells : shippingQueueCells;
    const preferredPairIndex = dockCells.findIndex((cell) => queueCells.has(cellKey(cell)));
    const pairIndex = preferredPairIndex >= 0 ? preferredPairIndex : defaultPairIndex;
    const dockPos = cellCenter(dockCells[pairIndex] ?? worker.cell);
    const servicePos = cellCenter(serviceCells[pairIndex] ?? worker.cell);
    const active = workerWorkloadActive(worker, renderState);
    const carryingItemType = workerCarriedItemType(worker, renderState);

    if (!active) {
      return {
        ...worker,
        pixelPos: basePos,
        facingAngle: worker.stationType === 'receiving' ? -Math.PI / 2 : Math.PI / 2,
        carryingPackage: null,
      };
    }

    const dockToService = worker.stationType === 'receiving';
    const pickupPos = dockToService ? dockPos : servicePos;
    const dropPos = dockToService ? servicePos : dockPos;

    let pixelPos = pickupPos;
    let facingAngle = dockToService ? Math.PI / 2 : -Math.PI / 2;
    let carryingPackage = null;

    if (phase < 0.18) {
      pixelPos = pickupPos;
    } else if (phase < 0.58) {
      const travelAlpha = clamp01((phase - 0.18) / 0.40);
      pixelPos = interpolatePoint(pickupPos, dropPos, travelAlpha);
      facingAngle = Math.atan2(dropPos.y - pickupPos.y, dropPos.x - pickupPos.x);
      if (carryingItemType) {
        carryingPackage = { itemType: carryingItemType };
      }
    } else if (phase < 0.72) {
      pixelPos = dropPos;
      facingAngle = dockToService ? -Math.PI / 2 : Math.PI / 2;
    } else {
      const returnAlpha = clamp01((phase - 0.72) / 0.28);
      pixelPos = interpolatePoint(dropPos, pickupPos, returnAlpha);
      facingAngle = Math.atan2(pickupPos.y - dropPos.y, pickupPos.x - dropPos.x);
    }

    return {
      ...worker,
      pixelPos,
      facingAngle,
      carryingPackage,
    };
  });
}

function buildAnimatedRenderState(renderState, renderStateRef, timestamp) {
  const lastTimestamp = renderStateRef.lastAnimatedTimestamp ?? timestamp;
  const deltaSeconds = Math.max(0, (timestamp - lastTimestamp) / 1000);
  renderStateRef.lastAnimatedTimestamp = timestamp;

  const motionMap = renderStateRef.packageMotion ?? new Map();
  renderStateRef.packageMotion = motionMap;
  const packageRegistry = renderStateRef.packageRegistry ?? new Map();
  renderStateRef.packageRegistry = packageRegistry;
  const { factor: pace, jumped } = trackPace(renderStateRef, renderState.currentTick ?? 0, timestamp);
  if (jumped) {
    motionMap.clear();
    packageRegistry.clear();
  }
  const visiblePackageIds = new Set();
  const markVisiblePackage = (pkg) => {
    if (!pkg?.id) {
      return;
    }
    visiblePackageIds.add(pkg.id);
    packageRegistry.set(pkg.id, {
      itemType: pkg.itemType,
      lastSeenAt: timestamp,
    });
  };

  const inboundFlow = animateInboundFlow(renderState.inboundFlow, renderState.warehouse, motionMap, visiblePackageIds, deltaSeconds, pace);
  const outboundFlow = animateOutboundFlow(renderState.outboundFlow, renderState.warehouse, motionMap, visiblePackageIds, deltaSeconds, pace);
  const inboundQueue = animatePackages(
    (renderState.inboundQueue ?? []).filter((pkg) => pkg.cell),
    renderState.warehouse,
    motionMap,
    deltaSeconds,
    INBOUND_PACKAGE_PIXELS_PER_SECOND * pace,
  );
  inboundQueue.forEach(markVisiblePackage);
  // A package that is picked up slides onto its carrier, then moves with it.
  const handOver = (id, target) => {
    const known = motionMap.get(id);
    const pixelPos = known && !known.carried
      ? moveToward(known, target, HANDOFF_PIXELS_PER_SECOND * Math.max(1, pace) * deltaSeconds)
      : target;
    motionMap.set(id, { ...pixelPos, carried: pixelPos.x === target.x && pixelPos.y === target.y });
    return pixelPos;
  };
  const workers = animateWorkers(renderState.workers, { ...renderState, inboundFlow, outboundFlow }, timestamp);

  for (const pkg of inboundFlow?.straightConveyor ?? []) {
    markVisiblePackage(pkg);
  }
  for (const pkg of inboundFlow?.loopConveyor ?? []) {
    markVisiblePackage(pkg);
  }
  for (const bin of inboundFlow?.bins ?? []) {
    for (const pkg of bin.occupiedSlots ?? []) {
      markVisiblePackage(pkg);
    }
  }
  for (const pkg of outboundFlow?.placementBand ?? []) {
    markVisiblePackage(pkg);
  }
  for (const pkg of outboundFlow?.conveyor ?? []) {
    markVisiblePackage(pkg);
  }
  for (const worker of workers) {
    const pkg = worker.carryingPackage;
    if (!pkg?.id || !pkg?.itemType) {
      continue;
    }
    worker.packagePixelPos = handOver(pkg.id, carriedPackagePixelPos(worker));
    markVisiblePackage(pkg);
  }
  const robots = fadeInMovedRobots(
    glideRobots(renderState, renderStateRef, deltaSeconds),
    renderStateRef,
    timestamp,
  ).map((robot) => {
    const pkg = robot.carryingPackage;
    if (!pkg?.id) {
      return robot;
    }
    markVisiblePackage(pkg);
    return { ...robot, packagePixelPos: handOver(pkg.id, { x: robot.pixelPos.x, y: robot.pixelPos.y - 14 }) };
  });

  const transientPackages = [];
  for (const [packageId, info] of Array.from(packageRegistry.entries())) {
    if (visiblePackageIds.has(packageId)) {
      continue;
    }
    const pixelPos = motionMap.get(packageId);
    if (pixelPos && timestamp - info.lastSeenAt <= PACKAGE_TRANSITION_GRACE_MS) {
      transientPackages.push({
        id: packageId,
        itemType: info.itemType,
        pixelPos: { x: pixelPos.x, y: pixelPos.y },
      });
      continue;
    }
    motionMap.delete(packageId);
    packageRegistry.delete(packageId);
  }

  return {
    ...renderState,
    inboundFlow,
    outboundFlow,
    inboundQueue,
    transientPackages,
    workers,
    robots,
  };
}

export function drawStaticScene(ctx, state) {
  const { CANVAS_WIDTH: width, CANVAS_HEIGHT: height } = GRID;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = COLORS.floor;
  ctx.fillRect(0, 0, width, height);
  ctx.save();
  ctx.translate(AXIS_MARGIN, AXIS_MARGIN);
  drawZoneOverlays(ctx, state.warehouse.humanZones ?? [], state.warehouse.robotZones ?? []);
  drawAisleBands(ctx, state.warehouse.transferLanes ?? []);
  drawGrid(ctx);
  drawConveyors(ctx, state.warehouse.conveyors);
  drawBins(ctx, state.warehouse.bins);
  drawTransferLanes(ctx, state.warehouse.transferLanes);
  drawReceivingStaging(ctx, state.warehouse.receivingStaging);
  drawSupportZone(ctx, state.warehouse.chargingArea, COLORS.inbound, COLORS.inbound);
  drawSupportZone(ctx, state.warehouse.maintenanceArea, COLORS.outbound, COLORS.outbound);
  drawOneWayAisles(ctx, state.warehouse.oneWayAisles);
  const dockModes = state.dockModes ?? {};
  state.warehouse.truckDocks.forEach((dock) => drawTruckDock(ctx, dock, dockModes[dock.id] ?? 'idle'));
  drawParkingSpots(ctx, state.warehouse.parkingSpots);
  [...state.primaryRacks, ...state.bufferRacks].forEach((rack) => drawRack(ctx, rack));
  ctx.restore();
  drawAxisLabels(ctx);
}

export const DYNAMIC_QUALITY_DRAW_MS = 12;

export function drawDynamicScene(ctx, state, { reducedQuality = false, paused = false } = {}) {
  ctx.clearRect(0, 0, GRID.CANVAS_WIDTH, GRID.CANVAS_HEIGHT);
  ctx.save();
  ctx.translate(AXIS_MARGIN, AXIS_MARGIN);
  drawDockQueue(ctx, state.inboundQueue);
  drawStagedInbound(ctx, state.stagedInbound ?? [], state.warehouse.receivingStaging);
  // One slow draw switches quality for the next frame, so skipping packages here made them blink.
  drawInboundFlow(ctx, state.inboundFlow, state.warehouse);
  drawOutboundFlow(ctx, state.outboundFlow);
  drawTransientPackages(ctx, state.transientPackages ?? []);
  if (!reducedQuality) {
    drawCorridors(ctx, state.corridors ?? []);
  }
  drawOutboundOrders(ctx, state.outboundQueue, state.warehouse.truckDocks, state.dockModes ?? {});
  drawPaths(ctx, state.robots);
  drawGoalMarkers(ctx, state.robots);
  drawRobotHighlights(ctx, state.robots ?? [], {
    selectedRobotId: state.selectedRobotId,
    hoverRobotIds: state.hoverRobotIds,
  });
  drawRobots(ctx, state.robots);
  drawWhyStoppedBadges(ctx, state.robots ?? [], { paused, reducedQuality });
  drawWorkers(ctx, state.workers);
  ctx.restore();
}

function onCentreLine(value) {
  return Math.abs((value / GRID.CELL_SIZE) % 1 - 0.5) < 0.01;
}

// Robots drive along rows and columns. When one turned between two snapshots, go through the corner.
function cornerBetween(from, to) {
  if (Math.abs(to.x - from.x) < 0.01 || Math.abs(to.y - from.y) < 0.01) {
    return null;
  }
  return onCentreLine(from.y) && onCentreLine(to.x) ? { x: to.x, y: from.y } : { x: from.x, y: to.y };
}

function interpolateDrive(from, to, alpha) {
  const dx = Math.abs(to.x - from.x);
  const dy = Math.abs(to.y - from.y);
  if (dx + dy > MAX_INTERPOLATED_PIXELS) {
    return to;
  }
  const corner = cornerBetween(from, to);
  if (!corner) {
    return interpolatePoint(from, to, alpha);
  }
  const first = Math.hypot(corner.x - from.x, corner.y - from.y);
  const travelled = alpha * (dx + dy);
  return travelled <= first
    ? interpolatePoint(from, corner, travelled / first)
    : interpolatePoint(corner, to, (travelled - first) / (dx + dy - first));
}

export function interpolateRobots(previousSnapshot, currentSnapshot, alpha) {
  if (!previousSnapshot || previousSnapshot.snapshotId === 0 || previousSnapshot.robots.length !== currentSnapshot.robots.length) {
    return currentSnapshot.robots;
  }

  const fromPositions = extractPositions(previousSnapshot);
  return currentSnapshot.robots.map((robot) => {
    const fromPos = fromPositions.get(robot.id);
    return fromPos ? { ...robot, pixelPos: interpolateDrive(fromPos, robot.pixelPos, alpha) } : robot;
  });
}

function interpolateWorkers(previousWorkers = [], workers, alpha) {
  const previousById = new Map(previousWorkers.map((worker) => [worker.id, worker]));
  return workers.map((worker) => {
    const previous = previousById.get(worker.id);
    if (!previous?.pixelPos || !worker.pixelPos) {
      return worker;
    }
    const sameAction = previous.currentAction === worker.currentAction && previous.actionProgress <= worker.actionProgress;
    return {
      ...worker,
      pixelPos: interpolateDrive(previous.pixelPos, worker.pixelPos, alpha),
      actionProgress: sameAction
        ? previous.actionProgress + (worker.actionProgress - previous.actionProgress) * alpha
        : worker.actionProgress,
    };
  });
}

function mergeLiveCorridors(liveCorridors, layoutCorridors) {
  if (!Array.isArray(liveCorridors) || liveCorridors.length === 0) {
    return layoutCorridors ?? [];
  }
  const geoById = new Map((layoutCorridors ?? []).map((corridor) => [corridor.id, corridor]));
  return liveCorridors.map((corridor) => {
    const geo = geoById.get(corridor.id);
    if (!geo) {
      return corridor;
    }
    return {
      ...geo,
      ...corridor,
      cells: corridor.cells?.length ? corridor.cells : geo.cells,
      layByCells: corridor.layByCells?.length ? corridor.layByCells : geo.layByCells,
    };
  });
}

const racksByFrameRacks = new WeakMap();

function currentRacks(racks, frameRacks) {
  if (!frameRacks?.length) {
    return racks;
  }
  const known = racksByFrameRacks.get(frameRacks);
  if (known?.racks === racks) {
    return known.merged;
  }
  const merged = racksFromOccupancy(racks, frameRacks);
  racksByFrameRacks.set(frameRacks, { racks, merged });
  return merged;
}

export function selectInterpolatedRenderState(frameState, dashboardState, timestamp) {

  const currentSnapshot = frameState.currentSnapshot;
  const previousSnapshot = frameState.previousSnapshot;
  const currentReceivedAtMs = frameState.currentReceivedAtMs;
  const previousReceivedAtMs = frameState.previousReceivedAtMs;
  const pollInterval = currentReceivedAtMs > previousReceivedAtMs
    ? currentReceivedAtMs - previousReceivedAtMs
    : SIMULATION.FRAME_REFRESH_MS;
  const elapsed = currentReceivedAtMs > 0 ? timestamp - currentReceivedAtMs : pollInterval;
  const alpha = Math.min(1, Math.max(0, elapsed / Math.max(1, pollInterval)));

  return {
    snapshotId: currentSnapshot.snapshotId,
    msToNextSnapshot: Math.max(0, pollInterval - elapsed),
    snapshotPositions: extractPositions(currentSnapshot),
    currentTick: currentSnapshot.currentTick,
    simulationSeconds: currentSnapshot.simulationSeconds,
    dockModes: currentSnapshot.dockModes ?? dashboardState.dockModes ?? {},
    warehouse: dashboardState.warehouse,
    inboundFlow: currentSnapshot.inboundFlow ?? dashboardState.inboundFlow ?? null,
    outboundFlow: currentSnapshot.outboundFlow ?? dashboardState.outboundFlow ?? null,
    // The dashboard is polled far less often, so a stored package would show in its rack too late.
    primaryRacks: currentRacks(dashboardState.primaryRacks, currentSnapshot.primaryRacks),
    bufferRacks: currentRacks(dashboardState.bufferRacks, currentSnapshot.bufferRacks),
    congestionHeatmap: dashboardState.congestionHeatmap ?? [],
    safetySummary: currentSnapshot.safetySummary ?? dashboardState.safetySummary ?? {},
    inboundQueue: currentSnapshot.inboundQueue,
    stagedInbound: currentSnapshot.stagedInbound ?? dashboardState.stagedInbound ?? [],
    outboundQueue: currentSnapshot.outboundQueue,
    robots: interpolateRobots(previousSnapshot, currentSnapshot, alpha),
    workers: interpolateWorkers(
      previousSnapshot?.workers,
      currentSnapshot.workers ?? dashboardState.workers ?? [],
      alpha,
    ),
    corridors: mergeLiveCorridors(
      currentSnapshot.corridors,
      dashboardState.trafficSummary?.corridors,
    ),
    arcadeHeldRobotId: currentSnapshot.arcadeHeldRobotId ?? null,
  };
}

export function setupCanvas(canvas, dpr) {
  const width = GRID.CANVAS_WIDTH;
  const height = GRID.CANVAS_HEIGHT;
  if (canvas.width !== width * dpr || canvas.height !== height * dpr) {
    canvas.width = width * dpr;
    canvas.height = height * dpr;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return ctx;
}

export function createRendererStats() {
  return {
    framesRendered: 0,
    staticRedraws: 0,
    droppedFrames: 0,
    totalDrawMs: 0,
    lastDrawMs: 0,
  };
}

export function readRendererStats(stats) {
  return {
    framesRendered: stats.framesRendered,
    staticRedraws: stats.staticRedraws,
    droppedFrames: stats.droppedFrames,
    droppedFrameRatio: stats.framesRendered ? stats.droppedFrames / stats.framesRendered : 0,
    averageDrawMs: stats.framesRendered ? stats.totalDrawMs / stats.framesRendered : 0,
    lastDrawMs: stats.lastDrawMs,
  };
}

export function renderRendererFrame({
  backgroundCanvas,
  foregroundCanvas,
  frameState,
  dashboardState,
  timestamp,
  stats,
  renderStateRef,
  overlay = {},
  dpr = Math.max(1, globalThis.window?.devicePixelRatio || 1),
}) {
  const bgCtx = setupCanvas(backgroundCanvas, dpr);
  const fgCtx = setupCanvas(foregroundCanvas, dpr);
  const reducedQuality = stats.lastDrawMs > DYNAMIC_QUALITY_DRAW_MS;
  const rawRenderState = selectInterpolatedRenderState(frameState, dashboardState, timestamp);
  rawRenderState.selectedRobotId = overlay.selectedRobotId ?? null;
  rawRenderState.hoverRobotIds = overlay.hoverRobotIds ?? [];
  rawRenderState.paused = Boolean(overlay.paused);
  const renderState = buildAnimatedRenderState(rawRenderState, renderStateRef, timestamp);
  renderState.selectedRobotId = rawRenderState.selectedRobotId;
  renderState.hoverRobotIds = rawRenderState.hoverRobotIds;
  renderState.paused = rawRenderState.paused;
  const nextRackSig = rackSignature(renderState.primaryRacks, renderState.bufferRacks);
  const nextDockModeSig = JSON.stringify(renderState.dockModes ?? {});

  if (
    nextRackSig !== renderStateRef.lastRackSig
    || renderStateRef.lastWarehouse !== renderState.warehouse
    || renderStateRef.lastDockModeSig !== nextDockModeSig
  ) {
    renderStateRef.lastRackSig = nextRackSig;
    renderStateRef.lastWarehouse = renderState.warehouse;
    renderStateRef.lastDockModeSig = nextDockModeSig;
    drawStaticScene(bgCtx, renderState);
    stats.staticRedraws += 1;
  }

  const drawStart = globalThis.performance?.now?.() ?? Date.now();
  drawDynamicScene(fgCtx, renderState, { reducedQuality, paused: renderState.paused });
  const drawEnd = globalThis.performance?.now?.() ?? Date.now();
  const drawMs = Math.max(0, drawEnd - drawStart);

  stats.framesRendered += 1;
  stats.totalDrawMs += drawMs;
  stats.lastDrawMs = drawMs;
  if (drawMs > FRAME_BUDGET_MS) {
    stats.droppedFrames += 1;
  }

  return renderState;
}

export function createWarehouseRenderer({ backgroundCanvas, foregroundCanvas, store }) {
  let animationFrameId = 0;
  let disposed = false;
  let frameState = store.getFrame();
  let dashboardState = store.getDashboard();
  let hud = store.getHud?.() ?? { arcadeHeldRobotId: null, selectedRobotId: null, hoverRobotIds: [] };
  let paused = Boolean(store.getHealth?.()?.paused);
  const stats = createRendererStats();
  const renderStateRef = {
    lastRackSig: '',
    lastWarehouse: null,
    lastDockModeSig: '',
    packageMotion: new Map(),
    lastAnimatedTimestamp: 0,
  };

  const unsubscribeFrame = store.subscribeFrame(() => {
    frameState = store.getFrame();
  });
  const unsubscribeDashboard = store.subscribeDashboard(() => {
    dashboardState = store.getDashboard();
  });
  const unsubscribeHud = typeof store.subscribeHud === 'function'
    ? store.subscribeHud(() => {
      hud = store.getHud();
    })
    : () => {};
  const unsubscribeHealth = typeof store.subscribeHealth === 'function'
    ? store.subscribeHealth(() => {
      paused = Boolean(store.getHealth()?.paused);
    })
    : () => {};

  function render(timestamp) {
    if (disposed) {
      return;
    }

    renderRendererFrame({
      backgroundCanvas,
      foregroundCanvas,
      frameState,
      dashboardState,
      timestamp,
      stats,
      renderStateRef,
      overlay: {
        selectedRobotId: hud.selectedRobotId ?? null,
        hoverRobotIds: hud.hoverRobotIds ?? [],
        paused,
      },
    });
    animationFrameId = window.requestAnimationFrame(render);
  }

  animationFrameId = window.requestAnimationFrame(render);

  return {
    dispose() {
      disposed = true;
      window.cancelAnimationFrame(animationFrameId);
      unsubscribeFrame();
      unsubscribeDashboard();
      unsubscribeHud();
      unsubscribeHealth();
    },

    readStats() {
      return readRendererStats(stats);
    },
  };
}
