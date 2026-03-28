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
}

function drawDock(ctx, label, colStart, rowStart, color) {
  ctx.fillStyle = color;
  ctx.fillRect(colStart * GRID.CELL_SIZE, rowStart * GRID.CELL_SIZE, GRID.CELL_SIZE * 3, GRID.CELL_SIZE * 3);
  ctx.fillStyle = withAlpha('#ffffff', 0.88);
  ctx.font = '700 12px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, (colStart + 1.5) * GRID.CELL_SIZE, (rowStart + 1.5) * GRID.CELL_SIZE);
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
    const slotX = slot.cell.col * GRID.CELL_SIZE;
    const slotY = slot.cell.row * GRID.CELL_SIZE;
    ctx.fillStyle = slot.packageId ? ITEM_COLORS[slot.itemType] : COLORS.rackSlotEmpty;
    ctx.fillRect(slotX + 4, slotY + 4, GRID.CELL_SIZE - 8, GRID.CELL_SIZE - 8);
    ctx.strokeStyle = withAlpha('#000000', 0.2);
    ctx.strokeRect(slotX + 4, slotY + 4, GRID.CELL_SIZE - 8, GRID.CELL_SIZE - 8);
  }

  const labelX = x + width / 2;
  const labelY = y - 10;
  ctx.fillStyle = COLORS.textPrimary;
  ctx.font = '700 14px "Avenir Next", "Trebuchet MS", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(rack.label ?? rack.id, labelX, labelY);

  const barX = x + width + 6;
  for (let index = 0; index < 5; index += 1) {
    ctx.fillStyle = index < rack.stockLevel ? (rack.stockLevel <= 2 ? COLORS.warning : COLORS.success) : withAlpha('#000000', 0.08);
    ctx.fillRect(barX, y + index * 18 + 6, 8, 12);
  }
}

function drawInboundQueue(ctx, inboundQueue) {
  inboundQueue.slice(0, 5).forEach((pkg, index) => {
    const x = 28 * GRID.CELL_SIZE + 6 + (index % 3) * 14;
    const y = 20 * GRID.CELL_SIZE + 6 + Math.floor(index / 3) * 14;
    ctx.fillStyle = ITEM_COLORS[pkg.itemType];
    ctx.fillRect(x, y, 12, 12);
    ctx.strokeStyle = withAlpha('#000000', 0.25);
    ctx.strokeRect(x, y, 12, 12);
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

    const ctx = canvasRef.current.getContext('2d');
    ctx.clearRect(0, 0, GRID.CANVAS_WIDTH, GRID.CANVAS_HEIGHT);
    ctx.fillStyle = COLORS.floor;
    ctx.fillRect(0, 0, GRID.CANVAS_WIDTH, GRID.CANVAS_HEIGHT);

    drawGrid(ctx);
    drawDock(ctx, 'OUTBOUND', 28, 1, COLORS.outbound);
    drawDock(ctx, 'INBOUND', 28, 20, COLORS.inbound);
    [...state.primaryRacks, ...state.bufferRacks].forEach((rack) => drawRack(ctx, rack));
    drawInboundQueue(ctx, state.inboundQueue);
    drawPaths(ctx, state.robots);
    drawRobots(ctx, state.robots);
  }, [state]);

  return (
    <div className="canvas-wrapper">
      <canvas ref={canvasRef} width={GRID.CANVAS_WIDTH} height={GRID.CANVAS_HEIGHT} />
    </div>
  );
}
