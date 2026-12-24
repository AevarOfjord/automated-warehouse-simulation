from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Optional

logger = logging.getLogger(__name__)

from backend.orchestration.dispatch import (
    FleetDispatchService,
    WorkloadManager,
    Dispatcher,
    dispatch_strategy_for_id,
)
from backend.orchestration.traffic import (
    TrafficManagementService,
    PlannerManager,
    traffic_strategy_for_id,
)
from backend.orchestration.charging import ChargeManager
from backend.orchestration.recovery import RecoveryManager
from backend.orchestration.task_intake import (
    InventoryTruthService,
    TaskGenerationService,
    PredictiveFlowControlService,
    PredictiveFlowControlState,
)
from backend.orchestration.stations import (
    StationSchedulingService,
    ExceptionHandlingService,
)

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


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
        logger.info("WarehouseControlSystem attached to simulation")

    def reset_state(self) -> None:
        simulation = self._require_simulation()
        dispatch_strategy = dispatch_strategy_for_id(simulation.policy_bundle.dispatch_policy_id)
        traffic_strategy = traffic_strategy_for_id(simulation.policy_bundle.traffic_policy_id)
        logger.info("Control system reset – dispatch=%s traffic=%s", dispatch_strategy.id, traffic_strategy.id)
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
        self.traffic_management_service.corridor_manager.rebuild(simulation)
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
            "corridorManagerService": self.traffic_management_service.corridor_manager.service_id,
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
            "currentFleetSize": simulation.fleet_size,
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
            "decisionLog": list(simulation.decision_log),
            "openExceptions": open_exceptions,
            "resolvedExceptions": resolved_exceptions,
        }

    def _require_simulation(self) -> WarehouseSimulation:
        if self.simulation is None:
            logger.error("WarehouseControlSystem method called before attach()")
            raise RuntimeError("WarehouseControlSystem is not attached to a simulation")
        return self.simulation
