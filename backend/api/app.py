"""FastAPI application entry — middleware, lifespan, and router composition."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

from backend.api.routes_prerun import router as prerun_router
from backend.api.routes_sim import router as sim_router
from backend.api.routes_studio import router as studio_router
from backend.api.state import prerun, simulation
from backend.api.tick_runner import (
    LIVE_INTERVAL_S,
    LIVE_TICK_BUDGET_S,
    accumulate_desired_ticks,
    run_budgeted_ticks,
)

# Re-export for tests and uvicorn shim: `from backend.app import app, simulation`
_runner_task: asyncio.Task | None = None
_tick_residual: float = 0.0


async def _simulation_runner() -> None:
    """Advance the sim on a fixed wall clock without blocking the event loop.

    Each ~100 ms interval requests `speed` ticks (fractional via residual) but
    only spends LIVE_TICK_BUDGET_S of CPU, then yields so /frame stays responsive.
    """
    global _tick_residual
    while True:
        interval_start = time.perf_counter()
        if not prerun.active and not simulation.paused:
            desired, _tick_residual = accumulate_desired_ticks(
                simulation.speed_multiplier, _tick_residual
            )
            # Run ticks in small chunks with yields so HTTP can interleave.
            remaining = desired
            budget_deadline = interval_start + LIVE_TICK_BUDGET_S
            while remaining > 0 and time.perf_counter() < budget_deadline:
                chunk = min(2, remaining)
                ran = run_budgeted_ticks(
                    simulation,
                    chunk,
                    budget_s=max(0.0, budget_deadline - time.perf_counter()),
                )
                remaining -= ran
                if ran == 0:
                    break
                await asyncio.sleep(0)
        elapsed = time.perf_counter() - interval_start
        await asyncio.sleep(max(0.001, LIVE_INTERVAL_S - elapsed))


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
_default_origins = ",".join(
    [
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
    ]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", _default_origins).split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=2000)

app.include_router(sim_router)
app.include_router(studio_router)
app.include_router(prerun_router)
