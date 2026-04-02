import { EVENTS, GRID } from '../constants';

export function cellToPixel(col, row, cellSize = GRID.CELL_SIZE) {
  return {
    x: col * cellSize + cellSize / 2,
    y: row * cellSize + cellSize / 2,
  };
}

export function manhattanDistance(a, b) {
  return Math.abs(a.col - b.col) + Math.abs(a.row - b.row);
}

export function isInsideGrid(col, row, grid = GRID) {
  return col >= 0 && row >= 0 && col < grid.WIDTH && row < grid.HEIGHT;
}

export function isNavigable(col, row, navigabilityGrid) {
  if (!isInsideGrid(col, row)) {
    return false;
  }
  return Boolean(navigabilityGrid?.[row]?.[col]);
}

export function keyCell({ col, row }) {
  return `${col},${row}`;
}

export function lerp(start, end, amount) {
  return start + (end - start) * amount;
}

export function lerpPoint(current, target, amount) {
  return {
    x: lerp(current.x, target.x, amount),
    y: lerp(current.y, target.y, amount),
  };
}

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

export function formatSimTime(totalSeconds) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = Math.floor(totalSeconds % 60);
  const tenths = Math.floor((totalSeconds - Math.floor(totalSeconds)) * 10);
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${tenths}`;
}

const WAREHOUSE_DAY_START_HOUR = 6;

export function tickToSeconds(tick) {
  return tick / EVENTS.TICK_RATE;
}

export function formatWarehouseClock(totalSeconds) {
  const wholeSeconds = Math.max(0, Math.floor(totalSeconds));
  const totalMinutes = Math.floor(wholeSeconds / 60);
  const hours = (WAREHOUSE_DAY_START_HOUR + Math.floor(totalMinutes / 60)) % 24;
  const minutes = totalMinutes % 60;
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`;
}

export function formatTickClock(tick) {
  return formatWarehouseClock(tickToSeconds(tick));
}

export function formatEtaFromTick(targetTick, simulationSeconds) {
  const deltaSeconds = Math.max(0, tickToSeconds(targetTick) - simulationSeconds);
  const minutes = Math.floor(deltaSeconds / 60);
  const seconds = Math.floor(deltaSeconds % 60);
  if (minutes <= 0) {
    return `in ${seconds}s`;
  }
  return `in ${minutes}m ${String(seconds).padStart(2, '0')}s`;
}

export function average(values) {
  if (!values.length) {
    return 0;
  }
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function nearestCellFrom(origin, candidates = []) {
  if (!candidates.length) {
    return null;
  }

  return candidates.reduce((best, candidate) =>
    manhattanDistance(origin, candidate) < manhattanDistance(origin, best) ? candidate : best,
  );
}
