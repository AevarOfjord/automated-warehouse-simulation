"""Studio ROI analysis routes."""

from __future__ import annotations

import hashlib
import logging
import math

from fastapi import APIRouter, HTTPException

from backend.analytics.benchmarking import benchmark_studio_run
from backend.api.state import _analysis_cache
from backend.domain.models import StudioAnalysisResponse
from backend.integration.robot_recommender import RobotRecommendationResponse, recommend_robots
from backend.integration.roi_calculator import compute_roi
from backend.integration.schedule_input import CustomerInput

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/studio", tags=["studio"])


def _cache_key(customer_input: CustomerInput) -> str:
    return hashlib.md5(customer_input.model_dump_json().encode()).hexdigest()


def _run_studio_analysis(customer_input: CustomerInput) -> StudioAnalysisResponse:
    session_id = customer_input.resolved_session_id()
    facility = customer_input.facility

    manual_report = benchmark_studio_run(customer_input=customer_input, manual_mode=True)
    automated_report = benchmark_studio_run(customer_input=customer_input, manual_mode=False)

    recommendation = recommend_robots(manual_report, facility)
    roi = compute_roi(manual_report, automated_report, facility, recommendation.recommendedRobotCount)

    def _avg_dock_utilization(report: dict) -> float:
        util = report["summary"]["dockUtilization"]
        if isinstance(util, dict) and util:
            return sum(util.values()) / len(util)
        return 0.0

    comparisons = [
        ("ordersPerHour", roi.ordersPerHourManual, roi.ordersPerHourAutomated),
        ("onTimeRate", roi.onTimeRateManual, roi.onTimeRateAutomated),
        ("costPerOrder", roi.costPerOrderManual, roi.costPerOrderAutomated),
        (
            "workerBottleneckTicks",
            manual_report["summary"]["workerBottleneckTicks"],
            automated_report["summary"]["workerBottleneckTicks"],
        ),
        (
            "dockUtilizationAvg",
            _avg_dock_utilization(manual_report),
            _avg_dock_utilization(automated_report),
        ),
    ]

    return StudioAnalysisResponse(
        sessionId=session_id,
        facilityConfig=facility.model_dump(),
        scheduleInput=customer_input.schedule.model_dump(),
        recommendedRobots=recommendation.model_dump(),
        manualReport=manual_report,
        automatedReport=automated_report,
        roiProjection=roi.model_dump(),
        comparisonDeltas=[
            {
                "metric": metric,
                "manual": round(float(manual), 3),
                "automated": round(float(auto), 3),
                "delta": round(float(auto) - float(manual), 3),
            }
            for metric, manual, auto in comparisons
        ],
    )


@router.post("/validate")
def studio_validate(body: CustomerInput) -> dict:
    """Lightweight pre-flight check before a full analysis run."""
    facility = body.facility
    warnings: list[str] = []

    if facility.rack_count < 5:
        warnings.append("rack_count < 5 — throughput may be very low")
    if body.schedule.total_inbound_trucks() == 0:
        warnings.append("No inbound trucks scheduled — nothing to receive")
    if body.schedule.total_outbound_orders() == 0:
        warnings.append("No outbound orders scheduled — nothing to ship")

    avg_travel_ft = facility.grid_width * facility.cell_size_ft * 0.4
    cycle_seconds = (avg_travel_ft / 150) * 60 * 2 + 40
    tasks_per_robot_per_hour = 3600 / cycle_seconds * 0.75
    raw_count = math.ceil((body.schedule.total_outbound_orders() * 3) / max(tasks_per_robot_per_hour, 1))
    estimated_robot_count = max(3, min(50, math.ceil(raw_count * 1.20)))

    return {
        "valid": len(warnings) == 0,
        "warnings": warnings,
        "estimatedRobotCount": estimated_robot_count,
        "gridDims": {"width": facility.grid_width, "height": facility.grid_height},
    }


@router.post("/analyze", response_model=StudioAnalysisResponse)
def studio_analyze(body: CustomerInput) -> StudioAnalysisResponse:
    """Run manual baseline + automated benchmark and return the full ROI comparison."""
    key = _cache_key(body)
    if key in _analysis_cache:
        logger.info("Studio analyze – cache hit for session %s", body.resolved_session_id())
        return _analysis_cache[key]
    logger.info("Studio analyze – running full benchmark for session %s", body.resolved_session_id())
    result = _run_studio_analysis(body)
    _analysis_cache[key] = result
    logger.info("Studio analyze – complete for session %s", result.sessionId)
    return result


@router.get("/session/{session_id}")
def studio_session(session_id: str) -> dict:
    """Retrieve a cached analysis result by session ID."""
    for cached in _analysis_cache.values():
        if cached.sessionId == session_id:
            return {"status": "ready", **cached.model_dump()}
    raise HTTPException(status_code=404, detail={"status": "not_found"})


@router.post("/recommend", response_model=RobotRecommendationResponse)
def studio_recommend(body: CustomerInput) -> RobotRecommendationResponse:
    """Fast robot recommendation without running a full simulation."""
    manual_report = benchmark_studio_run(customer_input=body, manual_mode=True)
    return recommend_robots(manual_report, body.facility)
