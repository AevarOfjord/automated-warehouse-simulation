from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

from .control_managers import (
    ChargeManager,
    Dispatcher,
    PlannerManager,
    RecoveryManager,
    WorkloadManager,
    dispatch_strategy_for_id,
    traffic_strategy_for_id,
)

if TYPE_CHECKING:
    from .engine import PackageRecord, StationRecord, WarehouseSimulation, WorkerRecord


@dataclass
class ExceptionEvent:
    id: str
    package_id: str
    order_id: str
    station_id: str
    station_type: str
    worker_id: str
    worker_name: str
    reason: str
    raised_at: int
    return_queue: str
    status: str = "open"
    resolved_at: int = -1


@dataclass
class ZonePolicy:
    id: str
    label: str
    zone_type: str
    cells: list[dict[str, int]] = field(default_factory=list)
    max_robots: int = 0
    speed_multiplier: float = 1.0
    worker_priority: bool = False
    reservation_required: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "zoneType": self.zone_type,
            "cells": [dict(cell) for cell in self.cells],
            "maxRobots": self.max_robots,
            "speedMultiplier": self.speed_multiplier,
            "workerPriority": self.worker_priority,
            "reservationRequired": self.reservation_required,
        }


@dataclass
class StationQueueState:
    station_id: str
    station_type: str
    queue_depth: int
    active_work_id: str
    assigned_worker_id: str
    labor_state: str
    blocked_by_worker: bool
    queue_age_seconds: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "stationId": self.station_id,
            "stationType": self.station_type,
            "queueDepth": self.queue_depth,
            "activeWorkId": self.active_work_id or None,
            "assignedWorkerId": self.assigned_worker_id or None,
            "laborState": self.labor_state,
            "blockedByWorker": self.blocked_by_worker,
            "queueAgeSeconds": self.queue_age_seconds,
        }


@dataclass
class DockOccupancyState:
    dock_id: str
    mode: str
    occupied: bool
    queue_depth: int
    active_packages: int
    active_orders: int
    approach_load: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "dockId": self.dock_id,
            "mode": self.mode,
            "occupied": self.occupied,
            "queueDepth": self.queue_depth,
            "activePackages": self.active_packages,
            "activeOrders": self.active_orders,
            "approachLoad": self.approach_load,
        }


@dataclass
class PredictiveFlowInputs:
    dock_queue_depth: int = 0
    inbound_conveyor_occupancy: int = 0
    loop_occupancy: int = 0
    available_bin_count: int = 0
    average_bin_fill_percent: float = 0.0
    robot_availability: int = 0
    storage_backlog: int = 0
    outbound_placement_occupancy: int = 0
    outbound_conveyor_occupancy: int = 0
    checkout_to_dock_blocked: bool = False
    near_term_inbound_forecast_units: float = 0.0
    near_term_outbound_forecast_units: float = 0.0
    shift_weighted_inbound_forecast_units: float = 0.0
    shift_weighted_outbound_forecast_units: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "dockQueueDepth": self.dock_queue_depth,
            "inboundConveyorOccupancy": self.inbound_conveyor_occupancy,
            "loopOccupancy": self.loop_occupancy,
            "availableBinCount": self.available_bin_count,
            "averageBinFillPercent": self.average_bin_fill_percent,
            "robotAvailability": self.robot_availability,
            "storageBacklog": self.storage_backlog,
            "outboundPlacementOccupancy": self.outbound_placement_occupancy,
            "outboundConveyorOccupancy": self.outbound_conveyor_occupancy,
            "checkoutToDockBlocked": self.checkout_to_dock_blocked,
            "nearTermInboundForecastUnits": self.near_term_inbound_forecast_units,
            "nearTermOutboundForecastUnits": self.near_term_outbound_forecast_units,
            "shiftWeightedInboundForecastUnits": self.shift_weighted_inbound_forecast_units,
            "shiftWeightedOutboundForecastUnits": self.shift_weighted_outbound_forecast_units,
        }


@dataclass
class PredictiveFlowPressures:
    inbound_pressure: float = 0.0
    loop_pressure: float = 0.0
    storage_pressure: float = 0.0
    outbound_pressure: float = 0.0
    forecast_mismatch_score: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "inboundPressure": self.inbound_pressure,
            "loopPressure": self.loop_pressure,
            "storagePressure": self.storage_pressure,
            "outboundPressure": self.outbound_pressure,
            "forecastMismatchScore": self.forecast_mismatch_score,
        }


@dataclass
class PredictiveFlowActions:
    hold_inbound_at_dock: bool = False
    inbound_release_interval_ticks: int = 0
    loop_metering_gap_cells: int = 1
    prefer_store_tasks: bool = False
    prefer_retrieve_tasks: bool = False
    delay_outbound_retrieval: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "holdInboundAtDock": self.hold_inbound_at_dock,
            "inboundReleaseIntervalTicks": self.inbound_release_interval_ticks,
            "loopMeteringGapCells": self.loop_metering_gap_cells,
            "preferStoreTasks": self.prefer_store_tasks,
            "preferRetrieveTasks": self.prefer_retrieve_tasks,
            "delayOutboundRetrieval": self.delay_outbound_retrieval,
        }


@dataclass
class PredictiveFlowControlState:
    service_id: str
    last_evaluated_tick: int = 0
    current_critical_chain: str = "balanced_flow"
    critical_chain_score: float = 0.0
    near_term_forecast_confidence: float = 0.0
    shift_forecast_confidence: float = 0.0
    inputs: PredictiveFlowInputs = field(default_factory=PredictiveFlowInputs)
    pressures: PredictiveFlowPressures = field(default_factory=PredictiveFlowPressures)
    actions: PredictiveFlowActions = field(default_factory=PredictiveFlowActions)

    def as_dict(self) -> dict[str, Any]:
        return {
            "serviceId": self.service_id,
            "lastEvaluatedTick": self.last_evaluated_tick,
            "currentCriticalChain": self.current_critical_chain,
            "criticalChainScore": self.critical_chain_score,
            "nearTermForecastConfidence": self.near_term_forecast_confidence,
            "shiftForecastConfidence": self.shift_forecast_confidence,
            "inputs": self.inputs.as_dict(),
            "pressures": self.pressures.as_dict(),
            "actions": self.actions.as_dict(),
        }


class InventoryTruthService:
    service_id = "inventory_truth_v1"

    def refresh(self, simulation: WarehouseSimulation, *, force_storage_policy: bool = False) -> None:
        simulation._refresh_storage_policy(force=force_storage_policy)


class TaskGenerationService:
    service_id = "task_generation_v1"

    def generate(self, simulation: WarehouseSimulation) -> None:
        simulation._generate_cross_dock_tasks()
        simulation._generate_stage_tasks()
        simulation._generate_retrieve_tasks()
        simulation._generate_store_tasks()
        simulation._generate_ship_tasks()
        simulation._check_replenishment()
        simulation._refresh_dock_task_cells()

    def dock_occupancy_states(self, simulation: WarehouseSimulation) -> list[DockOccupancyState]:
        approach_load = simulation._dock_approach_load()
        delivery_cells = {
            package_id: simulation._truck_delivery_cell_for_package(package_id)
            for package_id in [*simulation.inbound_queue, *simulation.waiting_inbound]
        }
        pickup_cells = {
            package_id: simulation._truck_pickup_cell_for_package(package_id)
            for package_id in simulation._outbound_active_packages()
        }
        order_pickup_cells = {
            order.id: simulation._truck_pickup_cell_for_package(next(
                (
                    package_id
                    for package_id in simulation._outbound_active_packages()
                    if simulation.packages.get(package_id) and simulation.packages[package_id].order_id == order.id
                ),
                "",
            ))
            for order in simulation.waiting_outbound
        }

        states: list[DockOccupancyState] = []
        for dock in simulation.warehouse["truckDocks"]:
            dock_id = dock["id"]
            active_delivery = sum(
                1
                for cell in delivery_cells.values()
                if cell and simulation._dock_for_cell(cell) == dock_id
            )
            active_pickup = sum(
                1
                for cell in pickup_cells.values()
                if cell and simulation._dock_for_cell(cell) == dock_id
            )
            waiting_orders = sum(
                1
                for cell in order_pickup_cells.values()
                if cell and simulation._dock_for_cell(cell) == dock_id
            )
            queue_depth = active_delivery + active_pickup + waiting_orders
            states.append(
                DockOccupancyState(
                    dock_id=dock_id,
                    mode=simulation.dock_modes.get(dock_id, "idle"),
                    occupied=queue_depth > 0 or approach_load.get(dock_id, 0) > 0,
                    queue_depth=queue_depth,
                    active_packages=active_delivery + active_pickup,
                    active_orders=waiting_orders,
                    approach_load=approach_load.get(dock_id, 0),
                )
            )
        return states


class FleetDispatchService:
    service_id = "fleet_dispatch_v1"

    def __init__(
        self,
        *,
        workload_manager: Optional[WorkloadManager] = None,
        dispatcher: Optional[Dispatcher] = None,
        charge_manager: Optional[ChargeManager] = None,
        recovery_manager: Optional[RecoveryManager] = None,
    ) -> None:
        self.workload_manager = workload_manager or WorkloadManager()
        self.dispatcher = dispatcher or Dispatcher()
        self.charge_manager = charge_manager or ChargeManager()
        self.recovery_manager = recovery_manager or RecoveryManager()

    def dispatch(self, simulation: WarehouseSimulation) -> None:
        workload = self.workload_manager.snapshot(simulation)
        self.dispatcher.dispatch(simulation, workload)
        self.charge_manager.dispatch(simulation, workload)
        self.recovery_manager.reconcile(simulation, workload)


class TrafficManagementService:
    service_id = "traffic_management_v1"

    def __init__(self, *, planner_manager: Optional[PlannerManager] = None) -> None:
        self.planner_manager = planner_manager or PlannerManager()

    def build_zone_policies(self, simulation: WarehouseSimulation) -> list[ZonePolicy]:
        policies: list[ZonePolicy] = []

        for aisle in simulation.warehouse.get("oneWayAisles", []):
            cells = [{"col": col, "row": aisle["row"]} for col in range(aisle["colStart"], aisle["colEnd"] + 1)]
            policies.append(
                ZonePolicy(
                    id=f"aisle-{aisle['row']}-{aisle['direction']}",
                    label=f"One-way aisle row {aisle['row']}",
                    zone_type="one_way_aisle",
                    cells=cells,
                    max_robots=max(1, len(cells) // 3),
                    speed_multiplier=1.0,
                    worker_priority=False,
                    reservation_required=False,
                )
            )

        for zone in simulation.warehouse.get("slowZones", []):
            policies.append(
                ZonePolicy(
                    id=zone["id"],
                    label=zone["label"],
                    zone_type="slow_zone",
                    cells=[dict(cell) for cell in zone.get("cells", [])],
                    max_robots=max(1, len(zone.get("cells", [])) // 3),
                    speed_multiplier=0.7,
                    worker_priority=False,
                    reservation_required=False,
                )
            )

        for index, choke in enumerate(simulation.warehouse.get("chokePoints", []), start=1):
            policies.append(
                ZonePolicy(
                    id=f"choke-{index}",
                    label=f"Choke point {index}",
                    zone_type="choke_point",
                    cells=[dict(choke)],
                    max_robots=1,
                    speed_multiplier=1.0,
                    worker_priority=False,
                    reservation_required=True,
                )
            )

        return policies

    def maybe_replan(self, simulation: WarehouseSimulation) -> None:
        if simulation.needs_replan and (
            simulation.urgent_replan or simulation.current_tick - simulation.last_replan_tick >= simulation.replan_min_interval_ticks
        ):
            simulation._replan_all_robots()


class PredictiveFlowControlService:
    service_id = "predictive_flow_control_v1"
    tick_rate = 10
    near_term_window_ticks = 150
    shift_window_ticks = 900
    near_term_confidence = 0.82
    shift_forecast_confidence = 0.42

    def evaluate(self, simulation: WarehouseSimulation) -> None:
        straight_occupancy = sum(1 for package_id in simulation.straight_conveyor_slots if package_id)
        loop_occupancy = sum(1 for package_id in simulation.loop_conveyor_slots if package_id)
        total_bin_slots = sum(bin_def["capacity"] for bin_def in simulation.bin_definitions.values())
        used_bin_slots = sum(len(queue) for queue in simulation.bin_queues.values())
        available_bin_count = sum(
            1 for bin_id in simulation.bin_queues if simulation._bin_has_capacity(bin_id)
        )
        robot_availability = sum(
            1
            for robot in simulation.robots
            if simulation._robot_dispatchable(robot) and not simulation._robot_needs_charge(robot) and not robot.task_id
        )
        storage_backlog = len(simulation.stow_ready_queue) + len(simulation.waiting_inbound)
        outbound_placement_occupancy = sum(1 for package_id in simulation.outbound_placement_slots if package_id)
        outbound_conveyor_occupancy = sum(1 for package_id in simulation.outbound_conveyor_slots if package_id)
        checkout_to_dock_blocked = bool(simulation.outbound_conveyor_slots[simulation.outbound_handoff_index]) and simulation.outbound_unload_cooldown > 0
        inbound_near_forecast = float(simulation._scheduled_inbound_units(self.near_term_window_ticks))
        outbound_near_forecast = float(simulation._scheduled_outbound_units(self.near_term_window_ticks))
        inbound_shift_forecast = float(simulation._scheduled_inbound_units(self.shift_window_ticks))
        outbound_shift_forecast = float(simulation._scheduled_outbound_units(self.shift_window_ticks))
        weighted_inbound_forecast = round(
            inbound_near_forecast * self.near_term_confidence + inbound_shift_forecast * self.shift_forecast_confidence,
            2,
        )
        weighted_outbound_forecast = round(
            outbound_near_forecast * self.near_term_confidence + outbound_shift_forecast * self.shift_forecast_confidence,
            2,
        )
        free_straight_slots = max(0, len(simulation.straight_conveyor_slots) - straight_occupancy)
        free_bin_slots = max(0, total_bin_slots - used_bin_slots)
        free_outbound_cells = max(
            0,
            len(simulation.outbound_placement_slots) + len(simulation.outbound_conveyor_slots) - outbound_placement_occupancy - outbound_conveyor_occupancy,
        )
        inbound_forecast_gap = max(0.0, weighted_inbound_forecast - (free_straight_slots + free_bin_slots))
        outbound_forecast_gap = max(
            0.0,
            weighted_outbound_forecast + len(simulation.waiting_outbound) - (free_outbound_cells + robot_availability * 0.5),
        )
        bin_fill_percent = round((used_bin_slots / max(1, total_bin_slots)) * 100, 1)
        inbound_pressure = min(
            2.0,
            len(simulation.inbound_queue) / 4.0
            + (straight_occupancy / max(1, len(simulation.straight_conveyor_slots))) * 0.9
            + inbound_forecast_gap * 0.08
            + (0.45 if simulation.persistent_inbound_hold else 0.0),
        )
        loop_pressure = min(
            2.0,
            (loop_occupancy / max(1, len(simulation.loop_conveyor_slots))) * 0.85
            + (used_bin_slots / max(1, total_bin_slots)) * 1.05
            + (0.55 if available_bin_count <= 2 else 0.0)
            + inbound_forecast_gap * 0.06,
        )
        storage_pressure = min(
            2.0,
            storage_backlog / 4.0
            + max(0, 4 - robot_availability) * 0.2
            + len(simulation.waiting_inbound) * 0.25,
        )
        outbound_pressure = min(
            2.0,
            len(simulation.waiting_outbound) / 3.0
            + ((outbound_placement_occupancy + outbound_conveyor_occupancy) / max(1, len(simulation.outbound_placement_slots) + len(simulation.outbound_conveyor_slots))) * 1.1
            + (0.85 if checkout_to_dock_blocked else 0.0)
            + outbound_forecast_gap * 0.08,
        )
        forecast_mismatch = round(inbound_forecast_gap + outbound_forecast_gap, 2)
        pressure_map = {
            "inbound_dock_release": round(inbound_pressure, 2),
            "loop_bin_buffer": round(loop_pressure, 2),
            "robot_storage_backlog": round(storage_pressure, 2),
            "outbound_dock_handoff": round(outbound_pressure, 2),
        }
        current_critical_chain, critical_chain_score = max(pressure_map.items(), key=lambda entry: entry[1])
        if critical_chain_score < 0.45:
            current_critical_chain = "balanced_flow"
        hold_inbound = loop_pressure >= 1.2 or (current_critical_chain == "outbound_dock_handoff" and outbound_pressure >= 1.15)
        if max(loop_pressure, outbound_pressure) < 0.45:
            inbound_release_interval = 1
        elif max(loop_pressure, outbound_pressure) < 0.9:
            inbound_release_interval = 2
        elif max(loop_pressure, outbound_pressure) < 1.25:
            inbound_release_interval = 3
        else:
            inbound_release_interval = 4
        if max(loop_pressure, outbound_pressure) < 0.85:
            loop_metering_gap = 1
        elif max(loop_pressure, outbound_pressure) < 1.3:
            loop_metering_gap = 2
        else:
            loop_metering_gap = 3
        delay_outbound_retrieval = checkout_to_dock_blocked or outbound_pressure >= 1.1
        prefer_store_tasks = storage_pressure >= max(outbound_pressure, 0.95) or loop_pressure >= 1.0
        prefer_retrieve_tasks = (
            not delay_outbound_retrieval
            and not prefer_store_tasks
            and len(simulation.waiting_outbound) > len(simulation.waiting_inbound)
            and outbound_pressure < 0.9
        )

        inputs = PredictiveFlowInputs(
            dock_queue_depth=len(simulation.inbound_queue) + len(simulation.waiting_outbound) + len(simulation._outbound_active_packages()),
            inbound_conveyor_occupancy=straight_occupancy,
            loop_occupancy=loop_occupancy,
            available_bin_count=available_bin_count,
            average_bin_fill_percent=bin_fill_percent,
            robot_availability=robot_availability,
            storage_backlog=storage_backlog,
            outbound_placement_occupancy=outbound_placement_occupancy,
            outbound_conveyor_occupancy=outbound_conveyor_occupancy,
            checkout_to_dock_blocked=checkout_to_dock_blocked,
            near_term_inbound_forecast_units=inbound_near_forecast,
            near_term_outbound_forecast_units=outbound_near_forecast,
            shift_weighted_inbound_forecast_units=weighted_inbound_forecast,
            shift_weighted_outbound_forecast_units=weighted_outbound_forecast,
        )
        pressures = PredictiveFlowPressures(
            inbound_pressure=round(inbound_pressure, 2),
            loop_pressure=round(loop_pressure, 2),
            storage_pressure=round(storage_pressure, 2),
            outbound_pressure=round(outbound_pressure, 2),
            forecast_mismatch_score=forecast_mismatch,
        )
        actions = PredictiveFlowActions(
            hold_inbound_at_dock=hold_inbound,
            inbound_release_interval_ticks=inbound_release_interval,
            loop_metering_gap_cells=loop_metering_gap,
            prefer_store_tasks=prefer_store_tasks,
            prefer_retrieve_tasks=prefer_retrieve_tasks,
            delay_outbound_retrieval=delay_outbound_retrieval,
        )
        state = PredictiveFlowControlState(
            service_id=self.service_id,
            last_evaluated_tick=simulation.current_tick,
            current_critical_chain=current_critical_chain,
            critical_chain_score=round(critical_chain_score, 2),
            near_term_forecast_confidence=self.near_term_confidence,
            shift_forecast_confidence=self.shift_forecast_confidence,
            inputs=inputs,
            pressures=pressures,
            actions=actions,
        )
        simulation.controller_hold_inbound = hold_inbound
        simulation.controller_inbound_release_interval = inbound_release_interval
        simulation.controller_loop_metering_gap = loop_metering_gap
        simulation.controller_delay_outbound_retrieval = delay_outbound_retrieval
        simulation.controller_prefer_store_tasks = prefer_store_tasks
        simulation.controller_prefer_retrieve_tasks = prefer_retrieve_tasks
        simulation.predictive_flow_control = state.as_dict()


class StationSchedulingService:
    service_id = "station_scheduling_v1"

    def update_workers(self, simulation: WarehouseSimulation) -> None:
        simulation._update_workers()

    def process(self, simulation: WarehouseSimulation) -> None:
        simulation._process_stations()

    def queue_states(self, simulation: WarehouseSimulation) -> list[StationQueueState]:
        queue_map = {
            "receiving": simulation.staged_inbound,
            "stow": simulation.stow_queue,
            "pick": simulation.pick_queue,
            "pack": simulation.pack_queue,
            "shipping": simulation.shipping_queue,
            "exception": simulation.exception_queue,
        }
        states: list[StationQueueState] = []
        for station in simulation.stations:
            queue = queue_map.get(station.type, [])
            states.append(
                StationQueueState(
                    station_id=station.id,
                    station_type=station.type,
                    queue_depth=len(queue),
                    active_work_id=station.active_work_id,
                    assigned_worker_id=station.assigned_worker_id,
                    labor_state=simulation._station_worker_state(station),
                    blocked_by_worker=station.shared_area_blocked or bool(station.labor_blocked_ticks),
                    queue_age_seconds=simulation._queue_age_seconds(queue),
                )
            )
        return states


class ExceptionHandlingService:
    service_id = "exception_handling_v1"

    def record_manual_exception(
        self,
        simulation: WarehouseSimulation,
        *,
        station: StationRecord,
        worker: WorkerRecord,
        package: PackageRecord,
        return_queue: str,
        reason: str,
    ) -> ExceptionEvent:
        event = ExceptionEvent(
            id=f"EXC-{len(simulation.exception_events) + 1:04d}",
            package_id=package.id,
            order_id=package.order_id,
            station_id=station.id,
            station_type=station.type,
            worker_id=worker.id,
            worker_name=worker.name,
            reason=reason,
            raised_at=simulation.current_tick,
            return_queue=return_queue,
        )
        simulation.exception_events.append(event)
        return event

    def resolve_exception(
        self,
        simulation: WarehouseSimulation,
        *,
        package: PackageRecord,
        resolved_by: Optional[WorkerRecord],
    ) -> None:
        for event in reversed(simulation.exception_events):
            if event.package_id != package.id or event.status != "open":
                continue
            event.status = "resolved"
            event.resolved_at = simulation.current_tick
            if resolved_by is not None:
                event.worker_id = resolved_by.id or event.worker_id
                event.worker_name = resolved_by.name or event.worker_name
            return


class WarehouseControlSystem:
    def __init__(
        self,
        *,
        inventory_truth_service: Optional[InventoryTruthService] = None,
        predictive_flow_control_service: Optional[PredictiveFlowControlService] = None,
        task_generation_service: Optional[TaskGenerationService] = None,
        fleet_dispatch_service: Optional[FleetDispatchService] = None,
        traffic_management_service: Optional[TrafficManagementService] = None,
        station_scheduling_service: Optional[StationSchedulingService] = None,
        exception_handling_service: Optional[ExceptionHandlingService] = None,
        workload_manager: Optional[WorkloadManager] = None,
        dispatcher: Optional[Dispatcher] = None,
        charge_manager: Optional[ChargeManager] = None,
        recovery_manager: Optional[RecoveryManager] = None,
        planner_manager: Optional[PlannerManager] = None,
    ) -> None:
        self.workload_manager = workload_manager or WorkloadManager()
        self.dispatcher = dispatcher or Dispatcher()
        self.charge_manager = charge_manager or ChargeManager()
        self.recovery_manager = recovery_manager or RecoveryManager()
        self.planner_manager = planner_manager or PlannerManager()
        self.inventory_truth_service = inventory_truth_service or InventoryTruthService()
        self.predictive_flow_control_service = predictive_flow_control_service or PredictiveFlowControlService()
        self.task_generation_service = task_generation_service or TaskGenerationService()
        self.fleet_dispatch_service = fleet_dispatch_service or FleetDispatchService(
            workload_manager=self.workload_manager,
            dispatcher=self.dispatcher,
            charge_manager=self.charge_manager,
            recovery_manager=self.recovery_manager,
        )
        self.traffic_management_service = traffic_management_service or TrafficManagementService(planner_manager=self.planner_manager)
        self.station_scheduling_service = station_scheduling_service or StationSchedulingService()
        self.exception_handling_service = exception_handling_service or ExceptionHandlingService()
        self.simulation: Optional[WarehouseSimulation] = None

    def attach(self, simulation: WarehouseSimulation) -> None:
        self.simulation = simulation

    def reset_state(self) -> None:
        simulation = self._require_simulation()
        dispatch_strategy = dispatch_strategy_for_id(simulation.policy_bundle.dispatch_policy_id)
        traffic_strategy = traffic_strategy_for_id(simulation.policy_bundle.traffic_policy_id)
        simulation.dispatch_strategy_config = {
            "id": dispatch_strategy.id,
            "label": dispatch_strategy.label,
            "storeFloorBias": dispatch_strategy.store_floor_bias,
            "retrieveFloorBias": dispatch_strategy.retrieve_floor_bias,
            "chargeReserveSlotThreshold": dispatch_strategy.charge_reserve_slot_threshold,
            "chargeReserveSlots": dispatch_strategy.charge_reserve_slots,
        }
        simulation.traffic_strategy_config = {
            "id": traffic_strategy.id,
            "label": traffic_strategy.label,
            "plannerStrategyId": traffic_strategy.planner_strategy_id,
            "segmentReservationHorizon": traffic_strategy.segment_reservation_horizon,
            "chokeCellReservationHorizon": traffic_strategy.choke_cell_reservation_horizon,
        }
        simulation.zone_policies = self.traffic_management_service.build_zone_policies(simulation)
        simulation.exception_events = []
        simulation.predictive_flow_control = PredictiveFlowControlState(service_id=self.predictive_flow_control_service.service_id).as_dict()

    def build_planner(self) -> Any:
        simulation = self._require_simulation()
        return self.planner_manager.build_planner(simulation)

    def refresh_inventory_truth(self, *, force_storage_policy: bool = False) -> None:
        self.inventory_truth_service.refresh(self._require_simulation(), force_storage_policy=force_storage_policy)

    def update_predictive_flow(self) -> None:
        self.predictive_flow_control_service.evaluate(self._require_simulation())

    def pre_motion_step(self) -> None:
        simulation = self._require_simulation()
        self.inventory_truth_service.refresh(simulation)
        self.task_generation_service.generate(simulation)
        self.fleet_dispatch_service.dispatch(simulation)

    def post_motion_step(self) -> None:
        simulation = self._require_simulation()
        self.station_scheduling_service.update_workers(simulation)
        self.station_scheduling_service.process(simulation)

    def maybe_replan(self) -> None:
        self.traffic_management_service.maybe_replan(self._require_simulation())

    def control_summary_snapshot(self) -> dict[str, Any]:
        simulation = self._require_simulation()
        zone_policies = [policy.as_dict() for policy in simulation.zone_policies]
        station_queues = [state.as_dict() for state in self.station_scheduling_service.queue_states(simulation)]
        dock_occupancy = [state.as_dict() for state in self.task_generation_service.dock_occupancy_states(simulation)]
        open_exceptions = sum(1 for event in simulation.exception_events if event.status == "open")
        resolved_exceptions = sum(1 for event in simulation.exception_events if event.status == "resolved")
        planner_metrics = simulation.planner.metrics_snapshot() if getattr(simulation, "planner", None) is not None else None
        return {
            "inventoryTruthService": self.inventory_truth_service.service_id,
            "taskGenerationService": self.task_generation_service.service_id,
            "fleetDispatchService": self.fleet_dispatch_service.service_id,
            "trafficManagementService": self.traffic_management_service.service_id,
            "stationSchedulingService": self.station_scheduling_service.service_id,
            "exceptionHandlingService": self.exception_handling_service.service_id,
            "predictiveFlowControlService": self.predictive_flow_control_service.service_id,
            "workloadManagerService": self.workload_manager.service_id,
            "dispatcherService": self.dispatcher.service_id,
            "dispatcherStrategyId": simulation.dispatch_strategy_config.get("id", simulation.policy_bundle.dispatch_policy_id),
            "plannerService": self.planner_manager.service_id,
            "plannerStrategyId": planner_metrics.planner_strategy_id if planner_metrics is not None else simulation.traffic_strategy_config.get("plannerStrategyId", ""),
            "chargeManagerService": self.charge_manager.service_id,
            "chargeStrategyId": self.charge_manager.strategy_id,
            "recoveryManagerService": self.recovery_manager.service_id,
            "trafficStrategyId": simulation.traffic_strategy_config.get("id", simulation.policy_bundle.traffic_policy_id),
            "currentScenarioId": simulation.scenario_profile.id,
            "currentScenarioLabel": simulation.scenario_profile.label,
            "currentPolicyId": simulation.policy_bundle.id,
            "currentPolicyLabel": simulation.policy_bundle.label,
            "dispatchPolicyId": simulation.policy_bundle.dispatch_policy_id,
            "slottingPolicyId": simulation.policy_bundle.slotting_policy_id,
            "trafficPolicyId": simulation.policy_bundle.traffic_policy_id,
            "stationSchedulingPolicyId": simulation.policy_bundle.station_scheduling_policy_id,
            "zonePolicies": zone_policies,
            "stationQueues": station_queues,
            "dockOccupancy": dock_occupancy,
            "predictiveFlowControl": dict(simulation.predictive_flow_control),
            "outboundSequencing": simulation._outbound_sequencing_summary_snapshot(),
            "openExceptions": open_exceptions,
            "resolvedExceptions": resolved_exceptions,
        }

    def _require_simulation(self) -> WarehouseSimulation:
        if self.simulation is None:
            raise RuntimeError("WarehouseControlSystem is not attached to a simulation")
        return self.simulation
