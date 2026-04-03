import assert from 'node:assert/strict';
import test from 'node:test';

import { deriveRobotLiveStatus, formatCellRef, summarizeRobotDiagnostics } from './robotDiagnostics.js';

function createRobot(overrides = {}) {
  return {
    id: 0,
    state: 'IDLE',
    cell: { col: 0, row: 0 },
    plannedPath: [{ col: 0, row: 0 }],
    assignedTaskId: null,
    task: null,
    goalCell: null,
    blockageReason: '',
    chargingTargetCell: null,
    batteryState: {
      levelPercent: 90,
      charging: false,
    },
    health: {
      status: 'ok',
      blockedTicks: 0,
    },
    ...overrides,
  };
}

test('deriveRobotLiveStatus distinguishes blocked replanning charging faulted and waiting robots', () => {
  const blocked = createRobot({
    state: 'TO_PICKUP',
    assignedTaskId: 'TASK-1',
    goalCell: { col: 7, row: 20 },
    blockageReason: 'no path to pickup',
    health: { status: 'blocked', blockedTicks: 3 },
  });
  const replanning = createRobot({
    state: 'TO_DROPOFF',
    assignedTaskId: 'TASK-2',
    goalCell: { col: 10, row: 12 },
    plannedPath: [{ col: 4, row: 4 }],
    cell: { col: 4, row: 4 },
  });
  const charging = createRobot({
    state: 'TO_CHARGE',
    chargingTargetCell: { col: 12, row: 32 },
    batteryState: { levelPercent: 15, charging: false },
    health: { status: 'low_battery', blockedTicks: 0 },
  });
  const faulted = createRobot({
    state: 'OFFLINE',
    health: { status: 'offline', blockedTicks: 0 },
  });
  const waiting = createRobot({
    state: 'PICKING',
    assignedTaskId: 'TASK-3',
    goalCell: { col: 4, row: 4 },
    cell: { col: 4, row: 4 },
  });

  assert.equal(deriveRobotLiveStatus(blocked), 'blocked');
  assert.equal(deriveRobotLiveStatus(replanning), 'replanning');
  assert.equal(deriveRobotLiveStatus(charging), 'charging');
  assert.equal(deriveRobotLiveStatus(faulted), 'faulted');
  assert.equal(deriveRobotLiveStatus(waiting), 'waiting');
});

test('summarizeRobotDiagnostics counts priority states and sorts spotlight by severity', () => {
  const robots = [
    createRobot({ id: 3 }),
    createRobot({ id: 2, state: 'TO_CHARGE', chargingTargetCell: { col: 12, row: 32 }, health: { status: 'low_battery', blockedTicks: 0 } }),
    createRobot({ id: 1, state: 'TO_PICKUP', assignedTaskId: 'TASK-1', blockageReason: 'stuck in aisle', health: { status: 'blocked', blockedTicks: 4 } }),
    createRobot({ id: 0, state: 'OFFLINE', health: { status: 'offline', blockedTicks: 0 } }),
  ];

  const summary = summarizeRobotDiagnostics(robots);

  assert.deepEqual(summary.counts, {
    faulted: 1,
    blocked: 1,
    replanning: 0,
    charging: 1,
    waiting: 0,
  });
  assert.deepEqual(summary.spotlight.map((robot) => [robot.id, robot.liveStatus]), [
    [0, 'faulted'],
    [1, 'blocked'],
    [2, 'charging'],
  ]);
});

test('formatCellRef renders spreadsheet-style grid coordinates', () => {
  assert.equal(formatCellRef({ col: 0, row: 0 }), 'A1');
  assert.equal(formatCellRef({ col: 27, row: 5 }), 'AB6');
  assert.equal(formatCellRef(null), 'none');
});
