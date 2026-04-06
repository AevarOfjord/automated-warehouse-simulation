from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from backend.domain.policies import DEFAULT_POLICY_ID, policy_catalog_snapshot


CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "scenarios" / "catalog.json"


@dataclass(frozen=True)
class ScenarioProfile:
    id: str
    label: str
    description: str
    default_seed: int
    shift_duration_seconds: float = 24.0
    inbound_trucks_per_shift: tuple[int, int, int] = (2, 3, 2)
    outbound_backlog_orders_per_shift: tuple[int, int, int] = (8, 10, 9)
    shipping_waves_per_shift: tuple[int, int, int] = (1, 2, 2)
    inbound_manifest_size_range: tuple[int, int] = (8, 14)
    shipping_wave_order_count_range: tuple[int, int] = (3, 5)
    outbound_order_lines_range: tuple[int, int] = (1, 3)
    inbound_mean_seconds: float = 5.5
    outbound_mean_seconds: float = 4.5
    fault_mean_seconds: float = 18.0
    worker_exception_probability: float = 0.05
    pack_delay_probability: float = 0.18
    pack_delay_ticks: int = 8
    worker_break_check_interval: int = 45
    worker_break_duration_ticks: int = 18
    worker_break_chance: float = 0.08
    pack_shipping_break_chance: float = 0.14
    worker_priority_crossing_interval: int = 28
    worker_priority_crossing_duration: int = 8
    degraded_throughput_unhealthy_threshold: int = 3
    fault_pause_unhealthy_threshold: int = 4
    task_deadline_buffer_ticks: int = 120
    dock_approach_limit: int = 3
    initial_low_battery_robot_ids: tuple[int, ...] = ()
    initial_degraded_robot_ids: tuple[int, ...] = ()
    stock_trim_items: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "defaultSeed": self.default_seed,
            "parameters": {
                "inboundMeanSeconds": self.inbound_mean_seconds,
                "outboundMeanSeconds": self.outbound_mean_seconds,
                "shiftDurationSeconds": self.shift_duration_seconds,
                "inboundTrucksPerShift": list(self.inbound_trucks_per_shift),
                "outboundBacklogOrdersPerShift": list(self.outbound_backlog_orders_per_shift),
                "shippingWavesPerShift": list(self.shipping_waves_per_shift),
                "inboundManifestSizeRange": list(self.inbound_manifest_size_range),
                "shippingWaveOrderCountRange": list(self.shipping_wave_order_count_range),
                "outboundOrderLinesRange": list(self.outbound_order_lines_range),
                "faultMeanSeconds": self.fault_mean_seconds,
                "workerExceptionProbability": self.worker_exception_probability,
                "packDelayProbability": self.pack_delay_probability,
                "packDelayTicks": self.pack_delay_ticks,
                "workerBreakCheckInterval": self.worker_break_check_interval,
                "workerBreakDurationTicks": self.worker_break_duration_ticks,
                "workerBreakChance": self.worker_break_chance,
                "packShippingBreakChance": self.pack_shipping_break_chance,
                "workerPriorityCrossingInterval": self.worker_priority_crossing_interval,
                "workerPriorityCrossingDuration": self.worker_priority_crossing_duration,
                "degradedThroughputUnhealthyThreshold": self.degraded_throughput_unhealthy_threshold,
                "faultPauseUnhealthyThreshold": self.fault_pause_unhealthy_threshold,
                "taskDeadlineBufferTicks": self.task_deadline_buffer_ticks,
                "dockApproachLimit": self.dock_approach_limit,
                "initialLowBatteryRobotIds": list(self.initial_low_battery_robot_ids),
                "initialDegradedRobotIds": list(self.initial_degraded_robot_ids),
                "stockTrimItems": list(self.stock_trim_items),
            },
        }


def _load_scenario_catalog() -> tuple[str, dict[str, ScenarioProfile]]:
    payload = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    scenarios: dict[str, ScenarioProfile] = {}
    for entry in payload.get("scenarios", []):
        params = entry.get("parameters", {})
        profile = ScenarioProfile(
            id=entry["id"],
            label=entry["label"],
            description=entry["description"],
            default_seed=int(entry["defaultSeed"]),
            shift_duration_seconds=float(params.get("shiftDurationSeconds", 24.0)),
            inbound_trucks_per_shift=tuple(int(value) for value in params.get("inboundTrucksPerShift", [2, 3, 2])),
            outbound_backlog_orders_per_shift=tuple(int(value) for value in params.get("outboundBacklogOrdersPerShift", [8, 10, 9])),
            shipping_waves_per_shift=tuple(int(value) for value in params.get("shippingWavesPerShift", [1, 2, 2])),
            inbound_manifest_size_range=tuple(int(value) for value in params.get("inboundManifestSizeRange", [8, 14])),
            shipping_wave_order_count_range=tuple(int(value) for value in params.get("shippingWaveOrderCountRange", [3, 5])),
            outbound_order_lines_range=tuple(int(value) for value in params.get("outboundOrderLinesRange", [1, 3])),
            inbound_mean_seconds=float(params.get("inboundMeanSeconds", 5.5)),
            outbound_mean_seconds=float(params.get("outboundMeanSeconds", 4.5)),
            fault_mean_seconds=float(params.get("faultMeanSeconds", 18.0)),
            worker_exception_probability=float(params.get("workerExceptionProbability", 0.05)),
            pack_delay_probability=float(params.get("packDelayProbability", 0.18)),
            pack_delay_ticks=int(params.get("packDelayTicks", 8)),
            worker_break_check_interval=int(params.get("workerBreakCheckInterval", 45)),
            worker_break_duration_ticks=int(params.get("workerBreakDurationTicks", 18)),
            worker_break_chance=float(params.get("workerBreakChance", 0.08)),
            pack_shipping_break_chance=float(params.get("packShippingBreakChance", 0.14)),
            worker_priority_crossing_interval=int(params.get("workerPriorityCrossingInterval", 28)),
            worker_priority_crossing_duration=int(params.get("workerPriorityCrossingDuration", 8)),
            degraded_throughput_unhealthy_threshold=int(params.get("degradedThroughputUnhealthyThreshold", 3)),
            fault_pause_unhealthy_threshold=int(params.get("faultPauseUnhealthyThreshold", 4)),
            task_deadline_buffer_ticks=int(params.get("taskDeadlineBufferTicks", 120)),
            dock_approach_limit=int(params.get("dockApproachLimit", 3)),
            initial_low_battery_robot_ids=tuple(int(value) for value in params.get("initialLowBatteryRobotIds", [])),
            initial_degraded_robot_ids=tuple(int(value) for value in params.get("initialDegradedRobotIds", [])),
            stock_trim_items=tuple(str(value) for value in params.get("stockTrimItems", [])),
        )
        scenarios[profile.id] = profile
    return payload.get("defaultScenarioId", "normal_day"), scenarios


DEFAULT_SCENARIO_ID, SCENARIO_PROFILES = _load_scenario_catalog()


def scenario_profile(scenario_id: str) -> ScenarioProfile:
    return SCENARIO_PROFILES.get(scenario_id, SCENARIO_PROFILES[DEFAULT_SCENARIO_ID])


def scenario_catalog_snapshot() -> dict:
    return {
        "defaultScenarioId": DEFAULT_SCENARIO_ID,
        "defaultPolicyId": DEFAULT_POLICY_ID,
        "scenarios": [profile.as_dict() for profile in SCENARIO_PROFILES.values()],
        "policies": policy_catalog_snapshot()["policies"],
    }
