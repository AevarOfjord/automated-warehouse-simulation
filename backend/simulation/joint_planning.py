"""Conflict-based search (CBS): plan the moving robots together instead of one after another.

Every robot starts on the route it would take alone. Where two routes collide, the search tries
both answers, "the first robot keeps out" and "the second robot keeps out", and replans only that
robot. It always continues from the most promising set of routes so far, counting route cost plus a
charge per remaining collision. The robot that gives way is therefore the one that loses little,
not the one that happens to be planned last. Without the charge the routes would be the cheapest
possible, but the search would give up far more often.

The search is windowed: only collisions in the first ``window`` steps are resolved, because routes
are replanned long before later ones could happen. It stops after ``max_expansions`` choices. That
is a count and not a clock, so a seeded run gives the same result on any machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import combinations, count
from typing import Iterable, Optional

from .pathfinding import GOAL_HOLD_STEPS, GoalMap, cell_key, find_path, goal_map, path_cost

CONFLICT_WINDOW = 24
MAX_EXPANSIONS = 64
# The Python search is about ten times slower than the C++ one, so it gives up sooner.
PYTHON_MAX_EXPANSIONS = 24
COLLISION_COST = 2.0


@dataclass(frozen=True)
class Avoid:
    """Cells (col, row, step) and moves (from col, from row, to col, to row, step) one robot may not use."""

    robot_id: int
    cells: frozenset[tuple] = frozenset()
    moves: frozenset[tuple] = frozenset()


# The step two robots collide, and what the first and the second could avoid to undo it.
_Conflict = tuple[int, Avoid, Avoid]


@dataclass(frozen=True)
class JointPlan:
    paths: dict[int, list[dict]]
    conflicts_resolved: int
    expansions: int
    solved: bool


@dataclass(frozen=True)
class _Node:
    paths: dict[int, list[dict]]
    costs: dict[int, float]
    avoid: dict[int, tuple[Avoid, ...]]
    conflicts: dict[tuple[int, int], _Conflict]
    depth: int

    @property
    def score(self) -> float:
        return sum(self.costs.values()) + COLLISION_COST * len(self.conflicts)


def _keep_out(robot_id: int, cell: tuple[int, int], first: int, last: int) -> Avoid:
    return Avoid(robot_id, cells=frozenset((*cell, t) for t in range(first, last + 1)))


def _cell_at(path: list[dict], t: int) -> Optional[tuple[int, int]]:
    """Where a robot is at step ``t``. It holds its last cell for a while, then no longer counts."""
    if t < len(path):
        return cell_key(path[t])
    return cell_key(path[-1]) if t < len(path) + GOAL_HOLD_STEPS else None


def _stay_in(path: list[dict], segment: frozenset[tuple[int, int]], t: int) -> tuple[int, int]:
    """First and last step of the visit to ``segment`` that includes step ``t``."""
    first = last = t
    while first > 0 and _cell_at(path, first - 1) in segment:
        first -= 1
    while _cell_at(path, last + 1) in segment:
        last += 1
    return first, last


def _keep_out_of_segment(robot_id: int, segment: frozenset[tuple[int, int]], first: int, last: int) -> Avoid:
    return Avoid(robot_id, cells=frozenset((*cell, t) for cell in segment for t in range(first, last + 1)))


def find_conflict(
    first_id: int,
    first: list[dict],
    second_id: int,
    second: list[dict],
    padded_cells: set[tuple[int, int]],
    segment_of: dict[tuple[int, int], frozenset[tuple[int, int]]],
    window: int,
) -> Optional[_Conflict]:
    """The earliest collision between two routes: its step, and what each robot could avoid to undo it.

    Padded cells (choke points and dock buffers) also need one free step between two robots, and an
    exclusive aisle segment holds one robot at a time.
    """
    a_before, b_before = _cell_at(first, 0), _cell_at(second, 0)
    a_end, b_end = len(first) - 1, len(second) - 1
    # Two robots that already share a segment cannot undo that; one of them has to drive out first.
    shared_segment = segment_of.get(a_before) if segment_of.get(a_before) is segment_of.get(b_before) else None
    for t in range(1, window + 1):
        a, b = _cell_at(first, t), _cell_at(second, t)
        if a is None or b is None:
            return None
        if a == b:
            # A robot that has arrived stays there, so the other has to keep out for the whole stay.
            # Forbidding one step at a time would only postpone the same collision.
            a_until = b_end + GOAL_HOLD_STEPS if t >= b_end else t
            b_until = a_end + GOAL_HOLD_STEPS if t >= a_end else t
            return (
                t,
                _keep_out(first_id, a, min(t, a_end), a_until),
                _keep_out(second_id, b, min(t, b_end), b_until),
            )
        if a == b_before and b == a_before:
            return (
                t,
                Avoid(first_id, moves=frozenset({(*a_before, *a, t)})),
                Avoid(second_id, moves=frozenset({(*b_before, *b, t)})),
            )
        segment = segment_of.get(a)
        if segment is None or segment is not segment_of.get(b):
            shared_segment = None
        elif segment is not shared_segment:
            return (
                t,
                _keep_out_of_segment(first_id, segment, *_stay_in(second, segment, t)),
                _keep_out_of_segment(second_id, segment, *_stay_in(first, segment, t)),
            )
        for shared, was_there in ((a, b_before), (b, a_before)):
            if shared == was_there and shared in padded_cells:
                return t, _keep_out(first_id, shared, t - 1, t), _keep_out(second_id, shared, t - 1, t)
        a_before, b_before = a, b
    return None


def conflict_based_plan(
    active: list[dict],
    goals: dict[int, dict],
    navigability: list[list[bool]],
    fixed_paths: Optional[dict[int, list[dict]]] = None,
    preferred_paths: Optional[dict[int, list[dict]]] = None,
    adjustable: Iterable[dict] = (),
    one_way_aisles: Optional[list[dict]] = None,
    cell_cost_fn=None,
    choke_points: Optional[set[tuple[int, int]]] = None,
    buffered_cells: Optional[set[tuple[int, int]]] = None,
    exclusive_segments: Iterable[frozenset[tuple[int, int]]] = (),
    max_horizon: int = 120,
    window: int = CONFLICT_WINDOW,
    max_expansions: int = MAX_EXPANSIONS,
) -> JointPlan:
    """Plan ``active`` robots, and re-time or re-route ``adjustable`` ones where that is cheaper.

    ``adjustable`` robots already follow the route in ``fixed_paths`` and keep it unless it collides.
    Every other fixed path belongs to a robot that cannot be moved. ``solved`` is False when the
    expansion limit was reached or no collision-free set of routes exists.
    """
    fixed_paths = fixed_paths or {}
    preferred_paths = {**(preferred_paths or {})}
    padded = set(choke_points or ()) | set(buffered_cells or ())
    segment_of = {cell: segment for segment in exclusive_segments for cell in segment}
    robots = {robot["id"]: robot for robot in [*adjustable, *active]}
    for robot in adjustable:
        preferred_paths[robot["id"]] = fixed_paths[robot["id"]]

    held_cells: set[tuple] = set()
    held_moves: set[tuple] = set()
    for robot_id, path in fixed_paths.items():
        if robot_id in robots:
            continue
        for t in range(len(path) + GOAL_HOLD_STEPS):
            cell = _cell_at(path, t)
            held_cells.update((*blocked, t) for blocked in segment_of.get(cell, (cell,)))
            if 0 < t < len(path):
                held_moves.add((*cell, *cell_key(path[t - 1]), t))

    goal_maps: dict[int, GoalMap] = {}

    def route(robot_id: int, avoid: tuple[Avoid, ...]) -> Optional[list[dict]]:
        start = robots[robot_id]["cell"]
        if any((*cell_key(start), 0) in entry.cells for entry in avoid):
            return None
        if robot_id not in goal_maps:
            goal_maps[robot_id] = goal_map(goals[robot_id], navigability, one_way_aisles, cell_cost_fn)
        path = find_path(
            start,
            goals[robot_id],
            navigability,
            held_cells.union(*(entry.cells for entry in avoid)),
            held_moves.union(*(entry.moves for entry in avoid)),
            max_horizon=max_horizon,
            preferred_path=preferred_paths.get(robot_id),
            one_way_aisles=one_way_aisles,
            cell_cost_fn=cell_cost_fn,
            known_distances=goal_maps[robot_id],
        )
        return path if path[-1] == goals[robot_id] else None

    def cost_of(robot_id: int, path: list[dict]) -> float:
        return path_cost(path, preferred_paths.get(robot_id), cell_cost_fn)

    def conflicts_in(
        paths: dict[int, list[dict]], known: dict[tuple[int, int], _Conflict], changed: Iterable[int]
    ) -> dict[tuple[int, int], _Conflict]:
        """Collisions between all pairs of routes, looking again only at pairs with a changed route."""
        changed = set(changed)
        found = {pair: conflict for pair, conflict in known.items() if changed.isdisjoint(pair)}
        for pair in combinations(sorted(paths), 2):
            if changed.isdisjoint(pair):
                continue
            conflict = find_conflict(pair[0], paths[pair[0]], pair[1], paths[pair[1]], padded, segment_of, window)
            if conflict is not None:
                found[pair] = conflict
        return found

    def hits_immovable(path: list[dict]) -> bool:
        return any(
            (*cell_key(path[t]), t) in held_cells
            or (*cell_key(path[t - 1]), *cell_key(path[t]), t) in held_moves
            for t in range(1, min(len(path), window + 1))
        )

    unmoved = {robot_id: path for robot_id, path in fixed_paths.items() if robot_id not in robots}
    paths: dict[int, list[dict]] = {}
    for robot in adjustable:
        path = fixed_paths[robot["id"]]
        paths[robot["id"]] = (route(robot["id"], ()) or path) if hits_immovable(path) else path
    for robot in active:
        paths[robot["id"]] = route(robot["id"], ()) or [dict(robot["cell"])]

    root = _Node(
        paths=paths,
        costs={robot_id: cost_of(robot_id, path) for robot_id, path in paths.items()},
        avoid={},
        conflicts=conflicts_in(paths, {}, paths),
        depth=0,
    )
    order = count()
    frontier = [(root.score, len(root.conflicts), next(order), root)]
    best = root
    expansions = 0
    while frontier:
        _, collisions, _, node = heappop(frontier)
        if not collisions:
            return JointPlan({**unmoved, **node.paths}, node.depth, expansions, True)
        if collisions < len(best.conflicts):
            best = node
        if expansions >= max_expansions:
            break
        expansions += 1
        _, earliest = min(node.conflicts.items(), key=lambda entry: (entry[1][0], entry[0]))
        for avoid in earliest[1:]:
            robot_id = avoid.robot_id
            avoids = (*node.avoid.get(robot_id, ()), avoid)
            path = route(robot_id, avoids)
            if path is None:
                continue
            child_paths = {**node.paths, robot_id: path}
            child = _Node(
                paths=child_paths,
                costs={**node.costs, robot_id: cost_of(robot_id, path)},
                avoid={**node.avoid, robot_id: avoids},
                conflicts=conflicts_in(child_paths, node.conflicts, [robot_id]),
                depth=node.depth + 1,
            )
            heappush(frontier, (child.score, len(child.conflicts), next(order), child))

    return JointPlan({**unmoved, **best.paths}, best.depth, expansions, False)
