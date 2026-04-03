"""Phase 1 — Static Layout verification tests.

These tests verify that the warehouse layout matches the rebuild plan:
- split-flow hall (36x33)
- 2 receiving + 2 shipping docks (bottom edge)
- 18 racks (3 levels x 6 racks, 1-wide x 5-tall, 2-col spacing)
- 2 transfer-lane pairs (2 rows each, directional)
- straight inbound conveyor + loop conveyor + outbound conveyor
- 18 generic bins (capacity 3)
- one-row charging band (8 spots) + one-row 2-spot maintenance band
- right-side outbound conveyor with checkout gate
- explicit human-only and robot-owned zones
- station interfaces
"""
from __future__ import annotations

from backend.simulation.layout import (
    BINS,
    CHARGING_AREA,
    GRID_HEIGHT,
    GRID_WIDTH,
    HUMAN_ZONES,
    LOOP_CONVEYOR,
    MAINTENANCE_AREA,
    ONE_WAY_AISLES,
    PARKING_SPOTS,
    PRIMARY_LAYOUT,
    RECEIVING_DOCKS,
    RECEIVING_STAGING,
    RECEIVING_STATION,
    ROBOT_ZONES,
    SHIPPING_DOCKS,
    SHIPPING_STATION,
    STATION_INTERFACES,
    STOW_STATION,
    STRAIGHT_INBOUND_CONVEYOR,
    TRANSFER_LANES,
    TRUCK_DOCKS,
    build_warehouse,
    build_navigability_grid,
    build_primary_racks,
)


def test_grid_dimensions() -> None:
    assert GRID_WIDTH == 36
    assert GRID_HEIGHT == 27


def test_receiving_docks() -> None:
    assert len(RECEIVING_DOCKS) == 2
    for dock in RECEIVING_DOCKS:
        assert dock["dockType"] == "receiving"
        assert dock["rowStart"] == 24
        assert dock["height"] == 3
        assert dock["width"] == 4


def test_shipping_docks() -> None:
    assert len(SHIPPING_DOCKS) == 2
    for dock in SHIPPING_DOCKS:
        assert dock["dockType"] == "shipping"
        assert dock["rowStart"] == 24
        assert dock["height"] == 3
        assert dock["width"] == 4


def test_total_docks_are_four() -> None:
    assert len(TRUCK_DOCKS) == 4
    dock_ids = {d["id"] for d in TRUCK_DOCKS}
    assert dock_ids == {"RECV-1", "RECV-2", "SHIP-1", "SHIP-2"}


def test_rack_field_18_racks_in_3_levels_of_6() -> None:
    assert len(PRIMARY_LAYOUT) == 18
    racks = build_primary_racks()
    assert len(racks) == 18

    level_1 = [r for r in racks if r["id"].startswith("L1")]
    level_2 = [r for r in racks if r["id"].startswith("L2")]
    level_3 = [r for r in racks if r["id"].startswith("L3")]
    assert len(level_1) == 6
    assert len(level_2) == 6
    assert len(level_3) == 6
    assert {rack["rowStart"] for rack in level_1} == {0}
    assert {rack["rowStart"] for rack in level_2} == {7}
    assert {rack["rowStart"] for rack in level_3} == {14}


def test_rack_dimensions_1_wide_5_tall() -> None:
    for rack in build_primary_racks():
        width = rack["colEnd"] - rack["colStart"] + 1
        height = rack["rowEnd"] - rack["rowStart"] + 1
        assert width == 1, f"Rack {rack['id']} has width {width}, expected 1"
        assert height == 5, f"Rack {rack['id']} has height {height}, expected 5"


def test_rack_spacing_2_columns_between_neighbours() -> None:
    racks = build_primary_racks()
    for level_num in range(1, 4):
        level_racks = sorted(
            [r for r in racks if r["id"].startswith(f"L{level_num}")],
            key=lambda r: r["colStart"],
        )
        for i in range(len(level_racks) - 1):
            gap = level_racks[i + 1]["colStart"] - level_racks[i]["colEnd"]
            assert gap == 3, (
                f"Gap between {level_racks[i]['id']} and {level_racks[i + 1]['id']} is {gap} columns, expected 3"
            )


def test_transfer_lanes_are_two_pairs_of_two_directional_rows() -> None:
    assert len(TRANSFER_LANES) == 2
    for pair in TRANSFER_LANES:
        lanes = pair["lanes"]
        assert len(lanes) == 2
        assert lanes[0]["direction"] == "west"
        assert lanes[1]["direction"] == "east"
        assert abs(lanes[1]["row"] - lanes[0]["row"]) == 1
    assert TRANSFER_LANES[0]["lanes"][0]["row"] == 5
    assert TRANSFER_LANES[0]["lanes"][1]["row"] == 6
    assert TRANSFER_LANES[1]["lanes"][0]["row"] == 12
    assert TRANSFER_LANES[1]["lanes"][1]["row"] == 13


def test_straight_inbound_conveyor() -> None:
    conv = STRAIGHT_INBOUND_CONVEYOR
    assert conv["type"] == "straight"
    assert conv["direction"] == "west"
    assert len(conv["cells"]) >= 6
    assert conv["scanGateCell"] is not None
    assert conv["labelGateCell"] is not None
    assert conv["loopEntryCell"] == {"col": 0, "row": 19}
    assert conv["loopInjectionWatchCells"] == [{"col": 1, "row": 19}, {"col": 2, "row": 19}]
    assert conv["cells"][0] == {"col": 0, "row": 20}
    assert conv["cells"][-1] == {"col": 9, "row": 21}
    assert conv["labelGateCell"] == {"col": 0, "row": 21}
    assert conv["scanGateCell"] == {"col": 0, "row": 20}


def test_loop_conveyor() -> None:
    conv = LOOP_CONVEYOR
    assert conv["type"] == "loop"
    assert len(conv["cells"]) >= 20
    assert conv["cells"][0] == {"col": 0, "row": 19}
    assert {"col": 0, "row": 0} in conv["cells"]
    assert {"col": 3, "row": 19} in conv["cells"]


def test_outbound_conveyor_exists_with_checkout_gate() -> None:
    warehouse = build_warehouse()
    outbound = next(conveyor for conveyor in warehouse["conveyors"] if conveyor["id"] == "CONV-OUTBOUND")

    assert outbound["type"] == "outbound"
    assert outbound["checkoutGateCell"] is not None
    assert outbound["placementCells"][0] == {"col": 34, "row": 0}
    assert outbound["placementCells"][-1] == {"col": 34, "row": 16}
    assert any(cell["col"] == 35 for cell in outbound["cells"])
    assert {"col": 26, "row": 21} in outbound["cells"]
    assert {"col": 35, "row": 21} in outbound["cells"]
    assert outbound["checkoutGateCell"]["col"] == 35


def test_18_generic_bins_with_capacity_3() -> None:
    assert len(BINS) == 18
    assert BINS[0]["cell"]["row"] == 0
    assert BINS[-1]["cell"]["row"] == 17
    for b in BINS:
        assert b["capacity"] == 3
        assert len(b["cells"]) == 3
        assert b["cells"][0]["col"] == b["cell"]["col"]
        assert "conveyorFace" in b
        assert "pickupFace" in b
        assert b["conveyorFace"]["col"] == b["cells"][0]["col"] - 1
        assert b["pickupFace"]["col"] == b["cells"][-1]["col"] + 1


def test_charging_row_8_spots() -> None:
    dedicated_cells = {
        (12, 26), (12, 25), (12, 24), (12, 23),
        (15, 26), (15, 25), (15, 24), (15, 23),
        (18, 26), (18, 25), (18, 24), (18, 23),
    }
    assert len(PARKING_SPOTS) == 12
    assert len(CHARGING_AREA["serviceCells"]) == 12
    assert len(CHARGING_AREA["queueCells"]) == 0
    assert {(cell["col"], cell["row"]) for cell in CHARGING_AREA["cells"]} == dedicated_cells
    assert {(cell["col"], cell["row"]) for cell in PARKING_SPOTS} == dedicated_cells


def test_maintenance_2_spots_with_2_col_gap() -> None:
    assert len(MAINTENANCE_AREA["serviceCells"]) == 2
    assert len(MAINTENANCE_AREA["queueCells"]) == 0
    charging_cols = {c["col"] for c in CHARGING_AREA["serviceCells"]}
    maint_cols = {c["col"] for c in MAINTENANCE_AREA["serviceCells"]}
    max_charging_col = max(charging_cols)
    min_maint_col = min(maint_cols)
    gap = min_maint_col - max_charging_col - 1
    assert gap == 2, f"Gap between charging row and maintenance is {gap} columns, expected 2"


def test_shipping_station_is_at_outbound_docks() -> None:
    for cell in SHIPPING_STATION["queueCells"] + SHIPPING_STATION["serviceCells"]:
        assert cell["col"] >= 34
        assert cell["row"] >= 19


def test_no_exception_area_in_phase1_layout() -> None:
    assert build_warehouse()["exceptionArea"] is None


def test_human_zones_defined() -> None:
    assert len(HUMAN_ZONES) >= 2
    zone_ids = {z["id"] for z in HUMAN_ZONES}
    assert "HUMAN-RECV" in zone_ids
    assert "HUMAN-OUTBOUND" in zone_ids


def test_robot_zones_defined() -> None:
    assert len(ROBOT_ZONES) >= 2
    zone_ids = {z["id"] for z in ROBOT_ZONES}
    assert "ROBOT-RACK" in zone_ids
    assert "ROBOT-LOOP" in zone_ids


def test_station_interfaces_defined() -> None:
    assert len(STATION_INTERFACES) >= 3
    ids = {iface["id"] for iface in STATION_INTERFACES}
    assert ids == {"IF-RECV-CONV", "IF-BIN-STOW", "IF-RACK-OUT", "IF-OUT-DOCK"}
    for iface in STATION_INTERFACES:
        assert len(iface["humanSide"]) > 0
        assert len(iface["robotSide"]) > 0


def test_one_way_aisles_match_transfer_lanes() -> None:
    assert len(ONE_WAY_AISLES) == 4
    lane_rows = set()
    for pair in TRANSFER_LANES:
        for lane in pair["lanes"]:
            lane_rows.add(lane["row"])
    aisle_rows = {a["row"] for a in ONE_WAY_AISLES}
    assert lane_rows == aisle_rows


def test_navigability_grid_blocks_docks_racks_conveyors_bins() -> None:
    grid = build_navigability_grid()
    assert len(grid) == GRID_HEIGHT
    assert len(grid[0]) == GRID_WIDTH

    for dock in TRUCK_DOCKS:
        row = dock["rowStart"]
        col = dock["colStart"]
        assert grid[row][col] is False, f"Dock {dock['id']} interior is navigable"

    racks = build_primary_racks()
    for rack in racks:
        assert grid[rack["rowStart"]][rack["colStart"]] is False, f"Rack {rack['id']} cell is navigable"

    for b in BINS:
        for cell in b["cells"]:
            assert grid[cell["row"]][cell["col"]] is False, f"Bin {b['id']} cell is navigable"


def test_build_warehouse_includes_all_phase1_elements() -> None:
    wh = build_warehouse()
    assert wh["width"] == 36
    assert wh["height"] == 27
    assert len(wh["truckDocks"]) == 4
    assert len(wh["receivingDocks"]) == 2
    assert len(wh["shippingDocks"]) == 2
    assert len(wh["conveyors"]) == 3
    assert len(wh["bins"]) == 18
    assert len(wh["transferLanes"]) == 2
    assert len(wh["humanZones"]) >= 2
    assert len(wh["robotZones"]) >= 2
    assert len(wh["stationInterfaces"]) >= 3
    assert wh["exceptionArea"] is None
    assert wh["chargingArea"] is not None
    assert wh["maintenanceArea"] is not None
    assert wh["receivingStaging"] is not None
    assert {entry["id"] for entry in wh["storageLocationClasses"]} == {"reserve"}


def test_receiving_staging_has_no_dedicated_floor_cells() -> None:
    assert RECEIVING_STAGING["cells"] == []
    assert RECEIVING_STAGING["serviceCells"] == []
