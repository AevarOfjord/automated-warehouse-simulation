"""Live-sim gate: ticks run off the FastAPI loop; HTTP reads a published snapshot.

`step_raw` / `run_budgeted_ticks` hold `_tick_lock`. GET /frame never waits on
that lock for an 80ms budgeted tick — it returns the last consistent copy.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional, TypeVar

from backend.api.state import simulation
from backend.api.tick_runner import LIVE_TICK_BUDGET_S, run_budgeted_ticks

T = TypeVar("T")


class LiveRuntime:
    def __init__(self) -> None:
        self._tick_lock = threading.Lock()
        self._publish_lock = threading.Lock()
        self._frame: Optional[dict[str, Any]] = None
        self._dashboard: Optional[dict[str, Any]] = None

    def invalidate(self) -> None:
        with self._publish_lock:
            self._frame = None
            self._dashboard = None

    def _capture_frame(self) -> dict[str, Any]:
        snap = simulation.frame_snapshot()
        with self._publish_lock:
            self._frame = snap
        return snap

    def publish_frame(self) -> dict[str, Any]:
        acquired = self._tick_lock.acquire(blocking=False)
        if acquired:
            try:
                return self._capture_frame()
            finally:
                self._tick_lock.release()
        with self._publish_lock:
            if self._frame is not None:
                return self._frame
        return simulation.frame_snapshot()

    def run_budgeted(self, desired_ticks: int, budget_s: float = LIVE_TICK_BUDGET_S) -> int:
        with self._tick_lock:
            ran = run_budgeted_ticks(simulation, desired_ticks, budget_s=budget_s)
            self._capture_frame()
            return ran

    def read_frame(self) -> dict[str, Any]:
        """Consistent snapshot without waiting for an in-flight tick budget."""
        acquired = self._tick_lock.acquire(blocking=False)
        if acquired:
            try:
                return self._capture_frame()
            finally:
                self._tick_lock.release()
        with self._publish_lock:
            cached = self._frame
        if cached is not None:
            return cached
        return simulation.frame_snapshot()

    def read_dashboard(self) -> dict[str, Any]:
        acquired = self._tick_lock.acquire(blocking=False)
        if acquired:
            try:
                snap = simulation.dashboard_snapshot()
                self._dashboard = snap
                return snap
            finally:
                self._tick_lock.release()
        if self._dashboard is not None:
            return self._dashboard
        return simulation.dashboard_snapshot()

    def mutate(self, action: Callable[[], T]) -> tuple[T, dict[str, Any]]:
        with self._tick_lock:
            result = action()
            snap = self._capture_frame()
            return result, snap

    def mutate_frame(self, action: Callable[[], Any]) -> dict[str, Any]:
        _result, snap = self.mutate(action)
        return snap

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        with self._tick_lock:
            try:
                yield
            finally:
                self._capture_frame()


live_runtime = LiveRuntime()
