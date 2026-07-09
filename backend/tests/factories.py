"""Shared builders for backend simulation tests.

Prefer these helpers over scattering simulation._new_package / queue clears
across individual tests. They may call private engine APIs; that coupling is
intentional and centralized here.
"""

from __future__ import annotations

from typing import Any

from backend.simulation.engine import TaskRecord


def clear_workload(sim: Any) -> None:
    """Strip active work so a test can inject a single scenario cleanly."""
    sim.tasks.clear()
    sim.outbound_queue.clear()
    sim.waiting_outbound.clear()
    sim.orders.clear()
    sim.inbound_queue.clear()
    sim.staged_inbound.clear()
    sim.stow_queue.clear()
    sim.stow_ready_queue.clear()
    sim.waiting_inbound.clear()


def make_package(
    sim: Any,
    item_type: str = "A",
    location: str = "BIN",
    *,
    inventory_state: str = "staged",
    **kwargs: Any,
):
    package = sim._new_package(item_type, location, inventory_state=inventory_state)
    for key, value in kwargs.items():
        setattr(package, key, value)
    return package


def make_order(sim: Any, item_type: str = "A", **kwargs: Any):
    order = sim._new_order(item_type)
    for key, value in kwargs.items():
        setattr(order, key, value)
    return order


def assign_retrieve_dropoff(
    sim: Any,
    robot: Any,
    pickup_cell: dict,
    deposit_cell: dict,
    *,
    task_suffix: str,
    item_type: str = "A",
):
    """Put a robot mid-retrieve between pickup and deposit cells."""
    package = make_package(sim, item_type, "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id=f"task_{task_suffix}_{robot.id}",
        type="RETRIEVE",
        item_type=item_type,
        package_id=package.id,
        pickup_cell=dict(pickup_cell),
        deposit_cell=dict(deposit_cell),
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=sim.current_tick,
    )
    sim._register_task(task)
    robot.cell = dict(pickup_cell)
    robot.task_id = task.id
    robot.state = "TO_DROPOFF"
    robot.carrying_package_id = package.id
    robot.path = [dict(pickup_cell), dict(deposit_cell)]
    robot.planned_path = list(robot.path)
    robot.move_timer = sim._ticks_per_cell_for_robot(robot) - 1
    return package, task
