from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.simulation.engine import (
    InboundManifestEntry,
    InboundTruckRecord,
    OrderLineRecord,
    OrderRecord,
    ShippingWaveRecord,
    TICK_RATE,
    WarehouseSimulation,
)


def parse_int_list(value: str) -> list[int]:
    return [int(part.strip()) for part in value.split(",") if part.strip()]


def parse_combined_cases(value: str) -> list[tuple[int, int]]:
    cases: list[tuple[int, int]] = []
    for part in value.split(","):
        token = part.strip().lower()
        if not token:
            continue
        if "x" not in token:
            raise argparse.ArgumentTypeError(f"invalid combined case '{part}', expected <inbound>x<outbound>")
        inbound, outbound = token.split("x", 1)
        cases.append((int(inbound), int(outbound)))
    return cases


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a clean 100%%-effort warehouse capacity sweep.",
    )
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--scenario", type=str, default="normal_day")
    parser.add_argument("--policy", type=str, default="throughput")
    parser.add_argument("--horizon-shifts", type=int, default=3)
    parser.add_argument("--inbound-cases", type=parse_int_list, default=parse_int_list("2,4,6,8,10,12,14,16"))
    parser.add_argument("--outbound-cases", type=parse_int_list, default=parse_int_list("6,8,10,12,14,16"))
    parser.add_argument("--combined-cases", type=parse_combined_cases, default=parse_combined_cases("2x4,4x4,4x6,6x6,8x6,8x8"))
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a text report.")
    return parser.parse_args()


def configure_clean_100_effort(simulation: WarehouseSimulation) -> None:
    simulation.fault_mean_seconds = 1e12
    simulation.worker_exception_probability = 0.0
    simulation.pack_delay_probability = 0.0
    simulation.pack_delay_ticks = 0
    simulation.worker_break_chance = 0.0
    simulation.worker_break_duration_ticks = 0
    simulation.pack_shipping_break_chance = 0.0
    simulation.next_fault_tick = 10**12

    removable_package_ids = [
        package_id
        for package_id, package in simulation.packages.items()
        if package.source_truck_id or package.order_id
    ]
    for package_id in removable_package_ids:
        simulation.packages.pop(package_id, None)

    simulation.inbound_trucks = []
    simulation.shipping_waves = []
    simulation.outbound_backlog = []
    simulation.orders = {}
    simulation.tasks = []
    simulation.inbound_queue = []
    simulation.outbound_queue = []
    simulation.waiting_inbound = []
    simulation.staged_inbound = []
    simulation.stow_queue = []
    simulation.pick_queue = []
    simulation.shipping_queue = []
    simulation.exception_queue = []
    simulation._active_tasks_by_package_id = {}
    simulation._active_tasks_by_order_id = {}
    simulation.shift_schedule_cursor = 999999
    simulation.truck_counter = 0
    simulation.wave_counter = 0
    simulation.order_counter = 0

    simulation.metrics["inboundReceived"] = 0
    simulation.metrics["outboundCompleted"] = 0
    simulation.metrics["workflowCounts"]["received"] = 0
    simulation.metrics["workflowCounts"]["shipped"] = 0


def stocked_item_sequence(simulation: WarehouseSimulation) -> list[str]:
    items: list[str] = []
    for rack in simulation.primary_racks:
        for slot in rack["slots"]:
            if slot["packageId"]:
                items.append(slot["itemType"])
    return items


def add_inbound_burst(simulation: WarehouseSimulation, total_packages: int) -> None:
    split = [total_packages // 2, total_packages - total_packages // 2]
    for count in split:
        if count <= 0:
            continue
        manifest = [
            InboundManifestEntry(
                package_id=simulation._next_manifest_package_id(),
                item_type=simulation._weighted_random_item(),
            )
            for _ in range(count)
        ]
        simulation.inbound_trucks.append(
            InboundTruckRecord(
                id=simulation._next_truck_id("IN"),
                shift_name="stress",
                eta_tick=0,
                manifest=manifest,
                remaining_package_count=count,
            )
        )


def add_outbound_burst(simulation: WarehouseSimulation, total_lines: int, horizon_ticks: int) -> None:
    stocked_items = stocked_item_sequence(simulation)[:total_lines]
    halves = [stocked_items[: len(stocked_items) // 2], stocked_items[len(stocked_items) // 2 :]]
    for subset in halves:
        if not subset:
            continue
        order_ids: list[str] = []
        for item_type in subset:
            order = OrderRecord(
                id=simulation._next_order_id(),
                priority="normal",
                created_at=0,
                status="backlog",
                line_items=[OrderLineRecord(item_type=item_type, quantity=1)],
                sla_tick=horizon_ticks * 2,
                queue_entered_at=0,
                source_shift="stress",
            )
            simulation.orders[order.id] = order
            simulation.outbound_backlog.append(order)
            order_ids.append(order.id)
        simulation.shipping_waves.append(
            ShippingWaveRecord(
                id=simulation._next_wave_id(),
                truck_id=simulation._next_truck_id("OUT"),
                shift_name="stress",
                release_tick=0,
                target_ship_count=len(order_ids),
                order_ids=order_ids,
            )
        )


def pending_inbound_count(simulation: WarehouseSimulation) -> int:
    return sum(
        1
        for package in simulation.packages.values()
        if package.source_truck_id and package.inventory_state in {"received", "staged"}
    )


def absorbed_inbound_count(simulation: WarehouseSimulation) -> int:
    return sum(
        1
        for package in simulation.packages.values()
        if package.source_truck_id and package.inventory_state not in {"received", "staged"}
    )


def pending_outbound_lines(simulation: WarehouseSimulation) -> int:
    return sum(
        max(0, line.quantity - line.shipped_quantity)
        for order in simulation.orders.values()
        for line in order.line_items
    )


def run_case(
    *,
    seed: int,
    scenario_id: str,
    policy_id: str,
    horizon_shifts: int,
    inbound_packages: int = 0,
    outbound_lines: int = 0,
) -> dict[str, int | bool]:
    horizon_ticks = horizon_shifts * int(round(24 * TICK_RATE))
    simulation = WarehouseSimulation()
    try:
        simulation.reset(seed=seed, scenario_id=scenario_id, policy_id=policy_id)
        configure_clean_100_effort(simulation)
        if inbound_packages > 0:
            add_inbound_burst(simulation, inbound_packages)
        if outbound_lines > 0:
            add_outbound_burst(simulation, outbound_lines, horizon_ticks)

        simulation.step(horizon_ticks)

        pending_inbound = pending_inbound_count(simulation)
        pending_outbound = pending_outbound_lines(simulation)
        departed_trucks = sum(1 for truck in simulation.inbound_trucks if truck.state == "departed")
        shipped_orders = simulation._orders_summary_snapshot()["shipped"]
        clear_inbound = inbound_packages == 0 or (pending_inbound == 0 and departed_trucks == len(simulation.inbound_trucks))
        clear_outbound = outbound_lines == 0 or pending_outbound == 0

        return {
            "inboundPackages": inbound_packages,
            "outboundLines": outbound_lines,
            "received": simulation.metrics["inboundReceived"],
            "absorbedInbound": absorbed_inbound_count(simulation),
            "pendingInbound": pending_inbound,
            "departedInboundTrucks": departed_trucks,
            "shippedPackages": simulation.metrics["outboundCompleted"],
            "shippedOrders": shipped_orders,
            "pendingOutboundLines": pending_outbound,
            "clearInbound": clear_inbound,
            "clearOutbound": clear_outbound,
            "clearCombined": clear_inbound and clear_outbound,
        }
    finally:
        simulation.close()


def max_clear_inbound(results: list[dict[str, int | bool]]) -> int:
    clear = [int(result["inboundPackages"]) for result in results if result["clearInbound"]]
    return max(clear, default=0)


def max_clear_outbound(results: list[dict[str, int | bool]]) -> int:
    clear = [int(result["outboundLines"]) for result in results if result["clearOutbound"]]
    return max(clear, default=0)


def max_clear_combined(results: list[dict[str, int | bool]]) -> dict[str, int]:
    clear = [
        {
            "inboundPackages": int(result["inboundPackages"]),
            "outboundLines": int(result["outboundLines"]),
        }
        for result in results
        if result["clearCombined"]
    ]
    if not clear:
        return {"inboundPackages": 0, "outboundLines": 0}
    return max(clear, key=lambda entry: (entry["inboundPackages"] + entry["outboundLines"], entry["outboundLines"], entry["inboundPackages"]))


def build_report(args: argparse.Namespace) -> dict:
    inbound_results = [
        run_case(
            seed=args.seed,
            scenario_id=args.scenario,
            policy_id=args.policy,
            horizon_shifts=args.horizon_shifts,
            inbound_packages=packages,
        )
        for packages in args.inbound_cases
    ]
    outbound_results = [
        run_case(
            seed=args.seed,
            scenario_id=args.scenario,
            policy_id=args.policy,
            horizon_shifts=args.horizon_shifts,
            outbound_lines=lines,
        )
        for lines in args.outbound_cases
    ]
    combined_results = [
        run_case(
            seed=args.seed,
            scenario_id=args.scenario,
            policy_id=args.policy,
            horizon_shifts=args.horizon_shifts,
            inbound_packages=inbound,
            outbound_lines=outbound,
        )
        for inbound, outbound in args.combined_cases
    ]

    return {
        "scenarioId": args.scenario,
        "policyId": args.policy,
        "seed": args.seed,
        "horizonShifts": args.horizon_shifts,
        "assumptions": {
            "faultsDisabled": True,
            "workerBreaksDisabled": True,
            "packDelaysDisabled": True,
            "exceptionsDisabled": True,
            "outboundUsesStockBackedOrders": True,
        },
        "thresholds": {
            "maxClearInboundPackages": max_clear_inbound(inbound_results),
            "maxClearOutboundLines": max_clear_outbound(outbound_results),
            "maxClearCombined": max_clear_combined(combined_results),
        },
        "runs": {
            "inboundOnly": inbound_results,
            "outboundOnly": outbound_results,
            "combined": combined_results,
        },
    }


def format_case_line(result: dict[str, int | bool], mode: str) -> str:
    if mode == "inbound":
        return (
            f"{result['inboundPackages']:>3} pkgs"
            f" | received {result['received']:>3}"
            f" | absorbed {result['absorbedInbound']:>3}"
            f" | pending {result['pendingInbound']:>3}"
            f" | clear={'yes' if result['clearInbound'] else 'no'}"
        )
    if mode == "outbound":
        return (
            f"{result['outboundLines']:>3} lines"
            f" | shipped {result['shippedPackages']:>3}"
            f" | pending {result['pendingOutboundLines']:>3}"
            f" | clear={'yes' if result['clearOutbound'] else 'no'}"
        )
    return (
        f"{result['inboundPackages']:>2} in / {result['outboundLines']:>2} out"
        f" | in pending {result['pendingInbound']:>3}"
        f" | out pending {result['pendingOutboundLines']:>3}"
        f" | clear={'yes' if result['clearCombined'] else 'no'}"
    )


def print_text_report(report: dict) -> None:
    thresholds = report["thresholds"]
    print("Warehouse Capacity Stress Report")
    print(
        f"Scenario {report['scenarioId']} | Policy {report['policyId']} | "
        f"Horizon {report['horizonShifts']} shifts | Seed {report['seed']}"
    )
    print(
        "Thresholds: "
        f"inbound {thresholds['maxClearInboundPackages']} pkgs, "
        f"outbound {thresholds['maxClearOutboundLines']} lines, "
        f"combined {thresholds['maxClearCombined']['inboundPackages']} in / "
        f"{thresholds['maxClearCombined']['outboundLines']} out"
    )
    print("")
    print("Inbound-only")
    for result in report["runs"]["inboundOnly"]:
        print(f"  {format_case_line(result, 'inbound')}")
    print("")
    print("Outbound-only")
    for result in report["runs"]["outboundOnly"]:
        print(f"  {format_case_line(result, 'outbound')}")
    print("")
    print("Combined")
    for result in report["runs"]["combined"]:
        print(f"  {format_case_line(result, 'combined')}")


def main() -> None:
    args = parse_args()
    report = build_report(args)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    print_text_report(report)


if __name__ == "__main__":
    main()
