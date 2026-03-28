import { REPLENISHMENT } from '../constants';
import { appendEventLog, nextTaskId } from './stateUtils';

export function replenishTaskExistsFor(rackId, tasks) {
  return tasks.some(
    (task) => task.type === 'REPLENISH' && task.status !== 'COMPLETE' && task.targetRackId === rackId,
  );
}

export function checkReplenishment(state) {
  const activeReplenishments = state.tasks.filter(
    (task) => task.type === 'REPLENISH' && task.status !== 'COMPLETE',
  ).length;

  if (activeReplenishments >= REPLENISHMENT.MAX_SIMULTANEOUS_REPLENISH) {
    return [];
  }

  const createdTasks = [];
  const candidateRacks = [...state.primaryRacks]
    .filter((rack) => {
      if (replenishTaskExistsFor(rack.id, state.tasks)) {
        return false;
      }

      const bufferSlot = state.storageManager.findBufferItem(rack.itemType);
      if (!bufferSlot) {
        return false;
      }

      const targetSlot = state.storageManager.findEmptySlotInRack(rack.id);
      if (!targetSlot) {
        return false;
      }

      return true;
    })
    .sort((a, b) => a.stockLevel - b.stockLevel || a.index - b.index);

  for (const rack of candidateRacks) {
    const bufferSlot = state.storageManager.findBufferItem(rack.itemType);
    const targetSlot = state.storageManager.findEmptySlotInRack(rack.id);

    const idleRobots = state.robots.filter((robot) => robot.state === 'IDLE' && !robot.task);
    const assignedTasks = state.tasks.filter((task) => task.status === 'ASSIGNED');
    const onlyOutboundTasks =
      assignedTasks.length > 0 &&
      assignedTasks.every((task) => task.type === 'RETRIEVE' || task.type === 'CROSS_DOCK');

    if (idleRobots.length === 0 && !onlyOutboundTasks) {
      continue;
    }

    state.storageManager.reserveSlot(bufferSlot.id, null);
    state.storageManager.reserveSlot(targetSlot.id, bufferSlot.packageId);

    const task = {
      id: nextTaskId(state),
      type: 'REPLENISH',
      itemType: rack.itemType,
      packageId: bufferSlot.packageId,
      pickupCell: bufferSlot.cell,
      pickupOptions: bufferSlot.accessCells,
      depositCell: targetSlot.cell,
      depositOptions: targetSlot.accessCells,
      sourceSlotId: bufferSlot.id,
      targetSlotId: targetSlot.id,
      targetRackId: rack.id,
      assignedRobotId: null,
      status: 'PENDING',
      createdAt: state.currentTick,
      assignedAt: null,
      completedAt: null,
    };

    state.tasks.push(task);
    createdTasks.push(task);
    appendEventLog(state, {
      level: rack.stockLevel <= REPLENISHMENT.THRESHOLD ? 'warning' : 'info',
      category: 'replenishment',
      message:
        rack.stockLevel <= REPLENISHMENT.THRESHOLD
          ? `Replenishment triggered: Item ${rack.itemType} (rack ${rack.id} at ${rack.stockLevel}/5)`
          : `Buffer return triggered: Item ${rack.itemType} moved from buffer back to rack ${rack.id}`,
    });

    if (createdTasks.length + activeReplenishments >= REPLENISHMENT.MAX_SIMULTANEOUS_REPLENISH) {
      break;
    }
  }

  return createdTasks;
}
