import { describe, expect, it } from 'vitest';
import { GRID } from '../src/constants';
import { canAdvanceSafely, createRobot, updateRobotAnimation } from '../src/simulation/robot';

describe('robot animation', () => {
  it('renders robots between grid nodes while moving', () => {
    const robot = createRobot(0, { col: 2, row: 2 }, '#000000');
    robot.state = 'MOVING_TO_PICKUP';
    robot.path = [{ col: 3, row: 2 }];
    robot.moveTimer = 2;

    updateRobotAnimation(robot, 0.5);

    expect(robot.pixelPos.y).toBeCloseTo(2 * GRID.CELL_SIZE + GRID.CELL_SIZE / 2, 5);
    expect(robot.pixelPos.x).toBeGreaterThan(2 * GRID.CELL_SIZE + GRID.CELL_SIZE / 2);
    expect(robot.pixelPos.x).toBeLessThan(3 * GRID.CELL_SIZE + GRID.CELL_SIZE / 2);
  });

  it('blocks moves that would create a near-miss with another moving robot', () => {
    const robotA = createRobot(0, { col: 5, row: 5 }, '#000000');
    const robotB = createRobot(1, { col: 7, row: 5 }, '#ffffff');

    robotA.state = 'MOVING_TO_PICKUP';
    robotA.path = [{ col: 6, row: 5 }];
    robotA.moveTimer = 4;

    robotB.state = 'MOVING_TO_PICKUP';
    robotB.path = [{ col: 6, row: 5 }];
    robotB.moveTimer = 4;

    const state = { robots: [robotA, robotB] };

    expect(canAdvanceSafely(robotA, state, robotA.path[0])).toBe(false);
  });

  it('allows normal adjacent movement when robots are not on a collision course', () => {
    const robotA = createRobot(0, { col: 5, row: 5 }, '#000000');
    const robotB = createRobot(1, { col: 5, row: 6 }, '#ffffff');

    robotA.state = 'MOVING_TO_PICKUP';
    robotA.path = [{ col: 6, row: 5 }];
    robotA.moveTimer = 4;

    robotB.state = 'MOVING_TO_PICKUP';
    robotB.path = [{ col: 6, row: 6 }];
    robotB.moveTimer = 4;

    const state = { robots: [robotA, robotB] };

    expect(canAdvanceSafely(robotA, state, robotA.path[0])).toBe(true);
  });
});
