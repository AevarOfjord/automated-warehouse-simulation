"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

def test_deterministic_stall_stress_scenario_exposes_repeated_blockage_diagnostics() -> None:
    simulation.reset()
    simulation.tasks.clear()

    blocker = simulation.robots[0]
    stalled = simulation.robots[1]

    blocker.cell = {"col": 16, "row": 17}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"

    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_stall_trace",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        pickup_cell={"col": 17, "row": 17},
        deposit_cell={"col": 15, "row": 17},
        assigned_robot_id=stalled.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)

    stalled.cell = {"col": 17, "row": 17}
    stalled.task_id = task.id
    stalled.state = "TO_DROPOFF"
    stalled.carrying_package_id = package.id
    stalled.path = [dict(stalled.cell), {"col": 16, "row": 17}, {"col": 15, "row": 17}]
    stalled.planned_path = list(stalled.path)
    stalled.move_timer = simulation._ticks_per_cell_for_robot(stalled) - 1

    blocked_ticks_trace = []
    state_trace = []
    reason_trace = []
    goal_trace = []

    for tick in range(1, BLOCKED_THRESHOLD_TICKS + 1):
        simulation.current_tick = tick
        simulation._advance_robots()
        snapshot = simulation.frame_snapshot()
        observed = next(entry for entry in snapshot["robots"] if entry["id"] == stalled.id)
        blocked_ticks_trace.append(observed["health"]["blockedTicks"])
        state_trace.append(observed["state"])
        reason_trace.append(observed["blockageReason"])
        goal_trace.append(observed["goalCell"])

    assert blocked_ticks_trace == list(range(1, BLOCKED_THRESHOLD_TICKS + 1))
    assert all(state == "TO_DROPOFF" for state in state_trace)
    assert all(reason == "stuck in aisle" for reason in reason_trace)
    assert all(goal == {"col": 15, "row": 17} for goal in goal_trace)

    final_snapshot = simulation.frame_snapshot()
    final_robot = next(entry for entry in final_snapshot["robots"] if entry["id"] == stalled.id)
    assert final_robot["health"]["status"] == "blocked"
    assert final_robot["assignedTaskId"] == task.id
    assert final_robot["goalCell"] == {"col": 15, "row": 17}

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] >= BLOCKED_THRESHOLD_TICKS
    assert dashboard["trafficSummary"]["waitTicks"] >= BLOCKED_THRESHOLD_TICKS
    assert any(
        cell["col"] == stalled.cell["col"] and cell["row"] == stalled.cell["row"]
        for cell in dashboard["congestionHeatmap"]
    )


def test_right_wall_multi_robot_hotspot_load_keeps_blockage_bounded() -> None:
    simulation.reset()
    _clear_background_workload()

    blocker, lead, middle, tail, intruder = simulation.robots[:5]

    blocker.cell = {"col": 34, "row": 18}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"
    blocker.move_timer = simulation._ticks_per_cell_for_robot(blocker) - 1

    for robot, pickup, deposit in (
        (lead, {"col": 33, "row": 18}, {"col": 34, "row": 18}),
        (middle, {"col": 33, "row": 19}, {"col": 34, "row": 19}),
        (tail, {"col": 33, "row": 20}, {"col": 34, "row": 20}),
    ):
        _assign_retrieve_dropoff(robot, pickup, deposit, task_suffix="right_wall_load")

    intruder.cell = {"col": 33, "row": 22}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 22}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    intruder_blocked_trace = []

    for tick in range(1, 10):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        simulation.control_system.maybe_replan()
        intruder_blocked_trace.append(intruder.blocked_ticks)

    assert blocker.cell["row"] == 17
    assert (blocker.cell["col"], blocker.cell["row"]) not in simulation._choke_points()
    assert lead.cell == {"col": 34, "row": 18}
    assert middle.cell == {"col": 34, "row": 19}
    assert tail.cell == {"col": 34, "row": 20}
    assert all(robot.health_status == "ok" for robot in (blocker, lead, middle, tail, intruder))
    assert max(intruder_blocked_trace) == 1
    assert intruder.last_blockage_reason in {"yielding from choke point", "stuck in aisle"}

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 1
    assert dashboard["trafficSummary"]["waitTicks"] == 1
    assert any(cell["col"] == 34 and 18 <= cell["row"] <= 20 for cell in dashboard["congestionHeatmap"])


def test_support_boundary_load_keeps_lower_priority_robot_from_escalating() -> None:
    simulation.reset()
    _clear_background_workload()

    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 12, "row": 25}
    owner.path = [dict(owner.cell), {"col": 13, "row": 25}, {"col": 14, "row": 25}, {"col": 15, "row": 25}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-SUPPORT-BOUND"
    owner.state = "TO_DROPOFF"
    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1

    intruder.cell = {"col": 12, "row": 24}
    intruder.path = [dict(intruder.cell), {"col": 12, "row": 25}, {"col": 13, "row": 25}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    blocked_trace = []
    health_trace = []

    for tick in range(1, 15):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        simulation.control_system.maybe_replan()
        blocked_trace.append(intruder.blocked_ticks)
        health_trace.append(intruder.health_status)

    assert owner.cell in ({"col": 13, "row": 25}, {"col": 12, "row": 25}, {"col": 12, "row": 26}, {"col": 13, "row": 26})
    assert intruder.cell == {"col": 12, "row": 24}
    assert max(blocked_trace) == 1
    assert set(health_trace) == {"ok"}
    assert intruder.last_blockage_reason == "yielding from choke point"

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 1
    assert dashboard["trafficSummary"]["waitTicks"] == 1


def test_charging_assignments_use_fixed_home_cells() -> None:
    sim = WarehouseSimulation()
    try:
        charging_candidates = sim.robots[:6]
        for index, robot in enumerate(charging_candidates):
            robot.battery_level = 10 + index
            robot.battery_status = "low"
            robot.health_status = "low_battery"
            robot.task_id = ""
            robot.state = "IDLE"
        sim._dispatch_charging_and_maintenance()
    finally:
        sim.close()

    for robot in charging_candidates:
        assert robot.charging_assignment == robot.home_cell
        assert robot.charging_queue_assignment is None


def test_worker_on_target_cell_blocks_robot_motion() -> None:
    robot = simulation.robots[0]
    blocker = simulation.workers[0]
    robot.cell = {"col": 1, "row": 25}
    robot.path = [dict(robot.cell), {"col": 1, "row": 26}]
    robot.planned_path = list(robot.path)
    robot.move_timer = simulation._ticks_per_cell_for_robot(robot) - 1
    blocker.cell = {"col": 1, "row": 26}

    simulation._advance_robots()

    assert robot.cell == {"col": 1, "row": 25}


def test_layout_initializes_twelve_unique_robot_home_cells() -> None:
    home_cells = {(robot.home_cell["col"], robot.home_cell["row"]) for robot in simulation.robots}

    assert len(simulation.robots) == 12
    assert len(home_cells) == 12
    assert home_cells == {
        (12, 26), (12, 25), (12, 24), (12, 23),
        (15, 26), (15, 25), (15, 24), (15, 23),
        (18, 26), (18, 25), (18, 24), (18, 23),
    }


def test_ready_chain_moves_commit_together_without_false_blocking() -> None:
    simulation.reset()
    first, second = simulation.robots[:2]

    first.cell = {"col": 16, "row": 7}
    second.cell = {"col": 17, "row": 7}
    first.path = [dict(first.cell), {"col": 17, "row": 7}]
    second.path = [dict(second.cell), {"col": 18, "row": 7}]
    first.planned_path = list(first.path)
    second.planned_path = list(second.path)
    first.move_timer = TICKS_PER_CELL - 1
    second.move_timer = TICKS_PER_CELL - 1

    simulation._advance_robots()

    assert first.cell == {"col": 17, "row": 7}
    assert second.cell == {"col": 18, "row": 7}
    assert first.move_timer == 0
    assert second.move_timer == 0


def test_robot_motion_priority_rank_follows_conflict_rule_order() -> None:
    simulation.reset()
    carrying, outbound, inbound, charging = simulation.robots[:4]

    carrying.carrying_package_id = "PKG-CARRY"

    outbound_task = TaskRecord(id="TASK-OUT", type="RETRIEVE", item_type="A", package_id="PKG-OUT")
    inbound_task = TaskRecord(id="TASK-IN", type="STORE", item_type="B", package_id="PKG-IN")
    simulation.tasks.extend([outbound_task, inbound_task])
    outbound.task_id = outbound_task.id
    outbound.state = "TO_PICKUP"
    inbound.task_id = inbound_task.id
    inbound.state = "TO_PICKUP"
    charging.state = "TO_CHARGE"

    ranks = {
        carrying.id: simulation._robot_motion_priority_rank(carrying),
        outbound.id: simulation._robot_motion_priority_rank(outbound),
        inbound.id: simulation._robot_motion_priority_rank(inbound),
        charging.id: simulation._robot_motion_priority_rank(charging),
    }

    assert ranks[carrying.id] < ranks[outbound.id] < ranks[inbound.id] < ranks[charging.id]


def test_same_cell_conflict_gives_priority_to_robot_carrying_package() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 15, "row": 17}
    low.cell = {"col": 17, "row": 17}
    high.path = [dict(high.cell), {"col": 16, "row": 17}]
    low.path = [dict(low.cell), {"col": 16, "row": 17}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 16, "row": 17}
    assert low.cell == {"col": 17, "row": 17}
    assert low.blocked_ticks >= 1


def test_chokepoint_same_cell_conflict_assigns_refuge_path_to_loser() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 11, "row": 25}
    low.cell = {"col": 13, "row": 25}
    high.path = [dict(high.cell), {"col": 12, "row": 25}]
    low.path = [dict(low.cell), {"col": 12, "row": 25}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 12, "row": 25}
    assert low.cell == {"col": 13, "row": 25}
    assert low.blocked_ticks >= 1
    assert low.last_blockage_reason == "yielding from choke point"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 12, "row": 25}
    assert (low.path[-1]["col"], low.path[-1]["row"]) not in simulation._choke_points()


def test_chokepoint_head_on_swap_assigns_backout_path_to_lower_priority_robot() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 11, "row": 25}
    low.cell = {"col": 12, "row": 25}
    high.path = [dict(high.cell), {"col": 12, "row": 25}]
    low.path = [dict(low.cell), {"col": 11, "row": 25}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 11, "row": 25}
    assert low.cell == {"col": 12, "row": 25}
    assert high.blocked_ticks >= 1
    assert low.blocked_ticks >= 1
    assert high.last_blockage_reason == "stuck in aisle"
    assert low.last_blockage_reason == "yielding from choke point"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 11, "row": 25}
    assert (low.path[-1]["col"], low.path[-1]["row"]) not in simulation._choke_points()


def test_non_chokepoint_head_on_deadlock_assigns_recovery_path_to_lower_priority_robot() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 20, "row": 9}
    low.cell = {"col": 21, "row": 9}
    high.path = [dict(high.cell), {"col": 21, "row": 9}]
    low.path = [dict(low.cell), {"col": 20, "row": 9}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 20, "row": 9}
    assert low.cell == {"col": 21, "row": 9}
    assert high.blocked_ticks >= 1
    assert low.blocked_ticks >= 1
    assert high.last_blockage_reason == "stuck in aisle"
    assert low.last_blockage_reason == "deadlock recovery"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 20, "row": 9}
    assert (low.path[-1]["col"], low.path[-1]["row"]) != (21, 9)


def test_deadlock_recovery_prefers_robot_with_more_deadline_slack() -> None:
    simulation.reset()
    urgent, slack = simulation.robots[:2]

    urgent.cell = {"col": 20, "row": 9}
    slack.cell = {"col": 21, "row": 9}
    urgent.path = [dict(urgent.cell), {"col": 21, "row": 9}]
    slack.path = [dict(slack.cell), {"col": 20, "row": 9}]
    urgent.planned_path = list(urgent.path)
    slack.planned_path = list(slack.path)
    urgent.state = "TO_PICKUP"
    slack.state = "TO_PICKUP"
    urgent.task_id = "task_urgent_deadlock"
    slack.task_id = "task_slack_deadlock"
    urgent.current_task_deadline_tick = simulation.current_tick + 5
    slack.current_task_deadline_tick = simulation.current_tick + 50
    urgent.move_timer = simulation._ticks_per_cell_for_robot(urgent) - 1
    slack.move_timer = simulation._ticks_per_cell_for_robot(slack) - 1

    simulation._advance_robots()

    assert urgent.last_blockage_reason == "stuck in aisle"
    assert slack.last_blockage_reason == "deadlock recovery"
    assert len(slack.path) > 1
    assert slack.path[-1] != {"col": 20, "row": 9}


def test_wait_cycle_detection_finds_multi_robot_cycle() -> None:
    simulation.reset()

    cycles = simulation._wait_cycles({1: 2, 2: 3, 3: 1, 4: 5})

    normalized = {tuple(sorted(cycle)) for cycle in cycles}
    assert normalized == {(1, 2, 3)}


def test_deadlock_recovery_prevents_traffic_induced_stuck_under_repeated_head_on_conflict() -> None:
    simulation.reset()
    lead, yield_robot = simulation.robots[:2]

    lead.cell = {"col": 20, "row": 9}
    yield_robot.cell = {"col": 21, "row": 9}
    lead.path = [dict(lead.cell), {"col": 21, "row": 9}]
    yield_robot.path = [dict(yield_robot.cell), {"col": 20, "row": 9}]
    lead.planned_path = list(lead.path)
    yield_robot.planned_path = list(yield_robot.path)
    lead.carrying_package_id = "PKG-LEAD"
    lead.state = "TO_DROPOFF"
    yield_robot.state = "TO_CHARGE"
    lead.move_timer = simulation._ticks_per_cell_for_robot(lead) - 1
    yield_robot.move_timer = simulation._ticks_per_cell_for_robot(yield_robot) - 1

    lead_trace = []
    yield_trace = []
    for tick in range(STUCK_THRESHOLD_TICKS - 1):
        simulation.current_tick = tick + 1
        simulation._advance_robots()
        lead_trace.append((dict(lead.cell), lead.health_status, lead.last_blockage_reason))
        yield_trace.append((dict(yield_robot.cell), yield_robot.health_status, yield_robot.last_blockage_reason))

    assert lead.health_status != "stuck"
    assert yield_robot.health_status != "stuck"
    assert lead.state != "OFFLINE"
    assert yield_robot.state != "OFFLINE"
    assert any(reason == "deadlock recovery" for _, _, reason in yield_trace)
    assert any(cell != {"col": 21, "row": 9} for cell, _, _ in yield_trace)
    assert any(cell == {"col": 21, "row": 9} for cell, _, _ in lead_trace)


def test_lower_priority_robot_cannot_enter_future_reserved_right_wall_choke_cell() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 33, "row": 18}
    owner.path = [
        dict(owner.cell),
        {"col": 34, "row": 18},
        {"col": 34, "row": 19},
        {"col": 34, "row": 20},
    ]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-OWNER"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 33, "row": 19}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 19}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 34, "row": 18}
    assert intruder.cell == {"col": 33, "row": 19}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 34, "row": 19}
    assert (intruder.path[-1]["col"], intruder.path[-1]["row"]) not in simulation._choke_points()


def test_lower_priority_robot_cannot_enter_owned_right_wall_segment_at_boundary() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 34, "row": 18}
    owner.path = [dict(owner.cell), {"col": 34, "row": 19}, {"col": 34, "row": 20}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-OWNER-SEG"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 33, "row": 22}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 22}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 34, "row": 19}
    assert intruder.cell == {"col": 33, "row": 22}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 34, "row": 22}


def test_lower_priority_robot_cannot_enter_owned_support_segment_at_boundary() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 12, "row": 25}
    owner.path = [dict(owner.cell), {"col": 13, "row": 25}, {"col": 14, "row": 25}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-SUPPORT-OWNER"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 12, "row": 24}
    intruder.path = [dict(intruder.cell), {"col": 12, "row": 25}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 13, "row": 25}
    assert intruder.cell == {"col": 12, "row": 24}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 12, "row": 25}


def test_robot_must_reach_pickup_cell_before_picking() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    robot = simulation.robots[0]
    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)
    simulation._generate_retrieve_tasks()
    task = next(task for task in simulation.tasks if task.order_id == order.id)

    task.pickup_cell = {"col": 3, "row": 14}
    task.deposit_cell = {"col": 4, "row": 8}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    simulation._robot_tick(robot)

    assert robot.state == "TO_PICKUP"
    assert robot.action_timer == 0
    assert task.package_id in simulation.packages
    assert robot.carrying_package_id == ""


def test_hotspot_choke_cells_carry_higher_congestion_cost_than_neutral_corridor_cells() -> None:
    simulation.reset()
    neutral_cost = simulation._cell_congestion_cost(
        {"col": 20, "row": 16},
        {"col": 20, "row": 16},
        0,
        zone_load={},
    )
    hotspot_cost = simulation._cell_congestion_cost(
        {"col": 33, "row": 18},
        {"col": 34, "row": 18},
        0,
        zone_load={},
    )
    support_cost = simulation._cell_congestion_cost(
        {"col": 12, "row": 24},
        {"col": 12, "row": 25},
        0,
        zone_load={},
    )

    assert hotspot_cost > neutral_cost
    assert support_cost > neutral_cost


def test_dispatch_reserves_one_task_slot_under_multi_robot_charge_pressure() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 2

    healthy_robot = simulation.robots[0]
    healthy_robot.cell = {"col": 7, "row": 20}
    healthy_robot.path = [dict(healthy_robot.cell)]
    healthy_robot.planned_path = list(healthy_robot.path)

    for robot in simulation.robots[1:3]:
        robot.cell = {"col": 5, "row": 25}
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.battery_level = 21.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "low_battery"
        robot.health_fault = "low_battery"

    for robot in simulation.robots[3:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    for index in range(3):
        simulation._register_task(
            TaskRecord(
                id=f"task_store_charge_reserve_{index}",
                type="STORE",
                item_type="A",
                package_id=f"PKG-S-{index}",
                pickup_options=[{"col": 7, "row": 20}],
                deposit_options=[{"col": 8 + index, "row": 20}],
                created_at=simulation.current_tick + index,
            )
        )

    assert simulation._effective_task_assignment_capacity() == 1

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assert len(assigned) == 1
    assert healthy_robot.task_id == assigned[0].id


def test_safe_low_battery_robot_keeps_store_work_instead_of_charging_home() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 1

    robot = simulation.robots[0]
    robot.cell = {"col": 7, "row": 20}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 34.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    for other in simulation.robots[1:]:
        other.state = "CHARGING"
        other.battery_status = "charging"

    package = simulation._new_package("A", "STOW_READY", inventory_state="staged")
    package.queue_entered_at = simulation.current_tick
    simulation.stow_ready_queue.append(package.id)
    simulation.waiting_inbound.append(package.id)
    simulation._register_task(
        TaskRecord(
            id="task_safe_low_battery_store",
            type="STORE",
            item_type="A",
            package_id=package.id,
            pickup_options=[{"col": 7, "row": 20}],
            deposit_options=[{"col": 8, "row": 20}],
            created_at=simulation.current_tick,
        )
    )

    simulation.control_system.fleet_dispatch_service.dispatch(simulation)

    task = simulation._get_task("task_safe_low_battery_store")
    assert task is not None
    assert task.status == "ASSIGNED"
    assert task.assigned_robot_id == robot.id
    assert robot.task_id == task.id
    assert robot.state == "TO_PICKUP"
    assert robot.charging_assignment is None
    assert robot.charging_queue_assignment is None


def test_low_battery_robot_diverts_to_charge_and_recovers() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 30, "row": 5}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 15.0

    simulation._update_robot_energy_and_health()
    simulation._dispatch_charging_and_maintenance()

    assert robot.health_status == "low_battery"
    assert robot.state == "TO_CHARGE"
    assert robot.charging_assignment is not None
    assert robot.charging_assignment == robot.home_cell

    robot.cell = dict(robot.charging_assignment)
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    simulation._dispatch_charging_and_maintenance()
    assert robot.state == "CHARGING"

    robot.battery_level = 90.0
    simulation._update_robot_energy_and_health()
    simulation._dispatch_charging_and_maintenance()
    assert robot.health_status == "ok"
    assert robot.state == "IDLE"


def test_low_battery_robot_with_safe_margin_is_assignment_feasible() -> None:
    simulation.reset()
    _clear_background_workload()

    robot = simulation.robots[0]
    robot.cell = {"col": 7, "row": 20}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 34.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    pickup = {"col": 7, "row": 20}
    dropoff = {"col": 8, "row": 20}

    assert simulation._robot_can_accept_task_before_charge(robot, pickup, dropoff) is True


def test_low_battery_robot_without_safe_margin_is_not_assignment_feasible_and_gets_charge_target() -> None:
    simulation.reset()
    _clear_background_workload()

    robot = simulation.robots[0]
    robot.cell = {"col": 5, "row": 25}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 21.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    pickup = {"col": 28, "row": 4}
    dropoff = {"col": 4, "row": 23}

    assert simulation._robot_can_accept_task_before_charge(robot, pickup, dropoff) is False

    simulation._dispatch_charging_and_maintenance()

    assert robot.task_id == ""
    assert robot.state == "TO_CHARGE"
    assert robot.charging_assignment is not None or robot.charging_queue_assignment is not None


def test_low_battery_robot_uses_queue_cell_when_all_chargers_are_full() -> None:
    simulation.reset()
    _clear_background_workload()

    service_cells = simulation._charging_service_cells()
    for robot, service_cell in zip(simulation.robots, service_cells):
        robot.cell = dict(service_cell)
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.state = "CHARGING"
        robot.battery_level = 50.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "charging"
        robot.health_fault = "charging"
        robot.charging_assignment = dict(service_cell)
        robot.charging_queue_assignment = None

    candidate = RobotRecord(
        id=99,
        color="#111111",
        cell={"col": 30, "row": 25},
        home_cell={"col": 12, "row": 26},
        battery_level=18.0,
        battery_status=simulation._battery_status_for_level(18.0),
        health_status="low_battery",
        health_fault="low_battery",
        path=[{"col": 30, "row": 25}],
        planned_path=[{"col": 30, "row": 25}],
    )
    simulation.robots.append(candidate)

    simulation._dispatch_charging_and_maintenance()

    assert candidate.state == "TO_CHARGE"
    assert candidate.charging_assignment is None
    assert candidate.charging_queue_assignment is not None
    assert candidate.charging_queue_assignment == {"col": 11, "row": 26}


def test_support_route_avoids_stationary_robot_in_charging_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    blocker = simulation.robots[1]

    mover.cell = {"col": 11, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    blocker.cell = {"col": 15, "row": 26}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"

    path = simulation._route_avoiding_stationary_robots(mover, {"col": 18, "row": 26})

    assert path[0] == {"col": 11, "row": 26}
    assert path[-1] == {"col": 18, "row": 26}
    assert {"col": 15, "row": 26} not in path[1:]


def test_charge_route_enters_home_cell_from_same_column_access_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    mover.cell = {"col": 10, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    goal = {"col": 12, "row": 26}
    path = simulation._route_avoiding_stationary_robots(mover, goal)

    assert path[-1] == goal
    assert len(path) >= 2
    assert path[-2] == {"col": 11, "row": 26}


def test_idle_parking_does_not_claim_charging_spot_occupied_by_other_robot() -> None:
    simulation.reset()
    parked = simulation.robots[0]
    mover = simulation.robots[1]

    parked.cell = {"col": 12, "row": 26}
    parked.path = [dict(parked.cell)]
    parked.planned_path = list(parked.path)
    parked.state = "IDLE"

    mover.cell = {"col": 10, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)
    mover.state = "IDLE"

    simulation._park_idle_robots()

    assert mover.path[-1] != {"col": 12, "row": 26}
    assert mover.path[-1] == mover.home_cell


def test_idle_robots_do_not_park_while_stow_backlog_exists() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 18, "row": 20}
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

    simulation._park_idle_robots()

    assert robot.path == [dict(robot.cell)]
    assert robot.planned_path == [dict(robot.cell)]


def test_idle_robot_on_support_chokepoint_evacuates_under_pending_work() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 12, "row": 25}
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

    assert len(robot.path) > 1
    assert robot.path[0] == {"col": 12, "row": 25}
    assert (robot.path[-1]["col"], robot.path[-1]["row"]) not in simulation._choke_points()
    assert robot.path[-1]["row"] != 26


def test_faulted_robot_releases_task_and_recovers() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.orders.clear()
    robot = simulation.robots[0]
    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)
    simulation._generate_retrieve_tasks()
    task = next(task for task in simulation.tasks if task.order_id == order.id)
    task.pickup_cell = {"col": 3, "row": 14}
    task.deposit_cell = {"col": 3, "row": 12}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.current_task_started_at = simulation.current_tick
    robot.current_task_deadline_tick = simulation.current_tick + 50

    simulation._set_robot_health(robot, "offline", "offline", 10)
    simulation._release_robot_task(robot, "offline fault")

    assert task.status == "PENDING"
    assert task.assigned_robot_id == -1
    assert robot.task_id == ""
    assert robot.health_status == "offline"

    simulation.current_tick = 10
    simulation._recover_robots()
    simulation._update_metrics()

    assert robot.health_status == "ok"
    assert robot.state == "IDLE"
    assert simulation.metrics["failureRecoveryTime"] >= 1.0


def test_no_path_to_pickup_escalates_to_task_release_and_offline() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    task = TaskRecord(
        id="task_no_path",
        type="STORE",
        item_type="A",
        package_id="pkg_no_path",
        pickup_options=[{"col": 7, "row": 6}],
        deposit_options=[{"col": 12, "row": 8}],
        pickup_cell={"col": 7, "row": 6},
        deposit_cell={"col": 12, "row": 8},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    for _ in range(STUCK_THRESHOLD_TICKS):
        simulation._robot_tick(robot)

    assert robot.state == "OFFLINE"
    assert robot.health_status == "stuck"
    assert robot.task_id == ""
    assert task.status == "PENDING"
    assert task.assigned_robot_id == -1


def test_no_path_to_dropoff_retains_payload_and_recovers_back_to_dropoff() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_no_dropoff_path",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        pickup_cell={"col": 12, "row": 8},
        deposit_cell={"col": 34, "row": 6},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.state = "TO_DROPOFF"
    robot.carrying_package_id = package.id
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    for _ in range(STUCK_THRESHOLD_TICKS):
        simulation._robot_tick(robot)

    assert robot.state == "OFFLINE"
    assert robot.health_status == "stuck"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert task.status == "ASSIGNED"
    assert task.assigned_robot_id == robot.id
    assert robot.last_blockage_reason == "no path to dropoff"

    simulation.current_tick = robot.recovery_tick
    simulation._recover_robots()

    assert robot.health_status == "ok"
    assert robot.state == "TO_DROPOFF"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert robot.last_blockage_reason == ""


def test_recovered_robot_with_payload_resumes_dropoff() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_resume_dropoff",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        order_id="ord_resume",
        source_slot_id="L1R1-1",
        pickup_cell={"col": 12, "row": 8},
        deposit_cell={"col": 34, "row": 6},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.carrying_package_id = package.id
    robot.state = "OFFLINE"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    simulation._set_robot_health(robot, "stuck", "stuck", 1)
    simulation.current_tick = robot.recovery_tick

    simulation._recover_robots()

    assert robot.health_status == "ok"
    assert robot.state == "TO_DROPOFF"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert simulation.needs_replan is True


def test_robot_move_timing_accounts_for_payload_degradation_and_slow_zones() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.path = [{"col": 20, "row": 9}, {"col": 21, "row": 9}, {"col": 22, "row": 9}]
    robot.planned_path = list(robot.path)
    simulation.warehouse["slowZones"] = [
        {"id": "TEST-SLOW", "label": "Test slow zone", "cells": [{"col": 21, "row": 9}]}
    ]
    base_ticks = simulation._ticks_per_cell_for_robot(robot)

    robot.carrying_package_id = "pkg-demo"
    robot.health_status = "degraded"
    adjusted_ticks = simulation._ticks_per_cell_for_robot(robot)

    assert base_ticks > TICKS_PER_CELL
    assert adjusted_ticks > base_ticks


def test_battery_move_drain_targets_one_thousand_cells_per_full_charge() -> None:
    assert BATTERY_MOVE_DRAIN == 0.0333
    assert BATTERY_CARRYING_DRAIN == 0.0
    assert round(100.0 / BATTERY_MOVE_DRAIN) == 3003


def test_missed_deadline_does_not_keep_a_loaded_robot_offline() -> None:
    simulation.reset()
    _clear_background_workload()
    robot = simulation.robots[0]
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(id="task_late", type="RETRIEVE", item_type="A", package_id=package.id, status="ASSIGNED")
    task.assigned_robot_id = robot.id
    simulation.tasks.append(task)
    robot.task_id = task.id
    robot.carrying_package_id = package.id
    robot.state = "OFFLINE"
    robot.health_status = "stuck"
    robot.recovery_tick = simulation.current_tick + 5
    robot.current_task_deadline_tick = max(1, simulation.current_tick)

    for _ in range(6):
        simulation.current_tick += 1
        simulation._update_robot_energy_and_health()
        simulation._recover_robots()

    assert robot.health_status == "ok"
    assert robot.state == "TO_DROPOFF"
