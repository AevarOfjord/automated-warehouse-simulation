"""Core simulation control and operator surface routes."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from backend.analytics.benchmarking import benchmark_simulation
from backend.analytics.experiments import generate_run_artifact
from backend.api.live_runtime import live_runtime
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
from backend.simulation.layout import DEFAULT_FLEET_SIZE, MAX_FLEET_SIZE, MIN_FLEET_SIZE

logger = logging.getLogger(__name__)
router = APIRouter(tags=["simulation"])


@router.get("/health", response_model=HealthResponse)
def health() -> dict:
    return simulation.health_snapshot()


@router.get("/frame", response_model=FrameResponse)
def frame(step: int = Query(default=0, ge=0, le=100)) -> dict:
    return live_runtime.read_frame()


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard() -> dict:
    return live_runtime.read_dashboard()


@router.get("/orchestration/snapshot", response_model=OrchestrationSnapshotResponse)
def orchestration_snapshot() -> dict:
    return build_orchestration_snapshot(simulation)


@router.get("/reset", response_model=FrameResponse)
def reset(
    seed: Optional[int] = Query(default=None, ge=1, le=1_000_000),
    scenario: Optional[str] = Query(default=None),
    policy: Optional[str] = Query(default=None),
    robots: Optional[int] = Query(default=None, ge=MIN_FLEET_SIZE, le=MAX_FLEET_SIZE),
) -> dict:
    resolved_seed = seed or simulation.seed
    resolved_scenario = scenario or simulation.scenario_id
    resolved_policy = policy or simulation.policy_id
    resolved_robots = robots or simulation.fleet_size
    logger.info(
        "Reset requested – seed=%s scenario=%s policy=%s robots=%s",
        resolved_seed, resolved_scenario, resolved_policy, resolved_robots,
    )
    return live_runtime.mutate_frame(
        lambda: simulation.reset(
            seed=resolved_seed,
            scenario_id=resolved_scenario,
            policy_id=resolved_policy,
            fleet_size=resolved_robots,
        )
    )


@router.get("/pause", response_model=FrameResponse)
def pause() -> dict:
    logger.info("Simulation paused")
    return live_runtime.mutate_frame(simulation.pause)


@router.get("/resume", response_model=FrameResponse)
def resume() -> dict:
    logger.info("Simulation resumed")
    return live_runtime.mutate_frame(simulation.resume)


@router.get("/speed", response_model=FrameResponse)
def speed(value: float = Query(default=1.0, ge=0.5, le=4.0)) -> dict:
    """Interactive playback speed (0.5×–4×). Faster jumps use POST /prerun."""
    logger.info("Speed set to %.1fx", value)
    return live_runtime.mutate_frame(lambda: simulation.set_speed(value))


@router.get("/policy", response_model=FrameResponse)
def policy(value: str = Query(default="balanced")) -> dict:
    logger.info("Policy changed to '%s'", value)
    return live_runtime.mutate_frame(lambda: simulation.set_policy(value))


@router.get("/scenarios", response_model=ScenarioCatalogResponse)
def scenarios() -> dict:
    return scenario_catalog_snapshot()


# 1,200 ticks (2 simulated minutes). The first wave releases near tick 100 and ships
# from about tick 450, so shorter windows end before the policies can differ.
COMPARE_WINDOW = {"warmup_ticks": 100, "measured_steps": 110, "ticks_per_step": 10}


@router.get("/compare", response_model=ScenarioComparisonResponse)
def compare(
    scenario: str = Query(default="normal_day"),
    seed: int = Query(default=1337, ge=1, le=1_000_000),
    baseline_policy: str = Query(default="balanced"),
    candidate_policy: str = Query(default="throughput"),
    robots: int = Query(default=DEFAULT_FLEET_SIZE, ge=MIN_FLEET_SIZE, le=MAX_FLEET_SIZE),
) -> dict:
    scenario_id = scenario_profile(scenario).id
    baseline_id = policy_bundle(baseline_policy).id
    candidate_id = policy_bundle(candidate_policy).id
    logger.info(
        "Compare started – scenario=%s seed=%s baseline=%s candidate=%s robots=%s",
        scenario_id,
        seed,
        baseline_id,
        candidate_id,
        robots,
    )
    baseline = benchmark_simulation(
        seed=seed, scenario_id=scenario_id, policy_id=baseline_id, fleet_size=robots, **COMPARE_WINDOW
    )
    candidate = benchmark_simulation(
        seed=seed, scenario_id=scenario_id, policy_id=candidate_id, fleet_size=robots, **COMPARE_WINDOW
    )
    logger.info("Compare finished – scenario=%s seed=%s", scenario_id, seed)

    comparisons = [
        ("outboundCompleted", baseline["summary"]["outboundCompleted"], candidate["summary"]["outboundCompleted"]),
        ("onTimeCompletionRate", baseline["summary"]["onTimeCompletionRate"], candidate["summary"]["onTimeCompletionRate"]),
        ("waitTicks", baseline["traffic"]["waitTicks"], candidate["traffic"]["waitTicks"]),
        ("planningAverageMs", baseline["planning"]["averageMs"], candidate["planning"]["averageMs"]),
    ]

    return {
        "scenarioId": scenario_id,
        "seed": seed,
        "fleetSize": robots,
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
    robots: int = Query(default=DEFAULT_FLEET_SIZE, ge=MIN_FLEET_SIZE, le=MAX_FLEET_SIZE),
    seed: int = Query(default=1337, ge=1, le=1_000_000),
    warmup: int = Query(default=50, ge=0, le=10_000),
    steps: int = Query(default=200, ge=1, le=20_000),
    ticks_per_step: int = Query(default=1, ge=1, le=100),
) -> dict:
    scenario_id = scenario_profile(scenario).id
    policy_id = policy_bundle(policy).id
    logger.info(
        "Experiment started – scenario=%s policy=%s robots=%s seed=%s warmup=%s steps=%s",
        scenario_id,
        policy_id,
        robots,
        seed,
        warmup,
        steps,
    )
    return generate_run_artifact(
        seed=seed,
        scenario_id=scenario_id,
        policy_id=policy_id,
        fleet_size=robots,
        warmup_ticks=warmup,
        measured_steps=steps,
        ticks_per_step=ticks_per_step,
    )


@router.post("/robots/{robot_id}/take", response_model=FrameResponse)
def take_robot(robot_id: int) -> dict:
    from backend.simulation.arcade import ArcadeError

    try:
        return live_runtime.mutate_frame(lambda: simulation.take_robot(robot_id))
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/robots/{robot_id}/release", response_model=FrameResponse)
def release_robot(robot_id: int) -> dict:
    from backend.simulation.arcade import ArcadeError

    try:
        snap = live_runtime.mutate_frame(lambda: simulation.release_robot(robot_id))
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    logger.info("Arcade release R%s", robot_id)
    return snap


@router.post("/robots/{robot_id}/command", response_model=FrameResponse)
def command_robot(robot_id: int, body: RobotCommandRequest | None = None) -> dict:
    from backend.simulation.arcade import ArcadeError

    payload = body or RobotCommandRequest()
    cell = payload.cell.model_dump() if payload.cell is not None else None
    try:
        return live_runtime.mutate_frame(
            lambda: simulation.command_robot(robot_id, direction=payload.direction, cell=cell)
        )
    except ArcadeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
