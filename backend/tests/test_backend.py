import json
from pathlib import Path
import subprocess
import sys
import time

from fastapi.testclient import TestClient

from backend.app import app, simulation
from backend.benchmarking import benchmark_simulation
from backend.simulation.layout import build_navigability_grid
from backend.simulation.engine import OrderRecord, TICKS_PER_CELL
from backend.simulation.pathfinding import Constraint, a_star, prioritized_plan


client = TestClient(app)


def setup_function() -> None:
    simulation.reset()


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["currentTick"] == 0


def test_frame_endpoint_advances_simulation() -> None:
    simulation.step(10)
    response = client.get("/frame")
    assert response.status_code == 200
    payload = response.json()
    assert payload["snapshotId"] > 0
    assert payload["generatedAtMs"] > 0
    assert "dockModes" in payload
    assert payload["currentTick"] == 10
    assert len(payload["robots"]) == 10
    assert isinstance(payload["primaryRacks"], list)
    assert payload["primaryRacks"][0]["id"] == "A1"


def test_frame_metadata_is_monotonic() -> None:
    first = client.get("/frame").json()
    second = client.get("/frame").json()

    assert second["snapshotId"] > first["snapshotId"]
    assert second["generatedAtMs"] >= first["generatedAtMs"]


def test_dashboard_endpoint_contains_metrics_and_events() -> None:
    simulation.step(40)
    response = client.get("/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert "dockModes" in payload
    assert "metrics" in payload
    assert "eventLog" in payload
    assert len(payload["warehouse"]["truckDocks"]) == 5
    assert isinstance(payload["primaryRacks"], list)
    assert isinstance(payload["bufferRacks"], list)


def test_pause_resume_and_speed_controls() -> None:
    paused = client.get("/pause").json()
    tick_before = paused["currentTick"]
    assert client.get("/frame").json()["currentTick"] == tick_before

    client.get("/speed", params={"value": 2})
    resumed = client.get("/resume").json()
    assert resumed["currentTick"] == tick_before
    simulation.step(5)
    response = client.get("/frame")
    assert response.json()["currentTick"] == tick_before + 10


def test_lifespan_runner_advances_ticks_when_client_context_is_open() -> None:
    with TestClient(app) as local_client:
        start = local_client.get("/health").json()["currentTick"]
        time.sleep(0.25)
        end = local_client.get("/health").json()["currentTick"]

    assert end > start


def test_backend_benchmark_report_is_structurally_deterministic() -> None:
    first = benchmark_simulation(seed=7, warmup_ticks=5, measured_steps=12, ticks_per_step=2)
    second = benchmark_simulation(seed=7, warmup_ticks=5, measured_steps=12, ticks_per_step=2)

    assert first["simulation"]["finalTick"] == second["simulation"]["finalTick"] == 29
    assert first["simulation"]["measuredTicks"] == second["simulation"]["measuredTicks"] == 24
    assert first["planning"]["calls"] == second["planning"]["calls"]
    assert first["frame"]["averageBytes"] == second["frame"]["averageBytes"]
    assert first["dashboard"]["averageBytes"] == second["dashboard"]["averageBytes"]
    assert first["frame"]["averageSnapshotMs"] >= 0
    assert first["dashboard"]["averageSnapshotMs"] >= 0


def test_backend_benchmark_script_emits_parseable_json() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "scripts/benchmark_backend.py", "--steps", "8", "--warmup", "3", "--ticks-per-step", "2"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert payload["simulation"]["measuredTicks"] == 16
    assert payload["frame"]["averageBytes"] > 0
    assert payload["dashboard"]["averageBytes"] > 0
    assert payload["planning"]["calls"] >= 0


def test_pathfinding_prefers_fewer_turns_when_distance_is_similar() -> None:
    grid = [[True for _ in range(8)] for _ in range(8)]
    path = a_star({"col": 0, "row": 0}, {"col": 5, "row": 3}, grid)

    directions = []
    for current, nxt in zip(path, path[1:]):
        step = (nxt["col"] - current["col"], nxt["row"] - current["row"])
        if step != (0, 0):
            directions.append(step)

    turns = sum(1 for previous, current in zip(directions, directions[1:]) if previous != current)
    assert turns <= 1
    assert all(abs(dc) + abs(dr) <= 1 for dc, dr in directions)


def test_pathfinding_prefers_brief_wait_over_longer_detour() -> None:
    grid = [[True for _ in range(3)] for _ in range(2)]
    constraints = [Constraint(robot_id=0, t=1, col=1, row=0)]

    path = a_star(
        {"col": 0, "row": 0},
        {"col": 2, "row": 0},
        grid,
        constraints=constraints,
        robot_id=0,
    )

    assert path == [
        {"col": 0, "row": 0},
        {"col": 0, "row": 0},
        {"col": 1, "row": 0},
        {"col": 2, "row": 0},
    ]


def test_prioritized_plan_prevents_head_on_swaps() -> None:
    navigability = [[True] * 10 for _ in range(5)]
    active = [
        {"id": 0, "cell": {"col": 0, "row": 2}, "taskType": "RETRIEVE"},
        {"id": 1, "cell": {"col": 8, "row": 2}, "taskType": "RETRIEVE"},
    ]
    goals = {
        0: {"col": 8, "row": 2},
        1: {"col": 0, "row": 2},
    }

    planned, _, _ = prioritized_plan(active, goals, navigability)
    path0 = planned[0]
    path1 = planned[1]

    max_t = max(len(path0), len(path1))
    for t in range(1, max_t):
        p0_prev = path0[min(t - 1, len(path0) - 1)]
        p0_curr = path0[min(t, len(path0) - 1)]
        p1_prev = path1[min(t - 1, len(path1) - 1)]
        p1_curr = path1[min(t, len(path1) - 1)]

        assert p0_curr != p1_curr
        assert not (p0_prev == p1_curr and p1_prev == p0_curr and p0_prev != p0_curr)


def test_frame_progression_never_places_two_robots_on_same_cell() -> None:
    for _ in range(120):
        simulation.step(5)
        occupied = {(robot.cell["col"], robot.cell["row"]) for robot in simulation.robots}
        assert len(occupied) == len(simulation.robots)


def test_expanded_layout_initializes_ten_unique_robot_home_cells() -> None:
    home_cells = {(robot.home_cell["col"], robot.home_cell["row"]) for robot in simulation.robots}

    assert len(simulation.robots) == 10
    assert len(home_cells) == 10
    assert home_cells == {(42, row) for row in range(5)} | {(43, row) for row in range(5)}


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


def test_robot_must_reach_pickup_cell_before_picking() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    task = simulation.tasks[0] if simulation.tasks else None
    if task is None:
        simulation._generate_store_tasks()
        task = next(task for task in simulation.tasks if task.status == "PENDING")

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
    assert task.package_id in simulation.inbound_queue
    assert robot.carrying_package_id == ""


def test_shared_truck_dock_queue_positions_map_across_bottom_bays() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    assert simulation._truck_delivery_cell_for_package(package_id) == {"col": 3, "row": 14}

    sixth_package = simulation._new_package("A", "TRUCK_DELIVERY")
    simulation.inbound_queue.append(sixth_package.id)
    assert simulation._truck_delivery_cell_for_package(sixth_package.id) == {"col": 12, "row": 14}

    simulation._create_outbound_order()
    simulation._create_outbound_order()
    first_order = simulation.outbound_queue[0]
    second_order = simulation.outbound_queue[1]
    assert simulation._truck_pickup_cell_for_order(first_order.id) == {"col": 19, "row": 14}
    assert simulation._truck_pickup_cell_for_order(second_order.id) == {"col": 20, "row": 14}
    assert simulation.frame_snapshot()["dockModes"] == {
        "DOCK-1": "delivery",
        "DOCK-2": "delivery",
        "DOCK-3": "pickup",
        "DOCK-4": "idle",
        "DOCK-5": "idle",
    }


def test_dock_switches_mode_only_after_its_queue_clears() -> None:
    simulation.reset()
    simulation.inbound_queue[:] = [simulation.inbound_queue[0]]

    delivery_modes = simulation.frame_snapshot()["dockModes"]
    assert delivery_modes["DOCK-1"] == "delivery"

    simulation.inbound_queue.clear()
    simulation.outbound_queue.append(OrderRecord(id=simulation._next_order_id(), item_type="A", created_at=simulation.current_tick))

    pickup_modes = simulation.frame_snapshot()["dockModes"]
    assert pickup_modes["DOCK-1"] == "pickup"


def test_cross_dock_task_removes_package_from_waiting_inbound() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.inbound_queue.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_inbound.clear()

    package = simulation._new_package("A", "TRUCK_DELIVERY")
    simulation.inbound_queue.append(package.id)
    simulation._ensure_waiting_inbound(package.id)
    simulation.outbound_queue.append(OrderRecord(id=simulation._next_order_id(), item_type="A", created_at=simulation.current_tick))

    simulation._generate_cross_dock_tasks()

    cross_dock_task = next(task for task in simulation.tasks if task.type == "CROSS_DOCK")
    assert cross_dock_task.package_id == package.id
    assert package.id not in simulation.waiting_inbound


def test_dashboard_snapshot_ignores_stale_waiting_inbound_ids() -> None:
    simulation.reset()
    stale_package_id = simulation.inbound_queue[0]
    simulation.waiting_inbound.append(stale_package_id)
    simulation.packages.pop(stale_package_id, None)

    payload = simulation.dashboard_snapshot()

    assert all(entry["id"] != stale_package_id for entry in payload["waitingInbound"])


def test_dock_interiors_are_not_navigable() -> None:
    grid = build_navigability_grid()
    assert grid[16][3] is False
    assert grid[18][37] is False
    assert grid[15][3] is False
    assert grid[14][3] is True
    assert grid[12][4] is True
    assert grid[0][42] is True
