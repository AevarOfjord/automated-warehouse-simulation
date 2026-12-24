"""Rules that keep the fleet moving: right of way, clearing the way, and direct-to-order picks."""
from __future__ import annotations

import pytest

from backend.simulation.engine import OUTBOUND_ROBOT_RESERVE, TaskRecord


def _cell(col: int, row: int) -> dict:
    return {"col": col, "row": row}


def _quiet_floor(sim) -> None:
    """No work, and every robot parked at home."""
    sim.tasks.clear()
    sim.stow_ready_queue.clear()
    sim.waiting_inbound.clear()
    sim.waiting_outbound.clear()
    sim.outbound_queue.clear()
    for robot in sim.robots:
        robot.path = [dict(robot.cell)]


def _drive(sim, robot, *cells: tuple[int, int], state: str = "TO_DROPOFF", loaded: bool = False) -> None:
    """Put a robot on the first cell, about to move along the rest on the next tick."""
    robot.path = [_cell(*cell) for cell in cells]
    robot.cell = dict(robot.path[0])
    robot.state = state
    robot.carrying_package_id = "PKG-LOAD" if loaded else ""
    robot.move_timer = sim._ticks_per_cell_for_robot(robot) - 1


def _cells(sim) -> list[tuple[int, int]]:
    return [(robot.cell["col"], robot.cell["row"]) for robot in sim.robots]


def test_follower_does_not_enter_the_cell_of_a_robot_told_to_wait(sim) -> None:
    _quiet_floor(sim)
    lead, follower, parked = sim.robots[:3]
    parked.cell = _cell(20, 9)
    parked.path = [dict(parked.cell)]
    _drive(sim, lead, (20, 10), (20, 9))
    _drive(sim, follower, (20, 11), (20, 10))
    # The follower is looked at first, while the lead still seems about to leave.
    sim.robots[:3] = [follower, lead, parked]

    sim._advance_robots()

    assert lead.cell == _cell(20, 10)
    assert follower.cell == _cell(20, 11)


@pytest.mark.parametrize("seed", [1, 2])
def test_robots_never_share_a_cell(sim, seed) -> None:
    sim.reset(seed=seed)
    for _ in range(900):
        sim.step_raw(1)
        cells = _cells(sim)
        assert len(set(cells)) == len(cells), f"two robots on one cell at tick {sim.current_tick}"


def test_recovered_robots_get_separate_cells(sim) -> None:
    _quiet_floor(sim)
    for robot in sim.robots[:6:2]:  # even ids all prefer the same maintenance bay
        robot.cell = _cell(20 + robot.id, 19)
        robot.path = [dict(robot.cell)]
        sim._set_robot_health(robot, "stuck", "stuck", 1)
    sim.current_tick += 5

    sim._recover_robots()

    cells = _cells(sim)
    assert len(set(cells)) == len(cells)


def test_robot_in_front_is_not_held_by_a_reservation_from_behind(sim) -> None:
    """The robot behind reserved the choke cell, but it cannot get there before the one in front."""
    _quiet_floor(sim)
    behind, front = sim.robots[:2]
    _drive(sim, behind, (15, 12), (14, 12), (13, 12), (12, 12), loaded=True)
    _drive(sim, front, (13, 12), (12, 12), state="TO_PICKUP")
    assert sim._active_choke_reservation_map()[(12, 12)] == behind.id

    sim._advance_robots()

    assert front.cell == _cell(12, 12)


def test_robots_deliver_side_by_side_on_the_outbound_wall(sim) -> None:
    _quiet_floor(sim)
    first, second = sim.robots[:2]
    _drive(sim, first, (33, 8), (34, 8), loaded=True)
    _drive(sim, second, (33, 9), (34, 9), loaded=True)

    sim._advance_robots()

    assert (first.cell, second.cell) == (_cell(34, 8), _cell(34, 9))


def test_robots_that_hold_each_others_aisle_segment_trade_places(sim) -> None:
    _quiet_floor(sim)
    down, up = sim.robots[:2]
    _drive(sim, down, (27, 12), (27, 13), loaded=True)
    _drive(sim, up, (29, 13), (29, 12), loaded=True)

    sim._advance_robots()

    assert (down.cell, up.cell) == (_cell(27, 13), _cell(29, 12))


def test_idle_robot_clears_the_goal_of_a_working_robot(sim) -> None:
    _quiet_floor(sim)
    worker, idle = sim.robots[:2]
    _drive(sim, worker, (18, 17), (17, 17), (17, 16), loaded=True)
    idle.cell = _cell(17, 16)
    idle.path = [dict(idle.cell)]
    sim.waiting_inbound.append("PKG-WAITING")  # work is pending, so idle robots stay on the floor

    sim._evacuate_idle_hotspot_robots()

    assert len(idle.path) > 1
    assert idle.path[-1] not in worker.path
    assert sim._goal_for_robot(idle) == idle.path[-1]


def test_robot_on_its_way_to_charge_keeps_its_route(sim) -> None:
    _quiet_floor(sim)
    robot = sim.robots[0]
    robot.cell = _cell(20, 20)
    robot.path = [dict(robot.cell)]
    robot.battery_level = 25.0
    robot.health_status = "low_battery"
    sim._dispatch_charging_and_maintenance()
    assert robot.state == "TO_CHARGE"
    # A different but valid route from the fleet planner must survive the next tick.
    planned = [_cell(20, 20), _cell(20, 19), *robot.path]
    robot.path = planned

    sim._dispatch_charging_and_maintenance()

    assert robot.path is planned


def _add_store_tasks(sim, count: int) -> None:
    for index in range(count):
        sim._register_task(
            TaskRecord(
                id=f"store-{index}",
                type="STORE",
                item_type="A",
                package_id=f"PKG-{index}",
                pickup_options=[_cell(7, index)],
                deposit_options=[_cell(12, index)],
            )
        )


def test_outbound_robots_help_with_put_away_but_keep_a_reserve(sim) -> None:
    _quiet_floor(sim)
    _add_store_tasks(sim, 12)

    sim._assign_pending_tasks()

    free = [robot for robot in sim.robots if not robot.task_id]
    assert len(free) == OUTBOUND_ROBOT_RESERVE
    assert {robot.dispatch_role for robot in free} == {"outbound"}


def _released_order_for_item_in_bin(sim):
    """An order for an item that is out of rack stock, with one package waiting in a bin."""
    _quiet_floor(sim)
    for rack in sim.primary_racks:
        for slot in rack["slots"]:
            if slot["itemType"] == "A":
                slot["packageId"] = None
    package = sim._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-5"
    sim.bin_queues["BIN-5"] = [package.id]
    sim.stow_ready_queue.append(package.id)
    sim._generate_store_tasks()
    order = sim._new_order("A")
    order.target_dock_id = "SHIP-1"
    sim.outbound_queue.append(order)
    return order, package


def test_out_of_stock_order_is_served_straight_from_the_bin(sim) -> None:
    order, package = _released_order_for_item_in_bin(sim)
    store_task = sim.tasks[0]
    assert store_task.type == "STORE"

    sim._generate_retrieve_tasks()

    (task,) = sim.tasks
    assert (task.type, task.package_id, task.order_id) == ("CROSS_DOCK", package.id, order.id)
    assert task.pickup_options == [sim.bin_definitions["BIN-5"]["pickupFace"]]
    assert sim._slot_by_id[store_task.target_slot_id]["reserved"] is False

    for _ in range(900):
        sim.step_raw(1)
        if order.status == "shipped":
            break
    assert order.status == "shipped"
    assert package.id not in sim.stow_ready_queue
    assert package.id not in sim.bin_queues["BIN-5"]


def test_put_away_already_under_way_is_not_diverted(sim) -> None:
    _, _ = _released_order_for_item_in_bin(sim)
    sim._assign_pending_tasks()

    sim._generate_retrieve_tasks()

    assert [task.type for task in sim.tasks] == ["STORE"]
