from __future__ import annotations

from dataclasses import dataclass, field, replace
from io import StringIO
import importlib.util
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import sysconfig
import time
from typing import Callable, Optional

from .joint_planning import CONFLICT_WINDOW, MAX_EXPANSIONS, PYTHON_MAX_EXPANSIONS, conflict_based_plan
from .pathfinding import a_star, prioritized_plan


CellCostFn = Callable[[dict, dict, int], float]
REPO_ROOT = Path(__file__).resolve().parents[2]
NATIVE_SOURCE = REPO_ROOT / "native" / "planner" / "src" / "native_planner.cpp"
NATIVE_MODULE_NAME = "warehouse_planner_ext"


@dataclass(frozen=True)
class PlannerConfig:
    planning_window: int = 120
    commit_horizon: int = 12
    # Plan robots together with conflict-based search instead of one by one in priority order.
    joint: bool = False
    conflict_window: int = CONFLICT_WINDOW
    max_expansions: int = MAX_EXPANSIONS


@dataclass(frozen=True)
class PlannerEnvironment:
    navigability: list[list[bool]]
    one_way_aisles: list[dict]
    choke_points: set[tuple[int, int]]
    buffered_cells: set[tuple[int, int]]
    # Aisle segments that traffic control gives to one robot at a time. Only the joint planner uses this.
    exclusive_segments: tuple[frozenset[tuple[int, int]], ...] = ()


@dataclass(frozen=True)
class PlannerTrafficState:
    cell_cost_fn: Optional[CellCostFn] = None


@dataclass(frozen=True)
class PlanPathsRequest:
    active: list[dict]
    goals: dict[int, dict]
    fixed_paths: dict[int, list[dict]]
    preferred_paths: dict[int, list[dict]]
    environment: PlannerEnvironment
    traffic: PlannerTrafficState
    # Robots in fixed_paths that are driving and could give way. Only the joint planner uses this.
    adjustable: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class PlanPathsResult:
    paths: dict[int, list[dict]]
    committed_paths: dict[int, list[dict]]
    conflicts_resolved: int
    total_nodes: int
    # Steps for which the paths are free of collisions if robots keep the planned order. 0 if unknown.
    ordered_steps: int = 0
    # Joint planning only: choices the search tried, and whether it found collision-free paths.
    expansions: int = 0
    solved: bool = True


@dataclass(frozen=True)
class PlannerMetricsSnapshot:
    planner_strategy_id: str
    corridor_calls: int = 0
    corridor_average_ms: float = 0.0
    corridor_max_ms: float = 0.0
    local_calls: int = 0
    local_average_ms: float = 0.0
    local_max_ms: float = 0.0


def _encode_path(path: list[dict]) -> str:
    flat = [str(len(path))]
    for cell in path:
        flat.extend([str(cell["col"]), str(cell["row"])])
    return " ".join(flat)


def _decode_path(parts: list[str]) -> list[dict]:
    length = int(parts[0])
    cells: list[dict] = []
    for index in range(length):
        offset = 1 + index * 2
        cells.append({"col": int(parts[offset]), "row": int(parts[offset + 1])})
    return cells


def _cell_cost_table(request: PlanPathsRequest) -> list[tuple[int, int, float]]:
    if request.traffic.cell_cost_fn is None:
        return []

    costs: list[tuple[int, int, float]] = []
    for row, cells in enumerate(request.environment.navigability):
        for col, navigable in enumerate(cells):
            if not navigable:
                continue
            cell = {"col": col, "row": row}
            value = float(request.traffic.cell_cost_fn(cell, cell, 0))
            if abs(value) >= 1e-9:
                costs.append((col, row, value))
    return costs


class FleetPlanner:
    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        raise NotImplementedError

    def plan_jointly(self, request: PlanPathsRequest) -> PlanPathsResult:
        raise NotImplementedError

    def route_single_agent(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> list[dict]:
        raise NotImplementedError

    def estimate_path_cost(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> int:
        path = self.route_single_agent(
            start,
            goal,
            environment,
            max_horizon=max_horizon,
            preferred_path=preferred_path,
            cell_cost_fn=cell_cost_fn,
        )
        return max(0, len(path) - 1)

    def close(self) -> None:
        return None

    def metrics_snapshot(self) -> PlannerMetricsSnapshot:
        return PlannerMetricsSnapshot(planner_strategy_id=self.__class__.__name__)


class PythonRollingHorizonPlanner(FleetPlanner):
    def __init__(self, config: Optional[PlannerConfig] = None) -> None:
        self.config = config or PlannerConfig()

    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        paths, conflicts_resolved, total_nodes = prioritized_plan(
            request.active,
            request.goals,
            request.environment.navigability,
            request.fixed_paths,
            request.preferred_paths,
            one_way_aisles=request.environment.one_way_aisles,
            cell_cost_fn=request.traffic.cell_cost_fn,
            choke_points=request.environment.choke_points,
            buffered_cells=request.environment.buffered_cells,
            max_horizon=self.config.planning_window,
        )
        committed_paths = {
            robot_id: path[: max(1, self.config.commit_horizon + 1)]
            for robot_id, path in paths.items()
        }
        return PlanPathsResult(
            paths=paths,
            committed_paths=committed_paths,
            conflicts_resolved=conflicts_resolved,
            total_nodes=total_nodes,
        )

    def plan_jointly(self, request: PlanPathsRequest) -> PlanPathsResult:
        plan = conflict_based_plan(
            request.active,
            request.goals,
            request.environment.navigability,
            request.fixed_paths,
            request.preferred_paths,
            request.adjustable,
            one_way_aisles=request.environment.one_way_aisles,
            cell_cost_fn=request.traffic.cell_cost_fn,
            choke_points=request.environment.choke_points,
            buffered_cells=request.environment.buffered_cells,
            exclusive_segments=request.environment.exclusive_segments,
            max_horizon=self.config.planning_window,
            window=self.config.conflict_window,
            max_expansions=min(self.config.max_expansions, PYTHON_MAX_EXPANSIONS),
        )
        return PlanPathsResult(
            paths=plan.paths,
            committed_paths={
                robot_id: path[: max(1, self.config.commit_horizon + 1)] for robot_id, path in plan.paths.items()
            },
            conflicts_resolved=plan.conflicts_resolved,
            total_nodes=sum(len(path) for path in plan.paths.values()),
            ordered_steps=self.config.conflict_window if plan.solved else 0,
            expansions=plan.expansions,
            solved=plan.solved,
        )

    def route_single_agent(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> list[dict]:
        return a_star(
            start,
            goal,
            environment.navigability,
            max_horizon=max_horizon or self.config.planning_window,
            preferred_path=preferred_path,
            one_way_aisles=environment.one_way_aisles,
            cell_cost_fn=cell_cost_fn,
        )


class NativeRollingHorizonPlanner(PythonRollingHorizonPlanner):
    def __init__(self, config: Optional[PlannerConfig] = None) -> None:
        super().__init__(config)
        self._module = self._load_native_module()

    def _build_native_module(self) -> Path:
        compiler = shutil.which("clang++") or shutil.which("g++") or shutil.which("c++")
        if compiler is None:
            raise RuntimeError("no C++ compiler available for native planner")
        if not NATIVE_SOURCE.exists():
            raise RuntimeError(f"native planner source missing: {NATIVE_SOURCE}")

        ext_suffix = sysconfig.get_config_var("EXT_SUFFIX") or ".so"
        module_path = REPO_ROOT / "native" / "planner" / "build" / f"{NATIVE_MODULE_NAME}{ext_suffix}"
        build_dir = module_path.parent
        build_dir.mkdir(parents=True, exist_ok=True)
        if module_path.exists() and module_path.stat().st_mtime >= NATIVE_SOURCE.stat().st_mtime:
            return module_path

        include_dir = sysconfig.get_path("include") or sysconfig.get_config_var("INCLUDEPY")
        build_shared = shlex.split(sysconfig.get_config_var("BLDSHARED") or "")
        if not build_shared:
            raise RuntimeError("BLDSHARED is not available for native planner build")
        build_shared[0] = compiler
        compile_cmd = [
            *build_shared,
            "-O3",
            "-fPIC",
            "-std=c++20",
            "-Wall",
            "-Wextra",
            "-Wpedantic",
            "-DWAREHOUSE_PYTHON_EXTENSION",
            f"-I{include_dir}",
            str(NATIVE_SOURCE),
            "-o",
            str(module_path),
        ]
        result = subprocess.run(compile_cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "native planner compilation failed")
        return module_path

    def _load_native_module(self):
        module_path = self._build_native_module()
        spec = importlib.util.spec_from_file_location(NATIVE_MODULE_NAME, module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"unable to load native planner module from {module_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[NATIVE_MODULE_NAME] = module
        spec.loader.exec_module(module)
        return module

    def _serialize_plan_request(self, request: PlanPathsRequest, *, joint: bool = False) -> str:
        height = len(request.environment.navigability)
        width = len(request.environment.navigability[0]) if height else 0
        blocked_cells = [
            (col, row)
            for row, cells in enumerate(request.environment.navigability)
            for col, navigable in enumerate(cells)
            if not navigable
        ]
        one_way_rows = [
            f"{aisle['row']} {aisle['colStart']} {aisle['colEnd']} {1 if aisle['direction'] == 'east' else -1}"
            for aisle in request.environment.one_way_aisles
        ]
        choke_points = [f"{col} {row}" for col, row in sorted(request.environment.choke_points)]
        buffered_cells = [f"{col} {row}" for col, row in sorted(request.environment.buffered_cells)]
        cell_costs = [f"{col} {row} {cost:.6f}" for col, row, cost in _cell_cost_table(request)]
        fixed_paths = [f"{robot_id} {_encode_path(path)}" for robot_id, path in sorted(request.fixed_paths.items())]
        preferred_paths = [f"{robot_id} {_encode_path(path)}" for robot_id, path in sorted(request.preferred_paths.items())]

        def robot_lines(robots: list[dict]) -> list[str]:
            return [
                f"{robot['id']} {robot['cell']['col']} {robot['cell']['row']} {robot.get('priorityRank', {'CROSS_DOCK': 0, 'RETRIEVE': 1, 'STORE': 2, 'REPLENISH': 3, 'CHARGE': 4, 'RECOVERY': 5, 'PARK': 6}.get(robot.get('taskType', 'PARK'), 7))}"
                for robot in robots
            ]

        active = robot_lines(request.active)
        goals = [f"{robot_id} {goal['col']} {goal['row']}" for robot_id, goal in sorted(request.goals.items())]

        joint_lines: list[str] = []
        if joint:
            segments = [
                _encode_path([{"col": col, "row": row} for col, row in sorted(segment)])
                for segment in request.environment.exclusive_segments
            ]
            joint_lines = [
                f"SEARCH {self.config.conflict_window} {self.config.max_expansions}",
                f"ADJUSTABLE {len(request.adjustable)}",
                *robot_lines(request.adjustable),
                f"SEGMENTS {len(segments)}",
                *segments,
            ]

        lines = [
            "JOINT" if joint else "PLAN",
            f"WINDOW {self.config.planning_window}",
            f"COMMIT {self.config.commit_horizon}",
            f"GRID {width} {height}",
            f"BLOCKED {len(blocked_cells)}",
            *[f"{col} {row}" for col, row in blocked_cells],
            f"ONEWAY {len(one_way_rows)}",
            *one_way_rows,
            f"CHOKE {len(choke_points)}",
            *choke_points,
            f"BUFFER {len(buffered_cells)}",
            *buffered_cells,
            f"CELL_COST {len(cell_costs)}",
            *cell_costs,
            f"FIXED {len(fixed_paths)}",
            *fixed_paths,
            f"PREFERRED {len(preferred_paths)}",
            *preferred_paths,
            f"ACTIVE {len(active)}",
            *active,
            f"GOALS {len(goals)}",
            *goals,
            *joint_lines,
            "END",
        ]
        return "\n".join(lines) + "\n"

    def _read_plan_result(self, output: str, stderr: str, *, joint: bool = False) -> PlanPathsResult:
        stream = StringIO(output)
        first = stream.readline().strip()
        if first != "OK":
            raise RuntimeError(stderr or f"unexpected native planner response: {first!r}")

        conflicts_line = stream.readline().strip().split()
        nodes_line = stream.readline().strip().split()
        if conflicts_line[:1] != ["CONFLICTS"] or nodes_line[:1] != ["NODES"]:
            raise RuntimeError("native planner returned malformed header")
        conflicts_resolved = int(conflicts_line[1])
        total_nodes = int(nodes_line[1])

        solved = True
        expansions = 0
        if joint:
            search_line = stream.readline().strip().split()
            if search_line[:1] != ["SEARCH"]:
                raise RuntimeError("native planner omitted search section")
            solved = search_line[1] == "1"
            expansions = int(search_line[2])

        paths: dict[int, list[dict]] = {}
        committed_paths: dict[int, list[dict]] = {}

        paths_header = stream.readline().strip().split()
        if paths_header[:1] != ["PATHS"]:
            raise RuntimeError("native planner omitted path section")
        for _ in range(int(paths_header[1])):
            parts = stream.readline().strip().split()
            robot_id = int(parts[0])
            paths[robot_id] = _decode_path(parts[1:])

        committed_header = stream.readline().strip().split()
        if committed_header[:1] != ["COMMITTED"]:
            raise RuntimeError("native planner omitted committed-path section")
        for _ in range(int(committed_header[1])):
            parts = stream.readline().strip().split()
            robot_id = int(parts[0])
            committed_paths[robot_id] = _decode_path(parts[1:])

        trailer = stream.readline().strip()
        if trailer != "END":
            raise RuntimeError("native planner did not terminate cleanly")

        return PlanPathsResult(
            paths=paths,
            committed_paths=committed_paths,
            conflicts_resolved=conflicts_resolved,
            total_nodes=total_nodes,
            ordered_steps=self.config.conflict_window if joint and solved else 0,
            expansions=expansions,
            solved=solved,
        )

    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        payload = self._serialize_plan_request(request)
        output = self._module.plan(payload)
        return self._read_plan_result(output, "")

    def plan_jointly(self, request: PlanPathsRequest) -> PlanPathsResult:
        payload = self._serialize_plan_request(request, joint=True)
        return self._read_plan_result(self._module.plan(payload), "", joint=True)


class RollingHorizonPlanner(FleetPlanner):
    """Facade that prefers the native planner and falls back to Python."""

    def __init__(self, config: Optional[PlannerConfig] = None, prefer_native: Optional[bool] = None) -> None:
        self.config = config or PlannerConfig()
        self.prefer_native = (
            prefer_native
            if prefer_native is not None
            else os.environ.get("WAREHOUSE_USE_NATIVE_PLANNER", "1") != "0"
        )
        self.native_error: Optional[str] = None
        if self.prefer_native:
            try:
                self.impl: FleetPlanner = NativeRollingHorizonPlanner(self.config)
            except Exception as exc:
                self.native_error = str(exc)
                self.impl = PythonRollingHorizonPlanner(self.config)
        else:
            self.impl = PythonRollingHorizonPlanner(self.config)

    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        """Plan in the configured way. If the joint search gives up, plan in priority order instead."""
        if self.config.joint:
            result = self.impl.plan_jointly(request)
            if result.solved:
                return result
            fallback = self.impl.plan_paths(request)
            return replace(fallback, expansions=result.expansions, solved=False)
        return self.impl.plan_paths(request)

    def route_single_agent(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> list[dict]:
        return self.impl.route_single_agent(
            start,
            goal,
            environment,
            max_horizon=max_horizon,
            preferred_path=preferred_path,
            cell_cost_fn=cell_cost_fn,
        )

    def close(self) -> None:
        self.impl.close()


class CorridorPlanner:
    def __init__(self) -> None:
        self.hubs = {
            "west_hub": {"col": 11, "row": 20},
            "central_hub": {"col": 20, "row": 20},
            "east_hub": {"col": 30, "row": 20},
            "support_left": {"col": 11, "row": 25},
            "support_right": {"col": 24, "row": 25},
            "right_wall_top": {"col": 33, "row": 18},
            "right_wall_bottom": {"col": 33, "row": 21},
        }
        self.graph = {
            "west_hub": {"central_hub", "support_left"},
            "central_hub": {"west_hub", "east_hub"},
            "east_hub": {"central_hub", "right_wall_top", "right_wall_bottom", "support_right"},
            "support_left": {"west_hub", "support_right"},
            "support_right": {"support_left", "east_hub"},
            "right_wall_top": {"east_hub", "right_wall_bottom"},
            "right_wall_bottom": {"east_hub", "right_wall_top"},
        }

    def _is_navigable(self, cell: dict, environment: PlannerEnvironment) -> bool:
        row = cell["row"]
        col = cell["col"]
        return 0 <= row < len(environment.navigability) and 0 <= col < len(environment.navigability[row]) and environment.navigability[row][col]

    def _zone(self, cell: dict, environment: PlannerEnvironment) -> str:
        key = (cell["col"], cell["row"])
        col = cell["col"]
        row = cell["row"]
        if col == 34 and 6 <= row <= 22:
            return "right_wall"
        if col == 33 and 18 <= row <= 21:
            return "right_wall"
        if row == 31 and (12 <= col <= 19 or 22 <= col <= 23):
            return "support"
        if key in environment.buffered_cells:
            return "dock"
        if col <= 9:
            return "west"
        if col <= 21:
            return "central"
        if col <= 33:
            return "east"
        return "support"

    def _anchor(self, cell: dict, environment: PlannerEnvironment) -> Optional[str]:
        zone = self._zone(cell, environment)
        if zone == "west":
            return "west_hub"
        if zone == "central":
            return "central_hub"
        if zone == "east":
            return "east_hub"
        if zone == "dock":
            return "west_hub"
        if zone == "support":
            return "support_left" if cell["col"] <= 18 else "support_right"
        if zone == "right_wall":
            return "right_wall_top" if cell["row"] <= 19 else "right_wall_bottom"
        return None

    def _bfs_hubs(self, start_hub: str, goal_hub: str) -> list[str]:
        if start_hub == goal_hub:
            return [start_hub]
        queue: list[list[str]] = [[start_hub]]
        seen = {start_hub}
        while queue:
            path = queue.pop(0)
            last = path[-1]
            for nxt in sorted(self.graph.get(last, [])):
                if nxt in seen:
                    continue
                next_path = [*path, nxt]
                if nxt == goal_hub:
                    return next_path
                seen.add(nxt)
                queue.append(next_path)
        return [start_hub, goal_hub]

    def waypoints(self, start: dict, goal: dict, environment: PlannerEnvironment) -> list[dict]:
        start_zone = self._zone(start, environment)
        goal_zone = self._zone(goal, environment)
        manhattan_distance = abs(start["col"] - goal["col"]) + abs(start["row"] - goal["row"])
        start_anchor = self._anchor(start, environment)
        goal_anchor = self._anchor(goal, environment)
        if start_anchor is None or goal_anchor is None:
            return []

        if start_zone == goal_zone and manhattan_distance < 8:
            return []

        use_corridors = (
            start_zone in {"right_wall", "support", "dock"}
            or goal_zone in {"right_wall", "support", "dock"}
            or manhattan_distance >= 12
        )
        if not use_corridors:
            return []

        hub_path = self._bfs_hubs(start_anchor, goal_anchor)
        waypoints: list[dict] = []
        for hub_id in hub_path:
            hub = self.hubs[hub_id]
            if hub == start or hub == goal or not self._is_navigable(hub, environment):
                continue
            if not waypoints or waypoints[-1] != hub:
                waypoints.append(dict(hub))
        return waypoints


class PlannerFacade(FleetPlanner):
    service_id = "planner_facade_v1"

    def __init__(
        self,
        config: Optional[PlannerConfig] = None,
        *,
        strategy_id: str = "planner_hierarchical_balanced_v1",
        prefer_native: Optional[bool] = None,
        corridor_planner: Optional[CorridorPlanner] = None,
    ) -> None:
        self.config = config or PlannerConfig()
        self.strategy_id = strategy_id
        self.local_planner = RollingHorizonPlanner(self.config, prefer_native=prefer_native)
        self.corridor_planner = corridor_planner or CorridorPlanner()
        self._corridor_timings_ms: list[float] = []
        self._local_timings_ms: list[float] = []

    def _record_local_ms(self, started_ns: int) -> None:
        self._local_timings_ms.append((time.perf_counter_ns() - started_ns) / 1_000_000)

    def _record_corridor_ms(self, started_ns: int) -> None:
        self._corridor_timings_ms.append((time.perf_counter_ns() - started_ns) / 1_000_000)

    def _route_leg(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        cell_cost_fn: Optional[CellCostFn] = None,
        preferred_path: Optional[list[dict]] = None,
    ) -> list[dict]:
        started_ns = time.perf_counter_ns()
        path = self.local_planner.route_single_agent(
            start,
            goal,
            environment,
            max_horizon=self.config.planning_window,
            preferred_path=preferred_path,
            cell_cost_fn=cell_cost_fn,
        )
        self._record_local_ms(started_ns)
        return path

    def _preferred_path_via_corridors(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        cell_cost_fn: Optional[CellCostFn] = None,
        preferred_path: Optional[list[dict]] = None,
    ) -> Optional[list[dict]]:
        corridor_started_ns = time.perf_counter_ns()
        waypoints = self.corridor_planner.waypoints(start, goal, environment)
        self._record_corridor_ms(corridor_started_ns)
        if not waypoints:
            return preferred_path

        route: list[dict] = [dict(start)]
        current = dict(start)
        for waypoint in [*waypoints, dict(goal)]:
            leg = self._route_leg(
                current,
                waypoint,
                environment,
                cell_cost_fn=cell_cost_fn,
                preferred_path=preferred_path if waypoint == goal else None,
            )
            if len(leg) <= 1 or leg[-1] != waypoint:
                return preferred_path
            route.extend(dict(cell) for cell in leg[1:])
            current = dict(waypoint)
        return route

    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        preferred_paths = dict(request.preferred_paths)
        for robot in request.active:
            robot_id = robot["id"]
            goal = request.goals.get(robot_id)
            if goal is None:
                continue
            preferred_paths[robot_id] = self._preferred_path_via_corridors(
                robot["cell"],
                goal,
                request.environment,
                cell_cost_fn=request.traffic.cell_cost_fn,
                preferred_path=preferred_paths.get(robot_id),
            ) or preferred_paths.get(robot_id, [])
        started_ns = time.perf_counter_ns()
        result = self.local_planner.plan_paths(
            replace(request, preferred_paths=preferred_paths)
        )
        self._record_local_ms(started_ns)
        return result

    def route_single_agent(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> list[dict]:
        route = self._preferred_path_via_corridors(
            start,
            goal,
            environment,
            cell_cost_fn=cell_cost_fn,
            preferred_path=preferred_path,
        )
        if route:
            return route
        return self._route_leg(
            start,
            goal,
            environment,
            cell_cost_fn=cell_cost_fn,
            preferred_path=preferred_path,
        )

    def estimate_path_cost(
        self,
        start: dict,
        goal: dict,
        environment: PlannerEnvironment,
        *,
        max_horizon: Optional[int] = None,
        preferred_path: Optional[list[dict]] = None,
        cell_cost_fn: Optional[CellCostFn] = None,
    ) -> int:
        path = self.route_single_agent(
            start,
            goal,
            environment,
            max_horizon=max_horizon,
            preferred_path=preferred_path,
            cell_cost_fn=cell_cost_fn,
        )
        return max(0, len(path) - 1)

    def metrics_snapshot(self) -> PlannerMetricsSnapshot:
        corridor_avg = sum(self._corridor_timings_ms) / len(self._corridor_timings_ms) if self._corridor_timings_ms else 0.0
        local_avg = sum(self._local_timings_ms) / len(self._local_timings_ms) if self._local_timings_ms else 0.0
        return PlannerMetricsSnapshot(
            planner_strategy_id=self.strategy_id,
            corridor_calls=len(self._corridor_timings_ms),
            corridor_average_ms=corridor_avg,
            corridor_max_ms=max(self._corridor_timings_ms, default=0.0),
            local_calls=len(self._local_timings_ms),
            local_average_ms=local_avg,
            local_max_ms=max(self._local_timings_ms, default=0.0),
        )

    def close(self) -> None:
        self.local_planner.close()
