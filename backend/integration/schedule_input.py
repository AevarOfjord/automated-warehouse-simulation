from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from backend.integration.facility_config import FacilityConfig


class ScheduleInputShift(BaseModel):
    """Describes the workload for one shift (morning, day, or evening)."""

    shift_name: str = Field(description="Shift identifier: 'morning', 'day', or 'evening'")
    inbound_trucks: int = Field(default=2, ge=0, le=50, description="Number of inbound trucks this shift")
    inbound_manifest_size_avg: int = Field(default=11, ge=1, le=200, description="Average packages per inbound truck")
    outbound_orders: int = Field(default=9, ge=0, le=500, description="Outbound orders to fulfill this shift")
    outbound_lines_per_order_avg: float = Field(default=1.8, gt=0, le=20, description="Average line items per order")
    shipping_waves: int = Field(default=1, ge=0, le=10, description="Number of outbound shipping wave releases")


class ScheduleInput(BaseModel):
    """Full inbound/outbound schedule across all shifts in a simulated day."""

    shifts: list[ScheduleInputShift] = Field(
        default_factory=lambda: [
            ScheduleInputShift(shift_name="morning", inbound_trucks=2, outbound_orders=8, shipping_waves=1),
            ScheduleInputShift(shift_name="day", inbound_trucks=3, outbound_orders=10, shipping_waves=2),
            ScheduleInputShift(shift_name="evening", inbound_trucks=2, outbound_orders=9, shipping_waves=2),
        ],
        description="One entry per shift. 1–3 shifts supported.",
    )

    # ── Arrival timing ────────────────────────────────────────────────────────
    inbound_mean_seconds: float = Field(
        default=5.5, gt=0,
        description="Mean inter-arrival time between inbound packages (exponential distribution)",
    )
    outbound_mean_seconds: float = Field(
        default=4.5, gt=0,
        description="Mean inter-arrival time between outbound order releases",
    )

    @model_validator(mode="after")
    def validate_shifts(self) -> ScheduleInput:
        if not 1 <= len(self.shifts) <= 3:
            raise ValueError("shifts must contain 1 to 3 entries")
        return self

    def total_inbound_trucks(self) -> int:
        return sum(s.inbound_trucks for s in self.shifts)

    def total_outbound_orders(self) -> int:
        return sum(s.outbound_orders for s in self.shifts)

    def trucks_per_shift_tuple(self) -> tuple[int, ...]:
        """Returns truck counts in (morning, day, evening) order, padding with 0 if fewer than 3 shifts."""
        counts = [s.inbound_trucks for s in self.shifts]
        while len(counts) < 3:
            counts.append(0)
        return tuple(counts[:3])

    def orders_per_shift_tuple(self) -> tuple[int, ...]:
        counts = [s.outbound_orders for s in self.shifts]
        while len(counts) < 3:
            counts.append(0)
        return tuple(counts[:3])

    def waves_per_shift_tuple(self) -> tuple[int, ...]:
        counts = [s.shipping_waves for s in self.shifts]
        while len(counts) < 3:
            counts.append(0)
        return tuple(counts[:3])


class CustomerInput(BaseModel):
    """Complete customer input: facility description + inbound/outbound schedule.

    This is the top-level payload for POST /studio/analyze and POST /studio/validate.
    """

    facility: FacilityConfig = Field(default_factory=FacilityConfig)
    schedule: ScheduleInput = Field(default_factory=ScheduleInput)
    session_id: Optional[str] = Field(
        default=None,
        description="Optional client-provided session ID for result caching. Auto-generated if omitted.",
    )

    def resolved_session_id(self) -> str:
        return self.session_id or str(uuid.uuid4())
