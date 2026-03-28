import { FLEET, REPLENISHMENT } from '../constants';
import { aStar, pathToCells } from '../utils/pathfinding';
import { manhattanDistance, nearestCellFrom } from '../utils/geometry';
import { CBS } from './cbsPlanner';
import { checkReplenishment } from './replenishment';
import { appendEventLog, ensureWaitingEntry, hasOpenTaskFor, nextTaskId, removeWaitingEntry, activeTaskCount } from './stateUtils';

const TASK_PRIORITY = {
  CROSS_DOCK: 0,
  RETRIEVE: 1,
  STORE: 2,
  REPLENISH: 3,
};

function createTaskRecord(state, partialTask) {
  return {
    id: nextTaskId(state),
    assignedRobotId: null,
    status: 'PENDING',
    createdAt: state.currentTick,
    assignedAt: null,
    completedAt: null,
    ...partialTask,
  };
}

function taskAlreadyExists(state, predicate) {
  return hasOpenTaskFor(state.tasks, predicate);
}

function taskExistsForPackage(state, packageId) {
  return taskAlreadyExists(state, (task) => task.packageId === packageId);
}

function taskExistsForOrder(state, orderId) {
  return taskAlreadyExists(state, (task) => task.orderId === orderId);
}

function getTaskPickupCandidates(task) {
  return task.pickupOptions?.length ? task.pickupOptions : [task.pickupCell].filter(Boolean);
}

function getTaskDepositCandidates(task) {
  return task.depositOptions?.length ? task.depositOptions : [task.depositCell].filter(Boolean);
}

function sameCell(a, b) {
  return Boolean(a && b && a.col === b.col && a.row === b.row);
}

function nearestDistance(origin, targets) {
  return Math.min(...targets.map((target) => manhattanDistance(origin, target)));
}

export function nearestRobot(robots, targetCellOrCells) {
  const targets = Array.isArray(targetCellOrCells) ? targetCellOrCells : [targetCellOrCells];
  return robots.reduce((best, robot) =>
    nearestDistance(robot.cell, targets) < nearestDistance(best.cell, targets) ? robot : best,
  );
}

export function generateStoreTasks(state) {
  for (const pkg of state.inboundQueue) {
    if (taskExistsForPackage(state, pkg.id)) {
      continue;
    }

    const targetSlot = state.storageManager.findStorageSlot(pkg.itemType);
    if (!targetSlot) {
      pkg.waitingForSlot = true;
      state.waitingInbound = removeWaitingEntry(state.waitingInbound, pkg, 'id');
      ensureWaitingEntry(state.waitingInbound, pkg, 'id');
      if (!pkg.waitingLogged) {
        appendEventLog(state, {
          level: 'warning',
          category: 'storage',
          message: `Storage full: inbound package ${pkg.id} (${pkg.itemType}) is waiting at the dock`,
        });
        pkg.waitingLogged = true;
      }
      continue;
    }

    pkg.waitingForSlot = false;
    pkg.waitingLogged = false;
    state.waitingInbound = removeWaitingEntry(state.waitingInbound, pkg, 'id');
    state.storageManager.reserveSlot(targetSlot.id, pkg.id);

    state.tasks.push(
      createTaskRecord(state, {
        type: 'STORE',
        packageId: pkg.id,
        itemType: pkg.itemType,
        pickupCell: state.warehouse.docks.inbound,
        depositCell: targetSlot.cell,
        depositOptions: targetSlot.accessCells,
        targetSlotId: targetSlot.id,
      }),
    );
  }
}

export function generateCrossDockTasks(state) {
  for (const order of state.outboundQueue) {
    if (taskExistsForOrder(state, order.id)) {
      continue;
    }

    const inboundPackage = state.inboundQueue.find(
      (pkg) => pkg.itemType === order.itemType && !taskExistsForPackage(state, pkg.id),
    );

    if (!inboundPackage) {
      continue;
    }

    state.tasks.push(
      createTaskRecord(state, {
        type: 'CROSS_DOCK',
        orderId: order.id,
        packageId: inboundPackage.id,
        itemType: order.itemType,
        pickupCell: state.warehouse.docks.inbound,
        depositCell: state.warehouse.docks.outbound,
      }),
    );
  }
}

export function generateRetrieveTasks(state) {
  for (const order of state.outboundQueue) {
    if (taskExistsForOrder(state, order.id)) {
      continue;
    }

    const sourceSlot = state.storageManager.findItemSlot(order.itemType);
    if (!sourceSlot) {
      order.waitingForStock = true;
      state.waitingOutbound = removeWaitingEntry(state.waitingOutbound, order, 'id');
      ensureWaitingEntry(state.waitingOutbound, order, 'id');
      if (!order.waitingLogged) {
        appendEventLog(state, {
          level: 'error',
          category: 'orders',
          message: `Rack ${order.itemType} empty: outbound order ${order.id} queued`,
        });
        order.waitingLogged = true;
      }
      continue;
    }

    order.waitingForStock = false;
    order.waitingLogged = false;
    state.waitingOutbound = removeWaitingEntry(state.waitingOutbound, order, 'id');
    state.storageManager.reserveSlot(sourceSlot.id, null);

    state.tasks.push(
      createTaskRecord(state, {
        type: 'RETRIEVE',
        orderId: order.id,
        itemType: order.itemType,
        packageId: sourceSlot.packageId,
        pickupCell: sourceSlot.cell,
        pickupOptions: sourceSlot.accessCells,
        depositCell: state.warehouse.docks.outbound,
        sourceSlotId: sourceSlot.id,
      }),
    );
  }
}

function assignTaskToRobot(state, task, robot) {
  if (task.pickupOptions?.length) {
    task.pickupCell = nearestCellFrom(robot.cell, task.pickupOptions);
  }
  if (task.depositOptions?.length) {
    task.depositCell = nearestCellFrom(task.pickupCell ?? robot.cell, task.depositOptions);
  }
  task.assignedRobotId = robot.id;
  task.assignedAt = state.currentTick;
  task.status = 'ASSIGNED';
  robot.task = task;
  robot.state = 'MOVING_TO_PICKUP';
  robot.path = [];
  robot.moveTimer = 0;
}

function clearParkingTask(robot) {
  if (robot.task?.type !== 'PARK') {
    return;
  }

  robot.task = null;
  robot.state = 'IDLE';
  robot.path = [];
  robot.plannedPath = [];
  robot.moveTimer = 0;
}

function isParkingSpotReserved(state, candidate, robotId) {
  return state.robots.some((robot) => {
    if (robot.id === robotId) {
      return false;
    }

    if (sameCell(robot.cell, candidate)) {
      return true;
    }

    return robot.task?.type === 'PARK' && sameCell(robot.task.pickupCell, candidate);
  });
}

function parkIdleRobots(state) {
  const idleRobots = state.robots.filter((robot) => robot.state === 'IDLE' && !robot.task);
  if (!idleRobots.length) {
    return false;
  }

  let parkedAny = false;

  for (const robot of idleRobots) {
    if (state.warehouse.parkingSpots.some((spot) => sameCell(spot, robot.cell))) {
      continue;
    }

    const availableSpots = state.warehouse.parkingSpots.filter((spot) => !isParkingSpotReserved(state, spot, robot.id));
    if (!availableSpots.length) {
      continue;
    }

    const parkingSpot = nearestCellFrom(robot.cell, availableSpots);
    robot.task = {
      id: `park_${robot.id}_${state.currentTick}`,
      type: 'PARK',
      assignedRobotId: robot.id,
      status: 'ASSIGNED',
      createdAt: state.currentTick,
      assignedAt: state.currentTick,
      pickupCell: parkingSpot,
      completedAt: null,
    };
    robot.state = 'MOVING_TO_PICKUP';
    robot.path = [];
    robot.plannedPath = [];
    robot.moveTimer = 0;
    parkedAny = true;
  }

  return parkedAny;
}

function getGoalForRobot(robot) {
  if (!robot.task) {
    return null;
  }
  if (robot.state === 'MOVING_TO_DEPOSIT') {
    return robot.task.depositCell;
  }
  return robot.task.pickupCell;
}

export function replanAllRobots(state) {
  const activeRobots = state.robots.filter((robot) => robot.task);
  if (activeRobots.length === 0) {
    state.needsReplan = false;
    return;
  }

  const goals = Object.fromEntries(
    activeRobots.map((robot) => [
      robot.id,
      robot.state === 'PICKING' || robot.state === 'DEPOSITING' ? robot.cell : getGoalForRobot(robot),
    ]),
  );

  let plannedPaths = null;
  if (activeRobots.length === 1) {
    const robot = activeRobots[0];
    const path = aStar(robot.cell, goals[robot.id], state.warehouse.navigabilityGrid, []);
    plannedPaths = path ? { [robot.id]: pathToCells(path) } : null;
  } else {
    plannedPaths = CBS(
      activeRobots.map((robot) => ({ id: robot.id, cell: robot.cell })),
      goals,
      state.warehouse.navigabilityGrid,
    );
  }

  if (!plannedPaths) {
    appendEventLog(state, {
      level: 'error',
      category: 'planner',
      message: 'CBS could not find a conflict-free plan for the active robots',
    });
    state.needsReplan = false;
    return;
  }

  for (const robot of activeRobots) {
    const path = plannedPaths[robot.id] ?? [robot.cell];
    robot.plannedPath = path;
    if (robot.state === 'PICKING' || robot.state === 'DEPOSITING') {
      robot.path = [];
      continue;
    }
    robot.path = path.slice(1);
  }

  state.metrics.totalReplans += 1;
  state.metrics.cbsConflictsResolved += CBS.lastStats.conflictsResolved;
  state.metrics.cbsNodesExpandedTotal += CBS.lastStats.nodesExpanded;
  state.metrics.cbsNodesExpandedSamples += 1;
  state.metrics.avgNodesExpanded =
    state.metrics.cbsNodesExpandedTotal / Math.max(1, state.metrics.cbsNodesExpandedSamples);
  state.metrics.longestPath = Math.max(state.metrics.longestPath, CBS.lastStats.longestPath);
  state.needsReplan = false;
}

export function fleetManagerTick(state) {
  if (activeTaskCount(state.tasks) < FLEET.MAX_TASKS_IN_FLIGHT) {
    generateCrossDockTasks(state);
    generateRetrieveTasks(state);
    generateStoreTasks(state);
  }

  const pendingOperationalTasks = state.tasks.some((task) => task.status === 'PENDING');
  if (pendingOperationalTasks) {
    for (const robot of state.robots) {
      clearParkingTask(robot);
    }
  }

  if (state.currentTick % REPLENISHMENT.CHECK_INTERVAL_TICKS === 0 || state.needsReplenishmentCheck) {
    checkReplenishment(state);
    state.needsReplenishmentCheck = false;
  }

  const idleRobots = state.robots.filter((robot) => robot.state === 'IDLE' && !robot.task);
  if (idleRobots.length > 0) {
    const pendingTasks = [...state.tasks]
      .filter((task) => task.status === 'PENDING')
      .sort((a, b) => TASK_PRIORITY[a.type] - TASK_PRIORITY[b.type] || a.createdAt - b.createdAt);

    const assignedRobotIds = new Set();
    let assignmentsChanged = false;

    for (const task of pendingTasks) {
      const availableRobots = idleRobots.filter((robot) => !assignedRobotIds.has(robot.id));
      if (!availableRobots.length) {
        break;
      }
      const robot = nearestRobot(availableRobots, getTaskPickupCandidates(task));
      assignTaskToRobot(state, task, robot);
      assignedRobotIds.add(robot.id);
      assignmentsChanged = true;
    }

    if (assignmentsChanged) {
      state.needsReplan = true;
    }
  }

  if (!state.tasks.some((task) => task.status === 'PENDING')) {
    if (parkIdleRobots(state)) {
      state.needsReplan = true;
    }
  }

  if (state.needsReplan) {
    replanAllRobots(state);
  }
}
