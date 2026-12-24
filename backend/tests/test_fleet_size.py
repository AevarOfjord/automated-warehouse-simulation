"""The number of robots is a run setting: the floor, the control system and the API follow it."""

from __future__ import annotations

from collections import Counter

import pytest

from backend.analytics.benchmarking import benchmark_simulation
from backend.simulation.engine import WarehouseSimulation
from backend.simulation.layout import (
    CHOKE_POINTS,
    DEFAULT_FLEET_SIZE,
    MAX_FLEET_SIZE,
    MIN_FLEET_SIZE,
    build_navigability_grid,
    build_warehouse,
)


def _with_fleet(fleet_size: int, **settings) -> WarehouseSimulation:
    simulation = WarehouseSimulation()
    simulation.reset(fleet_size=fleet_size, **settings)
    return simulation


@pytest.mark.parametrize("fleet_size", [MIN_FLEET_SIZE, 7, DEFAULT_FLEET_SIZE, 13, MAX_FLEET_SIZE])
def test_every_robot_has_its_own_charger_on_free_floor(fleet_size: int) -> None:
    simulation = _with_fleet(fleet_size)
    homes = [(robot.home_cell["col"], robot.home_cell["row"]) for robot in simulation.robots]
    chargers = [(cell["col"], cell["row"]) for cell in simulation.warehouse["chargingArea"]["serviceCells"]]

    assert homes == chargers
    assert len(set(homes)) == fleet_size
    assert len({robot.color for robot in simulation.robots}) == fleet_size
    grid = build_navigability_grid()
    maintenance = {(cell["col"], cell["row"]) for cell in simulation.warehouse["maintenanceArea"]["cells"]}
    assert all(grid[row][col] and (col, row) not in maintenance for col, row in homes)


def test_the_default_fleet_keeps_the_original_floor() -> None:
    assert build_warehouse()["chokePoints"] == CHOKE_POINTS
    assert len(build_warehouse()["parkingSpots"]) == 12


@pytest.mark.parametrize("fleet_size", [MIN_FLEET_SIZE - 1, MAX_FLEET_SIZE + 1])
def test_a_fleet_without_chargers_is_refused_and_the_run_goes_on(sim, fleet_size: int) -> None:
    sim.step_raw(5)
    with pytest.raises(ValueError, match="fleet size"):
        sim.reset(fleet_size=fleet_size)
    assert sim.current_tick == 5
    assert sim.fleet_size == DEFAULT_FLEET_SIZE


def test_roles_and_task_limit_scale_with_the_fleet() -> None:
    def roles(fleet_size: int) -> Counter:
        return Counter(robot.dispatch_role for robot in _with_fleet(fleet_size).robots)

    assert roles(12) == {"inbound": 4, "flex": 4, "outbound": 4}
    assert roles(24) == {"inbound": 8, "flex": 8, "outbound": 8}
    assert roles(4) == {"inbound": 1, "flex": 2, "outbound": 1}

    simulation = _with_fleet(24, policy_id="balanced")
    assert simulation.max_tasks_in_flight == 36
    simulation.set_policy("throughput")
    assert simulation.max_tasks_in_flight == 48


def test_orders_do_not_depend_on_the_fleet() -> None:
    def orders(fleet_size: int) -> list:
        return [
            (order.id, order.priority, [line.item_type for line in order.line_items])
            for order in _with_fleet(fleet_size, seed=5).orders.values()
        ]

    assert orders(4) == orders(24)


@pytest.mark.parametrize("policy_id", ["balanced", "joint_planning"])
def test_a_full_floor_ships_orders_without_robots_sharing_a_cell(policy_id: str) -> None:
    simulation = _with_fleet(MAX_FLEET_SIZE, seed=7, policy_id=policy_id)
    for _ in range(1200):
        simulation.step_raw()
        cells = [(robot.cell["col"], robot.cell["row"]) for robot in simulation.robots]
        assert len(set(cells)) == len(cells)
    assert simulation.metrics["outboundCompleted"] > 0


def test_every_robot_of_the_largest_fleet_reaches_its_charger() -> None:
    simulation = _with_fleet(MAX_FLEET_SIZE, seed=3)
    simulation.fault_mean_seconds = 1e12
    simulation.next_fault_tick = 10**12
    simulation.step_raw(600)
    for robot in simulation.robots:
        robot.battery_level = 30.0
    charged: set[int] = set()
    for _ in range(3000):
        simulation.step_raw()
        for robot in simulation.robots:
            if robot.state == "CHARGING":
                assert robot.cell == robot.home_cell
                charged.add(robot.id)
        if len(charged) == MAX_FLEET_SIZE:
            return
    raise AssertionError(f"never charged: {sorted(set(range(MAX_FLEET_SIZE)) - charged)}")


def test_reset_changes_the_fleet_and_later_resets_keep_it(client) -> None:
    assert len(client.get("/reset", params={"robots": 20}).json()["robots"]) == 20
    assert len(client.get("/reset", params={"seed": 9}).json()["robots"]) == 20
    dashboard = client.get("/dashboard").json()
    assert dashboard["controlSummary"]["currentFleetSize"] == 20
    assert len(dashboard["warehouse"]["chargingArea"]["serviceCells"]) == 20
    assert client.get("/reset", params={"robots": MAX_FLEET_SIZE + 1}).status_code == 422
    assert client.get("/reset", params={"robots": MIN_FLEET_SIZE - 1}).status_code == 422


def test_catalog_states_the_fleet_sizes_the_floor_allows(client) -> None:
    assert client.get("/scenarios").json()["fleetSize"] == {
        "min": MIN_FLEET_SIZE,
        "max": MAX_FLEET_SIZE,
        "default": DEFAULT_FLEET_SIZE,
    }


def test_prerun_uses_the_live_fleet_unless_told_otherwise(client) -> None:
    client.get("/reset", params={"robots": 16})
    assert client.post("/prerun", params={"minutes": 0.5}).json()["fleetSize"] == 16
    assert client.post("/prerun", params={"minutes": 0.5, "robots": 6}).json()["fleetSize"] == 6
    assert len(client.get("/prerun/frames").json()["frames"][0]["robots"]) == 6


def test_benchmark_runs_the_requested_fleet() -> None:
    report = benchmark_simulation(fleet_size=16, warmup_ticks=0, measured_steps=5)
    assert report["fleetSize"] == 16
    assert len(report["lastFrame"]["robots"]) == 16
    assert all(robot["homeCell"] for robot in report["lastFrame"]["robots"])
