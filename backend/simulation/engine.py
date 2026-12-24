from __future__ import annotations

import logging
import random
import time
from typing import Any, Optional

from backend.orchestration.core import WarehouseControlSystem
from backend.simulation.arcade import ArcadeController, ArcadeError

logger = logging.getLogger(__name__)
from .layout import (
    CELL_SIZE, DEFAULT_FLEET_SIZE, GRID_HEIGHT, GRID_WIDTH,
    RECEIVING_STATION, STOW_STATION, PICK_STATION, PACK_STATION, SHIPPING_STATION,
    EXCEPTION_STATION,
    build_buffer_racks, build_navigability_grid, build_primary_racks, build_warehouse,
)
from .pathfinding import _steps_to_goal, cell_key
from .planner import PlanPathsRequest, PlannerEnvironment, PlannerTrafficState
from backend.orchestration.plan_order import PlannedOrder
from backend.domain.policies import policy_bundle
from backend.domain.scenarios import scenario_profile
from .records import (
    InboundManifestEntry,
    InboundTruckRecord,
    OrderLineRecord,
    OrderRecord,
    PackageRecord,
    RobotRecord,
    ShippingWaveRecord,
    StationRecord,
    TaskRecord,
    WorkerRecord,
)

# Re-export records so existing `from backend.simulation.engine import PackageRecord` keeps working.
__all__ = [
    "InboundManifestEntry",
    "InboundTruckRecord",
    "OrderLineRecord",
    "OrderRecord",
    "PackageRecord",
    "RobotRecord",
    "ShippingWaveRecord",
    "StationRecord",
    "TaskRecord",
    "WorkerRecord",
    "WarehouseSimulation",
]


ITEM_TYPES = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]
ROBOT_COLORS = [
    "#d85a30",
    "#1d9e75",
    "#4c49c9",
    "#b5397b",
    "#0f6f8f",
    "#cc7a22",
    "#2277a3",
    "#7b4db3",
    "#2f8c4f",
    "#a34258",
    "#2f6ec8",
    "#8e5d2a",
    "#8a2d10",
    "#0b5d43",
    "#23206e",
    "#6d1c48",
    "#063f52",
    "#7a4509",
    "#0e4560",
    "#472a70",
    "#14522a",
    "#5f1f2e",
    "#143c82",
    "#523312",
]
POPULARITY = {"A": 40, "B": 90, "C": 40, "D": 91, "E": 83, "F": 85, "G": 73, "H": 10, "I": 7, "J": 55}
INVENTORY_STATES = ("received", "staged", "stored", "reserved", "picked", "packed", "shipped", "awaiting_inspection")
LEGAL_INVENTORY_TRANSITIONS: dict[str, frozenset[str]] = {
    "received": frozenset({"staged", "reserved", "awaiting_inspection"}),
    "staged": frozenset({"stored", "reserved", "awaiting_inspection"}),
    "stored": frozenset({"reserved", "awaiting_inspection"}),
    "reserved": frozenset({"picked", "awaiting_inspection"}),
    "picked": frozenset({"packed", "awaiting_inspection"}),
    "packed": frozenset({"shipped", "awaiting_inspection"}),
    "shipped": frozenset(),
    "awaiting_inspection": frozenset({"received", "staged", "stored", "picked", "packed", "shipped"}),
}
ORDER_STATUSES = ("backlog", "queued", "allocated", "picking", "packing", "ready_to_ship", "shipped", "exception")
SHIFT_NAMES = ("morning", "day", "evening")
NORMAL_STORAGE_CLASSES = ("fast_pick", "reserve", "overflow")
SPECIAL_STORAGE_CLASSES = ("quarantine", "exception_inventory")
TICK_RATE = 10
TICKS_PER_CELL = 5
CONVEYOR_TICKS_PER_CELL = TICKS_PER_CELL * 2
INBOUND_CONVEYOR_TICKS_PER_CELL = max(1, CONVEYOR_TICKS_PER_CELL // 2)
PICKUP_DURATION = 10
DEPOSIT_DURATION = 10
TURN_PENALTY_TICKS = 1
CARRYING_MOVE_TICKS = 1
DEGRADED_MOVE_TICKS = 2
SLOW_ZONE_MOVE_TICKS = 1
OUTBOUND_UNLOAD_INTERVAL = 4
RECEIVING_SERVICE_DURATION = 8
STOW_SERVICE_DURATION = 8
PICK_SERVICE_DURATION = 8
PACK_SERVICE_DURATION = 10
SHIPPING_SERVICE_DURATION = 6
EXCEPTION_SERVICE_DURATION = 10
INBOUND_UNLOAD_INTERVAL = 2
DOCK_WORKER_MOVE_TICKS = 4
DOCK_WORKER_PICK_TICKS = 4
DOCK_WORKER_PLACE_TICKS = 4
DOCK_WORKER_TURN_TICKS = 2
INITIAL_STOCK_PER_RACK = 2
REPLENISHMENT_THRESHOLD = 2
# Promise window from wave release to shipped, in simulated seconds. Sized against
# measured release-to-ship times (roughly 32-155 s) so on-time rate can move both ways.
ORDER_SLA_SECONDS = {"rush": 60, "normal": 90}
MAX_SIMULTANEOUS_REPLENISH = 4
MAX_TASKS_IN_FLIGHT = 18
MAX_EVENT_LOG = 50
MAX_DECISION_LOG = 50
REPEAT_DECISION_TICKS = 100
METRICS_SNAPSHOT_INTERVAL = 50
THROUGHPUT_WINDOW = 600
VISIBLE_PATH_CELLS = 12
# Prune completed tasks from the list after this many ticks to prevent unbounded growth
TASK_PRUNE_INTERVAL = 200
BATTERY_LOW_THRESHOLD = 35.0
BATTERY_CRITICAL_THRESHOLD = 20.0
BATTERY_RESUME_THRESHOLD = 85.0
BATTERY_MOVE_DRAIN = 0.0333  # ~3000 cell moves per full charge
BATTERY_CARRYING_DRAIN = 0.0
BATTERY_BUSY_DRAIN = 0.04
BATTERY_IDLE_DRAIN = 0.01
BATTERY_CHARGE_RATE = 1.25
BATTERY_TASK_CHARGE_RESERVE = 4.0
BLOCKED_THRESHOLD_TICKS = 8
STUCK_THRESHOLD_TICKS = 18
# Longest a robot lets others go first under a joint plan before that plan is dropped.
PLANNED_WAIT_LIMIT_TICKS = 40
DEGRADED_RECOVERY_TICKS = 120
CHOKE_POINT_COST = 1.6
HOTSPOT_CLEARANCE_CELLS = 2
OUTBOUND_ROBOT_RESERVE = 2
SLOT_CARRY_STEP_WEIGHT = 0.24
UNREACHABLE_STEPS = 10_000
OFFLINE_RECOVERY_TICKS = 180
MAINTENANCE_RECOVERY_TICKS = 200
REPLAN_MIN_INTERVAL_TICKS = 6
STORAGE_POLICY_INTERVAL_TICKS = 60
DEMAND_HISTORY_WINDOW_TICKS = 900
FORECAST_WINDOW_TICKS = 900
WORKER_BREAK_CHECK_INTERVAL = 45
WORKER_BREAK_DURATION_TICKS = 18
WORKER_EXCEPTION_PROBABILITY = 0.05
PACK_DELAY_PROBABILITY = 0.18
PACK_DELAY_TICKS = 8
WORKER_PRIORITY_CROSSING_INTERVAL = 28
WORKER_PRIORITY_CROSSING_DURATION = 8


class WarehouseSimulation:
    def __init__(self, control_system: Optional[WarehouseControlSystem] = None) -> None:
        self.control_system = control_system or WarehouseControlSystem()
        self.reset()

    def reset(
        self,
        seed: int = 1337,
        scenario_id: str = "normal_day",
        policy_id: str = "balanced",
        fleet_size: int = DEFAULT_FLEET_SIZE,
    ) -> None:
        warehouse = build_warehouse(fleet_size)  # rejects a size the floor has no chargers for
        snapshot_counter = getattr(self, "snapshot_counter", 0)
        self.seed = seed
        self.scenario_id = scenario_id
        self.policy_id = policy_id
        self.scenario_profile = scenario_profile(scenario_id)
        self.policy_bundle = policy_bundle(policy_id)
        self.generator = random.Random(seed)
        self.warehouse = warehouse
        self.navigability = build_navigability_grid()
        self.primary_racks = build_primary_racks()
        self.buffer_racks = build_buffer_racks()
        self.dock_modes = {dock["id"]: "idle" for dock in self.warehouse["truckDocks"]}
        self.current_tick = 0
        self.paused = False
        self.speed_multiplier = 1.0
        self.package_counter = 0
        self.order_counter = 0
        self.task_counter = 0
        self.inbound_mean_seconds = self.scenario_profile.inbound_mean_seconds
        self.outbound_mean_seconds = self.scenario_profile.outbound_mean_seconds
        self.fault_mean_seconds = self.scenario_profile.fault_mean_seconds
        self.worker_exception_probability = self.scenario_profile.worker_exception_probability
        self.pack_delay_probability = self.scenario_profile.pack_delay_probability
        self.pack_delay_ticks = self.scenario_profile.pack_delay_ticks
        self.worker_break_check_interval = self.scenario_profile.worker_break_check_interval
        self.worker_break_duration_ticks = self.scenario_profile.worker_break_duration_ticks
        self.worker_break_chance = self.scenario_profile.worker_break_chance
        self.pack_shipping_break_chance = self.scenario_profile.pack_shipping_break_chance
        self.degraded_throughput_unhealthy_threshold = self.scenario_profile.degraded_throughput_unhealthy_threshold
        self.fault_pause_unhealthy_threshold = self.scenario_profile.fault_pause_unhealthy_threshold
        self.task_deadline_buffer_ticks = self.scenario_profile.task_deadline_buffer_ticks
        self.max_tasks_in_flight = self._task_limit_for_fleet(fleet_size)
        self.replan_min_interval_ticks = self.policy_bundle.replan_min_interval_ticks
        self.storage_policy_interval_ticks = self.policy_bundle.storage_policy_interval_ticks
        self.dock_approach_limit = min(self.scenario_profile.dock_approach_limit, self.policy_bundle.dock_approach_limit)
        self.outbound_requests_per_worker = self.policy_bundle.outbound_requests_per_worker
        self.shift_duration_ticks = max(60, int(round(self.scenario_profile.shift_duration_seconds * TICK_RATE)))
        self.inbound_trucks_per_shift = tuple(self.scenario_profile.inbound_trucks_per_shift)
        self.outbound_backlog_orders_per_shift = tuple(self.scenario_profile.outbound_backlog_orders_per_shift)
        self.shipping_waves_per_shift = tuple(self.scenario_profile.shipping_waves_per_shift)
        self.inbound_manifest_size_range = tuple(self.scenario_profile.inbound_manifest_size_range)
        self.shipping_wave_order_count_range = tuple(self.scenario_profile.shipping_wave_order_count_range)
        self.outbound_order_lines_range = tuple(self.scenario_profile.outbound_order_lines_range)
        self.next_fault_tick = self._next_interval_ticks(self.fault_mean_seconds)
        self.packages: dict[str, PackageRecord] = {}
        self.orders: dict[str, OrderRecord] = {}
        self.inbound_trucks: list[InboundTruckRecord] = []
        self.shipping_waves: list[ShippingWaveRecord] = []
        self.outbound_backlog: list[OrderRecord] = []
        self.shift_schedule_cursor = 0
        self.truck_counter = 0
        self.wave_counter = 0
        self.demand_history: list[tuple[int, str]] = []
        self.storage_policy: dict[str, Any] = {
            "lastRefreshTick": 0,
            "optimizationCadenceTicks": self.storage_policy_interval_ticks,
            "itemProfiles": {},
            "locationClassUtilization": {},
            "stockByLocationClass": {},
            "stockoutRisks": [],
        }
        self.inbound_queue: list[str] = []
        straight_conveyor = next(conveyor for conveyor in self.warehouse["conveyors"] if conveyor["id"] == "CONV-INBOUND")
        loop_conveyor = next(conveyor for conveyor in self.warehouse["conveyors"] if conveyor["id"] == "CONV-LOOP")
        self.outbound_conveyor = next(conveyor for conveyor in self.warehouse["conveyors"] if conveyor["id"] == "CONV-OUTBOUND")
        self.straight_conveyor_cells = [dict(cell) for cell in straight_conveyor["cells"]]
        self.loop_conveyor_cells = [dict(cell) for cell in loop_conveyor["cells"]]
        vertical_outbound_cells = sorted(
            [dict(cell) for cell in self.outbound_conveyor["cells"] if cell["col"] == self.outbound_conveyor["checkoutGateCell"]["col"]],
            key=lambda cell: cell["row"],
        )
        horizontal_outbound_cells = sorted(
            [
                dict(cell)
                for cell in self.outbound_conveyor["cells"]
                if cell["row"] == vertical_outbound_cells[-1]["row"] and cell["col"] != vertical_outbound_cells[-1]["col"]
            ],
            key=lambda cell: cell["col"],
            reverse=True,
        )
        self.outbound_conveyor_cells = vertical_outbound_cells + horizontal_outbound_cells
        self.outbound_placement_cells = sorted(
            [dict(cell) for cell in self.outbound_conveyor.get("placementCells", [])],
            key=lambda cell: (cell["row"], cell["col"]),
        )
        self.straight_conveyor_slots = [""] * len(self.straight_conveyor_cells)
        self.loop_conveyor_slots = [""] * len(self.loop_conveyor_cells)
        self.outbound_conveyor_slots = [""] * len(self.outbound_conveyor_cells)
        self.outbound_placement_slots = [""] * len(self.outbound_placement_cells)
        self.straight_label_gate = dict(straight_conveyor["labelGateCell"])
        self.straight_scan_gate = dict(straight_conveyor["scanGateCell"])
        self.outbound_checkout_gate = dict(self.outbound_conveyor["checkoutGateCell"])
        loop_entry_cell = straight_conveyor.get("loopEntryCell", self.straight_conveyor_cells[0])
        self.loop_injection_watch_cells = [dict(cell) for cell in straight_conveyor.get("loopInjectionWatchCells", [])]
        self.loop_entry_index = next(
            index
            for index, cell in enumerate(self.loop_conveyor_cells)
            if cell == loop_entry_cell
        )
        self.loop_injection_watch_indices = [
            index
            for index, cell in enumerate(self.loop_conveyor_cells)
            if any(cell == watch_cell for watch_cell in self.loop_injection_watch_cells)
        ]
        self.outbound_checkout_index = next(
            index
            for index, cell in enumerate(self.outbound_conveyor_cells)
            if cell == self.outbound_checkout_gate
        )
        self.outbound_handoff_index = len(self.outbound_conveyor_cells) - 1
        self.bin_definitions = {bin_def["id"]: bin_def for bin_def in self.warehouse["bins"]}
        self.bin_queues: dict[str, list[str]] = {bin_id: [] for bin_id in self.bin_definitions}
        self.bin_id_by_face = {
            (bin_def["conveyorFace"]["col"], bin_def["conveyorFace"]["row"]): bin_def["id"]
            for bin_def in self.warehouse["bins"]
        }
        self.bin_loop_index = {
            bin_def["id"]: next(
                index
                for index, cell in enumerate(self.loop_conveyor_cells)
                if cell == bin_def["conveyorFace"]
            )
            for bin_def in self.warehouse["bins"]
        }
        self.inbound_unload_cooldown = 0
        self.outbound_unload_cooldown = 0
        self.inbound_conveyor_cooldown = 0
        self.outbound_conveyor_cooldown = 0
        self.inbound_saturation_ticks = 0
        self.persistent_inbound_hold = False
        self.persistent_inbound_hold_threshold = max(8, len(self.loop_conveyor_cells))
        self.controller_hold_inbound = False
        self.controller_inbound_release_interval = INBOUND_UNLOAD_INTERVAL
        self.controller_loop_metering_gap = 1
        self.controller_delay_outbound_retrieval = False
        self.controller_prefer_store_tasks = False
        self.controller_prefer_retrieve_tasks = False
        self.predictive_flow_control: dict[str, Any] = {}
        self.dispatch_strategy_config: dict[str, Any] = {}
        self.traffic_strategy_config: dict[str, Any] = {}
        self.staged_inbound: list[str] = []
        self.stow_queue: list[str] = []
        self.stow_ready_queue: list[str] = []
        self.pick_queue: list[str] = []
        self.pack_queue: list[str] = []
        self.shipping_queue: list[str] = []
        self.shipping_ready_queue: list[str] = []
        self.exception_queue: list[str] = []
        self.outbound_queue: list[OrderRecord] = []
        self.waiting_inbound: list[str] = []
        self.waiting_outbound: list[OrderRecord] = []
        self.tasks: list[TaskRecord] = []
        self.robots = [
            RobotRecord(index, ROBOT_COLORS[index], dict(home), dict(home))
            for index, home in enumerate(self.warehouse["parkingSpots"])
        ]
        self._assign_dispatch_roles()
        self.stations = self._build_stations()
        self.workers = self._build_workers()
        self.event_log: list[dict[str, Any]] = []
        self.decision_log: list[dict[str, Any]] = []
        # Both logs are trimmed, so their length cannot make an entry id unique.
        self.log_sequence = 0
        self.metrics = {
            "inboundReceived": 0,
            "outboundCompleted": 0,
            "replenishmentsCompleted": 0,
            "ordersDue": 0,
            "totalThroughput": 0,
            "totalRobotDistance": 0,
            "packagesInTransit": 0,
            "robotsActive": 0,
            "cbsConflictsResolved": 0,
            "totalReplans": 0,
            "avgNodesExpanded": 0.0,
            "longestPath": 0,
            "queueDepth": {
                "inbound": 0,
                "stagedInbound": 0,
                "stowQueue": 0,
                "stowReady": 0,
                "outbound": 0,
                "pickQueue": 0,
                "packQueue": 0,
                "shippingQueue": 0,
                "shippingReady": 0,
                "exceptionQueue": 0,
                "waitingInbound": 0,
                "waitingOutbound": 0,
            },
            "racksAtThreshold": 0,
            "throughputHistory": [{"time": 0.0, "throughput": 0.0}],
            "bufferUtilizationHistory": [{"time": 0.0, "value": 0.0}],
            "robotUtilization": [{"id": robot.id, "utilization": 0.0} for robot in self.robots],
            "workerUtilization": [],
            "stockSummary": {"primary": 0, "buffer": 0},
            "avgRobotUtilization": 0.0,
            "avgWorkerUtilization": 0.0,
            "onTimeCompletionRate": 0.0,
            "chargingUptime": 100.0,
            "failureRecoveryTime": 0.0,
            "chargingQueueDepth": 0,
            "fleetHealthSummary": {},
            "workerBottleneckTicks": 0,
            "manualExceptionsHandled": 0,
            "workflowCounts": {
                "received": 0,
                "staged": 0,
                "stowReady": 0,
                "stored": 0,
                "picked": 0,
                "packed": 0,
                "readyToShip": 0,
                "shipped": 0,
                "exception": 0,
            },
            "slotting": {
                "weightedAssignedDistance": 9347.0,
                "randomBaselineDistance": 9987.6,
                "gainPercent": 6.4,
                "lastPolicyRefreshTick": 0,
                "optimizationCadenceTicks": self.storage_policy_interval_ticks,
                "stockoutRiskCount": 0,
                "fastPickFillPercent": 0.0,
            },
        }
        self.completed_outbound_ticks: list[int] = []
        self.failure_recovery_durations: list[int] = []
        self.exception_events = []
        self.zone_policies = []
        self.dock_busy_ticks = {dock["id"]: 0 for dock in self.warehouse["truckDocks"]}
        self.degraded_throughput_mode = False
        self.recent_fault_count = 0
        self.traffic_heat: dict[tuple[int, int], float] = {}
        self.blocked_moves = 0
        self.wait_ticks = 0
        self.route_churn = 0
        self.active_choke_reservations = 0
        self.needs_replan = True
        self.urgent_replan = False
        self.last_replan_tick = -self.replan_min_interval_ticks
        # Fast lookup structures — built once, maintained incrementally
        self._slot_by_id: dict[str, dict] = {}
        self._rack_by_slot_id: dict[str, dict] = {}
        self._travel_cost_cache: dict[tuple[int, int, int, int], int] = {}
        self._route_steps_cache: dict[tuple[int, int], dict[tuple[int, int], int]] = {}
        self._one_way_aisles_cache: list[dict] = []
        self._choke_point_set: set[tuple[int, int]] = set()
        self._dock_buffer_cell_set: set[tuple[int, int]] = set()
        self._dock_cell_to_id: dict[tuple[int, int], str] = {}
        self._active_tasks_by_package_id: dict[str, str] = {}
        self._active_tasks_by_order_id: dict[str, set[str]] = {}
        self.snapshot_counter = snapshot_counter
        self.control_system.attach(self)
        self.arcade = getattr(self, "arcade", None) or ArcadeController()
        self._build_slot_index()
        self._build_traffic_index()
        self.control_system.reset_state()
        self.planned_order = PlannedOrder()
        if hasattr(self, "planner"):
            self.planner.close()
        self.planner = self.control_system.build_planner()

        self._seed_shift_schedule()
        self._seed_initial_state()
        self._apply_scenario_post_seed()
        self.control_system.refresh_inventory_truth(force_storage_policy=True)
        self.control_system.update_predictive_flow()
        self._push_event("info", "system", "Python FastAPI simulation core initialized")
        self._update_metrics()
        logger.info(
            "Simulation reset – seed=%s scenario=%s policy=%s robots=%d workers=%d",
            self.seed, self.scenario_id, self.policy_id,
            len(self.robots), len(self.workers),
        )

    def close(self) -> None:
        logger.info("Simulation closed")
        self.planner.close()

    def set_policy(self, policy_id: str) -> None:
        self.policy_id = policy_id
        self.policy_bundle = policy_bundle(policy_id)
        self.max_tasks_in_flight = self._task_limit_for_fleet(self.fleet_size)
        self.replan_min_interval_ticks = self.policy_bundle.replan_min_interval_ticks
        self.storage_policy_interval_ticks = self.policy_bundle.storage_policy_interval_ticks
        self.dock_approach_limit = min(self.scenario_profile.dock_approach_limit, self.policy_bundle.dock_approach_limit)
        self.outbound_requests_per_worker = self.policy_bundle.outbound_requests_per_worker
        self.control_system.reset_state()
        self.planner.close()
        self.planner = self.control_system.build_planner()
        logger.info("Policy updated to '%s'", policy_id)
        self._request_replan(urgent=True)

    def scenario_snapshot(self) -> dict[str, Any]:
        return {
            **self.scenario_profile.as_dict(),
            "seed": self.seed,
        }

    def policy_snapshot(self) -> dict[str, Any]:
        return self.policy_bundle.as_dict()

    def _build_slot_index(self) -> None:
        """Build O(1) slot and rack lookup dicts. Call once on reset."""
        self._slot_by_id.clear()
        self._rack_by_slot_id.clear()
        for rack in [*self.primary_racks, *self.buffer_racks]:
            for slot in rack["slots"]:
                self._slot_by_id[slot["id"]] = slot
                self._rack_by_slot_id[slot["id"]] = rack

    def _build_traffic_index(self) -> None:
        """Build traffic geometry lookup structures once per reset."""
        self._one_way_aisles_cache = list(self.warehouse.get("oneWayAisles", []))
        self._choke_point_set = {(cell["col"], cell["row"]) for cell in self.warehouse.get("chokePoints", [])}
        self._dock_buffer_cell_set.clear()
        self._dock_cell_to_id.clear()

        for dock in self.warehouse["truckDocks"]:
            dock_points = [
                *dock["serviceCells"],
                *dock["handoffCells"],
                *[
                    {"col": dock["colStart"] + offset, "row": dock["rowStart"]}
                    for offset in range(dock["width"])
                ],
            ]
            for cell in dock_points:
                point = (cell["col"], cell["row"])
                self._dock_buffer_cell_set.add(point)
                self._dock_cell_to_id[point] = dock["id"]

        for cell in self.warehouse["receivingStaging"]["serviceCells"]:
            self._dock_buffer_cell_set.add((cell["col"], cell["row"]))

    def _apply_scenario_post_seed(self) -> None:
        if self.scenario_profile.stock_trim_items:
            trim_items = set(self.scenario_profile.stock_trim_items)
            for rack in [*self.primary_racks, *self.buffer_racks]:
                changed = False
                for slot in rack["slots"]:
                    if slot["itemType"] not in trim_items or not slot["packageId"]:
                        continue
                    self.packages.pop(slot["packageId"], None)
                    slot["packageId"] = None
                    changed = True
                if changed:
                    self._update_rack_stock_level(rack)

        for robot_id in self.scenario_profile.initial_low_battery_robot_ids:
            if 0 <= robot_id < len(self.robots):
                robot = self.robots[robot_id]
                robot.battery_level = 24.0 + (robot_id % 4) * 4.0
                robot.battery_status = self._battery_status_for_level(robot.battery_level)
                robot.health_status = "low_battery"
                robot.health_fault = "low_battery"

        for robot_id in self.scenario_profile.initial_degraded_robot_ids:
            if 0 <= robot_id < len(self.robots):
                robot = self.robots[robot_id]
                self._set_robot_health(robot, "degraded", "scenario_degraded", DEGRADED_RECOVERY_TICKS)

    @property
    def fleet_size(self) -> int:
        return len(self.robots)

    def _task_limit_for_fleet(self, fleet_size: int) -> int:
        """Policies state their task limit for the default fleet. It grows and shrinks with the fleet."""
        return max(1, round(self.policy_bundle.max_tasks_in_flight * fleet_size / DEFAULT_FLEET_SIZE))

    def _assign_dispatch_roles(self) -> None:
        """The first third prefers inbound work, the last third outbound, and the rest do both."""
        third = self.fleet_size // 3
        for robot in self.robots:
            if robot.id < third:
                robot.dispatch_role = "inbound"
            elif robot.id >= self.fleet_size - third:
                robot.dispatch_role = "outbound"
            else:
                robot.dispatch_role = "flex"

    def _build_stations(self) -> list[StationRecord]:
        station_specs = [
            ("station-receiving", "Receiving", "receiving", RECEIVING_STATION["queueCells"], RECEIVING_STATION["serviceCells"], RECEIVING_SERVICE_DURATION),
            ("station-stow", "Stow", "stow", STOW_STATION["queueCells"], STOW_STATION["serviceCells"], STOW_SERVICE_DURATION),
            ("station-pick", "Pick", "pick", PICK_STATION["queueCells"], PICK_STATION["serviceCells"], PICK_SERVICE_DURATION),
            ("station-pack", "Pack", "pack", PACK_STATION["queueCells"], PACK_STATION["serviceCells"], PACK_SERVICE_DURATION),
            ("station-shipping", "Shipping", "shipping", SHIPPING_STATION["queueCells"], SHIPPING_STATION["serviceCells"], SHIPPING_SERVICE_DURATION),
            (
                "station-exception",
                "Exception",
                "exception",
                EXCEPTION_STATION["queueCells"],
                EXCEPTION_STATION["serviceCells"],
                EXCEPTION_SERVICE_DURATION,
            ),
        ]
        return [
            StationRecord(
                id=station_id,
                label=label,
                type=station_type,
                queue_cells=[dict(cell) for cell in queue_cells],
                service_cells=[dict(cell) for cell in service_cells],
                service_time_ticks=service_time_ticks,
            )
            for station_id, label, station_type, queue_cells, service_cells, service_time_ticks in station_specs
        ]

    def _build_workers(self) -> list[WorkerRecord]:
        station_assignments = {
            "receiving": "worker-recv-1a",
            "stow": "worker-recv-2a",
            "pick": "worker-ship-1a",
            "pack": "worker-ship-1b",
            "shipping": "worker-ship-2a",
            "exception": "worker-ship-2b",
        }
        for station_type, worker_id in station_assignments.items():
            self._station(station_type).assigned_worker_id = worker_id

        worker_specs = [
            (
                "worker-recv-1a",
                "Alex",
                "receiver",
                "receiving",
                "station-receiving",
                "RECV-1",
                {"col": 1, "row": 22},
                [{"col": 1, "row": 22}, {"col": 2, "row": 22}],
                [{"col": 1, "row": 23}, {"col": 2, "row": 23}],
                [{"col": 1, "row": 21}, {"col": 2, "row": 21}],
                1.0,
            ),
            (
                "worker-recv-1b",
                "Sam",
                "receiver",
                "receiving",
                "station-receiving",
                "RECV-1",
                {"col": 3, "row": 22},
                [{"col": 3, "row": 22}, {"col": 4, "row": 22}],
                [{"col": 3, "row": 23}, {"col": 4, "row": 23}],
                [{"col": 3, "row": 21}, {"col": 4, "row": 21}],
                0.98,
            ),
            (
                "worker-recv-2a",
                "Casey",
                "receiver",
                "receiving",
                "station-receiving",
                "RECV-2",
                {"col": 6, "row": 22},
                [{"col": 6, "row": 22}, {"col": 7, "row": 22}],
                [{"col": 6, "row": 23}, {"col": 7, "row": 23}],
                [{"col": 6, "row": 21}, {"col": 7, "row": 21}],
                0.96,
            ),
            (
                "worker-recv-2b",
                "Riley",
                "receiver",
                "receiving",
                "station-receiving",
                "RECV-2",
                {"col": 8, "row": 22},
                [{"col": 8, "row": 22}, {"col": 9, "row": 22}],
                [{"col": 8, "row": 23}, {"col": 9, "row": 23}],
                [{"col": 8, "row": 21}, {"col": 9, "row": 21}],
                0.95,
            ),
            (
                "worker-ship-1a",
                "Jordan",
                "loader",
                "shipping",
                "station-shipping",
                "SHIP-1",
                {"col": 26, "row": 22},
                [{"col": 26, "row": 22}, {"col": 27, "row": 22}],
                [{"col": 26, "row": 21}, {"col": 27, "row": 21}],
                [{"col": 26, "row": 23}, {"col": 27, "row": 23}],
                0.94,
            ),
            (
                "worker-ship-1b",
                "Taylor",
                "loader",
                "shipping",
                "station-shipping",
                "SHIP-1",
                {"col": 28, "row": 22},
                [{"col": 28, "row": 22}, {"col": 29, "row": 22}],
                [{"col": 28, "row": 21}, {"col": 29, "row": 21}],
                [{"col": 28, "row": 23}, {"col": 29, "row": 23}],
                0.94,
            ),
            (
                "worker-ship-2a",
                "Morgan",
                "loader",
                "shipping",
                "station-shipping",
                "SHIP-2",
                {"col": 31, "row": 22},
                [{"col": 31, "row": 22}, {"col": 32, "row": 22}],
                [{"col": 31, "row": 21}, {"col": 32, "row": 21}],
                [{"col": 31, "row": 23}, {"col": 32, "row": 23}],
                0.93,
            ),
            (
                "worker-ship-2b",
                "Quinn",
                "loader",
                "shipping",
                "station-shipping",
                "SHIP-2",
                {"col": 33, "row": 22},
                [{"col": 33, "row": 22}, {"col": 34, "row": 22}],
                [{"col": 33, "row": 21}, {"col": 34, "row": 21}],
                [{"col": 33, "row": 23}, {"col": 34, "row": 23}],
                0.93,
            ),
        ]
        workers: list[WorkerRecord] = []
        for (
            worker_id,
            name,
            role,
            station_type,
            station_id,
            dock_id,
            cell,
            walk_cells,
            pickup_cells,
            dropoff_cells,
            efficiency,
        ) in worker_specs:
            workers.append(
                WorkerRecord(
                    id=worker_id,
                    name=name,
                    role=role,
                    cell=dict(cell),
                    station_id=station_id,
                    station_type=station_type,
                    dock_id=dock_id,
                    handled_dock_cells=[dict(entry) for entry in pickup_cells],
                    handled_conveyor_cells=[dict(entry) for entry in dropoff_cells],
                    walk_cells=[dict(entry) for entry in walk_cells],
                    pickup_cells=[dict(entry) for entry in pickup_cells],
                    dropoff_cells=[dict(entry) for entry in dropoff_cells],
                    facing="south" if station_type == "receiving" else "north",
                    efficiency=efficiency,
                )
            )
        return workers

    def _station(self, station_type: str) -> StationRecord:
        return next(station for station in self.stations if station.type == station_type)

    def _charging_area(self) -> dict:
        return self.warehouse["chargingArea"]

    def _maintenance_area(self) -> dict:
        return self.warehouse["maintenanceArea"]

    def _request_replan(self, urgent: bool = False) -> None:
        self.needs_replan = True
        self.urgent_replan = self.urgent_replan or urgent

    def _arcade_held(self, robot: RobotRecord) -> bool:
        return getattr(robot, "control_mode", "wcs") == "arcade"

    def _corridor_manager(self):
        return self.control_system.traffic_management_service.corridor_manager

    def take_robot(self, robot_id: int):
        return self.arcade.take(self, robot_id)

    def release_robot(self, robot_id: int):
        return self.arcade.release(self, robot_id)

    def command_robot(self, robot_id: int, *, direction: Optional[str] = None, cell: Optional[dict] = None):
        return self.arcade.command(self, robot_id, direction=direction, cell=cell)

    def _support_zone_cells(self) -> set[tuple[int, int]]:
        support_cells: set[tuple[int, int]] = set()
        for area in (self._charging_area(), self._maintenance_area()):
            for cell in area.get("cells", []):
                support_cells.add((cell["col"], cell["row"]))
        return support_cells

    def _support_safe_navigability(self, allow_cells: Optional[list[dict]] = None) -> list[list[bool]]:
        navigability = [list(row) for row in self.navigability]
        for col, row in self._support_zone_cells():
            navigability[row][col] = False
        for cell in allow_cells or []:
            navigability[cell["row"]][cell["col"]] = True
        return navigability

    def _planner_environment(self, allow_support_cells: Optional[list[dict]] = None) -> PlannerEnvironment:
        return PlannerEnvironment(
            navigability=self._support_safe_navigability(allow_support_cells),
            one_way_aisles=self._one_way_aisles_cache,
            choke_points=self._choke_point_set,
            buffered_cells=self._dock_buffer_cell_set,
            exclusive_segments=self._corridor_manager().exclusive_segments(),
        )

    def _planner_environment_with_stationary_robot_blocks(
        self,
        *,
        exclude_robot_id: Optional[int] = None,
        allow_support_cells: Optional[list[dict]] = None,
    ) -> PlannerEnvironment:
        navigability = self._support_safe_navigability(allow_support_cells)
        for robot in self.robots:
            if exclude_robot_id is not None and robot.id == exclude_robot_id:
                continue
            is_stationary = len(robot.path) <= 1 or robot.state in {"CHARGING", "OFFLINE", "MAINTENANCE"} or self._arcade_held(robot)
            if not is_stationary:
                continue
            cell = robot.cell
            navigability[cell["row"]][cell["col"]] = False
            if self._arcade_held(robot) and len(robot.path) > 1:
                nxt = robot.path[1]
                navigability[nxt["row"]][nxt["col"]] = False
        return PlannerEnvironment(
            navigability=navigability,
            one_way_aisles=self._one_way_aisles_cache,
            choke_points=self._choke_point_set,
            buffered_cells=self._dock_buffer_cell_set,
        )

    def _route_avoiding_stationary_robots_and_cells(
        self,
        robot: RobotRecord,
        goal: dict,
        blocked_cells: Optional[list[dict]] = None,
    ) -> list[dict]:
        environment = self._planner_environment_with_stationary_robot_blocks(
            exclude_robot_id=robot.id,
            allow_support_cells=[robot.cell, goal],
        )
        environment.navigability[robot.cell["row"]][robot.cell["col"]] = True
        environment.navigability[goal["row"]][goal["col"]] = True
        for blocked in blocked_cells or []:
            if blocked == robot.cell or blocked == goal:
                continue
            environment.navigability[blocked["row"]][blocked["col"]] = False
        return self.planner.route_single_agent(robot.cell, goal, environment)

    def _route_avoiding_stationary_robots(self, robot: RobotRecord, goal: dict) -> list[dict]:
        return self._route_avoiding_stationary_robots_and_cells(robot, goal)

    def _one_way_aisles(self) -> list[dict]:
        return self._one_way_aisles_cache

    def _choke_points(self) -> set[tuple[int, int]]:
        return self._choke_point_set

    def _dock_buffer_cells(self) -> set[tuple[int, int]]:
        return self._dock_buffer_cell_set

    def _cell_zone(self, cell: dict) -> str:
        col = cell["col"]
        row = cell["row"]
        if (col, row) in self._dock_buffer_cell_set:
            return "dock"
        if col <= 9:
            return "west"
        if col <= 21:
            return "central"
        if col <= 33:
            return "east"
        return "support"

    def _active_zone_load(self) -> dict[str, int]:
        load = {"west": 0, "central": 0, "east": 0, "dock": 0, "support": 0}
        for robot in self.robots:
            zone = self._cell_zone(robot.cell)
            load[zone] = load.get(zone, 0) + (1 if robot.task_id or robot.state in {"TO_CHARGE", "CHARGING"} else 0)
        return load

    def _record_traffic_heat(self, cell: dict, weight: float = 1.0) -> None:
        key = (cell["col"], cell["row"])
        self.traffic_heat[key] = self.traffic_heat.get(key, 0.0) + weight

    def _decay_traffic_heat(self) -> None:
        if self.current_tick % 25 != 0:
            return
        next_heat: dict[tuple[int, int], float] = {}
        for key, value in self.traffic_heat.items():
            decayed = value * 0.82
            if decayed >= 0.1:
                next_heat[key] = decayed
        self.traffic_heat = next_heat

    def _cell_congestion_cost(
        self,
        current: dict,
        nxt: dict,
        time_step: int,
        zone_load: Optional[dict[str, int]] = None,
        choke_points: Optional[set[tuple[int, int]]] = None,
        dock_buffer_cells: Optional[set[tuple[int, int]]] = None,
    ) -> float:
        key = (nxt["col"], nxt["row"])
        cost = self.traffic_heat.get(key, 0.0)
        choke_points = choke_points or self._choke_point_set
        dock_buffer_cells = dock_buffer_cells or self._dock_buffer_cell_set
        if key in choke_points:
            cost += CHOKE_POINT_COST
        if key in dock_buffer_cells:
            cost += 0.8
        # Discourage entering overloaded support/dock zones when traffic is already dense.
        zone = self._cell_zone(nxt)
        active_zone_count = (zone_load or self._active_zone_load()).get(zone, 0)
        cost += max(0, active_zone_count - 2) * 0.12
        return min(5.0, cost)

    def _dock_approach_load(self) -> dict[str, int]:
        load = {dock["id"]: 0 for dock in self.warehouse["truckDocks"]}
        for task in self.tasks:
            if task.status not in ("ASSIGNED",):
                continue
            relevant_cells = [cell for cell in (task.pickup_cell, task.deposit_cell) if cell]
            for cell in relevant_cells:
                dock_id = self._dock_for_cell(cell)
                if dock_id is not None:
                    load[dock_id] += 1
                    break
        return load

    def _dock_for_cell(self, cell: dict) -> Optional[str]:
        return self._dock_cell_to_id.get((cell["col"], cell["row"]))

    def _dock_approach_available(self, cell: dict, dock_load: Optional[dict[str, int]] = None, limit: Optional[int] = None) -> bool:
        dock_id = self._dock_for_cell(cell)
        if dock_id is None:
            return True
        load = dock_load or self._dock_approach_load()
        return load.get(dock_id, 0) < (self.dock_approach_limit if limit is None else limit)

    def _traffic_summary_snapshot(self) -> dict[str, Any]:
        corridors = self._corridor_manager().snapshot(self)
        return {
            "blockedMoves": self.blocked_moves,
            "waitTicks": self.wait_ticks,
            "routeChurn": self.route_churn,
            "activeChokeReservations": self.active_choke_reservations,
            "dockApproachLoad": self._dock_approach_load(),
            "congestionHotspots": self._congestion_heatmap_snapshot()[:8],
            "corridors": corridors,
        }

    def _update_dock_busy_ticks(self) -> None:
        """Count the ticks each dock is occupied by a truck or a shipping wave."""
        occupied = {
            truck.assigned_dock_id for truck in self.inbound_trucks if truck.state in {"docked", "unloading"}
        } | {wave.assigned_dock_id for wave in self.shipping_waves if wave.state == "active"}
        for dock in self.warehouse["truckDocks"]:
            dock_id = dock["id"]
            if dock_id in occupied:
                self.dock_busy_ticks[dock_id] = self.dock_busy_ticks.get(dock_id, 0) + 1

    def _congestion_heatmap_snapshot(self) -> list[dict[str, Any]]:
        if not self.traffic_heat:
            return []
        peak = max(self.traffic_heat.values())
        hot = sorted(self.traffic_heat.items(), key=lambda entry: entry[1], reverse=True)[:24]
        return [
            {
                "col": col,
                "row": row,
                "intensity": round(value / peak, 3) if peak > 0 else 0.0,
                "hits": round(value, 2),
            }
            for (col, row), value in hot
        ]

    def _robot_needs_charge(self, robot: RobotRecord) -> bool:
        return robot.battery_level <= BATTERY_LOW_THRESHOLD or robot.battery_status in {"low", "critical", "charging"}

    def _robot_dispatchable(self, robot: RobotRecord) -> bool:
        if self._arcade_held(robot):
            return False
        if robot.health_status in {"offline", "maintenance", "stuck"}:
            return False
        if robot.state in {"TO_CHARGE", "CHARGING", "OFFLINE", "MAINTENANCE"}:
            return False
        if robot.health_status == "low_battery":
            return False
        if robot.battery_level <= BATTERY_CRITICAL_THRESHOLD:
            return False
        return True

    def _battery_status_for_level(self, level: float) -> str:
        if level <= BATTERY_CRITICAL_THRESHOLD:
            return "critical"
        if level <= BATTERY_LOW_THRESHOLD:
            return "low"
        if level >= BATTERY_RESUME_THRESHOLD:
            return "ready"
        return "working"

    def _set_robot_health(self, robot: RobotRecord, status: str, fault: str = "", recovery_ticks: int = 0) -> None:
        if robot.health_status == status and robot.health_fault == fault and recovery_ticks == 0:
            return
        if fault in {"degraded", "offline", "maintenance", "stuck", "missed_task_deadline"} and robot.fault_started_at < 0:
            robot.fault_started_at = self.current_tick
        if status in {"offline", "maintenance", "stuck"} and robot.health_status != status:
            logger.warning("Robot %s entered fault state – status=%s fault=%s tick=%d", robot.id, status, fault, self.current_tick)
        robot.health_status = status
        robot.health_fault = fault
        robot.recovery_tick = self.current_tick + recovery_ticks if recovery_ticks > 0 else -1
        robot.maintenance_remaining_ticks = max(0, recovery_ticks)

    def _clear_robot_fault(self, robot: RobotRecord) -> None:
        if robot.fault_started_at >= 0 and robot.health_fault in {"degraded", "offline", "maintenance", "stuck", "missed_task_deadline"}:
            duration = self.current_tick - robot.fault_started_at
            self.failure_recovery_durations.append(duration)
            robot.recovery_durations.append(duration)
            logger.info("Robot %s recovered from fault – fault=%s duration=%d ticks", robot.id, robot.health_fault, duration)
        robot.health_status = "ok"
        robot.health_fault = ""
        robot.fault_started_at = -1
        robot.recovery_tick = -1
        robot.maintenance_remaining_ticks = 0
        self._clear_robot_blockage(robot)

    def _clear_robot_blockage(self, robot: RobotRecord) -> None:
        robot.blocked_ticks = 0
        robot.last_blockage_reason = ""

    def _release_robot_task(self, robot: RobotRecord, reason: str) -> None:
        task = self._get_task(robot.task_id)
        if task is None:
            robot.task_id = ""
            robot.current_task_started_at = -1
            robot.current_task_deadline_tick = -1
            self._clear_robot_blockage(robot)
            return
        if robot.carrying_package_id:
            return
        task.assigned_robot_id = -1
        task.assigned_at = -1
        task.status = "PENDING"
        robot.task_id = ""
        robot.state = "IDLE"
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.current_task_started_at = -1
        robot.current_task_deadline_tick = -1
        self._clear_robot_blockage(robot)
        self._request_replan(urgent=True)
        self._push_event("warning", "recovery", f"R{robot.id} released {task.type.lower()} task {task.id} ({reason})")

    def _register_robot_blockage(
        self,
        robot: RobotRecord,
        *,
        reason: str,
        heat_weight: float = 1.8,
        preserve_move_timer: bool = True,
    ) -> None:
        if preserve_move_timer:
            robot.move_timer = max(0, self._ticks_per_cell_for_robot(robot) - 1)
        else:
            robot.move_timer = 0
        robot.blocked_ticks += 1
        robot.last_blockage_reason = reason
        self.blocked_moves += 1
        self.wait_ticks += 1
        self._record_traffic_heat(robot.cell, heat_weight)
        if robot.blocked_ticks >= STUCK_THRESHOLD_TICKS:
            if robot.task_id and not robot.carrying_package_id:
                self._release_robot_task(robot, reason)
            self._set_robot_health(robot, "stuck", "stuck", MAINTENANCE_RECOVERY_TICKS)
            robot.state = "OFFLINE"
            robot.path = [dict(robot.cell)]
            robot.planned_path = list(robot.path)
        elif robot.blocked_ticks >= BLOCKED_THRESHOLD_TICKS and robot.health_status == "ok":
            self._set_robot_health(robot, "blocked", "blocked", DEGRADED_RECOVERY_TICKS)
        self._request_replan(urgent=True)

    def _task_deadline_for_assignment(self, robot: RobotRecord, pickup_cell: dict, deposit_cell: dict) -> int:
        travel_ticks = (
            self._travel_cost(robot.cell, pickup_cell)
            + self._travel_cost(pickup_cell, deposit_cell)
        ) * TICKS_PER_CELL
        return self.current_tick + travel_ticks + PICKUP_DURATION + DEPOSIT_DURATION + self.task_deadline_buffer_ticks

    def _hard_fault_count(self) -> int:
        return sum(1 for robot in self.robots if robot.health_status in {"degraded", "offline", "maintenance", "stuck"})

    def _support_zone_assignments(self, robots: list[RobotRecord], zone: dict) -> list[tuple[RobotRecord, Optional[dict], Optional[dict]]]:
        ordered = sorted(robots, key=lambda entry: (entry.battery_level, entry.id))
        service_cells = [dict(cell) for cell in zone["serviceCells"]]
        queue_cells = [dict(cell) for cell in zone.get("queueCells", [])]
        remaining_service = {(cell["col"], cell["row"]): cell for cell in service_cells}
        remaining_queue = {(cell["col"], cell["row"]): cell for cell in queue_cells}
        assignments: list[tuple[RobotRecord, Optional[dict], Optional[dict]]] = []
        assignment_by_robot: dict[int, tuple[Optional[dict], Optional[dict]]] = {}

        # Preserve existing service-cell ownership so charging targets do not thrash
        # across ticks for robots already in the charging flow.
        for robot in ordered:
            previous = robot.charging_assignment
            if previous is None:
                continue
            key = (previous["col"], previous["row"])
            if key not in remaining_service:
                continue
            assignment_by_robot[robot.id] = (remaining_service.pop(key), None)

        for robot in ordered:
            if robot.id in assignment_by_robot:
                continue

            service_cell: Optional[dict] = None
            queue_cell: Optional[dict] = None

            if remaining_service:
                next_service_key = min(remaining_service)
                service_cell = remaining_service.pop(next_service_key)
            else:
                previous_queue = robot.charging_queue_assignment
                if previous_queue is not None:
                    key = (previous_queue["col"], previous_queue["row"])
                    if key in remaining_queue:
                        queue_cell = remaining_queue.pop(key)
                if queue_cell is None and remaining_queue:
                    next_queue_key = min(remaining_queue)
                    queue_cell = remaining_queue.pop(next_queue_key)

            assignment_by_robot[robot.id] = (service_cell, queue_cell)

        for robot in ordered:
            assignments.append((robot, *assignment_by_robot.get(robot.id, (None, None))))
        return assignments

    def _robot_home_charge_cell(self, robot: RobotRecord) -> dict:
        return dict(robot.home_cell)

    def _robot_parking_cell(self, robot: RobotRecord) -> dict:
        return dict(robot.home_cell)

    def _charging_service_cells(self) -> list[dict]:
        return [dict(cell) for cell in self._charging_area().get("serviceCells", [])]

    def _charging_queue_cells(self) -> list[dict]:
        configured = [dict(cell) for cell in self._charging_area().get("queueCells", [])]
        if configured:
            return configured

        derived: list[dict] = []
        for service_cell in self._charging_service_cells():
            queue_col = service_cell["col"] - 1
            queue_row = service_cell["row"]
            if queue_col < 0 or not self.navigability[queue_row][queue_col]:
                continue
            derived.append({"col": queue_col, "row": queue_row})
        return derived

    def _charge_assignment_occupancy(
        self,
        *,
        exclude_robot_id: Optional[int] = None,
    ) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
        occupied_service: set[tuple[int, int]] = set()
        occupied_queue: set[tuple[int, int]] = set()
        for other in self.robots:
            if exclude_robot_id is not None and other.id == exclude_robot_id:
                continue
            if other.state == "CHARGING":
                occupied_service.add((other.cell["col"], other.cell["row"]))
            if other.charging_assignment is not None:
                occupied_service.add((other.charging_assignment["col"], other.charging_assignment["row"]))
            if other.charging_queue_assignment is not None:
                occupied_queue.add((other.charging_queue_assignment["col"], other.charging_queue_assignment["row"]))
        return occupied_service, occupied_queue

    def _charge_targets_for_robot(self, robot: RobotRecord) -> tuple[Optional[dict], Optional[dict]]:
        occupied_service, occupied_queue = self._charge_assignment_occupancy(exclude_robot_id=robot.id)

        home_cell = self._robot_home_charge_cell(robot)
        if (home_cell["col"], home_cell["row"]) not in occupied_service:
            return dict(home_cell), None

        queue_cell = {"col": home_cell["col"] - 1, "row": home_cell["row"]}
        if (
            queue_cell["col"] >= 0
            and self.navigability[queue_cell["row"]][queue_cell["col"]]
            and (queue_cell["col"], queue_cell["row"]) not in occupied_queue
        ):
            return None, queue_cell
        return None, None

    def _nearest_charge_service_cell(self, robot: RobotRecord, cell: dict) -> dict:
        home_cell = self._robot_home_charge_cell(robot)
        if self._charging_service_cells():
            return home_cell
        return dict(cell)

    def _battery_margin_after_task(self, robot: RobotRecord, pickup: dict, dropoff: dict) -> float:
        charge_cell = self._nearest_charge_service_cell(robot, dropoff)
        projected_drain = (
            self._step_travel_cost(robot.cell, pickup)
            + self._step_travel_cost(pickup, dropoff)
            + self._step_travel_cost(dropoff, charge_cell)
        ) * BATTERY_MOVE_DRAIN
        return robot.battery_level - projected_drain

    def _robot_can_accept_task_before_charge(self, robot: RobotRecord, pickup: dict, dropoff: dict) -> bool:
        if robot.health_status in {"offline", "maintenance", "stuck"}:
            return False
        if robot.state in {"TO_CHARGE", "CHARGING", "OFFLINE", "MAINTENANCE"}:
            return False
        if robot.battery_level <= BATTERY_CRITICAL_THRESHOLD:
            return False
        if robot.health_status != "low_battery":
            return True
        return self._battery_margin_after_task(robot, pickup, dropoff) >= (
            BATTERY_CRITICAL_THRESHOLD + BATTERY_TASK_CHARGE_RESERVE
        )

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def set_speed(self, speed: float) -> None:
        # Live UI cap (4×). Headless pre-run uses step_raw and ignores this multiplier path.
        self.speed_multiplier = min(4.0, max(0.5, float(speed)))

    def step(self, ticks: int = 1) -> None:
        """Advance by ticks × speed (clamped). Prefer the budgeted live runner for serving UI."""
        if self.paused:
            return
        effective_ticks = max(1, int(round(ticks * self.speed_multiplier)))
        for _ in range(effective_ticks):
            self._simulation_step()

    def step_raw(self, ticks: int = 1) -> None:
        """Run N ticks unconditionally — no pause check, no speed multiplier. Used for headless pre-run."""
        for _ in range(ticks):
            self._simulation_step()

    def frame_snapshot(self) -> dict[str, Any]:
        from backend.simulation.snapshots import build_frame_snapshot

        return build_frame_snapshot(self)

    def dashboard_snapshot(self) -> dict[str, Any]:
        from backend.simulation.snapshots import build_dashboard_snapshot

        return build_dashboard_snapshot(self)

    def health_snapshot(self) -> dict[str, Any]:
        from backend.simulation.snapshots import build_health_snapshot

        return build_health_snapshot(self)

    # ── Simulation loop ──────────────────────────────────────────────────────

    def _seed_initial_state(self) -> None:
        for index, rack in enumerate(self.primary_racks):
            # Give every SKU one rack before popularity decides the rest, so no item
            # starts out of stock and blocks its orders.
            item_type = rack["itemType"] or (
                ITEM_TYPES[index] if index < len(ITEM_TYPES) else self._weighted_random_item()
            )
            for slot in rack["slots"][:INITIAL_STOCK_PER_RACK]:
                package = self._new_package(item_type, "SLOT", slot["id"], inventory_state="stored")
                slot["packageId"] = package.id
                slot["itemType"] = item_type
            self._update_rack_stock_level(rack)
        self._activate_due_inbound_trucks()
        self._activate_due_shipping_waves()
        self._replenish_inbound_dock_queues()

    def _simulation_step(self) -> None:
        self.current_tick += 1
        self._decay_traffic_heat()
        self._update_robot_energy_and_health()
        self._maybe_inject_fault()
        self._recover_robots()
        self._seed_shift_schedule()
        self._activate_due_inbound_trucks()
        self._activate_due_shipping_waves()
        self._replenish_inbound_dock_queues()

        self.control_system.update_predictive_flow()
        self._advance_inbound_flow()
        self._advance_outbound_flow()
        self._replenish_inbound_dock_queues()
        self._complete_finished_trucks_and_waves()
        self.control_system.pre_motion_step()

        # Robot motion and action handling
        self._advance_robots()
        self.control_system.post_motion_step()
        self._update_dock_busy_ticks()

        # Single replanning pass after all robots have moved
        self.control_system.maybe_replan()

        if self.current_tick % METRICS_SNAPSHOT_INTERVAL == 0:
            self._update_history()
            self._prune_done_tasks()

        self._advance_drawn_robots()
        self._update_metrics()

    # ── Task generation ──────────────────────────────────────────────────────

    def _current_shift_index(self) -> int:
        return self.current_tick // self.shift_duration_ticks

    def _shift_name_for_index(self, shift_index: int) -> str:
        return SHIFT_NAMES[shift_index % len(SHIFT_NAMES)]

    def _seed_shift_schedule(self) -> None:
        horizon = self._current_shift_index() + 2
        while self.shift_schedule_cursor <= horizon:
            self._schedule_shift(self.shift_schedule_cursor)
            self.shift_schedule_cursor += 1

    def _schedule_shift(self, shift_index: int) -> None:
        shift_name = self._shift_name_for_index(shift_index)
        shift_start = shift_index * self.shift_duration_ticks
        shift_end = shift_start + self.shift_duration_ticks
        inbound_count = self.inbound_trucks_per_shift[shift_index % len(self.inbound_trucks_per_shift)]
        backlog_count = self.outbound_backlog_orders_per_shift[shift_index % len(self.outbound_backlog_orders_per_shift)]
        wave_count = self.shipping_waves_per_shift[shift_index % len(self.shipping_waves_per_shift)]

        for index in range(inbound_count):
            eta_tick = 0 if shift_index == 0 and index == 0 else self._staggered_shift_tick(shift_start, shift_end, index, inbound_count)
            manifest_size = self.generator.randint(*self.inbound_manifest_size_range)
            manifest = [
                InboundManifestEntry(package_id=self._next_manifest_package_id(), item_type=self._weighted_random_item())
                for _ in range(manifest_size)
            ]
            self.inbound_trucks.append(
                InboundTruckRecord(
                    id=self._next_truck_id("IN"),
                    shift_name=shift_name,
                    eta_tick=eta_tick,
                    manifest=manifest,
                    remaining_package_count=len(manifest),
                )
            )

        created_order_ids: list[str] = []
        for _ in range(backlog_count):
            order = self._create_backlog_order(shift_name)
            self.outbound_backlog.append(order)
            created_order_ids.append(order.id)

        if wave_count <= 0 or not created_order_ids:
            return

        cursor = 0
        remaining_orders = len(created_order_ids)
        for index in range(wave_count):
            release_tick = self._staggered_shift_tick(shift_start, shift_end, index, wave_count)
            remaining_waves = wave_count - index
            min_wave = min(self.shipping_wave_order_count_range)
            max_wave = max(self.shipping_wave_order_count_range)
            base_target = self.generator.randint(min_wave, max_wave)
            if remaining_waves == 1:
                target_count = remaining_orders
            else:
                max_allowed = remaining_orders - max(0, remaining_waves - 1)
                target_count = max(1, min(base_target, max_allowed))
            order_ids = created_order_ids[cursor:cursor + target_count]
            cursor += target_count
            remaining_orders -= len(order_ids)
            if not order_ids:
                break
            self.shipping_waves.append(
                ShippingWaveRecord(
                    id=self._next_wave_id(),
                    truck_id=self._next_truck_id("OUT"),
                    shift_name=shift_name,
                    release_tick=release_tick,
                    target_ship_count=len(order_ids),
                    order_ids=order_ids,
                )
            )

    def _staggered_shift_tick(self, shift_start: int, shift_end: int, index: int, total: int) -> int:
        if total <= 0:
            return shift_start
        usable_start = shift_start + max(1, self.shift_duration_ticks // 12)
        usable_end = shift_end - max(1, self.shift_duration_ticks // 12)
        span = max(1, usable_end - usable_start)
        slot = span / max(total, 1)
        midpoint = usable_start + int(round(slot * index + slot * 0.5))
        jitter = max(0, int(round(slot * 0.15)))
        return max(shift_start, min(shift_end - 1, midpoint + self.generator.randint(-jitter, jitter)))

    def _sla_window_ticks(self, priority: str) -> int:
        return ORDER_SLA_SECONDS.get(priority, ORDER_SLA_SECONDS["normal"]) * TICK_RATE

    def _create_backlog_order(self, shift_name: str) -> OrderRecord:
        min_lines, max_lines = self.outbound_order_lines_range
        n_lines = self.generator.randint(min_lines, max_lines)
        item_types = self._weighted_random_items(n_lines)
        priority = "rush" if self.generator.random() < 0.15 else "normal"
        order = OrderRecord(
            id=self._next_order_id(),
            priority=priority,
            created_at=self.current_tick,
            status="backlog",
            line_items=[OrderLineRecord(item_type=item_type, quantity=1) for item_type in item_types],
            sla_tick=self.current_tick + self._sla_window_ticks(priority),
            queue_entered_at=self.current_tick,
            source_shift=shift_name,
        )
        self.orders[order.id] = order
        return order

    def _create_outbound_order(self) -> None:
        order = self._create_backlog_order(self._shift_name_for_index(self._current_shift_index()))
        self.outbound_backlog.append(order)

    def _activate_due_inbound_trucks(self) -> None:
        for truck in self.inbound_trucks:
            if truck.state == "scheduled" and truck.eta_tick <= self.current_tick:
                truck.arrival_tick = self.current_tick
                truck.state = "waiting_for_dock"
                self._push_event("info", "truck", f"{truck.id} arrived with {truck.remaining_package_count} packages")
        self._assign_waiting_inbound_trucks_to_docks()

    def _assign_waiting_inbound_trucks_to_docks(self) -> None:
        available = [
            dock["id"]
            for dock in self._docks_for_role("receiving")
            if not any(truck.assigned_dock_id == dock["id"] and truck.state in {"docked", "unloading"} for truck in self.inbound_trucks)
        ]
        for truck in self.inbound_trucks:
            if truck.state != "waiting_for_dock" or not available:
                continue
            truck.assigned_dock_id = available.pop(0)
            truck.state = "docked"
            self._push_event("info", "truck", f"{truck.id} assigned to {truck.assigned_dock_id}")

    def _activate_due_shipping_waves(self) -> None:
        for wave in self.shipping_waves:
            if wave.state != "scheduled" or wave.release_tick > self.current_tick:
                continue
            wave.state = "active"
            released_orders = [order for order in self.outbound_backlog if order.id in wave.order_ids]
            for order in released_orders:
                order.wave_id = wave.id
                order.status = "queued"
                order.queue_entered_at = self.current_tick
                # The backlog is seeded shifts ahead, so the clock starts at release.
                order.sla_tick = self.current_tick + self._sla_window_ticks(order.priority)
                for line in order.line_items:
                    self._record_demand_signal(line.item_type)
                self.outbound_queue.append(order)
            self.outbound_backlog = [order for order in self.outbound_backlog if order.id not in wave.order_ids]
            self._push_event("info", "wave", f"{wave.id} released {len(released_orders)} outbound orders")
        self._assign_active_waves_to_docks()

    def _assign_active_waves_to_docks(self) -> None:
        available = [
            dock["id"]
            for dock in self._docks_for_role("shipping")
            if not any(wave.assigned_dock_id == dock["id"] and wave.state == "active" for wave in self.shipping_waves)
        ]
        for wave in self.shipping_waves:
            if wave.state != "active" or wave.assigned_dock_id or not available:
                continue
            wave.assigned_dock_id = available.pop(0)
            for order in self.orders.values():
                if order.wave_id != wave.id or self._order_reached_outbound_belt(order.id):
                    continue
                order.target_dock_id = wave.assigned_dock_id
            self._push_event("info", "wave", f"{wave.id} assigned to {wave.assigned_dock_id}")

    def _order_reached_outbound_belt(self, order_id: str) -> bool:
        """Such an order keeps its dock, because its packages may already have passed the other one."""
        return any(
            package.order_id == order_id
            and package.location in {"OUTBOUND_PLACEMENT", "OUTBOUND_CONVEYOR", "SHIPPING_WORKER"}
            for package in self.packages.values()
        )

    def _replenish_inbound_dock_queues(self) -> None:
        for truck in self.inbound_trucks:
            if truck.state not in {"docked", "unloading"} or not truck.assigned_dock_id:
                continue
            dock = next((entry for entry in self._docks_for_role("receiving") if entry["id"] == truck.assigned_dock_id), None)
            if dock is None:
                continue
            truck_queue_ids = [
                package_id
                for package_id in self.inbound_queue
                if self.packages.get(package_id) and self.packages[package_id].source_truck_id == truck.id
            ]
            active_worker_packages = sum(
                1
                for worker in self._receiving_workers()
                if worker.current_package_id and self.packages.get(worker.current_package_id) and self.packages[worker.current_package_id].source_truck_id == truck.id
            )
            available_slots = max(0, len(dock["handoffCells"]) - len(truck_queue_ids))
            if available_slots <= 0:
                truck.state = "unloading"
                continue
            while available_slots > 0 and truck.manifest:
                entry = truck.manifest.pop(0)
                package = self._materialize_manifest_package(entry, truck)
                self.inbound_queue.append(package.id)
                available_slots -= 1
                truck.state = "unloading"
            truck.remaining_package_count = len(truck.manifest) + len(truck_queue_ids) + active_worker_packages

    def _materialize_manifest_package(self, entry: InboundManifestEntry, truck: InboundTruckRecord) -> PackageRecord:
        package = PackageRecord(
            id=entry.package_id,
            item_type=entry.item_type,
            location="TRUCK_DELIVERY",
            inventory_state="received",
            created_at=self.current_tick,
            queue_entered_at=self.current_tick,
            source_truck_id=truck.id,
            target_dock_id=truck.assigned_dock_id,
        )
        self.packages[package.id] = package
        self.metrics["inboundReceived"] += 1
        self.metrics["workflowCounts"]["received"] += 1
        self._push_event("info", "truck", f"{truck.id} unloaded {package.item_type} ({package.id}) to {truck.assigned_dock_id}")
        return package

    def _complete_finished_trucks_and_waves(self) -> None:
        for truck in self.inbound_trucks:
            if truck.state not in {"docked", "unloading"}:
                continue
            outstanding_queue_count = sum(
                1
                for package_id in self.inbound_queue
                if self.packages.get(package_id) and self.packages[package_id].source_truck_id == truck.id
            )
            worker_holds_count = sum(
                1
                for worker in self._receiving_workers()
                if worker.current_package_id
                and self.packages.get(worker.current_package_id)
                and self.packages[worker.current_package_id].source_truck_id == truck.id
            )
            truck.remaining_package_count = len(truck.manifest) + outstanding_queue_count + worker_holds_count
            if truck.manifest or outstanding_queue_count or worker_holds_count:
                continue
            truck.state = "departed"
            self._push_event("success", "truck", f"{truck.id} departed from {truck.assigned_dock_id}")
            truck.assigned_dock_id = ""

        for wave in self.shipping_waves:
            if wave.state != "active":
                continue
            open_orders = [
                order for order in self.orders.values()
                if order.wave_id == wave.id and order.status != "shipped"
            ]
            active_packages = [
                package for package in self.packages.values()
                if package.wave_id == wave.id and package.inventory_state != "shipped"
            ]
            if open_orders or active_packages:
                continue
            wave.state = "complete"
            self._push_event("success", "wave", f"{wave.id} completed on {wave.assigned_dock_id or 'unassigned dock'}")
            wave.assigned_dock_id = ""

    def _advance_inbound_flow(self) -> None:
        from backend.simulation.inbound_flow import advance_inbound_flow

        advance_inbound_flow(self)

    def _advance_straight_conveyor(self) -> None:
        from backend.simulation.inbound_flow import advance_straight_conveyor

        advance_straight_conveyor(self)

    def _advance_loop_conveyor(self) -> None:
        from backend.simulation.inbound_flow import advance_loop_conveyor

        advance_loop_conveyor(self)

    def _unload_inbound_package_to_conveyor(self) -> None:
        from backend.simulation.inbound_flow import unload_inbound_package_to_conveyor

        unload_inbound_package_to_conveyor(self)

    def _apply_straight_conveyor_gates(self) -> None:
        from backend.simulation.inbound_flow import apply_straight_conveyor_gates

        apply_straight_conveyor_gates(self)

    def _update_inbound_saturation_state(self) -> None:
        from backend.simulation.inbound_flow import update_inbound_saturation_state

        update_inbound_saturation_state(self)

    def _advance_outbound_flow(self) -> None:
        from backend.simulation.outbound_flow import advance_outbound_flow

        advance_outbound_flow(self)

    def _advance_receiving_workers(self) -> None:
        for worker in self._receiving_workers():
            self._advance_dock_worker(worker)

    def _advance_shipping_workers(self) -> None:
        for worker in self._shipping_workers():
            self._advance_dock_worker(worker)

    def _advance_dock_worker(self, worker: WorkerRecord) -> None:
        if worker.break_remaining_ticks > 0:
            worker.state = "on_break"
            return

        if worker.current_action == "blocked_waiting_for_target":
            worker.state = "blocked_waiting_for_target"
            if worker.station_type == "receiving":
                dropoff_cell = self._preferred_dropoff_cell(
                    worker,
                    self._pickup_cell_for_worker_package(worker.current_work_id),
                )
                if dropoff_cell is not None:
                    worker.handoff_cell = dict(dropoff_cell)
                    self._start_dock_worker_action(worker, "turn_with_package", DOCK_WORKER_TURN_TICKS)
            return

        if worker.action_remaining_ticks > 0:
            worker.busy_ticks += 1
            worker.action_remaining_ticks -= 1
            if worker.action_remaining_ticks <= 0:
                self._complete_dock_worker_action(worker)
            return

        if worker.station_type == "receiving":
            self._plan_receiving_worker_action(worker)
        else:
            self._plan_shipping_worker_action(worker)

    def _plan_receiving_worker_action(self, worker: WorkerRecord) -> None:
        if worker.current_package_id:
            dropoff_cell = self._preferred_dropoff_cell(
                worker,
                self._pickup_cell_for_worker_package(worker.current_work_id),
            )
            if dropoff_cell is None:
                worker.current_action = "blocked_waiting_for_target"
                worker.state = "blocked_waiting_for_target"
                return
            walk_target = self._worker_walk_cell_for_dropoff(worker, dropoff_cell)
            if walk_target is not None and worker.cell != walk_target:
                worker.handoff_cell = dict(dropoff_cell)
                self._start_worker_move(worker, "move_to_dropoff_cell", walk_target)
                return
            worker.handoff_cell = dict(dropoff_cell)
            self._start_dock_worker_action(worker, "place_package", DOCK_WORKER_PLACE_TICKS)
            return

        package_id, pickup_cell = self._next_receiving_assignment(worker)
        if not package_id or pickup_cell is None:
            self._maybe_send_worker_to_idle(worker)
            return

        worker.current_work_id = package_id
        walk_target = self._worker_walk_cell_for_pickup(worker, pickup_cell)
        if walk_target is not None and worker.cell != walk_target:
            self._start_worker_move(worker, "move_to_pickup_cell", walk_target)
            worker.handoff_cell = dict(pickup_cell)
            return
        worker.handoff_cell = dict(pickup_cell)
        self._start_dock_worker_action(worker, "pick_package", DOCK_WORKER_PICK_TICKS)

    def _plan_shipping_worker_action(self, worker: WorkerRecord) -> None:
        if worker.current_package_id:
            dropoff_cell = self._preferred_shipping_dropoff_cell(worker)
            walk_target = self._worker_walk_cell_for_dropoff(worker, dropoff_cell)
            if walk_target is not None and worker.cell != walk_target:
                worker.handoff_cell = dict(dropoff_cell)
                self._start_worker_move(worker, "move_to_dropoff_cell", walk_target)
                return
            worker.handoff_cell = dict(dropoff_cell)
            self._start_dock_worker_action(worker, "place_package", DOCK_WORKER_PLACE_TICKS)
            return

        package_id, pickup_cell = self._next_shipping_assignment(worker)
        if not package_id or pickup_cell is None:
            self._maybe_send_worker_to_idle(worker)
            return

        worker.current_work_id = package_id
        walk_target = self._worker_walk_cell_for_pickup(worker, pickup_cell)
        if walk_target is not None and worker.cell != walk_target:
            self._start_worker_move(worker, "move_to_pickup_cell", walk_target)
            worker.handoff_cell = dict(pickup_cell)
            return
        worker.handoff_cell = dict(pickup_cell)
        self._start_dock_worker_action(worker, "pick_package", DOCK_WORKER_PICK_TICKS)

    def _next_receiving_assignment(self, worker: WorkerRecord) -> tuple[str, Optional[dict]]:
        claimed = {entry.current_work_id for entry in self._receiving_workers() if entry.id != worker.id and entry.current_work_id}
        for package_id in self.inbound_queue:
            if package_id in claimed:
                continue
            pickup_cell = self._truck_delivery_cell_for_package(package_id)
            if pickup_cell is None:
                continue
            if any(cell == pickup_cell for cell in worker.pickup_cells):
                return package_id, dict(pickup_cell)
        return "", None

    def _next_shipping_assignment(self, worker: WorkerRecord) -> tuple[str, Optional[dict]]:
        claimed = {entry.current_work_id for entry in self._shipping_workers() if entry.id != worker.id and entry.current_work_id}
        pickup_cells = sorted((dict(cell) for cell in worker.pickup_cells), key=lambda cell: cell["col"])
        for pickup_cell in pickup_cells:
            package_id = self._package_id_at_outbound_pickup_cell(pickup_cell)
            package = self.packages.get(package_id) if package_id else None
            if (
                package_id
                and package_id not in claimed
                and package is not None
                and package.target_worker_id == worker.id
                and package.target_dock_id == worker.dock_id
            ):
                return package_id, pickup_cell
        return "", None

    def _package_id_at_outbound_pickup_cell(self, pickup_cell: dict) -> str:
        from backend.simulation.outbound_flow import package_id_at_outbound_pickup_cell

        return package_id_at_outbound_pickup_cell(self, pickup_cell)

    def _preferred_shipping_dropoff_cell(self, worker: WorkerRecord) -> dict:
        if worker.current_package_id:
            package = self.packages.get(worker.current_package_id)
            if (
                package is not None
                and package.target_worker_id == worker.id
                and package.target_dock_cell is not None
            ):
                return dict(package.target_dock_cell)
        current_col = worker.cell["col"]
        aligned = next((cell for cell in worker.dropoff_cells if cell["col"] == current_col), None)
        if aligned is not None:
            return dict(aligned)
        return dict(worker.dropoff_cells[0])

    def _pickup_cell_for_worker_package(self, package_id: str) -> Optional[dict]:
        if not package_id:
            return None
        pickup_cell = self._truck_delivery_cell_for_package(package_id)
        if pickup_cell is not None:
            return dict(pickup_cell)
        for worker in self._receiving_workers():
            if worker.current_work_id != package_id:
                continue
            if worker.handoff_cell and worker.current_action in {"pick_package", "move_to_pickup_cell"}:
                return dict(worker.handoff_cell)
        return None

    def _maybe_send_worker_to_idle(self, worker: WorkerRecord) -> None:
        idle_cell = worker.walk_cells[0] if worker.walk_cells else worker.cell
        if worker.cell != idle_cell:
            self._start_worker_move(worker, "move_to_idle_cell", idle_cell)
            return
        worker.current_action = "idle"
        worker.state = "available"
        worker.target_cell = None
        worker.action_from_cell = None
        worker.action_started_at_tick = -1
        worker.action_remaining_ticks = 0
        worker.action_total_ticks = 0
        worker.handoff_cell = None
        worker.current_work_id = ""
        worker.facing = "south" if worker.station_type == "receiving" else "north"

    def _start_worker_move(self, worker: WorkerRecord, action: str, target_cell: dict) -> None:
        direction = "east" if target_cell["col"] > worker.cell["col"] else "west"
        self._start_dock_worker_action(worker, action, DOCK_WORKER_MOVE_TICKS, target_cell=target_cell, facing=direction)

    def _start_dock_worker_action(
        self,
        worker: WorkerRecord,
        action: str,
        duration: int,
        *,
        target_cell: Optional[dict] = None,
        facing: Optional[str] = None,
    ) -> None:
        worker.current_action = action
        worker.state = "working" if action != "blocked_waiting_for_target" else "blocked_waiting_for_target"
        worker.action_from_cell = dict(worker.cell)
        worker.target_cell = dict(target_cell) if target_cell else None
        worker.action_started_at_tick = self.current_tick
        worker.action_remaining_ticks = duration
        worker.action_total_ticks = duration
        if facing is not None:
            worker.facing = facing
        elif action == "pick_package":
            worker.facing = "south" if worker.station_type == "receiving" else "north"
        elif action == "turn_with_package":
            worker.facing = "north" if worker.station_type == "receiving" else "south"
        elif action == "place_package":
            worker.facing = "north" if worker.station_type == "receiving" else "south"
        elif action == "turn_empty":
            worker.facing = "south" if worker.station_type == "receiving" else "north"

    def _complete_dock_worker_action(self, worker: WorkerRecord) -> None:
        action = worker.current_action
        target_cell = dict(worker.target_cell) if worker.target_cell else None

        if action in {"move_to_pickup_cell", "move_to_dropoff_cell", "move_to_idle_cell"} and target_cell is not None:
            worker.cell = dict(target_cell)

        if action == "move_to_pickup_cell":
            self._start_dock_worker_action(worker, "pick_package", DOCK_WORKER_PICK_TICKS)
            return

        if action == "pick_package":
            if worker.station_type == "receiving":
                self._complete_receiving_pick(worker)
            else:
                self._complete_shipping_pick(worker)
            return

        if action == "turn_with_package":
            if worker.station_type == "receiving":
                dropoff_cell = self._preferred_dropoff_cell(worker, self._pickup_cell_for_worker_package(worker.current_work_id))
            else:
                dropoff_cell = self._preferred_shipping_dropoff_cell(worker)
            if dropoff_cell is None:
                worker.current_action = "blocked_waiting_for_target"
                worker.state = "blocked_waiting_for_target"
                return
            walk_target = self._worker_walk_cell_for_dropoff(worker, dropoff_cell)
            if walk_target is not None and worker.cell != walk_target:
                worker.handoff_cell = dict(dropoff_cell)
                self._start_worker_move(worker, "move_to_dropoff_cell", walk_target)
                return
            worker.handoff_cell = dict(dropoff_cell)
            self._start_dock_worker_action(worker, "place_package", DOCK_WORKER_PLACE_TICKS)
            return

        if action == "move_to_dropoff_cell":
            self._start_dock_worker_action(worker, "place_package", DOCK_WORKER_PLACE_TICKS)
            return

        if action == "place_package":
            if worker.station_type == "receiving":
                if not self._complete_receiving_place(worker):
                    return
            else:
                self._complete_shipping_place(worker)
            self._start_dock_worker_action(worker, "turn_empty", DOCK_WORKER_TURN_TICKS)
            return

        if action == "turn_empty":
            self._maybe_send_worker_to_idle(worker)
            return

        if action == "move_to_idle_cell":
            self._maybe_send_worker_to_idle(worker)
            return

        self._maybe_send_worker_to_idle(worker)

    def _complete_receiving_pick(self, worker: WorkerRecord) -> None:
        package_id = worker.current_work_id
        pickup_cell = self._truck_delivery_cell_for_package(package_id)
        if (
            not package_id
            or package_id not in self.inbound_queue
            or pickup_cell is None
            or not any(cell == pickup_cell for cell in worker.pickup_cells)
            or worker.cell["col"] != pickup_cell["col"]
        ):
            worker.current_work_id = ""
            worker.handoff_cell = None
            self._maybe_send_worker_to_idle(worker)
            return
        self.inbound_queue.remove(package_id)
        package = self.packages.get(package_id)
        if package is not None:
            package.location = "RECEIVING_WORKER"
            package.queue_entered_at = self.current_tick
        worker.current_package_id = package_id
        dropoff_cell = self._preferred_dropoff_cell(worker, self._pickup_cell_for_worker_package(package_id))
        if dropoff_cell is None:
            worker.current_action = "blocked_waiting_for_target"
            worker.state = "blocked_waiting_for_target"
            return
        worker.handoff_cell = dict(dropoff_cell)
        self._start_dock_worker_action(worker, "turn_with_package", DOCK_WORKER_TURN_TICKS)

    def _complete_receiving_place(self, worker: WorkerRecord) -> bool:
        package_id = worker.current_package_id
        dropoff_cell = worker.handoff_cell
        slot_index = self._straight_conveyor_index_for_cell(dropoff_cell)
        if not package_id or slot_index is None:
            worker.current_package_id = ""
            worker.current_work_id = ""
            return True
        if self.straight_conveyor_slots[slot_index]:
            worker.current_action = "blocked_waiting_for_target"
            worker.state = "blocked_waiting_for_target"
            return False

        self.straight_conveyor_slots[slot_index] = package_id
        package = self.packages.get(package_id)
        if package is not None:
            package.location = "STRAIGHT_CONVEYOR"
            package.queue_entered_at = self.current_tick
        worker.current_package_id = ""
        worker.current_work_id = ""
        worker.handoff_cell = None
        self._push_event("info", "inbound", f"Receiving worker placed {package_id} on the straight conveyor")
        return True

    def _complete_shipping_pick(self, worker: WorkerRecord) -> None:
        package_id = worker.current_work_id
        pickup_cell = worker.handoff_cell
        slot_index = self._outbound_conveyor_index_for_cell(pickup_cell)
        if (
            not package_id
            or slot_index is None
            or self.outbound_conveyor_slots[slot_index] != package_id
            or worker.cell["col"] != pickup_cell["col"]
        ):
            worker.current_work_id = ""
            worker.handoff_cell = None
            self._maybe_send_worker_to_idle(worker)
            return
        self.outbound_conveyor_slots[slot_index] = ""
        package = self.packages.get(package_id)
        if package is not None:
            package.location = "SHIPPING_WORKER"
            package.queue_entered_at = self.current_tick
            package.request_state = "claimed_by_worker"
        worker.current_package_id = package_id
        worker.handoff_cell = self._preferred_shipping_dropoff_cell(worker)
        if package is not None and package.order_id:
            order = self.orders.get(package.order_id)
            if order is not None:
                for line in order.line_items:
                    if line.item_type == package.item_type and line.shipped_quantity < line.quantity:
                        line.request_state = "claimed_by_worker"
                        break
        self._start_dock_worker_action(worker, "turn_with_package", DOCK_WORKER_TURN_TICKS)

    def _complete_shipping_place(self, worker: WorkerRecord) -> None:
        package_id = worker.current_package_id
        if not package_id:
            worker.current_work_id = ""
            return
        package = self.packages.get(package_id)
        worker.current_package_id = ""
        worker.current_work_id = ""
        worker.handoff_cell = None
        if package is None:
            return
        order_id = package.order_id
        item_type = package.item_type
        package.location = "OUTBOUND_DOCK"
        package.request_state = "shipped"
        self._set_package_inventory_state(package, "shipped")
        self.packages.pop(package.id, None)
        if order_id:
            self._record_shipped_line(order_id, item_type)
            if self._order_fully_shipped(order_id):
                self._mark_order_status(order_id, "shipped")
                order = next((entry for entry in self.outbound_queue if entry.id == order_id), None)
                if order is not None:
                    self.outbound_queue.remove(order)
        self.metrics["outboundCompleted"] += 1
        self.metrics["workflowCounts"]["shipped"] += 1
        self.completed_outbound_ticks.append(self.current_tick)
        self._push_event("success", "ship", f"Outbound worker placed Item {item_type} ({package.id}) onto the outbound dock")

    def _consume_conveyor_cooldown(self, direction: str) -> bool:
        attr_name = f"{direction}_conveyor_cooldown"
        remaining = getattr(self, attr_name)
        cooldown_ticks = INBOUND_CONVEYOR_TICKS_PER_CELL if direction == "inbound" else CONVEYOR_TICKS_PER_CELL
        if remaining > 0:
            setattr(self, attr_name, remaining - 1)
            return False
        setattr(self, attr_name, cooldown_ticks - 1)
        return True

    def _inject_outbound_placement_band(self) -> None:
        from backend.simulation.outbound_flow import inject_outbound_placement_band

        inject_outbound_placement_band(self)

    def _advance_outbound_conveyor(self) -> None:
        from backend.simulation.outbound_flow import advance_outbound_conveyor

        advance_outbound_conveyor(self)

    def _apply_outbound_checkout_gate(self) -> None:
        from backend.simulation.outbound_flow import apply_outbound_checkout_gate

        apply_outbound_checkout_gate(self)

    def _unload_outbound_conveyor_to_dock(self) -> None:
        from backend.simulation.outbound_flow import unload_outbound_conveyor_to_dock

        unload_outbound_conveyor_to_dock(self)

    def _bin_id_for_loop_position(self, loop_index: int) -> str:
        cell = self.loop_conveyor_cells[loop_index]
        return self.bin_id_by_face.get((cell["col"], cell["row"]), "")

    def _selected_bin_for_loop_position(self, loop_index: int) -> str:
        available_bins = [bin_id for bin_id in self.bin_queues if self._bin_has_capacity(bin_id)]
        if not available_bins:
            return ""
        return min(
            available_bins,
            key=lambda bin_id: (
                len(self.bin_queues[bin_id]),
                self._loop_forward_distance(loop_index, self.bin_loop_index[bin_id]),
                bin_id,
            ),
        )

    def _loop_forward_distance(self, start_index: int, end_index: int) -> int:
        return (end_index - start_index) % len(self.loop_conveyor_slots)

    def _bin_has_capacity(self, bin_id: str) -> bool:
        return len(self.bin_queues[bin_id]) < self.bin_definitions[bin_id]["capacity"]

    def _loop_entry_window_clear(self) -> bool:
        if not self.loop_conveyor_slots:
            return False
        if self.loop_conveyor_slots[self.loop_entry_index]:
            return False
        if self.loop_injection_watch_indices:
            return all(not self.loop_conveyor_slots[index] for index in self.loop_injection_watch_indices)
        gap_cells = max(1, self.controller_loop_metering_gap)
        return all(
            not self.loop_conveyor_slots[(self.loop_entry_index + offset) % len(self.loop_conveyor_slots)]
            for offset in range(gap_cells)
        )

    def _available_outbound_placement_cells(self) -> list[dict]:
        from backend.simulation.outbound_flow import available_outbound_placement_cells

        return available_outbound_placement_cells(self)

    def _set_outbound_placement_slot(self, cell: dict, package_id: str) -> None:
        from backend.simulation.outbound_flow import set_outbound_placement_slot

        set_outbound_placement_slot(self, cell, package_id)

    def _bin_pickup_face_for_package(self, package_id: str) -> Optional[dict]:
        package = self.packages.get(package_id)
        if package is None or not package.bin_id:
            return None
        queue = self.bin_queues.get(package.bin_id, [])
        if not queue or queue[0] != package_id:
            return None
        return dict(self.bin_definitions[package.bin_id]["pickupFace"])

    def _remove_package_from_bin_queue(self, package_id: str) -> None:
        package = self.packages.get(package_id)
        if package is None or not package.bin_id:
            return
        queue = self.bin_queues.get(package.bin_id, [])
        if package_id in queue:
            queue.remove(package_id)
        package.bin_id = ""

    def _generate_store_tasks(self) -> None:
        for package_id in list(self.stow_ready_queue):
            if self._task_exists_for_package(package_id):
                continue
            package = self.packages[package_id]
            pickup_cell = self._bin_pickup_face_for_package(package_id)
            if pickup_cell is None:
                continue
            slot = self._find_storage_slot(package.item_type, pickup_cell)
            if not slot:
                self._ensure_waiting_inbound(package_id)
                continue
            self._reserve_slot(slot, package_id)
            rack = self._rack_by_slot_id[slot["id"]]
            self._register_task(
                TaskRecord(
                    id=self._next_task_id(),
                    type="STORE",
                    item_type=package.item_type,
                    package_id=package.id,
                    target_slot_id=slot["id"],
                    target_rack_id=rack["id"],
                    pickup_options=[pickup_cell],
                    deposit_options=[dict(c) for c in slot["accessCells"]],
                    created_at=self.current_tick,
                )
            )
            self._remove_waiting_inbound(package_id)
            self._request_replan()

    def _generate_stage_tasks(self) -> None:
        return

    def _generate_retrieve_tasks(self) -> None:
        if self.controller_delay_outbound_retrieval:
            return
        outbound_placement_cells = self._available_outbound_placement_cells()
        self._refresh_outbound_line_targets()
        for order in list(self.outbound_queue):
            # Allow multi-line orders that already have some lines in the pipeline
            # (picking/packing/ready_to_ship) to still get retrieve tasks for
            # remaining unfulfilled lines.  "shipped" and error states are excluded.
            if order.status not in {"queued", "allocated", "picking", "packing", "ready_to_ship"}:
                continue
            if not order.target_dock_id:
                self._ensure_waiting_outbound(order)
                continue
            for line in order.line_items:
                if line.allocated_quantity >= line.quantity:
                    continue
                if not line.target_worker_id or line.target_dock_cell is None:
                    continue
                slot = self._find_item_slot(line.item_type)
                bin_package = self._cross_dock_package(line.item_type) if not slot else None
                if bin_package is not None:
                    self._allocate_package_to_line(order, line, bin_package)
                    self._cancel_pending_store_task(bin_package.id)
                    self._remove_waiting_inbound(bin_package.id)
                    self._register_task(
                        TaskRecord(
                            id=self._next_task_id(),
                            type="CROSS_DOCK",
                            item_type=line.item_type,
                            package_id=bin_package.id,
                            order_id=order.id,
                            pickup_options=[self._bin_pickup_face_for_package(bin_package.id)],
                            deposit_options=outbound_placement_cells,
                            created_at=self.current_tick,
                        )
                    )
                    self._remove_waiting_outbound(order.id)
                    self._request_replan()
                    continue
                if not slot:
                    # Release the worker slot so it can serve an in-stock line;
                    # we'll reassign once inventory arrives.
                    self._clear_outbound_line_target(line)
                    self._set_line_request_state(order, line, "queued")
                    self._ensure_waiting_outbound(order)
                    continue
                if self._task_exists_for_package(slot["packageId"] or ""):
                    continue
                self._allocate_package_to_line(order, line, self.packages.get(slot["packageId"] or ""))
                self._register_task(
                    TaskRecord(
                        id=self._next_task_id(),
                        type="RETRIEVE",
                        item_type=line.item_type,
                        package_id=slot["packageId"] or "",
                        order_id=order.id,
                        source_slot_id=slot["id"],
                        pickup_options=[dict(c) for c in slot["accessCells"]],
                        deposit_options=outbound_placement_cells,
                        created_at=self.current_tick,
                    )
                )
                self._remove_waiting_outbound(order.id)
                self._request_replan()

    def _allocate_package_to_line(self, order: OrderRecord, line: OrderLineRecord, package: Optional[PackageRecord]) -> None:
        if package is not None:
            self._set_package_inventory_state(package, "reserved")
            package.order_id = order.id
            package.wave_id = order.wave_id
            package.target_dock_id = line.target_dock_id
            package.target_dock_cell = dict(line.target_dock_cell) if line.target_dock_cell else None
            package.target_worker_id = line.target_worker_id
            package.request_state = "retrieving"
        line.allocated_quantity += 1
        line.request_state = "retrieving"
        # Only advance to "allocated" from early statuses; don't downgrade
        # an order already in a later stage (e.g. ready_to_ship) just
        # because a new retrieve task was queued for another line.
        if order.status in {"queued", "allocated"}:
            if order.status == "queued":
                order.allocated_at = self.current_tick
            self._mark_order_status(order.id, "allocated")

    def _cross_dock_package(self, item_type: str) -> Optional[PackageRecord]:
        """A package of this item at the front of an inbound bin that no robot has been sent for yet."""
        for package_id in self.stow_ready_queue:
            package = self.packages[package_id]
            if package.item_type != item_type or package.order_id or self._bin_pickup_face_for_package(package_id) is None:
                continue
            task = self._get_task(self._active_tasks_by_package_id.get(package_id, ""))
            if task is None or task.status == "PENDING":
                return package
        return None

    def _cancel_pending_store_task(self, package_id: str) -> None:
        task = self._get_task(self._active_tasks_by_package_id.get(package_id, ""))
        if task is None:
            return
        slot = self._slot_by_id[task.target_slot_id]
        slot["reserved"] = False
        slot["reservedPackageId"] = ""
        self._deregister_task(task)
        self.tasks.remove(task)

    def _generate_ship_tasks(self) -> None:
        return

    def _refresh_dock_task_cells(self) -> None:
        for task in self.tasks:
            if task.status == "DONE":
                continue

            if task.type == "STAGE":
                pickup_cell = self._truck_delivery_cell_for_package(task.package_id)
                if pickup_cell and task.pickup_cell != pickup_cell:
                    task.pickup_options = [dict(pickup_cell)]
                    task.pickup_cell = dict(pickup_cell)
                    self._request_replan()

            if task.type == "STAGE":
                deposit_cell = self._receiving_stage_service_cell_for_task(task)
                if deposit_cell and task.deposit_cell != deposit_cell:
                    task.deposit_options = [dict(deposit_cell)]
                    task.deposit_cell = dict(deposit_cell)
                    self._request_replan()

            if task.type == "STORE":
                pickup_cell = self._bin_pickup_face_for_package(task.package_id)
                task.pickup_options = [pickup_cell] if pickup_cell else []
                if pickup_cell is None and task.pickup_cell is not None:
                    task.pickup_cell = None
                    self._request_replan()
                elif pickup_cell and task.pickup_cell != pickup_cell:
                    task.pickup_cell = dict(pickup_cell)
                    self._request_replan()

            if task.type in {"RETRIEVE", "CROSS_DOCK"}:
                task.deposit_options = self._available_outbound_placement_cells()

    def _check_replenishment(self) -> None:
        active_replenish = sum(1 for task in self.tasks if task.type == "REPLENISH" and task.status != "DONE")
        if active_replenish >= MAX_SIMULTANEOUS_REPLENISH:
            return
        profiles = sorted(
            self.storage_policy.get("itemProfiles", {}).values(),
            key=lambda entry: (-entry["replenishmentPressure"], -entry["stockoutRisk"], entry["itemType"]),
        )
        for profile in profiles:
            if active_replenish >= MAX_SIMULTANEOUS_REPLENISH:
                break
            if profile["targetLocationClass"] != "fast_pick":
                continue
            if profile["fastPickUnits"] >= profile["fastPickTargetUnits"]:
                continue
            source_slot = self._find_replenishment_source(profile["itemType"])
            if not source_slot or self._task_exists_for_package(source_slot["packageId"] or ""):
                continue
            target_slot = self._find_fast_pick_slot(profile["itemType"])
            if not target_slot:
                continue
            self._reserve_slot(target_slot, source_slot["packageId"] or "")
            target_rack = self._rack_by_slot_id[target_slot["id"]]
            self._register_task(
                TaskRecord(
                    id=self._next_task_id(),
                    type="REPLENISH",
                    item_type=profile["itemType"],
                    package_id=source_slot["packageId"] or "",
                    source_slot_id=source_slot["id"],
                    target_slot_id=target_slot["id"],
                    target_rack_id=target_rack["id"],
                    pickup_options=[dict(c) for c in source_slot["accessCells"]],
                    deposit_options=[dict(c) for c in target_slot["accessCells"]],
                    created_at=self.current_tick,
                )
            )
            active_replenish += 1
            self._request_replan()

    def _assign_pending_tasks(self) -> None:
        priorities = {"CROSS_DOCK": 0, "STAGE": 1, "RETRIEVE": 2, "STORE": 3, "SHIP": 4, "REPLENISH": 5}
        if self.controller_prefer_store_tasks:
            priorities["STORE"] = 2
            priorities["RETRIEVE"] = 4
        elif self.controller_prefer_retrieve_tasks:
            priorities["RETRIEVE"] = 2
            priorities["STORE"] = 4
        pending = [task for task in self.tasks if task.status == "PENDING"]
        pending.sort(
            key=lambda task: (
                priorities.get(task.type, 9),
                *self._retrieve_urgency_key(task),
                task.created_at,
                task.id,
            )
        )
        claimed_cells = self._claimed_task_cells()
        dock_load = self._dock_approach_load()
        effective_capacity = self._effective_task_assignment_capacity()
        group_counts = self._inflight_dispatch_group_counts()
        group_floors = self._desired_dispatch_group_floors(effective_capacity)
        pending_group_counts: dict[str, int] = {"store": 0, "retrieve": 0}
        for t in pending:
            g = self._dispatch_group_for_task(t)
            if g in pending_group_counts:
                pending_group_counts[g] += 1
        delayed_retrieve_count = 0
        assigned_count = 0
        for task in pending:
            if self.controller_delay_outbound_retrieval and task.type == "RETRIEVE":
                delayed_retrieve_count += 1
                continue
            if self._inflight_task_count() >= effective_capacity:
                break
            task_group = self._dispatch_group_for_task(task)
            if task_group == "store":
                # Actively hold store tasks until the retrieve floor is met — BUT
                # only when the controller is not explicitly preferring store tasks.
                # When prefer_store_tasks is True the retrieve floor must not block
                # store execution, otherwise the priority inversion defeats the purpose.
                if not self.controller_prefer_store_tasks:
                    missing_retrieve = max(0, group_floors.get("retrieve", 0) - group_counts.get("retrieve", 0))
                    if missing_retrieve > 0 and pending_group_counts.get("retrieve", 0) > 0:
                        continue
            elif task_group == "retrieve":
                remaining_slots = effective_capacity - self._inflight_task_count()
                missing_store = max(0, group_floors.get("store", 0) - group_counts.get("store", 0))
                if missing_store > 0 and remaining_slots <= missing_store and pending_group_counts.get("store", 0) > 0:
                    continue
            idle_robots = [
                robot for robot in self.robots
                if (
                    robot.state == "IDLE"
                    and not robot.task_id
                    and robot.health_status not in {"offline", "maintenance", "stuck"}
                    and robot.battery_level > BATTERY_CRITICAL_THRESHOLD
                    and not self._arcade_held(robot)
                )
            ]
            if task_group == "store":
                role_filtered = [r for r in idle_robots if r.dispatch_role in {"inbound", "flex"}]
                if not role_filtered:
                    # Outbound robots help with put-away while no order waits for one, but some
                    # stay free so the next released order starts at once.
                    if pending_group_counts["retrieve"] > 0 or len(idle_robots) <= OUTBOUND_ROBOT_RESERVE:
                        continue
                    role_filtered = idle_robots
                idle_robots = role_filtered
            elif task.type == "RETRIEVE":
                role_filtered = [r for r in idle_robots if r.dispatch_role in {"outbound", "flex"}]
                if role_filtered:
                    idle_robots = role_filtered
            if not idle_robots:
                break
            available_pickups = [cell for cell in task.pickup_options if (cell["col"], cell["row"]) not in claimed_cells]
            if not available_pickups:
                continue
            available_dropoffs = [cell for cell in task.deposit_options if (cell["col"], cell["row"]) not in claimed_cells]
            if not available_dropoffs:
                continue
            available_pickups = [cell for cell in available_pickups if self._dock_approach_available(cell, dock_load)]
            available_dropoffs = [cell for cell in available_dropoffs if self._dock_approach_available(cell, dock_load)]
            if not available_pickups or not available_dropoffs:
                continue
            selection = self._select_assignment(idle_robots, available_pickups, available_dropoffs, task)
            if selection is None:
                continue
            robot, pickup_cell, deposit_cell = selection
            task.pickup_cell = pickup_cell
            task.deposit_cell = deposit_cell
            task.assigned_robot_id = robot.id
            task.status = "ASSIGNED"
            task.assigned_at = self.current_tick
            robot.task_id = task.id
            robot.state = "TO_PICKUP"
            robot.current_task_started_at = self.current_tick
            robot.current_task_deadline_tick = self._task_deadline_for_assignment(robot, pickup_cell, deposit_cell)
            self._clear_robot_blockage(robot)
            if task.order_id:
                self._mark_order_status(task.order_id, "allocated")
            claimed_cells.add((task.pickup_cell["col"], task.pickup_cell["row"]))
            if task_group == "retrieve":
                claimed_cells.add((task.deposit_cell["col"], task.deposit_cell["row"]))
            pickup_dock = self._dock_for_cell(task.pickup_cell)
            dropoff_dock = self._dock_for_cell(task.deposit_cell)
            if pickup_dock:
                dock_load[pickup_dock] = dock_load.get(pickup_dock, 0) + 1
            if dropoff_dock:
                dock_load[dropoff_dock] = dock_load.get(dropoff_dock, 0) + 1
            if task_group in group_counts:
                group_counts[task_group] += 1
            if task_group in pending_group_counts and pending_group_counts[task_group] > 0:
                pending_group_counts[task_group] -= 1
            assigned_count += 1
            order = self.orders.get(task.order_id) if task.order_id else None
            urgency = self._retrieve_urgency_key(task)
            self._push_decision(
                "dispatch",
                f"Assigned R{robot.id} ({robot.dispatch_role}) → {task.type} {task.id}",
                robotId=robot.id,
                robotRole=robot.dispatch_role,
                taskId=task.id,
                taskType=task.type,
                orderId=task.order_id or None,
                orderPriority=order.priority if order else None,
                packageId=task.package_id or None,
                reason=(
                    "rush_order" if urgency[0] == 0
                    else "near_sla" if urgency[0] == 1
                    else "active_wave" if urgency[1] == 0
                    else "fifo"
                ),
            )
            self._request_replan(urgent=True)
        if delayed_retrieve_count > 0:
            self._push_repeating_decision(
                "dispatch",
                f"Delayed {delayed_retrieve_count} RETRIEVE task(s) — outbound pipe congested",
                delayedRetrieveCount=delayed_retrieve_count,
                reason="controller_delay_outbound_retrieval",
            )
        elif assigned_count == 0 and pending and self.controller_prefer_store_tasks:
            self._push_repeating_decision(
                "dispatch",
                "Preferring STORE work under storage/loop pressure",
                reason="controller_prefer_store_tasks",
                pendingTasks=len(pending),
            )

    def _has_pending_robot_work(self) -> bool:
        if self.stow_ready_queue or self.waiting_inbound:
            return True
        if self.waiting_outbound:
            return True
        for task in self.tasks:
            if task.status == "DONE":
                continue
            if task.type in {"STORE", "RETRIEVE", "CROSS_DOCK", "REPLENISH"}:
                return True
        return False

    def _nearest_choke_distance(self, cell: dict) -> int:
        if not self._choke_point_set:
            return GRID_WIDTH + GRID_HEIGHT
        return min(abs(cell["col"] - col) + abs(cell["row"] - row) for col, row in self._choke_point_set)

    def _hotspot_refuge_cells_near(
        self,
        anchor: dict,
        *,
        max_distance: int,
        blocked_cells: Optional[list[dict]] = None,
    ) -> list[dict]:
        claimed_cells = self._claimed_task_cells()
        support_cells = self._support_zone_cells()
        blocked_targets = set(self._choke_point_set) | set(self._dock_buffer_cell_set) | claimed_cells | support_cells
        blocked_targets.update((cell["col"], cell["row"]) for cell in blocked_cells or [])
        refuge_cells: dict[tuple[int, int], dict] = {}

        for dc in range(-max_distance, max_distance + 1):
            for dr in range(-max_distance, max_distance + 1):
                distance = abs(dc) + abs(dr)
                if distance == 0 or distance > max_distance:
                    continue
                col = anchor["col"] + dc
                row = anchor["row"] + dr
                if not (0 <= col < GRID_WIDTH and 0 <= row < GRID_HEIGHT):
                    continue
                if not self.navigability[row][col]:
                    continue
                key = (col, row)
                if key in blocked_targets:
                    continue
                refuge_cells[key] = {"col": col, "row": row}

        return list(refuge_cells.values())

    def _best_hotspot_refuge_path(
        self,
        robot: RobotRecord,
        *,
        max_distance: int,
        blocked_cells: Optional[list[dict]] = None,
    ) -> list[dict]:
        robot_zone = self._cell_zone(robot.cell)
        best_choice: Optional[tuple[tuple[int, int, int, int, int], list[dict]]] = None

        for refuge in self._hotspot_refuge_cells_near(robot.cell, max_distance=max_distance, blocked_cells=blocked_cells):
            if refuge == robot.cell or self._occupied_by_other(robot.id, refuge):
                continue
            path = self._route_avoiding_stationary_robots_and_cells(robot, refuge, blocked_cells)
            if len(path) <= 1 or path[-1] != refuge:
                continue

            refuge_zone = self._cell_zone(refuge)
            zone_penalty = 0 if refuge_zone == robot_zone else 1 if {robot_zone, refuge_zone} <= {"east", "support"} else 2
            clearance_penalty = 0 if self._nearest_choke_distance(refuge) >= 2 else 1
            ranking = (
                clearance_penalty,
                zone_penalty,
                len(path),
                refuge["row"],
                refuge["col"],
            )
            if best_choice is None or ranking < best_choice[0]:
                best_choice = (ranking, path)

        return best_choice[1] if best_choice is not None else [dict(robot.cell)]

    def _best_idle_hotspot_refuge_path(self, robot: RobotRecord) -> list[dict]:
        return self._best_hotspot_refuge_path(robot, max_distance=4)

    def _preferred_idle_hotspot_clear_path(self, robot: RobotRecord) -> list[dict]:
        col = robot.cell["col"]
        row = robot.cell["row"]
        if col == 34 and 7 <= row <= 21:
            lateral_exit = {"col": 33, "row": row}
            if self.navigability[lateral_exit["row"]][lateral_exit["col"]] and not self._occupied_by_other(robot.id, lateral_exit):
                exit_two = {"col": 32, "row": row}
                if self.navigability[exit_two["row"]][exit_two["col"]] and not self._occupied_by_other(robot.id, exit_two):
                    return [dict(robot.cell), lateral_exit, exit_two]
                return [dict(robot.cell), lateral_exit]
            for step in (-1, 1):
                mid = {"col": 34, "row": row + step}
                exit_one = {"col": 33, "row": row + step}
                exit_two = {"col": 32, "row": row + step}
                if not (0 <= mid["row"] < GRID_HEIGHT):
                    continue
                if not self.navigability[mid["row"]][mid["col"]]:
                    continue
                if not self.navigability[exit_one["row"]][exit_one["col"]]:
                    continue
                if not self.navigability[exit_two["row"]][exit_two["col"]]:
                    continue
                if self._occupied_by_other(robot.id, mid) or self._occupied_by_other(robot.id, exit_one) or self._occupied_by_other(robot.id, exit_two):
                    continue
                return [dict(robot.cell), mid, exit_one, exit_two]
            for step in (-1, 1):
                candidate = {"col": col, "row": row + step}
                if not (0 <= candidate["row"] < GRID_HEIGHT):
                    continue
                if not self.navigability[candidate["row"]][candidate["col"]]:
                    continue
                if self._occupied_by_other(robot.id, candidate):
                    continue
                return [dict(robot.cell), candidate]
        return [dict(robot.cell)]

    def _robot_has_active_choke_claim(self, robot: RobotRecord) -> bool:
        if robot.state in {"OFFLINE", "MAINTENANCE"}:
            return False
        if self._arcade_held(robot):
            return True
        if robot.task_id or robot.carrying_package_id:
            return True
        return robot.state in {"TO_CHARGE", "CHARGING", "TO_PICKUP", "TO_DROPOFF", "PICKING", "DROPPING"}

    def _hotspot_segment_id(self, cell: dict) -> Optional[str]:
        col = cell["col"]
        row = cell["row"]
        if col == 34 and 6 <= row <= 22:
            return "outbound_right_wall"
        if col == 33 and 18 <= row <= 21:
            return "outbound_right_wall"
        if row == 31 and (12 <= col <= 19 or 22 <= col <= 23):
            return "support_approach"
        return None

    def _robots_travelling_in_hotspots(self, horizon: int = 6) -> dict[str, list[tuple[RobotRecord, list[dict]]]]:
        """Robots about to drive along each hotspot segment, by priority, with the cells they will use.

        A robot that only drives straight in to its drop cell uses one cell, so it does not
        count: others can use the rest of the segment next to it.
        """
        horizon = int(self.traffic_strategy_config.get("segmentReservationHorizon", horizon) or horizon)
        travellers: dict[str, list[tuple[RobotRecord, list[dict]]]] = {}
        ordered = sorted(
            (robot for robot in self.robots if self._robot_has_active_choke_claim(robot)),
            key=self._robot_motion_priority_key,
        )
        for robot in ordered:
            cells_by_segment: dict[str, list[dict]] = {}
            for cell in [robot.cell, *robot.path[1 : horizon + 1]]:
                segment_id = self._hotspot_segment_id(cell)
                if segment_id:
                    cells_by_segment.setdefault(segment_id, []).append(cell)
            for segment_id, cells in cells_by_segment.items():
                if any(cell != cells[0] for cell in cells):
                    travellers.setdefault(segment_id, []).append((robot, cells))
        return travellers

    def _hotspot_traffic_ahead(
        self,
        robot: RobotRecord,
        target: dict,
        travellers: list[tuple[RobotRecord, list[dict]]],
    ) -> Optional[RobotRecord]:
        """The robot that has right of way at this point of the segment, if there is one."""
        for owner, cells in travellers:
            if owner.id == robot.id or self._robot_motion_priority_key(owner) > self._robot_motion_priority_key(robot):
                continue
            if self._robot_is_ahead_of(robot, owner):
                continue
            if any(self._distance(cell, target) <= HOTSPOT_CLEARANCE_CELLS for cell in cells):
                return owner
        return None

    def _active_choke_reservation_map(self, horizon: int = 4) -> dict[tuple[int, int], int]:
        horizon = int(self.traffic_strategy_config.get("chokeCellReservationHorizon", horizon) or horizon)
        reservations: dict[tuple[int, int], int] = {}
        ordered = sorted(
            (robot for robot in self.robots if self._robot_has_active_choke_claim(robot)),
            key=self._robot_motion_priority_key,
        )
        for robot in ordered:
            choke_cells: list[dict] = []
            if (robot.cell["col"], robot.cell["row"]) in self._choke_point_set:
                choke_cells.append(dict(robot.cell))
            choke_cells.extend(
                dict(cell)
                for cell in robot.path[1 : horizon + 1]
                if (cell["col"], cell["row"]) in self._choke_point_set
            )
            for cell in choke_cells:
                reservations.setdefault((cell["col"], cell["row"]), robot.id)
        return reservations

    def _robot_is_ahead_of(self, robot: RobotRecord, owner: RobotRecord) -> bool:
        """True when the reservation owner has to drive through this robot's cell.

        Such an owner cannot use what it reserved until this robot has moved on. Making this
        robot wait for it would leave both standing until they are declared stuck.
        """
        return any(cell == robot.cell for cell in owner.path[1:])

    def _maybe_assign_hotspot_yield_path(
        self,
        robot: RobotRecord,
        *,
        conflict_cells: list[dict],
        yield_paths: dict[int, list[dict]],
        yield_reasons: Optional[dict[int, str]] = None,
    ) -> None:
        if robot.id in yield_paths:
            return
        related_cells = [dict(robot.cell), *[dict(cell) for cell in conflict_cells]]
        if not any((cell["col"], cell["row"]) in self._choke_point_set for cell in related_cells):
            return
        backout_path = self._best_hotspot_refuge_path(robot, max_distance=5, blocked_cells=related_cells)
        if len(backout_path) <= 1:
            return
        yield_paths[robot.id] = backout_path
        if yield_reasons is not None:
            yield_reasons[robot.id] = "yielding from choke point"

    def _wait_cycles(self, wait_edges: dict[int, int]) -> list[list[int]]:
        cycles: list[list[int]] = []
        seen_cycles: set[tuple[int, ...]] = set()
        for start in wait_edges:
            order: list[int] = []
            positions: dict[int, int] = {}
            current = start
            while current in wait_edges:
                if current in positions:
                    cycle = order[positions[current]:]
                    if cycle:
                        normalized = tuple(sorted(cycle))
                        if normalized not in seen_cycles:
                            seen_cycles.add(normalized)
                            cycles.append(cycle)
                    break
                positions[current] = len(order)
                order.append(current)
                current = wait_edges[current]
        return cycles

    def _deadlock_recovery_victim(self, cycle_robot_ids: list[int]) -> Optional[RobotRecord]:
        candidates = [robot for robot in self.robots if robot.id in cycle_robot_ids]
        if not candidates:
            return None

        def victim_key(robot: RobotRecord) -> tuple[int, int, int, int, int]:
            deadline_slack = (
                robot.current_task_deadline_tick - self.current_tick
                if robot.current_task_deadline_tick >= 0
                else 10**9
            )
            return (
                1 if not robot.carrying_package_id else 0,
                1 if self._robot_motion_priority_rank(robot) >= 3 else 0,
                deadline_slack,
                self._robot_motion_priority_rank(robot),
                robot.blocked_ticks,
            )

        return max(candidates, key=victim_key)

    def _resolve_wait_cycle_deadlocks(
        self,
        *,
        wait_edges: dict[int, int],
        intents: dict[int, dict],
        blocked: set[int],
        yield_paths: dict[int, list[dict]],
        yield_reasons: dict[int, str],
    ) -> None:
        for cycle_robot_ids in self._wait_cycles(wait_edges):
            victim = self._deadlock_recovery_victim(cycle_robot_ids)
            if victim is None or victim.id in yield_paths:
                continue
            conflict_cells = [dict(victim.cell)]
            for robot_id in cycle_robot_ids:
                robot = next((entry for entry in self.robots if entry.id == robot_id), None)
                if robot is not None:
                    conflict_cells.append(dict(robot.cell))
                intent = intents.get(robot_id)
                if intent is not None:
                    conflict_cells.append(dict(intent))
            backout_path = self._best_hotspot_refuge_path(victim, max_distance=6, blocked_cells=conflict_cells)
            if len(backout_path) <= 1:
                continue
            blocked.add(victim.id)
            yield_paths[victim.id] = backout_path
            yield_reasons[victim.id] = "deadlock recovery"

    def _evacuate_idle_hotspot_robots(self) -> None:
        self._corridor_manager().evacuate_idle(self)

    def _park_idle_robots(self) -> None:
        if self._has_pending_robot_work():
            return

        idle_robots = [
            robot for robot in self.robots
            if not robot.task_id and robot.state == "IDLE" and robot.health_status == "ok" and not self._robot_needs_charge(robot) and not self._arcade_held(robot)
        ]

        for robot in sorted(idle_robots, key=lambda entry: entry.id):
            target = self._robot_parking_cell(robot)
            if robot.cell == target:
                if robot.path != [dict(robot.cell)]:
                    robot.path = [dict(robot.cell)]
                    robot.planned_path = [dict(robot.cell)]
                continue
            next_path = self._route_avoiding_stationary_robots(robot, target)
            if robot.path != next_path:
                robot.path = next_path
                robot.planned_path = list(next_path)

    # ── Path planning ────────────────────────────────────────────────────────

    def _replan_all_robots(self) -> None:
        active: list[dict] = []
        adjustable: list[dict] = []
        goals: dict[int, dict] = {}
        fixed_paths: dict[int, list[dict]] = {}
        preferred_paths: dict[int, list[dict]] = {}
        shared_goal_counts: dict[tuple[int, int], int] = {}
        zone_load = self._active_zone_load()
        choke_points = self._choke_point_set
        dock_buffer_cells = self._dock_buffer_cell_set

        def cell_cost(current: dict, nxt: dict, _time_step: int) -> float:
            key = (nxt["col"], nxt["row"])
            cost = self.traffic_heat.get(key, 0.0)
            if key in choke_points:
                cost += CHOKE_POINT_COST
            if key in dock_buffer_cells:
                cost += 0.8
            cost += max(0, zone_load.get(self._cell_zone(nxt), 0) - 2) * 0.12
            cost += self._dynamic_safety_cost(nxt)
            return min(5.0, cost)

        for robot in self.robots:
            if self._arcade_held(robot):
                held_path = [dict(robot.cell)]
                if len(robot.path) > 1:
                    held_path.append(dict(robot.path[1]))
                fixed_paths[robot.id] = held_path
                goals[robot.id] = dict(robot.path[1]) if len(robot.path) > 1 else dict(robot.cell)
                continue
            goal = self._goal_for_robot(robot)
            if goal is None:
                continue
            goals[robot.id] = goal
            shared_goal_counts[(goal["col"], goal["row"])] = shared_goal_counts.get((goal["col"], goal["row"]), 0) + 1

        for robot in self.robots:
            if self._arcade_held(robot):
                continue
            goal = goals.get(robot.id)
            if goal is None:
                continue
            goal_key = (goal["col"], goal["row"])
            has_stable_goal = bool(robot.path) and robot.path[-1] == goal
            has_unique_goal = shared_goal_counts[goal_key] == 1
            planner_entry = {
                "id": robot.id,
                "cell": dict(robot.cell),
                "taskType": self._robot_task_type(robot),
                "priorityRank": self._robot_motion_priority_rank(robot),
            }

            if has_stable_goal and has_unique_goal and robot.blocked_ticks == 0:
                fixed_paths[robot.id] = [dict(cell) for cell in robot.path]
                if len(robot.path) > 1:
                    adjustable.append(planner_entry)
                continue

            if (
                (robot.state in {"PICKING", "DROPPING"} or len(robot.path) == 1)
                and robot.cell == goal
                and has_unique_goal
            ):
                fixed_paths[robot.id] = [dict(robot.cell)]
                continue

            if has_stable_goal:
                preferred_paths[robot.id] = [dict(cell) for cell in robot.path]
            active.append(planner_entry)

        if not active and not fixed_paths:
            self.needs_replan = False
            self.urgent_replan = False
            self.last_replan_tick = self.current_tick
            return

        support_allow_cells = [dict(robot.cell) for robot in self.robots]
        support_allow_cells.extend(dict(goal) for goal in goals.values())

        environment = self._planner_environment(support_allow_cells)
        plan_result = self.planner.plan_paths(
            PlanPathsRequest(
                active=active,
                goals=goals,
                fixed_paths=fixed_paths,
                preferred_paths=preferred_paths,
                environment=environment,
                traffic=PlannerTrafficState(cell_cost_fn=cell_cost),
                adjustable=adjustable,
            )
        )
        planned = plan_result.paths
        if plan_result.ordered_steps:
            self.planned_order.follow(planned, environment.exclusive_segments, plan_result.ordered_steps)
        else:
            self.planned_order.clear()
        self.metrics["cbsConflictsResolved"] += plan_result.conflicts_resolved
        self.metrics["totalReplans"] += 1
        self.metrics["avgNodesExpanded"] = (
            (self.metrics["avgNodesExpanded"] * max(self.metrics["totalReplans"] - 1, 0) + plan_result.total_nodes) / self.metrics["totalReplans"]
        )
        if planned:
            self.metrics["longestPath"] = max(self.metrics["longestPath"], max(len(path) for path in planned.values()))

        for robot in self.robots:
            if robot.id in planned:
                previous_next = robot.path[1] if len(robot.path) > 1 else dict(robot.cell)
                new_next = planned[robot.id][1] if len(planned[robot.id]) > 1 else dict(robot.cell)
                if previous_next != new_next:
                    if robot.path and robot.path != planned[robot.id]:
                        self.route_churn += 1
                    robot.move_timer = 0
                robot.path = planned[robot.id]
                robot.planned_path = list(planned[robot.id])
        self.active_choke_reservations = sum(
            1
            for path in planned.values()
            for cell in path[:12]
            if (cell["col"], cell["row"]) in choke_points
        )
        self.needs_replan = False
        self.urgent_replan = False
        self.last_replan_tick = self.current_tick

    # ── Robot tick ───────────────────────────────────────────────────────────

    def _advance_robots(self) -> None:
        ready_moves: list[tuple[RobotRecord, dict]] = []
        self.planned_order.skip_waits(self.robots)
        occupied_now = {(robot.cell["col"], robot.cell["row"]): robot.id for robot in self.robots}

        for robot in self.robots:
            if robot.task_id or robot.state in {"TO_CHARGE", "CHARGING"}:
                robot.busy_ticks += 1

            if robot.state in {"OFFLINE", "MAINTENANCE"}:
                continue

            if len(robot.path) > 1:
                robot.move_timer += 1
                if robot.move_timer >= self._ticks_per_cell_for_robot(robot):
                    ready_moves.append((robot, dict(robot.path[1])))
                continue

            self._robot_tick(robot)

        letting_others_pass = self.planned_order.held_back([robot for robot, _ in ready_moves], self.robots)
        if any(
            robot.id in letting_others_pass
            and robot.move_timer >= self._ticks_per_cell_for_robot(robot) + PLANNED_WAIT_LIMIT_TICKS
            for robot in self.robots
        ):
            # Whoever should go first is not coming. Let the ordinary right-of-way rules sort it out.
            self.planned_order.clear()
            self._request_replan(urgent=True)
            letting_others_pass = {}
        self.wait_ticks += len(letting_others_pass)
        ready_moves = [(robot, cell) for robot, cell in ready_moves if robot.id not in letting_others_pass]
        if not ready_moves:
            return

        target_counts: dict[tuple[int, int], int] = {}
        intents = {robot.id: next_cell for robot, next_cell in ready_moves}
        for next_cell in intents.values():
            key = (next_cell["col"], next_cell["row"])
            target_counts[key] = target_counts.get(key, 0) + 1

        blocked: set[int] = set()
        ready_by_id = {robot.id: robot for robot, _ in ready_moves}
        robots_by_id = {robot.id: robot for robot in self.robots}
        priority_by_id = {robot.id: self._robot_motion_priority_key(robot) for robot, _ in ready_moves}
        yield_paths: dict[int, list[dict]] = {}
        yield_reasons: dict[int, str] = {}
        wait_edges: dict[int, int] = {}
        self._corridor_manager().gate_ready_moves(
            self, ready_moves, blocked, yield_paths, yield_reasons, wait_edges
        )
        # Read these after the gate: a robot it sent to wait no longer needs the cells it had reserved.
        choke_reservations = self._active_choke_reservation_map()
        hotspot_traffic = self._robots_travelling_in_hotspots()
        # Robots on the same joint plan already know who goes first; the rules below are for the others.
        in_planned_order = self.planned_order.followers(self.robots)
        target_winners: dict[tuple[int, int], int] = {}
        for target_key, count in target_counts.items():
            if count <= 1:
                continue
            contenders = [
                robot.id
                for robot, next_cell in ready_moves
                if (next_cell["col"], next_cell["row"]) == target_key
            ]
            target_winners[target_key] = min(contenders, key=lambda robot_id: priority_by_id[robot_id])

        for robot, next_cell in ready_moves:
            target_key = (next_cell["col"], next_cell["row"])
            current_segment = self._hotspot_segment_id(robot.cell)
            target_segment = self._hotspot_segment_id(next_cell)
            if target_segment is not None and target_segment != current_segment:
                travellers = hotspot_traffic.get(target_segment, [])
                if robot.id in in_planned_order:
                    travellers = [entry for entry in travellers if entry[0].id not in in_planned_order]
                owner_robot = self._hotspot_traffic_ahead(robot, next_cell, travellers)
                if owner_robot is not None:
                    blocked.add(robot.id)
                    wait_edges[robot.id] = owner_robot.id
                    self._maybe_assign_hotspot_yield_path(
                        robot,
                        conflict_cells=[next_cell, owner_robot.cell],
                        yield_paths=yield_paths,
                        yield_reasons=yield_reasons,
                    )
                    continue

            reserved_owner_id = choke_reservations.get(target_key)
            if reserved_owner_id is not None and reserved_owner_id != robot.id:
                owner_robot = robots_by_id.get(reserved_owner_id)
                if (
                    owner_robot is not None
                    and not (robot.id in in_planned_order and owner_robot.id in in_planned_order)
                    and self._robot_motion_priority_key(owner_robot) <= priority_by_id[robot.id]
                    and not self._robot_is_ahead_of(robot, owner_robot)
                ):
                    blocked.add(robot.id)
                    wait_edges[robot.id] = reserved_owner_id
                    self._maybe_assign_hotspot_yield_path(
                        robot,
                        conflict_cells=[next_cell, owner_robot.cell],
                        yield_paths=yield_paths,
                        yield_reasons=yield_reasons,
                    )
                    continue

            if self._is_worker_priority_stop(robot, next_cell):
                blocked.add(robot.id)
                continue

            winner = target_winners.get(target_key)
            if winner is not None and winner != robot.id:
                blocked.add(robot.id)
                wait_edges[robot.id] = winner
                self._maybe_assign_hotspot_yield_path(
                    robot,
                    conflict_cells=[next_cell],
                    yield_paths=yield_paths,
                    yield_reasons=yield_reasons,
                )
                continue

            occupant_id = occupied_now.get(target_key)
            if occupant_id is None or occupant_id == robot.id:
                continue

            occupant_next = intents.get(occupant_id)
            if occupant_next is None:
                blocked.add(robot.id)
                wait_edges[robot.id] = occupant_id
                occupant_robot = robots_by_id.get(occupant_id)
                self._maybe_assign_hotspot_yield_path(
                    robot,
                    conflict_cells=[next_cell, occupant_robot.cell if occupant_robot is not None else next_cell],
                    yield_paths=yield_paths,
                    yield_reasons=yield_reasons,
                )
                continue

            if occupant_next["col"] == robot.cell["col"] and occupant_next["row"] == robot.cell["row"]:
                occupant_robot = robots_by_id.get(occupant_id)
                blocked.add(robot.id)
                blocked.add(occupant_id)
                wait_edges[robot.id] = occupant_id
                wait_edges[occupant_id] = robot.id
                if occupant_robot is None:
                    continue
                robot_priority = priority_by_id[robot.id]
                occupant_priority = priority_by_id[occupant_id]
                loser = occupant_robot if robot_priority < occupant_priority else robot
                self._maybe_assign_hotspot_yield_path(
                    loser,
                    conflict_cells=[next_cell, occupant_next],
                    yield_paths=yield_paths,
                    yield_reasons=yield_reasons,
                )

        self._resolve_wait_cycle_deadlocks(
            wait_edges=wait_edges,
            intents=intents,
            blocked=blocked,
            yield_paths=yield_paths,
            yield_reasons=yield_reasons,
        )
        self._hold_followers_of_blocked_robots(
            ready_moves=ready_moves,
            occupied_now=occupied_now,
            blocked=blocked,
        )

        for robot, next_cell in ready_moves:
            if robot.id in blocked:
                backout_path = yield_paths.get(robot.id)
                if backout_path is not None:
                    if robot.path != backout_path:
                        robot.path = backout_path
                        robot.planned_path = list(backout_path)
                    self._register_robot_blockage(
                        robot,
                        reason=yield_reasons.get(robot.id, "yielding from choke point"),
                        heat_weight=1.4,
                    )
                    continue

                if not robot.task_id and robot.state == "IDLE":
                    robot.path = [dict(robot.cell)]
                    robot.planned_path = [dict(robot.cell)]
                    robot.move_timer = 0
                    self._clear_robot_blockage(robot)
                    self.wait_ticks += 1
                    self._record_traffic_heat(robot.cell, 0.9)
                    continue

                self._register_robot_blockage(robot, reason="stuck in aisle")
                continue

            previous = dict(robot.cell)
            robot.cell = next_cell
            robot.path = robot.path[1:]
            robot.planned_path = list(robot.path)
            robot.move_timer = 0
            if self._arcade_held(robot):
                robot.arcade_command = None
            self._clear_robot_blockage(robot)
            if robot.health_status == "blocked":
                self._clear_robot_fault(robot)
            if previous == next_cell:
                self.wait_ticks += 1
                self._record_traffic_heat(next_cell, 0.9)
            else:
                self._record_traffic_heat(next_cell, 0.55)
            robot.total_distance_traveled += self._step_travel_cost(previous, next_cell)
            robot.battery_level = max(
                0.0,
                robot.battery_level - BATTERY_MOVE_DRAIN - (BATTERY_CARRYING_DRAIN if robot.carrying_package_id else 0.0),
            )
            robot.battery_status = self._battery_status_for_level(robot.battery_level)

    def _hold_followers_of_blocked_robots(
        self,
        *,
        ready_moves: list[tuple[RobotRecord, dict]],
        occupied_now: dict[tuple[int, int], int],
        blocked: set[int],
    ) -> None:
        """Stop a robot from entering a cell whose occupant was itself just told to wait.

        A line of robots moves together only if the front one moves, so each hold is passed
        back along the line until nothing changes.
        """
        moving = {robot.id for robot, _ in ready_moves}
        changed = True
        while changed:
            changed = False
            for robot, next_cell in ready_moves:
                if robot.id in blocked:
                    continue
                occupant_id = occupied_now.get((next_cell["col"], next_cell["row"]))
                if occupant_id is None or occupant_id == robot.id:
                    continue
                if occupant_id in blocked or occupant_id not in moving:
                    blocked.add(robot.id)
                    changed = True

    def _robot_tick(self, robot: RobotRecord) -> None:
        if self._arcade_held(robot):
            return
        if robot.state == "CHARGING":
            return
        if robot.state in {"OFFLINE", "MAINTENANCE"}:
            return

        task = self._get_task(robot.task_id)
        if task is None:
            if robot.state == "TO_CHARGE":
                return
            robot.state = "IDLE"
            self._clear_robot_blockage(robot)
            return

        if robot.state == "TO_PICKUP":
            if task.pickup_cell is None or robot.cell != task.pickup_cell:
                if task.pickup_cell is not None and robot.cell != task.pickup_cell and len(robot.path) <= 1:
                    self._register_robot_blockage(
                        robot,
                        reason="no path to pickup",
                        heat_weight=1.2,
                        preserve_move_timer=False,
                    )
                self._request_replan()
                return
            robot.state = "PICKING"
            if task.order_id and task.type in {"RETRIEVE", "CROSS_DOCK"}:
                self._mark_order_status(task.order_id, "picking")
            robot.action_timer = PICKUP_DURATION
            return

        if robot.state == "PICKING":
            robot.action_timer -= 1
            if robot.action_timer <= 0:
                self._claim_package(robot, task)
                robot.state = "TO_DROPOFF"
                robot.path = [dict(robot.cell)]
                robot.planned_path = list(robot.path)
                self._request_replan(urgent=True)
            return

        if robot.state == "TO_DROPOFF":
            if task.deposit_cell is None or robot.cell != task.deposit_cell:
                if task.deposit_cell is not None and robot.cell != task.deposit_cell and len(robot.path) <= 1:
                    self._register_robot_blockage(
                        robot,
                        reason="no path to dropoff",
                        heat_weight=1.2,
                        preserve_move_timer=False,
                    )
                self._request_replan()
                return
            robot.state = "DROPPING"
            robot.action_timer = DEPOSIT_DURATION
            return

        if robot.state == "DROPPING":
            robot.action_timer -= 1
            if robot.action_timer <= 0:
                self._complete_task(robot, task)
            return

    def _claim_package(self, robot: RobotRecord, task: TaskRecord) -> None:
        package = self.packages.get(task.package_id)
        if package is None:
            return
        if task.type == "STAGE":
            if package.id in self.inbound_queue:
                self.inbound_queue.remove(package.id)
        elif task.type in {"STORE", "CROSS_DOCK"}:
            if package.id in self.stow_ready_queue:
                self.stow_ready_queue.remove(package.id)
            self._remove_package_from_bin_queue(package.id)
        elif task.type == "SHIP":
            if package.id in self.shipping_ready_queue:
                self.shipping_ready_queue.remove(package.id)
        else:
            self._clear_slot(task.source_slot_id)
        package.location = "ROBOT"
        package.robot_id = robot.id
        if task.type in {"STORE", "CROSS_DOCK"} and not package.pickup_confirmed:
            package.pickup_confirmed = True
            self._push_event(
                "info",
                "store",
                f"R{robot.id} confirmed pickup scan for Item {package.item_type} ({package.id})",
            )
        next_state = "picked" if task.type in {"RETRIEVE", "CROSS_DOCK"} else package.inventory_state
        self._set_package_inventory_state(package, next_state)
        if task.type in {"RETRIEVE", "CROSS_DOCK"}:
            package.request_state = "retrieving"
        robot.carrying_package_id = package.id

    def _complete_task(self, robot: RobotRecord, task: TaskRecord) -> None:
        package = self.packages.get(task.package_id)
        if task.type == "STAGE" and package is not None:
            package.location = "RECEIVING_STAGE"
            package.slot_id = ""
            package.robot_id = -1
            self._set_package_inventory_state(package, "staged")
            self._enqueue_package(self.staged_inbound, package.id)
            self.metrics["workflowCounts"]["staged"] += 1
            self._push_event(
                "success",
                "stage",
                f"R{robot.id} moved Item {package.item_type} ({package.id}) into receiving staging",
            )
        elif task.type in {"STORE", "REPLENISH"} and package is not None:
            self._fill_slot(task.target_slot_id, package)
            package.location = "SLOT"
            package.slot_id = task.target_slot_id
            package.robot_id = -1
            self._set_package_inventory_state(package, "stored")
            self.metrics["workflowCounts"]["stored"] += 1
            rack = self._rack_by_slot_id[task.target_slot_id]
            action = "replenished" if task.type == "REPLENISH" else "stored"
            self._push_event(
                "success",
                task.type.lower(),
                f"R{robot.id} {action} Item {package.item_type} ({package.id}) at {rack['label']}-{self._slot_index(task.target_slot_id)}",
            )
            if task.type == "REPLENISH":
                self.metrics["replenishmentsCompleted"] += 1
        elif task.type in {"RETRIEVE", "CROSS_DOCK"}:
            self._remove_waiting_outbound(task.order_id)
            self._remove_waiting_inbound(task.package_id)
            if package is not None:
                if task.deposit_cell is not None:
                    self._set_outbound_placement_slot(task.deposit_cell, package.id)
                package.location = "OUTBOUND_PLACEMENT"
                package.robot_id = -1
                self._set_package_inventory_state(package, "picked")
                package.request_state = "staged_for_release"
                self.metrics["workflowCounts"]["picked"] += 1
            if task.order_id:
                order = self.orders.get(task.order_id)
                if order is not None:
                    for line in order.line_items:
                        if line.item_type == task.item_type and line.shipped_quantity < line.quantity:
                            line.request_state = "staged_for_release"
                            break
            self._push_event(
                "success",
                task.type.lower(),
                f"R{robot.id} placed Item {task.item_type} ({task.package_id}) on the outbound placement band",
            )
        elif task.type == "SHIP":
            order = next((entry for entry in self.outbound_queue if entry.id == task.order_id), None)
            if order:
                self.outbound_queue.remove(order)
            self._remove_waiting_outbound(task.order_id)
            if package is not None:
                self._set_package_inventory_state(package, "shipped")
                self.packages.pop(package.id, None)
            self._mark_order_status(task.order_id, "shipped")
            self.metrics["outboundCompleted"] += 1
            self.metrics["workflowCounts"]["shipped"] += 1
            self.completed_outbound_ticks.append(self.current_tick)
            self._push_event(
                "success",
                "ship",
                f"R{robot.id} moved Item {task.item_type} ({task.package_id}) from shipping staging to truck pickup lane",
            )

        self._deregister_task(task)
        task.status = "DONE"
        task.completed_at = self.current_tick
        robot.task_id = ""
        robot.state = "IDLE"
        robot.carrying_package_id = ""
        robot.tasks_completed += 1
        robot.action_timer = 0
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.current_task_started_at = -1
        robot.current_task_deadline_tick = -1
        self._clear_robot_blockage(robot)
        self._request_replan()

    # ── Fleet realism ───────────────────────────────────────────────────────

    def _update_robot_energy_and_health(self) -> None:
        for robot in self.robots:
            if robot.state == "CHARGING":
                robot.battery_level = min(100.0, robot.battery_level + BATTERY_CHARGE_RATE)
            elif robot.task_id:
                robot.battery_level = max(0.0, robot.battery_level - BATTERY_BUSY_DRAIN)
            else:
                robot.battery_level = max(0.0, robot.battery_level - BATTERY_IDLE_DRAIN)

            robot.battery_status = self._battery_status_for_level(robot.battery_level)

            if robot.health_status == "degraded":
                robot.maintenance_remaining_ticks = max(0, robot.recovery_tick - self.current_tick)
            elif robot.health_status in {"offline", "maintenance", "stuck"}:
                robot.maintenance_remaining_ticks = max(0, robot.recovery_tick - self.current_tick)
            else:
                robot.maintenance_remaining_ticks = 0

            if robot.current_task_deadline_tick > 0 and self.current_tick > robot.current_task_deadline_tick:
                # Fire once. A loaded robot keeps its task, so re-arming every tick would
                # push recovery_tick out forever and leave a stuck robot offline for good.
                robot.current_task_deadline_tick = -1
                if robot.state not in {"OFFLINE", "MAINTENANCE"}:
                    self._set_robot_health(robot, "degraded", "missed_task_deadline", DEGRADED_RECOVERY_TICKS)
                    self._release_robot_task(robot, "missed task deadline")

            if robot.battery_status == "critical" and robot.task_id and robot.state not in {"OFFLINE", "MAINTENANCE"}:
                self._set_robot_health(robot, "low_battery", "low_battery", DEGRADED_RECOVERY_TICKS)
                self._release_robot_task(robot, "critical battery")
            elif robot.battery_status in {"low", "critical"} and robot.health_status == "ok":
                robot.health_status = "low_battery"
                robot.health_fault = "low_battery"
            elif robot.battery_status == "ready" and robot.health_status == "low_battery":
                self._clear_robot_fault(robot)

        self.degraded_throughput_mode = self._hard_fault_count() >= self.degraded_throughput_unhealthy_threshold

    def _maybe_inject_fault(self) -> None:
        if self.current_tick < self.next_fault_tick:
            return
        if self._hard_fault_count() >= self.fault_pause_unhealthy_threshold:
            self.next_fault_tick = self.current_tick + self._next_interval_ticks(self.fault_mean_seconds)
            return
        eligible = [
            robot for robot in self.robots
            if robot.health_status == "ok" and not robot.carrying_package_id and robot.state not in {"CHARGING", "TO_CHARGE"}
        ]
        self.next_fault_tick = self.current_tick + self._next_interval_ticks(self.fault_mean_seconds)
        if not eligible:
            return
        robot = self.generator.choice(eligible)
        fault = "degraded" if self.generator.random() < 0.65 else "offline"
        if robot.task_id:
            self._release_robot_task(robot, fault)
        if fault == "degraded":
            self._set_robot_health(robot, "degraded", "degraded", DEGRADED_RECOVERY_TICKS)
        else:
            self._set_robot_health(robot, "offline", "offline", OFFLINE_RECOVERY_TICKS)
            robot.state = "OFFLINE"
            robot.path = [dict(robot.cell)]
            robot.planned_path = list(robot.path)
        self._push_event("warning", "fleet", f"R{robot.id} entered {fault} mode")

    def _free_recovery_cell(self, robot: RobotRecord) -> dict:
        """Free maintenance bay, then the robot's own charger, then where it already stands."""
        bays = self._maintenance_area()["serviceCells"]
        first = robot.id % len(bays)
        for cell in [*bays[first:], *bays[:first], robot.home_cell]:
            if not self._occupied_by_other(robot.id, cell):
                return dict(cell)
        return dict(robot.cell)

    def _recover_robots(self) -> None:
        for robot in self.robots:
            if robot.health_status in {"degraded", "offline", "maintenance", "stuck"} and robot.recovery_tick >= 0 and self.current_tick >= robot.recovery_tick:
                if robot.health_status in {"offline", "stuck"}:
                    robot.cell = self._free_recovery_cell(robot)
                    robot.path = [dict(robot.cell)]
                    robot.planned_path = list(robot.path)
                robot.battery_level = max(robot.battery_level, 65.0)
                robot.battery_status = self._battery_status_for_level(robot.battery_level)
                self._clear_robot_fault(robot)
                if self._get_task(robot.task_id) is not None:
                    robot.state = "TO_DROPOFF" if robot.carrying_package_id else "TO_PICKUP"
                    robot.path = [dict(robot.cell)]
                    robot.planned_path = list(robot.path)
                    self._request_replan(urgent=True)
                elif robot.state in {"OFFLINE", "MAINTENANCE"}:
                    robot.state = "IDLE"
                moved = " was taken to the maintenance bay, repaired and" if robot.cell in self._maintenance_area()["serviceCells"] else ""
                self._push_event("success", "recovery", f"R{robot.id}{moved} is dispatchable again")

    def _dispatch_charging_and_maintenance(self) -> None:
        charging_candidates = [
            robot for robot in self.robots
            if robot.health_status in {"low_battery", "charging"} or (not robot.task_id and self._robot_needs_charge(robot))
        ]
        for robot in charging_candidates:
            if self._arcade_held(robot):
                continue
            if robot.health_status == "charging" and robot.battery_level >= BATTERY_RESUME_THRESHOLD:
                self._clear_robot_fault(robot)
                robot.state = "IDLE"
                robot.charging_assignment = None
                robot.charging_queue_assignment = None
                continue

            if robot.task_id and robot.state not in {"TO_CHARGE", "CHARGING"}:
                continue

            charge_cell, queue_cell = self._charge_targets_for_robot(robot)
            robot.charging_assignment = dict(charge_cell) if charge_cell is not None else None
            robot.charging_queue_assignment = dict(queue_cell) if queue_cell is not None else None

            if charge_cell is not None and robot.cell == charge_cell:
                if robot.state != "CHARGING":
                    self._push_decision(
                        "charge",
                        f"R{robot.id} charging at home cell (battery {robot.battery_level:.0f}%)",
                        robotId=robot.id,
                        batteryLevel=round(robot.battery_level, 1),
                        reason="on_charger",
                    )
                robot.health_status = "charging"
                robot.health_fault = "charging"
                robot.state = "CHARGING"
                robot.path = [dict(robot.cell)]
                robot.planned_path = list(robot.path)
                continue

            target = charge_cell or queue_cell
            if target and not robot.task_id and robot.state not in {"OFFLINE", "MAINTENANCE"}:
                # Once admitted, a robot keeps its turn. Otherwise it stops halfway each time a
                # robot with less charge asks for the same column.
                if robot.state != "TO_CHARGE" and not self._corridor_manager().charge_approach_admitted(self, robot, target):
                    hold = self._corridor_manager().charge_hold_cell(self, robot, target)
                    if hold is not None and robot.cell != hold:
                        hold_path = self._route_avoiding_stationary_robots(robot, hold)
                        if hold_path and robot.path != hold_path:
                            robot.path = hold_path
                            robot.planned_path = list(hold_path)
                    continue
                # Keep a route that already leads to the charger. The fleet planner maintains it, and
                # replacing it every tick would restart the current move and the robot would never leave.
                on_route = robot.state == "TO_CHARGE" and len(robot.path) > 1 and robot.path[-1] == target
                next_path = robot.path if on_route else self._route_avoiding_stationary_robots(robot, target)
                if next_path:
                    path_changed = robot.path != next_path or robot.planned_path != next_path or robot.state != "TO_CHARGE"
                    if robot.state != "TO_CHARGE":
                        self._push_decision(
                            "charge",
                            f"R{robot.id} diverting to charge (battery {robot.battery_level:.0f}%)",
                            robotId=robot.id,
                            batteryLevel=round(robot.battery_level, 1),
                            reason="low_battery" if robot.health_status == "low_battery" else "charge_policy",
                        )
                    robot.state = "TO_CHARGE"
                    if path_changed:
                        robot.path = next_path
                        robot.planned_path = list(next_path)
                        self._request_replan()

        for robot in self.robots:
            if robot.health_status in {"offline", "stuck"}:
                robot.state = "OFFLINE"
                robot.path = [dict(robot.cell)]
                robot.planned_path = list(robot.path)
            elif robot.health_status == "maintenance":
                robot.state = "MAINTENANCE"

    # ── Robot helpers ────────────────────────────────────────────────────────

    def _goal_for_robot(self, robot: RobotRecord) -> Optional[dict]:
        if self._arcade_held(robot):
            return robot.arcade_command or (robot.path[1] if len(robot.path) > 1 else dict(robot.cell))
        if robot.state in {"CHARGING", "OFFLINE", "MAINTENANCE"}:
            return dict(robot.cell)
        if robot.state == "TO_CHARGE":
            return robot.charging_assignment or robot.charging_queue_assignment or dict(robot.cell)
        task = self._get_task(robot.task_id)
        if task is None:
            # An idle robot may be clearing a lane or driving to park. Without this the next
            # replan would send it to where it stands and cancel the move.
            return dict(robot.path[-1]) if robot.state == "IDLE" and robot.path else dict(robot.cell)
        if robot.state == "PICKING":
            return dict(robot.cell)
        if robot.state == "DROPPING":
            return dict(robot.cell)
        if robot.state == "TO_PICKUP":
            return task.pickup_cell
        if robot.state == "TO_DROPOFF":
            return task.deposit_cell
        return None

    def _robot_goal_snapshot(self, robot: RobotRecord, task: Optional[TaskRecord]) -> Optional[dict]:
        if robot.state in {"TO_CHARGE", "CHARGING"}:
            target = robot.charging_assignment or robot.charging_queue_assignment
            return dict(target) if target else None
        if task is None:
            return None
        if robot.state in {"TO_PICKUP", "PICKING"}:
            return dict(task.pickup_cell) if task.pickup_cell else None
        if robot.state in {"TO_DROPOFF", "DROPPING"}:
            return dict(task.deposit_cell) if task.deposit_cell else None
        return None

    def _robot_task_type(self, robot: RobotRecord) -> str:
        if robot.state in {"TO_CHARGE", "CHARGING"}:
            return "CHARGE"
        if robot.state in {"OFFLINE", "MAINTENANCE"}:
            return "RECOVERY"
        task = self._get_task(robot.task_id)
        return task.type if task else "PARK"

    def _robot_motion_priority_rank(self, robot: RobotRecord) -> int:
        if robot.carrying_package_id:
            return 0
        task = self._get_task(robot.task_id)
        if task is not None and task.type in {"RETRIEVE", "CROSS_DOCK"}:
            return 1
        if task is not None and task.type == "STORE":
            return 2
        if robot.state in {"TO_CHARGE", "CHARGING"}:
            return 3
        return 4

    def _robot_motion_priority_key(self, robot: RobotRecord) -> tuple[int, int]:
        return (self._robot_motion_priority_rank(robot), robot.id)

    def _select_assignment(
        self,
        idle_robots: list[RobotRecord],
        pickup_options: list[dict],
        dropoff_options: list[dict],
        task: Optional[TaskRecord] = None,
    ) -> Optional[tuple[RobotRecord, dict, dict]]:
        best_choice: Optional[tuple[tuple[float, float, int, int, int], RobotRecord, dict, dict]] = None
        zone_load = self._active_zone_load()
        dock_load = self._dock_approach_load()
        choke_points = self._choke_point_set
        dock_buffer_cells = self._dock_buffer_cell_set
        urgency_bonus = 0.0
        order = self.orders.get(task.order_id) if task and task.order_id else None
        if order is not None:
            slack = max(0, order.sla_tick - self.current_tick)
            urgency_bonus = -3.0 if slack < 120 else -1.2 if slack < 240 else 0.0

        for robot in idle_robots:
            for pickup in pickup_options:
                pickup_cost = self._travel_cost(robot.cell, pickup)
                for dropoff in dropoff_options:
                    if not self._robot_can_accept_task_before_charge(robot, pickup, dropoff):
                        continue
                    trip_cost = pickup_cost + self._travel_cost(pickup, dropoff)
                    congestion_penalty = self._cell_congestion_cost(
                        robot.cell,
                        pickup,
                        0,
                        zone_load=zone_load,
                        choke_points=choke_points,
                        dock_buffer_cells=dock_buffer_cells,
                    ) + self._cell_congestion_cost(
                        pickup,
                        dropoff,
                        1,
                        zone_load=zone_load,
                        choke_points=choke_points,
                        dock_buffer_cells=dock_buffer_cells,
                    )
                    service_zone_penalty = zone_load.get(self._cell_zone(dropoff), 0) * 0.5
                    dock_penalty = 0.0
                    dock_id = self._dock_for_cell(dropoff) or self._dock_for_cell(pickup)
                    if dock_id is not None:
                        dock_penalty = dock_load.get(dock_id, 0) * 0.6
                    total_cost = trip_cost + congestion_penalty + service_zone_penalty + dock_penalty + urgency_bonus
                    ranking = (
                        round(total_cost, 3),
                        pickup_cost,
                        robot.id,
                        pickup["row"],
                        pickup["col"],
                        dropoff["row"],
                        dropoff["col"],
                    )
                    if best_choice is None or ranking < best_choice[0]:
                        best_choice = (ranking, robot, dict(pickup), dict(dropoff))

        if best_choice is None:
            return None
        return best_choice[1], best_choice[2], best_choice[3]

    # ── Task helpers ─────────────────────────────────────────────────────────

    def _active_task_count(self) -> int:
        return sum(1 for task in self.tasks if task.status not in {"DONE", "CANCELLED"})

    def _inflight_task_count(self) -> int:
        return sum(1 for task in self.tasks if task.status == "ASSIGNED")

    def _dispatch_group_for_task(self, task: "TaskRecord") -> str:
        if task.type in {"STORE", "REPLENISH"}:
            return "store"
        if task.type in {"RETRIEVE", "CROSS_DOCK"}:
            return "retrieve"
        return "other"

    def _inflight_dispatch_group_counts(self) -> dict[str, int]:
        counts = {"store": 0, "retrieve": 0}
        for task in self.tasks:
            if task.status != "ASSIGNED":
                continue
            group = self._dispatch_group_for_task(task)
            if group in counts:
                counts[group] += 1
        return counts

    def _effective_task_assignment_capacity(self) -> int:
        reserve_threshold = int(self.dispatch_strategy_config.get("chargeReserveSlotThreshold", 2) or 2)
        reserve_slots = int(self.dispatch_strategy_config.get("chargeReserveSlots", 1) or 1)
        charge_pressure = sum(
            1
            for robot in self.robots
            if not robot.task_id and robot.health_status == "low_battery"
        )
        reserved_charge_slots = reserve_slots if charge_pressure >= reserve_threshold else 0
        return max(1, self.max_tasks_in_flight - reserved_charge_slots)

    def _desired_dispatch_group_floors(self, effective_capacity: int) -> dict[str, int]:
        floors = {"store": 0, "retrieve": 0}
        storage_backlog = len(self.stow_ready_queue) + len(self.waiting_inbound)
        outbound_backlog = len(self.waiting_outbound)
        pending_retrieve_tasks = sum(
            1 for t in self.tasks if t.status == "PENDING" and t.type in {"RETRIEVE", "CROSS_DOCK"}
        )
        active_outbound_demand = outbound_backlog + pending_retrieve_tasks
        stow_ready_age = self._queue_age_seconds(self.stow_ready_queue)
        waiting_inbound_age = self._queue_age_seconds(self.waiting_inbound)
        storage_backlog_age = max(stow_ready_age, waiting_inbound_age)
        predictive_pressures = self.predictive_flow_control.get("pressures", {})
        storage_pressure = float(predictive_pressures.get("storagePressure", 0.0) or 0.0)
        outbound_pressure = float(predictive_pressures.get("outboundPressure", 0.0) or 0.0)
        store_floor_bias = int(self.dispatch_strategy_config.get("storeFloorBias", 0) or 0)
        retrieve_floor_bias = int(self.dispatch_strategy_config.get("retrieveFloorBias", 0) or 0)
        favor_store_floor = False
        favor_retrieve_floor = False

        if storage_backlog > 0:
            floors["store"] = 2 if self.controller_prefer_store_tasks or storage_backlog >= max(3, outbound_backlog + 1) else 1
            floors["store"] += store_floor_bias
            favor_store_floor = (
                self.controller_prefer_store_tasks
                or storage_pressure >= max(outbound_pressure, 1.05)
                or storage_backlog_age >= 20.0
                or storage_backlog >= max(5, outbound_backlog + 2)
            )
            if effective_capacity >= 3 and favor_store_floor:
                floors["store"] = max(floors["store"], 3)
        if active_outbound_demand > 0:
            floors["retrieve"] = min(4, active_outbound_demand)
            floors["retrieve"] += retrieve_floor_bias
            favor_retrieve_floor = (
                self.controller_prefer_retrieve_tasks
                or outbound_pressure >= max(storage_pressure, 1.05)
                or active_outbound_demand >= max(5, storage_backlog + 2)
            )

        while floors["store"] + floors["retrieve"] > effective_capacity:
            if favor_store_floor and floors["retrieve"] > 0:
                floors["retrieve"] -= 1
            elif favor_retrieve_floor and floors["store"] > 0:
                floors["store"] -= 1
            elif floors["retrieve"] > floors["store"]:
                floors["retrieve"] -= 1
            elif floors["store"] > floors["retrieve"]:
                floors["store"] -= 1
            elif self.controller_prefer_store_tasks and floors["retrieve"] > 0:
                floors["retrieve"] -= 1
            elif self.controller_prefer_retrieve_tasks and floors["store"] > 0:
                floors["store"] -= 1
            elif floors["retrieve"] > 0:
                floors["retrieve"] -= 1
            elif floors["store"] > 0:
                floors["store"] -= 1
            else:
                break

        return floors

    def _register_task(self, task: "TaskRecord") -> None:
        self.tasks.append(task)
        if task.package_id:
            self._active_tasks_by_package_id[task.package_id] = task.id
        if task.order_id:
            self._active_tasks_by_order_id.setdefault(task.order_id, set()).add(task.id)

    def _deregister_task(self, task: "TaskRecord") -> None:
        if task.package_id:
            self._active_tasks_by_package_id.pop(task.package_id, None)
        if task.order_id:
            active = self._active_tasks_by_order_id.get(task.order_id)
            if active is not None:
                active.discard(task.id)
                if not active:
                    del self._active_tasks_by_order_id[task.order_id]

    def _task_exists_for_package(self, package_id: str) -> bool:
        return bool(package_id and package_id in self._active_tasks_by_package_id)

    def _task_exists_for_order(self, order_id: str) -> bool:
        return bool(order_id and self._active_tasks_by_order_id.get(order_id))

    def _get_task(self, task_id: str) -> Optional[TaskRecord]:
        return next((task for task in self.tasks if task.id == task_id and task.status != "DONE"), None)

    def _prune_done_tasks(self) -> None:
        """Remove completed tasks to prevent the list growing unboundedly."""
        self.tasks = [task for task in self.tasks if task.status != "DONE"]

    # ── Storage policy ──────────────────────────────────────────────────────

    def _refresh_storage_policy(self, force: bool = False) -> None:
        if not force and self.current_tick - self.storage_policy["lastRefreshTick"] < self.storage_policy_interval_ticks:
            return

        cutoff = self.current_tick - DEMAND_HISTORY_WINDOW_TICKS
        recent_demand = [entry for entry in self.demand_history if entry[0] >= cutoff]
        demand_counts = {item_type: 0 for item_type in ITEM_TYPES}
        order_sequence = [item_type for _tick, item_type in recent_demand]
        for _tick, item_type in recent_demand:
            demand_counts[item_type] += 1

        if recent_demand:
            window_ticks = max(1, recent_demand[-1][0] - recent_demand[0][0] + 1)
        else:
            window_ticks = DEMAND_HISTORY_WINDOW_TICKS

        demand_velocity = {
            item_type: round((count / max(1, window_ticks)) * TICK_RATE * 3600, 2)
            for item_type, count in demand_counts.items()
        }
        affinity = self._co_pick_affinity(order_sequence)

        profiles: dict[str, dict[str, Any]] = {}
        stockout_risks: list[dict[str, Any]] = []
        for item_type in ITEM_TYPES:
            fast_pick_units = self._stock_by_item_and_class(item_type, "fast_pick")
            reserve_units = self._stock_by_item_and_class(item_type, "reserve")
            overflow_units = self._stock_by_item_and_class(item_type, "overflow")
            total_units = fast_pick_units + reserve_units + overflow_units
            outstanding_orders = sum(1 for order in self.outbound_queue if order.item_type == item_type)
            waiting_orders = sum(1 for order in self.waiting_outbound if order.item_type == item_type)
            forecast_units = round((demand_velocity[item_type] / 3600.0) * (FORECAST_WINDOW_TICKS / TICK_RATE) + outstanding_orders, 2)
            fast_pick_target = max(
                1,
                min(
                    10,
                    int(round(forecast_units * 0.55 + outstanding_orders * 0.8 + (2 if demand_velocity[item_type] >= 220 else 0))),
                ),
            )
            replenishment_pressure = round(max(0, fast_pick_target - fast_pick_units) + waiting_orders * 0.7, 2)
            stockout_gap = max(0.0, forecast_units - total_units)
            risk_score = round(stockout_gap + max(0.0, waiting_orders * 0.8) + (0.25 if total_units == 0 and forecast_units > 0 else 0.0), 2)
            risk_level = "high" if risk_score >= 3 else "medium" if risk_score >= 1 else "low"
            target_location_class = "fast_pick" if demand_velocity[item_type] >= 200 or replenishment_pressure >= 2 else "reserve"
            co_pick_anchor = max(affinity[item_type], key=affinity[item_type].get, default="") if item_type in affinity else ""
            profiles[item_type] = {
                "itemType": item_type,
                "demandVelocityPerHour": demand_velocity[item_type],
                "replenishmentPressure": replenishment_pressure,
                "targetLocationClass": target_location_class,
                "fastPickTargetUnits": fast_pick_target,
                "fastPickUnits": fast_pick_units,
                "availableUnits": total_units,
                "forecastDemandUnits": forecast_units,
                "stockoutRisk": risk_score,
                "coPickAnchor": co_pick_anchor,
            }
            stockout_risks.append(
                {
                    "itemType": item_type,
                    "forecastDemandUnits": forecast_units,
                    "availableUnits": total_units,
                    "fastPickUnits": fast_pick_units,
                    "recommendedFastPickUnits": fast_pick_target,
                    "riskScore": risk_score,
                    "riskLevel": risk_level,
                }
            )

        location_class_utilization: dict[str, int] = {}
        stock_by_location_class: dict[str, int] = {}
        for rack in [*self.primary_racks, *self.buffer_racks]:
            location_class_utilization[rack["locationClass"]] = location_class_utilization.get(rack["locationClass"], 0) + len(rack["slots"])
            stock_by_location_class[rack["locationClass"]] = stock_by_location_class.get(rack["locationClass"], 0) + rack["stockLevel"]

        weighted_distance, random_baseline = self._slotting_distance_metrics(profiles)
        gain_percent = round(((random_baseline - weighted_distance) / max(1.0, random_baseline)) * 100, 1)
        fast_pick_capacity = max(1, sum(len(rack["slots"]) for rack in self.primary_racks if rack["locationClass"] == "fast_pick"))
        fast_pick_fill = sum(rack["stockLevel"] for rack in self.primary_racks if rack["locationClass"] == "fast_pick")
        fast_pick_fill_percent = round((fast_pick_fill / fast_pick_capacity) * 100, 1)

        self.storage_policy = {
            "lastRefreshTick": self.current_tick,
            "optimizationCadenceTicks": self.storage_policy_interval_ticks,
            "itemProfiles": profiles,
            "locationClassUtilization": location_class_utilization,
            "stockByLocationClass": stock_by_location_class,
            "stockoutRisks": sorted(stockout_risks, key=lambda entry: (-entry["riskScore"], entry["itemType"]))[:5],
        }
        self.metrics["slotting"] = {
            "weightedAssignedDistance": round(weighted_distance, 1),
            "randomBaselineDistance": round(random_baseline, 1),
            "gainPercent": gain_percent,
            "lastPolicyRefreshTick": self.current_tick,
            "optimizationCadenceTicks": self.storage_policy_interval_ticks,
            "stockoutRiskCount": sum(1 for risk in stockout_risks if risk["riskLevel"] != "low"),
            "fastPickFillPercent": fast_pick_fill_percent,
        }

    def _co_pick_affinity(self, order_sequence: list[str]) -> dict[str, dict[str, float]]:
        affinity = {item_type: {} for item_type in ITEM_TYPES}
        for index, item_type in enumerate(order_sequence):
            neighbors = order_sequence[index + 1:index + 4]
            for offset, other in enumerate(neighbors, start=1):
                if other == item_type:
                    continue
                weight = round(1.0 / offset, 2)
                affinity[item_type][other] = affinity[item_type].get(other, 0.0) + weight
                affinity[other][item_type] = affinity[other].get(item_type, 0.0) + weight
        return affinity

    def _stock_by_item_and_class(self, item_type: str, location_class: str) -> int:
        racks = [*self.primary_racks, *self.buffer_racks]
        return sum(
            1
            for rack in racks
            if rack["locationClass"] == location_class
            for slot in rack["slots"]
            if slot["packageId"] and slot["itemType"] == item_type
        )

    def _profile_for_item(self, item_type: str) -> dict[str, Any]:
        profile = self.storage_policy.get("itemProfiles", {}).get(item_type)
        if profile is not None:
            return profile
        return {
            "itemType": item_type,
            "demandVelocityPerHour": 0.0,
            "replenishmentPressure": 0.0,
            "targetLocationClass": "reserve",
            "fastPickTargetUnits": 1,
            "fastPickUnits": 0,
            "availableUnits": 0,
            "forecastDemandUnits": 0.0,
            "stockoutRisk": 0.0,
            "coPickAnchor": "",
        }

    def _slotting_distance_metrics(self, profiles: dict[str, dict[str, Any]]) -> tuple[float, float]:
        normal_racks = [rack for rack in [*self.primary_racks, *self.buffer_racks] if rack["locationClass"] in NORMAL_STORAGE_CLASSES]
        if not normal_racks:
            return 0.0, 0.0
        baseline_distance = sum(self._rack_pick_distance(rack) for rack in normal_racks) / max(1, len(normal_racks))
        weighted_distance = 0.0
        random_baseline = 0.0
        for rack in normal_racks:
            for slot in rack["slots"]:
                if not slot["packageId"] or not slot["itemType"]:
                    continue
                velocity = profiles.get(slot["itemType"], {}).get("demandVelocityPerHour", 0.0)
                weight = max(1.0, velocity / 40.0)
                weighted_distance += weight * self._rack_pick_distance(rack)
                random_baseline += weight * baseline_distance
        return weighted_distance, max(random_baseline, 1.0)

    def _storage_policy_summary_snapshot(self) -> dict[str, Any]:
        profiles = list(self.storage_policy.get("itemProfiles", {}).values())
        profiles.sort(key=lambda entry: (-entry["demandVelocityPerHour"], entry["itemType"]))
        return {
            "lastRefreshTick": self.storage_policy.get("lastRefreshTick", 0),
            "optimizationCadenceTicks": self.storage_policy.get("optimizationCadenceTicks", self.storage_policy_interval_ticks),
            "locationClassUtilization": dict(self.storage_policy.get("locationClassUtilization", {})),
            "stockByLocationClass": dict(self.storage_policy.get("stockByLocationClass", {})),
            "stockoutRisks": [dict(entry) for entry in self.storage_policy.get("stockoutRisks", [])],
            "itemProfiles": [dict(entry) for entry in profiles[:5]],
        }

    # ── Slot / rack helpers ───────────────────────────────────────────────────

    def _find_storage_slot(self, item_type: str, pickup_cell: Optional[dict] = None) -> Optional[dict]:
        profile = self._profile_for_item(item_type)
        best: Optional[tuple[tuple[float, str, int], dict]] = None
        for rack in [*self.primary_racks, *self.buffer_racks]:
            if rack["locationClass"] in SPECIAL_STORAGE_CLASSES:
                continue
            for slot in rack["slots"]:
                if slot["packageId"] or slot["reserved"]:
                    continue
                score = self._storage_slot_score(item_type, rack, slot, profile, pickup_cell)
                ranking = (round(score, 3), rack["id"], slot["index"])
                if best is None or ranking < best[0]:
                    best = (ranking, slot)
        return best[1] if best else None

    def _find_item_slot(self, item_type: str) -> Optional[dict]:
        candidates: list[tuple[tuple[float, str, int], dict]] = []
        for rack in [*self.primary_racks, *self.buffer_racks]:
            if rack["locationClass"] in SPECIAL_STORAGE_CLASSES:
                continue
            for slot in rack["slots"]:
                if slot["packageId"] and slot["itemType"] == item_type:
                    ranking = (
                        self._retrieval_slot_score(rack),
                        rack["id"],
                        slot["index"],
                    )
                    candidates.append((ranking, slot))
        candidates.sort(key=lambda entry: entry[0])
        return candidates[0][1] if candidates else None

    def _find_buffer_item(self, item_type: str) -> Optional[dict]:
        for rack in self.buffer_racks:
            if rack["locationClass"] not in {"overflow", "reserve"}:
                continue
            for slot in rack["slots"]:
                if slot["packageId"] and slot["itemType"] == item_type:
                    return slot
        return None

    def _find_replenishment_source(self, item_type: str) -> Optional[dict]:
        candidates: list[tuple[tuple[float, str, int], dict]] = []
        for rack in [*self.primary_racks, *self.buffer_racks]:
            if rack["locationClass"] == "fast_pick" or rack["locationClass"] in SPECIAL_STORAGE_CLASSES:
                continue
            for slot in rack["slots"]:
                if slot["packageId"] and slot["itemType"] == item_type:
                    ranking = (self._rack_pick_distance(rack), rack["id"], slot["index"])
                    candidates.append((ranking, slot))
        candidates.sort(key=lambda entry: entry[0])
        return candidates[0][1] if candidates else None

    def _find_fast_pick_slot(self, item_type: str) -> Optional[dict]:
        profile = self._profile_for_item(item_type)
        best: Optional[tuple[tuple[float, str, int], dict]] = None
        for rack in self.primary_racks:
            if rack["locationClass"] != "fast_pick":
                continue
            for slot in rack["slots"]:
                if slot["packageId"] or slot["reserved"]:
                    continue
                score = self._storage_slot_score(item_type, rack, slot, profile) - 2.0
                ranking = (round(score, 3), rack["id"], slot["index"])
                if best is None or ranking < best[0]:
                    best = (ranking, slot)
        return best[1] if best else None

    def _find_empty_slot_in_rack(self, rack_id: str) -> Optional[dict]:
        rack = next((entry for entry in [*self.primary_racks, *self.buffer_racks] if entry["id"] == rack_id), None)
        if rack is None:
            return None
        for slot in rack["slots"]:
            if not slot["packageId"] and not slot["reserved"]:
                return slot
        return None

    def _storage_slot_score(
        self,
        item_type: str,
        rack: dict,
        slot: dict,
        profile: dict[str, Any],
        pickup_cell: Optional[dict] = None,
    ) -> float:
        class_penalties = {
            ("fast_pick", "fast_pick"): -6.0,
            ("fast_pick", "reserve"): -1.8,
            ("fast_pick", "overflow"): 2.2,
            ("reserve", "fast_pick"): 1.6,
            ("reserve", "reserve"): -3.6,
            ("reserve", "overflow"): 0.8,
        }
        target_class = profile["targetLocationClass"]
        location_class = rack["locationClass"]
        score = class_penalties.get((target_class, location_class), 4.0)
        if pickup_cell is None:
            score += self._rack_pick_distance(rack) * 0.24
            score += self._rack_stow_distance(rack) * 0.08
        else:
            # An item is carried twice: from its bin to the slot, then on to the outbound band.
            score += self._slot_carry_steps(slot, pickup_cell) * SLOT_CARRY_STEP_WEIGHT
        score += self._rack_congestion_penalty(rack) * 0.9
        score -= min(3.0, profile["replenishmentPressure"] * (1.2 if location_class == "fast_pick" else 0.2))
        score -= 0.9 if rack.get("homeItemType") == item_type else 0.0
        score -= self._rack_affinity_bonus(item_type, rack, profile) * 0.35
        score += rack["stockLevel"] * (0.12 if location_class == "fast_pick" else 0.05)
        return score

    def _slot_carry_steps(self, slot: dict, pickup_cell: dict) -> int:
        """Shortest drive, along the one-way lanes, from the bin to the slot and on to the outbound band."""
        start = cell_key(pickup_cell)
        return min(
            (
                self._route_steps_to(access).get(start, UNREACHABLE_STEPS) + self._route_steps_to_outbound(access)
                for access in slot["accessCells"]
            ),
            default=UNREACHABLE_STEPS,
        )

    def _route_steps_to(self, goal: dict) -> dict[tuple[int, int], int]:
        key = cell_key(goal)
        if key not in self._route_steps_cache:
            self._route_steps_cache[key] = _steps_to_goal(goal, self._support_safe_navigability(), self._one_way_aisles_cache)
        return self._route_steps_cache[key]

    def _route_steps_to_outbound(self, cell: dict) -> int:
        return min(
            (self._route_steps_to(placement).get(cell_key(cell), UNREACHABLE_STEPS) for placement in self.outbound_placement_cells),
            default=UNREACHABLE_STEPS,
        )

    def _retrieval_slot_score(self, rack: dict) -> float:
        class_bias = {"fast_pick": -2.0, "reserve": 0.0, "overflow": 1.5}.get(rack["locationClass"], 3.0)
        return self._rack_pick_distance(rack) + self._rack_congestion_penalty(rack) * 0.7 + class_bias

    def _rack_pick_distance(self, rack: dict) -> int:
        return self._distance_to_options(rack["slots"][0]["accessCells"][0], self.outbound_placement_cells)

    def _rack_stow_distance(self, rack: dict) -> int:
        stow_cells = self._station("stow").service_cells
        return self._distance_to_options(rack["slots"][0]["accessCells"][0], stow_cells)

    def _rack_congestion_penalty(self, rack: dict) -> float:
        accesses = rack["slots"][0]["accessCells"]
        penalty = 0.0
        zone_load = self._active_zone_load()
        for access in accesses:
            penalty += self._cell_congestion_cost(access, access, 0, zone_load=zone_load)
            penalty += self.traffic_heat.get((access["col"], access["row"]), 0.0) * 0.06
        return penalty / max(1, len(accesses))

    def _rack_affinity_bonus(self, item_type: str, rack: dict, profile: dict[str, Any]) -> float:
        anchor = profile.get("coPickAnchor") or ""
        if not anchor:
            return 0.0
        bonus = 0.0
        for other in [*self.primary_racks, *self.buffer_racks]:
            if other["id"] == rack["id"]:
                continue
            if abs(other["colStart"] - rack["colStart"]) > 8 or abs(other["rowStart"] - rack["rowStart"]) > 7:
                continue
            if other.get("itemType") == anchor or other.get("homeItemType") == anchor:
                bonus += 1.0
        return bonus

    def _reserve_slot(self, slot: dict, package_id: str) -> None:
        slot["reserved"] = True
        slot["reservedPackageId"] = package_id

    def _clear_slot(self, slot_id: str) -> None:
        slot = self._slot_by_id.get(slot_id)
        if slot:
            slot["packageId"] = None
            slot["reserved"] = False
            slot["reservedPackageId"] = ""
            rack = self._rack_by_slot_id[slot_id]
            if rack["isBuffer"]:
                slot["itemType"] = ""
            self._update_rack_stock_level(rack)

    def _fill_slot(self, slot_id: str, package: PackageRecord) -> None:
        slot = self._slot_by_id.get(slot_id)
        if slot is None:
            return
        slot["packageId"] = package.id
        slot["itemType"] = package.item_type
        slot["reserved"] = False
        slot["reservedPackageId"] = ""
        rack = self._rack_by_slot_id[slot_id]
        package.storage_class = rack["locationClass"]
        self._update_rack_stock_level(rack)

    def _update_rack_stock_level(self, rack: dict) -> None:
        rack["stockLevel"] = sum(1 for slot in rack["slots"] if slot["packageId"])
        item_counts: dict[str, int] = {}
        for slot in rack["slots"]:
            if slot["packageId"] and slot["itemType"]:
                item_counts[slot["itemType"]] = item_counts.get(slot["itemType"], 0) + 1
        if item_counts:
            rack["itemType"] = max(item_counts, key=item_counts.get)
        elif rack["locationClass"] in NORMAL_STORAGE_CLASSES:
            rack["itemType"] = rack.get("homeItemType", "")
        else:
            rack["itemType"] = ""

    # ── Metrics ──────────────────────────────────────────────────────────────

    def headline_metrics(self) -> dict[str, Any]:
        """Copy of the few metrics the console shows at the top of the page."""
        self._update_metrics()
        return {
            "inboundReceived": self.metrics["inboundReceived"],
            "outboundCompleted": self.metrics["outboundCompleted"],
            "robotsActive": self.metrics["robotsActive"],
            "onTimeCompletionRate": self.metrics["onTimeCompletionRate"],
            "ordersDue": self.metrics["ordersDue"],
            "fleetHealthSummary": dict(self.metrics["fleetHealthSummary"]),
            "queueDepth": dict(self.metrics["queueDepth"]),
        }

    def _update_metrics(self) -> None:
        # Stock levels are maintained incrementally in _clear_slot/_fill_slot;
        # no need to recompute them across all racks here.
        self.metrics["totalThroughput"] = self.metrics["outboundCompleted"] + self.metrics["replenishmentsCompleted"]
        self.metrics["totalRobotDistance"] = sum(robot.total_distance_traveled for robot in self.robots)
        self.metrics["packagesInTransit"] = sum(1 for package in self.packages.values() if package.location == "ROBOT")
        self.metrics["robotsActive"] = sum(1 for robot in self.robots if robot.task_id)
        self.metrics["queueDepth"] = {
            "inbound": len(self.inbound_queue),
            "stagedInbound": len(self.staged_inbound),
            "stowQueue": len(self.stow_queue),
            "stowReady": len(self.stow_ready_queue),
            "outbound": len(self.outbound_queue),
            "outboundPlacement": sum(1 for package_id in self.outbound_placement_slots if package_id),
            "outboundConveyor": sum(1 for package_id in self.outbound_conveyor_slots if package_id),
            "pickQueue": len(self.pick_queue),
            "packQueue": len(self.pack_queue),
            "shippingQueue": len(self.shipping_queue),
            "shippingReady": len(self.shipping_ready_queue),
            "exceptionQueue": len(self.exception_queue),
            "waitingInbound": len(self.waiting_inbound),
            "waitingOutbound": len(self.waiting_outbound),
        }
        self.metrics["stockSummary"] = {
            "primary": sum(rack["stockLevel"] for rack in self.primary_racks),
            "buffer": sum(rack["stockLevel"] for rack in self.buffer_racks),
        }
        self.metrics["racksAtThreshold"] = sum(1 for rack in self.primary_racks if rack["stockLevel"] <= REPLENISHMENT_THRESHOLD)
        horizon = max(1, self.current_tick)
        utilization = []
        worker_utilization = []
        dispatchable_count = 0
        charging_count = 0
        health_summary = {
            "ok": 0,
            "low_battery": 0,
            "charging": 0,
            "blocked": 0,
            "degraded": 0,
            "offline": 0,
            "maintenance": 0,
            "stuck": 0,
        }
        for robot in self.robots:
            value = 100.0 * robot.busy_ticks / horizon
            utilization.append({"id": robot.id, "utilization": round(value, 1)})
            if self._robot_dispatchable(robot):
                dispatchable_count += 1
            if robot.state == "CHARGING":
                charging_count += 1
            health_key = robot.health_status if robot.health_status in health_summary else "ok"
            health_summary[health_key] += 1
        for worker in self.workers:
            value = 100.0 * worker.busy_ticks / horizon
            worker_utilization.append({"id": worker.id, "utilization": round(value, 1)})
        self.metrics["robotUtilization"] = utilization
        self.metrics["workerUtilization"] = worker_utilization
        self.metrics["avgRobotUtilization"] = round(sum(entry["utilization"] for entry in utilization) / max(1, len(utilization)), 1)
        self.metrics["avgWorkerUtilization"] = round(sum(entry["utilization"] for entry in worker_utilization) / max(1, len(worker_utilization)), 1)
        self.metrics["onTimeCompletionRate"] = self._on_time_completion_rate()
        self.metrics["chargingUptime"] = round(100.0 * dispatchable_count / max(1, len(self.robots)), 1)
        self.metrics["failureRecoveryTime"] = round(
            sum(self.failure_recovery_durations) / max(1, len(self.failure_recovery_durations)) / TICK_RATE,
            1,
        ) if self.failure_recovery_durations else 0.0
        self.metrics["chargingQueueDepth"] = sum(1 for robot in self.robots if robot.state == "TO_CHARGE")
        self.metrics["fleetHealthSummary"] = health_summary
        self.metrics["manualExceptionsHandled"] = sum(worker.manual_exceptions_handled for worker in self.workers)

    def _update_history(self) -> None:
        time_seconds = round(self.current_tick / TICK_RATE, 1)
        recent = [tick for tick in self.completed_outbound_ticks if tick >= self.current_tick - THROUGHPUT_WINDOW]
        throughput = len(recent)
        self.metrics["throughputHistory"].append({"time": time_seconds, "throughput": float(throughput)})
        self.metrics["throughputHistory"] = self.metrics["throughputHistory"][-20:]
        buffer_capacity = max(1, len(self.buffer_racks) * 5)
        buffer_fill = self.metrics["stockSummary"]["buffer"] / buffer_capacity
        self.metrics["bufferUtilizationHistory"].append({"time": time_seconds, "value": round(buffer_fill * 100, 1)})
        self.metrics["bufferUtilizationHistory"] = self.metrics["bufferUtilizationHistory"][-20:]

    # ── Station processing ───────────────────────────────────────────────────

    def _enqueue_package(self, queue: list[str], package_id: str) -> None:
        package = self.packages.get(package_id)
        if package is None:
            return
        package.queue_entered_at = self.current_tick
        if package_id not in queue:
            queue.append(package_id)

    def _process_stations(self) -> None:
        self._sync_station_queues()
        for station in self.stations:
            if station.type in {"receiving", "shipping"}:
                station.active_work_id = ""
                station.remaining_service_ticks = 0
                station.shared_area_blocked = False
                continue
            worker = self._station_worker(station)
            station.shared_area_blocked = self._station_handoff_blocked(station)
            if worker is None:
                station.labor_blocked_ticks += 1
                self.metrics["workerBottleneckTicks"] += 1
                continue

            if worker.break_remaining_ticks > 0:
                worker.state = "on_break"
                station.labor_blocked_ticks += 1
                self.metrics["workerBottleneckTicks"] += 1
                continue

            if worker.current_work_id and station.active_work_id != worker.current_work_id:
                station.labor_blocked_ticks += 1
                self.metrics["workerBottleneckTicks"] += 1
                continue

            if station.shared_area_blocked:
                worker.state = "waiting_handoff"
                station.labor_blocked_ticks += 1
                self.metrics["workerBottleneckTicks"] += 1
                continue

            if not station.active_work_id and station.queue_ids:
                station.active_work_id = station.queue_ids.pop(0)
                station.remaining_service_ticks = self._service_ticks_for_station_work(station, worker, station.active_work_id)
                worker.current_work_id = station.active_work_id
                worker.state = "working"

            if station.active_work_id:
                worker.state = "working"
                worker.busy_ticks += 1
                station.remaining_service_ticks -= 1
                if station.remaining_service_ticks <= 0:
                    self._complete_station_work(station, worker)
            else:
                worker.current_work_id = ""
                worker.state = "available"
        self._sync_station_queues()

    def _sync_station_queues(self) -> None:
        queue_sources = {
            "receiving": self.staged_inbound,
            "stow": self.stow_queue,
            "pick": self.pick_queue,
            "pack": self.pack_queue,
            "shipping": self.shipping_queue,
            "exception": self.exception_queue,
        }
        for station in self.stations:
            source = queue_sources[station.type]
            station.queue_ids = [
                work_id for work_id in source
                if work_id in self.packages and work_id != station.active_work_id
            ]

    def _update_workers(self) -> None:
        for index, worker in enumerate(self.workers):
            if worker.break_remaining_ticks > 0:
                worker.break_remaining_ticks -= 1
                if worker.break_remaining_ticks <= 0:
                    worker.break_remaining_ticks = 0
                    worker.state = "available"
                continue

            if worker.current_work_id or worker.current_package_id or worker.current_action not in {"idle", "available"}:
                continue

            if (self.current_tick + index * 5) % self.worker_break_check_interval != 0:
                continue

            chance = self.worker_break_chance if worker.station_type not in {"pack", "shipping"} else self.pack_shipping_break_chance
            if self.generator.random() < chance:
                worker.state = "on_break"
                worker.break_remaining_ticks = self.worker_break_duration_ticks + (4 if worker.station_type == "pack" else 0)
                self._push_event("info", "labor", f"{worker.name} stepped away from {worker.station_type} for a short break")

    def _station_worker(self, station: StationRecord) -> Optional[WorkerRecord]:
        if station.assigned_worker_id:
            return next((worker for worker in self.workers if worker.id == station.assigned_worker_id), None)
        return next((worker for worker in self.workers if worker.station_id == station.id), None)

    def _station_handoff_blocked(self, station: StationRecord) -> bool:
        station_cells = {
            *((cell["col"], cell["row"]) for cell in station.service_cells),
            *((cell["col"], cell["row"]) for cell in station.queue_cells),
        }
        for robot in self.robots:
            pos = (robot.cell["col"], robot.cell["row"])
            if pos not in station_cells:
                continue
            # Transit robots (still moving through the cell) do not block station service.
            if robot.move_timer > 0:
                continue
            # Robots that are settled on a station cell but not performing work here
            # (e.g. IDLE, TO_PICKUP heading elsewhere) do not block the station.
            if robot.state not in {"PICKING", "DROPPING"}:
                continue
            return True
        return False

    def _service_ticks_for_station_work(self, station: StationRecord, worker: WorkerRecord, work_id: str) -> int:
        ticks = max(1, int(round(station.service_time_ticks / max(worker.efficiency, 0.65))))
        if station.type == "pack" and self.generator.random() < self.pack_delay_probability:
            ticks += self.pack_delay_ticks
            self._push_event("warning", "labor", f"Packing delay at {station.label} for {work_id}")
        return ticks

    def _maybe_raise_manual_exception(
        self,
        station: StationRecord,
        worker: WorkerRecord,
        package: Optional[PackageRecord],
        *,
        force: bool = False,
    ) -> bool:
        if package is None or station.type not in {"receiving", "pick", "pack"}:
            return False
        if not force and self.generator.random() >= self.worker_exception_probability:
            return False

        if station.type == "receiving":
            return_queue = "stow"
        elif station.type == "pick":
            return_queue = "pack"
        else:
            return_queue = "shipping"

        package.location = "EXCEPTION_QUEUE"
        package.exception_return_queue = return_queue
        self._set_package_inventory_state(package, "awaiting_inspection")
        self._enqueue_package(self.exception_queue, package.id)
        self.control_system.exception_handling_service.record_manual_exception(
            self,
            station=station,
            worker=worker,
            package=package,
            return_queue=return_queue,
            reason="manual_inspection",
        )
        self.metrics["manualExceptionsHandled"] += 1
        self.metrics["workflowCounts"]["exception"] += 1
        worker.manual_exceptions_handled += 1
        if package.order_id:
            self._mark_order_status(package.order_id, "exception")
        self._push_event("warning", "exception", f"{worker.name} flagged {package.id} for manual inspection at {station.label}")
        return True

    def _resolve_exception_package(self, package: PackageRecord) -> None:
        if package.id in self.exception_queue:
            self.exception_queue.remove(package.id)

        return_queue = package.exception_return_queue or "stow"
        resolved_by = self._station_worker(self._station("exception"))
        self.control_system.exception_handling_service.resolve_exception(
            self,
            package=package,
            resolved_by=resolved_by,
        )
        package.exception_return_queue = ""
        if return_queue == "stow":
            package.location = "STOW_QUEUE"
            self._set_package_inventory_state(package, "staged")
            self._enqueue_package(self.stow_queue, package.id)
        elif return_queue == "pack":
            package.location = "PACK_QUEUE"
            self._set_package_inventory_state(package, "picked")
            self._enqueue_package(self.pack_queue, package.id)
            if package.order_id:
                self._mark_order_status(package.order_id, "packing")
        else:
            package.location = "SHIPPING_QUEUE"
            self._set_package_inventory_state(package, "packed")
            self._enqueue_package(self.shipping_queue, package.id)
            if package.order_id:
                self._mark_order_status(package.order_id, "ready_to_ship")

    def _complete_station_work(self, station: StationRecord, worker: Optional[WorkerRecord] = None) -> None:
        worker = worker or self._station_worker(station)
        if worker is None:
            return
        work_id = station.active_work_id
        station.active_work_id = ""
        station.remaining_service_ticks = 0
        station.processed_count += 1
        worker.current_work_id = ""
        worker.state = "available"

        if station.type == "receiving":
            package = self.packages.get(work_id)
            if package is None:
                return
            if package.id in self.staged_inbound:
                self.staged_inbound.remove(package.id)
            if self._maybe_raise_manual_exception(station, worker, package):
                return
            package.location = "STOW_QUEUE"
            self._enqueue_package(self.stow_queue, package.id)
            self._push_event("info", "receiving", f"Item {package.item_type} ({package.id}) cleared receiving and entered stow queue")
            return

        if station.type == "stow":
            package = self.packages.get(work_id)
            if package is None:
                return
            if package.id in self.stow_queue:
                self.stow_queue.remove(package.id)
            package.location = "STOW_READY"
            self._enqueue_package(self.stow_ready_queue, package.id)
            self.metrics["workflowCounts"]["stowReady"] += 1
            self._push_event("info", "stow", f"Item {package.item_type} ({package.id}) is ready for robot stow transport")
            return

        if station.type == "pick":
            package = self.packages.get(work_id)
            if package is None:
                return
            if package.id in self.pick_queue:
                self.pick_queue.remove(package.id)
            if self._maybe_raise_manual_exception(station, worker, package):
                return
            package.location = "PACK_QUEUE"
            self._enqueue_package(self.pack_queue, package.id)
            if package.order_id:
                self._mark_order_status(package.order_id, "packing")
            self._push_event("info", "pick", f"Item {package.item_type} ({package.id}) cleared pick and entered pack queue")
            return

        if station.type == "pack":
            package = self.packages.get(work_id)
            if package is None:
                return
            if package.id in self.pack_queue:
                self.pack_queue.remove(package.id)
            if self._maybe_raise_manual_exception(station, worker, package):
                return
            package.location = "SHIPPING_QUEUE"
            self._set_package_inventory_state(package, "packed")
            self._enqueue_package(self.shipping_queue, package.id)
            self.metrics["workflowCounts"]["packed"] += 1
            if package.order_id:
                order = self.orders.get(package.order_id)
                all_lines_packed = order is not None and all(
                    pkg.inventory_state in {"packed", "shipped"}
                    for pkg in self.packages.values()
                    if pkg.order_id == package.order_id
                )
                if all_lines_packed:
                    self._mark_order_status(package.order_id, "ready_to_ship")
                else:
                    self._mark_order_status(package.order_id, "packing")
            self._push_event("info", "pack", f"Item {package.item_type} ({package.id}) packed and queued for shipping")
            return

        if station.type == "shipping":
            package = self.packages.get(work_id)
            if package is None:
                return
            if package.id in self.shipping_queue:
                self.shipping_queue.remove(package.id)
            package.location = "SHIPPING_READY"
            self._enqueue_package(self.shipping_ready_queue, package.id)
            self.metrics["workflowCounts"]["readyToShip"] += 1
            self._push_event("info", "shipping", f"Item {package.item_type} ({package.id}) is ready for truck shipment")
            return

        if station.type == "exception":
            package = self.packages.get(work_id)
            if package is None:
                return
            self._resolve_exception_package(package)
            self._push_event("success", "exception", f"{worker.name} resolved exception on {package.id}")

    # ── Utilities ────────────────────────────────────────────────────────────

    def _weighted_random_items(self, count: int) -> list[str]:
        """Distinct items drawn by popularity, so order demand matches inbound supply."""
        picked: list[str] = []
        while len(picked) < min(count, len(ITEM_TYPES)):
            item_type = self._weighted_random_item()
            if item_type not in picked:
                picked.append(item_type)
        return picked

    def _weighted_random_item(self) -> str:
        total = sum(POPULARITY.values())
        value = self.generator.randint(1, total)
        running = 0
        for item_type in ITEM_TYPES:
            running += POPULARITY[item_type]
            if value <= running:
                return item_type
        return ITEM_TYPES[-1]

    def _next_interval_ticks(self, mean_seconds: float) -> int:
        seconds = max(0.5, self.generator.expovariate(1 / mean_seconds))
        return max(4, int(round(seconds * TICK_RATE)))

    def _new_package(self, item_type: str, location: str, slot_id: str = "", inventory_state: str = "received") -> PackageRecord:
        storage_class = ""
        if slot_id:
            slot = self._slot_by_id.get(slot_id)
            storage_class = slot["locationClass"] if slot else ""
        package = PackageRecord(
            id=self._next_package_id(),
            item_type=item_type,
            location=location,
            inventory_state=inventory_state,
            slot_id=slot_id,
            created_at=self.current_tick,
            queue_entered_at=self.current_tick,
            storage_class=storage_class,
        )
        self.packages[package.id] = package
        return package

    def _new_order(self, item_type: str) -> OrderRecord:
        priority = "rush" if self.generator.random() < 0.15 else "normal"
        order = OrderRecord(
            id=self._next_order_id(),
            priority=priority,
            created_at=self.current_tick,
            status="queued",
            line_items=[OrderLineRecord(item_type=item_type, quantity=1)],
            sla_tick=self.current_tick + self._sla_window_ticks(priority),
            queue_entered_at=self.current_tick,
        )
        self.orders[order.id] = order
        return order

    def _next_package_id(self) -> str:
        self.package_counter += 1
        return f"pkg_{self.package_counter:04d}"

    def _next_order_id(self) -> str:
        self.order_counter += 1
        return f"ord_{self.order_counter:04d}"

    def _next_task_id(self) -> str:
        self.task_counter += 1
        return f"task_{self.task_counter:04d}"

    def _next_truck_id(self, prefix: str) -> str:
        self.truck_counter += 1
        return f"{prefix}-TRK-{self.truck_counter:03d}"

    def _next_wave_id(self) -> str:
        self.wave_counter += 1
        return f"WAVE-{self.wave_counter:03d}"

    def _next_manifest_package_id(self) -> str:
        return self._next_package_id()

    def _record_demand_signal(self, item_type: str) -> None:
        self.demand_history.append((self.current_tick, item_type))
        cutoff = self.current_tick - DEMAND_HISTORY_WINDOW_TICKS
        self.demand_history = [entry for entry in self.demand_history if entry[0] >= cutoff]

    def _set_package_inventory_state(self, package: PackageRecord, state: str) -> None:
        current = package.inventory_state
        if state == current:
            return
        allowed = LEGAL_INVENTORY_TRANSITIONS.get(current, frozenset())
        assert state in allowed, (
            f"Illegal inventory transition for {package.id}: {current!r} → {state!r}. "
            f"Allowed: {sorted(allowed)}"
        )
        package.inventory_state = state

    def _mark_order_allocated(self, order: OrderRecord) -> None:
        if order.status == "queued":
            order.allocated_at = self.current_tick
        self._mark_order_status(order.id, "allocated")
        for line in order.line_items:
            line.allocated_quantity = line.quantity

    def _record_shipped_line(self, order_id: str, item_type: str) -> None:
        order = self.orders.get(order_id)
        if order is None:
            return
        for line in order.line_items:
            if line.item_type != item_type or line.shipped_quantity >= line.quantity:
                continue
            line.shipped_quantity += 1
            line.request_state = "shipped"
            return

    def _order_fully_shipped(self, order_id: str) -> bool:
        order = self.orders.get(order_id)
        if order is None:
            return False
        return all(line.shipped_quantity >= line.quantity for line in order.line_items)

    def _mark_order_status(self, order_id: str, status: str) -> None:
        if status not in ORDER_STATUSES:
            return
        order = self.orders.get(order_id)
        if order is None:
            return
        order.status = status
        if status == "picking" and order.picking_at < 0:
            order.picking_at = self.current_tick
            for line in order.line_items:
                line.picked_quantity = line.quantity
        if status == "packing" and order.packing_at < 0:
            order.packing_at = self.current_tick
        if status == "ready_to_ship" and order.ready_to_ship_at < 0:
            order.ready_to_ship_at = self.current_tick
        if status == "shipped" and order.shipped_at < 0:
            order.shipped_at = self.current_tick

    def _on_time_completion_rate(self) -> float:
        """Percent of due orders that shipped in time.

        Released orders that are past due but unshipped count as misses. Otherwise a
        stalled warehouse would score 100% on the few orders it did ship.
        """
        on_time = 0
        due = 0
        for order in self.orders.values():
            if order.shipped_at >= 0:
                due += 1
                on_time += order.shipped_at <= order.sla_tick
            elif order.status not in {"backlog", "exception"} and self.current_tick > order.sla_tick:
                due += 1
        self.metrics["ordersDue"] = due
        return round(100.0 * on_time / due, 1) if due else 0.0

    def _orders_summary_snapshot(self) -> dict[str, int]:
        counts = {
            "total": len(self.orders),
            "backlog": 0,
            "queued": 0,
            "allocated": 0,
            "picking": 0,
            "packing": 0,
            "readyToShip": 0,
            "shipped": 0,
            "exception": 0,
            "overdue": 0,
        }
        for order in self.orders.values():
            if order.status == "backlog":
                counts["backlog"] += 1
                continue
            if order.status == "ready_to_ship":
                counts["readyToShip"] += 1
            elif order.status in counts:
                counts[order.status] += 1
            if order.shipped_at >= 0:
                if order.shipped_at > order.sla_tick:
                    counts["overdue"] += 1
            elif self.current_tick > order.sla_tick and order.status != "exception":
                counts["overdue"] += 1
        return counts

    def _active_inbound_truck_snapshot(self) -> list[dict[str, Any]]:
        trucks = [
            truck for truck in self.inbound_trucks
            if truck.state in {"docked", "unloading"}
        ]
        return [self._inbound_truck_snapshot(truck) for truck in trucks]

    def _waiting_inbound_truck_snapshot(self) -> list[dict[str, Any]]:
        trucks = [
            truck for truck in self.inbound_trucks
            if truck.state == "waiting_for_dock"
        ]
        return [self._inbound_truck_snapshot(truck) for truck in trucks]

    def _inbound_truck_snapshot(self, truck: InboundTruckRecord) -> dict[str, Any]:
        manifest_preview = [
            {"id": entry.package_id, "itemType": entry.item_type}
            for entry in truck.manifest[:6]
        ]
        return {
            "truckId": truck.id,
            "shiftName": truck.shift_name,
            "etaTick": truck.eta_tick,
            "arrivalTick": truck.arrival_tick,
            "assignedDockId": truck.assigned_dock_id or None,
            "state": truck.state,
            "remainingPackageCount": truck.remaining_package_count,
            "manifest": manifest_preview,
        }

    def _active_shipping_wave_snapshot(self) -> list[dict[str, Any]]:
        waves = [
            wave for wave in self.shipping_waves
            if wave.state == "active"
        ]
        return [self._shipping_wave_snapshot(wave) for wave in waves]

    def _shipping_wave_snapshot(self, wave: ShippingWaveRecord) -> dict[str, Any]:
        active_orders = [self.orders[order_id] for order_id in wave.order_ids if order_id in self.orders]
        active_order_count = sum(1 for order in active_orders if order.status != "shipped")
        return {
            "waveId": wave.id,
            "truckId": wave.truck_id,
            "shiftName": wave.shift_name,
            "releaseTick": wave.release_tick,
            "assignedDockId": wave.assigned_dock_id or None,
            "state": wave.state,
            "targetShipCount": wave.target_ship_count,
            "activeOrderCount": active_order_count,
        }

    def _outbound_backlog_summary_snapshot(self) -> dict[str, Any]:
        item_counts: dict[str, int] = {}
        for order in self.outbound_backlog:
            for line in order.line_items:
                item_counts[line.item_type] = item_counts.get(line.item_type, 0) + line.quantity
        return {
            "orderCount": len(self.outbound_backlog),
            "lineCount": sum(len(order.line_items) for order in self.outbound_backlog),
            "unitsByItemType": item_counts,
        }

    def _dock_assignment_snapshot(self) -> list[dict[str, Any]]:
        assignments: list[dict[str, Any]] = []
        for dock in self.warehouse["truckDocks"]:
            truck = next((entry for entry in self.inbound_trucks if entry.assigned_dock_id == dock["id"] and entry.state in {"docked", "unloading"}), None)
            wave = next((entry for entry in self.shipping_waves if entry.assigned_dock_id == dock["id"] and entry.state == "active"), None)
            assignment: dict[str, Any] = {
                "dockId": dock["id"],
                "mode": self.dock_modes.get(dock["id"], "idle"),
            }
            if truck is not None:
                assignment.update({
                    "entityType": "inboundTruck",
                    "entityId": truck.id,
                    "remainingCount": truck.remaining_package_count,
                })
            elif wave is not None:
                assignment.update({
                    "entityType": "shippingWave",
                    "entityId": wave.id,
                    "remainingCount": sum(
                        1
                        for order_id in wave.order_ids
                        if order_id in self.orders and self.orders[order_id].status != "shipped"
                    ),
                })
            else:
                assignment.update({"entityType": "idle", "entityId": "", "remainingCount": 0})
            assignments.append(assignment)
        return assignments

    def _scheduled_inbound_units(self, window_ticks: int) -> int:
        horizon = self.current_tick + max(0, window_ticks)
        total = 0
        for truck in self.inbound_trucks:
            if truck.state in {"departed", "complete"}:
                continue
            if truck.state in {"docked", "unloading", "waiting_for_dock"}:
                total += truck.remaining_package_count
            elif truck.state == "scheduled" and truck.eta_tick <= horizon:
                total += truck.remaining_package_count
        return total

    def _scheduled_outbound_units(self, window_ticks: int) -> int:
        horizon = self.current_tick + max(0, window_ticks)
        total = 0
        for wave in self.shipping_waves:
            if wave.state == "complete":
                continue
            if wave.state == "active":
                total += sum(
                    len(order.line_items)
                    for order in self.orders.values()
                    if order.wave_id == wave.id and order.status != "shipped"
                )
            elif wave.state == "scheduled" and wave.release_tick <= horizon:
                total += sum(
                    len(self.orders[order_id].line_items)
                    for order_id in wave.order_ids
                    if order_id in self.orders
                )
        return total

    def _inventory_state_summary_snapshot(self) -> dict[str, int]:
        counts = {state: 0 for state in INVENTORY_STATES}
        for package in self.packages.values():
            if package.inventory_state in counts:
                counts[package.inventory_state] += 1
        counts["shipped"] += self.metrics["outboundCompleted"]
        return counts

    def _station_snapshot(self, station: StationRecord) -> dict[str, Any]:
        queue_preview = [self._station_queue_item(work_id) for work_id in station.queue_ids[:4]]
        active_item_type = ""
        if station.active_work_id:
            active_item_type = self._work_item_type(station.active_work_id)
        return {
            "id": station.id,
            "label": station.label,
            "type": station.type,
            "queueCells": [dict(cell) for cell in station.queue_cells],
            "serviceCells": [dict(cell) for cell in station.service_cells],
            "queueDepth": len(station.queue_ids),
            "serviceTimeTicks": station.service_time_ticks,
            "remainingServiceTicks": station.remaining_service_ticks,
            "activeWorkId": station.active_work_id or None,
            "activeItemType": active_item_type,
            "processedCount": station.processed_count,
            "queuePreview": queue_preview,
            "assignedWorkerId": station.assigned_worker_id or None,
            "assignedWorkerName": self._worker_name(station.assigned_worker_id),
            "laborState": self._station_worker_state(station),
            "queueBlockedByWorker": station.shared_area_blocked,
        }

    def _queue_age_snapshot(self) -> dict[str, float]:
        return {
            "truckInbound": self._queue_age_seconds(self.inbound_queue),
            "receiving": self._queue_age_seconds(self.staged_inbound),
            "stow": self._queue_age_seconds(self.stow_queue),
            "stowReady": self._queue_age_seconds(self.stow_ready_queue),
            "outboundOrders": self._queue_age_seconds(self.outbound_queue),
            "pick": self._queue_age_seconds(self.pick_queue),
            "pack": self._queue_age_seconds(self.pack_queue),
            "shipping": self._queue_age_seconds(self.shipping_queue),
            "shippingReady": self._queue_age_seconds(self.shipping_ready_queue),
            "exception": self._queue_age_seconds(self.exception_queue),
        }

    def _queue_age_seconds(self, queue: list[Any]) -> float:
        if not queue:
            return 0.0
        ages: list[float] = []
        for entry in queue:
            if isinstance(entry, OrderRecord):
                entered = entry.queue_entered_at or entry.created_at
            elif isinstance(entry, str):
                package = self.packages.get(entry)
                entered = package.queue_entered_at if package else self.current_tick
            else:
                continue
            ages.append((self.current_tick - entered) / TICK_RATE)
        return round(sum(ages) / len(ages), 1) if ages else 0.0

    def _station_queue_item(self, work_id: str) -> dict[str, str]:
        package = self.packages.get(work_id)
        if package is not None:
            return {"id": package.id, "itemType": package.item_type}
        order = self.orders.get(work_id)
        if order is not None:
            return {"id": order.id, "itemType": order.item_type}
        return {"id": work_id, "itemType": "?"}

    def _work_item_type(self, work_id: str) -> str:
        package = self.packages.get(work_id)
        if package is not None:
            return package.item_type
        order = self.orders.get(work_id)
        if order is not None:
            return order.item_type
        return ""

    def _worker_name(self, worker_id: str) -> str:
        worker = next((entry for entry in self.workers if entry.id == worker_id), None)
        return worker.name if worker else ""

    def _station_worker_state(self, station: StationRecord) -> str:
        worker = self._station_worker(station)
        if worker is None:
            return "unassigned"
        if station.shared_area_blocked:
            return "waiting_handoff"
        return worker.state

    def _push_event(self, level: str, category: str, message: str) -> None:
        self.log_sequence += 1
        event = {
            "id": f"{category}_{self.current_tick}_{self.log_sequence}",
            "tick": self.current_tick,
            "timeSeconds": round(self.current_tick / TICK_RATE, 1),
            "level": level,
            "category": category,
            "message": message,
        }
        self.event_log.insert(0, event)
        self.event_log = self.event_log[:MAX_EVENT_LOG]

    def _push_decision(self, kind: str, summary: str, **details: Any) -> None:
        """Record an explainable WCS/controller action (dashboard decisionLog)."""
        self.log_sequence += 1
        entry = {
            "id": f"dec_{self.current_tick}_{self.log_sequence}_{kind}",
            "tick": self.current_tick,
            "timeSeconds": round(self.current_tick / TICK_RATE, 1),
            "kind": kind,
            "summary": summary,
            "details": {key: value for key, value in details.items() if value is not None},
        }
        self.decision_log.insert(0, entry)
        self.decision_log = self.decision_log[:MAX_DECISION_LOG]

    def _push_repeating_decision(self, kind: str, summary: str, *, reason: str, **details: Any) -> None:
        """Log a condition that can hold for many ticks once per REPEAT_DECISION_TICKS, not on every tick."""
        for entry in self.decision_log:
            if self.current_tick - entry["tick"] >= REPEAT_DECISION_TICKS:
                break
            if entry["details"].get("reason") == reason:
                return
        self._push_decision(kind, summary, reason=reason, **details)

    def _retrieve_urgency_key(self, task: TaskRecord) -> tuple[int, int, int, int]:
        """Lower tuple sorts first: rush → near-SLA → active wave → docked target → FIFO."""
        if task.type not in {"RETRIEVE", "CROSS_DOCK"} or not task.order_id:
            return (9, 9, 9, 9)
        order = self.orders.get(task.order_id)
        if order is None:
            return (9, 9, 9, 9)
        if order.priority == "rush":
            urgency = 0
        elif order.sla_tick > 0 and (order.sla_tick - self.current_tick) <= TICK_RATE * 15:
            urgency = 1  # within ~15 simulated seconds of SLA
        else:
            urgency = 2
        active_wave = 0 if (
            order.wave_id
            and any(wave.id == order.wave_id and wave.state == "active" for wave in self.shipping_waves)
        ) else 1
        dock_rank = 0 if order.target_dock_id else 1
        sla_slack = max(0, order.sla_tick - self.current_tick) if order.sla_tick > 0 else 10_000
        return (urgency, active_wave, dock_rank, sla_slack)

    def _package_queue_item(self, package_id: str) -> dict:
        package = self.packages[package_id]
        return {"id": package.id, "itemType": package.item_type}

    def _dock_queue_item(self, package_id: str) -> dict:
        """An unloaded package with the dock cell a worker takes it from, or no cell while it is still in the truck."""
        return {**self._package_queue_item(package_id), "cell": self._truck_delivery_cell_for_package(package_id)}

    def _package_location_snapshot(self) -> dict[str, dict[str, Any]]:
        locations: dict[str, dict[str, Any]] = {}
        for package_id, package in self.packages.items():
            rack_id = ""
            if package.slot_id:
                rack = self._rack_by_slot_id.get(package.slot_id)
                rack_id = rack["id"] if rack is not None else ""
            locations[package_id] = {
                "id": package.id,
                "itemType": package.item_type,
                "inventoryState": package.inventory_state,
                "location": package.location,
                "rackId": rack_id,
                "slotId": package.slot_id,
                "binId": package.bin_id,
                "robotId": None if package.robot_id < 0 else package.robot_id,
                "storageClass": package.storage_class,
                "labeled": package.labeled,
                "inboundScanned": package.scanned,
                "pickupConfirmed": package.pickup_confirmed,
                "checkoutScanned": package.checkout_scanned,
                "requestState": package.request_state,
                "targetDockId": package.target_dock_id,
                "targetWorkerId": package.target_worker_id,
                "sourceTruckId": package.source_truck_id,
                "waveId": package.wave_id,
            }
        return locations

    def _conveyor_occupancy_snapshot(self, cells: list[dict], slots: list[str]) -> list[dict[str, Any]]:
        occupancy: list[dict[str, Any]] = []
        for index, package_id in enumerate(slots):
            if not package_id or package_id not in self.packages:
                continue
            package = self.packages[package_id]
            occupancy.append(
                {
                    "id": package.id,
                    "itemType": package.item_type,
                    "cell": dict(cells[index]),
                    "labeled": package.labeled,
                    "scanned": package.scanned,
                    "loopCycles": package.loop_cycles,
                }
            )
        return occupancy

    def _bin_snapshot(self) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        for bin_id, bin_def in self.bin_definitions.items():
            queue = self.bin_queues[bin_id]
            cells = bin_def.get("cells", [])
            occupied_slots = []
            for index, package_id in enumerate(queue):
                if package_id not in self.packages or index >= len(cells):
                    continue
                occupied_slots.append(
                    {
                        "id": package_id,
                        "itemType": self.packages[package_id].item_type,
                        "cell": dict(cells[len(cells) - 1 - index]),
                    }
                )
            snapshots.append(
                {
                    "id": bin_id,
                    "label": bin_def["label"],
                    "cell": dict(bin_def["cell"]),
                    "capacity": bin_def["capacity"],
                    "load": len(queue),
                    "queuePreview": [self._package_queue_item(package_id) for package_id in queue if package_id in self.packages],
                    "occupiedSlots": occupied_slots,
                }
            )
        return snapshots

    def _inbound_flow_snapshot(self) -> dict[str, Any]:
        return {
            "dockHold": [self._package_queue_item(package_id) for package_id in self.inbound_queue if package_id in self.packages],
            "straightConveyor": self._conveyor_occupancy_snapshot(self.straight_conveyor_cells, self.straight_conveyor_slots),
            "loopConveyor": self._conveyor_occupancy_snapshot(self.loop_conveyor_cells, self.loop_conveyor_slots),
            "bins": self._bin_snapshot(),
            "persistentHoldActive": self.persistent_inbound_hold,
            "saturationTicks": self.inbound_saturation_ticks,
        }

    def _outbound_flow_conveyor_snapshot(self, cells: list[dict], slots: list[str]) -> list[dict[str, Any]]:
        occupancy: list[dict[str, Any]] = []
        for index, package_id in enumerate(slots):
            if not package_id or package_id not in self.packages:
                continue
            package = self.packages[package_id]
            occupancy.append(
                {
                    "id": package.id,
                    "itemType": package.item_type,
                    "cell": dict(cells[index]),
                    "checkoutScanned": package.checkout_scanned,
                    "requestState": package.request_state,
                    "targetWorkerId": package.target_worker_id or None,
                    "targetDockId": package.target_dock_id or None,
                }
            )
        return occupancy

    def _outbound_flow_snapshot(self) -> dict[str, Any]:
        return {
            "placementBand": self._outbound_flow_conveyor_snapshot(self.outbound_placement_cells, self.outbound_placement_slots),
            "conveyor": self._outbound_flow_conveyor_snapshot(self.outbound_conveyor_cells, self.outbound_conveyor_slots),
            "handoffBlocked": bool(self.outbound_conveyor_slots[self.outbound_handoff_index]) and self.outbound_unload_cooldown > 0,
            "unloadCooldownTicks": self.outbound_unload_cooldown,
        }

    def _order_queue_item(self, order: OrderRecord) -> dict:
        return {
            "id": order.id,
            "itemType": order.item_type,
            "status": order.status,
            "priority": order.priority,
            "waveId": order.wave_id or None,
            "targetDockId": order.target_dock_id or None,
        }

    def _outbound_sequencing_summary_snapshot(self) -> dict[str, Any]:
        lines: list[dict[str, Any]] = []
        dock_states: list[dict[str, Any]] = []

        for order in self.outbound_queue:
            for line in order.line_items:
                lines.append(
                    {
                        "orderId": order.id,
                        "itemType": line.item_type,
                        "dockId": line.target_dock_id or order.target_dock_id or "",
                        "targetWorkerId": line.target_worker_id or "",
                        "requestState": line.request_state,
                        "requested": line.request_state in {
                            "requested",
                            "retrieving",
                            "staged_for_release",
                            "released_to_conveyor",
                            "claimed_by_worker",
                        },
                        "released": line.request_state in {"released_to_conveyor", "claimed_by_worker", "shipped"},
                        "claimed": line.request_state in {"claimed_by_worker", "shipped"},
                    }
                )

        releasable_ids = {package_id for _, _, _, _, package_id in self._releasable_outbound_placement_candidates()}
        active_docks = {
            order.target_dock_id
            for order in self.outbound_queue
            if order.target_dock_id
        } | {
            dock["id"]
            for dock in self._docks_for_role("shipping")
            if self.dock_modes.get(dock["id"]) == "pickup"
        }
        for dock_id in sorted(active_docks):
            dock_lines = [line for line in lines if line["dockId"] == dock_id]
            staged_packages = [
                package for package in self.packages.values()
                if package.location == "OUTBOUND_PLACEMENT" and package.target_dock_id == dock_id
            ]
            dock_states.append(
                {
                    "dockId": dock_id,
                    "activeRequestSlots": sum(1 for line in dock_lines if line["requestState"] in {
                        "requested",
                        "retrieving",
                        "staged_for_release",
                        "released_to_conveyor",
                    }),
                    "stagedPackageCount": len(staged_packages),
                    "releasablePackageCount": sum(1 for package in staged_packages if package.id in releasable_ids),
                    "blockedBySequence": any(package.id not in releasable_ids for package in staged_packages),
                }
            )

        return {
            "policy": "strict_jit_v1",
            "lines": lines,
            "dockStates": dock_states,
        }

    def _rack_snapshot(self, rack: dict) -> dict:
        return {
            "id": rack["id"],
            "label": rack["label"],
            "itemType": rack["itemType"],
            "homeItemType": rack.get("homeItemType", ""),
            "locationClass": rack.get("locationClass", ""),
            "colStart": rack["colStart"],
            "rowStart": rack["rowStart"],
            "colEnd": rack["colEnd"],
            "rowEnd": rack["rowEnd"],
            "popularityRank": rack["popularityRank"],
            "stockLevel": rack["stockLevel"],
            "slots": [
                {
                    "index": slot["index"],
                    "itemType": slot["itemType"],
                    "packageId": slot["packageId"],
                    "locationClass": slot.get("locationClass", ""),
                }
                for slot in rack["slots"]
            ],
        }

    def _compact_rack_snapshot(self, rack: dict) -> dict:
        return {
            "id": rack["id"],
            "itemType": rack["itemType"],
            "homeItemType": rack.get("homeItemType", ""),
            "locationClass": rack.get("locationClass", ""),
            "stockLevel": rack["stockLevel"],
            "slots": [
                {
                    "index": slot["index"],
                    "itemType": slot["itemType"],
                    "packageId": slot["packageId"],
                    "locationClass": slot.get("locationClass", ""),
                }
                for slot in rack["slots"]
            ],
        }

    def _rack_occupancy_fingerprint(self, rack: dict) -> dict:
        occupied = "".join(
            (slot.get("itemType") or "_") if slot.get("packageId") else "_"
            for slot in rack["slots"]
        )
        return {
            "id": rack["id"],
            "itemType": rack["itemType"],
            "homeItemType": rack.get("homeItemType", ""),
            "locationClass": rack.get("locationClass", ""),
            "stockLevel": rack["stockLevel"],
            "occupancy": occupied,
        }

    def _battery_snapshot(self, robot: RobotRecord) -> dict[str, Any]:
        return {
            "levelPercent": round(robot.battery_level, 1),
            "status": robot.battery_status,
            "dispatchable": self._robot_dispatchable(robot),
            "charging": robot.state == "CHARGING",
        }

    def _health_snapshot(self, robot: RobotRecord) -> dict[str, Any]:
        return {
            "status": robot.health_status,
            "fault": robot.health_fault,
            "blockedTicks": robot.blocked_ticks,
            "maintenanceRemainingTicks": max(0, robot.recovery_tick - self.current_tick) if robot.recovery_tick >= 0 else 0,
            "degraded": robot.health_status == "degraded",
        }

    def _advance_drawn_robots(self) -> None:
        """Glide each drawn robot towards the cell it holds.

        The move timer can't be drawn directly: it is preset after a wait, and it runs while the next
        cell is still taken. Following held cells keeps robots off racks and out of each other.
        """
        for robot in self.robots:
            heading = self._drawn_heading(robot)
            pixel = self._cell_to_pixel(heading)
            if robot.drawn_at is None:
                robot.drawn_at = (pixel["x"], pixel["y"])
                continue
            last = robot.drawn_route[-1] if robot.drawn_route else None
            last_pixel = self._cell_to_pixel(last) if last else {"x": robot.drawn_at[0], "y": robot.drawn_at[1]}
            step = abs(pixel["x"] - last_pixel["x"]) + abs(pixel["y"] - last_pixel["y"])
            if step > CELL_SIZE * 1.01 and self._arcade_held(robot):
                # The operator changed direction before the robot left its cell, so it turns back first.
                robot.drawn_route = [dict(robot.cell), dict(heading)]
            elif step > CELL_SIZE * 1.01:
                # Not a drive: a recovered robot was moved to the maintenance bay.
                robot.drawn_at = (pixel["x"], pixel["y"])
                robot.drawn_route = []
                continue
            elif step > 0:
                robot.drawn_route.append(dict(heading))
            if not robot.drawn_route:
                continue

            x, y = robot.drawn_at
            points = [self._cell_to_pixel(cell) for cell in robot.drawn_route]
            remaining = 0.0
            from_x, from_y = x, y
            for point in points:
                remaining += abs(point["x"] - from_x) + abs(point["y"] - from_y)
                from_x, from_y = point["x"], point["y"]
            # A robot sent on right after a wait covers cells faster than its normal pace.
            pace = CELL_SIZE / self._ticks_per_cell_for_robot(robot)
            budget = pace * max(1.0, remaining / CELL_SIZE)
            for point in points:
                distance = abs(point["x"] - x) + abs(point["y"] - y)
                if distance > budget + 1e-6:
                    share = budget / distance
                    x += (point["x"] - x) * share
                    y += (point["y"] - y) * share
                    break
                x, y = point["x"], point["y"]
                budget -= distance
                robot.drawn_route.pop(0)
            robot.drawn_at = (x, y)

    def _drawn_heading(self, robot: RobotRecord) -> dict:
        """The held cell, or for a robot driven by hand the next cell too, so a key press shows at once."""
        if self._arcade_held(robot) and robot.arcade_command and len(robot.path) > 1:
            if not self._occupied_by_other(robot.id, robot.path[1]):
                return robot.path[1]
        return robot.cell

    def _robot_snapshot(self, robot: RobotRecord, *, path_cells: int = VISIBLE_PATH_CELLS) -> dict:
        path = robot.planned_path or [dict(robot.cell)]
        target_pixel = self._cell_to_pixel(robot.cell)
        position = target_pixel
        if robot.drawn_at is not None:
            position = {"x": round(robot.drawn_at[0], 2), "y": round(robot.drawn_at[1], 2)}
        carrying = None
        if robot.carrying_package_id:
            package = self.packages.get(robot.carrying_package_id)
            if package:
                carrying = {"id": package.id, "itemType": package.item_type}
        task = self._get_task(robot.task_id)
        goal = self._robot_goal_snapshot(robot, task)
        charging_target = robot.charging_assignment or robot.charging_queue_assignment
        return {
            "id": robot.id,
            "color": robot.color,
            "cell": dict(robot.cell),
            "state": robot.state,
            "plannedPath": self._visible_path(path, limit=path_cells),
            "pixelPos": position,
            "targetPixelPos": target_pixel,
            "assignedTaskId": robot.task_id or None,
            "task": {"type": task.type} if task else None,
            "goalCell": dict(goal) if goal else None,
            "blockageReason": robot.last_blockage_reason,
            "chargingTargetCell": dict(charging_target) if charging_target else None,
            "carryingPackage": carrying,
            "batteryState": self._battery_snapshot(robot),
            "health": self._health_snapshot(robot),
            "controlMode": robot.control_mode,
            "arcadeHeld": self._arcade_held(robot),
            "corridorId": (self._corridor_manager().corridor_at(robot.cell).id if self._corridor_manager().corridor_at(robot.cell) else None),
        }

    def _worker_action_progress(self, worker: WorkerRecord) -> float:
        if worker.action_total_ticks <= 0:
            return 0.0
        return max(0.0, min(1.0, 1.0 - (worker.action_remaining_ticks / worker.action_total_ticks)))

    def _worker_pixel_position(self, worker: WorkerRecord) -> dict[str, float]:
        if worker.current_action.startswith("move_to_") and worker.action_from_cell and worker.target_cell:
            alpha = self._worker_action_progress(worker)
            start = self._cell_to_pixel(worker.action_from_cell)
            end = self._cell_to_pixel(worker.target_cell)
            return {
                "x": round(start["x"] + (end["x"] - start["x"]) * alpha, 2),
                "y": round(start["y"] + (end["y"] - start["y"]) * alpha, 2),
            }
        return self._cell_to_pixel(worker.cell)

    def _worker_package_snapshot(self, worker: WorkerRecord) -> Optional[dict[str, Any]]:
        if not worker.current_package_id:
            return None
        package = self.packages.get(worker.current_package_id)
        if package is None:
            return None
        return {"id": package.id, "itemType": package.item_type}

    def _worker_snapshot(self, worker: WorkerRecord) -> dict[str, Any]:
        utilization = round(100.0 * worker.busy_ticks / max(1, self.current_tick), 1)
        return {
            "id": worker.id,
            "name": worker.name,
            "role": worker.role,
            "stationId": worker.station_id or None,
            "stationType": worker.station_type,
            "dockId": worker.dock_id,
            "cell": dict(worker.cell),
            "handledDockCells": [dict(cell) for cell in worker.handled_dock_cells],
            "handledConveyorCells": [dict(cell) for cell in worker.handled_conveyor_cells],
            "walkCells": [dict(cell) for cell in worker.walk_cells],
            "pickupCells": [dict(cell) for cell in worker.pickup_cells],
            "dropoffCells": [dict(cell) for cell in worker.dropoff_cells],
            "pixelPos": self._worker_pixel_position(worker),
            "facing": worker.facing,
            "currentPackage": self._worker_package_snapshot(worker),
            "currentAction": worker.current_action,
            "targetCell": dict(worker.target_cell) if worker.target_cell else None,
            "actionProgress": round(self._worker_action_progress(worker), 3),
            "state": worker.state,
            "currentWorkId": worker.current_work_id or None,
            "efficiency": round(worker.efficiency, 2),
            "utilization": utilization,
            "breakRemainingTicks": worker.break_remaining_ticks,
            "manualExceptionsHandled": worker.manual_exceptions_handled,
        }

    def _safety_summary_snapshot(self) -> dict[str, Any]:
        return {
            "slowZoneLoad": sum(1 for robot in self.robots if self._is_slow_zone(robot.cell)),
        }

    def _exception_summary_snapshot(self) -> dict[str, Any]:
        return {
            "activePackages": len(self.exception_queue),
            "activeOrders": sum(1 for order in self.orders.values() if order.status == "exception"),
            "manualExceptionsHandled": self.metrics["manualExceptionsHandled"],
            "queueDepth": len(self.exception_queue),
        }

    def _analytics_summary_snapshot(self) -> dict[str, Any]:
        elapsed_hours = max(self.current_tick / TICK_RATE / 3600, 1 / 3600)
        workflow_rates = {
            stage: round(count / elapsed_hours, 2)
            for stage, count in self.metrics["workflowCounts"].items()
        }
        station_performance = []
        for station in self.stations:
            queue = {
                "receiving": self.staged_inbound,
                "stow": self.stow_queue,
                "pick": self.pick_queue,
                "pack": self.pack_queue,
                "shipping": self.shipping_queue,
                "exception": self.exception_queue,
            }.get(station.type, [])
            utilization = round(
                100.0
                * (
                    station.processed_count * station.service_time_ticks
                    + station.remaining_service_ticks
                    + station.labor_blocked_ticks
                )
                / max(1, self.current_tick),
                1,
            )
            station_performance.append(
                {
                    "stationId": station.id,
                    "label": station.label,
                    "type": station.type,
                    "processedCount": station.processed_count,
                    "queueDepth": len(queue),
                    "queueAgeSeconds": self._queue_age_seconds(queue),
                    "utilizationPercent": min(100.0, utilization),
                    "laborState": self._station_worker_state(station),
                }
            )

        dock_utilization = {
            dock["id"]: round(100.0 * self.dock_busy_ticks.get(dock["id"], 0) / max(1, self.current_tick), 1)
            for dock in self.warehouse["truckDocks"]
        }
        return {
            "dockUtilization": dock_utilization,
            "workflowThroughputPerHour": workflow_rates,
            "stationPerformance": station_performance,
            "activeExceptionEvents": sum(1 for event in self.exception_events if event.status == "open"),
            "resolvedExceptionEvents": sum(1 for event in self.exception_events if event.status == "resolved"),
        }

    def _cell_to_pixel(self, cell: dict) -> dict:
        return {"x": cell["col"] * CELL_SIZE + CELL_SIZE / 2, "y": cell["row"] * CELL_SIZE + CELL_SIZE / 2}

    def _nearest_option(self, origin: dict, options: list[dict]) -> dict:
        return min(options, key=lambda option: self._travel_cost(origin, option))

    def _distance_to_options(self, origin: dict, options: list[dict]) -> float:
        return min(self._travel_cost(origin, option) for option in options)

    def _travel_cost(self, start: dict, goal: dict) -> int:
        key = (start["col"], start["row"], goal["col"], goal["row"])
        cached = self._travel_cost_cache.get(key)
        if cached is not None:
            return cached

        cost = self.planner.estimate_path_cost(
            start,
            goal,
            self._planner_environment(),
            max_horizon=GRID_WIDTH * GRID_HEIGHT,
        )
        reverse_key = (goal["col"], goal["row"], start["col"], start["row"])
        self._travel_cost_cache[key] = cost
        self._travel_cost_cache[reverse_key] = cost
        return cost

    def _step_travel_cost(self, start: dict, goal: dict) -> int:
        return abs(start["col"] - goal["col"]) + abs(start["row"] - goal["row"])

    def _visible_path(self, path: list[dict], limit: int = VISIBLE_PATH_CELLS) -> list[dict]:
        cap = max(1, int(limit))
        return [dict(cell) for cell in path[:cap]]

    def _distance(self, a: dict, b: dict) -> float:
        return abs(a["col"] - b["col"]) + abs(a["row"] - b["row"])

    def _ticks_per_cell_for_robot(self, robot: RobotRecord) -> int:
        if len(robot.path) <= 1:
            return TICKS_PER_CELL
        ticks = TICKS_PER_CELL
        next_cell = robot.path[1]
        if robot.carrying_package_id:
            ticks += CARRYING_MOVE_TICKS
        if robot.health_status == "degraded":
            ticks += DEGRADED_MOVE_TICKS
        if self._is_slow_zone(next_cell):
            ticks += SLOW_ZONE_MOVE_TICKS
        if len(robot.path) > 2:
            first = robot.path[0]
            second = robot.path[1]
            third = robot.path[2]
            first_vector = (second["col"] - first["col"], second["row"] - first["row"])
            second_vector = (third["col"] - second["col"], third["row"] - second["row"])
            if first_vector != second_vector:
                ticks += TURN_PENALTY_TICKS
        return ticks

    def _is_slow_zone(self, cell: dict) -> bool:
        charging = {(entry["col"], entry["row"]) for entry in self._charging_area()["cells"]}
        maintenance = {(entry["col"], entry["row"]) for entry in self._maintenance_area()["cells"]}
        dock_service = {
            (entry["col"], entry["row"])
            for dock in self.warehouse["truckDocks"]
            for entry in [*dock["serviceCells"], *dock["handoffCells"]]
        }
        receiving_service = {(entry["col"], entry["row"]) for entry in self.warehouse["receivingStaging"]["serviceCells"]}
        configured = {
            (entry["col"], entry["row"])
            for zone in self.warehouse.get("slowZones", [])
            for entry in zone.get("cells", [])
        }
        return (cell["col"], cell["row"]) in charging | maintenance | dock_service | receiving_service | configured

    def _dynamic_safety_cost(self, cell: dict) -> float:
        key = (cell["col"], cell["row"])
        cost = 0.0
        if key in self._worker_cells():
            cost += 3.0
        return cost

    def _worker_cells(self) -> set[tuple[int, int]]:
        return {(worker.cell["col"], worker.cell["row"]) for worker in self.workers if worker.state != "off_shift"}

    def _is_worker_priority_stop(self, robot: RobotRecord, next_cell: dict) -> bool:
        key = (next_cell["col"], next_cell["row"])
        goal = self._goal_for_robot(robot)
        goal_key = (goal["col"], goal["row"]) if goal else None
        has_job = bool(robot.task_id) or robot.state != "IDLE"
        if goal_key == key and has_job:
            return False
        return key in self._worker_cells()

    def _dock_mode_snapshot(self) -> dict[str, str]:
        return {dock["id"]: self.dock_modes.get(dock["id"], "idle") for dock in self.warehouse["truckDocks"]}

    def _docks_for_role(self, role: str) -> list[dict]:
        return [d for d in self.warehouse["truckDocks"] if d.get("dockType", role) == role]

    def _refresh_dock_modes(self) -> None:
        docks = self.warehouse["truckDocks"]
        if not docks:
            return
        for dock in docks:
            self.dock_modes[dock["id"]] = "idle"
        for truck in self.inbound_trucks:
            if truck.state in {"docked", "unloading"} and truck.assigned_dock_id:
                self.dock_modes[truck.assigned_dock_id] = "delivery"
        for wave in self.shipping_waves:
            if wave.state == "active" and wave.assigned_dock_id:
                self.dock_modes[wave.assigned_dock_id] = "pickup"

    def _trim_dock_modes(self, mode: str, needed: int, pool: list[dict] | None = None) -> None:
        candidates = pool if pool is not None else self.warehouse["truckDocks"]
        assigned = [dock for dock in candidates if self.dock_modes.get(dock["id"]) == mode]
        while len(assigned) > needed:
            released = assigned.pop()
            self.dock_modes[released["id"]] = "idle"

    def _assign_idle_docks(self, mode: str, needed: int, pool: list[dict] | None = None) -> None:
        candidates = pool if pool is not None else self.warehouse["truckDocks"]
        assigned = [dock for dock in candidates if self.dock_modes.get(dock["id"]) == mode]
        idle = [dock for dock in candidates if self.dock_modes.get(dock["id"], "idle") == "idle"]
        while len(assigned) < needed and idle:
            dock = idle.pop(0)
            self.dock_modes[dock["id"]] = mode
            assigned.append(dock)

    def _dock_cells_for_mode(self, mode: str, key: str) -> list[dict]:
        self._refresh_dock_modes()
        cells: list[dict] = []
        for dock in self.warehouse["truckDocks"]:
            if self.dock_modes.get(dock["id"]) != mode:
                continue
            cells.extend(dict(cell) for cell in dock[key])
        return cells

    def _receiving_workers(self) -> list[WorkerRecord]:
        return [worker for worker in self.workers if worker.station_type == "receiving"]

    def _shipping_workers(self) -> list[WorkerRecord]:
        return [worker for worker in self.workers if worker.station_type == "shipping"]

    def _worker_by_package_assignment(self, package_id: str, workers: list[WorkerRecord], pickup_cell: dict) -> Optional[WorkerRecord]:
        for worker in workers:
            if any(cell == pickup_cell for cell in worker.pickup_cells):
                return worker
        return None

    def _truck_delivery_cell_for_package(self, package_id: str) -> Optional[dict]:
        package = self.packages.get(package_id)
        if package is None or package_id not in self.inbound_queue or not package.target_dock_id:
            return None
        dock = next((entry for entry in self._docks_for_role("receiving") if entry["id"] == package.target_dock_id), None)
        if dock is None:
            return None
        dock_queue = [
            queued_id
            for queued_id in self.inbound_queue
            if self.packages.get(queued_id) and self.packages[queued_id].target_dock_id == package.target_dock_id
        ]
        if package_id not in dock_queue:
            return None
        index = dock_queue.index(package_id)
        if index >= len(dock["handoffCells"]):
            return None
        return dict(dock["handoffCells"][index])

    def _inbound_conveyor_entry_index_for_package(self, package_id: str) -> Optional[int]:
        worker = self._receiving_worker_for_package(package_id)
        if worker is None:
            return None
        pickup_cell = self._truck_delivery_cell_for_package(package_id)
        preferred_dropoff = self._preferred_dropoff_cell(worker, pickup_cell)
        if preferred_dropoff is None:
            return None

        preferred_cell = dict(preferred_dropoff)
        for index, cell in enumerate(self.straight_conveyor_cells):
            if cell == preferred_cell:
                return index
        return None

    def _worker_for_dropoff_cell(self, dropoff_cell: Optional[dict]) -> Optional[WorkerRecord]:
        if dropoff_cell is None:
            return None
        for worker in self._shipping_workers():
            if any(cell == dropoff_cell for cell in worker.dropoff_cells):
                return worker
        return None

    def _package_claimed_by_shipping_worker(self, package_id: str) -> bool:
        if not package_id:
            return False
        return any(
            worker.station_type == "shipping"
            and worker.current_work_id == package_id
            and worker.current_action in {"move_to_pickup_cell", "pick_package"}
            for worker in self.workers
        )

    def _package_held_or_claimed_by_shipping_worker(self, package_id: str) -> bool:
        if not package_id:
            return False
        return any(
            worker.station_type == "shipping"
            and (worker.current_work_id == package_id or worker.current_package_id == package_id)
            for worker in self.workers
        )

    def _shipping_workers_for_dock(self, dock_id: str) -> list[WorkerRecord]:
        workers = [worker for worker in self._shipping_workers() if worker.dock_id == dock_id]
        workers.sort(key=lambda worker: min((cell["col"] for cell in worker.dropoff_cells), default=9999))
        return workers

    def _preferred_request_dropoff_cell(self, worker: WorkerRecord, current_cell: Optional[dict]) -> dict:
        if current_cell is not None and any(cell == current_cell for cell in worker.dropoff_cells):
            return dict(current_cell)
        return dict(worker.dropoff_cells[0])

    def _package_for_order_line(self, order_id: str, line: OrderLineRecord) -> Optional[PackageRecord]:
        for package in self.packages.values():
            if package.order_id == order_id and package.item_type == line.item_type and package.inventory_state != "shipped":
                return package
        return None

    def _line_request_state(self, order: OrderRecord, line: OrderLineRecord) -> str:
        if line.shipped_quantity >= line.quantity:
            return "shipped"

        package = self._package_for_order_line(order.id, line)
        if package is not None:
            if self._package_held_or_claimed_by_shipping_worker(package.id):
                return "claimed_by_worker"
            if package.location == "OUTBOUND_CONVEYOR":
                return "released_to_conveyor"
            if package.location == "OUTBOUND_PLACEMENT":
                return "staged_for_release"
            if package.location == "ROBOT" or self._task_exists_for_package(package.id):
                return "retrieving"

        if line.target_worker_id and line.target_dock_cell is not None:
            return "requested"
        return "queued"

    def _set_line_request_state(self, order: OrderRecord, line: OrderLineRecord, state: str) -> None:
        line.request_state = state
        package = self._package_for_order_line(order.id, line)
        if package is not None:
            package.request_state = state

    def _line_holds_active_request_slot(self, state: str) -> bool:
        return state in {"requested", "retrieving", "staged_for_release", "released_to_conveyor"}

    def _worker_release_limit_reached(self, worker_id: str) -> bool:
        if not worker_id:
            return False
        outstanding = {
            package.id
            for package in self.packages.values()
            if package.target_worker_id == worker_id and package.location == "OUTBOUND_CONVEYOR"
        }
        worker = next((entry for entry in self._shipping_workers() if entry.id == worker_id), None)
        if worker is not None:
            outstanding.update(package_id for package_id in (worker.current_work_id, worker.current_package_id) if package_id)
        return len(outstanding) >= self.outbound_requests_per_worker

    def _ordered_outbound_dropoff_cells(self) -> list[dict]:
        self._refresh_dock_modes()
        pickup_docks = [dock for dock in self._docks_for_role("shipping") if self.dock_modes.get(dock["id"]) == "pickup"]
        if not pickup_docks:
            pickup_docks = self._docks_for_role("shipping")
        cells: list[dict] = []
        for dock in pickup_docks:
            cells.extend(dict(cell) for cell in dock["handoffCells"])
        return cells

    def _clear_outbound_line_target(self, line: OrderLineRecord) -> None:
        line.target_dock_cell = None
        line.target_dock_id = ""
        line.target_worker_id = ""

    def _refresh_outbound_line_targets(self) -> None:
        orders_by_dock: dict[str, list[OrderRecord]] = {}
        for order in self.outbound_queue:
            dock_id = order.target_dock_id or self._assigned_dock_for_wave(order.wave_id) or self._least_loaded_shipping_dock_id()
            if not dock_id:
                for line in order.line_items:
                    self._clear_outbound_line_target(line)
                    self._set_line_request_state(order, line, "queued")
                continue
            order.target_dock_id = dock_id
            orders_by_dock.setdefault(dock_id, []).append(order)

        for dock_id, orders in orders_by_dock.items():
            workers = self._shipping_workers_for_dock(dock_id)
            if not workers:
                for order in orders:
                    for line in order.line_items:
                        self._clear_outbound_line_target(line)
                        self._set_line_request_state(order, line, "queued")
                continue

            active_requests = {worker.id: 0 for worker in workers}
            queued_lines: list[tuple[OrderRecord, OrderLineRecord]] = []

            for order in orders:
                for line in order.line_items:
                    state = self._line_request_state(order, line)
                    worker = next((entry for entry in workers if entry.id == line.target_worker_id), None)

                    if state == "shipped":
                        self._clear_outbound_line_target(line)
                        self._set_line_request_state(order, line, "shipped")
                        continue

                    if state == "claimed_by_worker":
                        if worker is not None:
                            line.target_dock_id = dock_id
                            line.target_dock_cell = self._preferred_request_dropoff_cell(worker, line.target_dock_cell)
                            line.target_worker_id = worker.id
                        self._set_line_request_state(order, line, "claimed_by_worker")
                        self._sync_outbound_package_targets(order.id, line)
                        continue

                    if state == "staged_for_release" and worker is not None:
                        # The robot has already delivered this item to the placement band.
                        # Preserve ALL existing targets unchanged (especially target_dock_cell —
                        # the package is physically at that cell already) and do NOT add the
                        # line to active_requests.  That frees the slot immediately so
                        # the next queued line can start its own robot-fetch pipeline — items
                        # will build up at the placement band and enter the conveyor as soon as
                        # the worker is below its release limit.
                        line.target_dock_id = dock_id
                        line.target_worker_id = worker.id
                        # target_dock_cell intentionally preserved — package is already there
                        self._set_line_request_state(order, line, "staged_for_release")
                        self._sync_outbound_package_targets(order.id, line)
                        continue

                    if self._line_holds_active_request_slot(state) and worker is not None:
                        line.target_dock_id = dock_id
                        line.target_dock_cell = self._preferred_request_dropoff_cell(worker, line.target_dock_cell)
                        line.target_worker_id = worker.id
                        active_requests[worker.id] += 1
                        self._set_line_request_state(order, line, state)
                        self._sync_outbound_package_targets(order.id, line)
                        continue

                    self._clear_outbound_line_target(line)
                    self._set_line_request_state(order, line, "queued")
                    queued_lines.append((order, line))

            # Hand out one slot per worker per round so both dock workers stay fed.
            open_slots = [
                worker
                for depth in range(self.outbound_requests_per_worker)
                for worker in workers
                if active_requests[worker.id] <= depth
            ]
            # Prioritise lines whose item type is currently in stock so that
            # limited worker slots are not monopolised by stockout lines.
            queued_lines.sort(
                key=lambda ol: 0 if self._find_item_slot(ol[1].item_type) or self._cross_dock_package(ol[1].item_type) else 1
            )
            for (order, line), worker in zip(queued_lines, open_slots):
                line.target_dock_id = dock_id
                line.target_worker_id = worker.id
                line.target_dock_cell = self._preferred_request_dropoff_cell(worker, line.target_dock_cell)
                self._set_line_request_state(order, line, "requested")
                self._sync_outbound_package_targets(order.id, line)

        active_order_ids = {order.id for order in self.outbound_queue}
        for package in self.packages.values():
            if package.order_id and package.order_id not in active_order_ids and package.inventory_state != "shipped":
                package.request_state = "queued"

    def _requested_line_rank(self, order_id: str, item_type: str, worker_id: str) -> int:
        rank = 0
        for order in self.outbound_queue:
            for line in order.line_items:
                if line.target_worker_id != worker_id or line.request_state not in {
                    "requested",
                    "retrieving",
                    "staged_for_release",
                    "released_to_conveyor",
                    "claimed_by_worker",
                }:
                    continue
                if order.id == order_id and line.item_type == item_type:
                    return rank
                rank += 1
        return 10_000

    def _releasable_outbound_placement_candidates(self) -> list[tuple[int, int, int, int, str]]:
        from backend.simulation.outbound_flow import releasable_outbound_placement_candidates

        return releasable_outbound_placement_candidates(self)

    def _assigned_dock_for_wave(self, wave_id: str) -> str:
        if not wave_id:
            return ""
        wave = next((entry for entry in self.shipping_waves if entry.id == wave_id), None)
        return wave.assigned_dock_id if wave is not None else ""

    def _default_shipping_dock_id(self) -> str:
        self._refresh_dock_modes()
        active = [dock["id"] for dock in self._docks_for_role("shipping") if self.dock_modes.get(dock["id"]) == "pickup"]
        if active:
            return active[0]
        docks = self._docks_for_role("shipping")
        return docks[0]["id"] if docks else ""

    def _least_loaded_shipping_dock_id(self) -> str:
        """Dock for orders whose wave has no dock yet, so they do not all wait for the first one."""
        open_lines: dict[str, int] = {}
        for order in self.outbound_queue:
            if order.target_dock_id:
                remaining = sum(1 for line in order.line_items if line.shipped_quantity < line.quantity)
                open_lines[order.target_dock_id] = open_lines.get(order.target_dock_id, 0) + remaining
        default_dock = self._default_shipping_dock_id()
        docks = [dock["id"] for dock in self._docks_for_role("shipping") if self._shipping_workers_for_dock(dock["id"])]
        return min(docks, key=lambda dock_id: (open_lines.get(dock_id, 0), dock_id != default_dock), default=default_dock)

    def _sync_outbound_package_targets(self, order_id: str, line: OrderLineRecord) -> None:
        if not line.target_worker_id or line.target_dock_cell is None:
            return
        candidate_states = {
            "reserved",
            "picked",
            "packed",
        }
        for package in self.packages.values():
            if package.order_id != order_id or package.item_type != line.item_type:
                continue
            if package.inventory_state not in candidate_states and package.location not in {
                "OUTBOUND_PLACEMENT",
                "OUTBOUND_CONVEYOR",
                "SHIPPING_WORKER",
            }:
                continue
            package.target_dock_id = line.target_dock_id
            package.target_dock_cell = dict(line.target_dock_cell)
            package.target_worker_id = line.target_worker_id

    def _outbound_active_packages(self) -> list[str]:
        package_indices: list[tuple[int, str]] = []
        for index, package_id in enumerate(self.outbound_conveyor_slots):
            if package_id:
                package_indices.append((self.outbound_handoff_index - index, package_id))
        for index, package_id in enumerate(self.outbound_placement_slots):
            if package_id:
                package_indices.append((len(self.outbound_conveyor_slots) + index, package_id))
        package_indices.sort(key=lambda entry: entry[0])
        return [package_id for _, package_id in package_indices]

    def _truck_pickup_cell_for_package(self, package_id: str) -> Optional[dict]:
        for index, queued_package_id in enumerate(self.outbound_conveyor_slots):
            if queued_package_id == package_id:
                return dict(self.outbound_conveyor_cells[index])
        return None

    def _receiving_worker_for_package(self, package_id: str) -> Optional[WorkerRecord]:
        pickup_cell = self._truck_delivery_cell_for_package(package_id)
        if pickup_cell is None:
            return None
        return self._worker_by_package_assignment(package_id, self._receiving_workers(), pickup_cell)

    def _worker_walk_cell_for_pickup(self, worker: WorkerRecord, pickup_cell: dict) -> Optional[dict]:
        for walk_cell, worker_pickup_cell in zip(worker.walk_cells, worker.pickup_cells):
            if worker_pickup_cell == pickup_cell:
                return dict(walk_cell)
        return None

    def _worker_walk_cell_for_dropoff(self, worker: WorkerRecord, dropoff_cell: dict) -> Optional[dict]:
        for walk_cell, worker_dropoff_cell in zip(worker.walk_cells, worker.dropoff_cells):
            if worker_dropoff_cell == dropoff_cell:
                return dict(walk_cell)
        return None

    def _preferred_dropoff_cell(self, worker: WorkerRecord, pickup_cell: Optional[dict] = None) -> Optional[dict]:
        preferred: list[dict] = []
        if pickup_cell is not None:
            aligned = next((cell for cell in worker.dropoff_cells if cell["col"] == pickup_cell["col"]), None)
            if aligned is not None:
                preferred.append(dict(aligned))
        preferred.extend(dict(cell) for cell in worker.dropoff_cells if cell not in preferred)
        for cell in preferred:
            slot_index = self._straight_conveyor_index_for_cell(cell)
            if slot_index is not None and not self.straight_conveyor_slots[slot_index]:
                return dict(cell)
        return None

    def _straight_conveyor_index_for_cell(self, cell: Optional[dict]) -> Optional[int]:
        if cell is None:
            return None
        for index, conveyor_cell in enumerate(self.straight_conveyor_cells):
            if conveyor_cell == cell:
                return index
        return None

    def _outbound_conveyor_index_for_cell(self, cell: Optional[dict]) -> Optional[int]:
        if cell is None:
            return None
        for index, conveyor_cell in enumerate(self.outbound_conveyor_cells):
            if conveyor_cell == cell:
                return index
        return None

    def _receiving_stage_service_cell_for_package(self, package_id: str) -> Optional[dict]:
        service_cells = self.warehouse["receivingStaging"]["serviceCells"]
        if package_id not in self.staged_inbound:
            return None
        index = self.staged_inbound.index(package_id)
        if index >= len(service_cells):
            return None
        return dict(service_cells[index])

    def _receiving_stage_service_cell_for_task(self, task: TaskRecord) -> Optional[dict]:
        service_cells = self.warehouse["receivingStaging"]["serviceCells"]
        active_stage_tasks = [
            entry for entry in self.tasks
            if entry.type == "STAGE" and entry.status != "DONE"
        ]
        active_stage_tasks.sort(key=lambda entry: (entry.created_at, entry.id))
        offset = len(self.staged_inbound)
        for index, entry in enumerate(active_stage_tasks):
            if entry.id == task.id:
                slot_index = offset + index
                if slot_index >= len(service_cells):
                    return None
                return dict(service_cells[slot_index])
        return None

    def _claimed_task_cells(self) -> set[tuple[int, int]]:
        claimed: set[tuple[int, int]] = set()
        for task in self.tasks:
            if task.status == "DONE" or task.assigned_robot_id < 0:
                continue
            robot = self.robots[task.assigned_robot_id]
            if robot.state in {"TO_PICKUP", "PICKING"} and task.pickup_cell:
                claimed.add((task.pickup_cell["col"], task.pickup_cell["row"]))
            # A placement band cell holds one package, so it is claimed from assignment on.
            # Otherwise robots queue for one cell while the rest of the band stays empty.
            holds_dropoff = robot.state in {"TO_DROPOFF", "DROPPING"} or task.type in {"RETRIEVE", "CROSS_DOCK"}
            if holds_dropoff and task.deposit_cell:
                claimed.add((task.deposit_cell["col"], task.deposit_cell["row"]))
        return claimed

    def _occupied_by_other(self, robot_id: int, cell: dict) -> bool:
        return any(other.id != robot_id and other.cell == cell for other in self.robots)

    def _ensure_waiting_inbound(self, package_id: str) -> None:
        if package_id not in self.waiting_inbound:
            self.waiting_inbound.append(package_id)

    def _ensure_waiting_outbound(self, order: OrderRecord) -> None:
        if not any(entry.id == order.id for entry in self.waiting_outbound):
            self.waiting_outbound.append(order)

    def _remove_waiting_inbound(self, package_id: str) -> None:
        if package_id in self.waiting_inbound:
            self.waiting_inbound.remove(package_id)

    def _remove_waiting_outbound(self, order_id: str) -> None:
        self.waiting_outbound = [order for order in self.waiting_outbound if order.id != order_id]

    def _slot_index(self, slot_id: str) -> int:
        return int(slot_id.split("-")[-1])
