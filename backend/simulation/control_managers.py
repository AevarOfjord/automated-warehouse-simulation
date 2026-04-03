from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, TYPE_CHECKING

from .planner import PlannerConfig, PlannerFacade

if TYPE_CHECKING:
    from .engine import WarehouseSimulation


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
class ChargeDecision:
    strategy_id: str
    charge_targets_before: int
    charge_targets_after: int


@dataclass(frozen=True)
class RecoveryDecision:
    service_id: str
    blocked_robot_count: int
    evacuation_applied: bool
    parking_applied: bool


@dataclass(frozen=True)
class DispatchStrategy:
    id: str
    label: str
    store_floor_bias: int = 0
    retrieve_floor_bias: int = 0
    charge_reserve_slot_threshold: int = 2
    charge_reserve_slots: int = 1


@dataclass(frozen=True)
class TrafficStrategy:
    id: str
    label: str
    planner_strategy_id: str
    planner_window: int
    commit_horizon: int
    segment_reservation_horizon: int
    choke_cell_reservation_horizon: int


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


TRAFFIC_STRATEGIES: dict[str, TrafficStrategy] = {
    "traffic_balanced_v1": TrafficStrategy(
        id="traffic_balanced_v1",
        label="Balanced traffic",
        planner_strategy_id="planner_hierarchical_balanced_v1",
        planner_window=120,
        commit_horizon=12,
        segment_reservation_horizon=6,
        choke_cell_reservation_horizon=4,
    ),
    "traffic_throughput_v1": TrafficStrategy(
        id="traffic_throughput_v1",
        label="Throughput traffic",
        planner_strategy_id="planner_hierarchical_throughput_v1",
        planner_window=96,
        commit_horizon=10,
        segment_reservation_horizon=7,
        choke_cell_reservation_horizon=5,
    ),
    "traffic_conservative_v1": TrafficStrategy(
        id="traffic_conservative_v1",
        label="Conservative traffic",
        planner_strategy_id="planner_hierarchical_conservative_v1",
        planner_window=140,
        commit_horizon=14,
        segment_reservation_horizon=8,
        choke_cell_reservation_horizon=6,
    ),
}


def dispatch_strategy_for_id(strategy_id: str) -> DispatchStrategy:
    return DISPATCH_STRATEGIES.get(strategy_id, DISPATCH_STRATEGIES["dispatch_balanced_v1"])


def traffic_strategy_for_id(strategy_id: str) -> TrafficStrategy:
    return TRAFFIC_STRATEGIES.get(strategy_id, TRAFFIC_STRATEGIES["traffic_balanced_v1"])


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


class ChargeManager:
    service_id = "charge_manager_v1"
    strategy_id = "charge_manager_balanced_v1"

    def dispatch(self, simulation: WarehouseSimulation, workload: WorkloadSnapshot) -> ChargeDecision:
        charge_targets_before = sum(
            1 for robot in simulation.robots if robot.state in {"TO_CHARGE", "CHARGING"}
        )
        simulation._dispatch_charging_and_maintenance()
        charge_targets_after = sum(
            1 for robot in simulation.robots if robot.state in {"TO_CHARGE", "CHARGING"}
        )
        return ChargeDecision(
            strategy_id=self.strategy_id,
            charge_targets_before=charge_targets_before,
            charge_targets_after=charge_targets_after,
        )


class RecoveryManager:
    service_id = "recovery_manager_v1"

    def reconcile(self, simulation: WarehouseSimulation, workload: WorkloadSnapshot) -> RecoveryDecision:
        blocked_before = sum(1 for robot in simulation.robots if robot.blocked_ticks > 0)
        had_pending_work = simulation._has_pending_robot_work()
        simulation._evacuate_idle_hotspot_robots()
        simulation._park_idle_robots()
        return RecoveryDecision(
            service_id=self.service_id,
            blocked_robot_count=blocked_before,
            evacuation_applied=had_pending_work,
            parking_applied=not had_pending_work,
        )


class PlannerManager:
    service_id = "planner_manager_v1"

    def strategy(self, simulation: WarehouseSimulation) -> TrafficStrategy:
        return traffic_strategy_for_id(simulation.policy_bundle.traffic_policy_id)

    def build_planner(self, simulation: WarehouseSimulation) -> PlannerFacade:
        strategy = self.strategy(simulation)
        return PlannerFacade(
            config=PlannerConfig(
                planning_window=strategy.planner_window,
                commit_horizon=strategy.commit_horizon,
            ),
            strategy_id=strategy.planner_strategy_id,
        )

    def strategy_metadata(self, simulation: WarehouseSimulation) -> dict[str, Any]:
        strategy = self.strategy(simulation)
        return {
            "trafficStrategyId": strategy.id,
            "plannerStrategyId": strategy.planner_strategy_id,
            "segmentReservationHorizon": strategy.segment_reservation_horizon,
            "chokeCellReservationHorizon": strategy.choke_cell_reservation_horizon,
        }
