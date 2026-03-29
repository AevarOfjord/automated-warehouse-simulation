import { useEffect, useRef } from 'react';
import { GRID } from '../constants';
import { COLORS, ITEM_COLORS, darken, withAlpha } from '../utils/colors';

function drawGrid(ctx) {
  ctx.strokeStyle = withAlpha('#000000', 0.05);
  ctx.lineWidth = 1;
  for (let col = 0; col <= GRID.WIDTH; col += 1) {
    const x = col * GRID.CELL_SIZE;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, GRID.CANVAS_HEIGHT);
    ctx.stroke();
  }
  for (let row = 0; row <= GRID.HEIGHT; row += 1) {
    const y = row * GRID.CELL_SIZE;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(GRID.CANVAS_WIDTH, y);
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

function drawDock(ctx, zone, color) {
  ctx.fillStyle = color;
  ctx.fillRect(
    zone.colStart * GRID.CELL_SIZE,
    zone.rowStart * GRID.CELL_SIZE,
    GRID.CELL_SIZE * zone.width,
    GRID.CELL_SIZE * zone.height,
  );
  ctx.fillStyle = withAlpha('#ffffff', 0.88);
  ctx.font = '700 12px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(
    zone.label,
    (zone.colStart + zone.width / 2) * GRID.CELL_SIZE,
    (zone.rowStart + zone.height / 2) * GRID.CELL_SIZE,
  );
}

function drawRack(ctx, rack) {
  const x = rack.colStart * GRID.CELL_SIZE;
  const y = rack.rowStart * GRID.CELL_SIZE;
  const width = (rack.colEnd - rack.colStart + 1) * GRID.CELL_SIZE;
  const height = (rack.rowEnd - rack.rowStart + 1) * GRID.CELL_SIZE;
  const slotFill = rack.itemType ? withAlpha(ITEM_COLORS[rack.itemType], 0.14) : withAlpha(COLORS.bufferRack, 0.25);

  ctx.fillStyle = rack.itemType ? slotFill : withAlpha(COLORS.bufferRack, 0.55);
  ctx.fillRect(x, y, width, height);
  ctx.strokeStyle = rack.stockLevel <= 2 && rack.itemType ? COLORS.highlight : darken(slotFill.slice(0, 7), 0.3);
  ctx.lineWidth = rack.stockLevel <= 2 && rack.itemType ? 3 : 2;
  ctx.strokeRect(x + 1, y + 1, width - 2, height - 2);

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
  const labelY = Math.max(14, y - 10);
  ctx.fillStyle = COLORS.textPrimary;
  ctx.font = '700 14px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(rack.label ?? rack.id, labelX, labelY);
}

function drawDockQueue(ctx, items, zone, limit = zone.width * zone.height) {
  items.slice(0, limit).forEach((item, index) => {
    const colOffset = index % zone.width;
    const rowOffset = Math.floor(index / zone.width);
    const cellX = (zone.colStart + colOffset) * GRID.CELL_SIZE;
    const cellY = (zone.rowStart + rowOffset) * GRID.CELL_SIZE;
    const boxSize = 12;
    const x = cellX + (GRID.CELL_SIZE - boxSize) / 2;
    const y = cellY + (GRID.CELL_SIZE - boxSize) / 2;

    ctx.fillStyle = ITEM_COLORS[item.itemType];
    ctx.fillRect(x, y, boxSize, boxSize);
    ctx.strokeStyle = withAlpha('#000000', 0.25);
    ctx.strokeRect(x, y, boxSize, boxSize);
  });
}

function drawOutboundOrders(ctx, orders, zone, limit = zone.width * zone.height) {
  orders.slice(0, limit).forEach((order, index) => {
    const colOffset = index % zone.width;
    const rowOffset = Math.floor(index / zone.width);
    const centerX = (zone.colStart + colOffset) * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const centerY = (zone.rowStart + rowOffset) * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;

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

function drawParkingSpots(ctx, parkingSpots) {
  ctx.save();
  ctx.strokeStyle = withAlpha(COLORS.textSecondary, 0.45);
  ctx.fillStyle = withAlpha('#ffffff', 0.65);
  ctx.lineWidth = 1.5;
  ctx.font = '700 9px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  parkingSpots.forEach((spot) => {
    const x = spot.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    const y = spot.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = withAlpha(COLORS.textSecondary, 0.7);
    ctx.fillText('P', x, y + 0.5);
    ctx.fillStyle = withAlpha('#ffffff', 0.65);
  });

  ctx.restore();
}

function drawPaths(ctx, robots) {
  for (const robot of robots) {
    const path = robot.plannedPath;
    if (!path || path.length < 2) {
      continue;
    }

    ctx.save();
    ctx.beginPath();
    ctx.strokeStyle = withAlpha(robot.color, 0.35);
    ctx.lineWidth = robot.task?.type === 'REPLENISH' ? 2 : 3;
    if (robot.task?.type === 'REPLENISH') {
      ctx.setLineDash([6, 6]);
    }
    path.forEach((cell, index) => {
      const x = cell.col * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
      const y = cell.row * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
      if (index === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.stroke();
    ctx.restore();
  }
}

function drawRobots(ctx, robots) {
  for (const robot of robots) {
    const { x, y } = robot.pixelPos;
    ctx.beginPath();
    ctx.arc(x, y, GRID.CELL_SIZE * 0.38, 0, Math.PI * 2);
    ctx.fillStyle = robot.color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = darken(robot.color, 0.25);
    ctx.stroke();

    ctx.fillStyle = '#fff';
    ctx.font = '700 12px "Avenir Next", "Trebuchet MS", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(`R${robot.id}`, x, y + 1);

    if (robot.carryingPackage) {
      ctx.fillStyle = ITEM_COLORS[robot.carryingPackage.itemType];
      ctx.fillRect(x - 6, y - 20, 12, 12);
      ctx.strokeStyle = withAlpha('#000000', 0.25);
      ctx.strokeRect(x - 6, y - 20, 12, 12);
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
  }
}

export function WarehouseCanvas({ state }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    if (!state) {
      return;
    }

    const canvas = canvasRef.current;
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const logicalWidth = GRID.CANVAS_WIDTH;
    const logicalHeight = GRID.CANVAS_HEIGHT;

    if (canvas.width !== logicalWidth * dpr || canvas.height !== logicalHeight * dpr) {
      canvas.width = logicalWidth * dpr;
      canvas.height = logicalHeight * dpr;
      canvas.style.width = `${logicalWidth}px`;
      canvas.style.height = `${logicalHeight}px`;
    }

    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, logicalWidth, logicalHeight);
    ctx.fillStyle = COLORS.floor;
    ctx.fillRect(0, 0, logicalWidth, logicalHeight);

    drawGrid(ctx);
    drawDock(ctx, state.warehouse.dockZones.outbound, COLORS.outbound);
    drawDock(ctx, state.warehouse.dockZones.inbound, COLORS.inbound);
    drawParkingSpots(ctx, state.warehouse.parkingSpots);
    drawDockQueue(ctx, state.inboundQueue, state.warehouse.dockZones.inbound);
    drawOutboundOrders(ctx, state.outboundQueue, state.warehouse.dockZones.outbound);
    [...state.primaryRacks, ...state.bufferRacks].forEach((rack) => drawRack(ctx, rack));
    drawPaths(ctx, state.robots);
    drawRobots(ctx, state.robots);
  }, [state]);

  return (
    <div className="canvas-wrapper">
      <canvas ref={canvasRef} />
    </div>
  );
}
