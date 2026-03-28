import { describe, expect, it } from 'vitest';
import { initSimulationState } from '../src/simulation/simulationEngine';
import { fleetManagerTick, replanAllRobots } from '../src/simulation/fleetManager';

describe('fleet manager', () => {
  it('prefers cross-dock when an outbound order matches an inbound package', () => {
    const state = initSimulationState();
    const inboundPackage = state.inboundQueue[0];

    state.inboundQueue = [inboundPackage];
    state.outboundQueue = [
      {
        id: 'ord_crossdock',
        itemType: inboundPackage.itemType,
        createdAt: state.currentTick,
        waitingForStock: false,
        waitingLogged: false,
      },
    ];
    state.tasks = [];

    fleetManagerTick(state);

    const crossDockTask = state.tasks.find((task) => task.type === 'CROSS_DOCK');
    expect(crossDockTask).toBeTruthy();
    expect(crossDockTask.packageId).toBe(inboundPackage.id);
    expect(crossDockTask.orderId).toBe('ord_crossdock');
    expect(state.tasks.some((task) => task.type === 'STORE' && task.packageId === inboundPackage.id)).toBe(false);
    expect(state.tasks.some((task) => task.type === 'RETRIEVE' && task.orderId === 'ord_crossdock')).toBe(false);
  });

  it('sends idle robots to parking spots when no work is pending', () => {
    const state = initSimulationState();
    state.inboundQueue = [];
    state.outboundQueue = [];
    state.tasks = [];

    const displacedRobot = state.robots[0];
    displacedRobot.cell = { col: 16, row: 9 };
    displacedRobot.state = 'IDLE';
    displacedRobot.task = null;

    fleetManagerTick(state);

    expect(displacedRobot.task?.type).toBe('PARK');
    expect(state.warehouse.parkingSpots).toContainEqual(displacedRobot.task.pickupCell);
  });

  it('falls back to a safety hold when planning cannot find a route', () => {
    const state = initSimulationState();
    state.inboundQueue = [];
    state.outboundQueue = [];
    state.tasks = [];

    const blockedGrid = Array.from({ length: state.warehouse.height }, (_, row) =>
      Array.from({ length: state.warehouse.width }, (_, col) => false),
    );

    const robotA = state.robots[0];
    const robotB = state.robots[1];

    blockedGrid[robotA.cell.row][robotA.cell.col] = true;
    blockedGrid[robotB.cell.row][robotB.cell.col] = true;

    state.warehouse.navigabilityGrid = blockedGrid;

    robotA.task = {
      id: 'task_a',
      type: 'STORE',
      pickupCell: { col: 10, row: 10 },
      assignedRobotId: robotA.id,
      status: 'ASSIGNED',
    };
    robotA.state = 'MOVING_TO_PICKUP';

    robotB.task = {
      id: 'task_b',
      type: 'RETRIEVE',
      pickupCell: { col: 12, row: 12 },
      assignedRobotId: robotB.id,
      status: 'ASSIGNED',
    };
    robotB.state = 'MOVING_TO_PICKUP';

    replanAllRobots(state);

    expect(state.robots.some((robot) => robot.state === 'YIELDING')).toBe(true);
  });
});
