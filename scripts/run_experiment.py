from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.analytics.experiments import generate_run_artifact, write_run_artifact
from backend.simulation.layout import DEFAULT_FLEET_SIZE


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a reproducible warehouse experiment artifact.")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--scenario", type=str, default="normal_day")
    parser.add_argument("--policy", type=str, default="balanced")
    parser.add_argument("--robots", type=int, default=DEFAULT_FLEET_SIZE)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--steps", type=int, default=200)
    parser.add_argument("--ticks-per-step", type=int, default=1)
    parser.add_argument("--output", type=str, default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    artifact = generate_run_artifact(
        seed=args.seed,
        scenario_id=args.scenario,
        policy_id=args.policy,
        fleet_size=args.robots,
        warmup_ticks=args.warmup,
        measured_steps=args.steps,
        ticks_per_step=args.ticks_per_step,
    )
    output_path = write_run_artifact(artifact, output_path=args.output or None)
    artifact = {**artifact, "outputPath": str(output_path)}
    print(json.dumps(artifact, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
