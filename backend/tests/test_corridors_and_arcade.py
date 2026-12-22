"""Corridor reservation traffic manager + arcade take-over."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403


def _aisle_cells(row: int = 5) -> set[tuple[int, int]]:
    return {(col, row) for col in range(12, 30)}


def test_one_way_aisle_is_exclusive_and_waiter_uses_lay_by() -> None:
    simulation.reset()
    _clear_background_workload()
    owner, waiter = simulation.robots[:2]
    corridor = simulation._corridor_manager().exclusive_at({"col": 20, "row": 5})
    assert corridor is not None
    assert corridor.capacity == 1
    lay_bys = {(cell["col"], cell["row"]) for cell in corridor.lay_by_cells}
    spine = set(corridor.cell_set)

    owner.cell = {"col": 20, "row": 5}
    owner.carrying_package_id = "PKG-CORRIDOR"
    owner.state = "TO_DROPOFF"
    owner.path = [dict(owner.cell), {"col": 19, "row": 5}, {"col": 18, "row": 5}]
    owner.planned_path = list(owner.path)
    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1

    # Same 3-cell exclusive segment as the owner (cols 18-20).
    waiter.cell = {"col": 18, "row": 5}
    waiter.state = "TO_CHARGE"
    waiter.path = [dict(waiter.cell), {"col": 17, "row": 5}, {"col": 16, "row": 5}]
    waiter.planned_path = list(waiter.path)
    waiter.move_timer = simulation._ticks_per_cell_for_robot(waiter) - 1

    simulation._corridor_manager().enforce(simulation)
    for _ in range(24):
        if len(owner.path) > 1:
            owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
        if len(waiter.path) > 1:
            waiter.move_timer = simulation._ticks_per_cell_for_robot(waiter) - 1
        simulation._advance_robots()
        simulation._corridor_manager().enforce(simulation)

    waiter_key = (waiter.cell["col"], waiter.cell["row"])
    owner_key = (owner.cell["col"], owner.cell["row"])
    assert owner_key in spine
    assert waiter_key not in spine or waiter_key in lay_bys
    assert waiter_key != owner_key
    occupants = simulation._corridor_manager().occupants(simulation, corridor)
    occupant_ids = {robot.id for robot in occupants}
    assert owner.id in occupant_ids
    assert waiter.id not in occupant_ids or waiter_key in lay_bys
    frame = simulation.frame_snapshot()
    observed = next(entry for entry in frame["corridors"] if entry["id"] == corridor.id)
    assert observed["ownerRobotId"] == owner.id
    assert observed["capacity"] == 1


def test_idle_robot_evacuates_one_way_aisle_to_lay_by() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 20, "row": 5}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.state = "IDLE"
    robot.task_id = ""
    robot.health_status = "ok"
    robot.battery_level = 90.0
    robot.battery_status = "ready"

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.stow_ready_queue.append(package.id)
    simulation.bin_queues["BIN-1"] = [package.id]

    simulation._evacuate_idle_hotspot_robots()

    aisle = _aisle_cells()
    assert len(robot.path) > 1
    assert robot.path[0] == {"col": 20, "row": 5}
    assert (robot.path[-1]["col"], robot.path[-1]["row"]) not in aisle


def test_frame_exposes_corridor_ownership() -> None:
    simulation.reset()
    payload = simulation.frame_snapshot()
    assert "corridors" in payload
    ids = {entry["id"] for entry in payload["corridors"]}
    assert any(item.startswith("one-way-r5-") for item in ids)
    assert "outbound-right-wall" in ids
    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["corridors"]
    assert dashboard["controlSummary"]["corridorManagerService"] == "corridor_reservation_v1"


def test_take_release_robot_via_api() -> None:
    response = client.post("/robots/0/take")
    assert response.status_code == 200
    payload = response.json()
    held = next(entry for entry in payload["robots"] if entry["id"] == 0)
    assert held["controlMode"] == "arcade"
    assert held["arcadeHeld"] is True
    assert payload["arcadeHeldRobotId"] == 0
    assert simulation.robots[0].control_mode == "arcade"

    released = client.post("/robots/0/release")
    assert released.status_code == 200
    held = next(entry for entry in released.json()["robots"] if entry["id"] == 0)
    assert held["controlMode"] == "wcs"
    assert held["arcadeHeld"] is False
    assert simulation.robots[0].control_mode == "wcs"


def test_take_robot_zero_does_not_crash_the_sim() -> None:
    simulation.reset()
    simulation.take_robot(0)
    simulation.step_raw(20)
    frame = simulation.frame_snapshot()
    assert frame["currentTick"] == 20
    assert len(frame["robots"]) == 12
    assert any(entry["id"] == 0 and entry["arcadeHeld"] for entry in frame["robots"])


def test_arcade_command_and_others_replan_around_occupied_cell() -> None:
    simulation.reset()
    _clear_background_workload()
    held, other = simulation.robots[:2]
    held.cell = {"col": 20, "row": 8}
    held.path = [dict(held.cell)]
    held.planned_path = list(held.path)
    held.state = "IDLE"
    other.cell = {"col": 18, "row": 8}
    other.path = [dict(other.cell)]
    other.planned_path = list(other.path)
    other.state = "TO_DROPOFF"
    other.carrying_package_id = "PKG-AROUND"

    _assign_retrieve_dropoff(other, {"col": 18, "row": 8}, {"col": 24, "row": 8}, task_suffix="AROUND")
    simulation.take_robot(held.id)
    result = simulation.command_robot(held.id, direction="east")
    assert result["accepted"] is True
    assert result["cell"] == {"col": 21, "row": 8}

    occupied = {(held.cell["col"], held.cell["row"])}
    if len(held.path) > 1:
        occupied.add((held.path[1]["col"], held.path[1]["row"]))
    simulation._replan_all_robots()
    planned = other.planned_path or other.path
    assert planned, "other robot should have a planned path"
    assert not any((cell["col"], cell["row"]) in occupied for cell in planned[1:])


def test_arcade_cannot_ghost_through_racks_or_reverse_one_way() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 20, "row": 5}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    simulation.take_robot(robot.id)

    from backend.simulation.arcade import ArcadeError

    try:
        simulation.command_robot(robot.id, cell={"col": 22, "row": 4})
        raise AssertionError("expected rack ghost to fail")
    except ArcadeError as exc:
        assert exc.status_code == 400

    try:
        simulation.command_robot(robot.id, direction="east")
        raise AssertionError("expected one-way reverse to fail")
    except ArcadeError as exc:
        assert exc.status_code == 400


def test_charge_stagger_limits_same_column_approach() -> None:
    simulation.reset()
    _clear_background_workload()
    col12 = [robot for robot in simulation.robots if robot.home_cell["col"] == 12]
    assert len(col12) >= 3
    for robot in col12:
        robot.cell = {"col": 10, "row": 20}
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.battery_level = 12.0
        robot.battery_status = "critical"
        robot.health_status = "low_battery"
        robot.task_id = ""
        robot.state = "IDLE"
    simulation._dispatch_charging_and_maintenance()
    approaching = [
        robot
        for robot in col12
        if robot.state == "TO_CHARGE" and robot.cell != robot.charging_assignment
    ]
    assert len(approaching) <= 1
    assert all(robot.charging_assignment == robot.home_cell for robot in col12)


def test_corridor_labels_use_the_cell_names_printed_on_the_map(sim) -> None:
    corridor = next(entry for entry in sim._corridor_manager().corridors if entry.kind == "one_way")
    assert corridor.cells[0] == {"col": 12, "row": 5}
    assert corridor.label == "one-way aisle M6 to O6, westbound"
