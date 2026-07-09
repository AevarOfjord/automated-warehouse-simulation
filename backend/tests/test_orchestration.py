"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

def test_control_layer_is_swappable() -> None:
    class RecordingTaskGenerationService(TaskGenerationService):
        service_id = "recording_task_generation"

        def __init__(self) -> None:
            self.calls = 0

        def generate(self, sim: WarehouseSimulation) -> None:
            self.calls += 1

    service = RecordingTaskGenerationService()
    custom = WarehouseSimulation(
        control_system=WarehouseControlSystem(task_generation_service=service)
    )
    try:
        custom.step(1)
        payload = custom.dashboard_snapshot()
    finally:
        custom.close()

    assert service.calls >= 1
    assert payload["controlSummary"]["taskGenerationService"] == "recording_task_generation"


def test_dashboard_snapshot_exposes_phase5_predictive_flow_control_state() -> None:
    simulation.reset()

    payload = simulation.dashboard_snapshot()
    predictive = payload["controlSummary"]["predictiveFlowControl"]

    assert predictive["serviceId"] == "predictive_flow_control_v1"
    assert predictive["nearTermForecastConfidence"] > predictive["shiftForecastConfidence"]
    assert predictive["currentCriticalChain"]
    assert "inputs" in predictive
    assert "pressures" in predictive
    assert "actions" in predictive


def test_dispatch_capacity_counts_only_assigned_tasks() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.max_tasks_in_flight = 1
    for robot in simulation.robots[1:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    simulation._register_task(
        TaskRecord(
            id="task_pending_1",
            type="STORE",
            item_type="A",
            pickup_options=[{"col": 11, "row": 8}],
            deposit_options=[{"col": 12, "row": 8}],
            created_at=simulation.current_tick,
        )
    )
    simulation._register_task(
        TaskRecord(
            id="task_pending_2",
            type="STORE",
            item_type="B",
            pickup_options=[{"col": 11, "row": 10}],
            deposit_options=[{"col": 12, "row": 10}],
            created_at=simulation.current_tick,
        )
    )

    simulation._assign_pending_tasks()

    assert simulation._inflight_task_count() == 1
    assert sum(1 for task in simulation.tasks if task.status == "ASSIGNED") == 1
    assert simulation.robots[0].task_id in {"task_pending_1", "task_pending_2"}


def test_dispatch_reserves_store_capacity_under_mixed_backlog() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 2

    for robot in simulation.robots[2:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    simulation.waiting_inbound.extend(["PKG-WAIT-1", "PKG-WAIT-2", "PKG-WAIT-3"])
    # Do NOT add to waiting_outbound — in real flow, orders are removed from
    # waiting_outbound when RETRIEVE tasks are created, so the registered
    # RETRIEVE tasks below represent those orders already in-flight.

    simulation._register_task(
        TaskRecord(
            id="task_store_reserved",
            type="STORE",
            item_type="A",
            package_id="PKG-STORE-1",
            pickup_options=[{"col": 7, "row": 20}],
            deposit_options=[{"col": 8, "row": 20}],
            created_at=simulation.current_tick,
        )
    )
    for index in range(3):
        simulation._register_task(
            TaskRecord(
                id=f"task_retrieve_{index}",
                type="RETRIEVE",
                item_type="A",
                package_id=f"PKG-RET-{index}",
                pickup_options=[{"col": 29, "row": 8 + index}],
                deposit_options=[{"col": 34, "row": 8 + index}],
                created_at=simulation.current_tick + index,
            )
        )

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assigned_types = sorted(task.type for task in assigned)
    assert len(assigned) == 2
    assert assigned_types == ["RETRIEVE", "STORE"]

