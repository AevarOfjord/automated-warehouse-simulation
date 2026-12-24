"""The joint planner (conflict-based search), and robots carrying out its plan in the planned order."""

from __future__ import annotations

from itertools import combinations

import pytest

from backend.orchestration.plan_order import PlannedOrder
from backend.simulation.engine import WarehouseSimulation
from backend.simulation.pathfinding import a_star, path_cost
from backend.simulation.planner import (
    PlannerConfig,
    PlannerEnvironment,
    PlannerTrafficState,
    PlanPathsRequest,
    RollingHorizonPlanner,
)


def _cell(col: int, row: int) -> dict:
    return {"col": col, "row": row}


def _path(*cells: tuple[int, int]) -> list[dict]:
    return [_cell(*cell) for cell in cells]


def _grid(rows: list[str]) -> list[list[bool]]:
    return [[char != "#" for char in row] for row in rows]


def _planner(kind: str, **config) -> RollingHorizonPlanner:
    planner = RollingHorizonPlanner(
        PlannerConfig(**{"planning_window": 60, "joint": True, **config}), prefer_native=kind == "native"
    )
    if kind == "native" and planner.native_error:
        pytest.skip(f"native planner not available: {planner.native_error}")
    return planner


def _request(grid, trips, *, fixed=None, adjustable=(), segments=(), chokes=()) -> PlanPathsRequest:
    """``trips`` maps robot id to (start, goal). Ids in ``adjustable`` keep their route in ``fixed``."""

    def entry(robot_id: int) -> dict:
        return {"id": robot_id, "cell": _cell(*trips[robot_id][0]), "taskType": "STORE", "priorityRank": 2}

    return PlanPathsRequest(
        active=[entry(robot_id) for robot_id in trips if robot_id not in adjustable],
        goals={robot_id: _cell(*goal) for robot_id, (_, goal) in trips.items()},
        fixed_paths=fixed or {},
        preferred_paths={},
        environment=PlannerEnvironment(
            navigability=grid,
            one_way_aisles=[],
            choke_points=set(chokes),
            buffered_cells=set(),
            exclusive_segments=tuple(frozenset(segment) for segment in segments),
        ),
        traffic=PlannerTrafficState(),
        adjustable=[entry(robot_id) for robot_id in adjustable],
    )


def _at(path: list[dict], t: int) -> tuple[int, int]:
    cell = path[min(t, len(path) - 1)]
    return cell["col"], cell["row"]


def _assert_no_collisions(paths: dict[int, list[dict]], steps: int = 24) -> None:
    for (a, first), (b, second) in combinations(paths.items(), 2):
        for t in range(1, steps + 1):
            assert _at(first, t) != _at(second, t), f"{a} and {b} meet at step {t}"
            swapped = _at(first, t) == _at(second, t - 1) and _at(second, t) == _at(first, t - 1)
            assert not swapped, f"{a} and {b} swap at step {t}"


def _total_cost(paths: dict[int, list[dict]]) -> float:
    return sum(path_cost(path) for path in paths.values())


both_planners = pytest.mark.parametrize("kind", ["python", "native"])

# One lane with a single bay above it. Whoever is let through first decides how long both take.
LANE_WITH_BAY = _grid(["#####.###", "........."])


@both_planners
def test_head_on_robots_pass_at_the_bay(kind) -> None:
    result = _planner(kind).plan_paths(_request(LANE_WITH_BAY, {0: ((0, 1), (8, 1)), 1: ((8, 1), (0, 1))}))

    assert result.solved and result.conflicts_resolved > 0
    assert result.paths[0][-1] == _cell(8, 1)
    assert result.paths[1][-1] == _cell(0, 1)
    _assert_no_collisions(result.paths)


@both_planners
def test_joint_plan_finds_a_way_where_priority_order_leaves_a_robot_without_one(kind) -> None:
    # The bay is next to robot 0. Planned first, it drives past and shuts robot 1 in.
    grid = _grid(["#.###", "....."])
    request = _request(grid, {0: ((0, 1), (4, 1)), 1: ((4, 1), (0, 1))})

    one_by_one = _planner(kind, joint=False).plan_paths(request)
    assert one_by_one.paths[1] == [_cell(4, 1)]

    together = _planner(kind).plan_paths(request)
    assert together.solved
    assert _cell(1, 0) in together.paths[0], "robot 0 lets robot 1 out first"
    assert together.paths[1][-1] == _cell(0, 1)
    _assert_no_collisions(together.paths)


@both_planners
def test_a_driving_robot_gives_way_when_that_is_the_only_answer(kind) -> None:
    route = _path(*((col, 1) for col in range(9)))
    trips = {0: ((0, 1), (8, 1)), 1: ((8, 1), (0, 1))}
    result = _planner(kind).plan_paths(_request(LANE_WITH_BAY, trips, fixed={0: route}, adjustable=(0,)))

    assert result.solved
    _assert_no_collisions(result.paths)


@both_planners
def test_a_driving_robot_keeps_its_route_when_nothing_is_in_the_way(kind) -> None:
    grid = _grid(["........."] * 5)
    detour = _path((0, 0), (0, 1), (1, 1), (1, 0), (2, 0), (3, 0))
    trips = {0: ((0, 0), (3, 0)), 1: ((0, 4), (8, 4))}
    result = _planner(kind).plan_paths(_request(grid, trips, fixed={0: detour}, adjustable=(0,)))

    assert result.paths[0] == detour
    assert result.conflicts_resolved == 0


@both_planners
def test_one_robot_at_a_time_in_an_exclusive_segment(kind) -> None:
    grid = _grid(["###.###", ".......", "###.###"])
    segment = {(2, 1), (3, 1), (4, 1)}
    trips = {0: ((0, 1), (6, 1)), 1: ((3, 0), (3, 2))}
    result = _planner(kind).plan_paths(_request(grid, trips, segments=[segment]))

    assert result.solved
    for t in range(1, 25):
        assert not (_at(result.paths[0], t) in segment and _at(result.paths[1], t) in segment)


@both_planners
def test_choke_point_gets_a_free_step_between_two_robots(kind) -> None:
    grid = _grid([".......", "###.###", "......."])
    trips = {0: ((3, 0), (0, 2)), 1: ((2, 0), (6, 2))}
    result = _planner(kind).plan_paths(_request(grid, trips, chokes=[(3, 1)]))

    visits = {robot_id: {t for t in range(len(path)) if _at(path, t) == (3, 1)} for robot_id, path in result.paths.items()}
    assert result.solved
    assert min(abs(a - b) for a in visits[0] for b in visits[1]) >= 2


@both_planners
def test_robots_that_cannot_pass_fall_back_to_priority_order(kind) -> None:
    grid = _grid(["......"])
    trips = {0: ((0, 0), (5, 0)), 1: ((5, 0), (0, 0))}
    result = _planner(kind).plan_paths(_request(grid, trips))
    one_by_one = _planner(kind, joint=False).plan_paths(_request(grid, trips))

    assert not result.solved
    assert result.ordered_steps == 0
    assert result.paths == one_by_one.paths


def test_python_and_native_search_agree_on_cost() -> None:
    grid = _grid(["........", ".##..##.", "........", ".##..##.", "........"])
    trips = {
        0: ((0, 0), (7, 4)),
        1: ((7, 4), (0, 0)),
        2: ((0, 4), (7, 0)),
        3: ((7, 0), (0, 4)),
        4: ((3, 2), (4, 0)),
    }
    results = [_planner(kind).plan_paths(_request(grid, trips)) for kind in ("python", "native")]

    for result in results:
        assert result.solved
        _assert_no_collisions(result.paths)
    assert _total_cost(results[0].paths) == pytest.approx(_total_cost(results[1].paths), abs=1.0)


def test_path_cost_matches_what_the_search_minimises() -> None:
    grid = _grid(["....", "....", "...."])
    direct = a_star(_cell(0, 0), _cell(3, 2), grid)
    assert path_cost(direct) == pytest.approx(5 + 0.12)  # five moves and one turn


# ── Carrying out the plan ────────────────────────────────────────────────────


class _Robot:
    def __init__(self, robot_id: int, path: list[dict], state: str = "TO_DROPOFF") -> None:
        self.id = robot_id
        self.path = path
        self.planned_path = path
        self.cell = path[0]
        self.state = state

    def move(self) -> None:
        self.path = self.path[1:]
        self.cell = self.path[0]


def _follow(robots: list[_Robot], segments=()) -> PlannedOrder:
    order = PlannedOrder()
    order.follow({robot.id: robot.path for robot in robots}, [frozenset(segment) for segment in segments], 24)
    return order


def test_early_robot_waits_for_the_one_planned_first() -> None:
    first = _Robot(0, _path((0, 1), (1, 1), (2, 1), (3, 1)))
    second = _Robot(1, _path((2, 3), (2, 3), (2, 2), (2, 2), (2, 1), (2, 0)))
    order = _follow([first, second])
    for _ in range(3):
        second.move()

    assert order.held_back([second], [first, second]) == {1: 0}
    for _ in range(3):
        first.move()
    assert order.held_back([second], [first, second]) == {}


def test_planned_waits_are_skipped_once_the_way_is_clear() -> None:
    first = _Robot(0, _path((0, 1), (1, 1), (2, 1), (3, 1)))
    second = _Robot(1, _path((2, 2), (2, 2), (2, 2), (2, 2), (2, 1), (2, 0)))
    order = _follow([first, second])

    order.skip_waits([first, second])
    assert second.path[1] == _cell(2, 2)
    for _ in range(3):
        first.move()
    order.skip_waits([first, second])
    assert second.path == _path((2, 2), (2, 1), (2, 0))
    assert set(order.followers([first, second])) == {0, 1}


def test_robots_due_in_each_others_segment_trade_places() -> None:
    upper, lower = {(0, 0), (1, 0), (2, 0)}, {(0, 1), (1, 1), (2, 1)}
    down = _Robot(0, _path((0, 0), (0, 1), (0, 2)))
    up = _Robot(1, _path((1, 1), (1, 0), (1, -1)))
    order = _follow([down, up], [upper, lower])

    assert order.held_back([down], [down, up]) == {0: 1}, "one alone has to wait for the other"
    assert order.held_back([down, up], [down, up]) == {}


def test_robot_sent_another_way_no_longer_follows_the_plan() -> None:
    robot = _Robot(0, _path((0, 0), (1, 0), (2, 0)))
    order = _follow([robot])
    robot.path = _path((0, 0), (0, 1))

    assert order.followers([robot]) == {}


def test_joint_policy_differs_from_balanced_only_in_how_paths_are_planned() -> None:
    from backend.domain.policies import policy_bundle

    joint, balanced = policy_bundle("joint_planning").as_dict(), policy_bundle("balanced").as_dict()
    assert joint["tuning"] == balanced["tuning"]
    assert {key for key in joint["plugins"] if joint["plugins"][key] != balanced["plugins"][key]} == {"traffic"}


@pytest.mark.parametrize("seed", [1, 2])
def test_joint_plan_keeps_robots_apart_and_never_holds_one_for_long(seed) -> None:
    sim = WarehouseSimulation()
    try:
        sim.reset(seed=seed, policy_id="joint_planning")
        assert sim.planner.config.joint
        followed = 0
        for _ in range(900):
            sim.step_raw(1)
            cells = [(robot.cell["col"], robot.cell["row"]) for robot in sim.robots]
            assert len(set(cells)) == len(cells), f"two robots on one cell at tick {sim.current_tick}"
            followed += bool(sim.planned_order.followers(sim.robots))
            for robot in sim.robots:
                assert robot.move_timer < 60, f"R{robot.id} has waited since tick {sim.current_tick - 60}"
        assert followed > 300
        assert sim.metrics["cbsConflictsResolved"] > 0
        sim.set_policy("balanced")
        sim.step_raw(30)
        assert not sim.planned_order.followers(sim.robots)
    finally:
        sim.close()
