import { describe, expect, it } from 'vitest';
import { createWarehouse } from '../src/simulation/warehouse';

describe('createWarehouse', () => {
  it('builds the expected grid and rack layout', () => {
    const warehouse = createWarehouse();

    expect(warehouse.width).toBe(32);
    expect(warehouse.height).toBe(24);
    expect(warehouse.primaryRackPositions).toHaveLength(10);
    expect(warehouse.bufferRackPositions).toHaveLength(2);
    expect(warehouse.navigabilityGrid[0][0]).toBe(false);
    expect(warehouse.navigabilityGrid[2][29]).toBe(true);
    expect(warehouse.navigabilityGrid[21][29]).toBe(true);
    expect(warehouse.navigabilityGrid[1][18]).toBe(false);
    expect(warehouse.navigabilityGrid[1][19]).toBe(true);
  });
});
