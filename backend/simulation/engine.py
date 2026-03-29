from __future__ import annotations

from dataclasses import dataclass, field
import random
import time
from typing import Any, Optional

from .layout import CELL_SIZE, PARKING_SPOTS, GRID_HEIGHT, GRID_WIDTH, build_buffer_racks, build_navigability_grid, build_primary_racks, build_warehouse
from .pathfinding import prioritized_plan, a_star


ITEM_TYPES = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]
ROBOT_COLORS = ["#d85a30", "#1d9e75", "#4c49c9", "#b5397b", "#0f6f8f", "#cc7a22", "#2277a3", "#7b4db3", "#2f8c4f", "#a34258"]
POPULARITY = {"A": 40, "B": 90, "C": 40, "D": 91, "E": 83, "F": 85, "G": 73, "H": 10, "I": 7, "J": 55}
TICK_RATE = 10
TICKS_PER_CELL = 5
PICKUP_DURATION = 10
DEPOSIT_DURATION = 10
INITIAL_STOCK_PER_RACK = 2
INITIAL_INBOUND_QUEUE = 5
REPLENISHMENT_THRESHOLD = 2
MAX_SIMULTANEOUS_REPLENISH = 4
MAX_TASKS_IN_FLIGHT = 18
MAX_EVENT_LOG = 50
METRICS_SNAPSHOT_INTERVAL = 50
THROUGHPUT_WINDOW = 600
VISIBLE_PATH_CELLS = 12
# Prune completed tasks from the list after this many ticks to prevent unbounded growth
TASK_PRUNE_INTERVAL = 200


@dataclass
class PackageRecord:
    id: str
    item_type: str
    location: str
    slot_id: str = ""
    robot_id: int = -1
    created_at: int = 0
    waiting_for_slot: bool = False
    waiting_logged: bool = False


@dataclass
class OrderRecord:
    id: str
    item_type: str
    created_at: int = 0
    waiting_for_stock: bool = False
    waiting_logged: bool = False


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
    total_distance_traveled: int = 0
    tasks_completed: int = 0
    busy_ticks: int = 0


class WarehouseSimulation:
    def __init__(self) -> None:
        self.reset()

    def reset(self, seed: int = 1337) -> None:
        snapshot_counter = getattr(self, "snapshot_counter", 0)
        self.seed = seed
        self.generator = random.Random(seed)
        self.warehouse = build_warehouse()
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
        self.next_inbound_tick = 16
        self.next_outbound_tick = 12
        self.packages: dict[str, PackageRecord] = {}
        self.inbound_queue: list[str] = []
        self.outbound_queue: list[OrderRecord] = []
        self.waiting_inbound: list[str] = []
        self.waiting_outbound: list[OrderRecord] = []
        self.tasks: list[TaskRecord] = []
        self.robots = [
            RobotRecord(index, ROBOT_COLORS[index], dict(PARKING_SPOTS[index]), dict(PARKING_SPOTS[index]))
            for index in range(len(PARKING_SPOTS))
        ]
        self.event_log: list[dict[str, Any]] = []
        self.metrics = {
            "inboundReceived": 0,
            "outboundCompleted": 0,
            "replenishmentsCompleted": 0,
            "totalThroughput": 0,
            "totalRobotDistance": 0,
            "packagesInTransit": 0,
            "robotsActive": 0,
            "cbsConflictsResolved": 0,
            "totalReplans": 0,
            "avgNodesExpanded": 0.0,
            "longestPath": 0,
            "queueDepth": {"inbound": 0, "outbound": 0, "waitingInbound": 0, "waitingOutbound": 0},
            "racksAtThreshold": 0,
            "throughputHistory": [{"time": 0.0, "throughput": 0.0}],
            "bufferUtilizationHistory": [{"time": 0.0, "value": 0.0}],
            "robotUtilization": [{"id": robot.id, "utilization": 0.0} for robot in self.robots],
            "stockSummary": {"primary": 0, "buffer": 0},
            "avgRobotUtilization": 0.0,
            "slotting": {
                "weightedAssignedDistance": 9347.0,
                "randomBaselineDistance": 9987.6,
                "gainPercent": 6.4,
            },
        }
        self.completed_outbound_ticks: list[int] = []
        self.needs_replan = True

        # Fast lookup structures — built once, maintained incrementally
        self._slot_by_id: dict[str, dict] = {}
        self._rack_by_slot_id: dict[str, dict] = {}
        self._travel_cost_cache: dict[tuple[int, int, int, int], int] = {}
        self.snapshot_counter = snapshot_counter
        self._build_slot_index()

        self._seed_initial_state()
        self._push_event("info", "system", "Python FastAPI simulation core initialized")
        self._update_metrics()

    def _build_slot_index(self) -> None:
        """Build O(1) slot and rack lookup dicts. Call once on reset."""
        self._slot_by_id.clear()
        self._rack_by_slot_id.clear()
        for rack in [*self.primary_racks, *self.buffer_racks]:
            for slot in rack["slots"]:
                self._slot_by_id[slot["id"]] = slot
                self._rack_by_slot_id[slot["id"]] = rack

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def set_speed(self, speed: float) -> None:
        self.speed_multiplier = max(0.5, float(speed))

    def step(self, ticks: int = 1) -> None:
        if self.paused:
            return
        effective_ticks = max(1, int(round(ticks * self.speed_multiplier)))
        for _ in range(effective_ticks):
            self._simulation_step()

    def frame_snapshot(self) -> dict[str, Any]:
        self._refresh_dock_modes()
        self.snapshot_counter += 1
        return {
            "snapshotId": self.snapshot_counter,
            "generatedAtMs": int(time.monotonic_ns() // 1_000_000),
            "currentTick": self.current_tick,
            "simulationSeconds": round(self.current_tick / TICK_RATE, 1),
            "dockModes": self._dock_mode_snapshot(),
            "robots": [self._robot_snapshot(robot) for robot in self.robots],
            "inboundQueue": [self._package_queue_item(package_id) for package_id in self.inbound_queue],
            "outboundQueue": [self._order_queue_item(order) for order in self.outbound_queue],
            "primaryRacks": [self._compact_rack_snapshot(rack) for rack in self.primary_racks],
            "bufferRacks": [self._compact_rack_snapshot(rack) for rack in self.buffer_racks],
        }

    def dashboard_snapshot(self) -> dict[str, Any]:
        # self.warehouse is static after reset — no deepcopy needed
        self._refresh_dock_modes()
        return {
            "currentTick": self.current_tick,
            "simulationSeconds": round(self.current_tick / TICK_RATE, 1),
            "dockModes": self._dock_mode_snapshot(),
            "warehouse": self.warehouse,
            "primaryRacks": [self._rack_snapshot(rack) for rack in self.primary_racks],
            "bufferRacks": [self._rack_snapshot(rack) for rack in self.buffer_racks],
            "inboundQueue": [self._package_queue_item(package_id) for package_id in self.inbound_queue if package_id in self.packages],
            "outboundQueue": [self._order_queue_item(order) for order in self.outbound_queue],
            "waitingInbound": [self._package_queue_item(package_id) for package_id in self.waiting_inbound if package_id in self.packages],
            "waitingOutbound": [self._order_queue_item(order) for order in self.waiting_outbound],
            "popularity": POPULARITY,
            "metrics": dict(self.metrics),
            "eventLog": list(self.event_log),
        }

    def health_snapshot(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "paused": self.paused,
            "speed": self.speed_multiplier,
            "currentTick": self.current_tick,
        }

    # ── Simulation loop ──────────────────────────────────────────────────────

    def _seed_initial_state(self) -> None:
        for rack in self.primary_racks:
            for slot in rack["slots"][:INITIAL_STOCK_PER_RACK]:
                package = self._new_package(rack["itemType"], "SLOT", slot["id"])
                slot["packageId"] = package.id
                slot["itemType"] = rack["itemType"]
            self._update_rack_stock_level(rack)

        for _ in range(INITIAL_INBOUND_QUEUE):
            self._create_inbound_package()

    def _simulation_step(self) -> None:
        self.current_tick += 1

        if self.current_tick >= self.next_inbound_tick:
            self._create_inbound_package()
            self.next_inbound_tick = self.current_tick + self._next_interval_ticks(5.5)

        if self.current_tick >= self.next_outbound_tick:
            self._create_outbound_order()
            self.next_outbound_tick = self.current_tick + self._next_interval_ticks(4.5)

        # Task generation and assignment — once, before robot movement
        self._generate_cross_dock_tasks()
        self._generate_retrieve_tasks()
        self._generate_store_tasks()
        self._check_replenishment()
        self._refresh_dock_task_cells()
        self._assign_pending_tasks()
        self._park_idle_robots()

        # Robot motion and action handling
        self._advance_robots()

        # Single replanning pass after all robots have moved
        if self.needs_replan:
            self._replan_all_robots()

        if self.current_tick % METRICS_SNAPSHOT_INTERVAL == 0:
            self._update_history()
            self._prune_done_tasks()

        self._update_metrics()

    # ── Task generation ──────────────────────────────────────────────────────

    def _create_inbound_package(self) -> None:
        item_type = self._weighted_random_item()
        package = self._new_package(item_type, "TRUCK_DELIVERY")
        self.inbound_queue.append(package.id)
        self.metrics["inboundReceived"] += 1
        self._push_event("info", "truck", f"Truck delivery arrived: Item {item_type} ({package.id})")

    def _create_outbound_order(self) -> None:
        item_type = self._weighted_random_item()
        order = OrderRecord(id=self._next_order_id(), item_type=item_type, created_at=self.current_tick)
        self.outbound_queue.append(order)
        self._push_event("info", "truck", f"Truck pickup requested: Item {item_type} ({order.id})")

    def _generate_store_tasks(self) -> None:
        for package_id in list(self.inbound_queue):
            if self._task_exists_for_package(package_id):
                continue
            package = self.packages[package_id]
            pickup_cell = self._truck_delivery_cell_for_package(package.id)
            if pickup_cell is None:
                continue
            slot = self._find_storage_slot(package.item_type)
            if not slot:
                self._ensure_waiting_inbound(package_id)
                continue
            self._reserve_slot(slot, package_id)
            rack = self._rack_by_slot_id[slot["id"]]
            self.tasks.append(
                TaskRecord(
                    id=self._next_task_id(),
                    type="STORE",
                    item_type=package.item_type,
                    package_id=package.id,
                    target_slot_id=slot["id"],
                    target_rack_id=rack["id"],
                    pickup_options=[dict(pickup_cell)],
                    deposit_options=[dict(c) for c in slot["accessCells"]],
                    created_at=self.current_tick,
                )
            )
            self._remove_waiting_inbound(package_id)
            self.needs_replan = True

    def _generate_cross_dock_tasks(self) -> None:
        for order in list(self.outbound_queue):
            if self._task_exists_for_order(order.id):
                continue
            deposit_cell = self._truck_pickup_cell_for_order(order.id)
            if deposit_cell is None:
                continue
            package = next(
                (
                    self.packages[package_id]
                    for package_id in self.inbound_queue
                    if self.packages[package_id].item_type == order.item_type and not self._task_exists_for_package(package_id)
                ),
                None,
            )
            if not package:
                continue
            pickup_cell = self._truck_delivery_cell_for_package(package.id)
            if pickup_cell is None:
                continue
            self.tasks.append(
                TaskRecord(
                    id=self._next_task_id(),
                    type="CROSS_DOCK",
                    item_type=order.item_type,
                    package_id=package.id,
                    order_id=order.id,
                    pickup_options=[dict(pickup_cell)],
                    deposit_options=[dict(deposit_cell)],
                    created_at=self.current_tick,
                )
            )
            self._remove_waiting_inbound(package.id)
            self.needs_replan = True

    def _generate_retrieve_tasks(self) -> None:
        for order in list(self.outbound_queue):
            if self._task_exists_for_order(order.id):
                continue
            deposit_cell = self._truck_pickup_cell_for_order(order.id)
            if deposit_cell is None:
                continue
            slot = self._find_item_slot(order.item_type)
            if not slot:
                self._ensure_waiting_outbound(order)
                continue
            self.tasks.append(
                TaskRecord(
                    id=self._next_task_id(),
                    type="RETRIEVE",
                    item_type=order.item_type,
                    package_id=slot["packageId"] or "",
                    order_id=order.id,
                    source_slot_id=slot["id"],
                    pickup_options=[dict(c) for c in slot["accessCells"]],
                    deposit_options=[dict(deposit_cell)],
                    created_at=self.current_tick,
                )
            )
            self._remove_waiting_outbound(order.id)
            self.needs_replan = True

    def _refresh_dock_task_cells(self) -> None:
        for task in self.tasks:
            if task.status == "DONE":
                continue

            if task.type in {"STORE", "CROSS_DOCK"}:
                pickup_cell = self._truck_delivery_cell_for_package(task.package_id)
                if pickup_cell and task.pickup_cell != pickup_cell:
                    task.pickup_options = [dict(pickup_cell)]
                    task.pickup_cell = dict(pickup_cell)
                    self.needs_replan = True

            if task.type in {"RETRIEVE", "CROSS_DOCK"}:
                deposit_cell = self._truck_pickup_cell_for_order(task.order_id)
                if deposit_cell and task.deposit_cell != deposit_cell:
                    task.deposit_options = [dict(deposit_cell)]
                    task.deposit_cell = dict(deposit_cell)
                    self.needs_replan = True

    def _check_replenishment(self) -> None:
        active_replenish = sum(1 for task in self.tasks if task.type == "REPLENISH" and task.status != "DONE")
        if active_replenish >= MAX_SIMULTANEOUS_REPLENISH:
            return
        for rack in self.primary_racks:
            if rack["stockLevel"] >= 5:
                continue
            buffer_slot = self._find_buffer_item(rack["itemType"])
            if not buffer_slot:
                continue
            empty_slot = self._find_empty_slot_in_rack(rack["id"])
            if not empty_slot:
                continue
            if self._task_exists_for_package(buffer_slot["packageId"] or ""):
                continue
            self._reserve_slot(empty_slot, buffer_slot["packageId"] or "")
            self.tasks.append(
                TaskRecord(
                    id=self._next_task_id(),
                    type="REPLENISH",
                    item_type=rack["itemType"],
                    package_id=buffer_slot["packageId"] or "",
                    source_slot_id=buffer_slot["id"],
                    target_slot_id=empty_slot["id"],
                    target_rack_id=rack["id"],
                    pickup_options=[dict(c) for c in buffer_slot["accessCells"]],
                    deposit_options=[dict(c) for c in empty_slot["accessCells"]],
                    created_at=self.current_tick,
                )
            )
            active_replenish += 1
            self.needs_replan = True
            if active_replenish >= MAX_SIMULTANEOUS_REPLENISH:
                break

    def _assign_pending_tasks(self) -> None:
        priorities = {"CROSS_DOCK": 0, "RETRIEVE": 1, "STORE": 2, "REPLENISH": 3}
        pending = [task for task in self.tasks if task.status == "PENDING"]
        pending.sort(key=lambda task: (priorities.get(task.type, 9), task.created_at, task.id))
        claimed_cells = self._claimed_task_cells()
        for task in pending:
            if self._active_task_count() >= MAX_TASKS_IN_FLIGHT:
                break
            idle_robots = [robot for robot in self.robots if robot.state == "IDLE" and not robot.task_id]
            if not idle_robots:
                break
            available_pickups = [cell for cell in task.pickup_options if (cell["col"], cell["row"]) not in claimed_cells]
            if not available_pickups:
                continue
            available_dropoffs = [cell for cell in task.deposit_options if (cell["col"], cell["row"]) not in claimed_cells]
            if not available_dropoffs:
                continue
            selection = self._select_assignment(idle_robots, available_pickups, available_dropoffs)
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
            claimed_cells.add((task.pickup_cell["col"], task.pickup_cell["row"]))
            self.needs_replan = True

    def _park_idle_robots(self) -> None:
        idle_robots = [robot for robot in self.robots if not robot.task_id and robot.state == "IDLE"]
        available_spots = [dict(spot) for spot in PARKING_SPOTS]

        for robot in sorted(idle_robots, key=lambda entry: entry.id):
            current_target = None
            if robot.cell in PARKING_SPOTS:
                current_target = dict(robot.cell)
            elif robot.path and robot.path[-1] in PARKING_SPOTS:
                current_target = dict(robot.path[-1])

            if current_target and current_target in available_spots:
                # This robot keeps ownership of its unique current/claimed spot.
                available_spots.remove(current_target)
                if robot.cell == current_target and robot.path != [dict(robot.cell)]:
                    robot.path = [dict(robot.cell)]
                    robot.planned_path = [dict(robot.cell)]
                continue

            if not available_spots:
                continue

            target = self._nearest_option(robot.cell, available_spots)
            available_spots.remove(target)
            next_path = a_star(robot.cell, target, self.navigability)
            if robot.path != next_path:
                robot.path = next_path
                robot.planned_path = list(next_path)
                self.needs_replan = True

    # ── Path planning ────────────────────────────────────────────────────────

    def _replan_all_robots(self) -> None:
        active = []
        goals: dict[int, dict] = {}
        fixed_paths: dict[int, list[dict]] = {}
        preferred_paths: dict[int, list[dict]] = {}
        shared_goal_counts: dict[tuple[int, int], int] = {}

        for robot in self.robots:
            goal = self._goal_for_robot(robot)
            if goal is None:
                continue
            goals[robot.id] = goal
            shared_goal_counts[(goal["col"], goal["row"])] = shared_goal_counts.get((goal["col"], goal["row"]), 0) + 1

        for robot in self.robots:
            goal = goals.get(robot.id)
            if goal is None:
                continue
            # Only keep a robot on a fixed reservation when it is already stationary
            # at its current goal (for example during pickup/dropoff). Moving robots
            # must stay in the active planner so swap and bottleneck conflicts are
            # resolved together instead of slipping through the fixed-path shortcut.
            if (
                (robot.state in {"PICKING", "DROPPING"} or len(robot.path) == 1)
                and robot.cell == goal
                and shared_goal_counts[(goal["col"], goal["row"])] == 1
            ):
                fixed_paths[robot.id] = [dict(robot.cell)]
                continue
            if robot.path and robot.path[-1] == goal:
                preferred_paths[robot.id] = [dict(cell) for cell in robot.path]
            active.append({"id": robot.id, "cell": dict(robot.cell), "taskType": self._robot_task_type(robot)})

        if not active and not fixed_paths:
            self.needs_replan = False
            return

        planned, conflicts_resolved, total_nodes = prioritized_plan(
            active,
            goals,
            self.navigability,
            fixed_paths,
            preferred_paths,
        )
        self.metrics["cbsConflictsResolved"] += conflicts_resolved
        self.metrics["totalReplans"] += 1
        self.metrics["avgNodesExpanded"] = (
            (self.metrics["avgNodesExpanded"] * max(self.metrics["totalReplans"] - 1, 0) + total_nodes) / self.metrics["totalReplans"]
        )
        if planned:
            self.metrics["longestPath"] = max(self.metrics["longestPath"], max(len(path) for path in planned.values()))

        for robot in self.robots:
            if robot.id in planned:
                previous_next = robot.path[1] if len(robot.path) > 1 else dict(robot.cell)
                new_next = planned[robot.id][1] if len(planned[robot.id]) > 1 else dict(robot.cell)
                if previous_next != new_next:
                    robot.move_timer = 0
                robot.path = planned[robot.id]
                robot.planned_path = list(planned[robot.id])
        self.needs_replan = False

    # ── Robot tick ───────────────────────────────────────────────────────────

    def _advance_robots(self) -> None:
        ready_moves: list[tuple[RobotRecord, dict]] = []
        occupied_now = {(robot.cell["col"], robot.cell["row"]): robot.id for robot in self.robots}

        for robot in self.robots:
            if robot.task_id:
                robot.busy_ticks += 1

            if len(robot.path) > 1:
                robot.move_timer += 1
                if robot.move_timer >= TICKS_PER_CELL:
                    ready_moves.append((robot, dict(robot.path[1])))
                continue

            self._robot_tick(robot)

        if not ready_moves:
            return

        target_counts: dict[tuple[int, int], int] = {}
        intents = {robot.id: next_cell for robot, next_cell in ready_moves}
        for next_cell in intents.values():
            key = (next_cell["col"], next_cell["row"])
            target_counts[key] = target_counts.get(key, 0) + 1

        blocked: set[int] = set()
        for robot, next_cell in ready_moves:
            target_key = (next_cell["col"], next_cell["row"])
            if target_counts[target_key] > 1:
                blocked.add(robot.id)
                continue

            occupant_id = occupied_now.get(target_key)
            if occupant_id is None or occupant_id == robot.id:
                continue

            occupant_next = intents.get(occupant_id)
            if occupant_next is None:
                blocked.add(robot.id)
                continue

            if occupant_next["col"] == robot.cell["col"] and occupant_next["row"] == robot.cell["row"]:
                blocked.add(robot.id)

        for robot, next_cell in ready_moves:
            if robot.id in blocked:
                robot.move_timer = TICKS_PER_CELL - 1
                self.needs_replan = True
                continue

            previous = dict(robot.cell)
            robot.cell = next_cell
            robot.path = robot.path[1:]
            robot.planned_path = list(robot.path)
            robot.move_timer = 0
            robot.total_distance_traveled += self._step_travel_cost(previous, next_cell)

    def _robot_tick(self, robot: RobotRecord) -> None:
        task = self._get_task(robot.task_id)
        if task is None:
            robot.state = "IDLE"
            return

        if robot.state == "TO_PICKUP":
            if task.pickup_cell is None or robot.cell != task.pickup_cell:
                self.needs_replan = True
                return
            robot.state = "PICKING"
            robot.action_timer = PICKUP_DURATION
            return

        if robot.state == "PICKING":
            robot.action_timer -= 1
            if robot.action_timer <= 0:
                self._claim_package(robot, task)
                robot.state = "TO_DROPOFF"
                robot.path = [dict(robot.cell)]
                robot.planned_path = list(robot.path)
                self.needs_replan = True
            return

        if robot.state == "TO_DROPOFF":
            if task.deposit_cell is None or robot.cell != task.deposit_cell:
                self.needs_replan = True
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
        if task.type in {"STORE", "CROSS_DOCK"}:
            if package.id in self.inbound_queue:
                self.inbound_queue.remove(package.id)
        else:
            self._clear_slot(task.source_slot_id)
        package.location = "ROBOT"
        package.robot_id = robot.id
        robot.carrying_package_id = package.id

    def _complete_task(self, robot: RobotRecord, task: TaskRecord) -> None:
        package = self.packages.get(task.package_id)
        if task.type in {"STORE", "REPLENISH"} and package is not None:
            self._fill_slot(task.target_slot_id, package)
            package.location = "SLOT"
            package.slot_id = task.target_slot_id
            package.robot_id = -1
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
            order = next((entry for entry in self.outbound_queue if entry.id == task.order_id), None)
            if order:
                self.outbound_queue.remove(order)
            self._remove_waiting_outbound(task.order_id)
            self._remove_waiting_inbound(task.package_id)
            if package is not None:
                self.packages.pop(package.id, None)
            self.metrics["outboundCompleted"] += 1
            self.completed_outbound_ticks.append(self.current_tick)
            self._push_event(
                "success",
                task.type.lower(),
                f"R{robot.id} delivered Item {task.item_type} ({task.package_id}) to truck pickup lane",
            )

        task.status = "DONE"
        task.completed_at = self.current_tick
        robot.task_id = ""
        robot.state = "IDLE"
        robot.carrying_package_id = ""
        robot.tasks_completed += 1
        robot.action_timer = 0
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        self.needs_replan = True

    # ── Robot helpers ────────────────────────────────────────────────────────

    def _goal_for_robot(self, robot: RobotRecord) -> Optional[dict]:
        task = self._get_task(robot.task_id)
        if task is None:
            if len(robot.path) > 1:
                return robot.path[-1]
            return dict(robot.cell)
        if robot.state == "PICKING":
            return dict(robot.cell)
        if robot.state == "DROPPING":
            return dict(robot.cell)
        if robot.state == "TO_PICKUP":
            return task.pickup_cell
        if robot.state == "TO_DROPOFF":
            return task.deposit_cell
        return None

    def _robot_task_type(self, robot: RobotRecord) -> str:
        task = self._get_task(robot.task_id)
        return task.type if task else "PARK"

    def _select_assignment(
        self,
        idle_robots: list[RobotRecord],
        pickup_options: list[dict],
        dropoff_options: list[dict],
    ) -> Optional[tuple[RobotRecord, dict, dict]]:
        best_choice: Optional[tuple[tuple[float, float, int, int, int], RobotRecord, dict, dict]] = None

        for robot in idle_robots:
            for pickup in pickup_options:
                pickup_cost = self._travel_cost(robot.cell, pickup)
                for dropoff in dropoff_options:
                    trip_cost = pickup_cost + self._travel_cost(pickup, dropoff)
                    ranking = (
                    trip_cost,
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

    def _task_exists_for_package(self, package_id: str) -> bool:
        return any(task.package_id == package_id and task.status != "DONE" for task in self.tasks if package_id)

    def _task_exists_for_order(self, order_id: str) -> bool:
        return any(task.order_id == order_id and task.status != "DONE" for task in self.tasks if order_id)

    def _get_task(self, task_id: str) -> Optional[TaskRecord]:
        return next((task for task in self.tasks if task.id == task_id and task.status != "DONE"), None)

    def _prune_done_tasks(self) -> None:
        """Remove completed tasks to prevent the list growing unboundedly."""
        self.tasks = [task for task in self.tasks if task.status != "DONE"]

    # ── Slot / rack helpers ───────────────────────────────────────────────────

    def _find_storage_slot(self, item_type: str) -> Optional[dict]:
        candidates = [
            rack
            for rack in self.primary_racks
            if rack["itemType"] == item_type and any(not slot["packageId"] and not slot["reserved"] for slot in rack["slots"])
        ]
        candidates.sort(key=lambda rack: (rack["stockLevel"], rack["popularityRank"], rack["id"]))
        for rack in candidates:
            for slot in rack["slots"]:
                if not slot["packageId"] and not slot["reserved"]:
                    return slot
        for rack in self.buffer_racks:
            for slot in rack["slots"]:
                if not slot["packageId"] and not slot["reserved"]:
                    return slot
        return None

    def _find_item_slot(self, item_type: str) -> Optional[dict]:
        primary_racks = [rack for rack in self.primary_racks if rack["itemType"] == item_type and rack["stockLevel"] > 0]
        primary_racks.sort(key=lambda rack: (rack["popularityRank"], -rack["stockLevel"], rack["id"]))
        for rack in primary_racks:
            for slot in rack["slots"]:
                if slot["packageId"]:
                    return slot
        return self._find_buffer_item(item_type)

    def _find_buffer_item(self, item_type: str) -> Optional[dict]:
        for rack in self.buffer_racks:
            for slot in rack["slots"]:
                if slot["packageId"] and slot["itemType"] == item_type:
                    return slot
        return None

    def _find_empty_slot_in_rack(self, rack_id: str) -> Optional[dict]:
        rack = next((entry for entry in self.primary_racks if entry["id"] == rack_id), None)
        if rack is None:
            return None
        for slot in rack["slots"]:
            if not slot["packageId"] and not slot["reserved"]:
                return slot
        return None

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
        self._update_rack_stock_level(self._rack_by_slot_id[slot_id])

    def _update_rack_stock_level(self, rack: dict) -> None:
        rack["stockLevel"] = sum(1 for slot in rack["slots"] if slot["packageId"])

    # ── Metrics ──────────────────────────────────────────────────────────────

    def _update_metrics(self) -> None:
        # Stock levels are maintained incrementally in _clear_slot/_fill_slot;
        # no need to recompute them across all racks here.
        self.metrics["totalThroughput"] = self.metrics["outboundCompleted"] + self.metrics["replenishmentsCompleted"]
        self.metrics["totalRobotDistance"] = sum(robot.total_distance_traveled for robot in self.robots)
        self.metrics["packagesInTransit"] = sum(1 for package in self.packages.values() if package.location == "ROBOT")
        self.metrics["robotsActive"] = sum(1 for robot in self.robots if robot.task_id)
        self.metrics["queueDepth"] = {
            "inbound": len(self.inbound_queue),
            "outbound": len(self.outbound_queue),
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
        for robot in self.robots:
            value = 100.0 * robot.busy_ticks / horizon
            utilization.append({"id": robot.id, "utilization": round(value, 1)})
        self.metrics["robotUtilization"] = utilization
        self.metrics["avgRobotUtilization"] = round(sum(entry["utilization"] for entry in utilization) / len(utilization), 1)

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

    # ── Utilities ────────────────────────────────────────────────────────────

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

    def _new_package(self, item_type: str, location: str, slot_id: str = "") -> PackageRecord:
        package = PackageRecord(
            id=self._next_package_id(),
            item_type=item_type,
            location=location,
            slot_id=slot_id,
            created_at=self.current_tick,
        )
        self.packages[package.id] = package
        return package

    def _next_package_id(self) -> str:
        self.package_counter += 1
        return f"pkg_{self.package_counter:04d}"

    def _next_order_id(self) -> str:
        self.order_counter += 1
        return f"ord_{self.order_counter:04d}"

    def _next_task_id(self) -> str:
        self.task_counter += 1
        return f"task_{self.task_counter:04d}"

    def _push_event(self, level: str, category: str, message: str) -> None:
        event = {
            "id": f"{category}_{self.current_tick}_{len(self.event_log)}",
            "tick": self.current_tick,
            "timeSeconds": round(self.current_tick / TICK_RATE, 1),
            "level": level,
            "category": category,
            "message": message,
        }
        self.event_log.insert(0, event)
        self.event_log = self.event_log[:MAX_EVENT_LOG]

    def _package_queue_item(self, package_id: str) -> dict:
        package = self.packages[package_id]
        return {"id": package.id, "itemType": package.item_type}

    def _order_queue_item(self, order: OrderRecord) -> dict:
        return {"id": order.id, "itemType": order.item_type}

    def _rack_snapshot(self, rack: dict) -> dict:
        return {
            "id": rack["id"],
            "label": rack["label"],
            "itemType": rack["itemType"],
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
                }
                for slot in rack["slots"]
            ],
        }

    def _compact_rack_snapshot(self, rack: dict) -> dict:
        return {
            "id": rack["id"],
            "stockLevel": rack["stockLevel"],
            "slots": [
                {
                    "index": slot["index"],
                    "itemType": slot["itemType"],
                    "packageId": slot["packageId"],
                }
                for slot in rack["slots"]
            ],
        }

    def _robot_snapshot(self, robot: RobotRecord) -> dict:
        path = robot.planned_path or [dict(robot.cell)]
        current = robot.cell
        target = path[1] if len(path) > 1 else current
        progress = robot.move_timer / TICKS_PER_CELL if len(path) > 1 else 0.0
        pixel = self._cell_to_pixel(current)
        target_pixel = self._cell_to_pixel(target)
        position = {
            "x": round(pixel["x"] + (target_pixel["x"] - pixel["x"]) * progress, 2),
            "y": round(pixel["y"] + (target_pixel["y"] - pixel["y"]) * progress, 2),
        }
        carrying = None
        if robot.carrying_package_id:
            package = self.packages.get(robot.carrying_package_id)
            if package:
                carrying = {"id": package.id, "itemType": package.item_type}
        task = self._get_task(robot.task_id)
        return {
            "id": robot.id,
            "color": robot.color,
            "cell": dict(robot.cell),
            "plannedPath": self._visible_path(path),
            "pixelPos": position,
            "targetPixelPos": target_pixel,
            "task": {"type": task.type} if task else None,
            "carryingPackage": carrying,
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

        path = a_star(start, goal, self.navigability, max_horizon=GRID_WIDTH * GRID_HEIGHT)
        cost = max(0, len(path) - 1)
        reverse_key = (goal["col"], goal["row"], start["col"], start["row"])
        self._travel_cost_cache[key] = cost
        self._travel_cost_cache[reverse_key] = cost
        return cost

    def _step_travel_cost(self, start: dict, goal: dict) -> int:
        return abs(start["col"] - goal["col"]) + abs(start["row"] - goal["row"])

    def _visible_path(self, path: list[dict]) -> list[dict]:
        if len(path) <= VISIBLE_PATH_CELLS:
            return [dict(cell) for cell in path]
        preview = [dict(cell) for cell in path[:VISIBLE_PATH_CELLS]]
        if preview[-1] != path[-1]:
            preview.append(dict(path[-1]))
        return preview

    def _distance(self, a: dict, b: dict) -> float:
        return abs(a["col"] - b["col"]) + abs(a["row"] - b["row"])

    def _dock_mode_snapshot(self) -> dict[str, str]:
        return {dock["id"]: self.dock_modes.get(dock["id"], "idle") for dock in self.warehouse["truckDocks"]}

    def _refresh_dock_modes(self) -> None:
        docks = self.warehouse["truckDocks"]
        if not docks:
            return

        capacity = max(1, len(docks[0]["serviceCells"]))
        delivery_needed = min(len(docks), (len(self.inbound_queue) + capacity - 1) // capacity) if self.inbound_queue else 0
        pickup_needed = min(len(docks), (len(self.outbound_queue) + capacity - 1) // capacity) if self.outbound_queue else 0

        self._trim_dock_modes("delivery", delivery_needed)
        self._trim_dock_modes("pickup", pickup_needed)
        self._assign_idle_docks("delivery", delivery_needed)
        self._assign_idle_docks("pickup", pickup_needed)

    def _trim_dock_modes(self, mode: str, needed: int) -> None:
        assigned = [dock for dock in self.warehouse["truckDocks"] if self.dock_modes.get(dock["id"]) == mode]
        while len(assigned) > needed:
            released = assigned.pop()
            self.dock_modes[released["id"]] = "idle"

    def _assign_idle_docks(self, mode: str, needed: int) -> None:
        assigned = [dock for dock in self.warehouse["truckDocks"] if self.dock_modes.get(dock["id"]) == mode]
        idle = [dock for dock in self.warehouse["truckDocks"] if self.dock_modes.get(dock["id"], "idle") == "idle"]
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

    def _truck_delivery_cell_for_package(self, package_id: str) -> Optional[dict]:
        if package_id not in self.inbound_queue:
            return None
        index = self.inbound_queue.index(package_id)
        delivery_cells = self._dock_cells_for_mode("delivery", "serviceCells")
        if index >= len(delivery_cells):
            return None
        return dict(delivery_cells[index])

    def _truck_pickup_cell_for_order(self, order_id: str) -> Optional[dict]:
        pickup_cells = self._dock_cells_for_mode("pickup", "serviceCells")
        for index, order in enumerate(self.outbound_queue):
            if order.id != order_id:
                continue
            if index >= len(pickup_cells):
                return None
            return dict(pickup_cells[index])
        return None

    def _claimed_task_cells(self) -> set[tuple[int, int]]:
        claimed: set[tuple[int, int]] = set()
        for task in self.tasks:
            if task.status == "DONE" or task.assigned_robot_id < 0:
                continue
            robot = self.robots[task.assigned_robot_id]
            if robot.state in {"TO_PICKUP", "PICKING"} and task.pickup_cell:
                claimed.add((task.pickup_cell["col"], task.pickup_cell["row"]))
            if robot.state in {"TO_DROPOFF", "DROPPING"} and task.deposit_cell:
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
