"""Outbound placement band, conveyor advance, and checkout gate.

Methods remain available on WarehouseSimulation via thin façades so existing
tests that call simulation._advance_outbound_flow() keep working.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation


def advance_outbound_flow(sim: "WarehouseSimulation") -> None:
    conveyor_step_due = sim._consume_conveyor_cooldown("outbound")
    sim._refresh_outbound_line_targets()
    apply_outbound_checkout_gate(sim)
    sim._advance_shipping_workers()
    if conveyor_step_due:
        advance_outbound_conveyor(sim)
        inject_outbound_placement_band(sim)
    apply_outbound_checkout_gate(sim)


def inject_outbound_placement_band(sim: "WarehouseSimulation") -> None:
    if not sim.outbound_conveyor_slots:
        return
    candidates = releasable_outbound_placement_candidates(sim)
    if not candidates:
        return

    _, index, _, entry_index, package_id = candidates[0]
    sim.outbound_placement_slots[index] = ""
    sim.outbound_conveyor_slots[entry_index] = package_id
    package = sim.packages.get(package_id)
    if package is not None:
        package.location = "OUTBOUND_CONVEYOR"
        package.queue_entered_at = sim.current_tick
        package.request_state = "released_to_conveyor"
    sim._push_event("info", "outbound", f"Package {package_id} entered the outbound conveyor")


def _at_last_pickup_cell(sim: "WarehouseSimulation", index: int, package_id: str) -> bool:
    """True when moving on would carry the package past the worker it is meant for."""
    package = sim.packages.get(package_id)
    worker = next((w for w in sim._shipping_workers() if package and w.id == package.target_worker_id), None)
    if worker is None:
        return False
    pickup_indices = [sim._outbound_conveyor_index_for_cell(cell) for cell in worker.pickup_cells]
    return index == max((entry for entry in pickup_indices if entry is not None), default=-1)


def advance_outbound_conveyor(sim: "WarehouseSimulation") -> None:
    if not sim.outbound_conveyor_slots:
        return
    for index in range(len(sim.outbound_conveyor_slots) - 2, -1, -1):
        package_id = sim.outbound_conveyor_slots[index]
        if (
            not package_id
            or sim.outbound_conveyor_slots[index + 1]
            or sim._package_claimed_by_shipping_worker(package_id)
            # Waits for a busy worker. A missed package would jam the end of the belt for good.
            or _at_last_pickup_cell(sim, index, package_id)
        ):
            continue
        sim.outbound_conveyor_slots[index + 1] = package_id
        sim.outbound_conveyor_slots[index] = ""
        package = sim.packages.get(package_id)
        if package is not None:
            package.location = "OUTBOUND_CONVEYOR"


def apply_outbound_checkout_gate(sim: "WarehouseSimulation") -> None:
    if not sim.outbound_conveyor_slots:
        return
    package_id = sim.outbound_conveyor_slots[sim.outbound_checkout_index]
    if not package_id:
        return
    package = sim.packages.get(package_id)
    if package is None or package.checkout_scanned:
        return
    package.checkout_scanned = True
    sim._set_package_inventory_state(package, "packed")
    if package.order_id:
        sim._mark_order_status(package.order_id, "ready_to_ship")
    sim._push_event("info", "outbound", f"Package {package.id} passed the outbound checkout gate")


def unload_outbound_conveyor_to_dock(sim: "WarehouseSimulation") -> None:
    from backend.simulation.engine import OUTBOUND_UNLOAD_INTERVAL

    if sim.outbound_unload_cooldown > 0:
        sim.outbound_unload_cooldown -= 1
        return
    if not sim.outbound_conveyor_slots:
        return
    package_id = sim.outbound_conveyor_slots[sim.outbound_handoff_index]
    if not package_id:
        return
    package = sim.packages.get(package_id)
    sim.outbound_conveyor_slots[sim.outbound_handoff_index] = ""
    sim.outbound_unload_cooldown = OUTBOUND_UNLOAD_INTERVAL
    if package is None:
        return
    order_id = package.order_id
    package.location = "OUTBOUND_DOCK"
    sim._set_package_inventory_state(package, "shipped")
    sim.packages.pop(package.id, None)
    if order_id:
        sim._record_shipped_line(order_id, package.item_type)
        if sim._order_fully_shipped(order_id):
            sim._mark_order_status(order_id, "shipped")
            order = next((entry for entry in sim.outbound_queue if entry.id == order_id), None)
            if order is not None:
                sim.outbound_queue.remove(order)
    sim.metrics["outboundCompleted"] += 1
    sim.metrics["workflowCounts"]["shipped"] += 1
    sim.completed_outbound_ticks.append(sim.current_tick)
    sim._push_event(
        "success",
        "ship",
        f"Outbound worker placed Item {package.item_type} ({package.id}) onto the outbound dock",
    )


def available_outbound_placement_cells(sim: "WarehouseSimulation") -> list[dict]:
    return [
        dict(cell)
        for index, cell in enumerate(sim.outbound_placement_cells)
        if not sim.outbound_placement_slots[index]
    ]


def set_outbound_placement_slot(sim: "WarehouseSimulation", cell: dict, package_id: str) -> None:
    for index, placement_cell in enumerate(sim.outbound_placement_cells):
        if placement_cell != cell:
            continue
        sim.outbound_placement_slots[index] = package_id
        return
    raise AssertionError(f"Unknown outbound placement cell: {cell}")


def releasable_outbound_placement_candidates(
    sim: "WarehouseSimulation",
) -> list[tuple[int, int, int, int, str]]:
    candidates: list[tuple[int, int, int, int, str]] = []
    entry_col = sim.outbound_conveyor_cells[0]["col"] if sim.outbound_conveyor_cells else -1
    for index, package_id in enumerate(sim.outbound_placement_slots):
        if not package_id:
            continue
        package = sim.packages.get(package_id)
        if (
            package is None
            or package.request_state != "staged_for_release"
            or not package.target_worker_id
            or not package.target_dock_id
        ):
            continue
        if sim._worker_release_limit_reached(package.target_worker_id):
            continue
        entry_index = next(
            (
                conveyor_index
                for conveyor_index, cell in enumerate(sim.outbound_conveyor_cells)
                if cell["col"] == entry_col and cell["row"] == sim.outbound_placement_cells[index]["row"]
            ),
            None,
        )
        if entry_index is None or sim.outbound_conveyor_slots[entry_index]:
            continue
        request_rank = sim._requested_line_rank(package.order_id, package.item_type, package.target_worker_id)
        if request_rank >= 10_000:
            continue
        candidates.append(
            (
                request_rank,
                index,
                package.queue_entered_at,
                entry_index,
                package.id,
            )
        )
    candidates.sort()
    return candidates


def package_id_at_outbound_pickup_cell(sim: "WarehouseSimulation", pickup_cell: dict) -> str:
    index = sim._outbound_conveyor_index_for_cell(pickup_cell)
    if index is None:
        return ""
    return sim.outbound_conveyor_slots[index]
