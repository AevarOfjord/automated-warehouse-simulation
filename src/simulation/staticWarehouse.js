/** Bootstrap warehouse layout + placeholder dashboard for pre-backend paint.
 *  Must stay aligned with backend/simulation/layout.py (canonical geometry).
 */
// 18 racks — 3 levels × 6 racks, at cols [13,16,19,22,25,28], row starts [0,7,14].
// Item types are assigned dynamically by the backend; racks carry no static item type.
const PRIMARY_LAYOUT = [
  ['L1R1', 'L1-R1', '', 13, 0],
  ['L1R2', 'L1-R2', '', 16, 0],
  ['L1R3', 'L1-R3', '', 19, 0],
  ['L1R4', 'L1-R4', '', 22, 0],
  ['L1R5', 'L1-R5', '', 25, 0],
  ['L1R6', 'L1-R6', '', 28, 0],
  ['L2R1', 'L2-R1', '', 13, 7],
  ['L2R2', 'L2-R2', '', 16, 7],
  ['L2R3', 'L2-R3', '', 19, 7],
  ['L2R4', 'L2-R4', '', 22, 7],
  ['L2R5', 'L2-R5', '', 25, 7],
  ['L2R6', 'L2-R6', '', 28, 7],
  ['L3R1', 'L3-R1', '', 13, 14],
  ['L3R2', 'L3-R2', '', 16, 14],
  ['L3R3', 'L3-R3', '', 19, 14],
  ['L3R4', 'L3-R4', '', 22, 14],
  ['L3R5', 'L3-R5', '', 25, 14],
  ['L3R6', 'L3-R6', '', 28, 14],
];

// No buffer racks in the current layout; the backend's BUFFER_LAYOUT is empty.
const BUFFER_LAYOUT = [];

function rackLocationClass(_id) {
  return 'reserve';
}

export function createStaticWarehouse() {
  // 12 dedicated charging/home spots — 3 vertical stacks at cols 12, 15, 18.
  const chargeHomeCells = [
    { col: 12, row: 26 }, { col: 12, row: 25 }, { col: 12, row: 24 }, { col: 12, row: 23 },
    { col: 15, row: 26 }, { col: 15, row: 25 }, { col: 15, row: 24 }, { col: 15, row: 23 },
    { col: 18, row: 26 }, { col: 18, row: 25 }, { col: 18, row: 24 }, { col: 18, row: 23 },
  ];

  // 2 receiving docks (left) + 2 shipping docks (right), all at row 24.
  const truckDocks = [
    { id: 'RECV-1', label: 'R1', dockType: 'receiving', colStart: 1,  rowStart: 24, width: 4, height: 3 },
    { id: 'RECV-2', label: 'R2', dockType: 'receiving', colStart: 6,  rowStart: 24, width: 4, height: 3 },
    { id: 'SHIP-1', label: 'S1', dockType: 'shipping',  colStart: 26, rowStart: 24, width: 4, height: 3 },
    { id: 'SHIP-2', label: 'S2', dockType: 'shipping',  colStart: 31, rowStart: 24, width: 4, height: 3 },
  ].map((dock) => ({
    ...dock,
    handoffCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 23 })),
    serviceCells: Array.from({ length: 4 }, (_, offset) => ({ col: dock.colStart + offset, row: 22 })),
  }));

  return {
    width: 36,
    height: 27,
    cellSize: 24,
    canvasWidth: 904,
    canvasHeight: 688,
    truckDocks,
    receivingStaging: { label: 'Receiving staging', cells: [], serviceCells: [] },
    chargingArea: {
      label: 'Charging',
      cells: chargeHomeCells,
      serviceCells: chargeHomeCells,
      queueCells: [],
    },
    maintenanceArea: {
      label: 'Maintenance',
      cells: [{ col: 22, row: 26 }, { col: 23, row: 26 }],
      serviceCells: [{ col: 22, row: 26 }, { col: 23, row: 26 }],
      queueCells: [],
    },
    // Two transfer-lane pairs: row 5/6 and row 12/13.
    oneWayAisles: [
      { row: 5,  colStart: 12, colEnd: 29, direction: 'west' },
      { row: 6,  colStart: 12, colEnd: 29, direction: 'east' },
      { row: 12, colStart: 12, colEnd: 29, direction: 'west' },
      { row: 13, colStart: 12, colEnd: 29, direction: 'east' },
    ],
    // Transfer-lane entry/exit choke points (full list comes from backend).
    chokePoints: [
      { col: 12, row: 5  }, { col: 12, row: 6  }, { col: 29, row: 5  }, { col: 29, row: 6  },
      { col: 12, row: 12 }, { col: 12, row: 13 }, { col: 29, row: 12 }, { col: 29, row: 13 },
    ],
    parkingSpots: chargeHomeCells,
    storageLocationClasses: [{ id: 'reserve', label: 'Reserve' }],
    slowZones: [],
  };
}

function createRackTemplate(id, label, itemType, colStart, rowStart) {
  const locationClass = rackLocationClass(id);
  return {
    id,
    label,
    itemType,
    homeItemType: itemType,
    locationClass,
    colStart,
    rowStart,
    colEnd: colStart + 1,
    rowEnd: rowStart + 4,
    stockLevel: 0,
    slots: Array.from({ length: 5 }, (_, index) => ({
      index,
      itemType,
      packageId: null,
      locationClass,
    })),
  };
}

export function createStaticRacks() {
  return {
    primaryRacks: PRIMARY_LAYOUT.map(([id, label, itemType, colStart, rowStart]) => createRackTemplate(id, label, itemType, colStart, rowStart)),
    bufferRacks: BUFFER_LAYOUT.map(([id, label, colStart, rowStart]) => createRackTemplate(id, label, '', colStart, rowStart)),
  };
}

export function createPlaceholderDashboard() {
  const warehouse = createStaticWarehouse();
  const { primaryRacks, bufferRacks } = createStaticRacks();
  const dockModes = Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 'idle']));

  return {
    currentTick: 0,
    simulationSeconds: 0,
    dockModes,
    warehouse,
    robots: [],
    workers: [],
    inboundQueue: [],
    stagedInbound: [],
    outboundQueue: [],
    waitingInbound: [],
    waitingOutbound: [],
    activeInboundTrucks: [],
    waitingInboundTrucks: [],
    outboundBacklogSummary: {
      orderCount: 0,
      lineCount: 0,
      unitsByItemType: {},
    },
    activeShippingWaves: [],
    dockAssignments: [],
    stations: [],
    queueAges: {
      truckInbound: 0,
      receiving: 0,
      stow: 0,
      stowReady: 0,
      outboundOrders: 0,
      pick: 0,
      pack: 0,
      shipping: 0,
      shippingReady: 0,
      exception: 0,
    },
    ordersSummary: {
      total: 0,
      backlog: 0,
      queued: 0,
      allocated: 0,
      picking: 0,
      packing: 0,
      readyToShip: 0,
      shipped: 0,
      exception: 0,
      overdue: 0,
    },
    inventoryStateSummary: {
      received: 0,
      staged: 0,
      stored: 0,
      reserved: 0,
      picked: 0,
      packed: 0,
      shipped: 0,
      awaiting_inspection: 0,
    },
    storagePolicy: {
      lastRefreshTick: 0,
      optimizationCadenceTicks: 60,
      locationClassUtilization: {
        fast_pick: 40,
        reserve: 40,
        overflow: 10,
        quarantine: 5,
        exception_inventory: 5,
      },
      stockByLocationClass: {
        fast_pick: 0,
        reserve: 0,
        overflow: 0,
        quarantine: 0,
        exception_inventory: 0,
      },
      stockoutRisks: [],
      itemProfiles: [],
    },
    controlSummary: {
      inventoryTruthService: 'inventory_truth_v1',
      taskGenerationService: 'task_generation_v1',
      fleetDispatchService: 'fleet_dispatch_v1',
      trafficManagementService: 'traffic_management_v1',
      stationSchedulingService: 'station_scheduling_v1',
      exceptionHandlingService: 'exception_handling_v1',
      currentScenarioId: 'normal_day',
      currentScenarioLabel: 'Normal day',
      currentPolicyId: 'balanced',
      currentPolicyLabel: 'Balanced',
      dispatchPolicyId: 'dispatch_balanced_v1',
      slottingPolicyId: 'slotting_adaptive_v1',
      trafficPolicyId: 'traffic_balanced_v1',
      stationSchedulingPolicyId: 'station_scheduling_balanced_v1',
      zonePolicies: [],
      stationQueues: [],
      dockOccupancy: [],
      openExceptions: 0,
      resolvedExceptions: 0,
      decisionLog: [],
    },
    decisionLog: [],
    influences: [],
    analyticsSummary: {
      dockUtilization: Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 0])),
      workflowThroughputPerHour: {},
      stationPerformance: [],
      activeExceptionEvents: 0,
      resolvedExceptionEvents: 0,
    },
    safetySummary: {
      slowZoneLoad: 0,
    },
    exceptionSummary: {
      activePackages: 0,
      activeOrders: 0,
      manualExceptionsHandled: 0,
      queueDepth: 0,
    },
    trafficSummary: {
      blockedMoves: 0,
      waitTicks: 0,
      routeChurn: 0,
      activeChokeReservations: 0,
      dockApproachLoad: Object.fromEntries(warehouse.truckDocks.map((dock) => [dock.id, 0])),
      congestionHotspots: [],
    },
    congestionHeatmap: [],
    primaryRacks,
    bufferRacks,
    popularity: {},
    metrics: {
      inboundReceived: 0,
      outboundCompleted: 0,
      replenishmentsCompleted: 0,
      totalThroughput: 0,
      totalRobotDistance: 0,
      packagesInTransit: 0,
      robotsActive: 0,
      cbsConflictsResolved: 0,
      totalReplans: 0,
      avgNodesExpanded: 0,
      longestPath: 0,
      throughputHistory: [],
      bufferUtilizationHistory: [],
      robotUtilization: Array.from({ length: 12 }, (_, id) => ({ id, utilization: 0 })),
      workerUtilization: [],
      queueDepth: {
        inbound: 0,
        stagedInbound: 0,
        stowQueue: 0,
        stowReady: 0,
        outbound: 0,
        pickQueue: 0,
        packQueue: 0,
        shippingQueue: 0,
        shippingReady: 0,
        exceptionQueue: 0,
        waitingInbound: 0,
        waitingOutbound: 0,
      },
      racksAtThreshold: 0,
      stockSummary: { primary: 0, buffer: 0 },
      avgRobotUtilization: 0,
      avgWorkerUtilization: 0,
      onTimeCompletionRate: 0,
      chargingUptime: 100,
      failureRecoveryTime: 0,
      chargingQueueDepth: 0,
      workerBottleneckTicks: 0,
      manualExceptionsHandled: 0,
      fleetHealthSummary: {
        ok: 12,
        low_battery: 0,
        charging: 0,
        blocked: 0,
        degraded: 0,
        offline: 0,
        maintenance: 0,
        stuck: 0,
      },
      workflowCounts: {
        received: 0,
        staged: 0,
        stowReady: 0,
        stored: 0,
        picked: 0,
        packed: 0,
        readyToShip: 0,
        shipped: 0,
        exception: 0,
      },
      slotting: {
        weightedAssignedDistance: 0,
        randomBaselineDistance: 0,
        gainPercent: 0,
        lastPolicyRefreshTick: 0,
        optimizationCadenceTicks: 60,
        stockoutRiskCount: 0,
        fastPickFillPercent: 0,
      },
    },
    eventLog: [],
  };
}

