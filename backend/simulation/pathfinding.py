from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from typing import Optional

WAIT_COST = 0.82
WAIT_STREAK_PENALTY = 0.32
STRAIGHT_MOVE_COST = 1.0
TURN_COST = 0.12
ROUTE_DEVIATION_COST = 0.16
MAX_WAIT_STREAK = 3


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


def _violates_constraint(robot_id: int, current: dict, nxt: dict, t: int, constraints: list[Constraint]) -> bool:
    for constraint in constraints:
        if constraint.robot_id != robot_id or constraint.t != t:
            continue
        if constraint.is_edge:
            if (
                constraint.from_col == current["col"]
                and constraint.from_row == current["row"]
                and constraint.to_col == nxt["col"]
                and constraint.to_row == nxt["row"]
            ):
                return True
        elif constraint.col == nxt["col"] and constraint.row == nxt["row"]:
            return True
    return False


def a_star(
    start: dict,
    goal: dict,
    navigability: list[list[bool]],
    constraints: Optional[list[Constraint]] = None,
    robot_id: int = -1,
    max_horizon: int = 120,
    preferred_path: Optional[list[dict]] = None,
) -> list[dict]:
    """A* with parent-pointer path reconstruction.

    Avoids copying the growing path list at every heap push (was O(n²) memory).
    Each node stores only its parent key; path is reconstructed once on goal reach.
    """
    constraints = constraints or []
    preferred_keys = [cell_key(cell) for cell in preferred_path] if preferred_path else []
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

        for nxt in neighbors(current, navigability):
            next_t = time_step + 1
            if _violates_constraint(robot_id, current, nxt, next_t, constraints):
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
            next_cost = cost + move_cost + turn_cost + deviation_cost
            next_key = (nxt["col"], nxt["row"], next_t, dc, dr, next_wait_streak)
            if best_cost.get(next_key, float("inf")) <= next_cost:
                continue
            best_cost[next_key] = next_cost
            parent[next_key] = key
            priority = next_cost + distance(nxt, goal)
            heappush(frontier, (priority, next_cost, next_key))

    return [start]


def edge_crosses(a1: dict, a2: dict, b1: dict, b2: dict) -> bool:
    return a1 == b2 and a2 == b1


def _reserve_path(
    reservations: dict[tuple[int, int, int], int],
    edge_reservations: dict[tuple[int, int, int, int, int], int],
    robot_id: int,
    path: list[dict],
) -> None:
    for index, cell in enumerate(path):
        reservations[(cell["col"], cell["row"], index)] = robot_id
        if index:
            previous = path[index - 1]
            edge_reservations[(previous["col"], previous["row"], cell["col"], cell["row"], index)] = robot_id

    # Hold the final cell for a few extra time steps to prevent others from
    # immediately occupying it before the arriving robot's next replan.
    # Hold the final cell well past path end so other robots don't crowd in while
    # this robot performs a pickup or deposit action (each takes up to 10 ticks).
    final = path[-1]
    for hold_time in range(len(path), len(path) + 22):
        reservations[(final["col"], final["row"], hold_time)] = robot_id


def prioritized_plan(
    active: list[dict],
    goals: dict[int, dict],
    navigability: list[list[bool]],
    fixed_paths: Optional[dict[int, list[dict]]] = None,
    preferred_paths: Optional[dict[int, list[dict]]] = None,
) -> tuple[dict[int, list[dict]], int, int]:
    reservations: dict[tuple[int, int, int], int] = {}
    edge_reservations: dict[tuple[int, int, int, int, int], int] = {}
    planned: dict[int, list[dict]] = dict(fixed_paths or {})
    conflicts_resolved = 0
    total_nodes = sum(len(path) for path in planned.values())

    for robot_id, path in planned.items():
        _reserve_path(reservations, edge_reservations, robot_id, path)

    ordered = sorted(
        active,
        key=lambda robot: (
            {"CROSS_DOCK": 0, "RETRIEVE": 1, "STORE": 2, "REPLENISH": 3, "PARK": 4}.get(robot.get("taskType", "PARK"), 5),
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
            preferred_path=(preferred_paths or {}).get(robot["id"]),
        )
        if len(path) == 1 and robot["cell"] != goals[robot["id"]]:
            conflicts_resolved += 1
        planned[robot["id"]] = path
        total_nodes += len(path)
        _reserve_path(reservations, edge_reservations, robot["id"], path)

    return planned, conflicts_resolved, total_nodes
