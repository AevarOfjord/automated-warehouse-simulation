from __future__ import annotations

from typing import Literal, Optional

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


class RackModel(BaseModel):
    id: str
    label: str
    itemType: str = ""
    colStart: int
    rowStart: int
    colEnd: int
    rowEnd: int
    popularityRank: int = 0
    stockLevel: int = 0
    slots: list[SlotModel]


class CompactRackModel(BaseModel):
    id: str
    stockLevel: int = 0
    slots: list[SlotModel]


class TruckDockModel(BaseModel):
    id: str
    label: str
    colStart: int
    rowStart: int
    width: int
    height: int
    handoffCells: list[CellModel] = Field(default_factory=list)
    serviceCells: list[CellModel] = Field(default_factory=list)


class WarehouseModel(BaseModel):
    width: int
    height: int
    cellSize: int
    canvasWidth: int
    canvasHeight: int
    truckDocks: list[TruckDockModel]
    parkingSpots: list[CellModel]


class QueuePackageModel(BaseModel):
    id: str
    itemType: str


class QueueOrderModel(BaseModel):
    id: str
    itemType: str


class RobotTaskModel(BaseModel):
    type: str


class CarryingPackageModel(BaseModel):
    id: str
    itemType: str


class RobotModel(BaseModel):
    id: int
    color: str
    cell: CellModel
    homeCell: Optional[CellModel] = None   # static, omitted from frame snapshots
    plannedPath: list[CellModel]
    pixelPos: PixelPointModel
    targetPixelPos: PixelPointModel
    task: Optional[RobotTaskModel] = None
    carryingPackage: Optional[CarryingPackageModel] = None


class HistoryPointModel(BaseModel):
    time: float
    value: Optional[float] = None
    throughput: Optional[float] = None


class RobotUtilizationModel(BaseModel):
    id: int
    utilization: float


class QueueDepthModel(BaseModel):
    inbound: int
    outbound: int
    waitingInbound: int
    waitingOutbound: int


class StockSummaryModel(BaseModel):
    primary: int
    buffer: int


class SlottingModel(BaseModel):
    weightedAssignedDistance: float
    randomBaselineDistance: float
    gainPercent: float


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
    slotting: SlottingModel


class EventModel(BaseModel):
    id: str
    tick: int
    timeSeconds: float
    level: Literal["info", "warning", "error", "success"] = "info"
    category: str
    message: str


class FrameResponse(BaseModel):
    snapshotId: int
    generatedAtMs: int
    currentTick: int
    simulationSeconds: float
    dockModes: dict[str, Literal["idle", "delivery", "pickup"]]
    robots: list[RobotModel]
    inboundQueue: list[QueuePackageModel]
    outboundQueue: list[QueueOrderModel]
    primaryRacks: list[CompactRackModel]
    bufferRacks: list[CompactRackModel]


class DashboardResponse(BaseModel):
    currentTick: int
    simulationSeconds: float
    dockModes: dict[str, Literal["idle", "delivery", "pickup"]]
    warehouse: WarehouseModel
    primaryRacks: list[RackModel]
    bufferRacks: list[RackModel]
    inboundQueue: list[QueuePackageModel]
    outboundQueue: list[QueueOrderModel]
    waitingInbound: list[QueuePackageModel]
    waitingOutbound: list[QueueOrderModel]
    popularity: dict[str, int]
    metrics: MetricsModel
    eventLog: list[EventModel] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    paused: bool
    speed: float
    currentTick: int
