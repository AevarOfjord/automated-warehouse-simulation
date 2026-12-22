"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

def test_shared_truck_dock_queue_positions_map_across_bottom_bays() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    delivery_cell = simulation._truck_delivery_cell_for_package(package_id)
    assert delivery_cell is not None
    assert delivery_cell["row"] == 23

    first_shipping = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    second_shipping = simulation._new_package("B", "OUTBOUND_PLACEMENT", inventory_state="picked")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = first_shipping.id
    simulation.outbound_placement_slots[0] = second_shipping.id
    pickup_cell = simulation._truck_pickup_cell_for_package(first_shipping.id)
    assert pickup_cell is not None
    assert pickup_cell["row"] == 21


def test_conveyor_motion_advances_once_per_configured_interval() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    package = simulation._new_package("A", "STRAIGHT_CONVEYOR")
    simulation.straight_conveyor_slots[-1] = package.id

    simulation.step(1)

    assert simulation.straight_conveyor_slots[-2] == package.id

    simulation.step(INBOUND_CONVEYOR_TICKS_PER_CELL - 1)

    assert simulation.straight_conveyor_slots[-2] == package.id

    simulation.step(1)

    assert simulation.straight_conveyor_slots[-3] == package.id
    assert simulation.packages[package.id].location == "STRAIGHT_CONVEYOR"


def test_dock_switches_mode_only_after_its_queue_clears() -> None:
    simulation.reset()
    simulation.inbound_queue[:] = [simulation.inbound_queue[0]]

    delivery_modes = simulation.frame_snapshot()["dockModes"]
    assert any(mode == "delivery" for mode in delivery_modes.values())

    simulation.inbound_queue.clear()
    wave = simulation.shipping_waves[0]
    wave.state = "active"
    wave.assigned_dock_id = "SHIP-1"
    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = package.id

    pickup_modes = simulation.frame_snapshot()["dockModes"]
    assert any(mode == "pickup" for mode in pickup_modes.values())


def test_maintenance_route_enters_service_cell_from_same_column_access_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    mover.cell = {"col": 20, "row": 25}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    goal = {"col": 22, "row": 26}
    path = simulation._route_avoiding_stationary_robots(mover, goal)

    assert path[-1] == goal
    assert len(path) >= 2
    assert path[-2] in ({"col": 21, "row": 26}, {"col": 22, "row": 25})



def test_log_entry_ids_stay_unique_after_the_logs_are_full(sim) -> None:
    for _ in range(80):
        sim._push_event("info", "inbound", "event")
        sim._push_decision("dispatch", "decision")
    for log in (sim.event_log, sim.decision_log):
        ids = [entry["id"] for entry in log]
        assert len(ids) == len(set(ids)) == 50


def test_dock_utilization_counts_shipping_docks_with_an_active_wave(sim) -> None:
    sim.reset(seed=1337)
    sim.step(900)
    assigned = {wave.assigned_dock_id for wave in sim.shipping_waves if wave.assigned_dock_id}
    assert assigned
    utilization = sim.dashboard_snapshot()["analyticsSummary"]["dockUtilization"]
    assert all(utilization[dock_id] > 0 for dock_id in assigned)
    assert all(value <= 100 for value in utilization.values())


def test_repeating_decision_is_logged_once_per_interval(sim) -> None:
    sim.decision_log.clear()
    for _ in range(150):
        sim._push_repeating_decision("dispatch", "Still congested", reason="congested")
        sim.current_tick += 1
    assert len(sim.decision_log) == 2
