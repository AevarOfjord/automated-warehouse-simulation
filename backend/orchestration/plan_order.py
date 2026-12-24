"""Carry out a joint plan in the order it was planned.

The joint planner counts in steps, but real steps differ: a loaded, turning or degraded robot needs
more ticks per cell. Robots therefore soon run ahead of or behind the plan. What has to stay true is
the order in which they use each cell and each one-robot aisle segment. If the plan says robot 3
crosses first, robot 5 waits for it even when robot 5 gets there early. Keeping that order means a
collision-free plan stays free of deadlocks however late anyone is. It also makes the waits written
into the plan unnecessary: a robot may skip them once everyone due before it has passed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable, Optional

if TYPE_CHECKING:
    from backend.simulation.records import RobotRecord


def _key(cell: dict) -> tuple[int, int]:
    return cell["col"], cell["row"]


class PlannedOrder:
    def __init__(self) -> None:
        self._paths: dict[int, list[dict]] = {}
        self._segment_of: dict[tuple[int, int], frozenset[tuple[int, int]]] = {}
        self._window = 0

    def clear(self) -> None:
        self._paths = {}

    def follow(
        self,
        paths: dict[int, list[dict]],
        segments: Iterable[frozenset[tuple[int, int]]],
        window: int,
    ) -> None:
        """Start following a plan whose first ``window`` steps are free of collisions."""
        self._paths = {robot_id: list(path) for robot_id, path in paths.items()}
        self._segment_of = {cell: segment for segment in segments for cell in segment}
        self._window = window

    def _step(self, robot: RobotRecord) -> Optional[int]:
        """The plan step a robot has reached, or None if it no longer drives its planned path."""
        plan = self._paths.get(robot.id)
        if plan is None or not robot.path:
            return None
        step = len(plan) - len(robot.path)
        return step if step >= 0 and plan[step:] == robot.path else None

    def followers(self, robots: Iterable[RobotRecord]) -> dict[int, int]:
        """Robots still on their planned path, with the plan step each has reached."""
        if not self._paths:
            return {}
        steps = {robot.id: self._step(robot) for robot in robots}
        return {robot_id: step for robot_id, step in steps.items() if step is not None and step < self._window}

    def _due_before(
        self, robot: RobotRecord, index: int, others: list[RobotRecord], steps: dict[int, int]
    ) -> list[tuple[RobotRecord, str]]:
        """Robots planned to use ``robot.path[index]`` earlier that have not left it yet.

        Each comes with how it is doing: "coming" if it still needs the cell or segment, "leaving_cell"
        or "leaving_segment" if its very next move takes it out for good.
        """
        target = _key(robot.path[index])
        segment = self._segment_of.get(target)
        if segment is None or _key(robot.cell) in segment:
            needed, leaving = {target}, "leaving_cell"
        else:
            needed, leaving = segment, "leaving_segment"
        due_step = steps[robot.id] + index
        found = []
        for other in others:
            if other.id == robot.id or other.id not in steps:
                continue
            if len(other.path) == 1 and other.state not in {"PICKING", "DROPPING"}:
                continue  # It is not about to leave, so this is a real blockage and needs a new plan.
            visits = [
                offset
                for offset in range(min(len(other.path), due_step - steps[other.id]))
                if _key(other.path[offset]) in needed
            ]
            if visits:
                found.append((other, leaving if visits == [0] and len(other.path) > 1 else "coming"))
        return found

    def skip_waits(self, robots: list[RobotRecord]) -> None:
        """Drop the waits a robot has next if nobody due before it still needs the cell after them."""
        steps = self.followers(robots)
        for robot in robots:
            if robot.id not in steps or len(robot.path) < 2 or robot.path[1] != robot.cell:
                continue
            index = next((i for i, cell in enumerate(robot.path) if cell != robot.cell), None)
            if index is None or steps[robot.id] + index > self._window:
                continue
            if self._due_before(robot, index, robots, steps):
                continue
            robot.path = [robot.path[0], *robot.path[index:]]
            robot.planned_path = list(robot.path)

    def held_back(self, ready: list[RobotRecord], robots: list[RobotRecord]) -> dict[int, int]:
        """Ready robots that have to let someone else go first, with the robot each waits for."""
        steps = self.followers(robots)
        ready_ids = {robot.id for robot in ready}
        held: dict[int, int] = {}
        behind: dict[int, int] = {}
        trading: dict[int, int] = {}
        for robot in ready:
            if robot.id not in steps or robot.path[1] == robot.cell:
                continue
            for other, doing in self._due_before(robot, 1, robots, steps):
                if other.id not in ready_ids or doing == "coming":
                    held[robot.id] = other.id
                elif doing == "leaving_segment":
                    trading[robot.id] = other.id
                else:
                    behind[robot.id] = other.id
        # Two robots due to enter each other's segment go at the same moment: neither can be first.
        # Any other robot enters once the segment is empty.
        for robot_id, other_id in trading.items():
            if trading.get(other_id) != robot_id or other_id in held:
                held.setdefault(robot_id, other_id)
        # Robots move up together, so a robot behind a held one is held as well.
        changed = True
        while changed:
            changed = False
            for robot_id, ahead_id in {**trading, **behind}.items():
                if robot_id not in held and ahead_id in held:
                    held[robot_id] = ahead_id
                    changed = True
        return held
