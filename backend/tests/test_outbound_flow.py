"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.simulation.engine import ITEM_TYPES
from backend.tests.sim_test_harness import *  # noqa: F403

def test_deterministic_right_wall_hotspot_scenario_clears_idle_blocker_without_stalling_retrieves() -> None:
    simulation.reset()
    _clear_background_workload()

    blocker, lead, follow = simulation.robots[:3]

    blocker.cell = {"col": 34, "row": 18}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"
    blocker.move_timer = simulation._ticks_per_cell_for_robot(blocker) - 1

    for robot in simulation.robots[3:]:
        robot.state = "IDLE"
        robot.task_id = ""
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)

    for robot, cell, deposit in (
        (lead, {"col": 33, "row": 18}, {"col": 34, "row": 18}),
        (follow, {"col": 33, "row": 19}, {"col": 34, "row": 19}),
    ):
        _assign_retrieve_dropoff(robot, cell, deposit, task_suffix="right_wall")

    blocker_trace = []
    lead_blocked_trace = []
    follow_blocked_trace = []

    for tick in range(1, 8):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        blocker_trace.append(dict(blocker.cell))
        lead_blocked_trace.append(lead.blocked_ticks)
        follow_blocked_trace.append(follow.blocked_ticks)

    assert blocker_trace[0] == {"col": 34, "row": 17}
    assert blocker_trace[-1] == {"col": 33, "row": 17}
    assert blocker_trace[-1] not in [{"col": 34, "row": 18}, {"col": 34, "row": 19}]
    assert (blocker_trace[-1]["col"], blocker_trace[-1]["row"]) not in simulation._choke_points()
    assert lead.cell == {"col": 34, "row": 18}
    assert follow.cell == {"col": 34, "row": 19}
    assert max(lead_blocked_trace) == 0
    assert max(follow_blocked_trace) == 0
    assert lead.last_blockage_reason == ""
    assert follow.last_blockage_reason == ""

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 0
    assert dashboard["trafficSummary"]["waitTicks"] == 0


def test_layout_marks_outbound_and_support_hotspots_as_chokepoints() -> None:
    warehouse = build_warehouse()
    choke_points = {(cell["col"], cell["row"]) for cell in warehouse["chokePoints"]}

    assert (34, 0) in choke_points
    assert (34, 18) in choke_points
    assert (34, 21) in choke_points
    assert (33, 13) in choke_points
    assert (12, 25) in choke_points
    assert (23, 25) in choke_points


def test_busy_outbound_worker_allows_package_to_continue_downstream() -> None:
    simulation.reset()

    worker_m = next(worker for worker in simulation.workers if worker.id == "worker-ship-2a")
    worker_t = next(worker for worker in simulation.workers if worker.id == "worker-ship-1b")
    held = simulation._new_package("E", "SHIPPING_WORKER", inventory_state="packed")
    worker_m.current_package_id = held.id
    worker_m.current_work_id = held.id
    worker_m.current_action = "move_to_dropoff_cell"
    worker_m.target_cell = {"col": 31, "row": 23}
    worker_m.action_from_cell = {"col": 32, "row": 22}
    worker_m.action_total_ticks = 4
    worker_m.action_remaining_ticks = 2
    worker_m.handoff_cell = {"col": 31, "row": 23}
    worker_m.state = "working"

    package = simulation._new_package("D", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.target_dock_id = "SHIP-1"
    package.target_worker_id = "worker-ship-1b"
    package.target_dock_cell = {"col": 28, "row": 23}
    first_index = simulation._outbound_conveyor_index_for_cell({"col": 32, "row": 21})
    second_index = simulation._outbound_conveyor_index_for_cell({"col": 29, "row": 21})
    assert first_index is not None and second_index is not None
    simulation.outbound_conveyor_slots[first_index] = package.id
    simulation.outbound_conveyor_cooldown = 1

    simulation._advance_outbound_flow()
    assert simulation.outbound_conveyor_slots[first_index] == package.id
    assert worker_m.current_work_id == held.id

    for _ in range((second_index - first_index) + 4):
        simulation.outbound_conveyor_cooldown = 0
        simulation._advance_outbound_flow()
        if simulation.outbound_conveyor_slots[second_index] == package.id:
            break
    assert simulation.outbound_conveyor_slots[second_index] == package.id

    for _ in range(
        DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PICK_TICKS
        + DOCK_WORKER_TURN_TICKS
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PLACE_TICKS
        + DOCK_WORKER_TURN_TICKS
        + 6
    ):
        simulation._advance_outbound_flow()
        if package.id not in simulation.packages:
            break

    assert package.id not in simulation.packages
    assert worker_t.current_package_id == ""


def test_ship2_worker_cannot_take_package_targeted_to_ship1() -> None:
    simulation.reset()

    worker_q = next(worker for worker in simulation.workers if worker.id == "worker-ship-2b")
    package = simulation._new_package("H", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.target_dock_id = "SHIP-1"
    package.target_worker_id = "worker-ship-1a"
    package.target_dock_cell = {"col": 26, "row": 23}

    q_pickup_index = simulation._outbound_conveyor_index_for_cell({"col": 34, "row": 21})
    j_pickup_index = simulation._outbound_conveyor_index_for_cell({"col": 26, "row": 21})
    assert q_pickup_index is not None and j_pickup_index is not None
    simulation.outbound_conveyor_slots[q_pickup_index] = package.id
    simulation.outbound_conveyor_cooldown = 1

    simulation._advance_outbound_flow()
    assert simulation.outbound_conveyor_slots[q_pickup_index] == package.id
    assert worker_q.current_work_id == ""

    for _ in range(
        abs(q_pickup_index - j_pickup_index)
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PICK_TICKS
        + DOCK_WORKER_TURN_TICKS
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PLACE_TICKS
        + DOCK_WORKER_TURN_TICKS
        + 8
    ):
        simulation.outbound_conveyor_cooldown = 0
        simulation._advance_outbound_flow()
        if package.id not in simulation.packages:
            break

    assert package.id not in simulation.packages


def test_outbound_line_targets_refresh_to_active_pickup_dock_and_worker() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.order_id = "ord_custom"
    simulation.outbound_conveyor_slots[0] = package.id

    order = simulation._new_order("A")
    order.id = "ord_custom"
    order.line_items[0].target_dock_id = "SHIP-2"
    order.line_items[0].target_dock_cell = {"col": 33, "row": 23}
    order.line_items[0].target_worker_id = "worker-ship-2b"
    simulation.orders[order.id] = order
    simulation.outbound_queue.append(order)

    simulation._refresh_outbound_line_targets()

    line = order.line_items[0]
    assert line.target_dock_id == "SHIP-1"
    assert line.target_dock_cell == {"col": 26, "row": 23}
    assert line.target_worker_id == "worker-ship-1a"
    assert package.target_dock_id == "SHIP-1"
    assert package.target_dock_cell == {"col": 26, "row": 23}
    assert package.target_worker_id == "worker-ship-1a"


def test_outbound_demand_creates_structured_order_records() -> None:
    simulation.reset()
    simulation.outbound_backlog.clear()
    simulation.orders.clear()

    simulation._create_outbound_order()

    assert len(simulation.outbound_backlog) == 1
    order = simulation.outbound_backlog[0]
    assert order.id in simulation.orders
    assert order.status == "backlog"
    assert order.priority in {"normal", "rush"}
    assert order.sla_tick > simulation.current_tick
    assert len(order.line_items) == 1
    assert order.line_items[0].quantity == 1
    assert order.line_items[0].allocated_quantity == 0
    assert order.line_items[0].picked_quantity == 0


def test_shipping_wave_releases_backlog_orders_and_claims_shipping_dock() -> None:
    simulation.reset()
    wave = simulation.shipping_waves[0]
    wave.release_tick = 1

    simulation.step(1)

    assert wave.state == "active"
    assert wave.assigned_dock_id in {"SHIP-1", "SHIP-2"}
    released_orders = [simulation.orders[order_id] for order_id in wave.order_ids]
    assert released_orders
    assert all(order.status in {"queued", "allocated", "picking"} for order in released_orders)
    assert all(order.target_dock_id == wave.assigned_dock_id for order in released_orders)
    simulation._refresh_dock_modes()
    assert simulation.dock_modes[wave.assigned_dock_id] == "pickup"


def test_sla_clock_starts_when_the_wave_releases() -> None:
    simulation.reset()
    wave = simulation.shipping_waves[0]
    release_tick = wave.release_tick
    assert release_tick > 1

    simulation.step(release_tick)

    assert wave.state == "active"
    for order_id in wave.order_ids:
        order = simulation.orders[order_id]
        assert order.sla_tick == release_tick + simulation._sla_window_ticks(order.priority)


def test_on_time_rate_counts_overdue_unshipped_orders_as_misses() -> None:
    simulation.reset()
    simulation.orders.clear()
    simulation.current_tick = 1000
    shipped_on_time, shipped_late, overdue, not_due, backlog = (simulation._new_order("A") for _ in range(5))
    shipped_on_time.shipped_at, shipped_on_time.sla_tick = 900, 950
    shipped_late.shipped_at, shipped_late.sla_tick = 980, 950
    overdue.sla_tick = 950
    not_due.sla_tick = 1500
    backlog.status, backlog.sla_tick = "backlog", 950

    assert simulation._on_time_completion_rate() == 33.3

    simulation.orders.clear()
    assert simulation._on_time_completion_rate() == 0.0


def test_retrieve_tasks_use_outbound_conveyor_placement_band() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    order.wave_id = "WAVE-TEST"
    order.target_dock_id = "SHIP-1"
    for line in order.line_items:
        line.target_dock_id = "SHIP-1"
    simulation.outbound_queue.append(order)

    simulation._generate_retrieve_tasks()

    task = next(task for task in simulation.tasks if task.order_id == order.id)
    # Outbound placement band: col 34, rows 0–16 (north → south).
    assert task.deposit_options[0] == {"col": 34, "row": 0}
    assert task.deposit_options[-1] == {"col": 34, "row": 16}
    package = simulation.packages[task.package_id]
    assert package.target_dock_id == "SHIP-1"
    assert package.target_worker_id == "worker-ship-1a"
    assert package.target_dock_cell == {"col": 26, "row": 23}


def test_outbound_retrieve_requests_are_limited_to_current_ship_dock_window() -> None:
    simulation.reset()
    simulation.outbound_requests_per_worker = 1
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:5]
    assert len(stored_items) == 5

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    simulation._generate_retrieve_tasks()

    requested_lines = [order.line_items[0] for order in orders]
    assert [line.target_worker_id for line in requested_lines[:2]] == [
        "worker-ship-1a",
        "worker-ship-1b",
    ]
    assert [line.target_dock_cell for line in requested_lines[:2]] == [
        {"col": 26, "row": 23},
        {"col": 28, "row": 23},
    ]
    assert all(line.target_worker_id == "" for line in requested_lines[2:])
    assert all(line.target_dock_cell is None for line in requested_lines[2:])
    assert {task.order_id for task in simulation.tasks if task.type == "RETRIEVE"} == {order.id for order in orders[:2]}
    assert requested_lines[0].request_state == "retrieving"
    assert requested_lines[1].request_state == "retrieving"
    assert requested_lines[2].request_state == "queued"

    requested_lines[0].shipped_quantity = requested_lines[0].quantity
    simulation._refresh_outbound_line_targets()

    assert requested_lines[2].target_worker_id == "worker-ship-1a"
    assert requested_lines[2].target_dock_cell == {"col": 26, "row": 23}
    assert requested_lines[2].request_state == "requested"
    assert requested_lines[3].target_worker_id == ""


def test_shipping_worker_claim_opens_next_request_slot_for_same_worker() -> None:
    simulation.reset()
    simulation.outbound_requests_per_worker = 1
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:3]
    assert len(stored_items) == 3

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    first_line, second_line, third_line = [order.line_items[0] for order in orders]
    assert first_line.target_worker_id == "worker-ship-1a"
    assert second_line.target_worker_id == "worker-ship-1b"
    assert third_line.target_worker_id == ""

    claimed_pkg = simulation._new_package(first_line.item_type, "OUTBOUND_CONVEYOR", inventory_state="picked")
    claimed_pkg.order_id = orders[0].id
    claimed_pkg.target_dock_id = "SHIP-1"
    claimed_pkg.target_worker_id = "worker-ship-1a"
    claimed_pkg.target_dock_cell = {"col": 26, "row": 23}
    claimed_pkg.request_state = "released_to_conveyor"
    worker = next(entry for entry in simulation.workers if entry.id == "worker-ship-1a")
    worker.current_work_id = claimed_pkg.id
    worker.current_action = "pick_package"

    simulation._refresh_outbound_line_targets()

    assert first_line.request_state == "claimed_by_worker"
    assert third_line.target_worker_id == "worker-ship-1a"
    assert third_line.target_dock_cell == {"col": 26, "row": 23}
    assert third_line.request_state == "requested"


def test_unrequested_staged_package_does_not_release_to_outbound_conveyor() -> None:
    simulation.reset()
    simulation.outbound_requests_per_worker = 1
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    simulation.outbound_placement_slots = [""] * len(simulation.outbound_placement_slots)
    simulation.outbound_conveyor_slots = [""] * len(simulation.outbound_conveyor_slots)

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:3]
    assert len(stored_items) == 3

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    future_line = orders[2].line_items[0]
    assert future_line.target_worker_id == ""

    staged_pkg = simulation._new_package(future_line.item_type, "OUTBOUND_PLACEMENT", inventory_state="picked")
    staged_pkg.order_id = orders[2].id
    staged_pkg.target_dock_id = "SHIP-1"
    staged_pkg.target_worker_id = "worker-ship-1a"
    staged_pkg.target_dock_cell = {"col": 26, "row": 23}
    staged_pkg.request_state = "staged_for_release"
    simulation.outbound_placement_slots[0] = staged_pkg.id

    simulation._inject_outbound_placement_band()

    assert simulation.outbound_placement_slots[0] == staged_pkg.id
    assert staged_pkg.id not in simulation.outbound_conveyor_slots


def test_control_summary_reports_outbound_sequencing_state() -> None:
    simulation.reset()

    payload = simulation.dashboard_snapshot()
    sequencing = payload["controlSummary"]["outboundSequencing"]

    assert sequencing["policy"] == "strict_jit_v1"
    assert "dockStates" in sequencing
    assert "lines" in sequencing


def test_dashboard_snapshot_exposes_phase4_outbound_flow_state() -> None:
    simulation.reset()
    package = simulation._new_package("A", "OUTBOUND_PLACEMENT", inventory_state="picked")
    simulation.outbound_placement_slots[0] = package.id

    payload = simulation.dashboard_snapshot()

    assert "outboundFlow" in payload
    assert payload["outboundFlow"]["placementBand"][0]["id"] == package.id
    assert payload["outboundFlow"]["placementBand"][0]["cell"] == {"col": 34, "row": 0}


def test_order_status_and_inventory_state_progress_from_queue_to_shipped_via_outbound_conveyor() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation._generate_retrieve_tasks()

    task = next(task for task in simulation.tasks if task.order_id == order.id)
    package = simulation.packages[task.package_id]
    robot = simulation.robots[0]

    assert order.status == "allocated"
    assert package.inventory_state == "reserved"
    assert order.line_items[0].allocated_quantity == 1

    task.pickup_cell = dict(robot.cell)
    task.deposit_cell = {"col": 34, "row": 0}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    simulation._robot_tick(robot)
    assert order.status == "picking"

    simulation._claim_package(robot, task)
    assert package.inventory_state == "picked"

    simulation._complete_task(robot, task)
    assert package.location == "OUTBOUND_PLACEMENT"
    assert simulation.outbound_placement_slots[0] == package.id

    while package.id in simulation.packages and not package.checkout_scanned:
        simulation._advance_outbound_flow()

    assert package.checkout_scanned is True
    assert package.inventory_state == "packed"
    assert order.status == "ready_to_ship"

    while order.status != "shipped":
        simulation._advance_outbound_flow()

    assert order.shipped_at == simulation.current_tick
    assert order.id not in [entry.id for entry in simulation.outbound_queue]


def test_outbound_dock_blockage_propagates_backpressure() -> None:
    simulation.reset()
    package_end = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package_prev = simulation._new_package("B", "OUTBOUND_CONVEYOR", inventory_state="picked")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = package_end.id
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index - 1] = package_prev.id
    simulation.outbound_unload_cooldown = 2

    simulation._advance_outbound_flow()

    assert simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] == package_end.id
    assert simulation.outbound_conveyor_slots[simulation.outbound_handoff_index - 1] == package_prev.id


def test_checkout_scan_occurs_before_worker_dock_handoff() -> None:
    simulation.reset()
    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="picked")
    order = simulation._new_order("A")
    package.order_id = order.id
    simulation.orders[order.id] = order
    simulation.outbound_queue.append(order)
    simulation.outbound_conveyor_slots[simulation.outbound_checkout_index] = package.id
    simulation.outbound_unload_cooldown = 1

    simulation._advance_outbound_flow()

    assert package.checkout_scanned is True
    assert package.inventory_state == "packed"
    assert package.id in simulation.packages


def test_predictive_flow_control_delays_retrieval_when_outbound_side_is_jammed() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    for index in range(len(simulation.outbound_placement_slots)):
        package = simulation._new_package("A", "OUTBOUND_PLACEMENT", inventory_state="picked")
        simulation.outbound_placement_slots[index] = package.id
    handoff_package = simulation._new_package("B", "OUTBOUND_CONVEYOR", inventory_state="packed")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = handoff_package.id
    simulation.outbound_unload_cooldown = 3

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation.control_system.update_predictive_flow()
    simulation._generate_retrieve_tasks()

    assert simulation.controller_delay_outbound_retrieval is True
    assert not any(task.type == "RETRIEVE" and task.order_id == order.id for task in simulation.tasks)
    assert simulation.dashboard_snapshot()["controlSummary"]["predictiveFlowControl"]["currentCriticalChain"] == "outbound_dock_handoff"


def test_idle_robot_on_outbound_chokepoint_evacuates_under_pending_work() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 34, "row": 18}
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
    assert robot.path[0] == {"col": 34, "row": 18}
    assert (robot.path[-1]["col"], robot.path[-1]["row"]) not in simulation._choke_points()
    assert robot.path[-1] != robot.home_cell


def _queue_single_line_orders(count: int, dock_id: str = "SHIP-1") -> list:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    orders = []
    for item_type in ITEM_TYPES[:count]:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = dock_id
        simulation.outbound_queue.append(order)
        orders.append(order)
    return orders


def _put_on_outbound_conveyor(order, worker_id: str, index: int):
    line = order.line_items[0]
    package = simulation._new_package(line.item_type, "OUTBOUND_CONVEYOR", inventory_state="picked")
    package.order_id = order.id
    package.target_dock_id = order.target_dock_id
    package.target_worker_id = worker_id
    package.request_state = "released_to_conveyor"
    simulation.outbound_conveyor_slots[index] = package.id
    return package


def test_each_shipping_worker_has_several_requests_in_progress() -> None:
    orders = _queue_single_line_orders(5)
    simulation.outbound_requests_per_worker = 2

    simulation._refresh_outbound_line_targets()

    assert [order.line_items[0].target_worker_id for order in orders] == [
        "worker-ship-1a",
        "worker-ship-1b",
        "worker-ship-1a",
        "worker-ship-1b",
        "",
    ]


def test_conveyor_holds_package_at_its_workers_last_pickup_cell() -> None:
    orders = _queue_single_line_orders(1, "SHIP-2")
    worker = next(entry for entry in simulation.workers if entry.id == "worker-ship-2b")
    last_cell = max(simulation._outbound_conveyor_index_for_cell(cell) for cell in worker.pickup_cells)
    package = _put_on_outbound_conveyor(orders[0], worker.id, last_cell - 1)

    for _ in range(3):
        simulation._advance_outbound_conveyor()

    assert simulation.outbound_conveyor_slots[last_cell] == package.id


def test_order_with_packages_on_the_belt_keeps_its_dock_when_its_wave_gets_another() -> None:
    started, waiting = _queue_single_line_orders(2)
    _put_on_outbound_conveyor(started, "worker-ship-1a", 25)
    simulation.shipping_waves[:] = simulation.shipping_waves[:2]
    first_wave, wave = simulation.shipping_waves
    first_wave.state, first_wave.assigned_dock_id = "active", "SHIP-1"
    wave.state, wave.assigned_dock_id = "active", ""
    started.wave_id = waiting.wave_id = wave.id

    simulation._assign_active_waves_to_docks()

    assert wave.assigned_dock_id == "SHIP-2"
    assert started.target_dock_id == "SHIP-1"
    assert waiting.target_dock_id == "SHIP-2"


def test_robots_are_sent_to_different_placement_cells() -> None:
    simulation.reset(seed=7)
    for _ in range(1200):
        simulation.step_raw()
        targets = [
            (task.deposit_cell["col"], task.deposit_cell["row"])
            for task in simulation.tasks
            if task.type == "RETRIEVE" and task.status == "ASSIGNED"
        ]
        assert len(targets) == len(set(targets))
