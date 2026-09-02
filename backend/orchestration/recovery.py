from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from backend.orchestration.dispatch import WorkloadSnapshot

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


@dataclass(frozen=True)
class RecoveryDecision:
    service_id: str
    blocked_robot_count: int
    evacuation_applied: bool
    parking_applied: bool


class RecoveryManager:
    service_id = "recovery_manager_v1"

    def reconcile(self, simulation: WarehouseSimulation, workload: WorkloadSnapshot) -> RecoveryDecision:
        blocked_before = sum(1 for robot in simulation.robots if robot.blocked_ticks > 0)
        had_pending_work = simulation._has_pending_robot_work()
        simulation.control_system.traffic_management_service.corridor_manager.enforce(simulation)
        simulation._evacuate_idle_hotspot_robots()
        simulation._park_idle_robots()
        return RecoveryDecision(
            service_id=self.service_id,
            blocked_robot_count=blocked_before,
            evacuation_applied=had_pending_work,
            parking_applied=not had_pending_work,
        )
