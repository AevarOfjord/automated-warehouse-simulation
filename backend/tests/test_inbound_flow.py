"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

def test_inbound_worker_unloads_to_straight_conveyor_and_labels_package() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    entry_index = simulation._inbound_conveyor_entry_index_for_package(package_id)
    assert entry_index is not None
    for _ in range(DOCK_WORKER_PICK_TICKS + DOCK_WORKER_TURN_TICKS + DOCK_WORKER_PLACE_TICKS + 2):
        simulation._advance_inbound_flow()
        if package_id not in simulation.inbound_queue and simulation.straight_conveyor_slots[entry_index] == package_id:
            break
    package = simulation.packages[package_id]

    assert package_id not in simulation.inbound_queue
    assert simulation.straight_conveyor_slots[entry_index] == package_id
    assert package.location == "STRAIGHT_CONVEYOR"
    assert package.labeled is False
    assert package.scanned is False


def test_inbound_unload_uses_worker_mapped_conveyor_entry_cells() -> None:
    simulation.reset()
    first_package_id = simulation.inbound_queue[0]
    second_package_id = simulation.inbound_queue[1]

    assert simulation._truck_delivery_cell_for_package(first_package_id) == {"col": 1, "row": 23}
    assert simulation._truck_delivery_cell_for_package(second_package_id) == {"col": 2, "row": 23}
    assert simulation._inbound_conveyor_entry_index_for_package(first_package_id) == 2
    assert simulation._inbound_conveyor_entry_index_for_package(second_package_id) == 3


def test_straight_conveyor_scans_before_loop_injection() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    simulation.inbound_queue[:] = [package_id]
    for _ in range(len(simulation.straight_conveyor_slots) * CONVEYOR_TICKS_PER_CELL):
        simulation._advance_inbound_flow()
        if simulation.packages[package_id].scanned:
            break
    package = simulation.packages[package_id]

    assert package.scanned is True
    assert package.location == "STRAIGHT_CONVEYOR"
    assert package.labeled is True
    assert simulation.straight_conveyor_slots[0] == package_id


def test_loop_waits_when_injection_cell_is_blocked() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    blocker = simulation._new_package("B", "LOOP_CONVEYOR")
    candidate = simulation._new_package("A", "STRAIGHT_CONVEYOR")
    simulation.loop_conveyor_slots[simulation.loop_injection_watch_indices[0]] = blocker.id
    simulation.straight_conveyor_slots[0] = candidate.id

    simulation._advance_straight_conveyor()

    assert simulation.straight_conveyor_slots[0] == candidate.id
    assert simulation.loop_conveyor_slots[simulation.loop_injection_watch_indices[0]] == blocker.id


def test_loop_package_drops_into_selected_generic_bin() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    package = simulation._new_package("A", "LOOP_CONVEYOR")
    target_bin = next(bin_def for bin_def in simulation.warehouse["bins"] if bin_def["id"] == "BIN-1")
    simulation.loop_conveyor_slots[simulation.bin_loop_index[target_bin["id"]]] = package.id

    simulation._advance_loop_conveyor()

    assert simulation.bin_queues[target_bin["id"]] == [package.id]
    assert simulation.packages[package.id].location == "BIN"
    assert simulation.packages[package.id].bin_id == target_bin["id"]
    assert simulation.packages[package.id].inventory_state == "staged"
    assert package.id in simulation.stow_ready_queue


def test_bin_drop_into_multiple_bins_creates_store_tasks_for_available_robots() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.inbound_queue.clear()
    simulation.stow_ready_queue.clear()
    simulation.loop_conveyor_slots = [""] * len(simulation.loop_conveyor_slots)

    target_bins = ["BIN-1", "BIN-2", "BIN-3"]
    for item_type, bin_id in zip(["A", "B", "C"], target_bins):
        package = simulation._new_package(item_type, "LOOP_CONVEYOR")
        simulation.loop_conveyor_slots[simulation.bin_loop_index[bin_id]] = package.id

    simulation._advance_loop_conveyor()
    simulation._evacuate_idle_hotspot_robots()

    store_tasks = [task for task in simulation.tasks if task.type == "STORE"]
    task_packages = {task.package_id for task in store_tasks}
    expected_packages = {simulation.bin_queues[bin_id][0] for bin_id in target_bins}

    assert expected_packages.issubset(set(simulation.stow_ready_queue))
    assert expected_packages.issubset(task_packages)


def test_loop_recirculates_when_all_bins_are_full() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    package = simulation._new_package("B", "LOOP_CONVEYOR")
    start_index = 0
    simulation.loop_conveyor_slots[start_index] = package.id

    simulation._advance_loop_conveyor()

    assert package.id not in {pkg_id for queue in simulation.bin_queues.values() for pkg_id in queue}
    assert package.id in simulation.loop_conveyor_slots
    assert simulation.packages[package.id].location == "LOOP_CONVEYOR"


def test_store_tasks_pick_from_bin_front_and_bin_compacts_after_pickup() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    front = simulation._new_package("A", "BIN", inventory_state="staged")
    mid = simulation._new_package("A", "BIN", inventory_state="staged")
    rear = simulation._new_package("A", "BIN", inventory_state="staged")
    for package in (front, mid, rear):
        package.bin_id = "BIN-15"
    simulation.bin_queues["BIN-15"] = [front.id, mid.id, rear.id]
    simulation.stow_ready_queue.extend([front.id, mid.id, rear.id])

    simulation._generate_store_tasks()

    task = next(task for task in simulation.tasks if task.type == "STORE" and task.package_id == front.id)
    assert task.pickup_options == [{"col": 7, "row": 14}]
    assert all(other.package_id != mid.id for other in simulation.tasks if other.type == "STORE")
    assert all(other.package_id != rear.id for other in simulation.tasks if other.type == "STORE")

    robot = simulation.robots[0]
    task.pickup_cell = {"col": 7, "row": 14}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id

    simulation._claim_package(robot, task)

    assert simulation.bin_queues["BIN-15"] == [mid.id, rear.id]
    assert front.id not in simulation.stow_ready_queue

    simulation.tasks.clear()
    robot.task_id = ""
    simulation._generate_store_tasks()
    next_task = next(task for task in simulation.tasks if task.type == "STORE")
    assert next_task.package_id == mid.id
    assert next_task.pickup_options == [{"col": 7, "row": 14}]


def test_store_pickup_confirms_scan_before_storage() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.bin_queues["BIN-1"] = [package.id]
    simulation.stow_ready_queue.append(package.id)
    simulation._generate_store_tasks()

    task = next(task for task in simulation.tasks if task.type == "STORE" and task.package_id == package.id)
    robot = simulation.robots[0]
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id

    simulation._claim_package(robot, task)

    assert package.pickup_confirmed is True
    assert package.location == "ROBOT"
    assert any("confirmed pickup scan" in event["message"] for event in simulation.event_log)


def test_persistent_saturation_holds_packages_at_dock() -> None:
    simulation.reset()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    held_package_id = simulation.inbound_queue[0]
    for _ in range(simulation.persistent_inbound_hold_threshold):
        simulation._update_inbound_saturation_state()

    simulation._unload_inbound_package_to_conveyor()

    assert simulation.persistent_inbound_hold is True
    assert held_package_id in simulation.inbound_queue
    assert held_package_id not in simulation.straight_conveyor_slots


def test_persistent_saturation_hold_clears_after_capacity_returns() -> None:
    simulation.reset()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    for _ in range(simulation.persistent_inbound_hold_threshold):
        simulation._update_inbound_saturation_state()

    assert simulation.persistent_inbound_hold is True

    freed_bin = "BIN-1"
    freed_package_id = simulation.bin_queues[freed_bin].pop()
    simulation.packages[freed_package_id].bin_id = ""
    simulation._update_inbound_saturation_state()

    assert simulation.persistent_inbound_hold is False
    assert simulation.inbound_saturation_ticks == 0


def test_dashboard_snapshot_ignores_stale_waiting_inbound_ids() -> None:
    simulation.reset()
    stale_package_id = simulation.inbound_queue[0]
    simulation.waiting_inbound.append(stale_package_id)
    simulation.packages.pop(stale_package_id, None)

    payload = simulation.dashboard_snapshot()

    assert all(entry["id"] != stale_package_id for entry in payload["waitingInbound"])


def test_dashboard_snapshot_exposes_phase2_inbound_flow_state() -> None:
    simulation.reset()
    simulation._advance_inbound_flow()

    payload = simulation.dashboard_snapshot()

    assert "inboundFlow" in payload
    assert "straightConveyor" in payload["inboundFlow"]
    assert "loopConveyor" in payload["inboundFlow"]
    assert len(payload["inboundFlow"]["bins"]) == 18


def test_dashboard_snapshot_exposes_bin_slot_occupancy_cells() -> None:
    simulation.reset()
    simulation.bin_queues["BIN-1"].clear()

    front = simulation._new_package("A", "BIN", inventory_state="staged")
    mid = simulation._new_package("B", "BIN", inventory_state="staged")
    rear = simulation._new_package("C", "BIN", inventory_state="staged")
    for package in (front, mid, rear):
        package.bin_id = "BIN-1"
    simulation.bin_queues["BIN-1"] = [front.id, mid.id, rear.id]

    payload = simulation.dashboard_snapshot()
    runtime_bin = next(entry for entry in payload["inboundFlow"]["bins"] if entry["id"] == "BIN-1")

    assert runtime_bin["queuePreview"] == [
        {"id": front.id, "itemType": "A"},
        {"id": mid.id, "itemType": "B"},
        {"id": rear.id, "itemType": "C"},
    ]
    # BIN-1 is the top bin on the left loop edge: row 0, cells cols 4–6 (front nearest aisle).
    assert runtime_bin["occupiedSlots"] == [
        {"id": front.id, "itemType": "A", "cell": {"col": 6, "row": 0}},
        {"id": mid.id, "itemType": "B", "cell": {"col": 5, "row": 0}},
        {"id": rear.id, "itemType": "C", "cell": {"col": 4, "row": 0}},
    ]


def test_inbound_truck_arrival_assigns_first_available_receiving_dock() -> None:
    simulation.reset()
    for truck in simulation.inbound_trucks:
        truck.state = "scheduled"
        truck.assigned_dock_id = ""
        truck.eta_tick = 1

    simulation.step(1)

    active_trucks = [truck for truck in simulation.inbound_trucks if truck.state in {"docked", "unloading"}]
    assert active_trucks
    assert active_trucks[0].assigned_dock_id in {"RECV-1", "RECV-2"}
    simulation._refresh_dock_modes()
    assert simulation.dock_modes[active_trucks[0].assigned_dock_id] == "delivery"
    assert all(
        simulation.packages[package_id].target_dock_id in {truck.assigned_dock_id for truck in active_trucks}
        for package_id in simulation.inbound_queue
    )


def test_predictive_flow_control_proactively_holds_inbound_when_bins_are_full() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    simulation.straight_conveyor_slots = [""] * len(simulation.straight_conveyor_slots)
    simulation.loop_conveyor_slots = [""] * len(simulation.loop_conveyor_slots)
    package = simulation._new_package("A", "TRUCK_DELIVERY", inventory_state="received")
    simulation.inbound_queue.append(package.id)

    for bin_id, bin_def in simulation.bin_definitions.items():
        simulation.bin_queues[bin_id].clear()
        for _ in range(bin_def["capacity"]):
            bin_package = simulation._new_package("B", "BIN", inventory_state="staged")
            bin_package.bin_id = bin_id
            simulation.bin_queues[bin_id].append(bin_package.id)

    simulation.control_system.update_predictive_flow()
    simulation._unload_inbound_package_to_conveyor()

    assert simulation.controller_hold_inbound is True
    assert simulation.inbound_queue == [package.id]
    assert not any(simulation.straight_conveyor_slots)


def test_predictive_flow_control_prioritizes_store_tasks_when_storage_backlog_is_high() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    for robot in simulation.robots[1:]:
        robot.task_id = ""
        robot.state = "CHARGING"
        robot.battery_status = "charging"
    lead_robot = simulation.robots[0]
    lead_robot.task_id = ""
    lead_robot.state = "IDLE"

    first_bin_id = next(iter(simulation.bin_definitions))
    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = first_bin_id
    simulation.bin_queues[first_bin_id].clear()
    simulation.bin_queues[first_bin_id].append(package.id)
    simulation.stow_ready_queue = [package.id]

    for item_type in ("B", "C", "D"):
        waiting_package = simulation._new_package(item_type, "STOW_READY", inventory_state="staged")
        simulation.waiting_inbound.append(waiting_package.id)

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation.control_system.update_predictive_flow()
    simulation._generate_store_tasks()
    simulation._generate_retrieve_tasks()
    simulation._assign_pending_tasks()

    assert simulation.controller_prefer_store_tasks is True
    assigned_task = simulation._get_task(lead_robot.task_id)
    assert assigned_task is not None
    assert assigned_task.type == "STORE"


def test_aged_stow_backlog_raises_store_floor_under_inbound_pressure() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 3
    simulation.current_tick = 300

    for robot in simulation.robots[:3]:
        robot.cell = {"col": 7, "row": 20 + robot.id}
        robot.state = "IDLE"
        robot.task_id = ""
        robot.battery_level = 100.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "ok"
        robot.health_fault = ""
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)

    for robot in simulation.robots[3:]:
        robot.state = "CHARGING"
        robot.battery_level = 50.0
        robot.battery_status = "charging"
        robot.health_status = "charging"
        robot.health_fault = "charging"

    for index in range(5):
        package = simulation._new_package("A", "STOW_READY", inventory_state="staged")
        package.queue_entered_at = 0
        simulation.waiting_inbound.append(package.id)
        simulation._register_task(
            TaskRecord(
                id=f"task_store_aged_{index}",
                type="STORE",
                item_type="A",
                package_id=package.id,
                pickup_options=[{"col": 7, "row": 20 + (index % 3)}],
                deposit_options=[{"col": 9 + index, "row": 20}],
                created_at=simulation.current_tick + index,
            )
        )

    for index in range(3):
        simulation.waiting_outbound.append(simulation._new_order("A"))
        simulation._register_task(
            TaskRecord(
                id=f"task_retrieve_pressure_{index}",
                type="RETRIEVE",
                item_type="A",
                package_id=f"PKG-AGED-RET-{index}",
                pickup_options=[{"col": 28, "row": 8 + index}],
                deposit_options=[{"col": 34, "row": 8 + index}],
                created_at=simulation.current_tick + index,
            )
        )

    simulation.predictive_flow_control = {
        "pressures": {
            "storagePressure": 1.4,
            "outboundPressure": 0.8,
        }
    }

    assert simulation._effective_task_assignment_capacity() == 3

    floors = simulation._desired_dispatch_group_floors(simulation._effective_task_assignment_capacity())
    assert floors["store"] == 3
    assert floors["retrieve"] == 0

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assigned_types = sorted(task.type for task in assigned)
    assert len(assigned) == 3
    assert assigned_types == ["STORE", "STORE", "STORE"]

