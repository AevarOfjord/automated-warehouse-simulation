"""Control decision log + SLA/wave-aware retrieve dispatch priority."""

from __future__ import annotations

from backend.app import simulation
from backend.simulation.engine import TaskRecord, TICK_RATE
from backend.tests.factories import clear_workload


def test_decision_log_appears_on_dashboard_after_ticks() -> None:
    simulation.reset(seed=11)
    simulation.resume()
    for _ in range(40):
        simulation.step_raw(1)

    payload = simulation.dashboard_snapshot()
    assert "decisionLog" in payload
    assert isinstance(payload["decisionLog"], list)
    # Predictive or dispatch should have fired within a few dozen ticks.
    assert any(entry["kind"] in {"predictive", "dispatch", "charge"} for entry in payload["decisionLog"])
    assert "decisionLog" in payload["controlSummary"]
    assert payload["controlSummary"]["decisionLog"] == payload["decisionLog"]


def test_push_decision_caps_at_fifty() -> None:
    simulation.reset(seed=2)
    simulation.decision_log.clear()
    for index in range(60):
        simulation._push_decision("test", f"event {index}", index=index)
    assert len(simulation.decision_log) == 50
    assert simulation.decision_log[0]["summary"] == "event 59"
    assert simulation.decision_log[-1]["summary"] == "event 10"


def test_retrieve_urgency_prefers_rush_then_near_sla() -> None:
    simulation.reset(seed=3)
    clear_workload(simulation)

    rush = simulation._new_order("A")
    rush.priority = "rush"
    rush.sla_tick = simulation.current_tick + 500
    normal = simulation._new_order("B")
    normal.priority = "normal"
    normal.sla_tick = simulation.current_tick + 500
    near_sla = simulation._new_order("C")
    near_sla.priority = "normal"
    near_sla.sla_tick = simulation.current_tick + 5  # within 15s window

    rush_task = TaskRecord(
        id="t_rush", type="RETRIEVE", item_type="A", order_id=rush.id, package_id="p1", created_at=10
    )
    normal_task = TaskRecord(
        id="t_norm", type="RETRIEVE", item_type="B", order_id=normal.id, package_id="p2", created_at=1
    )
    sla_task = TaskRecord(
        id="t_sla", type="RETRIEVE", item_type="C", order_id=near_sla.id, package_id="p3", created_at=2
    )

    ordered = sorted(
        [normal_task, rush_task, sla_task],
        key=lambda task: (*simulation._retrieve_urgency_key(task), task.created_at, task.id),
    )
    assert [task.id for task in ordered] == ["t_rush", "t_sla", "t_norm"]


def test_retrieve_urgency_prefers_active_wave() -> None:
    simulation.reset(seed=4)
    clear_workload(simulation)
    wave = simulation.shipping_waves[0]
    wave.state = "active"
    wave.release_tick = simulation.current_tick

    on_wave = simulation._new_order("A")
    on_wave.wave_id = wave.id
    on_wave.priority = "normal"
    on_wave.sla_tick = simulation.current_tick + TICK_RATE * 60

    off_wave = simulation._new_order("B")
    off_wave.wave_id = ""
    off_wave.priority = "normal"
    off_wave.sla_tick = simulation.current_tick + TICK_RATE * 60

    t_on = TaskRecord(id="t_on", type="RETRIEVE", item_type="A", order_id=on_wave.id, created_at=5)
    t_off = TaskRecord(id="t_off", type="RETRIEVE", item_type="B", order_id=off_wave.id, created_at=1)

    ordered = sorted(
        [t_off, t_on],
        key=lambda task: (*simulation._retrieve_urgency_key(task), task.created_at, task.id),
    )
    assert ordered[0].id == "t_on"


def test_assign_pending_logs_dispatch_decision() -> None:
    simulation.reset(seed=5)
    simulation.resume()
    clear_workload(simulation)
    simulation.decision_log.clear()

    # Plant a pending STORE-like retrieve path is hard without stock; use a STORE from bin
    # by generating tasks after ensuring stow-ready backlog from seeded stock retrieve.
    # Simpler: create a RETRIEVE task with valid options from layout placement band.
    package = simulation._new_package("A", "SLOT", inventory_state="stored")
    order = simulation._new_order("A")
    order.status = "queued"
    simulation.outbound_queue.append(order)
    rack = simulation.primary_racks[0]
    slot = rack["slots"][0]
    slot["packageId"] = package.id
    slot["itemType"] = "A"
    package.slot_id = slot["id"]
    package.location = "SLOT"
    access = slot["accessCells"][0]
    placement = simulation.outbound_placement_cells[0]
    task = TaskRecord(
        id="task_force_retrieve",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        order_id=order.id,
        pickup_options=[dict(access)],
        deposit_options=[dict(placement)],
        created_at=simulation.current_tick,
        status="PENDING",
    )
    simulation._register_task(task)
    # Park all robots idle near access with good battery
    for robot in simulation.robots:
        robot.state = "IDLE"
        robot.task_id = ""
        robot.health_status = "ok"
        robot.battery_level = 100.0
        robot.cell = dict(access)
        robot.path = [dict(access)]
        robot.planned_path = list(robot.path)
        robot.dispatch_role = "outbound"

    simulation._assign_pending_tasks()
    assert task.status == "ASSIGNED"
    dispatch_entries = [entry for entry in simulation.decision_log if entry["kind"] == "dispatch"]
    assert dispatch_entries
    assert any("RETRIEVE" in entry["summary"] for entry in dispatch_entries)
