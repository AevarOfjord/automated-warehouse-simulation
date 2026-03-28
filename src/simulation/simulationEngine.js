import { EVENTS, ROBOT, SIMULATION } from '../constants';
import { ROBOT_COLORS } from '../utils/colors';
import { average } from '../utils/geometry';
import { createWarehouse } from './warehouse';
import { createStorageManager } from './storageManager';
import { createEventGenerator } from './eventGenerator';
import { createRobot, robotTick, updateRobotAnimation } from './robot';
import { fleetManagerTick } from './fleetManager';
import { appendEventLog, nextOrderId, nextPackageId } from './stateUtils';

function createPackage(state, itemType, location) {
  const id = nextPackageId(state);
  const packageRecord = {
    id,
    itemType,
    location,
    slotId: null,
    robotId: null,
    createdAt: state.currentTick,
  };
  state.packages[id] = packageRecord;
  return packageRecord;
}

function createOrder(state, itemType) {
  return {
    id: nextOrderId(state),
    itemType,
    createdAt: state.currentTick,
    waitingForStock: false,
    waitingLogged: false,
  };
}

function seedInitialStock(state) {
  for (const rack of state.primaryRacks) {
    const slots = rack.slots.slice(0, EVENTS.INITIAL_STOCK_PER_RACK);
    for (const slot of slots) {
      const packageRecord = createPackage(state, rack.itemType, 'rack');
      packageRecord.slotId = slot.id;
      state.storageManager.fillSlot(slot.id, packageRecord);
    }
  }
}

function seedInboundQueue(state) {
  for (let index = 0; index < EVENTS.INITIAL_INBOUND_QUEUE; index += 1) {
    const generated = state.eventGenerator.createInboundEvent(state.currentTick);
    const packageRecord = createPackage(state, generated.itemType, 'inbound');
    state.inboundQueue.push(packageRecord);
    state.metrics.inboundReceived += 1;
  }
}

function applyGeneratedEvent(state, event) {
  if (event.type === 'INBOUND_ARRIVAL') {
    const packageRecord = createPackage(state, event.itemType, 'inbound');
    state.inboundQueue.push(packageRecord);
    state.metrics.inboundReceived += 1;
    appendEventLog(state, {
      level: 'info',
      category: 'inbound',
      message: `Inbound arrival: Item ${event.itemType} (${packageRecord.id})`,
    });
  }

  if (event.type === 'OUTBOUND_ORDER') {
    const order = createOrder(state, event.itemType);
    state.outboundQueue.push(order);
    appendEventLog(state, {
      level: 'info',
      category: 'outbound',
      message: `Outbound order: Item ${event.itemType} (${order.id})`,
    });
  }
}

function updateMetricsHistory(state) {
  const throughputWindowStart = state.currentTick - SIMULATION.THROUGHPUT_WINDOW_TICKS;
  state.metrics.completedOutboundTicks = state.metrics.completedOutboundTicks.filter((tick) => tick >= throughputWindowStart);
  const packagesPerMinute = state.metrics.completedOutboundTicks.length;
  const bufferOccupancy = state.bufferRacks.reduce((sum, rack) => sum + rack.stockLevel, 0);
  const robotsActive = state.robots.filter((robot) => robot.state !== 'IDLE').length;

  if (state.currentTick % SIMULATION.METRICS_SNAPSHOT_INTERVAL_TICKS === 0) {
    state.metrics.throughputHistory.push({
      time: state.currentTick / EVENTS.TICK_RATE,
      throughput: packagesPerMinute,
    });
    state.metrics.throughputHistory = state.metrics.throughputHistory.slice(-12);
    state.metrics.bufferUtilizationHistory.push({
      time: state.currentTick / EVENTS.TICK_RATE,
      value: bufferOccupancy,
    });
    state.metrics.bufferUtilizationHistory = state.metrics.bufferUtilizationHistory.slice(-12);
  }

  state.metrics.packagesInTransit = state.robots.filter((robot) => robot.carryingPackage).length;
  state.metrics.robotsActive = robotsActive;
  state.metrics.queueDepth = {
    inbound: state.inboundQueue.length,
    outbound: state.outboundQueue.length,
    waitingInbound: state.waitingInbound.length,
    waitingOutbound: state.waitingOutbound.length,
  };
  state.metrics.racksAtThreshold = state.primaryRacks.filter((rack) => rack.stockLevel <= 2).length;
}

function cloneRobotFrame(robot) {
  return {
    id: robot.id,
    color: robot.color,
    cell: { ...robot.cell },
    homeCell: { ...robot.homeCell },
    plannedPath: robot.plannedPath.map((cell) => ({ ...cell })),
    pixelPos: { ...robot.pixelPos },
    targetPixelPos: { ...robot.targetPixelPos },
    task: robot.task ? { type: robot.task.type } : null,
    carryingPackage: robot.carryingPackage
      ? { id: robot.carryingPackage.id, itemType: robot.carryingPackage.itemType }
      : null,
  };
}

function cloneRackFrame(rack) {
  return {
    id: rack.id,
    label: rack.label,
    itemType: rack.itemType,
    colStart: rack.colStart,
    rowStart: rack.rowStart,
    colEnd: rack.colEnd,
    rowEnd: rack.rowEnd,
    stockLevel: rack.stockLevel,
    slots: rack.slots.map((slot) => ({
      index: slot.index,
      itemType: slot.itemType,
      packageId: slot.packageId,
    })),
  };
}

function createFrameSnapshot(state) {
  return {
    currentTick: state.currentTick,
    simulationSeconds: state.currentTick / EVENTS.TICK_RATE,
    warehouse: state.warehouse,
    robots: state.robots.map(cloneRobotFrame),
    inboundQueue: state.inboundQueue.map((pkg) => ({ id: pkg.id, itemType: pkg.itemType })),
    outboundQueue: state.outboundQueue.map((order) => ({ id: order.id, itemType: order.itemType })),
    primaryRacks: state.primaryRacks.map(cloneRackFrame),
    bufferRacks: state.bufferRacks.map(cloneRackFrame),
  };
}

function createDashboardSnapshot(state) {
  const stockSummary = state.storageManager.getStockSummary();
  const robotUtilization = state.robots.map((robot) => ({
    id: robot.id,
    utilization: state.currentTick > 0 ? (robot.busyTicks / state.currentTick) * 100 : 0,
  }));

  return {
    currentTick: state.currentTick,
    simulationSeconds: state.currentTick / EVENTS.TICK_RATE,
    waitingInbound: state.waitingInbound.map((pkg) => ({ ...pkg })),
    waitingOutbound: state.waitingOutbound.map((order) => ({ ...order })),
    primaryRacks: state.primaryRacks.map((rack) => ({
      ...rack,
      slots: rack.slots.map((slot) => ({ ...slot })),
    })),
    bufferRacks: state.bufferRacks.map((rack) => ({
      ...rack,
      slots: rack.slots.map((slot) => ({ ...slot })),
    })),
    popularity: { ...state.popularity },
    metrics: {
      ...state.metrics,
      queueDepth: { ...state.metrics.queueDepth },
      throughputHistory: [...state.metrics.throughputHistory],
      bufferUtilizationHistory: [...state.metrics.bufferUtilizationHistory],
      robotUtilization,
      stockSummary,
      avgRobotUtilization: average(robotUtilization.map((robot) => robot.utilization)),
    },
    eventLog: state.eventLog.map((event) => ({ ...event })),
  };
}

export function initSimulationState() {
  const warehouse = createWarehouse();
  const storageManager = createStorageManager(warehouse);
  const abc = storageManager.initABCSlotting();
  const primaryRacks = storageManager.getPrimaryRacks();
  const bufferRacks = storageManager.getBufferRacks();
  const eventGenerator = createEventGenerator(abc.popularity);

  const state = {
    currentTick: 0,
    warehouse,
    storageManager,
    eventGenerator,
    popularity: abc.popularity,
    primaryRacks,
    bufferRacks,
    robots: ROBOT.HOME_CELLS.map((cell, index) => createRobot(index, cell, ROBOT_COLORS[index])),
    inboundQueue: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    packages: {},
    tasks: [],
    eventLog: [],
    counters: {
      package: 0,
      order: 0,
      task: 0,
    },
    metrics: {
      inboundReceived: 0,
      outboundCompleted: 0,
      replenishmentsCompleted: 0,
      totalThroughput: 0,
      totalRobotDistance: 0,
      packagesInTransit: 0,
      cbsConflictsResolved: 0,
      totalReplans: 0,
      cbsNodesExpandedTotal: 0,
      cbsNodesExpandedSamples: 0,
      avgNodesExpanded: 0,
      longestPath: 0,
      throughputHistory: [],
      bufferUtilizationHistory: [],
      completedOutboundTicks: [],
      queueDepth: {
        inbound: 0,
        outbound: 0,
        waitingInbound: 0,
        waitingOutbound: 0,
      },
      racksAtThreshold: 0,
      slotting: {
        weightedAssignedDistance: abc.slottingStats.weightedAssignedDistance,
        randomBaselineDistance: abc.slottingStats.randomBaselineDistance,
        gainPercent: abc.slottingStats.gainPercent,
      },
    },
    needsReplan: false,
    needsAssignment: true,
    needsReplenishmentCheck: true,
  };

  seedInitialStock(state);
  seedInboundQueue(state);
  appendEventLog(state, {
    level: 'info',
    category: 'system',
    message: 'Simulation initialized: rack grid ready and warehouse seeded',
  });
  updateMetricsHistory(state);
  return state;
}

export function simulationStep(state) {
  state.currentTick += 1;

  const newEvents = state.eventGenerator.tick(state.currentTick);
  for (const event of newEvents) {
    applyGeneratedEvent(state, event);
  }

  if (state.currentTick % 10 === 0 || state.needsAssignment || state.needsReplan) {
    fleetManagerTick(state);
    state.needsAssignment = false;
  }

  for (const robot of state.robots) {
    robotTick(robot, state);
  }

  if (state.needsAssignment || state.needsReplan || state.needsReplenishmentCheck) {
    fleetManagerTick(state);
    state.needsAssignment = false;
  }

  updateMetricsHistory(state);
}

export function createSimulationEngine() {
  let state = initSimulationState();
  let lastTimestamp = null;
  let speedMultiplier = 1;
  let paused = false;
  let accumulatedTicks = 0;

  function animateRobots(tickFraction = 0) {
    for (const robot of state.robots) {
      updateRobotAnimation(robot, tickFraction);
    }
  }

  function tick(timestamp) {
    if (!paused && lastTimestamp !== null) {
      const elapsedMs = timestamp - lastTimestamp;
      const newTicks = (elapsedMs / 1000) * EVENTS.TICK_RATE * speedMultiplier;
      accumulatedTicks += newTicks;

      while (accumulatedTicks >= 1) {
        simulationStep(state);
        accumulatedTicks -= 1;
      }
    }

    animateRobots(accumulatedTicks);
    lastTimestamp = timestamp;
    return createFrameSnapshot(state);
  }

  function reset() {
    state = initSimulationState();
    lastTimestamp = null;
    accumulatedTicks = 0;
  }

  return {
    tick,
    reset,
    getState: () => createDashboardSnapshot(state),
    getFrameState: () => createFrameSnapshot(state),
    getDashboardState: () => createDashboardSnapshot(state),
    pause: () => {
      paused = true;
    },
    resume: () => {
      paused = false;
      lastTimestamp = null;
    },
    togglePause: () => {
      paused = !paused;
      if (!paused) {
        lastTimestamp = null;
      }
      return paused;
    },
    isPaused: () => paused,
    setSpeed: (speed) => {
      speedMultiplier = speed;
    },
    getSpeed: () => speedMultiplier,
  };
}
