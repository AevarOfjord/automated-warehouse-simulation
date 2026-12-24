"""Headless pre-run warm-start routes."""

from __future__ import annotations

import itertools
import logging
import math
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from backend.api.live_runtime import live_runtime
from backend.api.state import prerun, simulation
from backend.simulation.influences import build_influences
from backend.simulation.layout import MAX_FLEET_SIZE, MIN_FLEET_SIZE

logger = logging.getLogger(__name__)

# A frame is about 25 KB of JSON. Longer runs keep every Nth tick so the browser can load them.
MAX_PRERUN_FRAMES = 1500
router = APIRouter(tags=["prerun"])


def _collect_new(log: list[dict], collected: list[dict]) -> None:
    """Add the entries of a newest-first log that `collected` (oldest first) does not hold yet."""
    last_id = collected[-1]["id"] if collected else None
    fresh = list(itertools.takewhile(lambda entry: entry["id"] != last_id, log))
    collected.extend(reversed(fresh))


@router.post("/prerun")
def prerun_start(
    minutes: float = Query(default=5.0, ge=0.5, le=30.0),
    scenario: Optional[str] = Query(default=None),
    seed: Optional[int] = Query(default=None, ge=1, le=1_000_000),
    policy: Optional[str] = Query(default=None),
    robots: Optional[int] = Query(default=None, ge=MIN_FLEET_SIZE, le=MAX_FLEET_SIZE),
) -> dict:
    """Run the simulation headlessly at max speed and buffer up to MAX_PRERUN_FRAMES frames.

    Blocks until complete. The live tick loop is suspended for the duration.
    Fetch results with GET /prerun/frames afterwards.
    """
    if prerun.active:
        raise HTTPException(status_code=409, detail="Pre-run already in progress")

    resolved_seed = seed or simulation.seed
    resolved_scenario = scenario or simulation.scenario_id
    resolved_policy = policy or simulation.policy_id
    resolved_robots = robots or simulation.fleet_size
    total_ticks = int(minutes * 60 * 10)  # 10 ticks per simulated second
    ticks_per_frame = math.ceil(total_ticks / MAX_PRERUN_FRAMES)

    prerun.active = True
    prerun.ready = False
    prerun.frames = []
    logger.info(
        "Pre-run starting – scenario=%s seed=%s policy=%s robots=%s minutes=%.1f ticks=%d",
        resolved_scenario,
        resolved_seed,
        resolved_policy,
        resolved_robots,
        minutes,
        total_ticks,
    )
    try:
        with live_runtime.exclusive():
            simulation.reset(
                seed=resolved_seed,
                scenario_id=resolved_scenario,
                policy_id=resolved_policy,
                fleet_size=resolved_robots,
            )
            simulation.paused = True
            frames: list[dict] = []
            decisions: list[dict] = []
            events: list[dict] = []
            for tick in range(1, total_ticks + 1):
                simulation.step_raw()
                _collect_new(simulation.decision_log, decisions)
                _collect_new(simulation.event_log, events)
                if tick % ticks_per_frame == 0 or tick == total_ticks:
                    frames.append({
                        **simulation.frame_snapshot(),
                        "metrics": simulation.headline_metrics(),
                        "influences": build_influences(simulation),
                    })
            prerun.frames = frames
            prerun.decisions = decisions
            prerun.events = events
            prerun.ready = True
        logger.info("Pre-run complete – %d frames captured", len(frames))
        return {
            "frameCount": len(frames),
            "ticksPerFrame": ticks_per_frame,
            "simulatedMinutes": minutes,
            "scenarioId": resolved_scenario,
            "seed": resolved_seed,
            "policyId": resolved_policy,
            "fleetSize": resolved_robots,
        }
    finally:
        prerun.active = False


@router.get("/prerun/frames")
def prerun_frames() -> dict:
    """Return the frames of the most recent POST /prerun call, and its full logs (oldest first)."""
    if not prerun.ready:
        raise HTTPException(status_code=404, detail="No pre-run data. POST /prerun first.")
    return {
        "frameCount": len(prerun.frames),
        "frames": prerun.frames,
        "decisions": prerun.decisions,
        "events": prerun.events,
    }
