"""In-simulation domain records (not HTTP/API Pydantic models).

Canonical home for package/order/task/robot/worker state used by WarehouseSimulation.
API contracts live in backend.domain.models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PackageRecord:
    id: str
    item_type: str
    location: str
    inventory_state: str = "received"
    order_id: str = ""
    slot_id: str = ""
    robot_id: int = -1
    created_at: int = 0
    queue_entered_at: int = 0
    waiting_for_slot: bool = False
    waiting_logged: bool = False
    storage_class: str = ""
    exception_return_queue: str = ""
    labeled: bool = False
    scanned: bool = False
    pickup_confirmed: bool = False
    checkout_scanned: bool = False
    bin_id: str = ""
    loop_cycles: int = 0
    target_dock_id: str = ""
    target_dock_cell: Optional[dict] = None
    target_worker_id: str = ""
    request_state: str = "queued"
    source_truck_id: str = ""
    wave_id: str = ""


@dataclass
class OrderLineRecord:
    item_type: str
    quantity: int = 1
    allocated_quantity: int = 0
    picked_quantity: int = 0
    shipped_quantity: int = 0
    target_dock_id: str = ""
    target_dock_cell: Optional[dict] = None
    target_worker_id: str = ""
    request_state: str = "queued"


@dataclass
class OrderRecord:
    id: str
    priority: str
    created_at: int = 0
    status: str = "backlog"
    line_items: list[OrderLineRecord] = field(default_factory=list)
    sla_tick: int = 0
    allocated_at: int = -1
    picking_at: int = -1
    packing_at: int = -1
    ready_to_ship_at: int = -1
    shipped_at: int = -1
    queue_entered_at: int = 0
    waiting_for_stock: bool = False
    waiting_logged: bool = False
    wave_id: str = ""
    target_dock_id: str = ""
    source_shift: str = ""

    @property
    def item_type(self) -> str:
        return self.line_items[0].item_type if self.line_items else ""


@dataclass
class TaskRecord:
    id: str
    type: str
    item_type: str
    package_id: str = ""
    order_id: str = ""
    source_slot_id: str = ""
    target_slot_id: str = ""
    target_rack_id: str = ""
    pickup_options: list[dict] = field(default_factory=list)
    deposit_options: list[dict] = field(default_factory=list)
    pickup_cell: Optional[dict] = None
    deposit_cell: Optional[dict] = None
    assigned_robot_id: int = -1
    status: str = "PENDING"
    created_at: int = 0
    assigned_at: int = -1
    completed_at: int = -1


@dataclass
class InboundManifestEntry:
    package_id: str
    item_type: str


@dataclass
class InboundTruckRecord:
    id: str
    shift_name: str
    eta_tick: int
    arrival_tick: int = -1
    assigned_dock_id: str = ""
    state: str = "scheduled"
    manifest: list[InboundManifestEntry] = field(default_factory=list)
    remaining_package_count: int = 0


@dataclass
class ShippingWaveRecord:
    id: str
    truck_id: str
    shift_name: str
    release_tick: int
    state: str = "scheduled"
    assigned_dock_id: str = ""
    target_ship_count: int = 0
    order_ids: list[str] = field(default_factory=list)


@dataclass
class RobotRecord:
    id: int
    color: str
    cell: dict
    home_cell: dict
    state: str = "IDLE"
    task_id: str = ""
    path: list[dict] = field(default_factory=list)
    planned_path: list[dict] = field(default_factory=list)
    carrying_package_id: str = ""
    action_timer: int = 0
    move_timer: int = 0
    # Where the map draws the robot: it glides through these cell centres to the cell the robot holds.
    drawn_at: Optional[tuple[float, float]] = None
    drawn_route: list[dict] = field(default_factory=list)
    total_distance_traveled: int = 0
    tasks_completed: int = 0
    busy_ticks: int = 0
    battery_level: float = 100.0
    battery_status: str = "ready"
    health_status: str = "ok"
    health_fault: str = ""
    blocked_ticks: int = 0
    last_blockage_reason: str = ""
    fault_started_at: int = -1
    recovery_tick: int = -1
    maintenance_remaining_ticks: int = 0
    charging_assignment: Optional[dict] = None
    charging_queue_assignment: Optional[dict] = None
    current_task_started_at: int = -1
    current_task_deadline_tick: int = -1
    recovery_durations: list[int] = field(default_factory=list)
    dispatch_role: str = "flex"  # "inbound" | "outbound" | "flex"
    control_mode: str = "wcs"  # "wcs" | "arcade"
    arcade_command: Optional[dict] = None


@dataclass
class StationRecord:
    id: str
    label: str
    type: str
    queue_cells: list[dict]
    service_cells: list[dict]
    service_time_ticks: int
    queue_ids: list[str] = field(default_factory=list)
    active_work_id: str = ""
    remaining_service_ticks: int = 0
    processed_count: int = 0
    assigned_worker_id: str = ""
    labor_blocked_ticks: int = 0
    shared_area_blocked: bool = False


@dataclass
class WorkerRecord:
    id: str
    name: str
    role: str
    cell: dict
    station_id: str = ""
    station_type: str = ""
    dock_id: str = ""
    handled_dock_cells: list[dict] = field(default_factory=list)
    handled_conveyor_cells: list[dict] = field(default_factory=list)
    walk_cells: list[dict] = field(default_factory=list)
    pickup_cells: list[dict] = field(default_factory=list)
    dropoff_cells: list[dict] = field(default_factory=list)
    state: str = "available"
    current_work_id: str = ""
    current_package_id: str = ""
    current_action: str = "idle"
    target_cell: Optional[dict] = None
    handoff_cell: Optional[dict] = None
    action_from_cell: Optional[dict] = None
    action_started_at_tick: int = -1
    action_remaining_ticks: int = 0
    action_total_ticks: int = 0
    facing: str = "north"
    efficiency: float = 1.0
    busy_ticks: int = 0
    break_remaining_ticks: int = 0
    manual_exceptions_handled: int = 0
