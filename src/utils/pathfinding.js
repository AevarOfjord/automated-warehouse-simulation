import { GRID } from '../constants';
import { isNavigable, keyCell } from './geometry';

class MinHeap {
  constructor(compareFn = (a, b) => a.priority - b.priority) {
    this.compare = compareFn;
    this.items = [];
  }

  push(item) {
    this.items.push(item);
    this.bubbleUp(this.items.length - 1);
  }

  pop() {
    if (this.items.length === 0) {
      return null;
    }
    const root = this.items[0];
    const end = this.items.pop();
    if (this.items.length > 0) {
      this.items[0] = end;
      this.bubbleDown(0);
    }
    return root;
  }

  get size() {
    return this.items.length;
  }

  bubbleUp(index) {
    let currentIndex = index;
    while (currentIndex > 0) {
      const parentIndex = Math.floor((currentIndex - 1) / 2);
      if (this.compare(this.items[currentIndex], this.items[parentIndex]) >= 0) {
        break;
      }
      [this.items[currentIndex], this.items[parentIndex]] = [
        this.items[parentIndex],
        this.items[currentIndex],
      ];
      currentIndex = parentIndex;
    }
  }

  bubbleDown(index) {
    let currentIndex = index;
    while (true) {
      const left = currentIndex * 2 + 1;
      const right = left + 1;
      let smallest = currentIndex;

      if (left < this.items.length && this.compare(this.items[left], this.items[smallest]) < 0) {
        smallest = left;
      }
      if (right < this.items.length && this.compare(this.items[right], this.items[smallest]) < 0) {
        smallest = right;
      }
      if (smallest === currentIndex) {
        break;
      }
      [this.items[currentIndex], this.items[smallest]] = [
        this.items[smallest],
        this.items[currentIndex],
      ];
      currentIndex = smallest;
    }
  }
}

function reconstructPath(node) {
  const path = [];
  let current = node;
  while (current) {
    path.push({ col: current.col, row: current.row, t: current.t });
    current = current.parent;
  }
  return path.reverse();
}

function stateKey(col, row, t) {
  return `${col},${row},${t}`;
}

function isConstrained(col, row, t, constraints) {
  return constraints.some(
    (constraint) =>
      constraint.type !== 'edge' && constraint.col === col && constraint.row === row && constraint.t === t,
  );
}

function isEdgeConstrained(fromCol, fromRow, toCol, toRow, t, constraints) {
  return constraints.some(
    (constraint) =>
      constraint.type === 'edge' &&
      constraint.t === t &&
      constraint.fromCol === fromCol &&
      constraint.fromRow === fromRow &&
      constraint.toCol === toCol &&
      constraint.toRow === toRow,
  );
}

function octileDistance(a, b) {
  const dx = Math.abs(a.col - b.col);
  const dy = Math.abs(a.row - b.row);
  const diagonal = Math.min(dx, dy);
  const straight = Math.max(dx, dy) - diagonal;
  return diagonal * Math.SQRT2 + straight;
}

function getNeighbors(node, grid) {
  const candidates = [
    { col: node.col + 1, row: node.row, cost: 1 },
    { col: node.col - 1, row: node.row, cost: 1 },
    { col: node.col, row: node.row + 1, cost: 1 },
    { col: node.col, row: node.row - 1, cost: 1 },
    { col: node.col + 1, row: node.row + 1, cost: Math.SQRT2 },
    { col: node.col + 1, row: node.row - 1, cost: Math.SQRT2 },
    { col: node.col - 1, row: node.row + 1, cost: Math.SQRT2 },
    { col: node.col - 1, row: node.row - 1, cost: Math.SQRT2 },
    { col: node.col, row: node.row, cost: 1 },
  ];

  return candidates.filter((cell) => {
    if (!isNavigable(cell.col, cell.row, grid)) {
      return false;
    }

    const deltaCol = cell.col - node.col;
    const deltaRow = cell.row - node.row;
    if (Math.abs(deltaCol) === 1 && Math.abs(deltaRow) === 1) {
      return (
        isNavigable(node.col + deltaCol, node.row, grid) &&
        isNavigable(node.col, node.row + deltaRow, grid)
      );
    }

    return true;
  });
}

export function aStar(start, goal, navigabilityGrid, constraints = []) {
  if (!isNavigable(start.col, start.row, navigabilityGrid) || !isNavigable(goal.col, goal.row, navigabilityGrid)) {
    return null;
  }

  const open = new MinHeap((a, b) => (a.g + a.h) - (b.g + b.h));
  const closed = new Set();
  const bestCost = new Map();
  const maxConstraintTime = constraints.reduce((max, constraint) => Math.max(max, constraint.t), 0);
  const maxTime = Math.max(GRID.WIDTH * GRID.HEIGHT, maxConstraintTime + GRID.WIDTH + GRID.HEIGHT);

  const startNode = {
    col: start.col,
    row: start.row,
    t: 0,
    g: 0,
    h: octileDistance(start, goal),
    parent: null,
  };

  open.push(startNode);
  bestCost.set(stateKey(start.col, start.row, 0), 0);

  while (open.size > 0) {
    const current = open.pop();
    const currentKey = stateKey(current.col, current.row, current.t);
    if (closed.has(currentKey)) {
      continue;
    }
    closed.add(currentKey);

    if (
      current.col === goal.col &&
      current.row === goal.row &&
      current.t >= maxConstraintTime &&
      !isConstrained(current.col, current.row, current.t, constraints)
    ) {
      return reconstructPath(current);
    }

    if (current.t > maxTime) {
      continue;
    }

    for (const neighbor of getNeighbors(current, navigabilityGrid)) {
      const nextT = current.t + 1;
      if (isConstrained(neighbor.col, neighbor.row, nextT, constraints)) {
        continue;
      }
      if (isEdgeConstrained(current.col, current.row, neighbor.col, neighbor.row, nextT, constraints)) {
        continue;
      }

      const nextKey = stateKey(neighbor.col, neighbor.row, nextT);
      const nextG = current.g + neighbor.cost;
      const previousBest = bestCost.get(nextKey);

      if (previousBest !== undefined && previousBest <= nextG) {
        continue;
      }

      bestCost.set(nextKey, nextG);
      open.push({
        col: neighbor.col,
        row: neighbor.row,
        t: nextT,
        g: nextG,
        h: octileDistance(neighbor, goal),
        parent: current,
      });
    }
  }

  return null;
}

export function pathToCells(path) {
  return path.map(({ col, row }) => ({ col, row }));
}

export function cellsToPathLookup(path) {
  return new Set(path.map((cell) => keyCell(cell)));
}

export { MinHeap };
