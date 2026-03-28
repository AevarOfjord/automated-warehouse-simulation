import { describe, expect, it } from 'vitest';
import { initSimulationState } from '../src/simulation/simulationEngine';
import { checkReplenishment } from '../src/simulation/replenishment';

describe('replenishment', () => {
  it('moves matching buffer stock back to a primary rack whenever space is available', () => {
    const state = initSimulationState();
    state.inboundQueue = [];
    state.outboundQueue = [];
    state.tasks = [];

    const rackA = state.primaryRacks.find((rack) => rack.id === 'A');
    const primarySlot = rackA.slots[2];
    const removedPackageId = primarySlot.packageId;

    state.storageManager.clearSlot(primarySlot.id);
    delete state.packages[removedPackageId];

    const bufferRack = state.bufferRacks[0];
    const bufferSlot = bufferRack.slots[0];
    const bufferedPackage = {
      id: 'pkg_buffer_A',
      itemType: 'A',
      location: 'buffer',
      slotId: bufferSlot.id,
      robotId: null,
      createdAt: state.currentTick,
    };

    state.packages[bufferedPackage.id] = bufferedPackage;
    state.storageManager.fillSlot(bufferSlot.id, bufferedPackage);

    const createdTasks = checkReplenishment(state);

    expect(createdTasks).toHaveLength(1);
    expect(createdTasks[0]).toMatchObject({
      type: 'REPLENISH',
      itemType: 'A',
      sourceSlotId: bufferSlot.id,
      targetSlotId: primarySlot.id,
      targetRackId: 'A',
    });
  });
});
