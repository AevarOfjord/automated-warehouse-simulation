from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextlib import suppress
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from .models import DashboardResponse, FrameResponse, HealthResponse
from .simulation.engine import WarehouseSimulation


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


@app.get("/reset", response_model=FrameResponse)
def reset() -> dict:
    simulation.reset()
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
