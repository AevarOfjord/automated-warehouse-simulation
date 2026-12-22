"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.simulation.engine import ITEM_TYPES
from backend.tests.sim_test_harness import *  # noqa: F403

def test_storage_policy_finds_slot_for_hot_demand() -> None:
    simulation.demand_history = [(simulation.current_tick - 10 + offset, "B") for offset in range(10)]
    simulation._refresh_storage_policy(force=True)

    slot = simulation._find_storage_slot("B")

    assert slot is not None
    rack = simulation._rack_by_slot_id[slot["id"]]
    assert rack["locationClass"] == "reserve"


def test_storage_policy_surfaces_stockout_risk_for_unavailable_item() -> None:
    target_type = "H"
    for rack in [*simulation.primary_racks, *simulation.buffer_racks]:
        for slot in rack["slots"]:
            if slot["itemType"] == target_type:
                slot["packageId"] = None
                slot["itemType"] = ""
        simulation._update_rack_stock_level(rack)

    simulation.demand_history = [(simulation.current_tick - 20 + offset, target_type) for offset in range(12)]
    simulation.outbound_queue.clear()
    for _ in range(3):
        simulation.outbound_queue.append(simulation._new_order(target_type))
    simulation._refresh_storage_policy(force=True)

    risk = next((entry for entry in simulation.storage_policy["stockoutRisks"] if entry["itemType"] == target_type), None)

    assert risk is not None
    assert risk["riskLevel"] in {"medium", "high"}
    assert risk["availableUnits"] == 0


def test_dashboard_snapshot_exposes_queryable_stored_package_location() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("B", "BIN", inventory_state="staged")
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
    simulation._complete_task(robot, task)

    payload = simulation.dashboard_snapshot()
    package_location = payload["packageLocations"][package.id]

    assert package_location["inventoryState"] == "stored"
    assert package_location["location"] == "SLOT"
    assert package_location["slotId"] == task.target_slot_id
    assert package_location["rackId"] == task.target_rack_id
    assert package_location["binId"] == ""
    assert package_location["pickupConfirmed"] is True


def test_dashboard_snapshot_reports_order_and_inventory_state_summaries() -> None:
    simulation.reset()
    simulation.outbound_queue.clear()
    simulation.orders.clear()

    queued = simulation._new_order("A")
    allocated = simulation._new_order("B")
    shipped = simulation._new_order("C")
    simulation.outbound_queue.append(queued)
    simulation.outbound_queue.append(allocated)
    simulation.orders[queued.id] = queued
    simulation.orders[allocated.id] = allocated
    simulation.orders[shipped.id] = shipped
    simulation._mark_order_allocated(allocated)
    simulation._mark_order_status(shipped.id, "shipped")

    payload = simulation.dashboard_snapshot()

    assert payload["ordersSummary"]["total"] == 3
    assert payload["ordersSummary"]["backlog"] == 0
    assert payload["ordersSummary"]["queued"] == 1
    assert payload["ordersSummary"]["allocated"] == 1
    assert payload["ordersSummary"]["shipped"] == 1
    assert payload["inventoryStateSummary"]["stored"] >= 1
    assert "stations" in payload
    assert "queueAges" in payload


def test_illegal_inventory_transition_raises() -> None:
    import pytest
    from backend.simulation.engine import PackageRecord

    sim = WarehouseSimulation()
    package = PackageRecord(id="pkg_test", item_type="A", location="INBOUND_QUEUE", created_at=0)
    assert package.inventory_state == "received"

    # Legal transition: received → staged
    sim._set_package_inventory_state(package, "staged")
    assert package.inventory_state == "staged"

    # Illegal transition: staged → shipped (must go through stored/reserved/picked/packed first)
    with pytest.raises(AssertionError, match="Illegal inventory transition"):
        sim._set_package_inventory_state(package, "shipped")

    # Confirm state was not changed by the failed transition
    assert package.inventory_state == "staged"


def test_legal_inventory_transitions_cover_all_states() -> None:
    from backend.simulation.engine import INVENTORY_STATES

    for state in INVENTORY_STATES:
        assert state in LEGAL_INVENTORY_TRANSITIONS, f"State {state!r} missing from LEGAL_INVENTORY_TRANSITIONS"


def _assert_no_package_in_multiple_queues(sim: WarehouseSimulation) -> None:
    all_queues = {
        "inbound_queue": set(sim.inbound_queue),
        "waiting_inbound": set(sim.waiting_inbound),
        "staged_inbound": set(sim.staged_inbound),
        "stow_queue": set(sim.stow_queue),
        "stow_ready_queue": set(sim.stow_ready_queue),
        "pick_queue": set(sim.pick_queue),
        "pack_queue": set(sim.pack_queue),
        "shipping_queue": set(sim.shipping_queue),
        "shipping_ready_queue": set(sim.shipping_ready_queue),
        "exception_queue": set(sim.exception_queue),
    }
    seen: dict[str, str] = {}
    for queue_name, pkg_ids in all_queues.items():
        for pkg_id in pkg_ids:
            assert pkg_id not in seen, (
                f"Package {pkg_id} appears in both {seen[pkg_id]} and {queue_name} at tick {sim.current_tick}"
            )
            seen[pkg_id] = queue_name


def test_full_order_lifecycle_over_sustained_run() -> None:
    """1000-tick run must complete >= 2 orders and keep package queues consistent.

    The outbound pipeline (robot travel ~150 ticks + 31-slot conveyor + dock
    processing) takes roughly 400 ticks from when the first shipping wave
    releases at tick ~114, so the earliest any order can ship is around tick
    510.  Requiring >=2 completed orders by tick 1000 is a deterministic bound
    with seed=42/normal_day/throughput that exercises the full lifecycle:
    backlog → queued → allocated → retrieved → conveyor → shipped.
    """
    sim = WarehouseSimulation()
    try:
        sim.reset(seed=42, scenario_id="normal_day", policy_id="throughput")
        sim.step(1000)

        # lifecycle gate: at least 2 full end-to-end order completions
        shipped_orders = [order for order in sim.orders.values() if order.shipped_at >= 0]
        assert len(shipped_orders) >= 2, (
            f"Expected >= 2 shipped orders after 1000 ticks, got {len(shipped_orders)}"
        )

        # onTimeCompletionRate metric must be present and well-formed
        assert isinstance(sim.metrics["onTimeCompletionRate"], float), (
            f"onTimeCompletionRate should be a float, got {type(sim.metrics['onTimeCompletionRate'])}"
        )

        # shipped packages must not linger in any active queue
        all_queued_ids: set[str] = set()
        for queue in (
            sim.inbound_queue,
            sim.waiting_inbound,
            sim.staged_inbound,
            sim.stow_queue,
            sim.stow_ready_queue,
            sim.pick_queue,
            sim.pack_queue,
            sim.shipping_queue,
            sim.shipping_ready_queue,
            sim.exception_queue,
        ):
            all_queued_ids.update(queue)

        for package in sim.packages.values():
            if package.inventory_state == "shipped":
                assert package.id not in all_queued_ids, (
                    f"Shipped package {package.id} is still present in a queue "
                    f"at tick {sim.current_tick}"
                )

        # mutual exclusion: no package in two queues at once
        _assert_no_package_in_multiple_queues(sim)
    finally:
        sim.close()


def test_no_package_in_multiple_queues() -> None:
    """After each tick in a short run, no package should reside in more than one queue."""
    sim = WarehouseSimulation()
    try:
        sim.reset(seed=42)
        for _ in range(80):
            sim.step(1)
            _assert_no_package_in_multiple_queues(sim)
    finally:
        sim.close()


def test_every_item_is_in_stock_at_the_start() -> None:
    for seed in (1, 7, 42, 1337):
        simulation.reset(seed=seed)
        stocked = {slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]}
        assert stocked == set(ITEM_TYPES)


def test_order_lines_are_distinct_items() -> None:
    simulation.reset(seed=42)
    for count in (1, 2, 3, len(ITEM_TYPES)):
        items = simulation._weighted_random_items(count)
        assert len(items) == len(set(items)) == count


def test_normal_day_ships_most_orders_on_time() -> None:
    simulation.reset(seed=1337, scenario_id="normal_day", policy_id="balanced")
    simulation.step_raw(2400)

    assert simulation.metrics["outboundCompleted"] >= 14
    assert simulation.metrics["onTimeCompletionRate"] >= 70.0
