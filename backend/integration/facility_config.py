from __future__ import annotations

from pydantic import BaseModel, Field


class FacilityConfig(BaseModel):
    """Describes a customer's physical warehouse for simulation and ROI analysis.

    Defaults match the current demo facility so all existing endpoints remain
    unaffected when no customer config is provided.
    """

    # ── Grid ─────────────────────────────────────────────────────────────────
    grid_width: int = Field(default=36, ge=10, le=200, description="Warehouse grid width in cells")
    grid_height: int = Field(default=27, ge=10, le=200, description="Warehouse grid height in cells")
    cell_size_ft: float = Field(default=8.0, gt=0, description="Real-world size of one grid cell in feet")

    # ── Storage ───────────────────────────────────────────────────────────────
    rack_count: int = Field(default=18, ge=1, le=500, description="Total number of storage racks")
    rack_levels: int = Field(default=3, ge=1, le=6, description="Vertical rack levels (aisle groups)")
    slots_per_rack: int = Field(default=5, ge=1, le=20, description="Storage slots per rack")

    # ── Docks ─────────────────────────────────────────────────────────────────
    receiving_dock_count: int = Field(default=2, ge=1, le=20, description="Inbound receiving docks")
    shipping_dock_count: int = Field(default=2, ge=1, le=20, description="Outbound shipping docks")

    # ── Floor staff (used in manual baseline simulation) ─────────────────────
    picker_count: int = Field(default=4, ge=0, le=200, description="Pickers in manual operation")
    receiver_count: int = Field(default=2, ge=0, le=50, description="Receiving staff in manual operation")
    packer_count: int = Field(default=2, ge=0, le=50, description="Pack station workers in manual operation")
    shipper_count: int = Field(default=1, ge=0, le=50, description="Shipping dock staff in manual operation")

    # ── SKU catalog ───────────────────────────────────────────────────────────
    sku_count: int = Field(default=10, ge=1, le=100, description="Number of distinct SKU types")
    sku_velocity_distribution: list[float] = Field(
        default_factory=list,
        description="Normalized popularity weights per SKU (len must equal sku_count if provided)",
    )

    # ── Business parameters (used in ROI calculator) ─────────────────────────
    labor_cost_per_hour_usd: float = Field(default=22.0, gt=0, description="Fully-loaded hourly labor cost in USD")
    operating_hours_per_day: float = Field(default=16.0, gt=0, le=24, description="Daily operating hours")
    days_per_year: float = Field(default=250.0, gt=0, le=365, description="Operating days per year")
    avg_order_value_usd: float = Field(default=85.0, gt=0, description="Average customer order value in USD")

    # ── Robot fleet (populated by recommender, or provided directly) ──────────
    robot_count: int = Field(default=0, ge=0, le=500, description="Target robot count (0 = auto-recommend)")

    def velocity_weights(self) -> list[float]:
        """Return per-SKU velocity weights, generating a default if not provided."""
        if self.sku_velocity_distribution and len(self.sku_velocity_distribution) == self.sku_count:
            return self.sku_velocity_distribution
        # Default: first SKU is most popular, each subsequent SKU ~15% less popular
        weights = [max(1.0, 100.0 * (0.85 ** i)) for i in range(self.sku_count)]
        total = sum(weights)
        return [w / total for w in weights]

    def floor_area_sqft(self) -> float:
        return self.grid_width * self.grid_height * self.cell_size_ft ** 2

    def total_storage_slots(self) -> int:
        return self.rack_count * self.slots_per_rack
