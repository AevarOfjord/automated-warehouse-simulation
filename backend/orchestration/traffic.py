from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from backend.simulation.planner import PlannerConfig, PlannerFacade
from backend.orchestration.corridors import CorridorReservationManager

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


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


@dataclass(frozen=True)
class TrafficStrategy:
    id: str
    label: str
    planner_strategy_id: str
    planner_window: int
    commit_horizon: int
    segment_reservation_horizon: int
    choke_cell_reservation_horizon: int
    joint_planning: bool = False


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
    # The balanced numbers with the joint planner, so comparing the two shows what the planner does.
    "traffic_joint_v1": TrafficStrategy(
        id="traffic_joint_v1",
        label="Jointly planned traffic",
        planner_strategy_id="planner_conflict_based_v1",
        planner_window=120,
        commit_horizon=12,
        segment_reservation_horizon=6,
        choke_cell_reservation_horizon=4,
        joint_planning=True,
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


def traffic_strategy_for_id(strategy_id: str) -> TrafficStrategy:
    return TRAFFIC_STRATEGIES.get(strategy_id, TRAFFIC_STRATEGIES["traffic_balanced_v1"])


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
                joint=strategy.joint_planning,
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


class TrafficManagementService:
    service_id = "traffic_management_v1"

    def __init__(self, *, planner_manager: PlannerManager | None = None, corridor_manager: CorridorReservationManager | None = None) -> None:
        self.planner_manager = planner_manager or PlannerManager()
        self.corridor_manager = corridor_manager or CorridorReservationManager()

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
        self.corridor_manager.enforce(simulation)
        if simulation.needs_replan and (
            simulation.urgent_replan
            or simulation.current_tick - simulation.last_replan_tick >= simulation.replan_min_interval_ticks
        ):
            simulation._replan_all_robots()
