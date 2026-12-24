"""Typed robot-to-robot influence records for the dashboard snapshot.

Kept off GET /frame so the live poll stays lean. Derived from current WCS
state (corridor tokens, blockage, SLA, charge stagger, dispatch log).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.orchestration.corridors import CHARGE_COLUMN_APPROACH_LIMIT

if TYPE_CHECKING:
    from backend.simulation.engine import WarehouseSimulation
    from backend.simulation.records import RobotRecord

INFLUENCE_CAP = 40
INFLUENCE_KINDS = (
    "blocked_by",
    "yields_to",
    "follows",
    "holds_corridor",
    "assigned_because",
    "charging_ahead",
    "sla",
)

_KIND_RANK = {
    "holds_corridor": 0,
    "yields_to": 1,
    "blocked_by": 2,
    "charging_ahead": 3,
    "sla": 4,
    "assigned_because": 5,
    "follows": 6,
}


def _cell_key(cell: Optional[dict]) -> Optional[tuple[int, int]]:
    if not cell:
        return None
    return cell["col"], cell["row"]


def _record(
    *,
    robot_id: int,
    kind: str,
    summary: str,
    other_robot_id: Optional[int] = None,
    corridor_id: Optional[str] = None,
    factors: Optional[list[str]] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "robotId": robot_id,
        "kind": kind,
        "summary": summary,
        "factors": [item for item in (factors or []) if item],
    }
    if other_robot_id is not None:
        payload["otherRobotId"] = other_robot_id
    if corridor_id:
        payload["corridorId"] = corridor_id
    return payload


def _dedupe_key(entry: dict[str, Any]) -> tuple:
    return (
        entry["robotId"],
        entry["kind"],
        entry.get("otherRobotId"),
        entry.get("corridorId"),
    )


def _corridor_influences(sim: "WarehouseSimulation") -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    manager = sim._corridor_manager()
    frames = manager.snapshot(sim, include_geometry=False)
    for frame in frames:
        owner_id = frame.get("ownerRobotId")
        corridor_id = frame["id"]
        occupants = list(frame.get("occupantRobotIds") or [])
        waiters = list(frame.get("waiterRobotIds") or [])
        exclusive = frame.get("kind") == "one_way" and frame.get("capacity") == 1
        if owner_id is not None and exclusive:
            records.append(
                _record(
                    robot_id=owner_id,
                    kind="holds_corridor",
                    corridor_id=corridor_id,
                    summary=f"R{owner_id} holds {frame.get('label') or corridor_id}",
                    factors=["corridor_token", f"capacity={frame.get('capacity', 1)}"],
                )
            )
            losers = {robot_id for robot_id in [*waiters, *occupants] if robot_id != owner_id}
            for loser_id in sorted(losers):
                records.append(
                    _record(
                        robot_id=loser_id,
                        kind="yields_to",
                        other_robot_id=owner_id,
                        corridor_id=corridor_id,
                        summary=f"R{loser_id} waits for R{owner_id} to leave {frame.get('label') or corridor_id}",
                        factors=["corridor_wait", "exclusive_token"],
                    )
                )
            for robot in sim.robots:
                if robot.id == owner_id or robot.id in losers:
                    continue
                upcoming = robot.path[:6] if robot.path else []
                if any(
                    (hit := manager.corridor_at(cell)) is not None and hit.id == corridor_id
                    for cell in upcoming
                ):
                    records.append(
                        _record(
                            robot_id=robot.id,
                            kind="follows",
                            other_robot_id=owner_id,
                            corridor_id=corridor_id,
                            summary=f"R{robot.id} follows R{owner_id} into {corridor_id}",
                            factors=["same_corridor", "behind_owner"],
                        )
                    )
        elif owner_id is not None and waiters:
            for waiter_id in waiters:
                if waiter_id == owner_id:
                    continue
                records.append(
                    _record(
                        robot_id=waiter_id,
                        kind="yields_to",
                        other_robot_id=owner_id,
                        corridor_id=corridor_id,
                        summary=f"R{waiter_id} waits on {corridor_id} owned by R{owner_id}",
                        factors=["corridor_wait"],
                    )
                )
    return records


def _blockage_influences(sim: "WarehouseSimulation") -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    occupied = {_cell_key(robot.cell): robot.id for robot in sim.robots}
    robots_by_id = {robot.id: robot for robot in sim.robots}
    for robot in sim.robots:
        reason = robot.last_blockage_reason or ""
        next_cell = robot.path[1] if len(robot.path) > 1 else None
        blocker_id = occupied.get(_cell_key(next_cell)) if next_cell else None
        if blocker_id == robot.id:
            blocker_id = None
        if "yielding" in reason:
            other_id = blocker_id
            records.append(
                _record(
                    robot_id=robot.id,
                    kind="yields_to",
                    other_robot_id=other_id,
                    summary=reason,
                    factors=["yield", reason],
                )
            )
            continue
        if not reason and blocker_id is None:
            continue
        if "waiting for corridor" in reason:
            continue
        if blocker_id is not None:
            other = robots_by_id.get(blocker_id)
            other_moving = bool(other and len(other.path) > 1 and other.state not in {"IDLE", "CHARGING"})
            kind = "follows" if other_moving and "stuck" not in reason else "blocked_by"
            records.append(
                _record(
                    robot_id=robot.id,
                    kind=kind,
                    other_robot_id=blocker_id,
                    summary=reason or f"R{robot.id} {'follows' if kind == 'follows' else 'blocked by'} R{blocker_id}",
                    factors=[reason or kind, f"next_cell={next_cell['col']},{next_cell['row']}"],
                )
            )
        elif reason:
            records.append(
                _record(
                    robot_id=robot.id,
                    kind="blocked_by",
                    summary=reason,
                    factors=[reason],
                )
            )
    return records


def _charge_stagger_influences(sim: "WarehouseSimulation") -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    manager = sim._corridor_manager()
    by_column: dict[int, list] = {}
    for robot in sim.robots:
        if getattr(robot, "control_mode", "wcs") == "arcade":
            continue
        target = robot.charging_assignment or robot.charging_queue_assignment
        if target is None or robot.cell == target or robot.state == "CHARGING":
            continue
        col = target["col"]
        if col not in manager.charge_columns:
            continue
        if robot.state not in {"TO_CHARGE", "IDLE"} and not sim._robot_needs_charge(robot):
            continue
        by_column.setdefault(col, []).append(robot)

    for col, group in by_column.items():
        approaching = []
        for robot in group:
            if robot.state != "TO_CHARGE" and not sim._robot_needs_charge(robot):
                continue
            approaching.append(robot)
        if len(approaching) <= CHARGE_COLUMN_APPROACH_LIMIT:
            continue
        winner = min(approaching, key=lambda entry: (entry.battery_level, entry.id))
        for robot in approaching:
            if robot.id == winner.id:
                continue
            target = robot.charging_assignment or robot.charging_queue_assignment
            if manager.charge_approach_admitted(sim, robot, target):
                continue
            records.append(
                _record(
                    robot_id=robot.id,
                    kind="charging_ahead",
                    other_robot_id=winner.id,
                    summary=f"R{robot.id} holds for charge column {col}; R{winner.id} approaches first",
                    factors=["charge_stagger", f"column={col}", f"battery={robot.battery_level:.0f}"],
                )
            )
    return records


def _sla_influences(sim: "WarehouseSimulation") -> list[dict[str, Any]]:
    from backend.simulation.engine import TICK_RATE

    records: list[dict[str, Any]] = []
    for robot in sim.robots:
        task = sim._get_task(robot.task_id)
        if task is None or task.type not in {"RETRIEVE", "CROSS_DOCK"} or not task.order_id:
            continue
        order = sim.orders.get(task.order_id)
        if order is None:
            continue
        urgency = sim._retrieve_urgency_key(task)
        if urgency[0] > 1:
            continue
        slack = max(0, order.sla_tick - sim.current_tick) if order.sla_tick > 0 else None
        reason = "rush_order" if urgency[0] == 0 else "near_sla"
        slack_s = None if slack is None else round(slack / TICK_RATE, 1)
        summary = (
            f"R{robot.id} retrieve {task.id} is {reason}"
            + (f" ({slack_s}s SLA slack)" if slack_s is not None else "")
        )
        records.append(
            _record(
                robot_id=robot.id,
                kind="sla",
                summary=summary,
                factors=[reason, f"priority={order.priority}", f"order={order.id}"],
            )
        )
    return records


def _assignment_influences(sim: "WarehouseSimulation") -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[int] = set()
    for entry in sim.decision_log:
        if entry.get("kind") != "dispatch":
            continue
        details = entry.get("details") or {}
        robot_id = details.get("robotId")
        if robot_id is None or robot_id in seen:
            continue
        robot = next((item for item in sim.robots if item.id == robot_id), None)
        if robot is None or not robot.task_id:
            continue
        seen.add(robot_id)
        reason = details.get("reason") or "dispatch"
        records.append(
            _record(
                robot_id=robot_id,
                kind="assigned_because",
                summary=entry.get("summary") or f"R{robot_id} assigned {robot.task_id}",
                factors=[reason, details.get("taskType") or "", details.get("robotRole") or ""],
            )
        )
    return records


def build_influences(sim: "WarehouseSimulation", *, cap: int = INFLUENCE_CAP) -> list[dict[str, Any]]:
    combined: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    for bucket in (
        _corridor_influences(sim),
        _blockage_influences(sim),
        _charge_stagger_influences(sim),
        _sla_influences(sim),
        _assignment_influences(sim),
    ):
        for entry in bucket:
            key = _dedupe_key(entry)
            if key in seen:
                continue
            seen.add(key)
            combined.append(entry)

    combined.sort(
        key=lambda entry: (
            _KIND_RANK.get(entry["kind"], 9),
            entry["robotId"],
            entry.get("otherRobotId") if entry.get("otherRobotId") is not None else -1,
            entry.get("corridorId") or "",
        )
    )
    return combined[:cap]


def compact_compare_frame(sim: "WarehouseSimulation") -> dict[str, Any]:
    """Lean last-frame for policy A/B static canvases (not a live /frame)."""
    robots = []
    for robot in sim.robots:
        pixel = sim._cell_to_pixel(robot.cell)
        robots.append(
            {
                "id": robot.id,
                "color": robot.color,
                "cell": dict(robot.cell),
                "homeCell": dict(robot.home_cell),
                "state": robot.state,
                "pixelPos": pixel,
                "targetPixelPos": pixel,
                "plannedPath": [dict(robot.cell)],
                "blockageReason": robot.last_blockage_reason,
                "batteryState": {
                    "levelPercent": round(robot.battery_level, 1),
                    "status": robot.battery_status,
                    "dispatchable": True,
                    "charging": robot.state == "CHARGING",
                },
                "health": {
                    "status": robot.health_status,
                    "blockedTicks": robot.blocked_ticks,
                },
                "arcadeHeld": False,
            }
        )
    return {
        "currentTick": sim.current_tick,
        "robots": robots,
        "corridors": sim._corridor_manager().snapshot(sim, include_geometry=False),
        "arcadeHeldRobotId": None,
    }
