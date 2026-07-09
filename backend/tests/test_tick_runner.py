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
