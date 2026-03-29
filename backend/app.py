from __future__ import annotations

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from .models import DashboardResponse, FrameResponse, HealthResponse
from .simulation.engine import WarehouseSimulation


app = FastAPI(title="Automated Warehouse Backend", version="0.1.0")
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
simulation = WarehouseSimulation()


@app.get("/health", response_model=HealthResponse)
def health() -> dict:
    return simulation.health_snapshot()


@app.get("/frame", response_model=FrameResponse)
def frame(step: int = Query(default=0, ge=0, le=100)) -> dict:
    if step:
        simulation.step(step)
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
