import { describe, expect, it } from 'vitest';
import { createWarehouse } from '../src/simulation/warehouse';

describe('createWarehouse', () => {
  it('builds the expected grid and rack layout', () => {
    const warehouse = createWarehouse();

    expect(warehouse.width).toBe(24);
    expect(warehouse.height).toBe(23);
    expect(warehouse.primaryRackPositions).toHaveLength(10);
    expect(warehouse.bufferRackPositions).toHaveLength(2);
    expect(warehouse.primaryRackPositions.map((rack) => rack.itemType)).toEqual([
      'A',
      'B',
      'C',
      'D',
      'E',
      'F',
      'G',
      'H',
      'I',
      'J',
    ]);
    expect(warehouse.navigabilityGrid[0][0]).toBe(false);
    expect(warehouse.navigabilityGrid[3][21]).toBe(true);
    expect(warehouse.navigabilityGrid[18][21]).toBe(true);
    expect(warehouse.navigabilityGrid[2][3]).toBe(false);
    expect(warehouse.navigabilityGrid[4][2]).toBe(true);
    expect(warehouse.navigabilityGrid[4][5]).toBe(true);
    expect(warehouse.bufferRackPositions[0]).toMatchObject({ id: 'BUF1', colStart: 11, rowStart: 16 });
    expect(warehouse.dockZones.outbound).toMatchObject({ colStart: 20, rowStart: 2, width: 3, height: 5 });
    expect(warehouse.dockZones.inbound).toMatchObject({ colStart: 20, rowStart: 16, width: 3, height: 5 });
  });
});
