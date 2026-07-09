"""FastAPI application entry — middleware, lifespan, and router composition."""

from __future__ import annotations

import asyncio
import logging
import os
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

# Re-export for tests and uvicorn shim: `from backend.app import app, simulation`
_runner_task: asyncio.Task | None = None


async def _simulation_runner() -> None:
    base_tick_interval = 1 / 10
    while True:
        await asyncio.sleep(base_tick_interval)
        if not prerun.active:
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
