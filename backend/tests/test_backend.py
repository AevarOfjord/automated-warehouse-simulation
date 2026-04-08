import os
import json
from pathlib import Path
import subprocess
import sys
import time

from fastapi.testclient import TestClient

os.environ["WAREHOUSE_USE_NATIVE_PLANNER"] = "0"

from backend.app import app, simulation
from backend.analytics.benchmarking import benchmark_simulation
from backend.analytics.experiments import generate_run_artifact
from backend.orchestration.core import WarehouseControlSystem
from backend.orchestration.task_intake import TaskGenerationService
from backend.simulation.layout import build_navigability_grid, build_warehouse
from backend.simulation.engine import (
    BATTERY_CARRYING_DRAIN,
    BATTERY_MOVE_DRAIN,
    BLOCKED_THRESHOLD_TICKS,
    CONVEYOR_TICKS_PER_CELL,
    INBOUND_CONVEYOR_TICKS_PER_CELL,
    DOCK_WORKER_MOVE_TICKS,
    DOCK_WORKER_PICK_TICKS,
    DOCK_WORKER_PLACE_TICKS,
    DOCK_WORKER_TURN_TICKS,
    LEGAL_INVENTORY_TRANSITIONS,
    RobotRecord,
    STUCK_THRESHOLD_TICKS,
    TaskRecord,
    TICKS_PER_CELL,
    WarehouseSimulation,
)
from backend.simulation.pathfinding import Constraint, a_star, prioritized_plan
from backend.simulation.planner import PlanPathsRequest, PlannerConfig, PlannerEnvironment, PlannerTrafficState, RollingHorizonPlanner


client = TestClient(app)


def setup_function() -> None:
    simulation.reset()


def teardown_function() -> None:
    simulation.close()


def _clear_background_workload() -> None:
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    simulation.inbound_queue.clear()
    simulation.staged_inbound.clear()
    simulation.stow_queue.clear()
    simulation.stow_ready_queue.clear()
    simulation.waiting_inbound.clear()


def _assign_retrieve_dropoff(robot, pickup_cell: dict, deposit_cell: dict, *, task_suffix: str) -> None:
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id=f"task_{task_suffix}_{robot.id}",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        pickup_cell=dict(pickup_cell),
        deposit_cell=dict(deposit_cell),
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.cell = dict(pickup_cell)
    robot.task_id = task.id
    robot.state = "TO_DROPOFF"
    robot.carrying_package_id = package.id
    robot.path = [dict(pickup_cell), dict(deposit_cell)]
    robot.planned_path = list(robot.path)
    robot.move_timer = simulation._ticks_per_cell_for_robot(robot) - 1


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["currentTick"] == 0


def test_frame_endpoint_advances_simulation() -> None:
    simulation.step(10)
    response = client.get("/frame")
    assert response.status_code == 200
    payload = response.json()
    assert payload["snapshotId"] > 0
    assert payload["generatedAtMs"] > 0
    assert "dockModes" in payload
    assert payload["currentTick"] == 10
    assert len(payload["robots"]) == 12
    assert "inboundFlow" in payload
    assert isinstance(payload["primaryRacks"], list)
    assert payload["primaryRacks"][0]["id"] == "L1R1"


def test_frame_endpoint_exposes_robot_observability_fields() -> None:
    simulation.tasks.clear()

    task = TaskRecord(
        id="task_frame_obs",
        type="STORE",
        item_type="A",
        package_id="PKG-FRAME-OBS",
        pickup_cell={"col": 7, "row": 20},
        deposit_cell={"col": 10, "row": 14},
        assigned_robot_id=0,
        status="ASSIGNED",
    )
    simulation._register_task(task)

    task_robot = simulation.robots[0]
    task_robot.task_id = task.id
    task_robot.state = "TO_PICKUP"
    task_robot.blocked_ticks = 3
    task_robot.last_blockage_reason = "no path to pickup"

    charge_robot = simulation.robots[1]
    charge_robot.state = "TO_CHARGE"
    charge_robot.charging_assignment = {"col": 15, "row": 26}

    response = client.get("/frame")
    assert response.status_code == 200
    payload = response.json()

    observed_task_robot = next(entry for entry in payload["robots"] if entry["id"] == task_robot.id)
    assert observed_task_robot["state"] == "TO_PICKUP"
    assert observed_task_robot["assignedTaskId"] == task.id
    assert observed_task_robot["goalCell"] == {"col": 7, "row": 20}
    assert observed_task_robot["blockageReason"] == "no path to pickup"
    assert observed_task_robot["chargingTargetCell"] is None
    assert observed_task_robot["health"]["blockedTicks"] == 3

    observed_charge_robot = next(entry for entry in payload["robots"] if entry["id"] == charge_robot.id)
    assert observed_charge_robot["state"] == "TO_CHARGE"
    assert observed_charge_robot["assignedTaskId"] is None
    assert observed_charge_robot["goalCell"] == {"col": 15, "row": 26}
    assert observed_charge_robot["chargingTargetCell"] == {"col": 15, "row": 26}
    assert observed_charge_robot["blockageReason"] == ""


def test_orchestration_snapshot_endpoint_exposes_anylogic_ready_contract() -> None:
    simulation.tasks.clear()

    task = TaskRecord(
        id="task_orch_snapshot",
        type="STORE",
        item_type="A",
        package_id="PKG-ORCH-1",
        pickup_cell={"col": 7, "row": 20},
        deposit_cell={"col": 12, "row": 14},
        assigned_robot_id=0,
        status="ASSIGNED",
    )
    simulation._register_task(task)

    robot = simulation.robots[0]
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.blocked_ticks = 2
    robot.last_blockage_reason = "waiting for corridor"

    response = client.get("/orchestration/snapshot")
    assert response.status_code == 200
    payload = response.json()

    assert payload["currentTick"] == simulation.current_tick
    assert "backlog" in payload
    assert "traffic" in payload
    assert "policies" in payload
    assert len(payload["robots"]) == 12
    assert len(payload["chargeSlots"]) == 12

    observed_robot = next(entry for entry in payload["robots"] if entry["id"] == robot.id)
    assert observed_robot["assignedTaskId"] == task.id
    assert observed_robot["blockageReason"] == "waiting for corridor"
    assert observed_robot["batteryStatus"] == robot.battery_status
    assert observed_robot["homeCell"] == robot.home_cell

    observed_task = next(entry for entry in payload["tasks"] if entry["id"] == task.id)
    assert observed_task["assignedRobotId"] == robot.id
    assert observed_task["pickupCell"] == {"col": 7, "row": 20}
    assert observed_task["depositCell"] == {"col": 12, "row": 14}

    observed_slot = next(entry for entry in payload["chargeSlots"] if entry["dedicatedRobotId"] == robot.id)
    assert observed_slot["cell"] == robot.home_cell
    assert payload["policies"]["policyId"] == simulation.policy_bundle.id
    assert payload["policies"]["plannerStrategyId"]


def test_deterministic_stall_stress_scenario_exposes_repeated_blockage_diagnostics() -> None:
    simulation.reset()
    simulation.tasks.clear()

    blocker = simulation.robots[0]
    stalled = simulation.robots[1]

    blocker.cell = {"col": 16, "row": 17}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"

    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_stall_trace",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        pickup_cell={"col": 17, "row": 17},
        deposit_cell={"col": 15, "row": 17},
        assigned_robot_id=stalled.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)

    stalled.cell = {"col": 17, "row": 17}
    stalled.task_id = task.id
    stalled.state = "TO_DROPOFF"
    stalled.carrying_package_id = package.id
    stalled.path = [dict(stalled.cell), {"col": 16, "row": 17}, {"col": 15, "row": 17}]
    stalled.planned_path = list(stalled.path)
    stalled.move_timer = simulation._ticks_per_cell_for_robot(stalled) - 1

    blocked_ticks_trace = []
    state_trace = []
    reason_trace = []
    goal_trace = []

    for tick in range(1, BLOCKED_THRESHOLD_TICKS + 1):
        simulation.current_tick = tick
        simulation._advance_robots()
        snapshot = simulation.frame_snapshot()
        observed = next(entry for entry in snapshot["robots"] if entry["id"] == stalled.id)
        blocked_ticks_trace.append(observed["health"]["blockedTicks"])
        state_trace.append(observed["state"])
        reason_trace.append(observed["blockageReason"])
        goal_trace.append(observed["goalCell"])

    assert blocked_ticks_trace == list(range(1, BLOCKED_THRESHOLD_TICKS + 1))
    assert all(state == "TO_DROPOFF" for state in state_trace)
    assert all(reason == "stuck in aisle" for reason in reason_trace)
    assert all(goal == {"col": 15, "row": 17} for goal in goal_trace)

    final_snapshot = simulation.frame_snapshot()
    final_robot = next(entry for entry in final_snapshot["robots"] if entry["id"] == stalled.id)
    assert final_robot["health"]["status"] == "blocked"
    assert final_robot["assignedTaskId"] == task.id
    assert final_robot["goalCell"] == {"col": 15, "row": 17}

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] >= BLOCKED_THRESHOLD_TICKS
    assert dashboard["trafficSummary"]["waitTicks"] >= BLOCKED_THRESHOLD_TICKS
    assert any(
        cell["col"] == stalled.cell["col"] and cell["row"] == stalled.cell["row"]
        for cell in dashboard["congestionHeatmap"]
    )


def test_deterministic_right_wall_hotspot_scenario_clears_idle_blocker_without_stalling_retrieves() -> None:
    simulation.reset()
    _clear_background_workload()

    blocker, lead, follow = simulation.robots[:3]

    blocker.cell = {"col": 34, "row": 18}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"
    blocker.move_timer = simulation._ticks_per_cell_for_robot(blocker) - 1

    for robot in simulation.robots[3:]:
        robot.state = "IDLE"
        robot.task_id = ""
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)

    for robot, cell, deposit in (
        (lead, {"col": 33, "row": 18}, {"col": 34, "row": 18}),
        (follow, {"col": 33, "row": 19}, {"col": 34, "row": 19}),
    ):
        _assign_retrieve_dropoff(robot, cell, deposit, task_suffix="right_wall")

    blocker_trace = []
    lead_blocked_trace = []
    follow_blocked_trace = []

    for tick in range(1, 8):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        blocker_trace.append(dict(blocker.cell))
        lead_blocked_trace.append(lead.blocked_ticks)
        follow_blocked_trace.append(follow.blocked_ticks)

    assert blocker_trace[0] == {"col": 34, "row": 17}
    assert blocker_trace[-1] == {"col": 33, "row": 17}
    assert blocker_trace[-1] not in [{"col": 34, "row": 18}, {"col": 34, "row": 19}]
    assert (blocker_trace[-1]["col"], blocker_trace[-1]["row"]) not in simulation._choke_points()
    assert lead.cell == {"col": 34, "row": 18}
    assert follow.cell == {"col": 34, "row": 19}
    assert max(lead_blocked_trace) == 0
    assert max(follow_blocked_trace) == 0
    assert lead.last_blockage_reason == ""
    assert follow.last_blockage_reason == ""

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 0
    assert dashboard["trafficSummary"]["waitTicks"] == 0


def test_right_wall_multi_robot_hotspot_load_keeps_blockage_bounded() -> None:
    simulation.reset()
    _clear_background_workload()

    blocker, lead, middle, tail, intruder = simulation.robots[:5]

    blocker.cell = {"col": 34, "row": 18}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"
    blocker.move_timer = simulation._ticks_per_cell_for_robot(blocker) - 1

    for robot, pickup, deposit in (
        (lead, {"col": 33, "row": 18}, {"col": 34, "row": 18}),
        (middle, {"col": 33, "row": 19}, {"col": 34, "row": 19}),
        (tail, {"col": 33, "row": 20}, {"col": 34, "row": 20}),
    ):
        _assign_retrieve_dropoff(robot, pickup, deposit, task_suffix="right_wall_load")

    intruder.cell = {"col": 33, "row": 22}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 22}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    intruder_blocked_trace = []

    for tick in range(1, 10):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        simulation.control_system.maybe_replan()
        intruder_blocked_trace.append(intruder.blocked_ticks)

    assert blocker.cell["row"] == 17
    assert (blocker.cell["col"], blocker.cell["row"]) not in simulation._choke_points()
    assert lead.cell == {"col": 34, "row": 18}
    assert middle.cell == {"col": 34, "row": 19}
    assert tail.cell == {"col": 34, "row": 20}
    assert all(robot.health_status == "ok" for robot in (blocker, lead, middle, tail, intruder))
    assert max(intruder_blocked_trace) == 1
    assert intruder.last_blockage_reason in {"yielding from choke point", "stuck in aisle"}

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 1
    assert dashboard["trafficSummary"]["waitTicks"] == 1
    assert any(cell["col"] == 34 and 18 <= cell["row"] <= 20 for cell in dashboard["congestionHeatmap"])


def test_support_boundary_load_keeps_lower_priority_robot_from_escalating() -> None:
    simulation.reset()
    _clear_background_workload()

    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 12, "row": 25}
    owner.path = [dict(owner.cell), {"col": 13, "row": 25}, {"col": 14, "row": 25}, {"col": 15, "row": 25}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-SUPPORT-BOUND"
    owner.state = "TO_DROPOFF"
    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1

    intruder.cell = {"col": 12, "row": 24}
    intruder.path = [dict(intruder.cell), {"col": 12, "row": 25}, {"col": 13, "row": 25}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    blocked_trace = []
    health_trace = []

    for tick in range(1, 15):
        simulation.current_tick = tick
        simulation.control_system.pre_motion_step()
        simulation._advance_robots()
        simulation.control_system.maybe_replan()
        blocked_trace.append(intruder.blocked_ticks)
        health_trace.append(intruder.health_status)

    assert owner.cell in ({"col": 13, "row": 25}, {"col": 12, "row": 25}, {"col": 12, "row": 26}, {"col": 13, "row": 26})
    assert intruder.cell == {"col": 12, "row": 24}
    assert max(blocked_trace) == 1
    assert set(health_trace) == {"ok"}
    assert intruder.last_blockage_reason == "yielding from choke point"

    dashboard = simulation.dashboard_snapshot()
    assert dashboard["trafficSummary"]["blockedMoves"] == 1
    assert dashboard["trafficSummary"]["waitTicks"] == 1


def test_frame_metadata_is_monotonic() -> None:
    first = client.get("/frame").json()
    second = client.get("/frame").json()

    assert second["snapshotId"] > first["snapshotId"]
    assert second["generatedAtMs"] >= first["generatedAtMs"]


def test_dashboard_endpoint_contains_metrics_and_events() -> None:
    simulation.step(40)
    response = client.get("/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert "dockModes" in payload
    assert "metrics" in payload
    assert "eventLog" in payload
    assert "ordersSummary" in payload
    assert "inventoryStateSummary" in payload
    assert "storagePolicy" in payload
    assert "controlSummary" in payload
    assert "analyticsSummary" in payload
    assert "inboundFlow" in payload
    assert "outboundFlow" in payload
    assert "packageLocations" in payload
    assert "activeInboundTrucks" in payload
    assert "waitingInboundTrucks" in payload
    assert "outboundBacklogSummary" in payload
    assert "activeShippingWaves" in payload
    assert "dockAssignments" in payload
    assert "workers" in payload
    assert payload["workers"][0]["handledDockCells"]
    assert payload["workers"][0]["handledConveyorCells"]
    assert "safetySummary" in payload
    assert "exceptionSummary" in payload
    assert len(payload["warehouse"]["truckDocks"]) == 4
    assert "chargingArea" in payload["warehouse"]
    assert "maintenanceArea" in payload["warehouse"]
    assert "storageLocationClasses" in payload["warehouse"]
    assert isinstance(payload["primaryRacks"], list)
    assert isinstance(payload["bufferRacks"], list)
    assert payload["primaryRacks"][0]["locationClass"] == "reserve"
    assert "conveyors" in payload["warehouse"]
    assert "bins" in payload["warehouse"]
    assert "transferLanes" in payload["warehouse"]
    assert "humanZones" in payload["warehouse"]
    assert "robotZones" in payload["warehouse"]
    assert "stationInterfaces" in payload["warehouse"]
    assert payload["warehouse"]["exceptionArea"] is None
    assert len(payload["warehouse"]["bins"]) == 18
    assert len(payload["warehouse"]["conveyors"]) == 3
    assert len(payload["warehouse"]["receivingDocks"]) == 2
    assert len(payload["warehouse"]["shippingDocks"]) == 2
    assert payload["controlSummary"]["taskGenerationService"] == "task_generation_v1"
    assert payload["controlSummary"]["predictiveFlowControlService"] == "predictive_flow_control_v1"
    assert payload["controlSummary"]["workloadManagerService"] == "workload_manager_v1"
    assert payload["controlSummary"]["dispatcherService"] == "dispatcher_v1"
    assert payload["controlSummary"]["plannerService"] == "planner_manager_v1"
    assert payload["controlSummary"]["chargeManagerService"] == "charge_manager_v1"
    assert payload["controlSummary"]["recoveryManagerService"] == "recovery_manager_v1"
    assert payload["controlSummary"]["plannerStrategyId"].startswith("planner_hierarchical_")
    assert payload["controlSummary"]["currentScenarioId"] == "normal_day"
    assert payload["controlSummary"]["currentPolicyId"] == "balanced"
    assert payload["controlSummary"]["zonePolicies"]
    assert payload["controlSummary"]["dockOccupancy"]
    assert payload["controlSummary"]["predictiveFlowControl"]["actions"]["inboundReleaseIntervalTicks"] >= 1
    assert "dockUtilization" in payload["analyticsSummary"]
    assert "backlog" in payload["ordersSummary"]


def test_scenarios_endpoint_exposes_catalog() -> None:
    response = client.get("/scenarios")
    assert response.status_code == 200
    payload = response.json()
    normal_day = next(entry for entry in payload["scenarios"] if entry["id"] == "normal_day")

    assert payload["defaultScenarioId"] == "normal_day"
    assert any(entry["id"] == "inbound_surge" for entry in payload["scenarios"])
    assert any(entry["id"] == "station_slowdown" for entry in payload["scenarios"])
    assert payload["scenarios"][0]["parameters"]
    assert normal_day["parameters"]["shiftDurationSeconds"] == 24.0
    assert normal_day["parameters"]["inboundTrucksPerShift"] == [1, 2, 1]
    assert normal_day["parameters"]["shippingWavesPerShift"] == [1, 2, 2]
    assert normal_day["parameters"]["faultMeanSeconds"] == 60.0
    assert normal_day["parameters"]["workerPriorityCrossingInterval"] == 60
    assert normal_day["parameters"]["degradedThroughputUnhealthyThreshold"] == 5
    assert normal_day["parameters"]["taskDeadlineBufferTicks"] == 220
    assert any(entry["id"] == "throughput" for entry in payload["policies"])
    assert payload["policies"][0]["plugins"]


def test_experiment_endpoint_returns_structured_run_artifact() -> None:
    response = client.get(
        "/experiment",
        params={"scenario": "normal_day", "policy": "balanced", "seed": 42, "warmup": 3, "steps": 8, "ticks_per_step": 2},
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["artifactVersion"] == 1
    assert payload["scenario"]["id"] == "normal_day"
    assert payload["policy"]["id"] == "balanced"
    assert payload["policy"]["plugins"]["dispatch"] == "dispatch_balanced_v1"
    assert payload["runConfig"]["ticksPerStep"] == 2
    assert payload["benchmarkReport"]["simulation"]["measuredTicks"] == 16
    assert "eventLog" in payload
    assert "controlSummary" in payload
    assert "analyticsSummary" in payload


def test_compare_endpoint_returns_seeded_policy_comparison() -> None:
    response = client.get("/compare", params={"scenario": "normal_day", "seed": 1234, "baseline_policy": "balanced", "candidate_policy": "throughput"})
    assert response.status_code == 200
    payload = response.json()

    assert payload["scenarioId"] == "normal_day"
    assert payload["seed"] == 1234
    assert payload["baselinePolicyId"] == "balanced"
    assert payload["candidatePolicyId"] == "throughput"
    assert payload["baselineReport"]["scenarioId"] == "normal_day"
    assert payload["candidateReport"]["policyId"] == "throughput"
    assert payload["deltas"]


def test_control_layer_is_swappable() -> None:
    class RecordingTaskGenerationService(TaskGenerationService):
        service_id = "recording_task_generation"

        def __init__(self) -> None:
            self.calls = 0

        def generate(self, sim: WarehouseSimulation) -> None:
            self.calls += 1

    service = RecordingTaskGenerationService()
    custom = WarehouseSimulation(
        control_system=WarehouseControlSystem(task_generation_service=service)
    )
    try:
        custom.step(1)
        payload = custom.dashboard_snapshot()
    finally:
        custom.close()

    assert service.calls >= 1
    assert payload["controlSummary"]["taskGenerationService"] == "recording_task_generation"


def test_charging_assignments_use_fixed_home_cells() -> None:
    sim = WarehouseSimulation()
    try:
        charging_candidates = sim.robots[:6]
        for index, robot in enumerate(charging_candidates):
            robot.battery_level = 10 + index
            robot.battery_status = "low"
            robot.health_status = "low_battery"
            robot.task_id = ""
            robot.state = "IDLE"
        sim._dispatch_charging_and_maintenance()
    finally:
        sim.close()

    for robot in charging_candidates:
        assert robot.charging_assignment == robot.home_cell
        assert robot.charging_queue_assignment is None


def test_pause_resume_and_speed_controls() -> None:
    paused = client.get("/pause").json()
    tick_before = paused["currentTick"]
    assert client.get("/frame").json()["currentTick"] == tick_before

    client.get("/speed", params={"value": 2})
    resumed = client.get("/resume").json()
    assert resumed["currentTick"] == tick_before
    simulation.step(5)
    response = client.get("/frame")
    assert response.json()["currentTick"] == tick_before + 10


def test_lifespan_runner_advances_ticks_when_client_context_is_open() -> None:
    with TestClient(app) as local_client:
        start = local_client.get("/health").json()["currentTick"]
        time.sleep(0.25)
        end = local_client.get("/health").json()["currentTick"]

    assert end > start


def test_backend_benchmark_report_is_structurally_deterministic() -> None:
    first = benchmark_simulation(seed=7, warmup_ticks=5, measured_steps=12, ticks_per_step=2)
    second = benchmark_simulation(seed=7, warmup_ticks=5, measured_steps=12, ticks_per_step=2)

    assert first["simulation"]["finalTick"] == second["simulation"]["finalTick"] == 29
    assert first["simulation"]["measuredTicks"] == second["simulation"]["measuredTicks"] == 24
    assert first["planning"]["calls"] == second["planning"]["calls"]
    assert first["planning"]["plannerStrategyId"].startswith("planner_hierarchical_")
    assert first["planning"]["corridorCalls"] >= 0
    assert first["planning"]["localCalls"] >= 0
    assert first["frame"]["averageBytes"] == second["frame"]["averageBytes"]
    assert first["dashboard"]["averageBytes"] == second["dashboard"]["averageBytes"]
    assert first["frame"]["averageSnapshotMs"] >= 0
    assert first["dashboard"]["averageSnapshotMs"] >= 0


def test_backend_benchmark_script_emits_parseable_json() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "scripts/benchmark_backend.py", "--steps", "8", "--warmup", "3", "--ticks-per-step", "2"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert payload["simulation"]["measuredTicks"] == 16
    assert payload["frame"]["averageBytes"] > 0
    assert payload["dashboard"]["averageBytes"] > 0
    assert payload["planning"]["calls"] >= 0
    assert payload["planning"]["plannerStrategyId"].startswith("planner_hierarchical_")
    assert "corridorAverageMs" in payload["planning"]
    assert "localAverageMs" in payload["planning"]


def test_stress_capacity_script_emits_parseable_json() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            "scripts/stress_capacity.py",
            "--horizon-shifts",
            "1",
            "--inbound-cases",
            "2,4",
            "--outbound-cases",
            "2,4",
            "--combined-cases",
            "2x2,4x4",
            "--json",
        ],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert payload["scenarioId"] == "normal_day"
    assert payload["policyId"] == "throughput"
    assert payload["horizonShifts"] == 1
    assert payload["assumptions"]["faultsDisabled"] is True
    assert len(payload["runs"]["inboundOnly"]) == 2
    assert len(payload["runs"]["outboundOnly"]) == 2
    assert len(payload["runs"]["combined"]) == 2
    assert "maxClearInboundPackages" in payload["thresholds"]
    assert "maxClearOutboundLines" in payload["thresholds"]
    assert "maxClearCombined" in payload["thresholds"]


def test_run_artifact_generation_is_structurally_deterministic() -> None:
    first = generate_run_artifact(seed=9, scenario_id="normal_day", policy_id="balanced", warmup_ticks=4, measured_steps=10, ticks_per_step=2)
    second = generate_run_artifact(seed=9, scenario_id="normal_day", policy_id="balanced", warmup_ticks=4, measured_steps=10, ticks_per_step=2)

    assert first["artifactId"] == second["artifactId"]
    assert first["scenario"] == second["scenario"]
    assert first["policy"] == second["policy"]
    assert first["runConfig"] == second["runConfig"]
    assert first["benchmarkReport"]["simulation"]["measuredTicks"] == second["benchmarkReport"]["simulation"]["measuredTicks"] == 20
    assert first["summary"] == second["summary"]


def test_run_experiment_script_emits_parseable_json_and_writes_artifact(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    output_path = tmp_path / "artifact.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_experiment.py",
            "--scenario",
            "normal_day",
            "--policy",
            "balanced",
            "--seed",
            "21",
            "--warmup",
            "3",
            "--steps",
            "8",
            "--ticks-per-step",
            "2",
            "--output",
            str(output_path),
        ],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert payload["artifactVersion"] == 1
    assert payload["outputPath"] == str(output_path)
    assert output_path.exists()
    stored = json.loads(output_path.read_text(encoding="utf-8"))
    assert stored["artifactId"] == payload["artifactId"]


def test_storage_policy_finds_slot_for_hot_demand() -> None:
    simulation.demand_history = [(simulation.current_tick - 10 + offset, "B") for offset in range(10)]
    simulation._refresh_storage_policy(force=True)

    slot = simulation._find_storage_slot("B")

    assert slot is not None
    rack = simulation._rack_by_slot_id[slot["id"]]
    assert rack["locationClass"] == "reserve"


def test_storage_policy_surfaces_stockout_risk_for_unavailable_item() -> None:
    target_type = "H"
    for rack in [*simulation.primary_racks, *simulation.buffer_racks]:
        for slot in rack["slots"]:
            if slot["itemType"] == target_type:
                slot["packageId"] = None
                slot["itemType"] = ""
        simulation._update_rack_stock_level(rack)

    simulation.demand_history = [(simulation.current_tick - 20 + offset, target_type) for offset in range(12)]
    simulation.outbound_queue.clear()
    for _ in range(3):
        simulation.outbound_queue.append(simulation._new_order(target_type))
    simulation._refresh_storage_policy(force=True)

    risk = next((entry for entry in simulation.storage_policy["stockoutRisks"] if entry["itemType"] == target_type), None)

    assert risk is not None
    assert risk["riskLevel"] in {"medium", "high"}
    assert risk["availableUnits"] == 0


def test_workers_are_assigned_to_stations() -> None:
    worker_station_types = {worker.station_type for worker in simulation.workers}
    dock_counts: dict[str, int] = {}
    for worker in simulation.workers:
        dock_counts[worker.dock_id] = dock_counts.get(worker.dock_id, 0) + 1

    assert len(simulation.workers) == 8
    assert worker_station_types == {"receiving", "shipping"}
    assert dock_counts == {"RECV-1": 2, "RECV-2": 2, "SHIP-1": 2, "SHIP-2": 2}
    assert all(len(worker.walk_cells) == 2 for worker in simulation.workers)
    assert all(len(worker.pickup_cells) == 2 for worker in simulation.workers)
    assert all(len(worker.dropoff_cells) == 2 for worker in simulation.workers)
    assert simulation.workers[0].walk_cells == [{"col": 1, "row": 22}, {"col": 2, "row": 22}]
    assert simulation.workers[0].pickup_cells == [{"col": 1, "row": 23}, {"col": 2, "row": 23}]
    assert simulation.workers[0].dropoff_cells == [{"col": 1, "row": 21}, {"col": 2, "row": 21}]
    assert all(station.assigned_worker_id for station in simulation.stations)


def test_manual_exception_routes_package_to_exception_queue() -> None:
    station = simulation._station("pack")
    worker = simulation._station_worker(station)
    package = simulation._new_package("A", "PACK_QUEUE", inventory_state="picked")
    package.order_id = simulation._new_order("A").id

    raised = simulation._maybe_raise_manual_exception(station, worker, package, force=True)

    assert raised is True
    assert package.id in simulation.exception_queue
    assert package.inventory_state == "awaiting_inspection"
    assert simulation.orders[package.order_id].status == "exception"


def test_exception_station_returns_package_to_flow() -> None:
    package = simulation._new_package("B", "EXCEPTION_QUEUE", inventory_state="awaiting_inspection")
    package.exception_return_queue = "pack"
    simulation._enqueue_package(simulation.exception_queue, package.id)

    simulation._resolve_exception_package(package)

    assert package.id not in simulation.exception_queue
    assert package.id in simulation.pack_queue
    assert package.inventory_state == "picked"


def test_worker_on_target_cell_blocks_robot_motion() -> None:
    robot = simulation.robots[0]
    blocker = simulation.workers[0]
    robot.cell = {"col": 1, "row": 25}
    robot.path = [dict(robot.cell), {"col": 1, "row": 26}]
    robot.planned_path = list(robot.path)
    robot.move_timer = simulation._ticks_per_cell_for_robot(robot) - 1
    blocker.cell = {"col": 1, "row": 26}

    simulation._advance_robots()

    assert robot.cell == {"col": 1, "row": 25}


def test_pathfinding_prefers_fewer_turns_when_distance_is_similar() -> None:
    grid = [[True for _ in range(8)] for _ in range(8)]
    path = a_star({"col": 0, "row": 0}, {"col": 5, "row": 3}, grid)

    directions = []
    for current, nxt in zip(path, path[1:]):
        step = (nxt["col"] - current["col"], nxt["row"] - current["row"])
        if step != (0, 0):
            directions.append(step)

    turns = sum(1 for previous, current in zip(directions, directions[1:]) if previous != current)
    assert turns <= 1
    assert all(abs(dc) + abs(dr) <= 1 for dc, dr in directions)


def test_pathfinding_prefers_brief_wait_over_longer_detour() -> None:
    grid = [[True for _ in range(3)] for _ in range(2)]
    constraints = [Constraint(robot_id=0, t=1, col=1, row=0)]

    path = a_star(
        {"col": 0, "row": 0},
        {"col": 2, "row": 0},
        grid,
        constraints=constraints,
        robot_id=0,
    )

    assert path == [
        {"col": 0, "row": 0},
        {"col": 0, "row": 0},
        {"col": 1, "row": 0},
        {"col": 2, "row": 0},
    ]


def test_pathfinding_respects_one_way_aisle_policy() -> None:
    grid = [[True for _ in range(4)] for _ in range(2)]
    path = a_star(
        {"col": 3, "row": 0},
        {"col": 0, "row": 0},
        grid,
        one_way_aisles=[{"row": 0, "colStart": 0, "colEnd": 3, "direction": "east"}],
    )

    for current, nxt in zip(path, path[1:]):
        assert not (current["row"] == 0 and nxt["row"] == 0 and nxt["col"] < current["col"])


def test_dynamic_congestion_cost_prefers_cooler_route() -> None:
    grid = [[True for _ in range(5)] for _ in range(3)]
    path = a_star(
        {"col": 0, "row": 1},
        {"col": 4, "row": 1},
        grid,
        cell_cost_fn=lambda _current, nxt, _t: 10 if nxt["row"] == 1 and 1 <= nxt["col"] <= 3 else 0,
    )

    assert any(cell["row"] != 1 for cell in path[1:-1])


def test_prioritized_plan_prevents_head_on_swaps() -> None:
    navigability = [[True] * 10 for _ in range(5)]
    active = [
        {"id": 0, "cell": {"col": 0, "row": 2}, "taskType": "RETRIEVE"},
        {"id": 1, "cell": {"col": 8, "row": 2}, "taskType": "RETRIEVE"},
    ]
    goals = {
        0: {"col": 8, "row": 2},
        1: {"col": 0, "row": 2},
    }

    planned, _, _ = prioritized_plan(active, goals, navigability)
    path0 = planned[0]
    path1 = planned[1]

    max_t = max(len(path0), len(path1))
    for t in range(1, max_t):
        p0_prev = path0[min(t - 1, len(path0) - 1)]
        p0_curr = path0[min(t, len(path0) - 1)]
        p1_prev = path1[min(t - 1, len(path1) - 1)]
        p1_curr = path1[min(t, len(path1) - 1)]

        assert p0_curr != p1_curr
        assert not (p0_prev == p1_curr and p1_prev == p0_curr and p0_prev != p0_curr)


def test_rolling_horizon_planner_preserves_swap_safety_contract() -> None:
    navigability = [[True] * 10 for _ in range(5)]
    planner = RollingHorizonPlanner(PlannerConfig(planning_window=40, commit_horizon=8))
    try:
        request = PlanPathsRequest(
            active=[
                {"id": 0, "cell": {"col": 0, "row": 2}, "taskType": "RETRIEVE"},
                {"id": 1, "cell": {"col": 8, "row": 2}, "taskType": "RETRIEVE"},
            ],
            goals={
                0: {"col": 8, "row": 2},
                1: {"col": 0, "row": 2},
            },
            fixed_paths={},
            preferred_paths={},
            environment=PlannerEnvironment(
                navigability=navigability,
                one_way_aisles=[],
                choke_points=set(),
                buffered_cells=set(),
            ),
            traffic=PlannerTrafficState(),
        )

        result = planner.plan_paths(request)
        path0 = result.paths[0]
        path1 = result.paths[1]

        max_t = max(len(path0), len(path1))
        for t in range(1, max_t):
            p0_prev = path0[min(t - 1, len(path0) - 1)]
            p0_curr = path0[min(t, len(path0) - 1)]
            p1_prev = path1[min(t - 1, len(path1) - 1)]
            p1_curr = path1[min(t, len(path1) - 1)]

            assert p0_curr != p1_curr
            assert not (p0_prev == p1_curr and p1_prev == p0_curr and p0_prev != p0_curr)
        assert result.committed_paths[0] == path0[:9]
    finally:
        planner.close()


def test_frame_progression_never_places_two_robots_on_same_cell() -> None:
    for _ in range(24):
        simulation.step(5)
        occupied = {(robot.cell["col"], robot.cell["row"]) for robot in simulation.robots}
        assert len(occupied) == len(simulation.robots)


def test_layout_initializes_twelve_unique_robot_home_cells() -> None:
    home_cells = {(robot.home_cell["col"], robot.home_cell["row"]) for robot in simulation.robots}

    assert len(simulation.robots) == 12
    assert len(home_cells) == 12
    assert home_cells == {
        (12, 26), (12, 25), (12, 24), (12, 23),
        (15, 26), (15, 25), (15, 24), (15, 23),
        (18, 26), (18, 25), (18, 24), (18, 23),
    }


def test_layout_marks_outbound_and_support_hotspots_as_chokepoints() -> None:
    warehouse = build_warehouse()
    choke_points = {(cell["col"], cell["row"]) for cell in warehouse["chokePoints"]}

    assert (34, 0) in choke_points
    assert (34, 18) in choke_points
    assert (34, 21) in choke_points
    assert (33, 13) in choke_points
    assert (12, 25) in choke_points
    assert (23, 25) in choke_points


def test_ready_chain_moves_commit_together_without_false_blocking() -> None:
    simulation.reset()
    first, second = simulation.robots[:2]

    first.cell = {"col": 16, "row": 7}
    second.cell = {"col": 17, "row": 7}
    first.path = [dict(first.cell), {"col": 17, "row": 7}]
    second.path = [dict(second.cell), {"col": 18, "row": 7}]
    first.planned_path = list(first.path)
    second.planned_path = list(second.path)
    first.move_timer = TICKS_PER_CELL - 1
    second.move_timer = TICKS_PER_CELL - 1

    simulation._advance_robots()

    assert first.cell == {"col": 17, "row": 7}
    assert second.cell == {"col": 18, "row": 7}
    assert first.move_timer == 0
    assert second.move_timer == 0


def test_robot_motion_priority_rank_follows_conflict_rule_order() -> None:
    simulation.reset()
    carrying, outbound, inbound, charging = simulation.robots[:4]

    carrying.carrying_package_id = "PKG-CARRY"

    outbound_task = TaskRecord(id="TASK-OUT", type="RETRIEVE", item_type="A", package_id="PKG-OUT")
    inbound_task = TaskRecord(id="TASK-IN", type="STORE", item_type="B", package_id="PKG-IN")
    simulation.tasks.extend([outbound_task, inbound_task])
    outbound.task_id = outbound_task.id
    outbound.state = "TO_PICKUP"
    inbound.task_id = inbound_task.id
    inbound.state = "TO_PICKUP"
    charging.state = "TO_CHARGE"

    ranks = {
        carrying.id: simulation._robot_motion_priority_rank(carrying),
        outbound.id: simulation._robot_motion_priority_rank(outbound),
        inbound.id: simulation._robot_motion_priority_rank(inbound),
        charging.id: simulation._robot_motion_priority_rank(charging),
    }

    assert ranks[carrying.id] < ranks[outbound.id] < ranks[inbound.id] < ranks[charging.id]


def test_same_cell_conflict_gives_priority_to_robot_carrying_package() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 15, "row": 17}
    low.cell = {"col": 17, "row": 17}
    high.path = [dict(high.cell), {"col": 16, "row": 17}]
    low.path = [dict(low.cell), {"col": 16, "row": 17}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 16, "row": 17}
    assert low.cell == {"col": 17, "row": 17}
    assert low.blocked_ticks >= 1


def test_chokepoint_same_cell_conflict_assigns_refuge_path_to_loser() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 11, "row": 25}
    low.cell = {"col": 13, "row": 25}
    high.path = [dict(high.cell), {"col": 12, "row": 25}]
    low.path = [dict(low.cell), {"col": 12, "row": 25}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 12, "row": 25}
    assert low.cell == {"col": 13, "row": 25}
    assert low.blocked_ticks >= 1
    assert low.last_blockage_reason == "yielding from choke point"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 12, "row": 25}
    assert (low.path[-1]["col"], low.path[-1]["row"]) not in simulation._choke_points()


def test_chokepoint_head_on_swap_assigns_backout_path_to_lower_priority_robot() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 11, "row": 25}
    low.cell = {"col": 12, "row": 25}
    high.path = [dict(high.cell), {"col": 12, "row": 25}]
    low.path = [dict(low.cell), {"col": 11, "row": 25}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 11, "row": 25}
    assert low.cell == {"col": 12, "row": 25}
    assert high.blocked_ticks >= 1
    assert low.blocked_ticks >= 1
    assert high.last_blockage_reason == "stuck in aisle"
    assert low.last_blockage_reason == "yielding from choke point"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 11, "row": 25}
    assert (low.path[-1]["col"], low.path[-1]["row"]) not in simulation._choke_points()


def test_non_chokepoint_head_on_deadlock_assigns_recovery_path_to_lower_priority_robot() -> None:
    simulation.reset()
    high, low = simulation.robots[:2]

    high.cell = {"col": 20, "row": 9}
    low.cell = {"col": 21, "row": 9}
    high.path = [dict(high.cell), {"col": 21, "row": 9}]
    low.path = [dict(low.cell), {"col": 20, "row": 9}]
    high.planned_path = list(high.path)
    low.planned_path = list(low.path)
    high.carrying_package_id = "PKG-HIGH"
    high.state = "TO_DROPOFF"
    low.state = "TO_CHARGE"
    high.move_timer = simulation._ticks_per_cell_for_robot(high) - 1
    low.move_timer = simulation._ticks_per_cell_for_robot(low) - 1

    simulation._advance_robots()

    assert high.cell == {"col": 20, "row": 9}
    assert low.cell == {"col": 21, "row": 9}
    assert high.blocked_ticks >= 1
    assert low.blocked_ticks >= 1
    assert high.last_blockage_reason == "stuck in aisle"
    assert low.last_blockage_reason == "deadlock recovery"
    assert len(low.path) > 1
    assert low.path[-1] != {"col": 20, "row": 9}
    assert (low.path[-1]["col"], low.path[-1]["row"]) != (21, 9)


def test_deadlock_recovery_prefers_robot_with_more_deadline_slack() -> None:
    simulation.reset()
    urgent, slack = simulation.robots[:2]

    urgent.cell = {"col": 20, "row": 9}
    slack.cell = {"col": 21, "row": 9}
    urgent.path = [dict(urgent.cell), {"col": 21, "row": 9}]
    slack.path = [dict(slack.cell), {"col": 20, "row": 9}]
    urgent.planned_path = list(urgent.path)
    slack.planned_path = list(slack.path)
    urgent.state = "TO_PICKUP"
    slack.state = "TO_PICKUP"
    urgent.task_id = "task_urgent_deadlock"
    slack.task_id = "task_slack_deadlock"
    urgent.current_task_deadline_tick = simulation.current_tick + 5
    slack.current_task_deadline_tick = simulation.current_tick + 50
    urgent.move_timer = simulation._ticks_per_cell_for_robot(urgent) - 1
    slack.move_timer = simulation._ticks_per_cell_for_robot(slack) - 1

    simulation._advance_robots()

    assert urgent.last_blockage_reason == "stuck in aisle"
    assert slack.last_blockage_reason == "deadlock recovery"
    assert len(slack.path) > 1
    assert slack.path[-1] != {"col": 20, "row": 9}


def test_wait_cycle_detection_finds_multi_robot_cycle() -> None:
    simulation.reset()

    cycles = simulation._wait_cycles({1: 2, 2: 3, 3: 1, 4: 5})

    normalized = {tuple(sorted(cycle)) for cycle in cycles}
    assert normalized == {(1, 2, 3)}


def test_deadlock_recovery_prevents_traffic_induced_stuck_under_repeated_head_on_conflict() -> None:
    simulation.reset()
    lead, yield_robot = simulation.robots[:2]

    lead.cell = {"col": 20, "row": 9}
    yield_robot.cell = {"col": 21, "row": 9}
    lead.path = [dict(lead.cell), {"col": 21, "row": 9}]
    yield_robot.path = [dict(yield_robot.cell), {"col": 20, "row": 9}]
    lead.planned_path = list(lead.path)
    yield_robot.planned_path = list(yield_robot.path)
    lead.carrying_package_id = "PKG-LEAD"
    lead.state = "TO_DROPOFF"
    yield_robot.state = "TO_CHARGE"
    lead.move_timer = simulation._ticks_per_cell_for_robot(lead) - 1
    yield_robot.move_timer = simulation._ticks_per_cell_for_robot(yield_robot) - 1

    lead_trace = []
    yield_trace = []
    for tick in range(STUCK_THRESHOLD_TICKS - 1):
        simulation.current_tick = tick + 1
        simulation._advance_robots()
        lead_trace.append((dict(lead.cell), lead.health_status, lead.last_blockage_reason))
        yield_trace.append((dict(yield_robot.cell), yield_robot.health_status, yield_robot.last_blockage_reason))

    assert lead.health_status != "stuck"
    assert yield_robot.health_status != "stuck"
    assert lead.state != "OFFLINE"
    assert yield_robot.state != "OFFLINE"
    assert any(reason == "deadlock recovery" for _, _, reason in yield_trace)
    assert any(cell != {"col": 21, "row": 9} for cell, _, _ in yield_trace)
    assert any(cell == {"col": 21, "row": 9} for cell, _, _ in lead_trace)


def test_lower_priority_robot_cannot_enter_future_reserved_right_wall_choke_cell() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 33, "row": 18}
    owner.path = [
        dict(owner.cell),
        {"col": 34, "row": 18},
        {"col": 34, "row": 19},
        {"col": 34, "row": 20},
    ]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-OWNER"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 33, "row": 19}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 19}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 34, "row": 18}
    assert intruder.cell == {"col": 33, "row": 19}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 34, "row": 19}
    assert (intruder.path[-1]["col"], intruder.path[-1]["row"]) not in simulation._choke_points()


def test_lower_priority_robot_cannot_enter_owned_right_wall_segment_at_boundary() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 34, "row": 18}
    owner.path = [dict(owner.cell), {"col": 34, "row": 19}, {"col": 34, "row": 20}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-OWNER-SEG"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 33, "row": 22}
    intruder.path = [dict(intruder.cell), {"col": 34, "row": 22}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 34, "row": 19}
    assert intruder.cell == {"col": 33, "row": 22}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 34, "row": 22}


def test_lower_priority_robot_cannot_enter_owned_support_segment_at_boundary() -> None:
    simulation.reset()
    owner, intruder = simulation.robots[:2]

    owner.cell = {"col": 12, "row": 25}
    owner.path = [dict(owner.cell), {"col": 13, "row": 25}, {"col": 14, "row": 25}]
    owner.planned_path = list(owner.path)
    owner.carrying_package_id = "PKG-SUPPORT-OWNER"
    owner.state = "TO_DROPOFF"

    intruder.cell = {"col": 12, "row": 24}
    intruder.path = [dict(intruder.cell), {"col": 12, "row": 25}]
    intruder.planned_path = list(intruder.path)
    intruder.state = "TO_CHARGE"

    owner.move_timer = simulation._ticks_per_cell_for_robot(owner) - 1
    intruder.move_timer = simulation._ticks_per_cell_for_robot(intruder) - 1

    simulation._advance_robots()

    assert owner.cell == {"col": 13, "row": 25}
    assert intruder.cell == {"col": 12, "row": 24}
    assert intruder.blocked_ticks >= 1
    assert intruder.last_blockage_reason == "yielding from choke point"
    assert len(intruder.path) > 1
    assert intruder.path[-1] != {"col": 12, "row": 25}


def test_robot_must_reach_pickup_cell_before_picking() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    robot = simulation.robots[0]
    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)
    simulation._generate_retrieve_tasks()
    task = next(task for task in simulation.tasks if task.order_id == order.id)

    task.pickup_cell = {"col": 3, "row": 14}
    task.deposit_cell = {"col": 4, "row": 8}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    simulation._robot_tick(robot)

    assert robot.state == "TO_PICKUP"
    assert robot.action_timer == 0
    assert task.package_id in simulation.packages
    assert robot.carrying_package_id == ""


def test_shared_truck_dock_queue_positions_map_across_bottom_bays() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    delivery_cell = simulation._truck_delivery_cell_for_package(package_id)
    assert delivery_cell is not None
    assert delivery_cell["row"] == 23

    first_shipping = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    second_shipping = simulation._new_package("B", "OUTBOUND_PLACEMENT", inventory_state="picked")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = first_shipping.id
    simulation.outbound_placement_slots[0] = second_shipping.id
    pickup_cell = simulation._truck_pickup_cell_for_package(first_shipping.id)
    assert pickup_cell is not None
    assert pickup_cell["row"] == 21


def test_inbound_worker_unloads_to_straight_conveyor_and_labels_package() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    entry_index = simulation._inbound_conveyor_entry_index_for_package(package_id)
    assert entry_index is not None
    for _ in range(DOCK_WORKER_PICK_TICKS + DOCK_WORKER_TURN_TICKS + DOCK_WORKER_PLACE_TICKS + 2):
        simulation._advance_inbound_flow()
        if package_id not in simulation.inbound_queue and simulation.straight_conveyor_slots[entry_index] == package_id:
            break
    package = simulation.packages[package_id]

    assert package_id not in simulation.inbound_queue
    assert simulation.straight_conveyor_slots[entry_index] == package_id
    assert package.location == "STRAIGHT_CONVEYOR"
    assert package.labeled is False
    assert package.scanned is False


def test_inbound_unload_uses_worker_mapped_conveyor_entry_cells() -> None:
    simulation.reset()
    first_package_id = simulation.inbound_queue[0]
    second_package_id = simulation.inbound_queue[1]

    assert simulation._truck_delivery_cell_for_package(first_package_id) == {"col": 1, "row": 23}
    assert simulation._truck_delivery_cell_for_package(second_package_id) == {"col": 2, "row": 23}
    assert simulation._inbound_conveyor_entry_index_for_package(first_package_id) == 2
    assert simulation._inbound_conveyor_entry_index_for_package(second_package_id) == 3


def test_straight_conveyor_scans_before_loop_injection() -> None:
    simulation.reset()
    package_id = simulation.inbound_queue[0]
    simulation.inbound_queue[:] = [package_id]
    for _ in range(len(simulation.straight_conveyor_slots) * CONVEYOR_TICKS_PER_CELL):
        simulation._advance_inbound_flow()
        if simulation.packages[package_id].scanned:
            break
    package = simulation.packages[package_id]

    assert package.scanned is True
    assert package.location == "STRAIGHT_CONVEYOR"
    assert package.labeled is True
    assert simulation.straight_conveyor_slots[0] == package_id


def test_worker_snapshot_exposes_owned_walk_pick_and_drop_bands() -> None:
    simulation.reset()

    snapshot = simulation.frame_snapshot()
    worker = next(entry for entry in snapshot["workers"] if entry["id"] == "worker-recv-1a")

    assert worker["walkCells"] == [{"col": 1, "row": 22}, {"col": 2, "row": 22}]
    assert worker["pickupCells"] == [{"col": 1, "row": 23}, {"col": 2, "row": 23}]
    assert worker["dropoffCells"] == [{"col": 1, "row": 21}, {"col": 2, "row": 21}]
    assert worker["currentAction"] == "idle"
    assert worker["pixelPos"] == simulation._cell_to_pixel({"col": 1, "row": 22})


def test_loop_waits_when_injection_cell_is_blocked() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    blocker = simulation._new_package("B", "LOOP_CONVEYOR")
    candidate = simulation._new_package("A", "STRAIGHT_CONVEYOR")
    simulation.loop_conveyor_slots[simulation.loop_injection_watch_indices[0]] = blocker.id
    simulation.straight_conveyor_slots[0] = candidate.id

    simulation._advance_straight_conveyor()

    assert simulation.straight_conveyor_slots[0] == candidate.id
    assert simulation.loop_conveyor_slots[simulation.loop_injection_watch_indices[0]] == blocker.id


def test_loop_package_drops_into_selected_generic_bin() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    package = simulation._new_package("A", "LOOP_CONVEYOR")
    target_bin = next(bin_def for bin_def in simulation.warehouse["bins"] if bin_def["id"] == "BIN-1")
    simulation.loop_conveyor_slots[simulation.bin_loop_index[target_bin["id"]]] = package.id

    simulation._advance_loop_conveyor()

    assert simulation.bin_queues[target_bin["id"]] == [package.id]
    assert simulation.packages[package.id].location == "BIN"
    assert simulation.packages[package.id].bin_id == target_bin["id"]
    assert simulation.packages[package.id].inventory_state == "staged"
    assert package.id in simulation.stow_ready_queue


def test_bin_drop_into_multiple_bins_creates_store_tasks_for_available_robots() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.inbound_queue.clear()
    simulation.stow_ready_queue.clear()
    simulation.loop_conveyor_slots = [""] * len(simulation.loop_conveyor_slots)

    target_bins = ["BIN-1", "BIN-2", "BIN-3"]
    for item_type, bin_id in zip(["A", "B", "C"], target_bins):
        package = simulation._new_package(item_type, "LOOP_CONVEYOR")
        simulation.loop_conveyor_slots[simulation.bin_loop_index[bin_id]] = package.id

    simulation._advance_loop_conveyor()
    simulation._evacuate_idle_hotspot_robots()

    store_tasks = [task for task in simulation.tasks if task.type == "STORE"]
    task_packages = {task.package_id for task in store_tasks}
    expected_packages = {simulation.bin_queues[bin_id][0] for bin_id in target_bins}

    assert expected_packages.issubset(set(simulation.stow_ready_queue))
    assert expected_packages.issubset(task_packages)


def test_loop_recirculates_when_all_bins_are_full() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    package = simulation._new_package("B", "LOOP_CONVEYOR")
    start_index = 0
    simulation.loop_conveyor_slots[start_index] = package.id

    simulation._advance_loop_conveyor()

    assert package.id not in {pkg_id for queue in simulation.bin_queues.values() for pkg_id in queue}
    assert package.id in simulation.loop_conveyor_slots
    assert simulation.packages[package.id].location == "LOOP_CONVEYOR"


def test_conveyor_motion_advances_once_per_configured_interval() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    package = simulation._new_package("A", "STRAIGHT_CONVEYOR")
    simulation.straight_conveyor_slots[-1] = package.id

    simulation.step(1)

    assert simulation.straight_conveyor_slots[-2] == package.id

    simulation.step(INBOUND_CONVEYOR_TICKS_PER_CELL - 1)

    assert simulation.straight_conveyor_slots[-2] == package.id

    simulation.step(1)

    assert simulation.straight_conveyor_slots[-3] == package.id
    assert simulation.packages[package.id].location == "STRAIGHT_CONVEYOR"


def test_busy_outbound_worker_allows_package_to_continue_downstream() -> None:
    simulation.reset()

    worker_m = next(worker for worker in simulation.workers if worker.id == "worker-ship-2a")
    worker_t = next(worker for worker in simulation.workers if worker.id == "worker-ship-1b")
    held = simulation._new_package("E", "SHIPPING_WORKER", inventory_state="packed")
    worker_m.current_package_id = held.id
    worker_m.current_work_id = held.id
    worker_m.current_action = "move_to_dropoff_cell"
    worker_m.target_cell = {"col": 31, "row": 23}
    worker_m.action_from_cell = {"col": 32, "row": 22}
    worker_m.action_total_ticks = 4
    worker_m.action_remaining_ticks = 2
    worker_m.handoff_cell = {"col": 31, "row": 23}
    worker_m.state = "working"

    package = simulation._new_package("D", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.target_dock_id = "SHIP-1"
    package.target_worker_id = "worker-ship-1b"
    package.target_dock_cell = {"col": 28, "row": 23}
    first_index = simulation._outbound_conveyor_index_for_cell({"col": 32, "row": 21})
    second_index = simulation._outbound_conveyor_index_for_cell({"col": 29, "row": 21})
    assert first_index is not None and second_index is not None
    simulation.outbound_conveyor_slots[first_index] = package.id
    simulation.outbound_conveyor_cooldown = 1

    simulation._advance_outbound_flow()
    assert simulation.outbound_conveyor_slots[first_index] == package.id
    assert worker_m.current_work_id == held.id

    for _ in range((second_index - first_index) + 4):
        simulation.outbound_conveyor_cooldown = 0
        simulation._advance_outbound_flow()
        if simulation.outbound_conveyor_slots[second_index] == package.id:
            break
    assert simulation.outbound_conveyor_slots[second_index] == package.id

    for _ in range(
        DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PICK_TICKS
        + DOCK_WORKER_TURN_TICKS
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PLACE_TICKS
        + DOCK_WORKER_TURN_TICKS
        + 6
    ):
        simulation._advance_outbound_flow()
        if package.id not in simulation.packages:
            break

    assert package.id not in simulation.packages
    assert worker_t.current_package_id == ""


def test_ship2_worker_cannot_take_package_targeted_to_ship1() -> None:
    simulation.reset()

    worker_q = next(worker for worker in simulation.workers if worker.id == "worker-ship-2b")
    package = simulation._new_package("H", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.target_dock_id = "SHIP-1"
    package.target_worker_id = "worker-ship-1a"
    package.target_dock_cell = {"col": 26, "row": 23}

    q_pickup_index = simulation._outbound_conveyor_index_for_cell({"col": 34, "row": 21})
    j_pickup_index = simulation._outbound_conveyor_index_for_cell({"col": 26, "row": 21})
    assert q_pickup_index is not None and j_pickup_index is not None
    simulation.outbound_conveyor_slots[q_pickup_index] = package.id
    simulation.outbound_conveyor_cooldown = 1

    simulation._advance_outbound_flow()
    assert simulation.outbound_conveyor_slots[q_pickup_index] == package.id
    assert worker_q.current_work_id == ""

    for _ in range(
        abs(q_pickup_index - j_pickup_index)
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PICK_TICKS
        + DOCK_WORKER_TURN_TICKS
        + DOCK_WORKER_MOVE_TICKS
        + DOCK_WORKER_PLACE_TICKS
        + DOCK_WORKER_TURN_TICKS
        + 8
    ):
        simulation.outbound_conveyor_cooldown = 0
        simulation._advance_outbound_flow()
        if package.id not in simulation.packages:
            break

    assert package.id not in simulation.packages


def test_outbound_line_targets_refresh_to_active_pickup_dock_and_worker() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package.order_id = "ord_custom"
    simulation.outbound_conveyor_slots[0] = package.id

    order = simulation._new_order("A")
    order.id = "ord_custom"
    order.line_items[0].target_dock_id = "SHIP-2"
    order.line_items[0].target_dock_cell = {"col": 33, "row": 23}
    order.line_items[0].target_worker_id = "worker-ship-2b"
    simulation.orders[order.id] = order
    simulation.outbound_queue.append(order)

    simulation._refresh_outbound_line_targets()

    line = order.line_items[0]
    assert line.target_dock_id == "SHIP-1"
    assert line.target_dock_cell == {"col": 26, "row": 23}
    assert line.target_worker_id == "worker-ship-1a"
    assert package.target_dock_id == "SHIP-1"
    assert package.target_dock_cell == {"col": 26, "row": 23}
    assert package.target_worker_id == "worker-ship-1a"


def test_store_tasks_pick_from_bin_front_and_bin_compacts_after_pickup() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    front = simulation._new_package("A", "BIN", inventory_state="staged")
    mid = simulation._new_package("A", "BIN", inventory_state="staged")
    rear = simulation._new_package("A", "BIN", inventory_state="staged")
    for package in (front, mid, rear):
        package.bin_id = "BIN-15"
    simulation.bin_queues["BIN-15"] = [front.id, mid.id, rear.id]
    simulation.stow_ready_queue.extend([front.id, mid.id, rear.id])

    simulation._generate_store_tasks()

    task = next(task for task in simulation.tasks if task.type == "STORE" and task.package_id == front.id)
    assert task.pickup_options == [{"col": 7, "row": 14}]
    assert all(other.package_id != mid.id for other in simulation.tasks if other.type == "STORE")
    assert all(other.package_id != rear.id for other in simulation.tasks if other.type == "STORE")

    robot = simulation.robots[0]
    task.pickup_cell = {"col": 7, "row": 14}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id

    simulation._claim_package(robot, task)

    assert simulation.bin_queues["BIN-15"] == [mid.id, rear.id]
    assert front.id not in simulation.stow_ready_queue

    simulation.tasks.clear()
    robot.task_id = ""
    simulation._generate_store_tasks()
    next_task = next(task for task in simulation.tasks if task.type == "STORE")
    assert next_task.package_id == mid.id
    assert next_task.pickup_options == [{"col": 7, "row": 14}]


def test_store_pickup_confirms_scan_before_storage() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.bin_queues["BIN-1"] = [package.id]
    simulation.stow_ready_queue.append(package.id)
    simulation._generate_store_tasks()

    task = next(task for task in simulation.tasks if task.type == "STORE" and task.package_id == package.id)
    robot = simulation.robots[0]
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id

    simulation._claim_package(robot, task)

    assert package.pickup_confirmed is True
    assert package.location == "ROBOT"
    assert any("confirmed pickup scan" in event["message"] for event in simulation.event_log)


def test_dashboard_snapshot_exposes_queryable_stored_package_location() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("B", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.bin_queues["BIN-1"] = [package.id]
    simulation.stow_ready_queue.append(package.id)
    simulation._generate_store_tasks()

    task = next(task for task in simulation.tasks if task.type == "STORE" and task.package_id == package.id)
    robot = simulation.robots[0]
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id

    simulation._claim_package(robot, task)
    simulation._complete_task(robot, task)

    payload = simulation.dashboard_snapshot()
    package_location = payload["packageLocations"][package.id]

    assert package_location["inventoryState"] == "stored"
    assert package_location["location"] == "SLOT"
    assert package_location["slotId"] == task.target_slot_id
    assert package_location["rackId"] == task.target_rack_id
    assert package_location["binId"] == ""
    assert package_location["pickupConfirmed"] is True


def test_persistent_saturation_holds_packages_at_dock() -> None:
    simulation.reset()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    held_package_id = simulation.inbound_queue[0]
    for _ in range(simulation.persistent_inbound_hold_threshold):
        simulation._update_inbound_saturation_state()

    simulation._unload_inbound_package_to_conveyor()

    assert simulation.persistent_inbound_hold is True
    assert held_package_id in simulation.inbound_queue
    assert held_package_id not in simulation.straight_conveyor_slots


def test_persistent_saturation_hold_clears_after_capacity_returns() -> None:
    simulation.reset()
    for bin_id, bin_def in simulation.bin_definitions.items():
        for _ in range(bin_def["capacity"]):
            filler = simulation._new_package("A", "BIN")
            filler.bin_id = bin_id
            simulation.bin_queues[bin_id].append(filler.id)

    for _ in range(simulation.persistent_inbound_hold_threshold):
        simulation._update_inbound_saturation_state()

    assert simulation.persistent_inbound_hold is True

    freed_bin = "BIN-1"
    freed_package_id = simulation.bin_queues[freed_bin].pop()
    simulation.packages[freed_package_id].bin_id = ""
    simulation._update_inbound_saturation_state()

    assert simulation.persistent_inbound_hold is False
    assert simulation.inbound_saturation_ticks == 0


def test_dock_switches_mode_only_after_its_queue_clears() -> None:
    simulation.reset()
    simulation.inbound_queue[:] = [simulation.inbound_queue[0]]

    delivery_modes = simulation.frame_snapshot()["dockModes"]
    assert any(mode == "delivery" for mode in delivery_modes.values())

    simulation.inbound_queue.clear()
    wave = simulation.shipping_waves[0]
    wave.state = "active"
    wave.assigned_dock_id = "SHIP-1"
    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = package.id

    pickup_modes = simulation.frame_snapshot()["dockModes"]
    assert any(mode == "pickup" for mode in pickup_modes.values())


def test_dashboard_snapshot_ignores_stale_waiting_inbound_ids() -> None:
    simulation.reset()
    stale_package_id = simulation.inbound_queue[0]
    simulation.waiting_inbound.append(stale_package_id)
    simulation.packages.pop(stale_package_id, None)

    payload = simulation.dashboard_snapshot()

    assert all(entry["id"] != stale_package_id for entry in payload["waitingInbound"])


def test_dashboard_snapshot_exposes_phase2_inbound_flow_state() -> None:
    simulation.reset()
    simulation._advance_inbound_flow()

    payload = simulation.dashboard_snapshot()

    assert "inboundFlow" in payload
    assert "straightConveyor" in payload["inboundFlow"]
    assert "loopConveyor" in payload["inboundFlow"]
    assert len(payload["inboundFlow"]["bins"]) == 18


def test_dashboard_snapshot_exposes_bin_slot_occupancy_cells() -> None:
    simulation.reset()
    simulation.bin_queues["BIN-1"].clear()

    front = simulation._new_package("A", "BIN", inventory_state="staged")
    mid = simulation._new_package("B", "BIN", inventory_state="staged")
    rear = simulation._new_package("C", "BIN", inventory_state="staged")
    for package in (front, mid, rear):
        package.bin_id = "BIN-1"
    simulation.bin_queues["BIN-1"] = [front.id, mid.id, rear.id]

    payload = simulation.dashboard_snapshot()
    runtime_bin = next(entry for entry in payload["inboundFlow"]["bins"] if entry["id"] == "BIN-1")

    assert runtime_bin["queuePreview"] == [
        {"id": front.id, "itemType": "A"},
        {"id": mid.id, "itemType": "B"},
        {"id": rear.id, "itemType": "C"},
    ]
    assert runtime_bin["occupiedSlots"] == [
        {"id": front.id, "itemType": "A", "cell": {"col": 6, "row": 6}},
        {"id": mid.id, "itemType": "B", "cell": {"col": 5, "row": 6}},
        {"id": rear.id, "itemType": "C", "cell": {"col": 4, "row": 6}},
    ]


def test_outbound_demand_creates_structured_order_records() -> None:
    simulation.reset()
    simulation.outbound_backlog.clear()
    simulation.orders.clear()

    simulation._create_outbound_order()

    assert len(simulation.outbound_backlog) == 1
    order = simulation.outbound_backlog[0]
    assert order.id in simulation.orders
    assert order.status == "backlog"
    assert order.priority in {"normal", "rush"}
    assert order.sla_tick > simulation.current_tick
    assert len(order.line_items) == 1
    assert order.line_items[0].quantity == 1
    assert order.line_items[0].allocated_quantity == 0
    assert order.line_items[0].picked_quantity == 0


def test_inbound_truck_arrival_assigns_first_available_receiving_dock() -> None:
    simulation.reset()
    for truck in simulation.inbound_trucks:
        truck.state = "scheduled"
        truck.assigned_dock_id = ""
        truck.eta_tick = 1

    simulation.step(1)

    active_trucks = [truck for truck in simulation.inbound_trucks if truck.state in {"docked", "unloading"}]
    assert active_trucks
    assert active_trucks[0].assigned_dock_id in {"RECV-1", "RECV-2"}
    simulation._refresh_dock_modes()
    assert simulation.dock_modes[active_trucks[0].assigned_dock_id] == "delivery"
    assert all(
        simulation.packages[package_id].target_dock_id in {truck.assigned_dock_id for truck in active_trucks}
        for package_id in simulation.inbound_queue
    )


def test_shipping_wave_releases_backlog_orders_and_claims_shipping_dock() -> None:
    simulation.reset()
    wave = simulation.shipping_waves[0]
    wave.release_tick = 1

    simulation.step(1)

    assert wave.state == "active"
    assert wave.assigned_dock_id in {"SHIP-1", "SHIP-2"}
    released_orders = [simulation.orders[order_id] for order_id in wave.order_ids]
    assert released_orders
    assert all(order.status in {"queued", "allocated", "picking"} for order in released_orders)
    assert all(order.target_dock_id == wave.assigned_dock_id for order in released_orders)
    simulation._refresh_dock_modes()
    assert simulation.dock_modes[wave.assigned_dock_id] == "pickup"


def test_retrieve_tasks_use_outbound_conveyor_placement_band() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    order.wave_id = "WAVE-TEST"
    order.target_dock_id = "SHIP-1"
    for line in order.line_items:
        line.target_dock_id = "SHIP-1"
    simulation.outbound_queue.append(order)

    simulation._generate_retrieve_tasks()

    task = next(task for task in simulation.tasks if task.order_id == order.id)
    assert task.deposit_options[0] == {"col": 34, "row": 6}
    assert task.deposit_options[-1] == {"col": 34, "row": 22}
    package = simulation.packages[task.package_id]
    assert package.target_dock_id == "SHIP-1"
    assert package.target_worker_id == "worker-ship-1a"
    assert package.target_dock_cell == {"col": 26, "row": 23}


def test_outbound_retrieve_requests_are_limited_to_current_ship_dock_window() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:5]
    assert len(stored_items) == 5

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    simulation._generate_retrieve_tasks()

    requested_lines = [order.line_items[0] for order in orders]
    assert [line.target_worker_id for line in requested_lines[:2]] == [
        "worker-ship-1a",
        "worker-ship-1b",
    ]
    assert [line.target_dock_cell for line in requested_lines[:2]] == [
        {"col": 26, "row": 23},
        {"col": 28, "row": 23},
    ]
    assert all(line.target_worker_id == "" for line in requested_lines[2:])
    assert all(line.target_dock_cell is None for line in requested_lines[2:])
    assert {task.order_id for task in simulation.tasks if task.type == "RETRIEVE"} == {order.id for order in orders[:2]}
    assert requested_lines[0].request_state == "retrieving"
    assert requested_lines[1].request_state == "retrieving"
    assert requested_lines[2].request_state == "queued"

    requested_lines[0].shipped_quantity = requested_lines[0].quantity
    simulation._refresh_outbound_line_targets()

    assert requested_lines[2].target_worker_id == "worker-ship-1a"
    assert requested_lines[2].target_dock_cell == {"col": 26, "row": 23}
    assert requested_lines[2].request_state == "requested"
    assert requested_lines[3].target_worker_id == ""


def test_shipping_worker_claim_opens_next_request_slot_for_same_worker() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:3]
    assert len(stored_items) == 3

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    first_line, second_line, third_line = [order.line_items[0] for order in orders]
    assert first_line.target_worker_id == "worker-ship-1a"
    assert second_line.target_worker_id == "worker-ship-1b"
    assert third_line.target_worker_id == ""

    claimed_pkg = simulation._new_package(first_line.item_type, "OUTBOUND_CONVEYOR", inventory_state="picked")
    claimed_pkg.order_id = orders[0].id
    claimed_pkg.target_dock_id = "SHIP-1"
    claimed_pkg.target_worker_id = "worker-ship-1a"
    claimed_pkg.target_dock_cell = {"col": 26, "row": 23}
    claimed_pkg.request_state = "released_to_conveyor"
    worker = next(entry for entry in simulation.workers if entry.id == "worker-ship-1a")
    worker.current_work_id = claimed_pkg.id
    worker.current_action = "pick_package"

    simulation._refresh_outbound_line_targets()

    assert first_line.request_state == "claimed_by_worker"
    assert third_line.target_worker_id == "worker-ship-1a"
    assert third_line.target_dock_cell == {"col": 26, "row": 23}
    assert third_line.request_state == "requested"


def test_unrequested_staged_package_does_not_release_to_outbound_conveyor() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    simulation.outbound_placement_slots = [""] * len(simulation.outbound_placement_slots)
    simulation.outbound_conveyor_slots = [""] * len(simulation.outbound_conveyor_slots)

    stored_items = list(dict.fromkeys(
        slot["itemType"]
        for rack in simulation.primary_racks
        for slot in rack["slots"]
        if slot["packageId"]
    ))[:3]
    assert len(stored_items) == 3

    orders = []
    for item_type in stored_items:
        order = simulation._new_order(item_type)
        order.wave_id = "WAVE-TEST"
        order.target_dock_id = "SHIP-1"
        simulation.outbound_queue.append(order)
        orders.append(order)

    simulation._refresh_outbound_line_targets()
    future_line = orders[2].line_items[0]
    assert future_line.target_worker_id == ""

    staged_pkg = simulation._new_package(future_line.item_type, "OUTBOUND_PLACEMENT", inventory_state="picked")
    staged_pkg.order_id = orders[2].id
    staged_pkg.target_dock_id = "SHIP-1"
    staged_pkg.target_worker_id = "worker-ship-1a"
    staged_pkg.target_dock_cell = {"col": 26, "row": 23}
    staged_pkg.request_state = "staged_for_release"
    simulation.outbound_placement_slots[0] = staged_pkg.id

    simulation._inject_outbound_placement_band()

    assert simulation.outbound_placement_slots[0] == staged_pkg.id
    assert staged_pkg.id not in simulation.outbound_conveyor_slots


def test_control_summary_reports_outbound_sequencing_state() -> None:
    simulation.reset()

    payload = simulation.dashboard_snapshot()
    sequencing = payload["controlSummary"]["outboundSequencing"]

    assert sequencing["policy"] == "strict_jit_v1"
    assert "dockStates" in sequencing
    assert "lines" in sequencing


def test_dashboard_snapshot_exposes_phase4_outbound_flow_state() -> None:
    simulation.reset()
    package = simulation._new_package("A", "OUTBOUND_PLACEMENT", inventory_state="picked")
    simulation.outbound_placement_slots[0] = package.id

    payload = simulation.dashboard_snapshot()

    assert "outboundFlow" in payload
    assert payload["outboundFlow"]["placementBand"][0]["id"] == package.id
    assert payload["outboundFlow"]["placementBand"][0]["cell"] == {"col": 34, "row": 6}


def test_dashboard_snapshot_exposes_phase5_predictive_flow_control_state() -> None:
    simulation.reset()

    payload = simulation.dashboard_snapshot()
    predictive = payload["controlSummary"]["predictiveFlowControl"]

    assert predictive["serviceId"] == "predictive_flow_control_v1"
    assert predictive["nearTermForecastConfidence"] > predictive["shiftForecastConfidence"]
    assert predictive["currentCriticalChain"]
    assert "inputs" in predictive
    assert "pressures" in predictive
    assert "actions" in predictive


def test_order_status_and_inventory_state_progress_from_queue_to_shipped_via_outbound_conveyor() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation._generate_retrieve_tasks()

    task = next(task for task in simulation.tasks if task.order_id == order.id)
    package = simulation.packages[task.package_id]
    robot = simulation.robots[0]

    assert order.status == "allocated"
    assert package.inventory_state == "reserved"
    assert order.line_items[0].allocated_quantity == 1

    task.pickup_cell = dict(robot.cell)
    task.deposit_cell = {"col": 34, "row": 6}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    simulation._robot_tick(robot)
    assert order.status == "picking"

    simulation._claim_package(robot, task)
    assert package.inventory_state == "picked"

    simulation._complete_task(robot, task)
    assert package.location == "OUTBOUND_PLACEMENT"
    assert simulation.outbound_placement_slots[0] == package.id

    while package.id in simulation.packages and not package.checkout_scanned:
        simulation._advance_outbound_flow()

    assert package.checkout_scanned is True
    assert package.inventory_state == "packed"
    assert order.status == "ready_to_ship"

    while order.status != "shipped":
        simulation._advance_outbound_flow()

    assert order.shipped_at == simulation.current_tick
    assert order.id not in [entry.id for entry in simulation.outbound_queue]


def test_outbound_dock_blockage_propagates_backpressure() -> None:
    simulation.reset()
    package_end = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="packed")
    package_prev = simulation._new_package("B", "OUTBOUND_CONVEYOR", inventory_state="picked")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = package_end.id
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index - 1] = package_prev.id
    simulation.outbound_unload_cooldown = 2

    simulation._advance_outbound_flow()

    assert simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] == package_end.id
    assert simulation.outbound_conveyor_slots[simulation.outbound_handoff_index - 1] == package_prev.id


def test_checkout_scan_occurs_before_worker_dock_handoff() -> None:
    simulation.reset()
    package = simulation._new_package("A", "OUTBOUND_CONVEYOR", inventory_state="picked")
    order = simulation._new_order("A")
    package.order_id = order.id
    simulation.orders[order.id] = order
    simulation.outbound_queue.append(order)
    simulation.outbound_conveyor_slots[simulation.outbound_checkout_index] = package.id
    simulation.outbound_unload_cooldown = 1

    simulation._advance_outbound_flow()

    assert package.checkout_scanned is True
    assert package.inventory_state == "packed"
    assert package.id in simulation.packages


def test_predictive_flow_control_proactively_holds_inbound_when_bins_are_full() -> None:
    simulation.reset()
    simulation.inbound_queue.clear()
    simulation.straight_conveyor_slots = [""] * len(simulation.straight_conveyor_slots)
    simulation.loop_conveyor_slots = [""] * len(simulation.loop_conveyor_slots)
    package = simulation._new_package("A", "TRUCK_DELIVERY", inventory_state="received")
    simulation.inbound_queue.append(package.id)

    for bin_id, bin_def in simulation.bin_definitions.items():
        simulation.bin_queues[bin_id].clear()
        for _ in range(bin_def["capacity"]):
            bin_package = simulation._new_package("B", "BIN", inventory_state="staged")
            bin_package.bin_id = bin_id
            simulation.bin_queues[bin_id].append(bin_package.id)

    simulation.control_system.update_predictive_flow()
    simulation._unload_inbound_package_to_conveyor()

    assert simulation.controller_hold_inbound is True
    assert simulation.inbound_queue == [package.id]
    assert not any(simulation.straight_conveyor_slots)


def test_predictive_flow_control_delays_retrieval_when_outbound_side_is_jammed() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()
    for index in range(len(simulation.outbound_placement_slots)):
        package = simulation._new_package("A", "OUTBOUND_PLACEMENT", inventory_state="picked")
        simulation.outbound_placement_slots[index] = package.id
    handoff_package = simulation._new_package("B", "OUTBOUND_CONVEYOR", inventory_state="packed")
    simulation.outbound_conveyor_slots[simulation.outbound_handoff_index] = handoff_package.id
    simulation.outbound_unload_cooldown = 3

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation.control_system.update_predictive_flow()
    simulation._generate_retrieve_tasks()

    assert simulation.controller_delay_outbound_retrieval is True
    assert not any(task.type == "RETRIEVE" and task.order_id == order.id for task in simulation.tasks)
    assert simulation.dashboard_snapshot()["controlSummary"]["predictiveFlowControl"]["currentCriticalChain"] == "outbound_dock_handoff"


def test_predictive_flow_control_prioritizes_store_tasks_when_storage_backlog_is_high() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.waiting_outbound.clear()
    simulation.orders.clear()

    for robot in simulation.robots[1:]:
        robot.task_id = ""
        robot.state = "CHARGING"
        robot.battery_status = "charging"
    lead_robot = simulation.robots[0]
    lead_robot.task_id = ""
    lead_robot.state = "IDLE"

    first_bin_id = next(iter(simulation.bin_definitions))
    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = first_bin_id
    simulation.bin_queues[first_bin_id].clear()
    simulation.bin_queues[first_bin_id].append(package.id)
    simulation.stow_ready_queue = [package.id]

    for item_type in ("B", "C", "D"):
        waiting_package = simulation._new_package(item_type, "STOW_READY", inventory_state="staged")
        simulation.waiting_inbound.append(waiting_package.id)

    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)

    simulation.control_system.update_predictive_flow()
    simulation._generate_store_tasks()
    simulation._generate_retrieve_tasks()
    simulation._assign_pending_tasks()

    assert simulation.controller_prefer_store_tasks is True
    assigned_task = simulation._get_task(lead_robot.task_id)
    assert assigned_task is not None
    assert assigned_task.type == "STORE"


def test_dashboard_snapshot_reports_order_and_inventory_state_summaries() -> None:
    simulation.reset()
    simulation.outbound_queue.clear()
    simulation.orders.clear()

    queued = simulation._new_order("A")
    allocated = simulation._new_order("B")
    shipped = simulation._new_order("C")
    simulation.outbound_queue.append(queued)
    simulation.outbound_queue.append(allocated)
    simulation.orders[queued.id] = queued
    simulation.orders[allocated.id] = allocated
    simulation.orders[shipped.id] = shipped
    simulation._mark_order_allocated(allocated)
    simulation._mark_order_status(shipped.id, "shipped")

    payload = simulation.dashboard_snapshot()

    assert payload["ordersSummary"]["total"] == 3
    assert payload["ordersSummary"]["backlog"] == 0
    assert payload["ordersSummary"]["queued"] == 1
    assert payload["ordersSummary"]["allocated"] == 1
    assert payload["ordersSummary"]["shipped"] == 1
    assert payload["inventoryStateSummary"]["stored"] >= 1
    assert "stations" in payload
    assert "queueAges" in payload


def test_station_processing_and_queue_age_are_exposed_in_dashboard() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.inbound_queue.clear()
    simulation.staged_inbound.clear()
    simulation.stow_queue.clear()
    simulation.stow_ready_queue.clear()

    package = simulation._new_package("A", "STOW_QUEUE", inventory_state="staged")
    package.queue_entered_at = 0
    simulation.stow_queue.append(package.id)
    simulation.current_tick = 25
    simulation._process_stations()
    receiving_station = simulation._station("receiving")
    stow_station = simulation._station("stow")
    assert receiving_station.active_work_id == ""
    assert stow_station.active_work_id == package.id
    simulation._complete_station_work(stow_station)
    simulation.current_tick = 50

    payload = simulation.dashboard_snapshot()
    receiving = next(station for station in payload["stations"] if station["type"] == "receiving")
    stow = next(station for station in payload["stations"] if station["type"] == "stow")

    assert receiving["processedCount"] == 0
    assert stow["processedCount"] == 1
    assert payload["queueAges"]["stowReady"] >= 0.0
    assert payload["metrics"]["queueDepth"]["stowReady"] == 1
    assert package.id in simulation.stow_ready_queue


def test_dispatch_prefers_lower_congestion_dropoff_option() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 20, "row": 9}
    pickup = {"col": 20, "row": 9}
    hot_dropoff = {"col": 19, "row": 9}
    cool_dropoff = {"col": 21, "row": 9}
    simulation.traffic_heat[(19, 9)] = 8.0

    selected = simulation._select_assignment([robot], [pickup], [hot_dropoff, cool_dropoff], None)

    assert selected is not None
    _, _, chosen_dropoff = selected
    assert chosen_dropoff == cool_dropoff


def test_hotspot_choke_cells_carry_higher_congestion_cost_than_neutral_corridor_cells() -> None:
    simulation.reset()
    neutral_cost = simulation._cell_congestion_cost(
        {"col": 20, "row": 16},
        {"col": 20, "row": 16},
        0,
        zone_load={},
    )
    hotspot_cost = simulation._cell_congestion_cost(
        {"col": 33, "row": 18},
        {"col": 34, "row": 18},
        0,
        zone_load={},
    )
    support_cost = simulation._cell_congestion_cost(
        {"col": 12, "row": 24},
        {"col": 12, "row": 25},
        0,
        zone_load={},
    )

    assert hotspot_cost > neutral_cost
    assert support_cost > neutral_cost


def test_dispatch_capacity_counts_only_assigned_tasks() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.max_tasks_in_flight = 1
    for robot in simulation.robots[1:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    simulation._register_task(
        TaskRecord(
            id="task_pending_1",
            type="STORE",
            item_type="A",
            pickup_options=[{"col": 11, "row": 8}],
            deposit_options=[{"col": 12, "row": 8}],
            created_at=simulation.current_tick,
        )
    )
    simulation._register_task(
        TaskRecord(
            id="task_pending_2",
            type="STORE",
            item_type="B",
            pickup_options=[{"col": 11, "row": 10}],
            deposit_options=[{"col": 12, "row": 10}],
            created_at=simulation.current_tick,
        )
    )

    simulation._assign_pending_tasks()

    assert simulation._inflight_task_count() == 1
    assert sum(1 for task in simulation.tasks if task.status == "ASSIGNED") == 1
    assert simulation.robots[0].task_id in {"task_pending_1", "task_pending_2"}


def test_dispatch_reserves_store_capacity_under_mixed_backlog() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 2

    for robot in simulation.robots[2:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    simulation.waiting_inbound.extend(["PKG-WAIT-1", "PKG-WAIT-2", "PKG-WAIT-3"])
    # Do NOT add to waiting_outbound — in real flow, orders are removed from
    # waiting_outbound when RETRIEVE tasks are created, so the registered
    # RETRIEVE tasks below represent those orders already in-flight.

    simulation._register_task(
        TaskRecord(
            id="task_store_reserved",
            type="STORE",
            item_type="A",
            package_id="PKG-STORE-1",
            pickup_options=[{"col": 7, "row": 20}],
            deposit_options=[{"col": 8, "row": 20}],
            created_at=simulation.current_tick,
        )
    )
    for index in range(3):
        simulation._register_task(
            TaskRecord(
                id=f"task_retrieve_{index}",
                type="RETRIEVE",
                item_type="A",
                package_id=f"PKG-RET-{index}",
                pickup_options=[{"col": 29, "row": 8 + index}],
                deposit_options=[{"col": 34, "row": 8 + index}],
                created_at=simulation.current_tick + index,
            )
        )

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assigned_types = sorted(task.type for task in assigned)
    assert len(assigned) == 2
    assert assigned_types == ["RETRIEVE", "STORE"]


def test_dispatch_reserves_one_task_slot_under_multi_robot_charge_pressure() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 2

    healthy_robot = simulation.robots[0]
    healthy_robot.cell = {"col": 7, "row": 20}
    healthy_robot.path = [dict(healthy_robot.cell)]
    healthy_robot.planned_path = list(healthy_robot.path)

    for robot in simulation.robots[1:3]:
        robot.cell = {"col": 5, "row": 25}
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.battery_level = 21.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "low_battery"
        robot.health_fault = "low_battery"

    for robot in simulation.robots[3:]:
        robot.state = "CHARGING"
        robot.battery_status = "charging"

    for index in range(3):
        simulation._register_task(
            TaskRecord(
                id=f"task_store_charge_reserve_{index}",
                type="STORE",
                item_type="A",
                package_id=f"PKG-S-{index}",
                pickup_options=[{"col": 7, "row": 20}],
                deposit_options=[{"col": 8 + index, "row": 20}],
                created_at=simulation.current_tick + index,
            )
        )

    assert simulation._effective_task_assignment_capacity() == 1

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assert len(assigned) == 1
    assert healthy_robot.task_id == assigned[0].id


def test_aged_stow_backlog_raises_store_floor_under_inbound_pressure() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 3
    simulation.current_tick = 300

    for robot in simulation.robots[:3]:
        robot.cell = {"col": 7, "row": 20 + robot.id}
        robot.state = "IDLE"
        robot.task_id = ""
        robot.battery_level = 100.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "ok"
        robot.health_fault = ""
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)

    for robot in simulation.robots[3:]:
        robot.state = "CHARGING"
        robot.battery_level = 50.0
        robot.battery_status = "charging"
        robot.health_status = "charging"
        robot.health_fault = "charging"

    for index in range(5):
        package = simulation._new_package("A", "STOW_READY", inventory_state="staged")
        package.queue_entered_at = 0
        simulation.waiting_inbound.append(package.id)
        simulation._register_task(
            TaskRecord(
                id=f"task_store_aged_{index}",
                type="STORE",
                item_type="A",
                package_id=package.id,
                pickup_options=[{"col": 7, "row": 20 + (index % 3)}],
                deposit_options=[{"col": 9 + index, "row": 20}],
                created_at=simulation.current_tick + index,
            )
        )

    for index in range(3):
        simulation.waiting_outbound.append(simulation._new_order("A"))
        simulation._register_task(
            TaskRecord(
                id=f"task_retrieve_pressure_{index}",
                type="RETRIEVE",
                item_type="A",
                package_id=f"PKG-AGED-RET-{index}",
                pickup_options=[{"col": 28, "row": 8 + index}],
                deposit_options=[{"col": 34, "row": 8 + index}],
                created_at=simulation.current_tick + index,
            )
        )

    simulation.predictive_flow_control = {
        "pressures": {
            "storagePressure": 1.4,
            "outboundPressure": 0.8,
        }
    }

    assert simulation._effective_task_assignment_capacity() == 3

    floors = simulation._desired_dispatch_group_floors(simulation._effective_task_assignment_capacity())
    assert floors["store"] == 3
    assert floors["retrieve"] == 0

    simulation._assign_pending_tasks()

    assigned = [task for task in simulation.tasks if task.status == "ASSIGNED"]
    assigned_types = sorted(task.type for task in assigned)
    assert len(assigned) == 3
    assert assigned_types == ["STORE", "STORE", "STORE"]


def test_safe_low_battery_robot_keeps_store_work_instead_of_charging_home() -> None:
    simulation.reset()
    _clear_background_workload()
    simulation.max_tasks_in_flight = 1

    robot = simulation.robots[0]
    robot.cell = {"col": 7, "row": 20}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 34.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    for other in simulation.robots[1:]:
        other.state = "CHARGING"
        other.battery_status = "charging"

    package = simulation._new_package("A", "STOW_READY", inventory_state="staged")
    package.queue_entered_at = simulation.current_tick
    simulation.stow_ready_queue.append(package.id)
    simulation.waiting_inbound.append(package.id)
    simulation._register_task(
        TaskRecord(
            id="task_safe_low_battery_store",
            type="STORE",
            item_type="A",
            package_id=package.id,
            pickup_options=[{"col": 7, "row": 20}],
            deposit_options=[{"col": 8, "row": 20}],
            created_at=simulation.current_tick,
        )
    )

    simulation.control_system.fleet_dispatch_service.dispatch(simulation)

    task = simulation._get_task("task_safe_low_battery_store")
    assert task is not None
    assert task.status == "ASSIGNED"
    assert task.assigned_robot_id == robot.id
    assert robot.task_id == task.id
    assert robot.state == "TO_PICKUP"
    assert robot.charging_assignment is None
    assert robot.charging_queue_assignment is None


def test_dashboard_snapshot_reports_traffic_summary_and_heatmap() -> None:
    simulation.reset()
    simulation.blocked_moves = 4
    simulation.wait_ticks = 9
    simulation.route_churn = 3
    simulation.active_choke_reservations = 2
    simulation.traffic_heat[(16, 5)] = 10.0
    simulation.traffic_heat[(24, 6)] = 5.0

    payload = simulation.dashboard_snapshot()

    assert payload["trafficSummary"]["blockedMoves"] == 4
    assert payload["trafficSummary"]["waitTicks"] == 9
    assert payload["trafficSummary"]["routeChurn"] == 3
    assert payload["trafficSummary"]["activeChokeReservations"] == 2
    assert payload["congestionHeatmap"][0]["col"] == 16
    assert payload["congestionHeatmap"][0]["row"] == 5


def test_dock_approach_capacity_marks_overloaded_dock_unavailable() -> None:
    simulation.reset()
    simulation.tasks.clear()
    dock = simulation.warehouse["truckDocks"][0]
    for index in range(3):
        simulation.tasks.append(
            type("TaskStub", (), {
                "status": "ASSIGNED",
                "pickup_cell": dict(dock["serviceCells"][index]),
                "deposit_cell": None,
            })()
        )

    load = simulation._dock_approach_load()
    assert load[dock["id"]] == 3
    assert simulation._dock_approach_available(dock["serviceCells"][0], load) is False


def test_low_battery_robot_diverts_to_charge_and_recovers() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 30, "row": 5}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 15.0

    simulation._update_robot_energy_and_health()
    simulation._dispatch_charging_and_maintenance()

    assert robot.health_status == "low_battery"
    assert robot.state == "TO_CHARGE"
    assert robot.charging_assignment is not None
    assert robot.charging_assignment == robot.home_cell

    robot.cell = dict(robot.charging_assignment)
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    simulation._dispatch_charging_and_maintenance()
    assert robot.state == "CHARGING"

    robot.battery_level = 90.0
    simulation._update_robot_energy_and_health()
    simulation._dispatch_charging_and_maintenance()
    assert robot.health_status == "ok"
    assert robot.state == "IDLE"


def test_low_battery_robot_with_safe_margin_is_assignment_feasible() -> None:
    simulation.reset()
    _clear_background_workload()

    robot = simulation.robots[0]
    robot.cell = {"col": 7, "row": 20}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 34.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    pickup = {"col": 7, "row": 20}
    dropoff = {"col": 8, "row": 20}

    assert simulation._robot_can_accept_task_before_charge(robot, pickup, dropoff) is True


def test_low_battery_robot_without_safe_margin_is_not_assignment_feasible_and_gets_charge_target() -> None:
    simulation.reset()
    _clear_background_workload()

    robot = simulation.robots[0]
    robot.cell = {"col": 5, "row": 25}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.battery_level = 21.0
    robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
    robot.health_status = "low_battery"
    robot.health_fault = "low_battery"

    pickup = {"col": 28, "row": 4}
    dropoff = {"col": 4, "row": 23}

    assert simulation._robot_can_accept_task_before_charge(robot, pickup, dropoff) is False

    simulation._dispatch_charging_and_maintenance()

    assert robot.task_id == ""
    assert robot.state == "TO_CHARGE"
    assert robot.charging_assignment is not None or robot.charging_queue_assignment is not None


def test_low_battery_robot_uses_queue_cell_when_all_chargers_are_full() -> None:
    simulation.reset()
    _clear_background_workload()

    service_cells = simulation._charging_service_cells()
    for robot, service_cell in zip(simulation.robots, service_cells):
        robot.cell = dict(service_cell)
        robot.path = [dict(robot.cell)]
        robot.planned_path = list(robot.path)
        robot.state = "CHARGING"
        robot.battery_level = 50.0
        robot.battery_status = simulation._battery_status_for_level(robot.battery_level)
        robot.health_status = "charging"
        robot.health_fault = "charging"
        robot.charging_assignment = dict(service_cell)
        robot.charging_queue_assignment = None

    candidate = RobotRecord(
        id=99,
        color="#111111",
        cell={"col": 30, "row": 25},
        home_cell={"col": 12, "row": 26},
        battery_level=18.0,
        battery_status=simulation._battery_status_for_level(18.0),
        health_status="low_battery",
        health_fault="low_battery",
        path=[{"col": 30, "row": 25}],
        planned_path=[{"col": 30, "row": 25}],
    )
    simulation.robots.append(candidate)

    simulation._dispatch_charging_and_maintenance()

    assert candidate.state == "TO_CHARGE"
    assert candidate.charging_assignment is None
    assert candidate.charging_queue_assignment is not None
    assert candidate.charging_queue_assignment == {"col": 11, "row": 26}


def test_support_route_avoids_stationary_robot_in_charging_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    blocker = simulation.robots[1]

    mover.cell = {"col": 11, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    blocker.cell = {"col": 15, "row": 26}
    blocker.path = [dict(blocker.cell)]
    blocker.planned_path = list(blocker.path)
    blocker.state = "IDLE"

    path = simulation._route_avoiding_stationary_robots(mover, {"col": 18, "row": 26})

    assert path[0] == {"col": 11, "row": 26}
    assert path[-1] == {"col": 18, "row": 26}
    assert {"col": 15, "row": 26} not in path[1:]


def test_charge_route_enters_home_cell_from_same_column_access_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    mover.cell = {"col": 10, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    goal = {"col": 12, "row": 26}
    path = simulation._route_avoiding_stationary_robots(mover, goal)

    assert path[-1] == goal
    assert len(path) >= 2
    assert path[-2] == {"col": 11, "row": 26}


def test_maintenance_route_enters_service_cell_from_same_column_access_row() -> None:
    simulation.reset()
    mover = simulation.robots[0]
    mover.cell = {"col": 20, "row": 25}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)

    goal = {"col": 22, "row": 26}
    path = simulation._route_avoiding_stationary_robots(mover, goal)

    assert path[-1] == goal
    assert len(path) >= 2
    assert path[-2] in ({"col": 21, "row": 26}, {"col": 22, "row": 25})


def test_idle_parking_does_not_claim_charging_spot_occupied_by_other_robot() -> None:
    simulation.reset()
    parked = simulation.robots[0]
    mover = simulation.robots[1]

    parked.cell = {"col": 12, "row": 26}
    parked.path = [dict(parked.cell)]
    parked.planned_path = list(parked.path)
    parked.state = "IDLE"

    mover.cell = {"col": 10, "row": 26}
    mover.path = [dict(mover.cell)]
    mover.planned_path = list(mover.path)
    mover.state = "IDLE"

    simulation._park_idle_robots()

    assert mover.path[-1] != {"col": 12, "row": 26}
    assert mover.path[-1] == mover.home_cell


def test_idle_robots_do_not_park_while_stow_backlog_exists() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 18, "row": 20}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.state = "IDLE"
    robot.task_id = ""
    robot.health_status = "ok"
    robot.battery_level = 90.0
    robot.battery_status = "ready"

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.stow_ready_queue.append(package.id)
    simulation.bin_queues["BIN-1"] = [package.id]

    simulation._park_idle_robots()

    assert robot.path == [dict(robot.cell)]
    assert robot.planned_path == [dict(robot.cell)]


def test_idle_robot_on_outbound_chokepoint_evacuates_under_pending_work() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 34, "row": 18}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.state = "IDLE"
    robot.task_id = ""
    robot.health_status = "ok"
    robot.battery_level = 90.0
    robot.battery_status = "ready"

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.stow_ready_queue.append(package.id)
    simulation.bin_queues["BIN-1"] = [package.id]

    simulation._evacuate_idle_hotspot_robots()

    assert len(robot.path) > 1
    assert robot.path[0] == {"col": 34, "row": 18}
    assert (robot.path[-1]["col"], robot.path[-1]["row"]) not in simulation._choke_points()
    assert robot.path[-1] != robot.home_cell


def test_idle_robot_on_support_chokepoint_evacuates_under_pending_work() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 12, "row": 25}
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    robot.state = "IDLE"
    robot.task_id = ""
    robot.health_status = "ok"
    robot.battery_level = 90.0
    robot.battery_status = "ready"

    package = simulation._new_package("A", "BIN", inventory_state="staged")
    package.bin_id = "BIN-1"
    simulation.stow_ready_queue.append(package.id)
    simulation.bin_queues["BIN-1"] = [package.id]

    simulation._evacuate_idle_hotspot_robots()

    assert len(robot.path) > 1
    assert robot.path[0] == {"col": 12, "row": 25}
    assert (robot.path[-1]["col"], robot.path[-1]["row"]) not in simulation._choke_points()
    assert robot.path[-1]["row"] != 26


def test_faulted_robot_releases_task_and_recovers() -> None:
    simulation.reset()
    simulation.tasks.clear()
    simulation.outbound_queue.clear()
    simulation.orders.clear()
    robot = simulation.robots[0]
    stored_item = next(
        (slot["itemType"] for rack in simulation.primary_racks for slot in rack["slots"] if slot["packageId"]),
        "A",
    )
    order = simulation._new_order(stored_item)
    simulation.outbound_queue.append(order)
    simulation._generate_retrieve_tasks()
    task = next(task for task in simulation.tasks if task.order_id == order.id)
    task.pickup_cell = {"col": 3, "row": 14}
    task.deposit_cell = {"col": 3, "row": 12}
    task.assigned_robot_id = robot.id
    task.status = "ASSIGNED"
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.current_task_started_at = simulation.current_tick
    robot.current_task_deadline_tick = simulation.current_tick + 50

    simulation._set_robot_health(robot, "offline", "offline", 10)
    simulation._release_robot_task(robot, "offline fault")

    assert task.status == "PENDING"
    assert task.assigned_robot_id == -1
    assert robot.task_id == ""
    assert robot.health_status == "offline"

    simulation.current_tick = 10
    simulation._recover_robots()
    simulation._update_metrics()

    assert robot.health_status == "ok"
    assert robot.state == "IDLE"
    assert simulation.metrics["failureRecoveryTime"] >= 1.0


def test_no_path_to_pickup_escalates_to_task_release_and_offline() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    task = TaskRecord(
        id="task_no_path",
        type="STORE",
        item_type="A",
        package_id="pkg_no_path",
        pickup_options=[{"col": 7, "row": 6}],
        deposit_options=[{"col": 12, "row": 8}],
        pickup_cell={"col": 7, "row": 6},
        deposit_cell={"col": 12, "row": 8},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.state = "TO_PICKUP"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    for _ in range(STUCK_THRESHOLD_TICKS):
        simulation._robot_tick(robot)

    assert robot.state == "OFFLINE"
    assert robot.health_status == "stuck"
    assert robot.task_id == ""
    assert task.status == "PENDING"
    assert task.assigned_robot_id == -1


def test_successful_robot_move_clears_blockage_reason_and_blocked_health() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.cell = {"col": 10, "row": 10}
    robot.path = [dict(robot.cell), {"col": 11, "row": 10}]
    robot.planned_path = list(robot.path)
    robot.move_timer = simulation._ticks_per_cell_for_robot(robot) - 1
    robot.blocked_ticks = 4
    robot.last_blockage_reason = "stuck in aisle"
    robot.health_status = "blocked"
    robot.health_fault = "blocked"
    robot.recovery_tick = simulation.current_tick + 10

    simulation._advance_robots()

    assert robot.cell == {"col": 11, "row": 10}
    assert robot.blocked_ticks == 0
    assert robot.last_blockage_reason == ""
    assert robot.health_status == "ok"
    assert robot.health_fault == ""


def test_no_path_to_dropoff_retains_payload_and_recovers_back_to_dropoff() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_no_dropoff_path",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        pickup_cell={"col": 12, "row": 8},
        deposit_cell={"col": 34, "row": 6},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.state = "TO_DROPOFF"
    robot.carrying_package_id = package.id
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)

    for _ in range(STUCK_THRESHOLD_TICKS):
        simulation._robot_tick(robot)

    assert robot.state == "OFFLINE"
    assert robot.health_status == "stuck"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert task.status == "ASSIGNED"
    assert task.assigned_robot_id == robot.id
    assert robot.last_blockage_reason == "no path to dropoff"

    simulation.current_tick = robot.recovery_tick
    simulation._recover_robots()

    assert robot.health_status == "ok"
    assert robot.state == "TO_DROPOFF"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert robot.last_blockage_reason == ""


def test_recovered_robot_with_payload_resumes_dropoff() -> None:
    simulation.reset()
    simulation.tasks.clear()
    robot = simulation.robots[0]
    package = simulation._new_package("A", "ROBOT", inventory_state="picked")
    task = TaskRecord(
        id="task_resume_dropoff",
        type="RETRIEVE",
        item_type="A",
        package_id=package.id,
        order_id="ord_resume",
        source_slot_id="L1R1-1",
        pickup_cell={"col": 12, "row": 8},
        deposit_cell={"col": 34, "row": 6},
        assigned_robot_id=robot.id,
        status="ASSIGNED",
        created_at=simulation.current_tick,
    )
    simulation._register_task(task)
    robot.task_id = task.id
    robot.carrying_package_id = package.id
    robot.state = "OFFLINE"
    robot.path = [dict(robot.cell)]
    robot.planned_path = list(robot.path)
    simulation._set_robot_health(robot, "stuck", "stuck", 1)
    simulation.current_tick = robot.recovery_tick

    simulation._recover_robots()

    assert robot.health_status == "ok"
    assert robot.state == "TO_DROPOFF"
    assert robot.task_id == task.id
    assert robot.carrying_package_id == package.id
    assert simulation.needs_replan is True


def test_robot_move_timing_accounts_for_payload_degradation_and_slow_zones() -> None:
    simulation.reset()
    robot = simulation.robots[0]
    robot.path = [{"col": 20, "row": 9}, {"col": 21, "row": 9}, {"col": 22, "row": 9}]
    robot.planned_path = list(robot.path)
    simulation.warehouse["slowZones"] = [
        {"id": "TEST-SLOW", "label": "Test slow zone", "cells": [{"col": 21, "row": 9}]}
    ]
    base_ticks = simulation._ticks_per_cell_for_robot(robot)

    robot.carrying_package_id = "pkg-demo"
    robot.health_status = "degraded"
    adjusted_ticks = simulation._ticks_per_cell_for_robot(robot)

    assert base_ticks > TICKS_PER_CELL
    assert adjusted_ticks > base_ticks


def test_battery_move_drain_targets_one_thousand_cells_per_full_charge() -> None:
    assert BATTERY_MOVE_DRAIN == 0.0333
    assert BATTERY_CARRYING_DRAIN == 0.0
    assert round(100.0 / BATTERY_MOVE_DRAIN) == 3003


def test_dock_interiors_are_not_navigable() -> None:
    grid = build_navigability_grid()
    assert grid[30][1] is False
    assert grid[31][2] is False
    assert grid[30][26] is False
    assert grid[29][1] is False
    assert grid[27][1] is False
    assert grid[0][0] is True


def test_illegal_inventory_transition_raises() -> None:
    import pytest
    from backend.simulation.engine import PackageRecord

    sim = WarehouseSimulation()
    package = PackageRecord(id="pkg_test", item_type="A", location="INBOUND_QUEUE", created_at=0)
    assert package.inventory_state == "received"

    # Legal transition: received → staged
    sim._set_package_inventory_state(package, "staged")
    assert package.inventory_state == "staged"

    # Illegal transition: staged → shipped (must go through stored/reserved/picked/packed first)
    with pytest.raises(AssertionError, match="Illegal inventory transition"):
        sim._set_package_inventory_state(package, "shipped")

    # Confirm state was not changed by the failed transition
    assert package.inventory_state == "staged"


def test_legal_inventory_transitions_cover_all_states() -> None:
    from backend.simulation.engine import INVENTORY_STATES

    for state in INVENTORY_STATES:
        assert state in LEGAL_INVENTORY_TRANSITIONS, f"State {state!r} missing from LEGAL_INVENTORY_TRANSITIONS"


def _assert_no_package_in_multiple_queues(sim: WarehouseSimulation) -> None:
    all_queues = {
        "inbound_queue": set(sim.inbound_queue),
        "waiting_inbound": set(sim.waiting_inbound),
        "staged_inbound": set(sim.staged_inbound),
        "stow_queue": set(sim.stow_queue),
        "stow_ready_queue": set(sim.stow_ready_queue),
        "pick_queue": set(sim.pick_queue),
        "pack_queue": set(sim.pack_queue),
        "shipping_queue": set(sim.shipping_queue),
        "shipping_ready_queue": set(sim.shipping_ready_queue),
        "exception_queue": set(sim.exception_queue),
    }
    seen: dict[str, str] = {}
    for queue_name, pkg_ids in all_queues.items():
        for pkg_id in pkg_ids:
            assert pkg_id not in seen, (
                f"Package {pkg_id} appears in both {seen[pkg_id]} and {queue_name} at tick {sim.current_tick}"
            )
            seen[pkg_id] = queue_name


def test_full_order_lifecycle_over_sustained_run() -> None:
    """1000-tick run must complete >= 2 orders and keep package queues consistent.

    The outbound pipeline (robot travel ~150 ticks + 31-slot conveyor + dock
    processing) takes roughly 400 ticks from when the first shipping wave
    releases at tick ~114, so the earliest any order can ship is around tick
    510.  Requiring >=2 completed orders by tick 1000 is a deterministic bound
    with seed=42/normal_day/throughput that exercises the full lifecycle:
    backlog → queued → allocated → retrieved → conveyor → shipped.
    """
    sim = WarehouseSimulation()
    try:
        sim.reset(seed=42, scenario_id="normal_day", policy_id="throughput")
        sim.step(1000)

        # lifecycle gate: at least 2 full end-to-end order completions
        shipped_orders = [order for order in sim.orders.values() if order.shipped_at >= 0]
        assert len(shipped_orders) >= 2, (
            f"Expected >= 2 shipped orders after 1000 ticks, got {len(shipped_orders)}"
        )

        # onTimeCompletionRate metric must be present and well-formed
        assert isinstance(sim.metrics["onTimeCompletionRate"], float), (
            f"onTimeCompletionRate should be a float, got {type(sim.metrics['onTimeCompletionRate'])}"
        )

        # shipped packages must not linger in any active queue
        all_queued_ids: set[str] = set()
        for queue in (
            sim.inbound_queue,
            sim.waiting_inbound,
            sim.staged_inbound,
            sim.stow_queue,
            sim.stow_ready_queue,
            sim.pick_queue,
            sim.pack_queue,
            sim.shipping_queue,
            sim.shipping_ready_queue,
            sim.exception_queue,
        ):
            all_queued_ids.update(queue)

        for package in sim.packages.values():
            if package.inventory_state == "shipped":
                assert package.id not in all_queued_ids, (
                    f"Shipped package {package.id} is still present in a queue "
                    f"at tick {sim.current_tick}"
                )

        # mutual exclusion: no package in two queues at once
        _assert_no_package_in_multiple_queues(sim)
    finally:
        sim.close()


def test_no_package_in_multiple_queues() -> None:
    """After each tick in a short run, no package should reside in more than one queue."""
    sim = WarehouseSimulation()
    try:
        sim.reset(seed=42)
        for _ in range(80):
            sim.step(1)
            _assert_no_package_in_multiple_queues(sim)
    finally:
        sim.close()
