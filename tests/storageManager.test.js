import { describe, expect, it } from 'vitest';
import { createWarehouse } from '../src/simulation/warehouse';
import { createStorageManager } from '../src/simulation/storageManager';

describe('createStorageManager', () => {
  it('assigns popular items to closest racks and falls back to buffer when full', () => {
    const warehouse = createWarehouse();
    const storageManager = createStorageManager(warehouse);
    storageManager.initABCSlotting({
      A: 100,
      B: 90,
      C: 80,
      D: 70,
      E: 60,
      F: 50,
      G: 40,
      H: 30,
      I: 20,
      J: 10,
    });

    const rackA = storageManager.getPrimaryRacks().find((rack) => rack.id === 'A');
    expect(rackA.positionId).toBe('A');
    expect(rackA.colStart).toBe(2);
    expect(rackA.rowStart).toBe(0);
    expect(rackA.slots[0].accessCells).toHaveLength(2);

    const firstSlot = storageManager.findStorageSlot('A');
    expect(firstSlot.id).toBe('A-0');

    for (const slot of rackA.slots) {
      storageManager.fillSlot(slot.id, { id: `pkg-${slot.index}`, itemType: 'A' });
    }

    const bufferSlot = storageManager.findStorageSlot('A');
    expect(bufferSlot.rackId).toBe('BUF1');

    const foundItem = storageManager.findItemSlot('A');
    expect(foundItem.id).toBe('A-4');
  });
});
