import { useEffect, useRef } from 'react';
import { GRID } from '../constants';
import { COLORS, ITEM_COLORS, darken, withAlpha } from '../utils/colors';

// ── Static-layer drawing (grid, docks, racks, parking) ──────────────────────
// These elements never change shape or color during a simulation run, only
// rack stock levels change occasionally.  We draw them to a background canvas
// once and only redraw when the rack signature changes.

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

function drawAisleBands(ctx) {
  ctx.save();
  ctx.fillStyle = withAlpha('#ffffff', 0.34);
  for (const row of [5, 6, 12, 13]) {
    ctx.fillRect(0, row * GRID.CELL_SIZE, GRID.CANVAS_WIDTH, GRID.CELL_SIZE);
  }
  ctx.fillStyle = withAlpha('#0c447c', 0.06);
  ctx.fillRect(18 * GRID.CELL_SIZE, 0, GRID.CELL_SIZE, GRID.CANVAS_HEIGHT);
  ctx.fillStyle = withAlpha('#1d9e75', 0.08);
  ctx.fillRect(21 * GRID.CELL_SIZE, 7 * GRID.CELL_SIZE, GRID.CELL_SIZE, 5 * GRID.CELL_SIZE);
  ctx.restore();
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

function drawStaticLayer(ctx, state) {
  const { CANVAS_WIDTH: W, CANVAS_HEIGHT: H } = GRID;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = COLORS.floor;
  ctx.fillRect(0, 0, W, H);

  drawAisleBands(ctx);
  drawGrid(ctx);
  drawDock(ctx, state.warehouse.dockZones.outbound, COLORS.outbound);
  drawDock(ctx, state.warehouse.dockZones.inbound, COLORS.inbound);
  drawParkingSpots(ctx, state.warehouse.parkingSpots);
  [...state.primaryRacks, ...state.bufferRacks].forEach((rack) => drawRack(ctx, rack));
}

// ── Dynamic-layer drawing (robots, paths, dock items) ────────────────────────

function drawDockQueue(ctx, items, zone) {
  const queueCells = zone.accessCells?.length ? zone.accessCells : [zone.accessCell];
  items.slice(0, queueCells.length).forEach((item, index) => {
    const queueCell = queueCells[index];
    const cellX = zone.colStart * GRID.CELL_SIZE;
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

function drawOutboundOrders(ctx, orders, zone) {
  const queueCells = zone.accessCells?.length ? zone.accessCells : [zone.accessCell];
  orders.slice(0, queueCells.length).forEach((order, index) => {
    const queueCell = queueCells[index];
    const centerX = zone.colStart * GRID.CELL_SIZE + GRID.CELL_SIZE / 2;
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
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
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

function drawGoalMarkers(ctx, robots) {
  ctx.save();
  for (const robot of robots) {
    const path = robot.plannedPath;
    if (!path || path.length < 2) {
      continue;
    }
    const goal = path[path.length - 1];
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
    const headingX = robot.targetPixelPos.x - x;
    const headingY = robot.targetPixelPos.y - y;
    const hasHeading = Math.abs(headingX) + Math.abs(headingY) > 0.5;
    const headingAngle = Math.atan2(headingY, headingX);

    ctx.save();
    ctx.shadowColor = withAlpha(robot.color, 0.35);
    ctx.shadowBlur = 14;
    ctx.beginPath();
    ctx.arc(x, y, GRID.CELL_SIZE * 0.38, 0, Math.PI * 2);
    ctx.fillStyle = robot.color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = darken(robot.color, 0.25);
    ctx.stroke();
    ctx.restore();

    if (hasHeading) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(headingAngle);
      ctx.beginPath();
      ctx.moveTo(11, 0);
      ctx.lineTo(2, -5);
      ctx.lineTo(2, 5);
      ctx.closePath();
      ctx.fillStyle = withAlpha('#ffffff', 0.92);
      ctx.fill();
      ctx.restore();
    }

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

function drawDynamicLayer(ctx, state) {
  ctx.clearRect(0, 0, GRID.CANVAS_WIDTH, GRID.CANVAS_HEIGHT);
  drawDockQueue(ctx, state.inboundQueue, state.warehouse.dockZones.inbound);
  drawOutboundOrders(ctx, state.outboundQueue, state.warehouse.dockZones.outbound);
  drawPaths(ctx, state.robots);
  drawGoalMarkers(ctx, state.robots);
  drawRobots(ctx, state.robots);
}

// ── Component ────────────────────────────────────────────────────────────────

/**
 * Compute a cheap signature of rack state.
 * Redraws the static layer only when stock levels or slot contents change —
 * typically every few seconds, not every animation frame.
 */
function rackSignature(primaryRacks, bufferRacks) {
  return [...primaryRacks, ...bufferRacks]
    .map((rack) => rack.stockLevel + ':' + rack.slots.map((s) => (s.packageId ? s.itemType : '_')).join(''))
    .join('|');
}

function setupCanvas(canvas, dpr) {
  const W = GRID.CANVAS_WIDTH;
  const H = GRID.CANVAS_HEIGHT;
  if (canvas.width !== W * dpr || canvas.height !== H * dpr) {
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = `${W}px`;
    canvas.style.height = `${H}px`;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return ctx;
}

export function WarehouseCanvas({ state }) {
  const bgCanvasRef = useRef(null);
  const fgCanvasRef = useRef(null);
  const lastRackSigRef = useRef('');

  useEffect(() => {
    if (!state) {
      return;
    }

    const dpr = Math.max(1, window.devicePixelRatio || 1);

    // Background (static) layer — only redraw when rack contents change
    const sig = rackSignature(state.primaryRacks, state.bufferRacks);
    if (sig !== lastRackSigRef.current) {
      lastRackSigRef.current = sig;
      const bgCtx = setupCanvas(bgCanvasRef.current, dpr);
      drawStaticLayer(bgCtx, state);
    }

    // Foreground (dynamic) layer — every frame
    const fgCtx = setupCanvas(fgCanvasRef.current, dpr);
    drawDynamicLayer(fgCtx, state);
  }, [state]);

  return (
    <div className="canvas-wrapper">
      {/* Both canvases share the same grid cell and overlap.
          Background: grid, docks, racks — redrawn only when rack state changes.
          Foreground: robots, paths, queue items — redrawn every animation frame. */}
      <canvas ref={bgCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
      <canvas ref={fgCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
    </div>
  );
}
