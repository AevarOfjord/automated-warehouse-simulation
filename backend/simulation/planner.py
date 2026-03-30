from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
import importlib.util
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import sysconfig
from typing import Callable, Optional

from .pathfinding import a_star, prioritized_plan


CellCostFn = Callable[[dict, dict, int], float]
REPO_ROOT = Path(__file__).resolve().parents[2]
NATIVE_SOURCE = REPO_ROOT / "native" / "planner" / "src" / "native_planner.cpp"
NATIVE_MODULE_NAME = "warehouse_planner_ext"


@dataclass(frozen=True)
class PlannerConfig:
    planning_window: int = 120
    commit_horizon: int = 12


@dataclass(frozen=True)
class PlannerEnvironment:
    navigability: list[list[bool]]
    one_way_aisles: list[dict]
    choke_points: set[tuple[int, int]]
    buffered_cells: set[tuple[int, int]]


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


@dataclass(frozen=True)
class PlanPathsResult:
    paths: dict[int, list[dict]]
    committed_paths: dict[int, list[dict]]
    conflicts_resolved: int
    total_nodes: int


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

    def _serialize_plan_request(self, request: PlanPathsRequest) -> str:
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

        priority_rank = {
            "CROSS_DOCK": 0,
            "RETRIEVE": 1,
            "STORE": 2,
            "REPLENISH": 3,
            "CHARGE": 4,
            "RECOVERY": 5,
            "PARK": 6,
        }
        active = [
            f"{robot['id']} {robot['cell']['col']} {robot['cell']['row']} {priority_rank.get(robot.get('taskType', 'PARK'), 7)}"
            for robot in request.active
        ]
        goals = [f"{robot_id} {goal['col']} {goal['row']}" for robot_id, goal in sorted(request.goals.items())]

        lines = [
            "PLAN",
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
            "END",
        ]
        return "\n".join(lines) + "\n"

    def _read_plan_result(self, output: str, stderr: str) -> PlanPathsResult:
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
        )

    def plan_paths(self, request: PlanPathsRequest) -> PlanPathsResult:
        payload = self._serialize_plan_request(request)
        output = self._module.plan(payload)
        return self._read_plan_result(output, "")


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
