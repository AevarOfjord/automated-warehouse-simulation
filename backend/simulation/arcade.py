from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.simulation.pathfinding import _transition_allowed

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation
    from backend.simulation.records import RobotRecord

DIRECTION_DELTA = {
    "n": (0, -1),
    "north": (0, -1),
    "w": (0, -1),  # WASD: W = north
    "up": (0, -1),
    "s": (0, 1),
    "south": (0, 1),
    "down": (0, 1),
    "a": (-1, 0),
    "west": (-1, 0),
    "left": (-1, 0),
    "d": (1, 0),
    "east": (1, 0),
    "right": (1, 0),
}


class ArcadeError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class ArcadeController:
    """Operator take-over. FastAPI remains the motion authority."""

    def held_ids(self, simulation: WarehouseSimulation) -> set[int]:
        return {robot.id for robot in simulation.robots if getattr(robot, "control_mode", "wcs") == "arcade"}

    def is_held(self, robot: RobotRecord) -> bool:
        return getattr(robot, "control_mode", "wcs") == "arcade"

    def _robot(self, simulation: WarehouseSimulation, robot_id: int) -> RobotRecord:
        if robot_id < 0 or robot_id >= len(simulation.robots):
            raise ArcadeError(404, f"robot {robot_id} not found")
        return simulation.robots[robot_id]

    def take(self, simulation: WarehouseSimulation, robot_id: int) -> RobotRecord:
        robot = self._robot(simulation, robot_id)
        for other in simulation.robots:
            if other.id != robot.id and self.is_held(other):
                self.release(simulation, other.id)
        robot.control_mode = "arcade"
        robot.arcade_command = None
        robot.path = [dict(robot.cell)]
        robot.planned_path = [dict(robot.cell)]
        robot.move_timer = 0
        simulation._request_replan(urgent=True)
        simulation._push_event("info", "arcade", f"Operator took R{robot.id}")
        return robot

    def release(self, simulation: WarehouseSimulation, robot_id: int) -> RobotRecord:
        robot = self._robot(simulation, robot_id)
        robot.control_mode = "wcs"
        robot.arcade_command = None
        if robot.state not in {"OFFLINE", "MAINTENANCE", "CHARGING", "PICKING", "DROPPING"}:
            if robot.task_id:
                robot.state = "TO_DROPOFF" if robot.carrying_package_id else "TO_PICKUP"
            elif robot.state not in {"TO_CHARGE"}:
                robot.state = "IDLE"
        robot.path = [dict(robot.cell)]
        robot.planned_path = [dict(robot.cell)]
        robot.move_timer = 0
        simulation._request_replan(urgent=True)
        simulation._push_event("info", "arcade", f"Operator released R{robot.id} to WCS")
        return robot

    def _resolve_target(
        self,
        simulation: WarehouseSimulation,
        robot: RobotRecord,
        *,
        direction: Optional[str],
        cell: Optional[dict],
    ) -> dict:
        if cell is not None:
            target = {"col": int(cell["col"]), "row": int(cell["row"])}
        elif direction:
            key = direction.strip().lower()
            if key not in DIRECTION_DELTA:
                raise ArcadeError(400, f"unknown direction {direction!r}")
            dc, dr = DIRECTION_DELTA[key]
            target = {"col": robot.cell["col"] + dc, "row": robot.cell["row"] + dr}
        else:
            raise ArcadeError(400, "command requires direction or adjacent cell")
        return target

    def command(
        self,
        simulation: WarehouseSimulation,
        robot_id: int,
        *,
        direction: Optional[str] = None,
        cell: Optional[dict] = None,
    ) -> dict[str, Any]:
        robot = self._robot(simulation, robot_id)
        if not self.is_held(robot):
            raise ArcadeError(409, f"robot {robot_id} is not under arcade control")
        if robot.state in {"OFFLINE", "MAINTENANCE"}:
            raise ArcadeError(409, f"robot {robot_id} is {robot.state}")

        target = self._resolve_target(simulation, robot, direction=direction, cell=cell)
        if target == robot.cell:
            return {"accepted": True, "cell": dict(robot.cell), "reason": "already_there"}

        manhattan = abs(target["col"] - robot.cell["col"]) + abs(target["row"] - robot.cell["row"])
        if manhattan != 1:
            raise ArcadeError(400, "arcade command must target an adjacent cell")

        height = len(simulation.navigability)
        width = len(simulation.navigability[0]) if height else 0
        if not (0 <= target["col"] < width and 0 <= target["row"] < height):
            raise ArcadeError(400, "target cell is out of bounds")
        if not simulation.navigability[target["row"]][target["col"]]:
            raise ArcadeError(400, "cannot ghost through racks or blocked cells")
        if not _transition_allowed(robot.cell, target, simulation._one_way_aisles_cache):
            raise ArcadeError(400, "one-way aisle still enforced")
        if simulation._occupied_by_other(robot.id, target):
            raise ArcadeError(409, "target cell is occupied")

        robot.arcade_command = dict(target)
        robot.path = [dict(robot.cell), dict(target)]
        robot.planned_path = list(robot.path)
        robot.move_timer = 0
        simulation._request_replan(urgent=True)
        return {"accepted": True, "cell": dict(target), "reason": "queued"}
