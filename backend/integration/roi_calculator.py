from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from backend.integration.facility_config import FacilityConfig
from backend.integration.robot_recommender import AMR_ANNUAL_TCO_USD, AMR_UNIT_CAPEX_USD


TICK_RATE = 10  # ticks per simulated second


class RoiProjectionModel(BaseModel):
    ordersPerHourManual: float
    ordersPerHourAutomated: float
    throughputGainPercent: float
    annualLaborSavingsUsd: float
    annualThroughputGainOrders: float
    costPerOrderManual: float
    costPerOrderAutomated: float
    paybackMonths: float
    onTimeRateManual: float
    onTimeRateAutomated: float


def _orders_per_hour(report: dict[str, Any]) -> float:
    """Derive orders/hr from a studio benchmark report."""
    # Try the per-stage throughput dict first (shipped = outbound completed/hr)
    throughput = report["summary"].get("workflowThroughputPerHour", {})
    if isinstance(throughput, dict) and throughput.get("shipped", 0.0) > 0:
        return throughput["shipped"]
    # Fall back to deriving from completed count over measured ticks
    measured_ticks = report["simulation"].get("measuredTicks", 0)
    if measured_ticks <= 0:
        return 0.0
    completed = report["summary"].get("outboundCompleted", 0)
    simulated_hours = measured_ticks / (TICK_RATE * 3600)
    return completed / max(simulated_hours, 1e-9)


def compute_roi(
    manual_report: dict[str, Any],
    automated_report: dict[str, Any],
    facility: FacilityConfig,
    robot_count: int,
) -> RoiProjectionModel:
    """Compute the before/after ROI comparison for the Studio results page."""
    orders_manual = _orders_per_hour(manual_report)
    orders_automated = _orders_per_hour(automated_report)

    # Clamp to avoid divide-by-zero; automated should always be ≥ manual
    if orders_manual <= 0:
        orders_manual = max(1.0, orders_automated * 0.25)

    throughput_gain_pct = ((orders_automated - orders_manual) / orders_manual) * 100

    # ── Labor savings ─────────────────────────────────────────────────────────
    # Workers displaced = (pickers + receivers – 1 supervisor that stays)
    manual_worker_count = facility.picker_count + facility.receiver_count + facility.packer_count
    automated_worker_count = max(1, round(manual_worker_count * 0.30))  # ~70% labor reduction
    displaced = manual_worker_count - automated_worker_count
    hours_per_year = facility.operating_hours_per_day * facility.days_per_year
    annual_labor_savings = displaced * facility.labor_cost_per_hour_usd * hours_per_year

    # ── Annual throughput gain ────────────────────────────────────────────────
    annual_extra_orders = (orders_automated - orders_manual) * hours_per_year

    # ── Cost per order ────────────────────────────────────────────────────────
    # Manual: labor cost spread over orders
    manual_labor_cost_per_hour = manual_worker_count * facility.labor_cost_per_hour_usd
    cost_per_order_manual = manual_labor_cost_per_hour / max(orders_manual, 1e-6)

    # Automated: robot TCO + remaining labor, spread over orders
    annual_robot_cost = robot_count * AMR_ANNUAL_TCO_USD
    automated_labor_cost_per_hour = automated_worker_count * facility.labor_cost_per_hour_usd
    annual_automated_total_cost = annual_robot_cost + automated_labor_cost_per_hour * hours_per_year
    annual_automated_orders = orders_automated * hours_per_year
    cost_per_order_automated = annual_automated_total_cost / max(annual_automated_orders, 1)

    # ── Payback ───────────────────────────────────────────────────────────────
    fleet_capex = robot_count * AMR_UNIT_CAPEX_USD
    monthly_savings = annual_labor_savings / 12
    payback_months = fleet_capex / max(monthly_savings, 1.0)

    return RoiProjectionModel(
        ordersPerHourManual=round(orders_manual, 2),
        ordersPerHourAutomated=round(orders_automated, 2),
        throughputGainPercent=round(throughput_gain_pct, 1),
        annualLaborSavingsUsd=round(annual_labor_savings, 2),
        annualThroughputGainOrders=round(annual_extra_orders, 0),
        costPerOrderManual=round(cost_per_order_manual, 2),
        costPerOrderAutomated=round(cost_per_order_automated, 2),
        paybackMonths=round(payback_months, 1),
        onTimeRateManual=round(manual_report["summary"].get("onTimeCompletionRate", 0.0) * 100, 1),
        onTimeRateAutomated=round(automated_report["summary"].get("onTimeCompletionRate", 0.0) * 100, 1),
    )
