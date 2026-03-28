import { describe, expect, it } from 'vitest';
import { initSimulationState, simulationStep } from '../src/simulation/simulationEngine';

describe('simulation engine', () => {
  it('seeds the warehouse and begins autonomous task generation', () => {
    const state = initSimulationState();

    expect(state.robots).toHaveLength(5);
    expect(state.inboundQueue).toHaveLength(3);
    expect(state.primaryRacks.reduce((sum, rack) => sum + rack.stockLevel, 0)).toBe(20);

    for (let index = 0; index < 40; index += 1) {
      simulationStep(state);
    }

    expect(state.currentTick).toBe(40);
    expect(state.tasks.length).toBeGreaterThan(0);
    expect(state.tasks.some((task) => task.type === 'STORE' || task.type === 'CROSS_DOCK')).toBe(true);
  });
});
