import { describe, expect, it } from 'vitest';
import { createWarehouse } from '../src/simulation/warehouse';

describe('createWarehouse', () => {
  it('builds the expected grid and rack layout', () => {
    const warehouse = createWarehouse();

    expect(warehouse.width).toBe(22);
    expect(warehouse.height).toBe(19);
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
    expect(warehouse.navigabilityGrid[1][20]).toBe(true);
    expect(warehouse.navigabilityGrid[16][20]).toBe(true);
    expect(warehouse.navigabilityGrid[0][2]).toBe(false);
    expect(warehouse.navigabilityGrid[2][1]).toBe(true);
    expect(warehouse.navigabilityGrid[2][4]).toBe(true);
    expect(warehouse.bufferRackPositions[0]).toMatchObject({ id: 'BUF1', colStart: 10, rowStart: 14 });
    expect(warehouse.dockZones.outbound).toMatchObject({ colStart: 19, rowStart: 0, width: 3, height: 5 });
    expect(warehouse.dockZones.inbound).toMatchObject({ colStart: 19, rowStart: 14, width: 3, height: 5 });
    expect(warehouse.parkingSpots).toHaveLength(5);
    expect(warehouse.parkingSpots[0]).toMatchObject({ col: 21, row: 7 });
    expect(warehouse.parkingSpots.every((spot) => spot.col === 21)).toBe(true);
    expect(warehouse.parkingSpots.map((spot) => spot.row)).toEqual([7, 8, 9, 10, 11]);
    expect(warehouse.navigabilityGrid[7][21]).toBe(true);
  });
});
