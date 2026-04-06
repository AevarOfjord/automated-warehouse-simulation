from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from backend.orchestration.dispatch import WorkloadSnapshot

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


@dataclass(frozen=True)
class ChargeDecision:
    strategy_id: str
    charge_targets_before: int
    charge_targets_after: int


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
