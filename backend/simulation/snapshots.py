"""Frame / dashboard / health snapshot builders for WarehouseSimulation.

Helpers such as `_robot_snapshot` remain on the simulation class for now;
this module owns the top-level composition so the public snapshot surface
has a clear home outside the tick-loop god class.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation

# Next-N cells for live robot paths (goalCell still carries the destination).
LIVE_PATH_CELLS = 6


def build_frame_snapshot(sim: "WarehouseSimulation") -> dict[str, Any]:
    from backend.simulation.engine import TICK_RATE

    sim._refresh_dock_modes()
    sim.snapshot_counter += 1
    return {
        "snapshotId": sim.snapshot_counter,
        "generatedAtMs": int(time.monotonic_ns() // 1_000_000),
        "currentTick": sim.current_tick,
        "simulationSeconds": round(sim.current_tick / TICK_RATE, 1),
        "dockModes": sim._dock_mode_snapshot(),
        "robots": [sim._robot_snapshot(robot, path_cells=LIVE_PATH_CELLS) for robot in sim.robots],
        "workers": [sim._worker_snapshot(worker) for worker in sim.workers],
        "inboundQueue": [sim._package_queue_item(package_id) for package_id in sim.inbound_queue],
        "inboundFlow": sim._inbound_flow_snapshot(),
        "outboundFlow": sim._outbound_flow_snapshot(),
        "stagedInbound": [
            sim._package_queue_item(package_id)
            for package_id in sim.staged_inbound
            if package_id in sim.packages
        ],
        "outboundQueue": [sim._order_queue_item(order) for order in sim.outbound_queue],
        "activeInboundTrucks": sim._active_inbound_truck_snapshot(),
        "waitingInboundTrucks": sim._waiting_inbound_truck_snapshot(),
        "outboundBacklogSummary": sim._outbound_backlog_summary_snapshot(),
        "activeShippingWaves": sim._active_shipping_wave_snapshot(),
        "dockAssignments": sim._dock_assignment_snapshot(),
        "primaryRacks": [sim._rack_occupancy_fingerprint(rack) for rack in sim.primary_racks],
        "bufferRacks": [sim._rack_occupancy_fingerprint(rack) for rack in sim.buffer_racks],
        "safetySummary": sim._safety_summary_snapshot(),
        "corridors": sim._corridor_manager().snapshot(sim, include_geometry=False),
        "arcadeHeldRobotId": next((robot.id for robot in sim.robots if getattr(robot, "control_mode", "wcs") == "arcade"), None),
    }


def build_dashboard_snapshot(sim: "WarehouseSimulation") -> dict[str, Any]:
    from backend.simulation.engine import POPULARITY, TICK_RATE
    from backend.simulation.influences import build_influences as _build_influences

    # sim.warehouse is static after reset — no deepcopy needed
    sim._refresh_dock_modes()
    sim._sync_station_queues()
    sim._update_metrics()
    return {
        "currentTick": sim.current_tick,
        "simulationSeconds": round(sim.current_tick / TICK_RATE, 1),
        "dockModes": sim._dock_mode_snapshot(),
        "warehouse": sim.warehouse,
        "primaryRacks": [sim._rack_snapshot(rack) for rack in sim.primary_racks],
        "bufferRacks": [sim._rack_snapshot(rack) for rack in sim.buffer_racks],
        "inboundQueue": [
            sim._package_queue_item(package_id)
            for package_id in sim.inbound_queue
            if package_id in sim.packages
        ],
        "inboundFlow": sim._inbound_flow_snapshot(),
        "outboundFlow": sim._outbound_flow_snapshot(),
        "stagedInbound": [
            sim._package_queue_item(package_id)
            for package_id in sim.staged_inbound
            if package_id in sim.packages
        ],
        "outboundQueue": [sim._order_queue_item(order) for order in sim.outbound_queue],
        "waitingInbound": [
            sim._package_queue_item(package_id)
            for package_id in sim.waiting_inbound
            if package_id in sim.packages
        ],
        "waitingOutbound": [sim._order_queue_item(order) for order in sim.waiting_outbound],
        "activeInboundTrucks": sim._active_inbound_truck_snapshot(),
        "waitingInboundTrucks": sim._waiting_inbound_truck_snapshot(),
        "outboundBacklogSummary": sim._outbound_backlog_summary_snapshot(),
        "activeShippingWaves": sim._active_shipping_wave_snapshot(),
        "dockAssignments": sim._dock_assignment_snapshot(),
        "stations": [sim._station_snapshot(station) for station in sim.stations],
        "workers": [sim._worker_snapshot(worker) for worker in sim.workers],
        "queueAges": sim._queue_age_snapshot(),
        "ordersSummary": sim._orders_summary_snapshot(),
        "inventoryStateSummary": sim._inventory_state_summary_snapshot(),
        "storagePolicy": sim._storage_policy_summary_snapshot(),
        "controlSummary": sim.control_system.control_summary_snapshot(),
        "analyticsSummary": sim._analytics_summary_snapshot(),
        "trafficSummary": sim._traffic_summary_snapshot(),
        "safetySummary": sim._safety_summary_snapshot(),
        "exceptionSummary": sim._exception_summary_snapshot(),
        "congestionHeatmap": sim._congestion_heatmap_snapshot(),
        "packageLocations": sim._package_location_snapshot(),
        "popularity": POPULARITY,
        "metrics": dict(sim.metrics),
        "eventLog": list(sim.event_log),
        "decisionLog": list(sim.decision_log),
        "influences": _build_influences(sim),
    }


def build_health_snapshot(sim: "WarehouseSimulation") -> dict[str, Any]:
    return {
        "status": "ok",
        "paused": sim.paused,
        "speed": sim.speed_multiplier,
        "currentTick": sim.current_tick,
    }
