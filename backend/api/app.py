from __future__ import annotations

import asyncio
import hashlib
import logging
import os
from contextlib import asynccontextmanager
from contextlib import suppress
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

from backend.analytics.benchmarking import benchmark_simulation, benchmark_studio_run
from backend.analytics.experiments import generate_run_artifact
from backend.domain.models import (
    DashboardResponse,
    ExperimentArtifactResponse,
    FrameResponse,
    HealthResponse,
    OrchestrationSnapshotResponse,
    ScenarioCatalogResponse,
    ScenarioComparisonResponse,
    StudioAnalysisResponse,
)
from backend.integration.facility_config import FacilityConfig
from backend.integration.roi_calculator import RoiProjectionModel, compute_roi
from backend.integration.robot_recommender import RobotRecommendationResponse, recommend_robots
from backend.integration.schedule_input import CustomerInput
from backend.orchestration.snapshot import build_orchestration_snapshot
from backend.simulation.engine import WarehouseSimulation
from backend.domain.policies import policy_bundle
from backend.domain.scenarios import scenario_catalog_snapshot, scenario_profile

_analysis_cache: dict[str, StudioAnalysisResponse] = {}

_prerun_active: bool = False
_prerun_ready: bool = False
_prerun_frames: list[dict] = []

simulation = WarehouseSimulation()
_runner_task: asyncio.Task | None = None


async def _simulation_runner() -> None:
    base_tick_interval = 1 / 10
    while True:
        await asyncio.sleep(base_tick_interval)
        if not _prerun_active:
            simulation.step(1)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _runner_task
    logger.info("Warehouse backend starting up")
    if _runner_task is None or _runner_task.done():
        _runner_task = asyncio.create_task(_simulation_runner())
    try:
        yield
    finally:
        logger.info("Warehouse backend shutting down")
        if _runner_task is not None:
            _runner_task.cancel()
            with suppress(asyncio.CancelledError):
                await _runner_task
            _runner_task = None
        simulation.close()


app = FastAPI(title="Automated Warehouse Backend", version="0.1.0", lifespan=lifespan)
_default_origins = ",".join([
    "http://localhost:5173",
    "http://localhost:5174",
    "http://localhost:5175",
    "http://localhost:4173",
    "http://localhost:4174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://127.0.0.1:5175",
    "http://127.0.0.1:4173",
    "http://127.0.0.1:4174",
])
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", _default_origins).split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=2000)


@app.get("/health", response_model=HealthResponse)
def health() -> dict:
    return simulation.health_snapshot()


@app.get("/frame", response_model=FrameResponse)
def frame(step: int = Query(default=0, ge=0, le=100)) -> dict:
    return simulation.frame_snapshot()


@app.get("/dashboard", response_model=DashboardResponse)
def dashboard() -> dict:
    return simulation.dashboard_snapshot()


@app.get("/orchestration/snapshot", response_model=OrchestrationSnapshotResponse)
def orchestration_snapshot() -> dict:
    return build_orchestration_snapshot(simulation)


@app.get("/reset", response_model=FrameResponse)
def reset(
    seed: Optional[int] = Query(default=None, ge=1, le=1_000_000),
    scenario: Optional[str] = Query(default=None),
    policy: Optional[str] = Query(default=None),
) -> dict:
    resolved_seed = seed or simulation.seed
    resolved_scenario = scenario or simulation.scenario_id
    resolved_policy = policy or simulation.policy_id
    logger.info("Reset requested – seed=%s scenario=%s policy=%s", resolved_seed, resolved_scenario, resolved_policy)
    simulation.reset(seed=resolved_seed, scenario_id=resolved_scenario, policy_id=resolved_policy)
    return simulation.frame_snapshot()


@app.get("/pause", response_model=FrameResponse)
def pause() -> dict:
    logger.info("Simulation paused")
    simulation.pause()
    return simulation.frame_snapshot()


@app.get("/resume", response_model=FrameResponse)
def resume() -> dict:
    logger.info("Simulation resumed")
    simulation.resume()
    return simulation.frame_snapshot()


@app.get("/speed", response_model=FrameResponse)
def speed(value: float = Query(default=1.0, ge=0.5, le=20.0)) -> dict:
    logger.info("Speed set to %.1fx", value)
    simulation.set_speed(value)
    return simulation.frame_snapshot()


@app.get("/policy", response_model=FrameResponse)
def policy(value: str = Query(default="balanced")) -> dict:
    logger.info("Policy changed to '%s'", value)
    simulation.set_policy(value)
    return simulation.frame_snapshot()


@app.get("/scenarios", response_model=ScenarioCatalogResponse)
def scenarios() -> dict:
    return scenario_catalog_snapshot()


@app.get("/compare", response_model=ScenarioComparisonResponse)
def compare(
    scenario: str = Query(default="normal_day"),
    seed: int = Query(default=1337, ge=1, le=1_000_000),
    baseline_policy: str = Query(default="balanced"),
    candidate_policy: str = Query(default="throughput"),
) -> dict:
    scenario_id = scenario_profile(scenario).id
    baseline_id = policy_bundle(baseline_policy).id
    candidate_id = policy_bundle(candidate_policy).id
    logger.info("Compare started – scenario=%s seed=%s baseline=%s candidate=%s", scenario_id, seed, baseline_id, candidate_id)
    baseline = benchmark_simulation(seed=seed, scenario_id=scenario_id, policy_id=baseline_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2)
    candidate = benchmark_simulation(seed=seed, scenario_id=scenario_id, policy_id=candidate_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2)
    logger.info("Compare finished – scenario=%s seed=%s", scenario_id, seed)

    comparisons = [
        ("ticksPerSecond", baseline["simulation"]["ticksPerSecond"], candidate["simulation"]["ticksPerSecond"]),
        ("planningAverageMs", baseline["planning"]["averageMs"], candidate["planning"]["averageMs"]),
        ("outboundCompleted", baseline["summary"]["outboundCompleted"], candidate["summary"]["outboundCompleted"]),
        ("onTimeCompletionRate", baseline["summary"]["onTimeCompletionRate"], candidate["summary"]["onTimeCompletionRate"]),
        ("manualExceptionsHandled", baseline["summary"]["manualExceptionsHandled"], candidate["summary"]["manualExceptionsHandled"]),
        ("workerBottleneckTicks", baseline["summary"]["workerBottleneckTicks"], candidate["summary"]["workerBottleneckTicks"]),
    ]

    return {
        "scenarioId": scenario_id,
        "seed": seed,
        "baselinePolicyId": baseline_id,
        "candidatePolicyId": candidate_id,
        "baselineReport": baseline,
        "candidateReport": candidate,
        "deltas": [
            {
                "metric": metric,
                "baseline": round(float(base), 3),
                "candidate": round(float(comp), 3),
                "delta": round(float(comp) - float(base), 3),
            }
            for metric, base, comp in comparisons
        ],
    }


@app.get("/experiment", response_model=ExperimentArtifactResponse)
def experiment(
    scenario: str = Query(default="normal_day"),
    policy: str = Query(default="balanced"),
    seed: int = Query(default=1337, ge=1, le=1_000_000),
    warmup: int = Query(default=50, ge=0, le=10_000),
    steps: int = Query(default=200, ge=1, le=20_000),
    ticks_per_step: int = Query(default=1, ge=1, le=100),
) -> dict:
    scenario_id = scenario_profile(scenario).id
    policy_id = policy_bundle(policy).id
    logger.info("Experiment started – scenario=%s policy=%s seed=%s warmup=%s steps=%s", scenario_id, policy_id, seed, warmup, steps)
    return generate_run_artifact(
        seed=seed,
        scenario_id=scenario_id,
        policy_id=policy_id,
        warmup_ticks=warmup,
        measured_steps=steps,
        ticks_per_step=ticks_per_step,
    )


# ── Studio endpoints ──────────────────────────────────────────────────────────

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
        ("workerBottleneckTicks",
         manual_report["summary"]["workerBottleneckTicks"],
         automated_report["summary"]["workerBottleneckTicks"]),
        ("dockUtilizationAvg",
         _avg_dock_utilization(manual_report),
         _avg_dock_utilization(automated_report)),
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


@app.post("/studio/validate")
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

    # Quick robot estimate
    avg_travel_ft = facility.grid_width * facility.cell_size_ft * 0.4
    cycle_seconds = (avg_travel_ft / 150) * 60 * 2 + 40
    tasks_per_robot_per_hour = 3600 / cycle_seconds * 0.75
    import math
    raw_count = math.ceil(
        (body.schedule.total_outbound_orders() * 3) / max(tasks_per_robot_per_hour, 1)
    )
    estimated_robot_count = max(3, min(50, math.ceil(raw_count * 1.20)))

    return {
        "valid": len(warnings) == 0,
        "warnings": warnings,
        "estimatedRobotCount": estimated_robot_count,
        "gridDims": {"width": facility.grid_width, "height": facility.grid_height},
    }


@app.post("/studio/analyze", response_model=StudioAnalysisResponse)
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


@app.get("/studio/session/{session_id}")
def studio_session(session_id: str) -> dict:
    """Retrieve a cached analysis result by session ID."""
    for cached in _analysis_cache.values():
        if cached.sessionId == session_id:
            return {"status": "ready", **cached.model_dump()}
    raise HTTPException(status_code=404, detail={"status": "not_found"})


@app.post("/studio/recommend", response_model=RobotRecommendationResponse)
def studio_recommend(body: CustomerInput) -> RobotRecommendationResponse:
    """Fast robot recommendation without running a full simulation."""
    manual_report = benchmark_studio_run(customer_input=body, manual_mode=True)
    return recommend_robots(manual_report, body.facility)


# ── Pre-run endpoints ─────────────────────────────────────────────────────────

@app.post("/prerun")
def prerun_start(
    minutes: float = Query(default=5.0, ge=0.5, le=30.0),
    scenario: Optional[str] = Query(default=None),
    seed: Optional[int] = Query(default=None, ge=1, le=1_000_000),
    policy: Optional[str] = Query(default=None),
) -> dict:
    """Run the simulation headlessly at max speed and buffer every frame.

    Blocks until complete. The live tick loop is suspended for the duration.
    Fetch results with GET /prerun/frames afterwards.
    """
    global _prerun_active, _prerun_ready, _prerun_frames
    if _prerun_active:
        raise HTTPException(status_code=409, detail="Pre-run already in progress")

    resolved_seed = seed or simulation.seed
    resolved_scenario = scenario or simulation.scenario_id
    resolved_policy = policy or simulation.policy_id
    total_ticks = int(minutes * 60 * 10)  # 10 ticks per simulated second

    _prerun_active = True
    _prerun_ready = False
    _prerun_frames = []
    logger.info("Pre-run starting – scenario=%s seed=%s policy=%s minutes=%.1f ticks=%d",
                resolved_scenario, resolved_seed, resolved_policy, minutes, total_ticks)
    try:
        simulation.reset(seed=resolved_seed, scenario_id=resolved_scenario, policy_id=resolved_policy)
        simulation.paused = True  # keep the async runner from interfering after reset
        frames: list[dict] = []
        for _ in range(total_ticks):
            simulation.step_raw()
            frames.append(simulation.frame_snapshot())
        _prerun_frames = frames
        _prerun_ready = True
        logger.info("Pre-run complete – %d frames captured", len(frames))
        return {
            "frameCount": len(frames),
            "simulatedMinutes": minutes,
            "scenarioId": resolved_scenario,
            "seed": resolved_seed,
            "policyId": resolved_policy,
        }
    finally:
        _prerun_active = False


@app.get("/prerun/frames")
def prerun_frames() -> dict:
    """Return all frames captured by the most recent POST /prerun call."""
    if not _prerun_ready:
        raise HTTPException(status_code=404, detail="No pre-run data. POST /prerun first.")
    return {"frameCount": len(_prerun_frames), "frames": _prerun_frames}
