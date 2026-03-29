import { createSimulationStore } from '../simulation/createSimulationStore.js';

export function createSimulationRuntime() {
  return createSimulationStore();
}
