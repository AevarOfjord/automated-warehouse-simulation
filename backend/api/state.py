"""Process-global simulation and pre-run state shared by API routers."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.domain.models import StudioAnalysisResponse
from backend.simulation.engine import WarehouseSimulation

simulation = WarehouseSimulation()

_analysis_cache: dict[str, StudioAnalysisResponse] = {}


@dataclass
class PrerunState:
    active: bool = False
    ready: bool = False
    frames: list[dict] = field(default_factory=list)


prerun = PrerunState()
