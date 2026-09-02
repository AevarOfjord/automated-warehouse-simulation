"""Budgeted live simulation runner helpers.

Live UI advances at ~10 intervals/s. Each interval may request multiple sim ticks
(based on speed). Ticks run off the FastAPI event loop (asyncio.to_thread + lock)
with a fixed compute budget so GET /frame never waits on an 80ms step. Pre-run
uses step_raw and is unaffected.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation

# Wall-clock interval for the live runner (matches historical 10 Hz cadence).
LIVE_INTERVAL_S = 0.1
# Leave headroom in each interval for HTTP/frame serving on the event loop.
LIVE_TICK_BUDGET_S = 0.08
# Interactive cap — headless pre-run is unlimited via step_raw.
MAX_LIVE_SPEED = 4.0
MIN_LIVE_SPEED = 0.5


def clamp_live_speed(speed: float) -> float:
    return min(MAX_LIVE_SPEED, max(MIN_LIVE_SPEED, float(speed)))


def accumulate_desired_ticks(speed: float, residual: float) -> tuple[int, float]:
    """Convert fractional speed into whole ticks across intervals.

    Example: speed 0.5 → residual 0.5, 1.0, … yields a tick every other interval.
    speed 2 → two ticks per interval when budget allows.
    """
    residual = float(residual) + clamp_live_speed(speed)
    desired = int(residual)
    residual -= desired
    return max(0, desired), residual


def run_budgeted_ticks(
    simulation: "WarehouseSimulation",
    desired_ticks: int,
    *,
    budget_s: float = LIVE_TICK_BUDGET_S,
    now: callable = time.perf_counter,
) -> int:
    """Run up to desired_ticks with step_raw(1), stopping when budget is exhausted.

    Does not respect speed_multiplier (caller already converted speed → desired_ticks).
    Skips work when paused. Returns how many ticks actually ran.
    """
    if desired_ticks <= 0 or simulation.paused:
        return 0
    deadline = now() + max(0.0, budget_s)
    ran = 0
    for _ in range(desired_ticks):
        if now() >= deadline:
            break
        simulation.step_raw(1)
        ran += 1
    return ran
