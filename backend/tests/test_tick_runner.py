"""Budgeted live tick runner — smoothness over perfect high-speed fidelity."""

from __future__ import annotations

from backend.api.tick_runner import (
    MAX_LIVE_SPEED,
    accumulate_desired_ticks,
    clamp_live_speed,
    run_budgeted_ticks,
)
from backend.app import simulation


def test_clamp_live_speed_caps_at_four() -> None:
    assert clamp_live_speed(20) == MAX_LIVE_SPEED
    assert clamp_live_speed(4) == 4.0
    assert clamp_live_speed(0.1) == 0.5
    assert clamp_live_speed(2) == 2.0


def test_set_speed_api_and_engine_respect_live_cap() -> None:
    simulation.set_speed(20)
    assert simulation.speed_multiplier == MAX_LIVE_SPEED
    simulation.set_speed(1)
    assert simulation.speed_multiplier == 1.0


def test_accumulate_desired_ticks_half_speed_every_other_interval() -> None:
    residual = 0.0
    desired, residual = accumulate_desired_ticks(0.5, residual)
    assert desired == 0
    assert residual == 0.5
    desired, residual = accumulate_desired_ticks(0.5, residual)
    assert desired == 1
    assert residual == 0.0


def test_accumulate_desired_ticks_four_x() -> None:
    desired, residual = accumulate_desired_ticks(4.0, 0.0)
    assert desired == 4
    assert residual == 0.0


def test_run_budgeted_ticks_stops_when_budget_exhausted() -> None:
    simulation.reset(seed=1)
    simulation.resume()
    # Zero budget → no ticks even if many requested.
    ran = run_budgeted_ticks(simulation, 50, budget_s=0.0)
    assert ran == 0


def test_run_budgeted_ticks_respects_pause() -> None:
    simulation.reset(seed=1)
    simulation.pause()
    tick_before = simulation.current_tick
    ran = run_budgeted_ticks(simulation, 5, budget_s=1.0)
    assert ran == 0
    assert simulation.current_tick == tick_before
    simulation.resume()


def test_run_budgeted_ticks_advances_when_budget_allows() -> None:
    simulation.reset(seed=1)
    simulation.resume()
    tick_before = simulation.current_tick
    ran = run_budgeted_ticks(simulation, 3, budget_s=1.0)
    assert ran == 3
    assert simulation.current_tick == tick_before + 3


def test_simulation_runner_offloads_ticks_via_to_thread() -> None:
    import inspect
    from backend.api.app import _simulation_runner

    source = inspect.getsource(_simulation_runner)
    assert "asyncio.to_thread" in source
    assert "live_runtime.run_budgeted" in source


def test_frame_returns_while_budgeted_tick_holds_the_lock(monkeypatch, client) -> None:
    import threading
    import time as time_mod

    from backend.api.live_runtime import live_runtime

    simulation.reset(seed=1)
    simulation.resume()
    live_runtime.invalidate()
    seeded = client.get("/frame")
    assert seeded.status_code == 200
    seeded_tick = seeded.json()["currentTick"]

    started = threading.Event()
    release = threading.Event()
    original = simulation.step_raw

    def slow_step(ticks: int = 1) -> None:
        started.set()
        assert release.wait(timeout=2.0)
        original(ticks)

    monkeypatch.setattr(simulation, "step_raw", slow_step)

    worker = threading.Thread(target=lambda: live_runtime.run_budgeted(1, budget_s=5.0), daemon=True)
    worker.start()
    assert started.wait(timeout=1.0)

    t0 = time_mod.perf_counter()
    response = client.get("/frame")
    elapsed = time_mod.perf_counter() - t0
    assert response.status_code == 200
    assert elapsed < 0.05
    assert response.json()["currentTick"] == seeded_tick

    release.set()
    worker.join(timeout=2.0)
    assert not worker.is_alive()
