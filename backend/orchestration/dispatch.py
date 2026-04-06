from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


@dataclass(frozen=True)
class WorkloadSnapshot:
    current_tick: int
    inflight_tasks: int
    pending_tasks: int
    dispatchable_robots: int
    low_battery_idle_robots: int
    storage_backlog: int
    outbound_backlog: int
    queue_ages: dict[str, float] = field(default_factory=dict)
    predictive_pressures: dict[str, float] = field(default_factory=dict)
    policy_ids: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DispatchDecision:
    strategy_id: str
    assigned_before: int
    assigned_after: int


@dataclass(frozen=True)
class DispatchStrategy:
    id: str
    label: str
    store_floor_bias: int = 0
    retrieve_floor_bias: int = 0
    charge_reserve_slot_threshold: int = 2
    charge_reserve_slots: int = 1


DISPATCH_STRATEGIES: dict[str, DispatchStrategy] = {
    "dispatch_balanced_v1": DispatchStrategy(
        id="dispatch_balanced_v1",
        label="Balanced dispatch",
        store_floor_bias=0,
        retrieve_floor_bias=0,
        charge_reserve_slot_threshold=2,
        charge_reserve_slots=1,
    ),
    "dispatch_throughput_v1": DispatchStrategy(
        id="dispatch_throughput_v1",
        label="Throughput dispatch",
        store_floor_bias=1,
        retrieve_floor_bias=1,
        charge_reserve_slot_threshold=3,
        charge_reserve_slots=1,
    ),
    "dispatch_distance_guarded_v1": DispatchStrategy(
        id="dispatch_distance_guarded_v1",
        label="Distance-guarded dispatch",
        store_floor_bias=1,
        retrieve_floor_bias=0,
        charge_reserve_slot_threshold=2,
        charge_reserve_slots=1,
    ),
}


def dispatch_strategy_for_id(strategy_id: str) -> DispatchStrategy:
    return DISPATCH_STRATEGIES.get(strategy_id, DISPATCH_STRATEGIES["dispatch_balanced_v1"])


class WorkloadManager:
    service_id = "workload_manager_v1"

    def snapshot(self, simulation: WarehouseSimulation) -> WorkloadSnapshot:
        return WorkloadSnapshot(
            current_tick=simulation.current_tick,
            inflight_tasks=simulation._inflight_task_count(),
            pending_tasks=sum(1 for task in simulation.tasks if task.status == "PENDING"),
            dispatchable_robots=sum(1 for robot in simulation.robots if simulation._robot_dispatchable(robot)),
            low_battery_idle_robots=sum(
                1 for robot in simulation.robots if not robot.task_id and robot.health_status == "low_battery"
            ),
            storage_backlog=len(simulation.stow_ready_queue) + len(simulation.waiting_inbound),
            outbound_backlog=len(simulation.waiting_outbound),
            queue_ages=simulation._queue_age_snapshot(),
            predictive_pressures=dict(simulation.predictive_flow_control.get("pressures", {})),
            policy_ids={
                "dispatch": simulation.policy_bundle.dispatch_policy_id,
                "traffic": simulation.policy_bundle.traffic_policy_id,
                "slotting": simulation.policy_bundle.slotting_policy_id,
                "stationScheduling": simulation.policy_bundle.station_scheduling_policy_id,
            },
        )


class Dispatcher:
    service_id = "dispatcher_v1"

    def strategy_id(self, simulation: WarehouseSimulation) -> str:
        return dispatch_strategy_for_id(simulation.policy_bundle.dispatch_policy_id).id

    def dispatch(self, simulation: WarehouseSimulation, workload: WorkloadSnapshot) -> DispatchDecision:
        assigned_before = simulation._inflight_task_count()
        simulation._assign_pending_tasks()
        assigned_after = simulation._inflight_task_count()
        return DispatchDecision(
            strategy_id=self.strategy_id(simulation),
            assigned_before=assigned_before,
            assigned_after=assigned_after,
        )


class FleetDispatchService:
    service_id = "fleet_dispatch_v1"

    def __init__(
        self,
        *,
        workload_manager: WorkloadManager | None = None,
        dispatcher: Dispatcher | None = None,
        charge_manager: Any = None,
        recovery_manager: Any = None,
    ) -> None:
        from backend.orchestration.charging import ChargeManager
        from backend.orchestration.recovery import RecoveryManager
        self.workload_manager = workload_manager or WorkloadManager()
        self.dispatcher = dispatcher or Dispatcher()
        self.charge_manager = charge_manager or ChargeManager()
        self.recovery_manager = recovery_manager or RecoveryManager()

    def dispatch(self, simulation: WarehouseSimulation) -> None:
        workload = self.workload_manager.snapshot(simulation)
        self.dispatcher.dispatch(simulation, workload)
        self.charge_manager.dispatch(simulation, workload)
        self.recovery_manager.reconcile(simulation, workload)
