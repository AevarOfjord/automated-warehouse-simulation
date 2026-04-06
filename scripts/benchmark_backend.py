from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.analytics.benchmarking import benchmark_simulation


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark the Python warehouse simulation.")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--scenario", type=str, default="normal_day")
    parser.add_argument("--policy", type=str, default="balanced")
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--steps", type=int, default=200)
    parser.add_argument("--ticks-per-step", type=int, default=1)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = benchmark_simulation(
        seed=args.seed,
        scenario_id=args.scenario,
        policy_id=args.policy,
        warmup_ticks=args.warmup,
        measured_steps=args.steps,
        ticks_per_step=args.ticks_per_step,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
