import { describe, expect, it } from 'vitest';
import { initSimulationState } from '../src/simulation/simulationEngine';
import { fleetManagerTick } from '../src/simulation/fleetManager';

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
});
