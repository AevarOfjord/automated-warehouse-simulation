from __future__ import annotations

import json
import logging
import time
from statistics import mean
from types import MethodType
from typing import Any, Optional

logger = logging.getLogger(__name__)

from backend.simulation.engine import WarehouseSimulation
from backend.integration.schedule_input import CustomerInput


def _json_size(payload: dict[str, Any]) -> int:
    return len(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def _stable_snapshot_size(payload: dict[str, Any]) -> int:
    normalized = dict(payload)
    if "generatedAtMs" in normalized:
        normalized["generatedAtMs"] = 0
    return _json_size(normalized)


def _compact_last_frame(simulation: WarehouseSimulation) -> dict[str, Any]:
    from backend.simulation.influences import compact_compare_frame
    return compact_compare_frame(simulation)


def benchmark_simulation(
    *,
    seed: int = 1337,
    scenario_id: str = "normal_day",
    policy_id: str = "balanced",
    warmup_ticks: int = 50,
    measured_steps: int = 200,
    ticks_per_step: int = 1,
) -> dict[str, Any]:
    simulation = WarehouseSimulation()
    try:
        logger.info("Benchmark starting – seed=%s scenario=%s policy=%s warmup=%d steps=%d", seed, scenario_id, policy_id, warmup_ticks, measured_steps)
        simulation.reset(seed=seed, scenario_id=scenario_id, policy_id=policy_id)

        if warmup_ticks > 0:
            simulation.step(warmup_ticks)

        planning_durations_ms: list[float] = []
        original_replan = simulation._replan_all_robots

        def instrumented_replan(self: WarehouseSimulation) -> None:
            started_ns = time.perf_counter_ns()
            try:
                original_replan()
            finally:
                planning_durations_ms.append((time.perf_counter_ns() - started_ns) / 1_000_000)

        simulation._replan_all_robots = MethodType(instrumented_replan, simulation)

        step_durations_ms: list[float] = []
        frame_snapshot_durations_ms: list[float] = []
        dashboard_snapshot_durations_ms: list[float] = []
        frame_sizes: list[int] = []
        dashboard_sizes: list[int] = []

        benchmark_started_ns = time.perf_counter_ns()
        for _ in range(measured_steps):
            step_started_ns = time.perf_counter_ns()
            simulation.step(ticks_per_step)
            step_durations_ms.append((time.perf_counter_ns() - step_started_ns) / 1_000_000)

            frame_started_ns = time.perf_counter_ns()
            frame_snapshot = simulation.frame_snapshot()
            frame_snapshot_durations_ms.append((time.perf_counter_ns() - frame_started_ns) / 1_000_000)
            frame_sizes.append(_stable_snapshot_size(frame_snapshot))

            dashboard_started_ns = time.perf_counter_ns()
            dashboard_snapshot = simulation.dashboard_snapshot()
            dashboard_snapshot_durations_ms.append((time.perf_counter_ns() - dashboard_started_ns) / 1_000_000)
            dashboard_sizes.append(_stable_snapshot_size(dashboard_snapshot))

        benchmark_elapsed_ms = (time.perf_counter_ns() - benchmark_started_ns) / 1_000_000
        measured_ticks = measured_steps * ticks_per_step
        planner_metrics = simulation.planner.metrics_snapshot()
        logger.info(
            "Benchmark complete – seed=%s scenario=%s policy=%s elapsed=%.0fms ticks/s=%.1f outbound=%d",
            seed, scenario_id, policy_id,
            benchmark_elapsed_ms,
            measured_ticks / (benchmark_elapsed_ms / 1000) if benchmark_elapsed_ms > 0 else 0.0,
            simulation.metrics["outboundCompleted"],
        )

        return {
            "seed": seed,
            "scenarioId": scenario_id,
            "policyId": policy_id,
            "mode": "automated",
            "warmupTicks": warmup_ticks,
            "measuredSteps": measured_steps,
            "ticksPerStep": ticks_per_step,
            "simulation": {
                "finalTick": simulation.current_tick,
                "measuredTicks": measured_ticks,
                "averageStepMs": mean(step_durations_ms) if step_durations_ms else 0.0,
                "ticksPerSecond": measured_ticks / (benchmark_elapsed_ms / 1000) if benchmark_elapsed_ms > 0 else 0.0,
                "benchmarkElapsedMs": benchmark_elapsed_ms,
            },
            "planning": {
                "plannerStrategyId": planner_metrics.planner_strategy_id,
                "calls": len(planning_durations_ms),
                "averageMs": mean(planning_durations_ms) if planning_durations_ms else 0.0,
                "maxMs": max(planning_durations_ms, default=0.0),
                "totalMs": sum(planning_durations_ms),
                "corridorCalls": planner_metrics.corridor_calls,
                "corridorAverageMs": planner_metrics.corridor_average_ms,
                "corridorMaxMs": planner_metrics.corridor_max_ms,
                "localCalls": planner_metrics.local_calls,
                "localAverageMs": planner_metrics.local_average_ms,
                "localMaxMs": planner_metrics.local_max_ms,
            },
            "frame": {
                "averageBytes": mean(frame_sizes) if frame_sizes else 0.0,
                "minBytes": min(frame_sizes, default=0),
                "maxBytes": max(frame_sizes, default=0),
                "averageSnapshotMs": mean(frame_snapshot_durations_ms) if frame_snapshot_durations_ms else 0.0,
                "maxSnapshotMs": max(frame_snapshot_durations_ms, default=0.0),
            },
            "dashboard": {
                "averageBytes": mean(dashboard_sizes) if dashboard_sizes else 0.0,
                "minBytes": min(dashboard_sizes, default=0),
                "maxBytes": max(dashboard_sizes, default=0),
                "averageSnapshotMs": mean(dashboard_snapshot_durations_ms) if dashboard_snapshot_durations_ms else 0.0,
                "maxSnapshotMs": max(dashboard_snapshot_durations_ms, default=0.0),
            },
            "traffic": {
                "blockedMoves": simulation.blocked_moves,
                "waitTicks": simulation.wait_ticks,
                "routeChurn": simulation.route_churn,
                "activeChokeReservations": simulation.active_choke_reservations,
                "hotspotCount": len(simulation._congestion_heatmap_snapshot()),
            },
            "summary": {
                "outboundCompleted": simulation.metrics["outboundCompleted"],
                "onTimeCompletionRate": simulation.metrics["onTimeCompletionRate"],
                "manualExceptionsHandled": simulation.metrics["manualExceptionsHandled"],
                "workerBottleneckTicks": simulation.metrics["workerBottleneckTicks"],
                "dockUtilization": simulation._analytics_summary_snapshot()["dockUtilization"],
                "workflowThroughputPerHour": simulation._analytics_summary_snapshot()["workflowThroughputPerHour"],
            },
            "lastFrame": _compact_last_frame(simulation),
        }
    finally:
        simulation.close()


def benchmark_studio_run(
    *,
    customer_input: CustomerInput,
    manual_mode: bool,
    seed: int = 1337,
    scenario_id: str = "normal_day",
    policy_id: str = "balanced",
    warmup_ticks: int = 200,
    measured_steps: int = 200,
    ticks_per_step: int = 5,
) -> dict[str, Any]:
    """Run a condensed benchmark for the Studio analysis endpoint.

    Both manual and automated modes run with the same parameters so the
    comparison is apples-to-apples. No frame/dashboard snapshot overhead.
    """
    simulation = WarehouseSimulation()
    try:
        mode_label = "manual" if manual_mode else "automated"
        logger.info("Studio benchmark starting – mode=%s scenario=%s policy=%s warmup=%d steps=%d", mode_label, scenario_id, policy_id, warmup_ticks, measured_steps)
        simulation.reset(
            seed=seed,
            scenario_id=scenario_id,
            policy_id=policy_id,
            customer_input=customer_input,
            manual_mode=manual_mode,
        )

        if warmup_ticks > 0:
            simulation.step(warmup_ticks)

        benchmark_started_ns = time.perf_counter_ns()
        for _ in range(measured_steps):
            simulation.step(ticks_per_step)
        benchmark_elapsed_ms = (time.perf_counter_ns() - benchmark_started_ns) / 1_000_000
        logger.info("Studio benchmark complete – mode=%s elapsed=%.0fms outbound=%d", mode_label, benchmark_elapsed_ms, simulation.metrics["outboundCompleted"])

        measured_ticks = measured_steps * ticks_per_step
        analytics = simulation._analytics_summary_snapshot()

        return {
            "seed": seed,
            "scenarioId": scenario_id,
            "policyId": policy_id,
            "mode": "manual" if manual_mode else "automated",
            "warmupTicks": warmup_ticks,
            "measuredSteps": measured_steps,
            "ticksPerStep": ticks_per_step,
            "simulation": {
                "finalTick": simulation.current_tick,
                "measuredTicks": measured_ticks,
                "benchmarkElapsedMs": benchmark_elapsed_ms,
            },
            "summary": {
                "outboundCompleted": simulation.metrics["outboundCompleted"],
                "onTimeCompletionRate": simulation.metrics["onTimeCompletionRate"],
                "manualExceptionsHandled": simulation.metrics["manualExceptionsHandled"],
                "workerBottleneckTicks": simulation.metrics["workerBottleneckTicks"],
                "dockUtilization": analytics["dockUtilization"],
                "workflowThroughputPerHour": analytics["workflowThroughputPerHour"],
                "robotCount": len(simulation.robots),
                "workerCount": len(simulation.workers),
            },
        }
    finally:
        simulation.close()
