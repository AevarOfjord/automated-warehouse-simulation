"""Thematic backend tests (split from former test_backend monolith)."""
from __future__ import annotations

from backend.tests.sim_test_harness import *  # noqa: F403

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
    assert normal_day["parameters"]["shiftDurationSeconds"] == 80.0
    assert normal_day["parameters"]["inboundTrucksPerShift"] == [1, 1, 1]
    assert normal_day["parameters"]["shippingWavesPerShift"] == [2, 2, 2]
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
    # The window must be long enough for both policies to ship something.
    assert payload["baselineReport"]["summary"]["outboundCompleted"] > 0
    assert payload["candidateReport"]["summary"]["outboundCompleted"] > 0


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


def test_frame_progression_never_places_two_robots_on_same_cell() -> None:
    for _ in range(24):
        simulation.step(5)
        occupied = {(robot.cell["col"], robot.cell["row"]) for robot in simulation.robots}
        assert len(occupied) == len(simulation.robots)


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



def test_live_frame_is_lean_and_dashboard_keeps_full_racks_and_corridors() -> None:
    simulation.robots[0].planned_path = [{"col": index, "row": 8} for index in range(24)]
    simulation.robots[0].path = list(simulation.robots[0].planned_path)

    frame = client.get("/frame").json()
    dashboard = client.get("/dashboard").json()

    assert frame["primaryRacks"][0]["id"] == "L1R1"
    assert frame["primaryRacks"][0].get("slots", []) == []
    assert isinstance(frame["primaryRacks"][0].get("occupancy", ""), str)
    assert dashboard["primaryRacks"][0]["slots"]
    assert dashboard["primaryRacks"][0]["slots"][0]["index"] == 0

    live_corridor = frame["corridors"][0]
    assert "id" in live_corridor
    assert live_corridor.get("cells") in (None, [])
    assert dashboard["trafficSummary"]["corridors"][0]["cells"]

    observed = next(entry for entry in frame["robots"] if entry["id"] == simulation.robots[0].id)
    assert len(observed["plannedPath"]) <= 6
