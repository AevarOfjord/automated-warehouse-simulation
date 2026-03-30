from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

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
            for package_id in simulation.shipping_ready_queue
        }
        order_pickup_cells = {
            order.id: simulation._truck_pickup_cell_for_package(next(
                (package_id for package_id in simulation.shipping_ready_queue if simulation.packages.get(package_id) and simulation.packages[package_id].order_id == order.id),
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

    def dispatch(self, simulation: WarehouseSimulation) -> None:
        simulation._dispatch_charging_and_maintenance()
        simulation._assign_pending_tasks()
        simulation._park_idle_robots()


class TrafficManagementService:
    service_id = "traffic_management_v1"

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

        for zone in simulation.warehouse.get("workerPriorityCrossings", []):
            policies.append(
                ZonePolicy(
                    id=zone["id"],
                    label=zone["label"],
                    zone_type="worker_priority_crossing",
                    cells=[dict(cell) for cell in zone.get("cells", [])],
                    max_robots=0,
                    speed_multiplier=0.5,
                    worker_priority=True,
                    reservation_required=True,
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

        for zone in simulation.warehouse.get("sharedAreas", []):
            policies.append(
                ZonePolicy(
                    id=zone["id"],
                    label=zone["label"],
                    zone_type="shared_area",
                    cells=[dict(cell) for cell in zone.get("cells", [])],
                    max_robots=1,
                    speed_multiplier=0.75,
                    worker_priority=True,
                    reservation_required=True,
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
        task_generation_service: Optional[TaskGenerationService] = None,
        fleet_dispatch_service: Optional[FleetDispatchService] = None,
        traffic_management_service: Optional[TrafficManagementService] = None,
        station_scheduling_service: Optional[StationSchedulingService] = None,
        exception_handling_service: Optional[ExceptionHandlingService] = None,
    ) -> None:
        self.inventory_truth_service = inventory_truth_service or InventoryTruthService()
        self.task_generation_service = task_generation_service or TaskGenerationService()
        self.fleet_dispatch_service = fleet_dispatch_service or FleetDispatchService()
        self.traffic_management_service = traffic_management_service or TrafficManagementService()
        self.station_scheduling_service = station_scheduling_service or StationSchedulingService()
        self.exception_handling_service = exception_handling_service or ExceptionHandlingService()
        self.simulation: Optional[WarehouseSimulation] = None

    def attach(self, simulation: WarehouseSimulation) -> None:
        self.simulation = simulation

    def reset_state(self) -> None:
        simulation = self._require_simulation()
        simulation.zone_policies = self.traffic_management_service.build_zone_policies(simulation)
        simulation.exception_events = []

    def refresh_inventory_truth(self, *, force_storage_policy: bool = False) -> None:
        self.inventory_truth_service.refresh(self._require_simulation(), force_storage_policy=force_storage_policy)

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
        return {
            "inventoryTruthService": self.inventory_truth_service.service_id,
            "taskGenerationService": self.task_generation_service.service_id,
            "fleetDispatchService": self.fleet_dispatch_service.service_id,
            "trafficManagementService": self.traffic_management_service.service_id,
            "stationSchedulingService": self.station_scheduling_service.service_id,
            "exceptionHandlingService": self.exception_handling_service.service_id,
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
            "openExceptions": open_exceptions,
            "resolvedExceptions": resolved_exceptions,
        }

    def _require_simulation(self) -> WarehouseSimulation:
        if self.simulation is None:
            raise RuntimeError("WarehouseControlSystem is not attached to a simulation")
        return self.simulation
