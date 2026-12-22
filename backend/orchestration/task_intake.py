from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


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
        # waiting_outbound orders represent unfulfilled demand, not pipeline backpressure.
        # Including them here inflates outbound_forecast_gap → outbound_pressure, which then
        # delays retrieval under high demand (the opposite of what we want), so it is excluded.
        outbound_forecast_gap = max(
            0.0,
            weighted_outbound_forecast - (free_outbound_cells + robot_availability * 0.5),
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
            + len(simulation.waiting_inbound) * 0.25,
        )
        # waiting_outbound contains orders that can't be fulfilled yet (no dock/slot),
        # not packages on the conveyor. Including demand signals here causes high demand to
        # *halt* retrieval (the opposite of what we want), so outbound_pressure is limited
        # to pipeline congestion only (conveyor/placement occupancy and dock readiness).
        outbound_pressure = min(
            2.0,
            ((outbound_placement_occupancy + outbound_conveyor_occupancy) / max(1, len(simulation.outbound_placement_slots) + len(simulation.outbound_conveyor_slots))) * 1.1
            + (0.85 if checkout_to_dock_blocked else 0.0),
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
        prefer_store_tasks = storage_pressure >= max(outbound_pressure + 0.3, 1.2) or loop_pressure >= 1.0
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
        previous = {
            "hold": simulation.controller_hold_inbound,
            "release": simulation.controller_inbound_release_interval,
            "gap": simulation.controller_loop_metering_gap,
            "delay_retrieve": simulation.controller_delay_outbound_retrieval,
            "prefer_store": simulation.controller_prefer_store_tasks,
            "prefer_retrieve": simulation.controller_prefer_retrieve_tasks,
            "chain": simulation.predictive_flow_control.get("currentCriticalChain", ""),
        }
        simulation.controller_hold_inbound = hold_inbound
        simulation.controller_inbound_release_interval = inbound_release_interval
        simulation.controller_loop_metering_gap = loop_metering_gap
        simulation.controller_delay_outbound_retrieval = delay_outbound_retrieval
        simulation.controller_prefer_store_tasks = prefer_store_tasks
        simulation.controller_prefer_retrieve_tasks = prefer_retrieve_tasks
        simulation.predictive_flow_control = state.as_dict()

        changed = (
            previous["hold"] != hold_inbound
            or previous["release"] != inbound_release_interval
            or previous["gap"] != loop_metering_gap
            or previous["delay_retrieve"] != delay_outbound_retrieval
            or previous["prefer_store"] != prefer_store_tasks
            or previous["prefer_retrieve"] != prefer_retrieve_tasks
            or previous["chain"] != current_critical_chain
        )
        if changed:
            parts = [f"{current_critical_chain.replace('_', ' ')} ({critical_chain_score:.0%})"]
            if hold_inbound:
                parts.append("hold inbound")
            if prefer_store_tasks:
                parts.append("store first")
            if prefer_retrieve_tasks:
                parts.append("retrieve first")
            if delay_outbound_retrieval:
                parts.append("delay retrieval")
            if inbound_release_interval > 1:
                parts.append(f"release inbound every {inbound_release_interval} ticks")
            simulation._push_decision(
                "predictive",
                "Tightest point: " + ", ".join(parts),
                criticalChain=current_critical_chain,
                criticalChainScore=round(critical_chain_score, 2),
                holdInbound=hold_inbound,
                preferStore=prefer_store_tasks,
                preferRetrieve=prefer_retrieve_tasks,
                delayOutboundRetrieval=delay_outbound_retrieval,
                inboundReleaseInterval=inbound_release_interval,
                loopMeteringGap=loop_metering_gap,
                inboundPressure=round(inbound_pressure, 2),
                loopPressure=round(loop_pressure, 2),
                storagePressure=round(storage_pressure, 2),
                outboundPressure=round(outbound_pressure, 2),
            )
