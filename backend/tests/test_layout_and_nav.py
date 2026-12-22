"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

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


def test_pathfinding_respects_one_way_aisle_policy() -> None:
    grid = [[True for _ in range(4)] for _ in range(2)]
    path = a_star(
        {"col": 3, "row": 0},
        {"col": 0, "row": 0},
        grid,
        one_way_aisles=[{"row": 0, "colStart": 0, "colEnd": 3, "direction": "east"}],
    )

    for current, nxt in zip(path, path[1:]):
        assert not (current["row"] == 0 and nxt["row"] == 0 and nxt["col"] < current["col"])


def test_dynamic_congestion_cost_prefers_cooler_route() -> None:
    grid = [[True for _ in range(5)] for _ in range(3)]
    path = a_star(
        {"col": 0, "row": 1},
        {"col": 4, "row": 1},
        grid,
        cell_cost_fn=lambda _current, nxt, _t: 10 if nxt["row"] == 1 and 1 <= nxt["col"] <= 3 else 0,
    )

    assert any(cell["row"] != 1 for cell in path[1:-1])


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


def test_rolling_horizon_planner_preserves_swap_safety_contract() -> None:
    navigability = [[True] * 10 for _ in range(5)]
    planner = RollingHorizonPlanner(PlannerConfig(planning_window=40, commit_horizon=8))
    try:
        request = PlanPathsRequest(
            active=[
                {"id": 0, "cell": {"col": 0, "row": 2}, "taskType": "RETRIEVE"},
                {"id": 1, "cell": {"col": 8, "row": 2}, "taskType": "RETRIEVE"},
            ],
            goals={
                0: {"col": 8, "row": 2},
                1: {"col": 0, "row": 2},
            },
            fixed_paths={},
            preferred_paths={},
            environment=PlannerEnvironment(
                navigability=navigability,
                one_way_aisles=[],
                choke_points=set(),
                buffered_cells=set(),
            ),
            traffic=PlannerTrafficState(),
        )

        result = planner.plan_paths(request)
        path0 = result.paths[0]
        path1 = result.paths[1]

        max_t = max(len(path0), len(path1))
        for t in range(1, max_t):
            p0_prev = path0[min(t - 1, len(path0) - 1)]
            p0_curr = path0[min(t, len(path0) - 1)]
            p1_prev = path1[min(t - 1, len(path1) - 1)]
            p1_curr = path1[min(t, len(path1) - 1)]

            assert p0_curr != p1_curr
            assert not (p0_prev == p1_curr and p1_prev == p0_curr and p0_prev != p0_curr)
        assert result.committed_paths[0] == path0[:9]
    finally:
        planner.close()


def test_dispatch_prefers_lower_congestion_dropoff_option() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 20, "row": 9}
    pickup = {"col": 20, "row": 9}
    hot_dropoff = {"col": 19, "row": 9}
    cool_dropoff = {"col": 21, "row": 9}
    simulation.traffic_heat[(19, 9)] = 8.0

    selected = simulation._select_assignment([robot], [pickup], [hot_dropoff, cool_dropoff], None)

    assert selected is not None
    _, _, chosen_dropoff = selected
    assert chosen_dropoff == cool_dropoff


def test_dashboard_snapshot_reports_traffic_summary_and_heatmap() -> None:
    simulation.reset()
    simulation.blocked_moves = 4
    simulation.wait_ticks = 9
    simulation.route_churn = 3
    simulation.active_choke_reservations = 2
    simulation.traffic_heat[(16, 5)] = 10.0
    simulation.traffic_heat[(24, 6)] = 5.0

    payload = simulation.dashboard_snapshot()

    assert payload["trafficSummary"]["blockedMoves"] == 4
    assert payload["trafficSummary"]["waitTicks"] == 9
    assert payload["trafficSummary"]["routeChurn"] == 3
    assert payload["trafficSummary"]["activeChokeReservations"] == 2
    assert payload["congestionHeatmap"][0]["col"] == 16
    assert payload["congestionHeatmap"][0]["row"] == 5


def test_dock_approach_capacity_marks_overloaded_dock_unavailable() -> None:
    simulation.reset()
    simulation.tasks.clear()
    dock = simulation.warehouse["truckDocks"][0]
    for index in range(3):
        simulation.tasks.append(
            type("TaskStub", (), {
                "status": "ASSIGNED",
                "pickup_cell": dict(dock["serviceCells"][index]),
                "deposit_cell": None,
            })()
        )

    load = simulation._dock_approach_load()
    assert load[dock["id"]] == 3
    assert simulation._dock_approach_available(dock["serviceCells"][0], load) is False


def test_dock_interiors_are_not_navigable() -> None:
    # 36×27 grid; docks occupy rows 24–26 (interiors) and handoff row 23.
    # RECV-1: cols 1–4; SHIP-1: cols 26–29.
    grid = build_navigability_grid()
    assert grid[24][1] is False  # RECV-1 interior
    assert grid[25][2] is False  # RECV-1 interior
    assert grid[24][26] is False  # SHIP-1 interior
    assert grid[23][1] is False  # RECV-1 handoff
    assert grid[23][26] is False  # SHIP-1 handoff
    # Open floor between rack field and left bins (not a conveyor/rack cell).
    assert grid[10][10] is True


def test_pathfinding_waits_out_a_long_goal_reservation_without_searching_every_cell(monkeypatch) -> None:
    from backend.simulation import pathfinding

    expanded = 0
    real_neighbors = pathfinding.neighbors

    def counting_neighbors(cell, navigability):
        nonlocal expanded
        expanded += 1
        return real_neighbors(cell, navigability)

    monkeypatch.setattr(pathfinding, "neighbors", counting_neighbors)
    grid = [[True] * 30 for _ in range(20)]
    goal = {"col": 12, "row": 10}
    constraints = [Constraint(robot_id=0, t=t, col=12, row=10) for t in range(0, 30)]

    path = a_star({"col": 5, "row": 10}, goal, grid, constraints=constraints, robot_id=0)

    assert path[-1] == goal
    assert len(path) == 31
    assert expanded < 12_000


def test_pathfinding_returns_start_when_goal_is_walled_off() -> None:
    grid = [[True, False, True], [True, False, True]]
    start = {"col": 0, "row": 0}

    assert a_star(start, {"col": 2, "row": 1}, grid) == [start]
