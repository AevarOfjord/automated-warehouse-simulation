"""What the map draws: robots glide along the grid, and dock packages lie where workers take them."""

from __future__ import annotations

import math

import pytest

from backend.simulation.engine import CELL_SIZE, WarehouseSimulation


def _drawn(sim: WarehouseSimulation) -> dict[int, tuple[float, float]]:
    return {robot["id"]: (robot["pixelPos"]["x"], robot["pixelPos"]["y"]) for robot in sim.frame_snapshot()["robots"]}


@pytest.mark.parametrize("seed", [7, 1337])
def test_robots_never_skip_cut_corners_or_overlap(seed: int) -> None:
    sim = WarehouseSimulation()
    sim.reset(seed=seed, scenario_id="normal_day", policy_id="balanced")
    before = _drawn(sim)
    for _ in range(1500):
        sim.step_raw()
        now = _drawn(sim)
        for robot_id, (x, y) in now.items():
            on_line = [abs((value / CELL_SIZE) % 1 - 0.5) < 0.01 for value in (x, y)]
            assert any(on_line), f"R{robot_id} is between grid lines at {(x, y)}"
            assert sim.navigability[int(y // CELL_SIZE)][int(x // CELL_SIZE)]
            moved = math.dist((x, y), before[robot_id])
            taken_to_bay = sim.robots[robot_id].cell in sim.warehouse["maintenanceArea"]["serviceCells"]
            assert moved <= CELL_SIZE * 0.6 or taken_to_bay, f"R{robot_id} jumped {moved} px"
        places = list(now.values())
        for index, place in enumerate(places):
            assert all(math.dist(place, other) >= CELL_SIZE / 2 for other in places[:index])
        before = now


def test_a_robot_driven_by_hand_moves_on_the_first_tick(sim) -> None:
    robot = sim.robots[0]
    sim.step_raw()
    sim.arcade.take(sim, robot.id)
    col, row = robot.cell["col"], robot.cell["row"]
    target = next(
        cell
        for cell in ({"col": col + 1, "row": row}, {"col": col - 1, "row": row}, {"col": col, "row": row - 1})
        if sim.navigability[cell["row"]][cell["col"]] and not sim._occupied_by_other(robot.id, cell)
    )
    start = _drawn(sim)[robot.id]
    sim.arcade.command(sim, robot.id, cell=target)
    sim.step_raw()
    assert _drawn(sim)[robot.id] != start


def test_dock_packages_report_the_cell_a_worker_takes_them_from(sim) -> None:
    for _ in range(400):
        sim.step_raw()
        for item in sim.frame_snapshot()["inboundQueue"]:
            assert item["cell"] == sim._truck_delivery_cell_for_package(item["id"])
        if any(item["cell"] for item in sim.frame_snapshot()["inboundQueue"]):
            return
    raise AssertionError("no package was unloaded")
