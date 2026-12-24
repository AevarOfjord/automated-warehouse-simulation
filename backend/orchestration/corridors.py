from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation
    from backend.simulation.records import RobotRecord

# Documented capacities. Narrow one-way transfer aisles are exclusive (N=1)
# per 3-cell rack-bay segment so the full 18-cell highway is not a single token.
# Right-wall / support corridors keep the existing hotspot admission model.
NARROW_ONE_WAY_CAPACITY = 1
ONE_WAY_SEGMENT_WIDTH = 3
CHARGE_COLUMN_APPROACH_LIMIT = 1
# How far ahead of a working robot an idle robot has to clear the way.
WANTED_PATH_CELLS = 6


def _cell_tuple(cell: dict) -> tuple[int, int]:
    return cell["col"], cell["row"]


def _map_ref(cell: dict) -> str:
    """Cell name as printed on the map axes: column letters, then the row counted from 1."""
    col = cell["col"] + 1
    letters = ""
    while col > 0:
        col, remainder = divmod(col - 1, 26)
        letters = chr(65 + remainder) + letters
    return f"{letters}{cell['row'] + 1}"


def _as_cell(col: int, row: int) -> dict[str, int]:
    return {"col": col, "row": row}


@dataclass
class Corridor:
    id: str
    label: str
    kind: str
    capacity: int
    cells: list[dict[str, int]]
    direction: str = ""
    lay_by_cells: list[dict[str, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cell_set: set[tuple[int, int]] = {_cell_tuple(cell) for cell in self.cells}
        self.lay_by_set: set[tuple[int, int]] = {_cell_tuple(cell) for cell in self.lay_by_cells}

    @property
    def exclusive(self) -> bool:
        return self.kind == "one_way" and self.capacity == NARROW_ONE_WAY_CAPACITY

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "kind": self.kind,
            "capacity": self.capacity,
            "direction": self.direction or None,
            "cells": [dict(cell) for cell in self.cells],
            "layByCells": [dict(cell) for cell in self.lay_by_cells],
        }


class CorridorReservationManager:
    """First-class corridor token manager. Does not replace the WCS."""

    service_id = "corridor_reservation_v1"

    def __init__(self) -> None:
        self.corridors: list[Corridor] = []
        self._by_cell: dict[tuple[int, int], Corridor] = {}
        self._exclusive_cells: set[tuple[int, int]] = set()
        self.charge_columns: frozenset[int] = frozenset()

    def rebuild(self, simulation: WarehouseSimulation) -> None:
        warehouse = simulation.warehouse
        navigability = simulation.navigability
        height = len(navigability)
        width = len(navigability[0]) if height else 0
        corridors: list[Corridor] = []
        self.charge_columns = frozenset(cell["col"] for cell in warehouse["chargingArea"]["serviceCells"])

        for aisle in warehouse.get("oneWayAisles", []):
            col = aisle["colStart"]
            while col <= aisle["colEnd"]:
                seg_end = min(col + ONE_WAY_SEGMENT_WIDTH - 1, aisle["colEnd"])
                cells = [_as_cell(c, aisle["row"]) for c in range(col, seg_end + 1)]
                corridors.append(
                    Corridor(
                        id=f"one-way-r{aisle['row']}-{aisle['direction']}-c{col}-{seg_end}",
                        label=f"one-way aisle {_map_ref(cells[0])} to {_map_ref(cells[-1])}, {aisle['direction']}bound",
                        kind="one_way",
                        capacity=NARROW_ONE_WAY_CAPACITY,
                        cells=cells,
                        direction=aisle["direction"],
                    )
                )
                col = seg_end + 1

        right_wall_cells: list[dict[str, int]] = []
        seen: set[tuple[int, int]] = set()
        for choke in warehouse.get("chokePoints", []):
            key = _cell_tuple(choke)
            col, row = key
            if col in {33, 34} and row <= 22 and key not in seen:
                seen.add(key)
                right_wall_cells.append(dict(choke))
        if right_wall_cells:
            corridors.append(
                Corridor(
                    id="outbound-right-wall",
                    label="the outbound wall corridor",
                    kind="hotspot",
                    capacity=8,
                    cells=right_wall_cells,
                )
            )

        support_cells: list[dict[str, int]] = []
        seen_support: set[tuple[int, int]] = set()
        for choke in warehouse.get("chokePoints", []):
            key = _cell_tuple(choke)
            col, row = key
            if row >= 23 and key not in seen_support:
                seen_support.add(key)
                support_cells.append(dict(choke))
        if support_cells:
            corridors.append(
                Corridor(
                    id="support-approach",
                    label="the charging approach",
                    kind="hotspot",
                    capacity=4,
                    cells=support_cells,
                )
            )

        exclusive_cells = {key for corridor in corridors if corridor.exclusive for key in corridor.cell_set}
        for corridor in corridors:
            lay_bys: dict[tuple[int, int], dict[str, int]] = {}
            for cell in corridor.cells:
                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    col = cell["col"] + dc
                    row = cell["row"] + dr
                    if not (0 <= col < width and 0 <= row < height):
                        continue
                    if not navigability[row][col]:
                        continue
                    key = (col, row)
                    if key in exclusive_cells or key in corridor.cell_set:
                        continue
                    lay_bys[key] = _as_cell(col, row)
            if corridor.kind == "one_way" and corridor.cells:
                row = corridor.cells[0]["row"]
                cols = [cell["col"] for cell in corridor.cells]
                for col in (min(cols) - 1, max(cols) + 1):
                    if 0 <= col < width and 0 <= row < height and navigability[row][col]:
                        key = (col, row)
                        if key not in exclusive_cells:
                            lay_bys[key] = _as_cell(col, row)
            corridor.lay_by_cells = [lay_bys[key] for key in sorted(lay_bys)]
            corridor.lay_by_set = set(lay_bys)

        self.corridors = corridors
        self._by_cell = {}
        self._exclusive_cells = exclusive_cells
        for corridor in corridors:
            for key in corridor.cell_set:
                existing = self._by_cell.get(key)
                if existing is None or corridor.exclusive:
                    self._by_cell[key] = corridor

    def corridor_at(self, cell: dict) -> Optional[Corridor]:
        return self._by_cell.get(_cell_tuple(cell))

    def exclusive_at(self, cell: dict) -> Optional[Corridor]:
        corridor = self.corridor_at(cell)
        if corridor is not None and corridor.exclusive:
            return corridor
        return None

    def exclusive_segments(self) -> tuple[frozenset[tuple[int, int]], ...]:
        """Cells of each aisle segment that holds one robot at a time."""
        return tuple(frozenset(corridor.cell_set) for corridor in self.corridors if corridor.exclusive)

    def is_live_lane(self, cell: dict) -> bool:
        key = _cell_tuple(cell)
        if key in self._exclusive_cells:
            return True
        corridor = self._by_cell.get(key)
        return corridor is not None and corridor.kind in {"one_way", "hotspot"}

    def _arcade(self, robot: RobotRecord) -> bool:
        return getattr(robot, "control_mode", "wcs") == "arcade"

    def occupants(self, simulation: WarehouseSimulation, corridor: Corridor) -> list[RobotRecord]:
        return [robot for robot in simulation.robots if _cell_tuple(robot.cell) in corridor.cell_set]

    def owner_id(self, simulation: WarehouseSimulation, corridor: Corridor) -> Optional[int]:
        occupants = self.occupants(simulation, corridor)
        if not occupants:
            claimants: list[RobotRecord] = []
            for robot in simulation.robots:
                if robot.state in {"OFFLINE", "MAINTENANCE"}:
                    continue
                path_cells = robot.path[:6] if robot.path else [robot.cell]
                if any(_cell_tuple(cell) in corridor.cell_set for cell in path_cells):
                    claimants.append(robot)
            occupants = claimants
        if not occupants:
            return None

        def rank(robot: RobotRecord) -> tuple:
            return (0 if self._arcade(robot) else 1, simulation._robot_motion_priority_key(robot))

        return min(occupants, key=rank).id

    def snapshot(self, simulation: WarehouseSimulation, *, include_geometry: bool = True) -> list[dict[str, Any]]:
        frames: list[dict[str, Any]] = []
        for corridor in self.corridors:
            occupants = self.occupants(simulation, corridor)
            owner = self.owner_id(simulation, corridor)
            occupant_ids = [robot.id for robot in occupants]
            waiters: list[int] = []
            for robot in simulation.robots:
                if robot.id in occupant_ids:
                    continue
                reason = robot.last_blockage_reason or ""
                if "corridor" in reason and corridor.id in reason:
                    waiters.append(robot.id)
            if include_geometry:
                payload = corridor.as_dict()
            else:
                payload = {
                    "id": corridor.id,
                    "label": corridor.label,
                    "kind": corridor.kind,
                    "capacity": corridor.capacity,
                    "direction": corridor.direction or None,
                }
            frames.append(
                {
                    **payload,
                    "ownerRobotId": owner,
                    "occupantRobotIds": occupant_ids,
                    "waiterRobotIds": waiters,
                }
            )
        return frames

    def _lay_by_path(self, simulation: WarehouseSimulation, robot: RobotRecord, corridor: Corridor) -> list[dict]:
        blocked = [
            dict(other.cell)
            for other in simulation.robots
            if other.id != robot.id and _cell_tuple(other.cell) in corridor.cell_set
        ]
        candidates = list(corridor.lay_by_cells)
        home = dict(robot.home_cell)
        if _cell_tuple(home) not in corridor.cell_set:
            candidates.append(home)
        best: Optional[list[dict]] = None
        best_rank: Optional[tuple] = None
        for refuge in candidates:
            if refuge == robot.cell or simulation._occupied_by_other(robot.id, refuge):
                continue
            path = simulation._route_avoiding_stationary_robots_and_cells(robot, refuge, blocked_cells=blocked)
            if len(path) <= 1 or path[-1] != refuge:
                path = simulation._route_avoiding_stationary_robots(robot, refuge)
            if len(path) <= 1 or path[-1] != refuge:
                continue
            spine_penalty = sum(1 for cell in path if _cell_tuple(cell) in corridor.cell_set)
            rank = (
                0 if _cell_tuple(refuge) in corridor.lay_by_set else 1,
                spine_penalty,
                len(path),
                refuge["row"],
                refuge["col"],
            )
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best = path
        return best if best is not None else [dict(robot.cell)]

    def assign_wait_path(self, simulation: WarehouseSimulation, robot: RobotRecord, corridor: Corridor) -> bool:
        if self._arcade(robot):
            return False
        path = self._lay_by_path(simulation, robot, corridor)
        if len(path) <= 1:
            robot.last_blockage_reason = f"waiting for corridor {corridor.id}"
            return False
        if robot.path != path:
            robot.path = path
            robot.planned_path = list(path)
            robot.move_timer = max(robot.move_timer, simulation._ticks_per_cell_for_robot(robot) - 1)
        robot.last_blockage_reason = f"waiting for corridor {corridor.id}"
        return True

    def enforce(self, simulation: WarehouseSimulation) -> None:
        for corridor in self.corridors:
            if not corridor.exclusive:
                continue
            occupants = [
                robot
                for robot in self.occupants(simulation, corridor)
                if robot.state not in {"OFFLINE", "MAINTENANCE"}
            ]
            if len(occupants) <= corridor.capacity:
                continue

            def rank(robot: RobotRecord) -> tuple:
                return (0 if self._arcade(robot) else 1, simulation._robot_motion_priority_key(robot))

            ordered = sorted(occupants, key=rank)
            for loser in ordered[corridor.capacity :]:
                if self._arcade(loser):
                    continue
                self.assign_wait_path(simulation, loser, corridor)
                simulation._request_replan()

    def gate_ready_moves(
        self,
        simulation: WarehouseSimulation,
        ready_moves: list[tuple[RobotRecord, dict]],
        blocked: set[int],
        yield_paths: dict[int, list[dict]],
        yield_reasons: dict[int, str],
        wait_edges: dict[int, int],
    ) -> None:
        entering: dict[str, list[tuple[RobotRecord, dict]]] = {}
        for robot, next_cell in ready_moves:
            if robot.id in blocked:
                continue
            corridor = self.exclusive_at(next_cell)
            if corridor is None:
                continue
            current = self.exclusive_at(robot.cell)
            if current is not None and current.id == corridor.id:
                continue
            entering.setdefault(corridor.id, []).append((robot, next_cell))

        next_cells = {robot.id: next_cell for robot, next_cell in ready_moves}
        corridors_by_id = {corridor.id: corridor for corridor in self.corridors}
        for corridor_id, contenders in entering.items():
            corridor = corridors_by_id[corridor_id]
            occupants = self.occupants(simulation, corridor)
            occupant_ids = {robot.id for robot in occupants}
            free_slots = max(0, corridor.capacity - len(occupant_ids))
            owner = self.owner_id(simulation, corridor)

            def rank(pair: tuple[RobotRecord, dict]) -> tuple:
                robot = pair[0]
                return (0 if self._arcade(robot) else 1, simulation._robot_motion_priority_key(robot))

            winners = 0
            for robot, next_cell in sorted(contenders, key=rank):
                if self._arcade(robot) or robot.id in occupant_ids:
                    continue
                if winners < free_slots:
                    winners += 1
                    continue
                if winners == 0 and self._can_trade_segments(robot, next_cell, occupants, next_cells):
                    winners += 1
                    continue
                blocked.add(robot.id)
                if owner is not None and owner != robot.id:
                    wait_edges[robot.id] = owner
                if self.assign_wait_path(simulation, robot, corridor):
                    yield_paths[robot.id] = list(robot.path)
                yield_reasons[robot.id] = f"waiting for corridor {corridor.id}"

    def _can_trade_segments(
        self,
        robot: RobotRecord,
        next_cell: dict,
        occupants: list[RobotRecord],
        next_cells: dict[int, dict],
    ) -> bool:
        """True when the only occupant is entering this robot's segment on the same tick.

        Each holds the token the other needs, so neither could ever move first. Both segments
        still hold one robot afterwards. A head-on swap of the same two cells is not a trade.
        """
        held = self.exclusive_at(robot.cell)
        if held is None or len(occupants) != 1:
            return False
        other = occupants[0]
        other_next = next_cells.get(other.id)
        if other_next is None or self._arcade(other) or self.exclusive_at(other_next) is not held:
            return False
        return next_cell != other.cell and other_next != robot.cell

    def _cells_wanted_by_working_robots(self, simulation: WarehouseSimulation) -> set[tuple[int, int]]:
        """Goals of working robots and the next few cells they will drive through."""
        wanted: set[tuple[int, int]] = set()
        for robot in simulation.robots:
            if robot.state not in {"TO_PICKUP", "TO_DROPOFF", "TO_CHARGE"}:
                continue
            wanted.update(_cell_tuple(cell) for cell in robot.path[1 : WANTED_PATH_CELLS + 1])
            goal = simulation._goal_for_robot(robot)
            if goal is not None:
                wanted.add(_cell_tuple(goal))
        return wanted

    def evacuate_idle(self, simulation: WarehouseSimulation) -> None:
        if not simulation._has_pending_robot_work():
            return
        idle_robots = [
            robot
            for robot in simulation.robots
            if (
                not robot.task_id
                and robot.state == "IDLE"
                and robot.health_status == "ok"
                and not simulation._robot_needs_charge(robot)
                and not self._arcade(robot)
            )
        ]
        choke_points = simulation._choke_point_set
        wanted_cells = self._cells_wanted_by_working_robots(simulation)
        for robot in sorted(idle_robots, key=lambda entry: entry.id):
            key = _cell_tuple(robot.cell)
            corridor = self.exclusive_at(robot.cell)
            on_live_lane = corridor is not None or key in choke_points
            in_the_way = key in wanted_cells
            if len(robot.path) > 1 or not (on_live_lane or in_the_way):
                continue
            next_path: list[dict] = [dict(robot.cell)]
            if in_the_way and not on_live_lane:
                next_path = simulation._best_hotspot_refuge_path(
                    robot,
                    max_distance=5,
                    blocked_cells=[_as_cell(*cell) for cell in wanted_cells],
                )
            if corridor is not None:
                next_path = self._lay_by_path(simulation, robot, corridor)
            if len(next_path) <= 1:
                next_path = simulation._preferred_idle_hotspot_clear_path(robot)
            if len(next_path) <= 1:
                next_path = simulation._best_idle_hotspot_refuge_path(robot)
            if len(next_path) <= 1:
                continue
            if robot.path != next_path:
                robot.path = next_path
                robot.planned_path = list(next_path)
                robot.move_timer = max(robot.move_timer, simulation._ticks_per_cell_for_robot(robot) - 1)
                simulation._request_replan()

    def charge_approach_admitted(
        self,
        simulation: WarehouseSimulation,
        robot: RobotRecord,
        target: Optional[dict],
    ) -> bool:
        if target is None or robot.cell == target:
            return True
        col = target["col"]
        if col not in self.charge_columns:
            return True
        approaching = []
        for other in simulation.robots:
            if other.id == robot.id or self._arcade(other):
                continue
            assigned = other.charging_assignment or other.charging_queue_assignment
            if other.state != "TO_CHARGE" or assigned is None:
                continue
            if assigned["col"] != col or other.cell == assigned:
                continue
            approaching.append(other)
        if len(approaching) < CHARGE_COLUMN_APPROACH_LIMIT:
            return True
        winner = min([*approaching, robot], key=lambda entry: (entry.battery_level, entry.id))
        return winner.id == robot.id

    def charge_hold_cell(self, simulation: WarehouseSimulation, robot: RobotRecord, target: dict) -> Optional[dict]:
        col = target["col"]
        candidates = [
            _as_cell(col - 1, 22),
            _as_cell(col + 1, 22),
            _as_cell(col, 22),
            _as_cell(11, 22),
            _as_cell(14, 22),
            _as_cell(17, 22),
        ]
        height = len(simulation.navigability)
        width = len(simulation.navigability[0]) if height else 0
        for cell in candidates:
            if not (0 <= cell["col"] < width and 0 <= cell["row"] < height):
                continue
            if not simulation.navigability[cell["row"]][cell["col"]]:
                continue
            if self.exclusive_at(cell) is not None:
                continue
            if simulation._occupied_by_other(robot.id, cell):
                continue
            return cell
        return None
