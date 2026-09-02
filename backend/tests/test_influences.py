"""Typed influence records on the dashboard snapshot (lean /frame stays influence-free)."""

from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403
from backend.simulation.influences import INFLUENCE_CAP, build_influences
from backend.simulation.engine import TICK_RATE
from backend.tests.factories import clear_workload


def _plant_exclusive_corridor_conflict():
    simulation.reset()
    _clear_background_workload()
    owner, waiter = simulation.robots[:2]
    corridor = simulation._corridor_manager().exclusive_at({"col": 20, "row": 5})
    assert corridor is not None

    owner.cell = {"col": 20, "row": 5}
    owner.carrying_package_id = "PKG-INFLUENCE"
    owner.state = "TO_DROPOFF"
    owner.path = [dict(owner.cell), {"col": 19, "row": 5}, {"col": 18, "row": 5}]
    owner.planned_path = list(owner.path)
    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    owner.last_blockage_reason = ""

    waiter.cell = {"col": 18, "row": 5}
    waiter.state = "TO_CHARGE"
    waiter.path = [dict(waiter.cell), {"col": 17, "row": 5}, {"col": 16, "row": 5}]
    waiter.planned_path = list(waiter.path)
    waiter.move_timer = simulation._ticks_per_cell_for_robot(waiter) - 1
    waiter.last_blockage_reason = ""

    simulation._corridor_manager().enforce(simulation)
    return owner, waiter, corridor


def test_corridor_conflict_produces_holds_and_yields_pair() -> None:
    owner, waiter, corridor = _plant_exclusive_corridor_conflict()
    influences = build_influences(simulation)
    kinds = {(entry["robotId"], entry["kind"], entry.get("otherRobotId"), entry.get("corridorId")) for entry in influences}

    assert (owner.id, "holds_corridor", None, corridor.id) in kinds
    assert (waiter.id, "yields_to", owner.id, corridor.id) in kinds

    hold = next(entry for entry in influences if entry["kind"] == "holds_corridor" and entry["robotId"] == owner.id)
    yield_entry = next(entry for entry in influences if entry["kind"] == "yields_to" and entry["robotId"] == waiter.id)
    assert hold["summary"]
    assert yield_entry["factors"]
    assert "corridor" in " ".join(yield_entry["factors"]).lower() or "exclusive" in " ".join(yield_entry["factors"]).lower()


def test_dashboard_exposes_influences_and_frame_stays_lean() -> None:
    _plant_exclusive_corridor_conflict()
    dashboard = simulation.dashboard_snapshot()
    assert "influences" in dashboard
    assert isinstance(dashboard["influences"], list)
    assert dashboard["influences"]
    kinds = {entry["kind"] for entry in dashboard["influences"]}
    assert "holds_corridor" in kinds
    assert "yields_to" in kinds
    for entry in dashboard["influences"]:
        assert "robotId" in entry
        assert "kind" in entry
        assert "summary" in entry
        assert "factors" in entry

    frame = simulation.frame_snapshot()
    assert "influences" not in frame

    response = client.get("/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["influences"]
    frame_response = client.get("/frame")
    assert frame_response.status_code == 200
    assert "influences" not in frame_response.json()


def test_influences_cap_at_forty() -> None:
    simulation.reset()
    bloated = []
    for index in range(INFLUENCE_CAP + 12):
        bloated.append(
            {
                "robotId": index % 12,
                "kind": "follows",
                "summary": f"pad {index}",
                "factors": ["pad"],
                "otherRobotId": (index + 1) % 12,
            }
        )
    # Direct cap on the public builder: generate more than 40 via planted waiters + SLA + assignments.
    clear_workload(simulation)
    owner, waiter, corridor = simulation.robots[0], simulation.robots[1], simulation._corridor_manager().exclusive_at({"col": 20, "row": 5})
    assert corridor is not None
    for robot in simulation.robots:
        robot.last_blockage_reason = f"waiting for corridor {corridor.id}"
        robot.cell = {"col": 12, "row": 22}
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
    owner.cell = {"col": 20, "row": 5}
    owner.path = [dict(owner.cell)]
    owner.planned_path = list(owner.path)
    owner.last_blockage_reason = ""
    waiter.cell = {"col": 18, "row": 5}
    waiter.last_blockage_reason = f"waiting for corridor {corridor.id}"

    for index in range(30):
        simulation._push_decision("dispatch", f"Assigned R{index % 12} pad {index}", robotId=index % 12, reason="fifo", taskType="STORE")
        simulation.robots[index % 12].task_id = f"task_pad_{index}"

    for index, robot in enumerate(simulation.robots):
        order = simulation._new_order("A")
        order.priority = "rush"
        order.sla_tick = simulation.current_tick + 2
        task = TaskRecord(
            id=f"t_sla_{index}",
            type="RETRIEVE",
            item_type="A",
            order_id=order.id,
            created_at=simulation.current_tick,
            status="ASSIGNED",
            assigned_robot_id=robot.id,
        )
        simulation._register_task(task)
        robot.task_id = task.id

    influences = build_influences(simulation)
    assert len(influences) <= INFLUENCE_CAP


def test_sla_and_charge_stagger_emit_typed_kinds() -> None:
    simulation.reset(seed=9)
    clear_workload(simulation)
    rush_robot = simulation.robots[0]
    order = simulation._new_order("A")
    order.priority = "rush"
    order.sla_tick = simulation.current_tick + TICK_RATE * 60
    task = TaskRecord(
        id="t_rush_inf",
        type="RETRIEVE",
        item_type="A",
        order_id=order.id,
        created_at=simulation.current_tick,
        status="ASSIGNED",
        assigned_robot_id=rush_robot.id,
    )
    simulation._register_task(task)
    rush_robot.task_id = task.id
    rush_robot.state = "TO_PICKUP"

    lead = simulation.robots[1]
    held = simulation.robots[2]
    lead.state = "TO_CHARGE"
    lead.charging_assignment = {"col": 12, "row": 26}
    lead.cell = {"col": 12, "row": 22}
    lead.path = [dict(lead.cell), dict(lead.charging_assignment)]
    lead.planned_path = list(lead.path)
    lead.battery_level = 8.0
    held.state = "TO_CHARGE"
    held.charging_assignment = {"col": 12, "row": 25}
    held.cell = {"col": 11, "row": 22}
    held.path = [dict(held.cell)]
    held.planned_path = list(held.path)
    held.battery_level = 20.0

    influences = build_influences(simulation)
    kinds = {(entry["robotId"], entry["kind"]) for entry in influences}
    assert (rush_robot.id, "sla") in kinds
    assert (held.id, "charging_ahead") in kinds
    charge = next(entry for entry in influences if entry["kind"] == "charging_ahead")
    assert charge["otherRobotId"] == lead.id
