import { describe, expect, it } from 'vitest';
import { GRID } from '../src/constants';
import { createRobot, updateRobotAnimation } from '../src/simulation/robot';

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
});
