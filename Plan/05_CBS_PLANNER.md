# Conflict-Based Search (CBS) Planner

## Overview

CBS is a two-level multi-agent pathfinding algorithm that finds optimal, collision-free paths for all robots simultaneously. It is the most technically significant component of this project.

Reference: Sharon et al., "Conflict-Based Search for Optimal Multi-Agent Pathfinding" (AAAI 2012).

---

## Key Concepts

### Time-expanded grid
Paths are planned in space AND time. A robot's position is described as (col, row, timestep). Two robots conflict if they occupy the same (col, row) at the same timestep, or if they swap positions between consecutive timesteps (swap conflict).

### Constraint
A constraint forbids a specific robot from being at a specific cell at a specific timestep:
```javascript
{ robotId: 0, col: 5, row: 3, t: 12 }
```

### CBS node
A node in the CBS search tree:
```javascript
{
  constraints: [ ...Constraint ],   // all constraints active in this node
  paths: { 0: [...], 1: [...], 2: [...] }, // one path per robot
  cost: 45,                         // sum of all path lengths
}
```

---

## Algorithm

### High-level search (CBS tree)

```javascript
function CBS(robots, goals, grid) {
  // 1. Root node — no constraints, each robot plans independently
  const root = {
    constraints: [],
    paths: {},
    cost: 0,
  };

  for (const robot of robots) {
    root.paths[robot.id] = aStar(robot.cell, goals[robot.id], grid, []);
    if (!root.paths[robot.id]) return null; // no path exists
  }
  root.cost = sumPathLengths(root.paths);

  // 2. Priority queue (min-heap by cost)
  const open = new MinHeap();
  open.push(root);

  while (!open.isEmpty()) {
    const node = open.pop();

    // 3. Find first conflict among all robot paths
    const conflict = findFirstConflict(node.paths);

    // 4. No conflict — solution found
    if (!conflict) return node.paths;

    // 5. Branch on conflict — two child nodes
    for (const robotId of [conflict.robot1, conflict.robot2]) {
      const child = {
        constraints: [
          ...node.constraints,
          { robotId, col: conflict.col, row: conflict.row, t: conflict.t }
        ],
        paths: { ...node.paths },
        cost: 0,
      };

      // 6. Replan only the constrained robot
      child.paths[robotId] = aStar(
        robots[robotId].cell,
        goals[robotId],
        grid,
        child.constraints.filter(c => c.robotId === robotId)
      );

      if (child.paths[robotId]) {
        child.cost = sumPathLengths(child.paths);
        open.push(child);
      }
    }
  }

  return null; // no solution (should not happen in a well-formed warehouse)
}
```

### Low-level planner (time-expanded A*)

```javascript
function aStar(start, goal, grid, constraints) {
  // State: { col, row, t }
  // Heuristic: Manhattan distance to goal (admissible)
  // Constraint check: reject any state (col, row, t) that appears in constraints
  // Also reject swap conflicts: if robot was at A at t-1 and plans to go to B at t,
  //   check no other robot was at B at t-1 and plans to go to A at t

  const open = new MinHeap();
  const closed = new Set();

  open.push({ col: start.col, row: start.row, t: 0, g: 0,
               h: manhattan(start, goal), path: [start] });

  while (!open.isEmpty()) {
    const current = open.pop();
    const key = `${current.col},${current.row},${current.t}`;

    if (closed.has(key)) continue;
    closed.add(key);

    if (current.col === goal.col && current.row === goal.row) {
      return current.path; // found
    }

    // Expand neighbors (4-directional + wait in place)
    const neighbors = getNeighbors(current, grid);
    neighbors.push({ col: current.col, row: current.row }); // wait action

    for (const next of neighbors) {
      const nextT = current.t + 1;
      if (isConstrained(next.col, next.row, nextT, constraints)) continue;
      if (isSwapConflict(current, next, nextT, constraints)) continue;

      open.push({
        col: next.col, row: next.row, t: nextT,
        g: current.g + 1,
        h: manhattan(next, goal),
        path: [...current.path, { col: next.col, row: next.row, t: nextT }]
      });
    }
  }

  return null; // no path (robot may need to wait)
}
```

### Conflict detection

```javascript
function findFirstConflict(paths) {
  const maxT = Math.max(...Object.values(paths).map(p => p.length));

  for (let t = 0; t < maxT; t++) {
    const robotIds = Object.keys(paths);

    // Vertex conflict: two robots at same cell at same time
    for (let i = 0; i < robotIds.length; i++) {
      for (let j = i + 1; j < robotIds.length; j++) {
        const posI = getPos(paths[robotIds[i]], t);
        const posJ = getPos(paths[robotIds[j]], t);
        if (posI.col === posJ.col && posI.row === posJ.row) {
          return {
            type: 'vertex',
            robot1: robotIds[i],
            robot2: robotIds[j],
            col: posI.col, row: posI.row, t
          };
        }
      }
    }

    // Edge conflict: two robots swap positions
    if (t > 0) {
      for (let i = 0; i < robotIds.length; i++) {
        for (let j = i + 1; j < robotIds.length; j++) {
          const prevI = getPos(paths[robotIds[i]], t - 1);
          const currI = getPos(paths[robotIds[i]], t);
          const prevJ = getPos(paths[robotIds[j]], t - 1);
          const currJ = getPos(paths[robotIds[j]], t);

          if (prevI.col === currJ.col && prevI.row === currJ.row &&
              prevJ.col === currI.col && prevJ.row === currI.row) {
            return {
              type: 'edge',
              robot1: robotIds[i],
              robot2: robotIds[j],
              col: currI.col, row: currI.row, t
            };
          }
        }
      }
    }
  }

  return null; // no conflicts
}

// Helper: get robot position at time t (stay at last position if path ended)
function getPos(path, t) {
  return t < path.length ? path[t] : path[path.length - 1];
}
```

---

## Performance Notes

For 3 robots in a 32x24 grid, CBS typically resolves in under 5ms per replan. This is fast enough to run synchronously during the simulation tick without impacting frame rate.

If performance degrades (e.g. many simultaneous conflicts in a congested warehouse):
- Add a CBS iteration limit (max 100 nodes expanded) and fall back to prioritized planning
- Use focal search variant (suboptimal but faster)

For this project with 3 robots, the basic CBS implementation is sufficient.

---

## When CBS Is Called

CBS is called by the fleet manager whenever robot paths need to be computed or recomputed:
- A new robot is assigned a task
- A robot completes a task (remove it from the active set, replan remaining)
- A robot detects its next cell is occupied (conflict at execution time — should not happen with correct CBS but handle defensively)

CBS takes as input:
- Current cell of each active robot
- Goal cell of each active robot (next waypoint in their task)
- The navigability grid
- No constraints initially (CBS generates its own)

CBS outputs:
- One path per robot (sequence of cells from current to goal)
- Robots follow their assigned path step by step

---

## Path Following

Robots follow their CBS-assigned path at a fixed speed of 1 cell per N ticks (N = configurable, default 5 ticks per cell = 0.5 simulated seconds per cell at 10 ticks/sec).

At each tick, a robot checks if it is time to move to the next cell in its path. If yes, it moves. If its path is exhausted, it has reached its waypoint and transitions state.

Robots do NOT continuously recheck their path for conflicts during execution. CBS guarantees conflict-free paths at planning time. If a conflict occurs at runtime (should not happen), log an error and trigger an emergency replan.
