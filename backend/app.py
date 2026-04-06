from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextlib import suppress
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from .benchmarking import benchmark_simulation
from .experiments import generate_run_artifact
from .models import (
    DashboardResponse,
    ExperimentArtifactResponse,
    FrameResponse,
    HealthResponse,
    OrchestrationSnapshotResponse,
    ScenarioCatalogResponse,
    ScenarioComparisonResponse,
)
from .orchestration import build_orchestration_snapshot
from .simulation.engine import WarehouseSimulation
from .simulation.policies import policy_bundle
from .simulation.scenarios import scenario_catalog_snapshot, scenario_profile


simulation = WarehouseSimulation()
_runner_task: asyncio.Task | None = None


async def _simulation_runner() -> None:
    base_tick_interval = 1 / 10
    while True:
        await asyncio.sleep(base_tick_interval)
        simulation.step(1)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _runner_task
    if _runner_task is None or _runner_task.done():
        _runner_task = asyncio.create_task(_simulation_runner())
    try:
        yield
    finally:
        if _runner_task is not None:
            _runner_task.cancel()
            with suppress(asyncio.CancelledError):
                await _runner_task
            _runner_task = None
        simulation.close()


app = FastAPI(title="Automated Warehouse Backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    simulation.reset(
        seed=seed or simulation.seed,
        scenario_id=scenario or simulation.scenario_id,
        policy_id=policy or simulation.policy_id,
    )
    return simulation.frame_snapshot()


@app.get("/pause", response_model=FrameResponse)
def pause() -> dict:
    simulation.pause()
    return simulation.frame_snapshot()


@app.get("/resume", response_model=FrameResponse)
def resume() -> dict:
    simulation.resume()
    return simulation.frame_snapshot()


@app.get("/speed", response_model=FrameResponse)
def speed(value: float = Query(default=1.0, ge=0.5, le=20.0)) -> dict:
    simulation.set_speed(value)
    return simulation.frame_snapshot()


@app.get("/policy", response_model=FrameResponse)
def policy(value: str = Query(default="balanced")) -> dict:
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
    baseline = benchmark_simulation(seed=seed, scenario_id=scenario_id, policy_id=baseline_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2)
    candidate = benchmark_simulation(seed=seed, scenario_id=scenario_id, policy_id=candidate_id, warmup_ticks=25, measured_steps=60, ticks_per_step=2)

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
    return generate_run_artifact(
        seed=seed,
        scenario_id=scenario_id,
        policy_id=policy_id,
        warmup_ticks=warmup,
        measured_steps=steps,
        ticks_per_step=ticks_per_step,
    )
