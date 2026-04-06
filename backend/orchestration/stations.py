from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from backend.simulation.engine import PackageRecord, StationRecord, WarehouseSimulation, WorkerRecord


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
