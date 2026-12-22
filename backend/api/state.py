"""Process-global simulation and pre-run state shared by API routers."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.simulation.engine import WarehouseSimulation

simulation = WarehouseSimulation()


@dataclass
class PrerunState:
    active: bool = False
    ready: bool = False
    frames: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)


prerun = PrerunState()
