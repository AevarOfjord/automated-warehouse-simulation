"""One-shot splitter: test_backend.py -> thematic modules + sim_test_harness."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "tests" / "test_backend.py"


def classify(name: str) -> str:
    n = name.lower()
    if any(
        k in n
        for k in (
            "endpoint",
            "lifespan",
            "benchmark",
            "experiment",
            "compare",
            "scenarios",
            "artifact",
            "stress_capacity",
            "run_experiment",
            "backend_benchmark",
            "frame",
            "dashboard",
            "health",
            "pause",
            "metadata",
            "orchestration_snapshot",
        )
    ):
        # orchestration_snapshot is API; predictive/control go elsewhere first —
        # but "orchestration_snapshot_endpoint" matches endpoint.
        if "predictive" in n or "control_summary" in n or "control_layer" in n:
            return "test_orchestration.py"
        if any(
            k in n
            for k in (
                "inbound",
                "outbound",
                "bin_slot",
                "phase2_inbound",
                "phase4_outbound",
                "order_and_inventory",
                "station_processing",
                "traffic_summary",
                "queryable_stored",
            )
        ):
            # dashboard_* flow/state tests belong with domain, not API
            if "endpoint" not in n and not n.startswith("test_frame") and "health" not in n and "pause" not in n:
                if "inbound" in n or "bin" in n or "phase2" in n or "saturation" in n:
                    return "test_inbound_flow.py"
                if "outbound" in n or "phase4" in n or "shipping" in n:
                    return "test_outbound_flow.py"
                if "inventory" in n or "order" in n or "stored" in n:
                    return "test_inventory_and_orders.py"
                if "station" in n:
                    return "test_workers_and_stations.py"
                if "traffic" in n or "heatmap" in n:
                    return "test_layout_and_nav.py"
                if "predictive" in n or "control" in n:
                    return "test_orchestration.py"
        return "test_api_routes.py"
    if any(
        k in n
        for k in (
            "inbound",
            "bin_",
            "bins",
            "loop_",
            "straight_conveyor",
            "saturation",
            "receiving",
            "store_task",
            "store_pickup",
            "stale_waiting",
            "store_tasks",
        )
    ):
        return "test_inbound_flow.py"
    if any(
        k in n
        for k in (
            "outbound",
            "shipping",
            "retrieve",
            "checkout",
            "order_status",
            "ship2",
            "placement",
            "wave",
            "sequencing",
            "backpressure",
            "dock_blockage",
            "busy_outbound",
        )
    ):
        return "test_outbound_flow.py"
    if any(
        k in n
        for k in (
            "battery",
            "charge",
            "charging",
            "fault",
            "stuck",
            "deadlock",
            "robot",
            "block",
            "idle",
            "priority",
            "chokepoint",
            "hotspot",
            "recovery",
            "offline",
            "payload",
            "move_timing",
            "evacua",
            "parking",
            "refuge",
            "wait_cycle",
            "right_wall",
            "support_",
            "same_cell",
            "ready_chain",
            "pickup_cell_before",
            "no_path",
            "recovered_robot",
            "successful_robot",
        )
    ):
        return "test_fleet_and_battery.py"
    if any(
        k in n
        for k in (
            "pathfinding",
            "prioritized_plan",
            "rolling_horizon",
            "navigable",
            "layout",
            "congestion",
            "one_way",
            "traffic",
            "heatmap",
            "dock_approach",
            "dock_interior",
            "home_cell",
            "dock_interiors",
        )
    ):
        return "test_layout_and_nav.py"
    if any(
        k in n
        for k in (
            "orchestr",
            "control_layer",
            "control_summary",
            "predictive",
            "dispatch",
            "swappable",
        )
    ):
        return "test_orchestration.py"
    if any(
        k in n
        for k in (
            "worker",
            "exception",
            "station",
            "manual_exception",
            "labor",
        )
    ):
        return "test_workers_and_stations.py"
    if any(
        k in n
        for k in (
            "storage_policy",
            "stockout",
            "inventory",
            "order_lifecycle",
            "package_in_multiple",
            "illegal_inventory",
            "legal_inventory",
            "order_and_inventory",
            "queryable_stored",
            "full_order",
        )
    ):
        return "test_inventory_and_orders.py"
    return "test_misc_simulation.py"


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)

    first_test = next(i for i, line in enumerate(lines) if re.match(r"^def test_", line))
    preamble = "".join(lines[:first_test])

    tests: list[tuple[str, str]] = []
    i = first_test
    while i < len(lines):
        if re.match(r"^def test_", lines[i]):
            start = i
            i += 1
            while i < len(lines) and not re.match(r"^def test_", lines[i]):
                i += 1
            body = "".join(lines[start:i])
            name = re.match(r"^def (test_\w+)", lines[start]).group(1)
            tests.append((name, body))
        else:
            i += 1

    buckets: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for name, body in tests:
        buckets[classify(name)].append((name, body))

    harness_path = ROOT / "backend" / "tests" / "sim_test_harness.py"
    harness_path.write_text(
        '"""Shared imports, client, and helpers for simulation backend tests."""\n'
        "from __future__ import annotations\n\n" + preamble,
        encoding="utf-8",
    )
    print(f"wrote {harness_path.relative_to(ROOT)}")

    header = (
        '"""Thematic backend tests (split from former test_backend monolith)."""\n'
        "from __future__ import annotations\n\n"
        "from backend.tests.sim_test_harness import *  # noqa: F403\n"
    )

    for mod, items in sorted(buckets.items()):
        path = ROOT / "backend" / "tests" / mod
        content = header + "\n" + "\n".join(body.rstrip() + "\n\n" for _, body in items)
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)} ({len(items)} tests)")

    SRC.write_text(
        '"""Deprecated empty module — tests live in thematic modules under backend/tests/.\n\n'
        "See test_api_routes, test_inbound_flow, test_outbound_flow, test_fleet_and_battery,\n"
        "test_layout_and_nav, test_orchestration, test_workers_and_stations,\n"
        "test_inventory_and_orders (and sim_test_harness for shared setup).\n"
        '"""\n',
        encoding="utf-8",
    )
    print("cleared test_backend.py")
    print("total tests", len(tests), "modules", len(buckets))


if __name__ == "__main__":
    main()
