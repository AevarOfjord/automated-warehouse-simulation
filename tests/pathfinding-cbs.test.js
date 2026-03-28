import { describe, expect, it } from 'vitest';
import { aStar, pathToCells } from '../src/utils/pathfinding';
import { CBS, findFirstConflict } from '../src/simulation/cbsPlanner';

function buildGrid(width, height, blocked = []) {
  const blockedSet = new Set(blocked.map(([col, row]) => `${col},${row}`));
  return Array.from({ length: height }, (_, row) =>
    Array.from({ length: width }, (_, col) => !blockedSet.has(`${col},${row}`)),
  );
}

describe('aStar', () => {
  it('routes around walls and respects constraints', () => {
    const grid = buildGrid(5, 5, [
      [2, 1],
      [2, 2],
      [2, 3],
    ]);
    const path = aStar({ col: 0, row: 2 }, { col: 4, row: 2 }, grid, [{ col: 1, row: 2, t: 1 }]);

    expect(path).not.toBeNull();
    expect(path.at(-1)).toMatchObject({ col: 4, row: 2 });
    expect(path.some((cell) => cell.col === 1 && cell.row === 2 && cell.t === 1)).toBe(false);
  });

  it('does not cut diagonally through blocked corners', () => {
    const grid = buildGrid(3, 3, [
      [1, 0],
      [0, 1],
    ]);
    const path = aStar({ col: 0, row: 0 }, { col: 1, row: 1 }, grid, []);

    expect(path).toBeNull();
  });
});

describe('CBS', () => {
  it('resolves swap conflicts for two robots', () => {
    const grid = buildGrid(5, 5);
    const robots = [
      { id: 0, cell: { col: 1, row: 2 } },
      { id: 1, cell: { col: 3, row: 2 } },
    ];
    const goals = {
      0: { col: 3, row: 2 },
      1: { col: 1, row: 2 },
    };

    const plannedPaths = CBS(robots, goals, grid);

    expect(plannedPaths).not.toBeNull();
    expect(findFirstConflict(plannedPaths)).toBeNull();
    expect(plannedPaths[0].at(-1)).toEqual({ col: 3, row: 2 });
    expect(plannedPaths[1].at(-1)).toEqual({ col: 1, row: 2 });
  });

  it('detects and avoids diagonal crossing conflicts', () => {
    const crossingPaths = {
      0: [
        { col: 0, row: 0 },
        { col: 1, row: 1 },
      ],
      1: [
        { col: 1, row: 0 },
        { col: 0, row: 1 },
      ],
    };

    expect(findFirstConflict(crossingPaths)).toMatchObject({
      type: 'edge',
      robot1: 0,
      robot2: 1,
      t: 1,
    });

    const grid = buildGrid(3, 3);
    const robots = [
      { id: 0, cell: { col: 0, row: 0 } },
      { id: 1, cell: { col: 1, row: 0 } },
    ];
    const goals = {
      0: { col: 1, row: 1 },
      1: { col: 0, row: 1 },
    };

    const plannedPaths = CBS(robots, goals, grid);

    expect(plannedPaths).not.toBeNull();
    expect(findFirstConflict(plannedPaths)).toBeNull();
  });
});
