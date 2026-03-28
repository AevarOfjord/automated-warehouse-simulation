import { EVENTS, ROBOT } from '../constants';
import { cellToPixel, clamp, lerpPoint, nearestCellFrom } from '../utils/geometry';
import { appendEventLog } from './stateUtils';

export function createRobot(id, startCell, color) {
  return {
    id,
    color,
    state: 'IDLE',
    cell: { ...startCell },
    homeCell: { ...startCell },
    path: [],
    plannedPath: [],
    task: null,
    carryingPackage: null,
    actionTimer: 0,
    moveTimer: 0,
    totalDistanceTraveled: 0,
    tasksCompleted: 0,
    busyTicks: 0,
    pixelPos: cellToPixel(startCell.col, startCell.row),
    targetPixelPos: cellToPixel(startCell.col, startCell.row),
  };
}

function removeInboundPackage(state, packageId) {
  state.inboundQueue = state.inboundQueue.filter((pkg) => pkg.id !== packageId);
  state.waitingInbound = state.waitingInbound.filter((pkg) => pkg.id !== packageId);
}

function removeOutboundOrder(state, orderId) {
  state.outboundQueue = state.outboundQueue.filter((order) => order.id !== orderId);
  state.waitingOutbound = state.waitingOutbound.filter((order) => order.id !== orderId);
}

function claimPackage(robot, state) {
  const task = robot.task;
  if (!task) {
    return null;
  }

  if (task.type === 'STORE' || task.type === 'CROSS_DOCK') {
    removeInboundPackage(state, task.packageId);
    const packageRecord = state.packages[task.packageId];
    packageRecord.location = 'robot';
    packageRecord.robotId = robot.id;
    return packageRecord;
  }

  if (task.type === 'RETRIEVE' || task.type === 'REPLENISH') {
    state.storageManager.clearSlot(task.sourceSlotId);
    const packageRecord = state.packages[task.packageId];
    packageRecord.location = 'robot';
    packageRecord.robotId = robot.id;
    return packageRecord;
  }

  return null;
}

function completeTask(robot, state) {
  const task = robot.task;
  if (!task || !robot.carryingPackage) {
    return;
  }

  if (task.type === 'STORE' || task.type === 'REPLENISH') {
    state.storageManager.fillSlot(task.targetSlotId, robot.carryingPackage);
    const targetSlot = state.storageManager.getSlot(task.targetSlotId);
    robot.carryingPackage.location = targetSlot.rackId.startsWith('BUF') ? 'buffer' : 'rack';
    robot.carryingPackage.slotId = task.targetSlotId;
    robot.carryingPackage.robotId = null;
  }

  if (task.type === 'RETRIEVE' || task.type === 'CROSS_DOCK') {
    removeOutboundOrder(state, task.orderId);
    state.metrics.outboundCompleted += 1;
    state.metrics.totalThroughput += 1;
    state.metrics.completedOutboundTicks.push(state.currentTick);
    delete state.packages[task.packageId];
  }

  if (task.type === 'REPLENISH') {
    state.metrics.replenishmentsCompleted += 1;
  }

  task.status = 'COMPLETE';
  task.completedAt = state.currentTick;
  robot.tasksCompleted += 1;

  if (task.type === 'STORE') {
    appendEventLog(state, {
      level: 'success',
      category: 'task',
      message: `R${robot.id} stored Item ${task.itemType} (${task.packageId}) at ${task.targetSlotId}`,
    });
  }
  if (task.type === 'RETRIEVE') {
    appendEventLog(state, {
      level: 'success',
      category: 'task',
      message: `R${robot.id} retrieved Item ${task.itemType} (${task.packageId}) from ${task.sourceSlotId} to outbound dock`,
    });
  }
  if (task.type === 'CROSS_DOCK') {
    appendEventLog(state, {
      level: 'success',
      category: 'task',
      message: `R${robot.id} cross-docked Item ${task.itemType} (${task.packageId}) from inbound to outbound`,
    });
  }
  if (task.type === 'REPLENISH') {
    appendEventLog(state, {
      level: 'warning',
      category: 'replenishment',
      message: `R${robot.id} replenished Item ${task.itemType} (${task.packageId}) from ${task.sourceSlotId} to ${task.targetSlotId}`,
    });
  }

  state.needsReplenishmentCheck = true;
  state.needsAssignment = true;
}

function advanceAlongPath(robot, state) {
  robot.moveTimer += 1;
  if (robot.moveTimer >= ROBOT.TICKS_PER_CELL) {
    robot.moveTimer = 0;
    const nextCell = robot.path.shift();
    if (nextCell) {
      robot.cell = { ...nextCell };
      robot.totalDistanceTraveled += 1;
      state.metrics.totalRobotDistance += 1;
      robot.targetPixelPos = cellToPixel(nextCell.col, nextCell.row);
    }
  }
}

export function updateRobotAnimation(robot, tickFraction = 0) {
  const isMoving = (robot.state === 'MOVING_TO_PICKUP' || robot.state === 'MOVING_TO_DEPOSIT') && robot.path.length > 0;

  if (!isMoving) {
    const restingPixel = cellToPixel(robot.cell.col, robot.cell.row);
    robot.pixelPos = restingPixel;
    robot.targetPixelPos = restingPixel;
    return;
  }

  const startPixel = cellToPixel(robot.cell.col, robot.cell.row);
  const nextCell = robot.path[0];
  const endPixel = cellToPixel(nextCell.col, nextCell.row);
  const progress = clamp((robot.moveTimer + tickFraction) / ROBOT.TICKS_PER_CELL, 0, 1);

  robot.pixelPos = lerpPoint(startPixel, endPixel, progress);
  robot.targetPixelPos = endPixel;
}

export function robotTick(robot, state) {
  if (robot.state !== 'IDLE') {
    robot.busyTicks += 1;
  }

  switch (robot.state) {
    case 'IDLE':
      break;

    case 'MOVING_TO_PICKUP':
      if (robot.path.length === 0) {
        if (robot.task?.type === 'PARK') {
          robot.task = null;
          robot.state = 'IDLE';
          robot.plannedPath = [];
          break;
        }
        robot.state = 'PICKING';
        robot.actionTimer = EVENTS.PICKUP_DURATION_TICKS;
      } else {
        advanceAlongPath(robot, state);
      }
      break;

    case 'PICKING':
      robot.actionTimer -= 1;
      if (robot.actionTimer <= 0) {
        robot.carryingPackage = claimPackage(robot, state);
        if (robot.task?.depositOptions?.length) {
          robot.task.depositCell = nearestCellFrom(robot.cell, robot.task.depositOptions);
        }
        robot.state = 'MOVING_TO_DEPOSIT';
        state.needsReplan = true;
      }
      break;

    case 'MOVING_TO_DEPOSIT':
      if (robot.path.length === 0) {
        robot.state = 'DEPOSITING';
        robot.actionTimer = EVENTS.DEPOSIT_DURATION_TICKS;
      } else {
        advanceAlongPath(robot, state);
      }
      break;

    case 'DEPOSITING':
      robot.actionTimer -= 1;
      if (robot.actionTimer <= 0) {
        completeTask(robot, state);
        robot.carryingPackage = null;
        robot.task = null;
        robot.state = 'IDLE';
        robot.path = [];
        robot.plannedPath = [];
        state.needsReplan = true;
      }
      break;

    default:
      break;
  }
}
