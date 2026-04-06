from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel

from backend.integration.facility_config import FacilityConfig


# Industry-standard AMR cost estimates
AMR_UNIT_CAPEX_USD = 35_000
AMR_ANNUAL_TCO_USD = 12_000   # total cost of ownership per robot per year (maintenance, licensing)
CHARGER_UNIT_CAPEX_USD = 8_000
TASKS_PER_ROBOT_HOUR_CAPACITY_FACTOR = 0.75  # effective utilization cap


class RobotRecommendationResponse(BaseModel):
    recommendedRobotCount: int
    robotType: str
    chargerCount: int
    estimatedFleetCapexUsd: float
    targetUtilizationPercent: float
    conveyorRecommendations: list[str]
    reasoning: list[str]


def recommend_robots(
    manual_report: dict[str, Any],
    facility: FacilityConfig,
) -> RobotRecommendationResponse:
    """Estimate the robot fleet needed to replace manual labor throughput.

    Uses a task-demand / robot-capacity model with a 20% buffer and industry
    cost figures.  Designed to be called after a manual baseline benchmark run.
    """
    # ── Task demand rate ──────────────────────────────────────────────────────
    # workflowThroughputPerHour from the manual baseline gives us how many
    # packages were processed per simulated hour.  We use this as the demand
    # the robot fleet must match.
    throughput_dict = manual_report["summary"].get("workflowThroughputPerHour", {})
    if isinstance(throughput_dict, dict):
        throughput_per_hour = throughput_dict.get("shipped", 0.0)
    else:
        throughput_per_hour = float(throughput_dict)
    if throughput_per_hour <= 0:
        # Fall back to an estimate from outboundCompleted over simulated time
        ticks = manual_report["simulation"].get("measuredTicks", 1)
        completed = manual_report["summary"].get("outboundCompleted", 0)
        simulated_hours = ticks / (10 * 3600)  # TICK_RATE=10
        throughput_per_hour = completed / max(simulated_hours, 1e-6)

    # ── Robot capacity per hour ───────────────────────────────────────────────
    # Avg round-trip distance: 40% of grid width in cells (empirical)
    avg_travel_ft = facility.grid_width * facility.cell_size_ft * 0.4
    # AMR speed ≈ 150 ft/min, service (pick/deposit) ≈ 20 seconds each end
    cycle_seconds = (avg_travel_ft / 150) * 60 * 2 + 40
    tasks_per_robot_per_hour = 3600 / cycle_seconds * TASKS_PER_ROBOT_HOUR_CAPACITY_FACTOR

    # ── Fleet size ────────────────────────────────────────────────────────────
    raw_count = math.ceil(throughput_per_hour / max(tasks_per_robot_per_hour, 1))
    # +20% headroom buffer, clamped 3–50
    robot_count = max(3, min(50, math.ceil(raw_count * 1.20)))

    # ── Chargers (1 per 3 robots, minimum 1) ─────────────────────────────────
    charger_count = max(1, math.ceil(robot_count / 3))

    # ── CAPEX ─────────────────────────────────────────────────────────────────
    fleet_capex = robot_count * AMR_UNIT_CAPEX_USD + charger_count * CHARGER_UNIT_CAPEX_USD

    utilization_pct = min(95.0, round((raw_count / robot_count) * 100, 1))

    # ── Conveyor recommendations ──────────────────────────────────────────────
    conveyor_recs: list[str] = []
    if facility.receiving_dock_count >= 2:
        conveyor_recs.append("Straight inbound conveyor from receiving docks to sortation bin area")
    if facility.shipping_dock_count >= 2:
        conveyor_recs.append("Outbound loop conveyor connecting pick area to all shipping docks")
    if not conveyor_recs:
        conveyor_recs.append("Point-to-point conveyor spur connecting receiving to AMR handoff zone")

    # ── Reasoning ────────────────────────────────────────────────────────────
    reasoning = [
        f"Manual baseline throughput: {throughput_per_hour:.1f} tasks/hr",
        f"AMR cycle capacity: {tasks_per_robot_per_hour:.1f} tasks/hr per robot "
        f"(avg travel {avg_travel_ft:.0f} ft, cycle {cycle_seconds:.0f}s)",
        f"Raw fleet requirement: {raw_count} robots → +20% buffer → {robot_count} robots",
        f"Fleet capex: {robot_count} × $35k AMRs + {charger_count} × $8k chargers = ${fleet_capex:,.0f}",
    ]

    return RobotRecommendationResponse(
        recommendedRobotCount=robot_count,
        robotType="AMR – 50 kg payload, 150 ft/min",
        chargerCount=charger_count,
        estimatedFleetCapexUsd=fleet_capex,
        targetUtilizationPercent=utilization_pct,
        conveyorRecommendations=conveyor_recs,
        reasoning=reasoning,
    )
