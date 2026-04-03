const STATUS_PRIORITY = {
  faulted: 0,
  blocked: 1,
  replanning: 2,
  charging: 3,
  waiting: 4,
  moving: 5,
  idle: 6,
};

export function cellsEqual(a, b) {
  if (!a || !b) {
    return false;
  }
  return a.col === b.col && a.row === b.row;
}

function hasCollapsedPath(robot) {
  return (robot.plannedPath?.length ?? 0) <= 1;
}

export function deriveRobotLiveStatus(robot) {
  const state = robot.state ?? 'IDLE';
  const healthStatus = robot.health?.status ?? 'ok';
  const blockedTicks = robot.health?.blockedTicks ?? 0;
  const blockageReason = robot.blockageReason ?? '';
  const atGoal = cellsEqual(robot.cell, robot.goalCell);

  if (state === 'OFFLINE' || state === 'MAINTENANCE' || ['offline', 'maintenance', 'stuck', 'degraded'].includes(healthStatus)) {
    return 'faulted';
  }

  if (
    state === 'TO_CHARGE'
    || state === 'CHARGING'
    || robot.batteryState?.charging
    || healthStatus === 'charging'
    || healthStatus === 'low_battery'
  ) {
    return 'charging';
  }

  if (healthStatus === 'blocked' || blockedTicks > 0 || blockageReason) {
    return 'blocked';
  }

  if ((state === 'TO_PICKUP' || state === 'TO_DROPOFF') && robot.goalCell && !atGoal && hasCollapsedPath(robot)) {
    return 'replanning';
  }

  if (state === 'PICKING' || state === 'DROPPING' || (robot.assignedTaskId && robot.goalCell && atGoal)) {
    return 'waiting';
  }

  if (state === 'TO_PICKUP' || state === 'TO_DROPOFF' || (robot.plannedPath?.length ?? 0) > 1) {
    return 'moving';
  }

  return 'idle';
}

export function formatCellRef(cell) {
  if (!cell) {
    return 'none';
  }

  let value = cell.col + 1;
  let label = '';
  while (value > 0) {
    const remainder = (value - 1) % 26;
    label = String.fromCharCode(65 + remainder) + label;
    value = Math.floor((value - 1) / 26);
  }
  return `${label}${cell.row + 1}`;
}

export function summarizeRobotDiagnostics(robots = []) {
  const counts = {
    faulted: 0,
    blocked: 0,
    replanning: 0,
    charging: 0,
    waiting: 0,
  };

  const annotated = robots.map((robot) => {
    const liveStatus = deriveRobotLiveStatus(robot);
    if (liveStatus in counts) {
      counts[liveStatus] += 1;
    }
    return { ...robot, liveStatus };
  });

  const spotlight = annotated
    .filter((robot) =>
      robot.liveStatus !== 'idle'
      || Boolean(robot.assignedTaskId)
      || Boolean(robot.blockageReason)
      || (robot.health?.status ?? 'ok') !== 'ok')
    .sort((left, right) => {
      const priorityDelta = (STATUS_PRIORITY[left.liveStatus] ?? 99) - (STATUS_PRIORITY[right.liveStatus] ?? 99);
      if (priorityDelta !== 0) {
        return priorityDelta;
      }
      return left.id - right.id;
    });

  return {
    counts,
    spotlight,
  };
}
