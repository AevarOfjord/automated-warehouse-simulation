"""Inbound dock → straight conveyor → loop → bin drop flow.

Thin façades on WarehouseSimulation keep existing private method call sites working.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


def advance_inbound_flow(sim: "WarehouseSimulation") -> None:
    conveyor_step_due = sim._consume_conveyor_cooldown("inbound")
    if conveyor_step_due:
        advance_loop_conveyor(sim)
        advance_straight_conveyor(sim)
    update_inbound_saturation_state(sim)
    sim._advance_receiving_workers()
    apply_straight_conveyor_gates(sim)
    update_inbound_saturation_state(sim)


def advance_straight_conveyor(sim: "WarehouseSimulation") -> None:
    if not sim.straight_conveyor_slots:
        return

    head_package_id = sim.straight_conveyor_slots[0]
    if head_package_id and sim._loop_entry_window_clear():
        sim.straight_conveyor_slots[0] = ""
        sim.loop_conveyor_slots[sim.loop_entry_index] = head_package_id
        package = sim.packages.get(head_package_id)
        if package is not None:
            package.location = "LOOP_CONVEYOR"
        sim._push_event(
            "info",
            "inbound",
            f"Package {head_package_id} injected from straight conveyor onto the loop",
        )

    for index in range(1, len(sim.straight_conveyor_slots)):
        package_id = sim.straight_conveyor_slots[index]
        if not package_id or sim.straight_conveyor_slots[index - 1]:
            continue
        sim.straight_conveyor_slots[index - 1] = package_id
        sim.straight_conveyor_slots[index] = ""


def advance_loop_conveyor(sim: "WarehouseSimulation") -> None:
    if not sim.loop_conveyor_slots:
        return

    dropped_into_bin = False
    for index, package_id in list(enumerate(sim.loop_conveyor_slots)):
        if not package_id:
            continue
        target_bin_id = sim._selected_bin_for_loop_position(index)
        current_bin_id = sim._bin_id_for_loop_position(index)
        if not target_bin_id or current_bin_id != target_bin_id:
            continue
        sim.loop_conveyor_slots[index] = ""
        sim.bin_queues[current_bin_id].append(package_id)
        package = sim.packages.get(package_id)
        if package is not None:
            package.location = "BIN"
            package.bin_id = current_bin_id
            package.queue_entered_at = sim.current_tick
            if package.inventory_state == "received":
                sim._set_package_inventory_state(package, "staged")
            sim._enqueue_package(sim.stow_ready_queue, package.id)
            sim.metrics["workflowCounts"]["stowReady"] += 1
            dropped_into_bin = True
        sim._push_event("info", "inbound", f"Package {package_id} dropped into {current_bin_id}")

    if dropped_into_bin:
        sim._generate_store_tasks()

    if "" not in sim.loop_conveyor_slots:
        return

    gap_index = sim.loop_conveyor_slots.index("")
    index = (gap_index - 1) % len(sim.loop_conveyor_slots)
    for _ in range(len(sim.loop_conveyor_slots) - 1):
        package_id = sim.loop_conveyor_slots[index]
        next_index = (index + 1) % len(sim.loop_conveyor_slots)
        if package_id and not sim.loop_conveyor_slots[next_index]:
            sim.loop_conveyor_slots[next_index] = package_id
            sim.loop_conveyor_slots[index] = ""
            package = sim.packages.get(package_id)
            if package is not None:
                package.location = "LOOP_CONVEYOR"
                if next_index == 0 and index == len(sim.loop_conveyor_slots) - 1:
                    package.loop_cycles += 1
        index = (index - 1) % len(sim.loop_conveyor_slots)


def unload_inbound_package_to_conveyor(sim: "WarehouseSimulation") -> None:
    if sim.inbound_unload_cooldown > 0:
        sim.inbound_unload_cooldown -= 1
        return
    if sim.controller_hold_inbound or sim.persistent_inbound_hold or not sim.inbound_queue:
        return

    package_id = sim.inbound_queue[0]
    entry_index = sim._inbound_conveyor_entry_index_for_package(package_id)
    if entry_index is None or sim.straight_conveyor_slots[entry_index]:
        return

    sim.inbound_queue.pop(0)
    sim.straight_conveyor_slots[entry_index] = package_id
    package = sim.packages.get(package_id)
    if package is not None:
        package.location = "STRAIGHT_CONVEYOR"
        package.queue_entered_at = sim.current_tick
    sim.inbound_unload_cooldown = max(1, sim.controller_inbound_release_interval)
    sim._push_event("info", "inbound", f"Receiving worker placed {package_id} on the straight conveyor")


def apply_straight_conveyor_gates(sim: "WarehouseSimulation") -> None:
    for index, package_id in enumerate(sim.straight_conveyor_slots):
        if not package_id:
            continue
        package = sim.packages.get(package_id)
        if package is None:
            continue
        cell = sim.straight_conveyor_cells[index]
        if cell == sim.straight_label_gate and not package.labeled:
            package.labeled = True
            sim._push_event("info", "inbound", f"Package {package.id} received its inbound label")
        if cell == sim.straight_scan_gate and not package.scanned:
            package.scanned = True
            sim._push_event("info", "inbound", f"Package {package.id} was scanned into the system")


def update_inbound_saturation_state(sim: "WarehouseSimulation") -> None:
    has_free_bin = any(sim._bin_has_capacity(bin_id) for bin_id in sim.bin_queues)
    saturation_active = (not has_free_bin) and any(
        [
            *[bool(package_id) for package_id in sim.straight_conveyor_slots],
            *[bool(package_id) for package_id in sim.loop_conveyor_slots],
            bool(sim.inbound_queue),
        ]
    )
    if saturation_active:
        sim.inbound_saturation_ticks += 1
    else:
        sim.inbound_saturation_ticks = 0

    hold_active = sim.inbound_saturation_ticks >= sim.persistent_inbound_hold_threshold
    if hold_active == sim.persistent_inbound_hold:
        return
    sim.persistent_inbound_hold = hold_active
    if hold_active:
        sim._push_event(
            "warning",
            "inbound",
            "Inbound saturation persisted; workers are holding packages at the dock",
        )
    else:
        sim._push_event(
            "success",
            "inbound",
            "Inbound saturation cleared; dock unloading resumed",
        )
