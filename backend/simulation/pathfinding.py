from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from typing import AbstractSet as Set, Optional

WAIT_COST = 0.82
WAIT_STREAK_PENALTY = 0.32
STRAIGHT_MOVE_COST = 1.0
TURN_COST = 0.12
ROUTE_DEVIATION_COST = 0.16
MAX_WAIT_STREAK = 3
DYNAMIC_CONGESTION_MULTIPLIER = 0.28
# Steps a robot is assumed to stay on the last cell of its path, to pick up or drop off there.
GOAL_HOLD_STEPS = 22


def _transition_allowed(
    current: dict,
    nxt: dict,
    one_way_aisles: Optional[list[dict]],
) -> bool:
    if not one_way_aisles or (current["col"] == nxt["col"] and current["row"] == nxt["row"]):
        return True
    dc = nxt["col"] - current["col"]
    dr = nxt["row"] - current["row"]
    if dr != 0:
        return True
    for aisle in one_way_aisles:
        if current["row"] != aisle["row"] or nxt["row"] != aisle["row"]:
            continue
        if not (aisle["colStart"] <= current["col"] <= aisle["colEnd"] and aisle["colStart"] <= nxt["col"] <= aisle["colEnd"]):
            continue
        if aisle["direction"] == "east" and dc < 0:
            return False
        if aisle["direction"] == "west" and dc > 0:
            return False
    return True


@dataclass(frozen=True)
class Constraint:
    robot_id: int
    t: int
    col: Optional[int] = None
    row: Optional[int] = None
    from_col: Optional[int] = None
    from_row: Optional[int] = None
    to_col: Optional[int] = None
    to_row: Optional[int] = None
    is_edge: bool = False


def cell_key(cell: dict) -> tuple[int, int]:
    return cell["col"], cell["row"]


def distance(a: dict, b: dict) -> float:
    return abs(a["col"] - b["col"]) + abs(a["row"] - b["row"])


def neighbors(cell: dict, navigability: list[list[bool]]) -> list[dict]:
    result: list[dict] = []
    width = len(navigability[0])
    height = len(navigability)

    for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        col = cell["col"] + dc
        row = cell["row"] + dr
        if not (0 <= col < width and 0 <= row < height):
            continue
        if not navigability[row][col]:
            continue
        result.append({"col": col, "row": row})

    # Wait-in-place is always an option
    result.append({"col": cell["col"], "row": cell["row"]})
    return result


def _index_constraints(robot_id: int, constraints: list[Constraint]) -> tuple[set[tuple], set[tuple]]:
    """Hash constraints by time step so each A* expansion is O(1), not a scan of every reservation."""
    blocked_cells: set[tuple] = set()
    blocked_edges: set[tuple] = set()
    for constraint in constraints:
        if constraint.robot_id != robot_id:
            continue
        if constraint.is_edge:
            blocked_edges.add(
                (constraint.from_col, constraint.from_row, constraint.to_col, constraint.to_row, constraint.t)
            )
        else:
            blocked_cells.add((constraint.col, constraint.row, constraint.t))
    return blocked_cells, blocked_edges


def _steps_to_goal(
    goal: dict,
    navigability: list[list[bool]],
    one_way_aisles: Optional[list[dict]],
) -> dict[tuple[int, int], int]:
    """Fewest moves from each cell to the goal over walls and one-way aisles, ignoring other robots."""
    steps = {cell_key(goal): 0}
    frontier = deque([goal])
    while frontier:
        cell = frontier.popleft()
        for previous in neighbors(cell, navigability):
            if cell_key(previous) in steps or not _transition_allowed(previous, cell, one_way_aisles):
                continue
            steps[cell_key(previous)] = steps[cell_key(cell)] + 1
            frontier.append(previous)
    return steps


def _cost_to_goal(
    goal: dict,
    navigability: list[list[bool]],
    one_way_aisles: Optional[list[dict]],
    congestion_cost,
) -> dict[tuple[int, int], float]:
    """Cheapest move plus congestion cost from each cell to the goal, ignoring other robots and turns."""
    costs = {cell_key(goal): 0.0}
    frontier = [(0.0, cell_key(goal))]
    while frontier:
        cost, (col, row) = heappop(frontier)
        if cost > costs[(col, row)]:
            continue
        cell = {"col": col, "row": row}
        entered = cost + STRAIGHT_MOVE_COST + congestion_cost(cell)
        for previous in neighbors(cell, navigability):
            key = cell_key(previous)
            if entered < costs.get(key, float("inf")) and _transition_allowed(previous, cell, one_way_aisles):
                costs[key] = entered
                heappush(frontier, (entered, key))
    return costs


@dataclass(frozen=True)
class GoalMap:
    """Distances from every cell to one goal. They ignore other robots, so repeated searches can share them."""

    steps: dict[tuple[int, int], int]
    costs: dict[tuple[int, int], float]


def goal_map(
    goal: dict,
    navigability: list[list[bool]],
    one_way_aisles: Optional[list[dict]] = None,
    cell_cost_fn=None,
) -> GoalMap:
    def congestion_cost(cell: dict) -> float:
        return 0.0 if cell_cost_fn is None else DYNAMIC_CONGESTION_MULTIPLIER * float(cell_cost_fn(cell, cell, 0))

    return GoalMap(
        steps=_steps_to_goal(goal, navigability, one_way_aisles),
        costs=_cost_to_goal(goal, navigability, one_way_aisles, congestion_cost),
    )


def _next_free_goal_steps(goal: dict, blocked_cells: set[tuple], max_horizon: int) -> list[Optional[int]]:
    """For each time step, the first step from then on at which the goal is free (None if there is none)."""
    next_free: list[Optional[int]] = [None] * (max_horizon + 1)
    upcoming: Optional[int] = None
    for t in range(max_horizon, -1, -1):
        if (goal["col"], goal["row"], t) not in blocked_cells:
            upcoming = t
        next_free[t] = upcoming
    return next_free


def a_star(
    start: dict,
    goal: dict,
    navigability: list[list[bool]],
    constraints: Optional[list[Constraint]] = None,
    robot_id: int = -1,
    max_horizon: int = 120,
    preferred_path: Optional[list[dict]] = None,
    one_way_aisles: Optional[list[dict]] = None,
    cell_cost_fn=None,
) -> list[dict]:
    """Cheapest path for one robot that respects the constraints addressed to it."""
    blocked_cells, blocked_edges = _index_constraints(robot_id, constraints or [])
    return find_path(
        start,
        goal,
        navigability,
        blocked_cells,
        blocked_edges,
        max_horizon=max_horizon,
        preferred_path=preferred_path,
        one_way_aisles=one_way_aisles,
        cell_cost_fn=cell_cost_fn,
    )


def find_path(
    start: dict,
    goal: dict,
    navigability: list[list[bool]],
    blocked_cells: Set[tuple],
    blocked_edges: Set[tuple],
    max_horizon: int = 120,
    preferred_path: Optional[list[dict]] = None,
    one_way_aisles: Optional[list[dict]] = None,
    cell_cost_fn=None,
    known_distances: Optional[GoalMap] = None,
) -> list[dict]:
    """A* with parent-pointer path reconstruction.

    ``blocked_cells`` holds (col, row, step) and ``blocked_edges`` (from col, from row, to col,
    to row, step). Returns just the start when there is no path.

    Avoids copying the growing path list at every heap push (was O(n²) memory).
    Each node stores only its parent key; path is reconstructed once on goal reach.

    With reservations in play the heuristic is the larger of two lower bounds: the cheapest
    route through current traffic, and the moves still needed plus the wait until the goal is
    free. Without them a busy floor or a reserved goal makes the search visit nearly every cell
    at every time step. A lone route has nothing to wait for, so it uses plain distance.
    ``cell_cost_fn`` must depend only on the cell entered; its result is cached per cell.
    """
    preferred_keys = [cell_key(cell) for cell in preferred_path] if preferred_path else []
    congestion_costs: dict[tuple[int, int], float] = {}

    def congestion_cost_at(cell: dict) -> float:
        if cell_cost_fn is None:
            return 0.0
        key = cell_key(cell)
        if key not in congestion_costs:
            congestion_costs[key] = DYNAMIC_CONGESTION_MULTIPLIER * float(cell_cost_fn(cell, cell, 0))
        return congestion_costs[key]

    def remaining_cost(cell: dict, t: int) -> Optional[float]:
        """Lower bound on the cost to the goal, or None if it is out of reach inside the horizon."""
        if not has_reservations:
            return distance(cell, goal)
        moves = steps.get(cell_key(cell))
        if moves is None or t + moves > max_horizon:
            return None
        arrival = next_free[t + moves]
        if arrival is None:
            return None
        return max(
            route_costs[cell_key(cell)],
            moves * STRAIGHT_MOVE_COST + (arrival - t - moves) * WAIT_COST,
        )

    has_reservations = bool(blocked_cells or blocked_edges)
    timeless = not has_reservations and not preferred_keys
    visited: set[tuple[int, int, int, int]] = set()
    if has_reservations:
        distances = known_distances or goal_map(goal, navigability, one_way_aisles, cell_cost_fn)
        steps, route_costs = distances.steps, distances.costs
        next_free = _next_free_goal_steps(goal, blocked_cells, max_horizon)
    start_key = (start["col"], start["row"], 0, 0, 0, 0)

    frontier: list[tuple[float, float, tuple]] = []
    heappush(frontier, (distance(start, goal), 0.0, start_key))
    best_cost: dict[tuple, float] = {start_key: 0.0}
    # None means "this is the root node"
    parent: dict[tuple, Optional[tuple]] = {start_key: None}

    while frontier:
        _, cost, key = heappop(frontier)

        # Skip stale heap entries (a cheaper path to this state was found later)
        if best_cost.get(key, float("inf")) < cost:
            continue

        col, row, time_step, prev_dc, prev_dr, wait_streak = key
        current = {"col": col, "row": row}

        if col == goal["col"] and row == goal["row"]:
            # Reconstruct path from parent pointers — O(path_length)
            path: list[dict] = []
            k: Optional[tuple] = key
            while k is not None:
                c, r, *_ = k
                path.append({"col": c, "row": r})
                k = parent[k]
            path.reverse()
            return path

        if time_step >= max_horizon:
            continue

        options = neighbors(current, navigability)
        if timeless:
            # Costs do not change over time, so the first visit is the cheapest and waiting never helps.
            if (col, row, prev_dc, prev_dr) in visited:
                continue
            visited.add((col, row, prev_dc, prev_dr))
            options.pop()

        for nxt in options:
            next_t = time_step + 1
            if not _transition_allowed(current, nxt, one_way_aisles):
                continue
            if (nxt["col"], nxt["row"], next_t) in blocked_cells:
                continue
            if (col, row, nxt["col"], nxt["row"], next_t) in blocked_edges:
                continue
            remaining = remaining_cost(nxt, next_t)
            if remaining is None:
                continue
            dc = nxt["col"] - current["col"]
            dr = nxt["row"] - current["row"]
            if dc == 0 and dr == 0:
                next_wait_streak = min(MAX_WAIT_STREAK, wait_streak + 1)
                move_cost = WAIT_COST + WAIT_STREAK_PENALTY * max(next_wait_streak - 1, 0)
            else:
                next_wait_streak = 0
                move_cost = STRAIGHT_MOVE_COST
            turn_cost = 0.0
            if (dc != 0 or dr != 0) and (prev_dc != 0 or prev_dr != 0) and (dc, dr) != (prev_dc, prev_dr):
                turn_cost = TURN_COST
            deviation_cost = 0.0
            if next_t < len(preferred_keys) and preferred_keys[next_t] != cell_key(nxt):
                deviation_cost = ROUTE_DEVIATION_COST
            next_cost = cost + move_cost + turn_cost + deviation_cost + congestion_cost_at(nxt)
            next_key = (nxt["col"], nxt["row"], next_t, dc, dr, next_wait_streak)
            if best_cost.get(next_key, float("inf")) <= next_cost:
                continue
            best_cost[next_key] = next_cost
            parent[next_key] = key
            priority = next_cost + remaining
            heappush(frontier, (priority, next_cost, next_key))

    return [start]


def path_cost(path: list[dict], preferred_path: Optional[list[dict]] = None, cell_cost_fn=None) -> float:
    """What ``find_path`` charges for a path: moves, waits, turns, congestion and leaving the preferred route."""
    cost = 0.0
    heading = (0, 0)
    wait_streak = 0
    for t in range(1, len(path)):
        current, nxt = path[t - 1], path[t]
        step = (nxt["col"] - current["col"], nxt["row"] - current["row"])
        if step == (0, 0):
            wait_streak = min(MAX_WAIT_STREAK, wait_streak + 1)
            cost += WAIT_COST + WAIT_STREAK_PENALTY * (wait_streak - 1)
        else:
            wait_streak = 0
            cost += STRAIGHT_MOVE_COST
            if heading != (0, 0) and step != heading:
                cost += TURN_COST
        heading = step
        if preferred_path and t < len(preferred_path) and preferred_path[t] != nxt:
            cost += ROUTE_DEVIATION_COST
        if cell_cost_fn is not None:
            cost += DYNAMIC_CONGESTION_MULTIPLIER * float(cell_cost_fn(nxt, nxt, 0))
    return cost


def edge_crosses(a1: dict, a2: dict, b1: dict, b2: dict) -> bool:
    return a1 == b2 and a2 == b1


def _reserve_path(
    reservations: dict[tuple[int, int, int], int],
    edge_reservations: dict[tuple[int, int, int, int, int], int],
    robot_id: int,
    path: list[dict],
    choke_points: Optional[set[tuple[int, int]]] = None,
    buffered_cells: Optional[set[tuple[int, int]]] = None,
) -> None:
    for index, cell in enumerate(path):
        reservations[(cell["col"], cell["row"], index)] = robot_id
        if choke_points and (cell["col"], cell["row"]) in choke_points:
            for dt in (-1, 1):
                hold_t = index + dt
                if hold_t >= 0:
                    reservations[(cell["col"], cell["row"], hold_t)] = robot_id
        if buffered_cells and (cell["col"], cell["row"]) in buffered_cells:
            reservations[(cell["col"], cell["row"], index + 1)] = robot_id
        if index:
            previous = path[index - 1]
            edge_reservations[(previous["col"], previous["row"], cell["col"], cell["row"], index)] = robot_id

    # Hold the final cell for a few extra time steps to prevent others from
    # immediately occupying it before the arriving robot's next replan.
    # Hold the final cell well past path end so other robots don't crowd in while
    # this robot performs a pickup or deposit action (each takes up to 10 ticks).
    final = path[-1]
    for hold_time in range(len(path), len(path) + GOAL_HOLD_STEPS):
        reservations[(final["col"], final["row"], hold_time)] = robot_id


def prioritized_plan(
    active: list[dict],
    goals: dict[int, dict],
    navigability: list[list[bool]],
    fixed_paths: Optional[dict[int, list[dict]]] = None,
    preferred_paths: Optional[dict[int, list[dict]]] = None,
    one_way_aisles: Optional[list[dict]] = None,
    cell_cost_fn=None,
    choke_points: Optional[set[tuple[int, int]]] = None,
    buffered_cells: Optional[set[tuple[int, int]]] = None,
    max_horizon: int = 120,
) -> tuple[dict[int, list[dict]], int, int]:
    reservations: dict[tuple[int, int, int], int] = {}
    edge_reservations: dict[tuple[int, int, int, int, int], int] = {}
    planned: dict[int, list[dict]] = dict(fixed_paths or {})
    conflicts_resolved = 0
    total_nodes = sum(len(path) for path in planned.values())

    for robot_id, path in planned.items():
        _reserve_path(reservations, edge_reservations, robot_id, path, choke_points, buffered_cells)

    ordered = sorted(
        active,
        key=lambda robot: (
            robot.get("priorityRank", {"CROSS_DOCK": 0, "RETRIEVE": 1, "STORE": 2, "REPLENISH": 3, "PARK": 4}.get(robot.get("taskType", "PARK"), 5)),
            distance(robot["cell"], goals[robot["id"]]),
            robot["id"],
        ),
    )

    for robot in ordered:
        constraints: list[Constraint] = []
        for (col, row, t), reserved_robot in reservations.items():
            if reserved_robot != robot["id"]:
                constraints.append(Constraint(robot["id"], t, col=col, row=row))
        for (from_col, from_row, to_col, to_row, t), reserved_robot in edge_reservations.items():
            if reserved_robot != robot["id"]:
                # Block the REVERSED edge to prevent swap collisions.
                # If robot A moves X→Y at time t, robot B must not move Y→X at time t.
                # (Same-direction edge X→Y is already covered by vertex constraints.)
                constraints.append(
                    Constraint(
                        robot["id"],
                        t,
                        from_col=to_col,    # reversed: was to, now from
                        from_row=to_row,
                        to_col=from_col,    # reversed: was from, now to
                        to_row=from_row,
                        is_edge=True,
                    )
                )

        path = a_star(
            robot["cell"],
            goals[robot["id"]],
            navigability,
            constraints,
            robot["id"],
            max_horizon=max_horizon,
            preferred_path=(preferred_paths or {}).get(robot["id"]),
            one_way_aisles=one_way_aisles,
            cell_cost_fn=cell_cost_fn,
        )
        if len(path) == 1 and robot["cell"] != goals[robot["id"]]:
            conflicts_resolved += 1
        planned[robot["id"]] = path
        total_nodes += len(path)
        _reserve_path(reservations, edge_reservations, robot["id"], path, choke_points, buffered_cells)

    return planned, conflicts_resolved, total_nodes
