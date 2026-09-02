from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class CellModel(BaseModel):
    col: int
    row: int


class PixelPointModel(BaseModel):
    x: float
    y: float


class SlotModel(BaseModel):
    index: int
    itemType: str = ""
    packageId: Optional[str] = None
    locationClass: str = ""


class RackModel(BaseModel):
    id: str
    label: str
    itemType: str = ""
    homeItemType: str = ""
    locationClass: str = ""
    colStart: int
    rowStart: int
    colEnd: int
    rowEnd: int
    popularityRank: int = 0
    stockLevel: int = 0
    slots: list[SlotModel]


class CompactRackModel(BaseModel):
    id: str
    itemType: str = ""
    homeItemType: str = ""
    locationClass: str = ""
    stockLevel: int = 0
    slots: list[SlotModel] = Field(default_factory=list)
    occupancy: str = ""


class TruckDockModel(BaseModel):
    id: str
    label: str
    colStart: int
    rowStart: int
    width: int
    height: int
    handoffCells: list[CellModel] = Field(default_factory=list)
    serviceCells: list[CellModel] = Field(default_factory=list)


class StagingZoneModel(BaseModel):
    label: str
    cells: list[CellModel] = Field(default_factory=list)
    serviceCells: list[CellModel] = Field(default_factory=list)


class SupportZoneModel(BaseModel):
    label: str
    cells: list[CellModel] = Field(default_factory=list)
    serviceCells: list[CellModel] = Field(default_factory=list)
    queueCells: list[CellModel] = Field(default_factory=list)


class StorageLocationClassModel(BaseModel):
    id: str
    label: str


class OneWayAisleModel(BaseModel):
    row: int
    colStart: int
    colEnd: int
    direction: Literal["east", "west"]


class CellZoneModel(BaseModel):
    id: str
    label: str
    cells: list[CellModel] = Field(default_factory=list)
    bufferCells: list[CellModel] = Field(default_factory=list)


class HeatmapCellModel(BaseModel):
    col: int
    row: int
    intensity: float
    hits: float


class CorridorOccupancyModel(BaseModel):
    id: str
    label: str
    kind: str
    capacity: int
    direction: Optional[str] = None
    cells: list[CellModel] = Field(default_factory=list)
    layByCells: list[CellModel] = Field(default_factory=list)
    ownerRobotId: Optional[int] = None
    occupantRobotIds: list[int] = Field(default_factory=list)
    waiterRobotIds: list[int] = Field(default_factory=list)


class TrafficSummaryModel(BaseModel):
    blockedMoves: int
    waitTicks: int
    routeChurn: int
    activeChokeReservations: int
    dockApproachLoad: dict[str, int] = Field(default_factory=dict)
    congestionHotspots: list[HeatmapCellModel] = Field(default_factory=list)
    corridors: list[CorridorOccupancyModel] = Field(default_factory=list)


class ConveyorLaneModel(BaseModel):
    row: int
    colStart: int
    colEnd: int
    direction: Literal["east", "west"]


class TransferLanePairModel(BaseModel):
    id: str
    label: str
    lanes: list[ConveyorLaneModel] = Field(default_factory=list)


class ConveyorModel(BaseModel):
    id: str
    label: str
    type: str
    cells: list[CellModel] = Field(default_factory=list)
    placementCells: list[CellModel] = Field(default_factory=list)
    direction: Optional[str] = None
    scanGateCell: Optional[CellModel] = None
    labelGateCell: Optional[CellModel] = None
    loopEntryCell: Optional[CellModel] = None
    checkoutGateCell: Optional[CellModel] = None


class BinModel(BaseModel):
    id: str
    label: str
    cell: CellModel
    cells: list[CellModel] = Field(default_factory=list)
    capacity: int
    conveyorFace: CellModel
    pickupFace: CellModel


class StationInterfaceModel(BaseModel):
    id: str
    label: str
    humanSide: list[CellModel] = Field(default_factory=list)
    robotSide: list[CellModel] = Field(default_factory=list)


class ZoneRegionModel(BaseModel):
    id: str
    label: str
    cells: list[CellModel] = Field(default_factory=list)


class ExceptionAreaModel(BaseModel):
    id: str
    label: str
    cells: list[CellModel] = Field(default_factory=list)


class WarehouseModel(BaseModel):
    width: int
    height: int
    cellSize: int
    canvasWidth: int
    canvasHeight: int
    truckDocks: list[TruckDockModel]
    receivingDocks: list[TruckDockModel] = Field(default_factory=list)
    shippingDocks: list[TruckDockModel] = Field(default_factory=list)
    receivingStaging: StagingZoneModel
    chargingArea: SupportZoneModel
    maintenanceArea: SupportZoneModel
    oneWayAisles: list[OneWayAisleModel] = Field(default_factory=list)
    chokePoints: list[CellModel] = Field(default_factory=list)
    parkingSpots: list[CellModel]
    storageLocationClasses: list[StorageLocationClassModel] = Field(default_factory=list)
    slowZones: list[CellZoneModel] = Field(default_factory=list)
    conveyors: list[ConveyorModel] = Field(default_factory=list)
    bins: list[BinModel] = Field(default_factory=list)
    transferLanes: list[TransferLanePairModel] = Field(default_factory=list)
    humanZones: list[ZoneRegionModel] = Field(default_factory=list)
    robotZones: list[ZoneRegionModel] = Field(default_factory=list)
    stationInterfaces: list[StationInterfaceModel] = Field(default_factory=list)
    exceptionArea: Optional[ExceptionAreaModel] = None


class QueuePackageModel(BaseModel):
    id: str
    itemType: str


class QueuePackageCellModel(BaseModel):
    id: str
    itemType: str
    cell: CellModel


class InboundConveyorPackageModel(BaseModel):
    id: str
    itemType: str
    cell: CellModel
    labeled: bool = False
    scanned: bool = False
    loopCycles: int = 0


class BinRuntimeModel(BaseModel):
    id: str
    label: str
    cell: CellModel
    capacity: int
    load: int
    queuePreview: list[QueuePackageModel] = Field(default_factory=list)
    occupiedSlots: list[QueuePackageCellModel] = Field(default_factory=list)


class InboundFlowModel(BaseModel):
    dockHold: list[QueuePackageModel] = Field(default_factory=list)
    straightConveyor: list[InboundConveyorPackageModel] = Field(default_factory=list)
    loopConveyor: list[InboundConveyorPackageModel] = Field(default_factory=list)
    bins: list[BinRuntimeModel] = Field(default_factory=list)
    persistentHoldActive: bool = False
    saturationTicks: int = 0


class OutboundConveyorPackageModel(BaseModel):
    id: str
    itemType: str
    cell: CellModel
    checkoutScanned: bool = False
    requestState: str = ""
    targetWorkerId: Optional[str] = None
    targetDockId: Optional[str] = None


class OutboundFlowModel(BaseModel):
    placementBand: list[OutboundConveyorPackageModel] = Field(default_factory=list)
    conveyor: list[OutboundConveyorPackageModel] = Field(default_factory=list)
    handoffBlocked: bool = False
    unloadCooldownTicks: int = 0


class PackageLocationModel(BaseModel):
    id: str
    itemType: str
    inventoryState: str
    location: str
    rackId: str = ""
    slotId: str = ""
    binId: str = ""
    robotId: Optional[int] = None
    storageClass: str = ""
    labeled: bool = False
    inboundScanned: bool = False
    pickupConfirmed: bool = False
    checkoutScanned: bool = False
    requestState: str = ""
    targetDockId: str = ""
    targetWorkerId: str = ""
    sourceTruckId: str = ""
    waveId: str = ""


class QueueOrderModel(BaseModel):
    id: str
    itemType: str
    status: str = "queued"
    priority: str = "normal"
    waveId: Optional[str] = None
    targetDockId: Optional[str] = None


class ManifestPackageModel(BaseModel):
    id: str
    itemType: str


class InboundTruckModel(BaseModel):
    truckId: str
    shiftName: str
    etaTick: int
    arrivalTick: int = -1
    assignedDockId: Optional[str] = None
    state: str
    remainingPackageCount: int
    manifest: list[ManifestPackageModel] = Field(default_factory=list)


class ShippingWaveModel(BaseModel):
    waveId: str
    truckId: str
    shiftName: str
    releaseTick: int
    assignedDockId: Optional[str] = None
    state: str
    targetShipCount: int
    activeOrderCount: int


class OutboundBacklogSummaryModel(BaseModel):
    orderCount: int
    lineCount: int
    unitsByItemType: dict[str, int] = Field(default_factory=dict)


class DockAssignmentModel(BaseModel):
    dockId: str
    mode: str
    entityType: str
    entityId: str
    remainingCount: int = 0


class RobotTaskModel(BaseModel):
    type: str


class CarryingPackageModel(BaseModel):
    id: str
    itemType: str


class BatteryStateModel(BaseModel):
    levelPercent: float
    status: str
    dispatchable: bool
    charging: bool


class RobotHealthModel(BaseModel):
    status: str
    fault: str = ""
    blockedTicks: int = 0
    maintenanceRemainingTicks: int = 0
    degraded: bool = False


class RobotModel(BaseModel):
    id: int
    color: str
    cell: CellModel
    homeCell: Optional[CellModel] = None   # static, omitted from frame snapshots
    state: str = "IDLE"
    plannedPath: list[CellModel]
    pixelPos: PixelPointModel
    targetPixelPos: PixelPointModel
    assignedTaskId: Optional[str] = None
    task: Optional[RobotTaskModel] = None
    goalCell: Optional[CellModel] = None
    blockageReason: str = ""
    chargingTargetCell: Optional[CellModel] = None
    carryingPackage: Optional[CarryingPackageModel] = None
    batteryState: BatteryStateModel
    health: RobotHealthModel
    controlMode: str = "wcs"
    arcadeHeld: bool = False
    corridorId: Optional[str] = None


class HistoryPointModel(BaseModel):
    time: float
    value: Optional[float] = None
    throughput: Optional[float] = None


class RobotUtilizationModel(BaseModel):
    id: int
    utilization: float


class StationQueueItemModel(BaseModel):
    id: str
    itemType: str


class StationModel(BaseModel):
    id: str
    label: str
    type: str
    queueCells: list[CellModel] = Field(default_factory=list)
    serviceCells: list[CellModel] = Field(default_factory=list)
    queueDepth: int
    serviceTimeTicks: int
    remainingServiceTicks: int
    activeWorkId: Optional[str] = None
    activeItemType: str = ""
    processedCount: int = 0
    queuePreview: list[StationQueueItemModel] = Field(default_factory=list)
    assignedWorkerId: Optional[str] = None
    assignedWorkerName: str = ""
    laborState: str = "available"
    queueBlockedByWorker: bool = False


class WorkerModel(BaseModel):
    id: str
    name: str
    role: str
    stationId: Optional[str] = None
    stationType: str = ""
    dockId: str = ""
    cell: CellModel
    handledDockCells: list[CellModel] = Field(default_factory=list)
    handledConveyorCells: list[CellModel] = Field(default_factory=list)
    walkCells: list[CellModel] = Field(default_factory=list)
    pickupCells: list[CellModel] = Field(default_factory=list)
    dropoffCells: list[CellModel] = Field(default_factory=list)
    pixelPos: Optional[PixelPointModel] = None
    facing: str = ""
    currentPackage: Optional[QueuePackageModel] = None
    currentAction: str = "idle"
    targetCell: Optional[CellModel] = None
    actionProgress: float = 0.0
    state: str
    currentWorkId: Optional[str] = None
    efficiency: float
    utilization: float
    breakRemainingTicks: int = 0
    manualExceptionsHandled: int = 0


class SafetySummaryModel(BaseModel):
    slowZoneLoad: int = 0


class ExceptionSummaryModel(BaseModel):
    activePackages: int = 0
    activeOrders: int = 0
    manualExceptionsHandled: int = 0
    queueDepth: int = 0


class ZonePolicyModel(BaseModel):
    id: str
    label: str
    zoneType: str
    cells: list[CellModel] = Field(default_factory=list)
    maxRobots: int = 0
    speedMultiplier: float = 1.0
    workerPriority: bool = False
    reservationRequired: bool = False


class StationQueueStateModel(BaseModel):
    stationId: str
    stationType: str
    queueDepth: int
    activeWorkId: Optional[str] = None
    assignedWorkerId: Optional[str] = None
    laborState: str
    blockedByWorker: bool = False
    queueAgeSeconds: float = 0.0


class DockOccupancyStateModel(BaseModel):
    dockId: str
    mode: str
    occupied: bool
    queueDepth: int
    activePackages: int
    activeOrders: int
    approachLoad: int


class PredictiveFlowInputsModel(BaseModel):
    dockQueueDepth: int = 0
    inboundConveyorOccupancy: int = 0
    loopOccupancy: int = 0
    availableBinCount: int = 0
    averageBinFillPercent: float = 0.0
    robotAvailability: int = 0
    storageBacklog: int = 0
    outboundPlacementOccupancy: int = 0
    outboundConveyorOccupancy: int = 0
    checkoutToDockBlocked: bool = False
    nearTermInboundForecastUnits: float = 0.0
    nearTermOutboundForecastUnits: float = 0.0
    shiftWeightedInboundForecastUnits: float = 0.0
    shiftWeightedOutboundForecastUnits: float = 0.0


class PredictiveFlowPressuresModel(BaseModel):
    inboundPressure: float = 0.0
    loopPressure: float = 0.0
    storagePressure: float = 0.0
    outboundPressure: float = 0.0
    forecastMismatchScore: float = 0.0


class PredictiveFlowActionsModel(BaseModel):
    holdInboundAtDock: bool = False
    inboundReleaseIntervalTicks: int = 0
    loopMeteringGapCells: int = 1
    preferStoreTasks: bool = False
    preferRetrieveTasks: bool = False
    delayOutboundRetrieval: bool = False


class PredictiveFlowControlModel(BaseModel):
    serviceId: str
    lastEvaluatedTick: int = 0
    currentCriticalChain: str = "balanced_flow"
    criticalChainScore: float = 0.0
    nearTermForecastConfidence: float = 0.0
    shiftForecastConfidence: float = 0.0
    inputs: PredictiveFlowInputsModel = Field(default_factory=PredictiveFlowInputsModel)
    pressures: PredictiveFlowPressuresModel = Field(default_factory=PredictiveFlowPressuresModel)
    actions: PredictiveFlowActionsModel = Field(default_factory=PredictiveFlowActionsModel)


class DecisionEventModel(BaseModel):
    """Explainable controller action for ops console / interviews."""

    id: str
    tick: int
    timeSeconds: float
    kind: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class ControlSummaryModel(BaseModel):
    inventoryTruthService: str
    taskGenerationService: str
    fleetDispatchService: str
    trafficManagementService: str
    corridorManagerService: str = ""
    stationSchedulingService: str
    exceptionHandlingService: str
    predictiveFlowControlService: str = ""
    workloadManagerService: str = ""
    dispatcherService: str = ""
    dispatcherStrategyId: str = ""
    plannerService: str = ""
    plannerStrategyId: str = ""
    chargeManagerService: str = ""
    chargeStrategyId: str = ""
    recoveryManagerService: str = ""
    trafficStrategyId: str = ""
    currentScenarioId: str = ""
    currentScenarioLabel: str = ""
    currentPolicyId: str = ""
    currentPolicyLabel: str = ""
    dispatchPolicyId: str = ""
    slottingPolicyId: str = ""
    trafficPolicyId: str = ""
    stationSchedulingPolicyId: str = ""
    zonePolicies: list[ZonePolicyModel] = Field(default_factory=list)
    stationQueues: list[StationQueueStateModel] = Field(default_factory=list)
    dockOccupancy: list[DockOccupancyStateModel] = Field(default_factory=list)
    predictiveFlowControl: PredictiveFlowControlModel = Field(
        default_factory=lambda: PredictiveFlowControlModel(serviceId="predictive_flow_control_v1")
    )
    outboundSequencing: dict[str, Any] = Field(default_factory=dict)
    decisionLog: list[DecisionEventModel] = Field(default_factory=list)
    openExceptions: int = 0
    resolvedExceptions: int = 0


class StationPerformanceModel(BaseModel):
    stationId: str
    label: str
    type: str
    processedCount: int
    queueDepth: int
    queueAgeSeconds: float
    utilizationPercent: float
    laborState: str


class AnalyticsSummaryModel(BaseModel):
    dockUtilization: dict[str, float] = Field(default_factory=dict)
    workflowThroughputPerHour: dict[str, float] = Field(default_factory=dict)
    stationPerformance: list[StationPerformanceModel] = Field(default_factory=list)
    activeExceptionEvents: int = 0
    resolvedExceptionEvents: int = 0


class QueueDepthModel(BaseModel):
    inbound: int
    stagedInbound: int
    stowQueue: int
    stowReady: int
    outbound: int
    outboundPlacement: int = 0
    outboundConveyor: int = 0
    pickQueue: int
    packQueue: int
    shippingQueue: int
    shippingReady: int
    exceptionQueue: int
    waitingInbound: int
    waitingOutbound: int


class OrdersSummaryModel(BaseModel):
    total: int
    backlog: int
    queued: int
    allocated: int
    picking: int
    packing: int
    readyToShip: int
    shipped: int
    exception: int
    overdue: int


class InventoryStateSummaryModel(BaseModel):
    received: int
    staged: int
    stored: int
    reserved: int
    picked: int
    packed: int
    shipped: int
    awaiting_inspection: int = 0


class StockSummaryModel(BaseModel):
    primary: int
    buffer: int


class SlottingModel(BaseModel):
    weightedAssignedDistance: float
    randomBaselineDistance: float
    gainPercent: float
    lastPolicyRefreshTick: int = 0
    optimizationCadenceTicks: int = 0
    stockoutRiskCount: int = 0
    fastPickFillPercent: float = 0.0


class StockoutRiskModel(BaseModel):
    itemType: str
    forecastDemandUnits: float
    availableUnits: int
    fastPickUnits: int
    recommendedFastPickUnits: int
    riskScore: float
    riskLevel: str


class ItemStorageProfileModel(BaseModel):
    itemType: str
    demandVelocityPerHour: float
    replenishmentPressure: float
    targetLocationClass: str
    fastPickTargetUnits: int
    fastPickUnits: int
    coPickAnchor: str = ""
    stockoutRisk: float


class StoragePolicySummaryModel(BaseModel):
    lastRefreshTick: int
    optimizationCadenceTicks: int
    locationClassUtilization: dict[str, int] = Field(default_factory=dict)
    stockByLocationClass: dict[str, int] = Field(default_factory=dict)
    stockoutRisks: list[StockoutRiskModel] = Field(default_factory=list)
    itemProfiles: list[ItemStorageProfileModel] = Field(default_factory=list)


class MetricsModel(BaseModel):
    inboundReceived: int
    outboundCompleted: int
    replenishmentsCompleted: int
    totalThroughput: int
    totalRobotDistance: int
    packagesInTransit: int
    robotsActive: int
    cbsConflictsResolved: int
    totalReplans: int
    avgNodesExpanded: float
    longestPath: int
    queueDepth: QueueDepthModel
    racksAtThreshold: int
    throughputHistory: list[dict]
    bufferUtilizationHistory: list[dict]
    robotUtilization: list[RobotUtilizationModel]
    stockSummary: StockSummaryModel
    avgRobotUtilization: float
    onTimeCompletionRate: float = 0.0
    chargingUptime: float = 0.0
    failureRecoveryTime: float = 0.0
    chargingQueueDepth: int = 0
    fleetHealthSummary: dict[str, int] = Field(default_factory=dict)
    workflowCounts: dict[str, int] = Field(default_factory=dict)
    slotting: SlottingModel
    workerUtilization: list[dict] = Field(default_factory=list)
    avgWorkerUtilization: float = 0.0
    workerBottleneckTicks: int = 0
    manualExceptionsHandled: int = 0


class EventModel(BaseModel):
    id: str
    tick: int
    timeSeconds: float
    level: Literal["info", "warning", "error", "success"] = "info"
    category: str
    message: str


class InfluenceRecordModel(BaseModel):
    """Why a robot currently waits, yields, follows, or was assigned."""

    robotId: int
    kind: Literal[
        "blocked_by",
        "yields_to",
        "follows",
        "holds_corridor",
        "assigned_because",
        "charging_ahead",
        "sla",
    ]
    otherRobotId: Optional[int] = None
    corridorId: Optional[str] = None
    summary: str
    factors: list[str] = Field(default_factory=list)


class FrameResponse(BaseModel):
    snapshotId: int
    generatedAtMs: int
    currentTick: int
    simulationSeconds: float
    dockModes: dict[str, Literal["idle", "delivery", "pickup"]]
    robots: list[RobotModel]
    workers: list[WorkerModel]
    inboundQueue: list[QueuePackageModel]
    inboundFlow: InboundFlowModel
    outboundFlow: OutboundFlowModel
    stagedInbound: list[QueuePackageModel]
    outboundQueue: list[QueueOrderModel]
    activeInboundTrucks: list[InboundTruckModel] = Field(default_factory=list)
    waitingInboundTrucks: list[InboundTruckModel] = Field(default_factory=list)
    outboundBacklogSummary: OutboundBacklogSummaryModel = Field(default_factory=lambda: OutboundBacklogSummaryModel(orderCount=0, lineCount=0))
    activeShippingWaves: list[ShippingWaveModel] = Field(default_factory=list)
    dockAssignments: list[DockAssignmentModel] = Field(default_factory=list)
    primaryRacks: list[CompactRackModel]
    bufferRacks: list[CompactRackModel]
    safetySummary: SafetySummaryModel
    corridors: list[CorridorOccupancyModel] = Field(default_factory=list)
    arcadeHeldRobotId: Optional[int] = None


class DashboardResponse(BaseModel):
    currentTick: int
    simulationSeconds: float
    dockModes: dict[str, Literal["idle", "delivery", "pickup"]]
    warehouse: WarehouseModel
    primaryRacks: list[RackModel]
    bufferRacks: list[RackModel]
    inboundQueue: list[QueuePackageModel]
    inboundFlow: InboundFlowModel
    outboundFlow: OutboundFlowModel
    stagedInbound: list[QueuePackageModel]
    outboundQueue: list[QueueOrderModel]
    waitingInbound: list[QueuePackageModel]
    waitingOutbound: list[QueueOrderModel]
    activeInboundTrucks: list[InboundTruckModel] = Field(default_factory=list)
    waitingInboundTrucks: list[InboundTruckModel] = Field(default_factory=list)
    outboundBacklogSummary: OutboundBacklogSummaryModel = Field(default_factory=lambda: OutboundBacklogSummaryModel(orderCount=0, lineCount=0))
    activeShippingWaves: list[ShippingWaveModel] = Field(default_factory=list)
    dockAssignments: list[DockAssignmentModel] = Field(default_factory=list)
    stations: list[StationModel]
    workers: list[WorkerModel]
    queueAges: dict[str, float]
    ordersSummary: OrdersSummaryModel
    inventoryStateSummary: InventoryStateSummaryModel
    storagePolicy: StoragePolicySummaryModel
    controlSummary: ControlSummaryModel
    analyticsSummary: AnalyticsSummaryModel
    trafficSummary: TrafficSummaryModel
    safetySummary: SafetySummaryModel
    exceptionSummary: ExceptionSummaryModel
    congestionHeatmap: list[HeatmapCellModel] = Field(default_factory=list)
    packageLocations: dict[str, PackageLocationModel] = Field(default_factory=dict)
    popularity: dict[str, int]
    metrics: MetricsModel
    eventLog: list[EventModel] = Field(default_factory=list)
    decisionLog: list[DecisionEventModel] = Field(default_factory=list)
    influences: list[InfluenceRecordModel] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    paused: bool
    speed: float
    currentTick: int


class OrchestrationRobotModel(BaseModel):
    id: int
    state: str
    cell: CellModel
    homeCell: CellModel
    assignedTaskId: Optional[str] = None
    goalCell: Optional[CellModel] = None
    chargingTargetCell: Optional[CellModel] = None
    batteryLevelPercent: float
    batteryStatus: str
    healthStatus: str
    blockedTicks: int = 0
    blockageReason: str = ""
    carryingPackageId: Optional[str] = None


class OrchestrationTaskModel(BaseModel):
    id: str
    type: str
    itemType: str
    status: str
    assignedRobotId: Optional[int] = None
    packageId: Optional[str] = None
    orderId: Optional[str] = None
    pickupCell: Optional[CellModel] = None
    depositCell: Optional[CellModel] = None


class OrchestrationStationModel(BaseModel):
    id: str
    type: str
    queueDepth: int
    activeWorkId: Optional[str] = None
    assignedWorkerId: Optional[str] = None
    laborState: str
    queueBlockedByWorker: bool = False


class OrchestrationChargeSlotModel(BaseModel):
    cell: CellModel
    dedicatedRobotId: int
    occupiedByRobotId: Optional[int] = None
    queueCell: Optional[CellModel] = None


class OrchestrationBacklogModel(BaseModel):
    inboundQueue: int = 0
    stowQueue: int = 0
    stowReady: int = 0
    waitingInbound: int = 0
    outboundQueue: int = 0
    waitingOutbound: int = 0
    outboundPlacement: int = 0
    outboundConveyor: int = 0
    shippingReady: int = 0


class OrchestrationTrafficModel(BaseModel):
    blockedMoves: int = 0
    waitTicks: int = 0
    routeChurn: int = 0
    activeChokeReservations: int = 0
    congestionHotspots: list[HeatmapCellModel] = Field(default_factory=list)
    corridors: list[CorridorOccupancyModel] = Field(default_factory=list)


class OrchestrationPolicyModel(BaseModel):
    scenarioId: str = ""
    policyId: str = ""
    dispatchStrategyId: str = ""
    trafficStrategyId: str = ""
    plannerStrategyId: str = ""
    chargeStrategyId: str = ""
    recoveryManagerService: str = ""


class OrchestrationSnapshotResponse(BaseModel):
    snapshotId: int
    generatedAtMs: int
    currentTick: int
    simulationSeconds: float
    backlog: OrchestrationBacklogModel = Field(default_factory=OrchestrationBacklogModel)
    robots: list[OrchestrationRobotModel] = Field(default_factory=list)
    tasks: list[OrchestrationTaskModel] = Field(default_factory=list)
    stations: list[OrchestrationStationModel] = Field(default_factory=list)
    chargeSlots: list[OrchestrationChargeSlotModel] = Field(default_factory=list)
    traffic: OrchestrationTrafficModel = Field(default_factory=OrchestrationTrafficModel)
    policies: OrchestrationPolicyModel = Field(default_factory=OrchestrationPolicyModel)


class ScenarioPresetModel(BaseModel):
    id: str
    label: str
    description: str
    defaultSeed: int
    parameters: dict[str, Any] = Field(default_factory=dict)


class PolicyPresetModel(BaseModel):
    id: str
    label: str
    description: str
    plugins: dict[str, str] = Field(default_factory=dict)
    tuning: dict[str, Any] = Field(default_factory=dict)


class ScenarioCatalogResponse(BaseModel):
    defaultScenarioId: str
    defaultPolicyId: str
    scenarios: list[ScenarioPresetModel] = Field(default_factory=list)
    policies: list[PolicyPresetModel] = Field(default_factory=list)


class ComparisonMetricDeltaModel(BaseModel):
    metric: str
    baseline: float
    candidate: float
    delta: float


class ScenarioComparisonResponse(BaseModel):
    scenarioId: str
    seed: int
    baselinePolicyId: str
    candidatePolicyId: str
    baselineReport: dict
    candidateReport: dict
    deltas: list[ComparisonMetricDeltaModel] = Field(default_factory=list)


class StudioAnalysisResponse(BaseModel):
    sessionId: str
    facilityConfig: dict[str, Any]
    scheduleInput: dict[str, Any]
    recommendedRobots: dict[str, Any]
    manualReport: dict[str, Any]
    automatedReport: dict[str, Any]
    roiProjection: dict[str, Any]
    comparisonDeltas: list[dict[str, Any]]


class ExperimentArtifactResponse(BaseModel):
    artifactVersion: int
    artifactId: str
    seed: int
    scenario: dict[str, Any]
    policy: dict[str, Any]
    runConfig: dict[str, Any]
    simulation: dict[str, Any]
    summary: dict[str, Any]
    metrics: dict[str, Any]
    ordersSummary: dict[str, Any]
    inventoryStateSummary: dict[str, Any]
    queueAges: dict[str, Any]
    controlSummary: dict[str, Any]
    analyticsSummary: dict[str, Any]
    trafficSummary: dict[str, Any]
    safetySummary: dict[str, Any]
    exceptionSummary: dict[str, Any]
    eventLog: list[dict[str, Any]] = Field(default_factory=list)
    benchmarkReport: dict[str, Any]


class RobotCommandRequest(BaseModel):
    direction: Optional[str] = None
    cell: Optional[CellModel] = None
