// Which way packages travel over the belts, so the map can move them along the belt cells.

function cellKey(cell) {
  return `${cell.col},${cell.row}`;
}

function addEdge(edges, from, to) {
  if (!from || !to) {
    return;
  }
  const key = cellKey(from);
  edges.set(key, [...(edges.get(key) ?? []), to]);
}

function buildEdges(warehouse) {
  const edges = new Map();
  for (const conveyor of warehouse.conveyors ?? []) {
    const cells = conveyor.cells ?? [];
    if (conveyor.type === 'loop') {
      cells.forEach((cell, index) => addEdge(edges, cell, cells[(index + 1) % cells.length]));
    } else if (conveyor.type === 'straight') {
      // Listed from the loop outwards, so packages travel towards the first cell.
      cells.forEach((cell, index) => addEdge(edges, cell, cells[index - 1] ?? conveyor.loopEntryCell));
    } else {
      // This belt has no loops, so there is one way between any two cells and its order does not matter.
      for (const from of [...(conveyor.placementCells ?? []), ...cells]) {
        for (const to of cells) {
          if (Math.abs(from.col - to.col) + Math.abs(from.row - to.row) === 1) {
            addEdge(edges, from, to);
          }
        }
      }
    }
  }
  for (const bin of warehouse.bins ?? []) {
    const cells = [bin.conveyorFace, ...(bin.cells ?? [])];
    cells.forEach((cell, index) => addEdge(edges, cell, cells[index + 1]));
  }
  return edges;
}

const edgesByWarehouse = new WeakMap();

/** Cells to pass after `from` to reach `to` along the belts, or just `to` when no belt joins them. */
export function beltRoute(warehouse, from, to) {
  if (!warehouse || !from) {
    return [to];
  }
  if (!edgesByWarehouse.has(warehouse)) {
    edgesByWarehouse.set(warehouse, buildEdges(warehouse));
  }
  const edges = edgesByWarehouse.get(warehouse);
  const goal = cellKey(to);
  const seen = new Set([cellKey(from)]);
  let paths = [[from]];
  while (paths.length) {
    const longer = [];
    for (const path of paths) {
      for (const next of edges.get(cellKey(path[path.length - 1])) ?? []) {
        const key = cellKey(next);
        if (key === goal) {
          return [...path.slice(1), next];
        }
        if (!seen.has(key)) {
          seen.add(key);
          longer.push([...path, next]);
        }
      }
    }
    paths = longer;
  }
  return [to];
}
