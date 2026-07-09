"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

def test_workers_are_assigned_to_stations() -> None:
    worker_station_types = {worker.station_type for worker in simulation.workers}
    dock_counts: dict[str, int] = {}
    for worker in simulation.workers:
        dock_counts[worker.dock_id] = dock_counts.get(worker.dock_id, 0) + 1

    assert len(simulation.workers) == 8
    assert worker_station_types == {"receiving", "shipping"}
    assert dock_counts == {"RECV-1": 2, "RECV-2": 2, "SHIP-1": 2, "SHIP-2": 2}
    assert all(len(worker.walk_cells) == 2 for worker in simulation.workers)
    assert all(len(worker.pickup_cells) == 2 for worker in simulation.workers)
    assert all(len(worker.dropoff_cells) == 2 for worker in simulation.workers)
    assert simulation.workers[0].walk_cells == [{"col": 1, "row": 22}, {"col": 2, "row": 22}]
    assert simulation.workers[0].pickup_cells == [{"col": 1, "row": 23}, {"col": 2, "row": 23}]
    assert simulation.workers[0].dropoff_cells == [{"col": 1, "row": 21}, {"col": 2, "row": 21}]
    assert all(station.assigned_worker_id for station in simulation.stations)


def test_manual_exception_routes_package_to_exception_queue() -> None:
    station = simulation._station("pack")
    worker = simulation._station_worker(station)
    package = simulation._new_package("A", "PACK_QUEUE", inventory_state="picked")
    package.order_id = simulation._new_order("A").id

    raised = simulation._maybe_raise_manual_exception(station, worker, package, force=True)

    assert raised is True
    assert package.id in simulation.exception_queue
    assert package.inventory_state == "awaiting_inspection"
    assert simulation.orders[package.order_id].status == "exception"


def test_exception_station_returns_package_to_flow() -> None:
    package = simulation._new_package("B", "EXCEPTION_QUEUE", inventory_state="awaiting_inspection")
    package.exception_return_queue = "pack"
    simulation._enqueue_package(simulation.exception_queue, package.id)

    simulation._resolve_exception_package(package)

    assert package.id not in simulation.exception_queue
    assert package.id in simulation.pack_queue
    assert package.inventory_state == "picked"


def test_worker_snapshot_exposes_owned_walk_pick_and_drop_bands() -> None:
    simulation.reset()

    snapshot = simulation.frame_snapshot()
    worker = next(entry for entry in snapshot["workers"] if entry["id"] == "worker-recv-1a")

    assert worker["walkCells"] == [{"col": 1, "row": 22}, {"col": 2, "row": 22}]
    assert worker["pickupCells"] == [{"col": 1, "row": 23}, {"col": 2, "row": 23}]
    assert worker["dropoffCells"] == [{"col": 1, "row": 21}, {"col": 2, "row": 21}]
    assert worker["currentAction"] == "idle"
    assert worker["pixelPos"] == simulation._cell_to_pixel({"col": 1, "row": 22})


def test_station_processing_and_queue_age_are_exposed_in_dashboard() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.inbound_queue.clear()
    simulation.staged_inbound.clear()
    simulation.stow_queue.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("A", "STOW_QUEUE", inventory_state="staged")
    package.queue_entered_at = 0
    simulation.stow_queue.append(package.id)
    simulation.current_tick = 25
    simulation._process_stations()
    receiving_station = simulation._station("receiving")
    stow_station = simulation._station("stow")
    assert receiving_station.active_work_id == ""
    assert stow_station.active_work_id == package.id
    simulation._complete_station_work(stow_station)
    simulation.current_tick = 50

    payload = simulation.dashboard_snapshot()
    receiving = next(station for station in payload["stations"] if station["type"] == "receiving")
    stow = next(station for station in payload["stations"] if station["type"] == "stow")

    assert receiving["processedCount"] == 0
    assert stow["processedCount"] == 1
    assert payload["queueAges"]["stowReady"] >= 0.0
    assert payload["metrics"]["queueDepth"]["stowReady"] == 1
    assert package.id in simulation.stow_ready_queue

