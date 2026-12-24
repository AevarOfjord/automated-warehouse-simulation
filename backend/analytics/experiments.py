from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.analytics.benchmarking import benchmark_simulation
from backend.simulation.engine import WarehouseSimulation
from backend.simulation.layout import DEFAULT_FLEET_SIZE


ARTIFACT_VERSION = 1
DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "artifacts" / "runs"


def build_artifact_id(*, scenario_id: str, policy_id: str, fleet_size: int, seed: int, warmup_ticks: int, measured_steps: int, ticks_per_step: int) -> str:
    return (
        f"{scenario_id}__{policy_id}__robots-{fleet_size}__seed-{seed}"
        f"__warmup-{warmup_ticks}__steps-{measured_steps}__tps-{ticks_per_step}"
    )


def generate_run_artifact(
    *,
    seed: int = 1337,
    scenario_id: str = "normal_day",
    policy_id: str = "balanced",
    fleet_size: int = DEFAULT_FLEET_SIZE,
    warmup_ticks: int = 50,
    measured_steps: int = 200,
    ticks_per_step: int = 1,
) -> dict[str, Any]:
    benchmark_report = benchmark_simulation(
        seed=seed,
        scenario_id=scenario_id,
        policy_id=policy_id,
        fleet_size=fleet_size,
        warmup_ticks=warmup_ticks,
        measured_steps=measured_steps,
        ticks_per_step=ticks_per_step,
    )

    simulation = WarehouseSimulation()
    scenario_snapshot: dict[str, Any] = {}
    policy_snapshot: dict[str, Any] = {}
    try:
        simulation.reset(seed=seed, scenario_id=scenario_id, policy_id=policy_id, fleet_size=fleet_size)
        if warmup_ticks > 0:
            simulation.step(warmup_ticks)
        if measured_steps > 0 and ticks_per_step > 0:
            simulation.step(measured_steps * ticks_per_step)
        dashboard = simulation.dashboard_snapshot()
        scenario_snapshot = simulation.scenario_snapshot()
        policy_snapshot = simulation.policy_snapshot()
    finally:
        simulation.close()

    artifact_id = build_artifact_id(
        scenario_id=scenario_id,
        policy_id=policy_id,
        fleet_size=fleet_size,
        seed=seed,
        warmup_ticks=warmup_ticks,
        measured_steps=measured_steps,
        ticks_per_step=ticks_per_step,
    )

    return {
        "artifactVersion": ARTIFACT_VERSION,
        "artifactId": artifact_id,
        "seed": seed,
        "scenario": scenario_snapshot,
        "policy": policy_snapshot,
        "runConfig": {
            "fleetSize": fleet_size,
            "warmupTicks": warmup_ticks,
            "measuredSteps": measured_steps,
            "ticksPerStep": ticks_per_step,
        },
        "simulation": {
            "finalTick": dashboard["currentTick"],
            "simulationSeconds": dashboard["simulationSeconds"],
        },
        "summary": benchmark_report["summary"],
        "metrics": dashboard["metrics"],
        "ordersSummary": dashboard["ordersSummary"],
        "inventoryStateSummary": dashboard["inventoryStateSummary"],
        "queueAges": dashboard["queueAges"],
        "controlSummary": dashboard["controlSummary"],
        "analyticsSummary": dashboard["analyticsSummary"],
        "trafficSummary": dashboard["trafficSummary"],
        "safetySummary": dashboard["safetySummary"],
        "exceptionSummary": dashboard["exceptionSummary"],
        "eventLog": dashboard["eventLog"],
        "benchmarkReport": benchmark_report,
    }


def write_run_artifact(
    artifact: dict[str, Any],
    *,
    output_path: str | Path | None = None,
) -> Path:
    target = Path(output_path) if output_path is not None else DEFAULT_ARTIFACTS_DIR / f"{artifact['artifactId']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    return target
