import { SIMULATION } from '../constants';
import { MinHeap, aStar, pathToCells } from '../utils/pathfinding';

export function getPositionAtTime(path, t) {
  return path[t] ?? path[path.length - 1];
}

export function sumPathLengths(paths) {
  return Object.values(paths).reduce((sum, path) => sum + path.length, 0);
}

export function findFirstConflict(paths) {
  const robotIds = Object.keys(paths);
  const maxT = Math.max(...Object.values(paths).map((path) => path.length), 0);

  for (let t = 0; t < maxT; t += 1) {
    for (let i = 0; i < robotIds.length; i += 1) {
      for (let j = i + 1; j < robotIds.length; j += 1) {
        const robotI = robotIds[i];
        const robotJ = robotIds[j];
        const posI = getPositionAtTime(paths[robotI], t);
        const posJ = getPositionAtTime(paths[robotJ], t);

        if (posI.col === posJ.col && posI.row === posJ.row) {
          return {
            type: 'vertex',
            robot1: Number(robotI),
            robot2: Number(robotJ),
            col: posI.col,
            row: posI.row,
            t,
          };
        }

        if (t > 0) {
          const prevI = getPositionAtTime(paths[robotI], t - 1);
          const prevJ = getPositionAtTime(paths[robotJ], t - 1);
          if (
            prevI.col === posJ.col &&
            prevI.row === posJ.row &&
            prevJ.col === posI.col &&
            prevJ.row === posI.row
          ) {
            return {
              type: 'edge',
              robot1: Number(robotI),
              robot2: Number(robotJ),
              robot1Col: posI.col,
              robot1Row: posI.row,
              robot2Col: posJ.col,
              robot2Row: posJ.row,
              t,
            };
          }
        }
      }
    }
  }

  return null;
}

export function CBS(robots, goals, navigabilityGrid) {
  if (!robots.length) {
    CBS.lastStats = { conflictsResolved: 0, nodesExpanded: 0, longestPath: 0 };
    return {};
  }

  const root = {
    constraints: [],
    paths: {},
    cost: 0,
  };

  for (const robot of robots) {
    const plannedPath = aStar(robot.cell, goals[robot.id], navigabilityGrid, []);
    if (!plannedPath) {
      CBS.lastStats = { conflictsResolved: 0, nodesExpanded: 0, longestPath: 0 };
      return null;
    }
    root.paths[robot.id] = pathToCells(plannedPath);
  }

  root.cost = sumPathLengths(root.paths);
  const open = new MinHeap((a, b) => a.cost - b.cost);
  open.push(root);

  let nodesExpanded = 0;
  let conflictsResolved = 0;
  let longestPath = Math.max(...Object.values(root.paths).map((path) => path.length), 0);

  while (open.size > 0 && nodesExpanded < SIMULATION.MAX_CBS_EXPANSIONS) {
    const node = open.pop();
    nodesExpanded += 1;

    const conflict = findFirstConflict(node.paths);
    if (!conflict) {
      CBS.lastStats = { conflictsResolved, nodesExpanded, longestPath };
      return node.paths;
    }

    conflictsResolved += 1;

    for (const robotId of [conflict.robot1, conflict.robot2]) {
      const robot = robots.find((candidate) => candidate.id === robotId);
      const constraintCell =
        conflict.type === 'edge'
          ? robotId === conflict.robot1
            ? { col: conflict.robot1Col, row: conflict.robot1Row }
            : { col: conflict.robot2Col, row: conflict.robot2Row }
          : { col: conflict.col, row: conflict.row };
      const child = {
        constraints: [
          ...node.constraints,
          { robotId, col: constraintCell.col, row: constraintCell.row, t: conflict.t },
        ],
        paths: { ...node.paths },
        cost: 0,
      };

      const robotConstraints = child.constraints.filter((constraint) => constraint.robotId === robotId);
      const replannedPath = aStar(robot.cell, goals[robotId], navigabilityGrid, robotConstraints);
      if (!replannedPath) {
        continue;
      }

      child.paths[robotId] = pathToCells(replannedPath);
      child.cost = sumPathLengths(child.paths);
      longestPath = Math.max(longestPath, child.paths[robotId].length);
      open.push(child);
    }
  }

  CBS.lastStats = { conflictsResolved, nodesExpanded, longestPath };
  return null;
}

CBS.lastStats = { conflictsResolved: 0, nodesExpanded: 0, longestPath: 0 };
