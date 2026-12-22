from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "policies" / "catalog.json"


@dataclass(frozen=True)
class PolicyBundle:
    id: str
    label: str
    description: str
    dispatch_policy_id: str
    slotting_policy_id: str
    traffic_policy_id: str
    station_scheduling_policy_id: str
    max_tasks_in_flight: int = 18
    replan_min_interval_ticks: int = 6
    dock_approach_limit: int = 3
    outbound_requests_per_worker: int = 3
    storage_policy_interval_ticks: int = 60

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "plugins": {
                "dispatch": self.dispatch_policy_id,
                "slotting": self.slotting_policy_id,
                "traffic": self.traffic_policy_id,
                "stationScheduling": self.station_scheduling_policy_id,
            },
            "tuning": {
                "maxTasksInFlight": self.max_tasks_in_flight,
                "replanMinIntervalTicks": self.replan_min_interval_ticks,
                "dockApproachLimit": self.dock_approach_limit,
                "outboundRequestsPerWorker": self.outbound_requests_per_worker,
                "storagePolicyIntervalTicks": self.storage_policy_interval_ticks,
            },
        }


def _load_policy_catalog() -> tuple[str, dict[str, PolicyBundle]]:
    payload = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    bundles: dict[str, PolicyBundle] = {}
    for entry in payload.get("policies", []):
        plugins = entry.get("plugins", {})
        tuning = entry.get("tuning", {})
        bundle = PolicyBundle(
            id=entry["id"],
            label=entry["label"],
            description=entry["description"],
            dispatch_policy_id=plugins.get("dispatch", "dispatch_balanced_v1"),
            slotting_policy_id=plugins.get("slotting", "slotting_adaptive_v1"),
            traffic_policy_id=plugins.get("traffic", "traffic_balanced_v1"),
            station_scheduling_policy_id=plugins.get("stationScheduling", "station_scheduling_balanced_v1"),
            max_tasks_in_flight=int(tuning.get("maxTasksInFlight", 18)),
            replan_min_interval_ticks=int(tuning.get("replanMinIntervalTicks", 6)),
            dock_approach_limit=int(tuning.get("dockApproachLimit", 3)),
            outbound_requests_per_worker=max(1, int(tuning.get("outboundRequestsPerWorker", 3))),
            storage_policy_interval_ticks=int(tuning.get("storagePolicyIntervalTicks", 60)),
        )
        bundles[bundle.id] = bundle
    return payload.get("defaultPolicyId", "balanced"), bundles


DEFAULT_POLICY_ID, POLICY_BUNDLES = _load_policy_catalog()


def policy_bundle(policy_id: str) -> PolicyBundle:
    return POLICY_BUNDLES.get(policy_id, POLICY_BUNDLES[DEFAULT_POLICY_ID])


def policy_catalog_snapshot() -> dict:
    return {
        "defaultPolicyId": DEFAULT_POLICY_ID,
        "policies": [bundle.as_dict() for bundle in POLICY_BUNDLES.values()],
    }
