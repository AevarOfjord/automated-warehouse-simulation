"""Headless pre-run warm-start routes."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from backend.api.live_runtime import live_runtime
from backend.api.state import prerun, simulation

logger = logging.getLogger(__name__)
router = APIRouter(tags=["prerun"])


@router.post("/prerun")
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
    if prerun.active:
        raise HTTPException(status_code=409, detail="Pre-run already in progress")

    resolved_seed = seed or simulation.seed
    resolved_scenario = scenario or simulation.scenario_id
    resolved_policy = policy or simulation.policy_id
    total_ticks = int(minutes * 60 * 10)  # 10 ticks per simulated second

    prerun.active = True
    prerun.ready = False
    prerun.frames = []
    logger.info(
        "Pre-run starting – scenario=%s seed=%s policy=%s minutes=%.1f ticks=%d",
        resolved_scenario,
        resolved_seed,
        resolved_policy,
        minutes,
        total_ticks,
    )
    try:
        with live_runtime.exclusive():
            simulation.reset(seed=resolved_seed, scenario_id=resolved_scenario, policy_id=resolved_policy)
            simulation.paused = True
            frames: list[dict] = []
            for _ in range(total_ticks):
                simulation.step_raw()
                frames.append(simulation.frame_snapshot())
            prerun.frames = frames
            prerun.ready = True
        logger.info("Pre-run complete – %d frames captured", len(frames))
        return {
            "frameCount": len(frames),
            "simulatedMinutes": minutes,
            "scenarioId": resolved_scenario,
            "seed": resolved_seed,
            "policyId": resolved_policy,
        }
    finally:
        prerun.active = False


@router.get("/prerun/frames")
def prerun_frames() -> dict:
    """Return all frames captured by the most recent POST /prerun call."""
    if not prerun.ready:
        raise HTTPException(status_code=404, detail="No pre-run data. POST /prerun first.")
    return {"frameCount": len(prerun.frames), "frames": prerun.frames}
