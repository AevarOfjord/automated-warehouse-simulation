"""Compare control policies across fleet sizes on the same random seeds.

    python scripts/fleet_study.py --fleets 8,12,16,20,24 --volumes 1,2 --seeds 301-316

Order volume 2 means twice the trucks, orders and shipping waves of the scenario. Every
policy and fleet size runs on the same seeds, so differences are measured seed by seed.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
import logging
from math import sqrt
from multiprocessing import Pool
import os
from pathlib import Path
from statistics import mean, stdev
import sys
import time


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.domain.scenarios import SCENARIO_PROFILES
from backend.simulation.engine import WarehouseSimulation

MEASURES = ("onTime", "shipped", "waitTicks", "stuck", "overlapTicks", "tickMs")


def _numbers(value: str) -> list[int]:
    numbers: list[int] = []
    for part in value.split(","):
        first, _, last = part.partition("-")
        numbers.extend(range(int(first), int(last or first) + 1))
    return numbers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fleets", type=_numbers, default=[8, 12, 16, 20, 24])
    parser.add_argument("--policies", type=lambda value: value.split(","), default=["balanced", "joint_planning"])
    parser.add_argument("--volumes", type=lambda value: [float(part) for part in value.split(",")], default=[1.0, 2.0])
    parser.add_argument("--seeds", type=_numbers, default=_numbers("301-304"), help="for example 301-316 or 7,8,9")
    parser.add_argument("--scenario", default="normal_day", choices=sorted(SCENARIO_PROFILES))
    parser.add_argument("--ticks", type=int, default=6000, help="10 ticks are one simulated second")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--output", type=Path, help="write every run to this JSON file")
    return parser.parse_args()


def _scenario_at_volume(scenario_id: str, volume: float) -> str:
    profile = SCENARIO_PROFILES[scenario_id]
    scaled_id = f"{scenario_id}@{volume:g}"

    def scaled(counts: tuple[int, ...]) -> tuple[int, ...]:
        return tuple(max(1, round(count * volume)) for count in counts)

    SCENARIO_PROFILES[scaled_id] = replace(
        profile,
        id=scaled_id,
        inbound_trucks_per_shift=scaled(profile.inbound_trucks_per_shift),
        outbound_backlog_orders_per_shift=scaled(profile.outbound_backlog_orders_per_shift),
        shipping_waves_per_shift=scaled(profile.shipping_waves_per_shift),
    )
    return scaled_id


def run_case(case: tuple[str, float, int, str, int, int]) -> dict:
    scenario_id, volume, fleet_size, policy_id, seed, ticks = case
    logging.disable(logging.CRITICAL)
    simulation = WarehouseSimulation()
    try:
        simulation.reset(
            seed=seed,
            scenario_id=_scenario_at_volume(scenario_id, volume),
            policy_id=policy_id,
            fleet_size=fleet_size,
        )
        stuck_now: set[int] = set()
        stuck = overlaps = 0
        started = time.perf_counter()
        for _ in range(ticks):
            simulation.step_raw()
            now = {robot.id for robot in simulation.robots if robot.health_status == "stuck"}
            stuck += len(now - stuck_now)
            stuck_now = now
            overlaps += len(simulation.robots) - len({(robot.cell["col"], robot.cell["row"]) for robot in simulation.robots})
        elapsed = time.perf_counter() - started
        return {
            "volume": volume,
            "robots": fleet_size,
            "policy": policy_id,
            "seed": seed,
            "onTime": simulation.metrics["onTimeCompletionRate"],
            "shipped": simulation.metrics["outboundCompleted"],
            "waitTicks": simulation.wait_ticks,
            "stuck": stuck,
            "overlapTicks": overlaps,
            "tickMs": 1000 * elapsed / ticks,
        }
    finally:
        simulation.close()


def _difference(runs: list[dict], baseline: list[dict], measure: str) -> str:
    """Mean seed-by-seed difference with its standard error."""
    by_seed = {run["seed"]: run[measure] for run in baseline}
    differences = [run[measure] - by_seed[run["seed"]] for run in runs]
    error = stdev(differences) / sqrt(len(differences)) if len(differences) > 1 else float("nan")
    return f"{mean(differences):+.1f} ± {error:.1f}"


def print_report(results: list[dict], args: argparse.Namespace) -> None:
    for volume in args.volumes:
        print(f"\n{args.scenario}, order volume x{volume:g}, {len(args.seeds)} seeds, {args.ticks} ticks")
        print(f"{'robots':>6}  {'policy':<20}" + "".join(f"{name:>14}" for name in MEASURES))
        for fleet_size in args.fleets:
            cases = {
                policy: [run for run in results if (run["volume"], run["robots"], run["policy"]) == (volume, fleet_size, policy)]
                for policy in args.policies
            }
            for policy, runs in cases.items():
                print(f"{fleet_size:>6}  {policy:<20}" + "".join(f"{mean(run[name] for run in runs):>14.1f}" for name in MEASURES))
            for policy in args.policies[1:]:
                row = "".join(f"{_difference(cases[policy], cases[args.policies[0]], name):>14}" for name in MEASURES)
                print(f"{'':>6}  {'  difference':<20}{row}")


def main() -> None:
    args = parse_args()
    cases = [
        (args.scenario, volume, fleet_size, policy, seed, args.ticks)
        for seed in args.seeds
        for volume in args.volumes
        for fleet_size in args.fleets
        for policy in args.policies
    ]
    warm_up = WarehouseSimulation()  # builds the C++ planner once, before the workers start
    warm_up.close()
    with Pool(args.workers) as pool:
        results = pool.map(run_case, cases, chunksize=1)
    if args.output:
        args.output.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print_report(results, args)


if __name__ == "__main__":
    main()
