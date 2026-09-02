"""Shared imports, client, and helpers for simulation backend tests."""
from __future__ import annotations

import os
import json
from pathlib import Path
import subprocess
import sys
import time

from fastapi.testclient import TestClient

os.environ["WAREHOUSE_USE_NATIVE_PLANNER"] = "0"

from backend.app import app, simulation
from backend.api.live_runtime import live_runtime
from backend.analytics.benchmarking import benchmark_simulation
from backend.analytics.experiments import generate_run_artifact
from backend.orchestration.core import WarehouseControlSystem
from backend.orchestration.task_intake import TaskGenerationService
from backend.simulation.layout import build_navigability_grid, build_warehouse
from backend.simulation.engine import (
    BATTERY_CARRYING_DRAIN,
    BATTERY_MOVE_DRAIN,
    BLOCKED_THRESHOLD_TICKS,
    CONVEYOR_TICKS_PER_CELL,
    INBOUND_CONVEYOR_TICKS_PER_CELL,
    DOCK_WORKER_MOVE_TICKS,
    DOCK_WORKER_PICK_TICKS,
    DOCK_WORKER_PLACE_TICKS,
    DOCK_WORKER_TURN_TICKS,
    LEGAL_INVENTORY_TRANSITIONS,
    RobotRecord,
    STUCK_THRESHOLD_TICKS,
    TaskRecord,
    TICKS_PER_CELL,
    WarehouseSimulation,
)
from backend.simulation.pathfinding import Constraint, a_star, prioritized_plan
from backend.simulation.planner import PlanPathsRequest, PlannerConfig, PlannerEnvironment, PlannerTrafficState, RollingHorizonPlanner
from backend.tests.factories import assign_retrieve_dropoff as _factory_assign_retrieve_dropoff
from backend.tests.factories import clear_workload as _factory_clear_workload


client = TestClient(app)


def setup_function() -> None:
    simulation.reset()
    live_runtime.invalidate()


def teardown_function() -> None:
    simulation.close()


def _clear_background_workload() -> None:
    _factory_clear_workload(simulation)


def _assign_retrieve_dropoff(robot, pickup_cell: dict, deposit_cell: dict, *, task_suffix: str) -> None:
    _factory_assign_retrieve_dropoff(
        simulation, robot, pickup_cell, deposit_cell, task_suffix=task_suffix
    )


# `import *` omits leading-underscore names unless listed here.
__all__ = [
    "Path",
    "subprocess",
    "sys",
    "time",
    "json",
    "os",
    "TestClient",
    "app",
    "simulation",
    "live_runtime",
    "client",
    "benchmark_simulation",
    "generate_run_artifact",
    "WarehouseControlSystem",
    "TaskGenerationService",
    "build_navigability_grid",
    "build_warehouse",
    "BATTERY_CARRYING_DRAIN",
    "BATTERY_MOVE_DRAIN",
    "BLOCKED_THRESHOLD_TICKS",
    "CONVEYOR_TICKS_PER_CELL",
    "INBOUND_CONVEYOR_TICKS_PER_CELL",
    "DOCK_WORKER_MOVE_TICKS",
    "DOCK_WORKER_PICK_TICKS",
    "DOCK_WORKER_PLACE_TICKS",
    "DOCK_WORKER_TURN_TICKS",
    "LEGAL_INVENTORY_TRANSITIONS",
    "RobotRecord",
    "STUCK_THRESHOLD_TICKS",
    "TaskRecord",
    "TICKS_PER_CELL",
    "WarehouseSimulation",
    "Constraint",
    "a_star",
    "prioritized_plan",
    "PlanPathsRequest",
    "PlannerConfig",
    "PlannerEnvironment",
    "PlannerTrafficState",
    "RollingHorizonPlanner",
    "setup_function",
    "teardown_function",
    "_clear_background_workload",
    "_assign_retrieve_dropoff",
]


