"""Core simulation control and operator surface routes."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from backend.analytics.benchmarking import benchmark_simulation
from backend.analytics.experiments import generate_run_artifact
from backend.api.state import simulation
from backend.domain.models import (
    DashboardResponse,
    ExperimentArtifactResponse,
    FrameResponse,
    HealthResponse,
    OrchestrationSnapshotResponse,
    ScenarioCatalogResponse,
    RobotCommandRequest,
    ScenarioComparisonResponse,
)
from backend.domain.policies import policy_bundle
from backend.domain.scenarios import scenario_catalog_snapshot, scenario_profile
from backend.orchestration.snapshot import build_orchestration_snapshot

logger = logging.getLogger(__name__)
router = APIRouter(tags=["simulation"])


@router.get("/health", response_model=HealthResponse)
def health() -> dict:
    return simulation.health_snapshot()


@router.get("/frame", response_model=FrameResponse)
def frame(step: int = Query(default=0, ge=0, le=100)) -> dict:
    return simulation.frame_snapshot()


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard() -> dict:
    return simulation.dashboard_snapshot()


@router.get("/orchestration/snapshot", response_model=OrchestrationSnapshotResponse)
def orchestration_snapshot() -> dict:
    return build_orchestration_snapshot(simulation)


@router.get("/reset", response_model=FrameResponse)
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


@router.get("/pause", response_model=FrameResponse)
def pause() -> dict:
    logger.info("Simulation paused")
    simulation.pause()
    return simulation.frame_snapshot()


@router.get("/resume", response_model=FrameResponse)
def resume() -> dict:
    logger.info("Simulation resumed")
    simulation.resume()
    return simulation.frame_snapshot()


@router.get("/speed", response_model=FrameResponse)
def speed(value: float = Query(default=1.0, ge=0.5, le=4.0)) -> dict:
    """Interactive playback speed (0.5×–4×). Faster jumps use POST /prerun."""
    logger.info("Speed set to %.1fx", value)
    simulation.set_speed(value)
    return simulation.frame_snapshot()


@router.get("/policy", response_model=FrameResponse)
def policy(value: str = Query(default="balanced")) -> dict:
    logger.info("Policy changed to '%s'", value)
    simulation.set_policy(value)
    return simulation.frame_snapshot()


@router.get("/scenarios", response_model=ScenarioCatalogResponse)
def scenarios() -> dict:
    return scenario_catalog_snapshot()


@router.get("/compare", response_model=ScenarioComparisonResponse)
def compare(
    scenario: str = Query(default="normal_day"),
    seed: int = Query(default=1337, ge=1, le=1_000_000),
    baseline_policy: str = Query(default="balanced"),
    candidate_policy: str = Query(default="throughput"),
) -> dict:
    scenario_id = scenario_profile(scenario).id
    baseline_id = policy_bundle(baseline_policy).id
    candidate_id = policy_bundle(candidate_policy).id
    logger.info(
        "Compare started – scenario=%s seed=%s baseline=%s candidate=%s",
        scenario_id,
        seed,
        baseline_id,
        candidate_id,
    )
    baseline = benchmark_simulation(
        seed=seed, scenario_id=scenario_id, policy_id=baseline_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2
    )
    candidate = benchmark_simulation(
        seed=seed, scenario_id=scenario_id, policy_id=candidate_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2
    )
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


@router.get("/experiment", response_model=ExperimentArtifactResponse)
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
    logger.info(
        "Experiment started – scenario=%s policy=%s seed=%s warmup=%s steps=%s",
        scenario_id,
        policy_id,
        seed,
        warmup,
        steps,
    )
    return generate_run_artifact(
        seed=seed,
        scenario_id=scenario_id,
        policy_id=policy_id,
        warmup_ticks=warmup,
        measured_steps=steps,
        ticks_per_step=ticks_per_step,
    )


@router.post("/robots/{robot_id}/take", response_model=FrameResponse)
def take_robot(robot_id: int) -> dict:
    from backend.simulation.arcade import ArcadeError

    try:
        simulation.take_robot(robot_id)
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    logger.info("Arcade take R%s", robot_id)
    return simulation.frame_snapshot()


@router.post("/robots/{robot_id}/release", response_model=FrameResponse)
def release_robot(robot_id: int) -> dict:
    from backend.simulation.arcade import ArcadeError

    try:
        simulation.release_robot(robot_id)
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    logger.info("Arcade release R%s", robot_id)
    return simulation.frame_snapshot()


@router.post("/robots/{robot_id}/command", response_model=FrameResponse)
def command_robot(robot_id: int, body: RobotCommandRequest | None = None) -> dict:
    from backend.simulation.arcade import ArcadeError

    payload = body or RobotCommandRequest()
    cell = payload.cell.model_dump() if payload.cell is not None else None
    try:
        simulation.command_robot(robot_id, direction=payload.direction, cell=cell)
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return simulation.frame_snapshot()
