"""Pytest fixtures shared across backend tests."""

from __future__ import annotations

import os

# Native planner is optional; tests must be deterministic without the .so/.pyd.
os.environ.setdefault("WAREHOUSE_USE_NATIVE_PLANNER", "0")

import pytest
from fastapi.testclient import TestClient

from backend.app import app, simulation
from backend.api.live_runtime import live_runtime


@pytest.fixture(autouse=True)
def _reset_shared_simulation():
    """Reset the process-global simulation before every test (pytest function scope)."""
    simulation.reset()
    live_runtime.invalidate()
    yield
    simulation.close()


@pytest.fixture
def sim():
    """Alias for tests that request the simulation fixture explicitly."""
    return simulation


@pytest.fixture
def client():
    """HTTP client bound to the shared app (uses the same global simulation)."""
    return TestClient(app)
