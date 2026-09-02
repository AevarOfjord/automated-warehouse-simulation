from __future__ import annotations

import time
from typing import Any

from backend.simulation.engine import WarehouseSimulation


def _goal_cell_for_robot(simulation: WarehouseSimulation, robot: Any) -> dict[str, int] | None:
    task = simulation._get_task(robot.task_id)
    return simulation._robot_goal_snapshot(robot, task)


def build_orchestration_snapshot(simulation: WarehouseSimulation) -> dict[str, Any]:
    traffic_summary = simulation._traffic_summary_snapshot()
    control_summary = simulation.control_system.control_summary_snapshot()

    robots = []
    for robot in simulation.robots:
        robots.append(
            {
                "id": robot.id,
                "state": robot.state,
                "cell": dict(robot.cell),
                "homeCell": dict(robot.home_cell),
                "assignedTaskId": robot.task_id or None,
                "goalCell": _goal_cell_for_robot(simulation, robot),
                "chargingTargetCell": dict(robot.charging_assignment) if robot.charging_assignment else None,
                "batteryLevelPercent": round(robot.battery_level, 1),
                "batteryStatus": robot.battery_status,
                "healthStatus": robot.health_status,
                "blockedTicks": robot.blocked_ticks,
                "blockageReason": robot.last_blockage_reason,
                "carryingPackageId": robot.carrying_package_id or None,
                "dispatchRole": robot.dispatch_role,
                "controlMode": getattr(robot, "control_mode", "wcs"),
                "corridorId": (
                    simulation._corridor_manager().corridor_at(robot.cell).id
                    if simulation._corridor_manager().corridor_at(robot.cell)
                    else None
                ),
            }
        )

    tasks = []
    for task in simulation.tasks:
        tasks.append(
            {
                "id": task.id,
                "type": task.type,
                "itemType": task.item_type,
                "status": task.status,
                "assignedRobotId": task.assigned_robot_id if task.assigned_robot_id >= 0 else None,
                "packageId": task.package_id or None,
                "orderId": task.order_id or None,
                "pickupCell": dict(task.pickup_cell) if task.pickup_cell else None,
                "depositCell": dict(task.deposit_cell) if task.deposit_cell else None,
            }
        )

    stations = []
    for station in simulation.stations:
        worker = simulation._station_worker(station)
        stations.append(
            {
                "id": station.id,
                "type": station.type,
                "queueDepth": len(station.queue_ids),
                "activeWorkId": station.active_work_id or None,
                "assignedWorkerId": worker.id if worker is not None else None,
                "laborState": worker.state if worker is not None else "unassigned",
                "queueBlockedByWorker": station.shared_area_blocked,
            }
        )

    charge_slots = []
    occupancy_by_home = {tuple((robot.home_cell["col"], robot.home_cell["row"])): robot.id for robot in simulation.robots}
    queue_cells = simulation.warehouse.get("chargingArea", {}).get("queueCells", [])
    queue_cell_by_row = {cell["row"]: dict(cell) for cell in queue_cells}
    for robot in simulation.robots:
        home = dict(robot.home_cell)
        charge_slots.append(
            {
                "cell": home,
                "dedicatedRobotId": robot.id,
                "occupiedByRobotId": occupancy_by_home.get((home["col"], home["row"])),
                "queueCell": queue_cell_by_row.get(home["row"]),
            }
        )

    return {
        "snapshotId": simulation.snapshot_counter,
        "generatedAtMs": int(time.monotonic_ns() // 1_000_000),
        "currentTick": simulation.current_tick,
        "simulationSeconds": round(simulation.current_tick / 10, 1),
        "backlog": {
            "inboundQueue": len(simulation.inbound_queue),
            "stowQueue": len(simulation.stow_queue),
            "stowReady": len(simulation.stow_ready_queue),
            "waitingInbound": len(simulation.waiting_inbound),
            "outboundQueue": len(simulation.outbound_queue),
            "waitingOutbound": len(simulation.waiting_outbound),
            "outboundPlacement": sum(1 for package_id in simulation.outbound_placement_slots if package_id),
            "outboundConveyor": sum(1 for package_id in simulation.outbound_conveyor_slots if package_id),
            "shippingReady": len(simulation.shipping_ready_queue),
        },
        "robots": robots,
        "tasks": tasks,
        "stations": stations,
        "chargeSlots": charge_slots,
        "traffic": {
            "blockedMoves": traffic_summary["blockedMoves"],
            "waitTicks": traffic_summary["waitTicks"],
            "routeChurn": traffic_summary["routeChurn"],
            "activeChokeReservations": traffic_summary["activeChokeReservations"],
            "congestionHotspots": list(traffic_summary["congestionHotspots"]),
            "corridors": list(traffic_summary.get("corridors", [])),
        },
        "policies": {
            "scenarioId": control_summary["currentScenarioId"],
            "policyId": control_summary["currentPolicyId"],
            "dispatchStrategyId": control_summary["dispatcherStrategyId"],
            "trafficStrategyId": control_summary["trafficStrategyId"],
            "plannerStrategyId": control_summary["plannerStrategyId"],
            "chargeStrategyId": control_summary["chargeStrategyId"],
            "recoveryManagerService": control_summary["recoveryManagerService"],
        },
    }
