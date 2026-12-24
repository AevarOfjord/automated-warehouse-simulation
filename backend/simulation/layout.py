from __future__ import annotations

from copy import deepcopy

GRID_WIDTH = 36
GRID_HEIGHT = 27
CELL_SIZE = 24
AXIS_MARGIN = 20
CANVAS_WIDTH = GRID_WIDTH * CELL_SIZE + AXIS_MARGIN * 2
CANVAS_HEIGHT = GRID_HEIGHT * CELL_SIZE + AXIS_MARGIN * 2

# ---------------------------------------------------------------------------
# Rack field: 18 racks total — 3 levels x 6 racks per level.
# Each rack is 1 column wide and 5 rows tall.
# Two empty columns separate neighbouring racks within a level.
# ---------------------------------------------------------------------------

RACK_COLS = [13, 16, 19, 22, 25, 28]

LEVEL_1_ROW_START = 0
LEVEL_2_ROW_START = 7
LEVEL_3_ROW_START = 14

_LEVEL_ROW_STARTS = [LEVEL_1_ROW_START, LEVEL_2_ROW_START, LEVEL_3_ROW_START]

PRIMARY_LAYOUT: list[tuple[str, str, str, int, int, int, str]] = []
_rack_index = 0
for _level_num, _row_start in enumerate(_LEVEL_ROW_STARTS, 1):
    for _rack_num, _col in enumerate(RACK_COLS, 1):
        _rack_index += 1
        PRIMARY_LAYOUT.append(
            (
                f"L{_level_num}R{_rack_num}",
                f"L{_level_num}-R{_rack_num}",
                "",
                _col,
                _row_start,
                _rack_index,
                "reserve",
            )
        )

BUFFER_LAYOUT: list[tuple[str, str, int, int, str]] = []

# ---------------------------------------------------------------------------
# Transfer-lane pairs — two 2-row directional separators between rack levels.
# Row pattern: first row moves west, second moves east.
# ---------------------------------------------------------------------------

TRANSFER_LANES = [
    {
        "id": "LANE-PAIR-1",
        "label": "Transfer Lane Pair 1",
        "lanes": [
            {"row": 5, "colStart": 12, "colEnd": 29, "direction": "west"},
            {"row": 6, "colStart": 12, "colEnd": 29, "direction": "east"},
        ],
    },
    {
        "id": "LANE-PAIR-2",
        "label": "Transfer Lane Pair 2",
        "lanes": [
            {"row": 12, "colStart": 12, "colEnd": 29, "direction": "west"},
            {"row": 13, "colStart": 12, "colEnd": 29, "direction": "east"},
        ],
    },
]

# ---------------------------------------------------------------------------
# Conveyors
# ---------------------------------------------------------------------------

STRAIGHT_INBOUND_CONVEYOR = {
    "id": "CONV-INBOUND",
    "label": "Inbound Conveyor",
    "type": "straight",
    "cells": [
        {"col": 0, "row": 20},
        {"col": 0, "row": 21},
        {"col": 1, "row": 21},
        {"col": 2, "row": 21},
        {"col": 3, "row": 21},
        {"col": 4, "row": 21},
        {"col": 5, "row": 21},
        {"col": 6, "row": 21},
        {"col": 7, "row": 21},
        {"col": 8, "row": 21},
        {"col": 9, "row": 21},
    ],
    "direction": "west",
    "labelGateCell": {"col": 0, "row": 21},
    "scanGateCell": {"col": 0, "row": 20},
    "loopEntryCell": {"col": 0, "row": 19},
    "loopInjectionWatchCells": [{"col": 1, "row": 19}, {"col": 2, "row": 19}],
}

LOOP_CONVEYOR = {
    "id": "CONV-LOOP",
    "label": "Loop Conveyor",
    "type": "loop",
    "cells": (
        [{"col": 0, "row": 19}]
        + [{"col": 0, "row": r} for r in range(18, -1, -1)]
        + [{"col": c, "row": 0} for c in range(1, 4)]
        + [{"col": 3, "row": r} for r in range(1, 20)]
        + [{"col": c, "row": 19} for c in range(2, 0, -1)]
    ),
}

OUTBOUND_CONVEYOR = {
    "id": "CONV-OUTBOUND",
    "label": "Outbound Conveyor",
    "type": "outbound",
    "cells": [{"col": 35, "row": r} for r in range(0, 22)] + [{"col": c, "row": 21} for c in range(26, 35)],
    "placementCells": [{"col": 34, "row": r} for r in range(0, 17)],
    "direction": "south",
    "checkoutGateCell": {"col": 35, "row": 20},
}

# ---------------------------------------------------------------------------
# 18 generic bins attached along the inner edge of the left-wall loop.
# Bins sit immediately to the right of the loop's inner vertical lane.
# ---------------------------------------------------------------------------

BINS = [
    {
        "id": f"BIN-{i + 1}",
        "label": f"Bin {i + 1}",
        "cell": {"col": 4, "row": i},
        "cells": [{"col": c, "row": i} for c in range(4, 7)],
        "capacity": 3,
        "conveyorFace": {"col": 3, "row": i},
        "pickupFace": {"col": 7, "row": i},
    }
    for i in range(18)
]

# ---------------------------------------------------------------------------
# Docks — 2 receiving (left) + 2 shipping (right), all at the bottom edge.
# ---------------------------------------------------------------------------


def _dock_template(dock_id: str, label: str, dock_type: str, col_start: int) -> dict:
    return {
        "id": dock_id,
        "label": label,
        "dockType": dock_type,
        "colStart": col_start,
        "rowStart": 24,
        "width": 4,
        "height": 3,
        "handoffCells": [{"col": col_start + offset, "row": 23} for offset in range(4)],
        "serviceCells": [{"col": col_start + offset, "row": 22} for offset in range(4)],
    }


RECEIVING_DOCKS = [
    _dock_template("RECV-1", "R1", "receiving", 1),
    _dock_template("RECV-2", "R2", "receiving", 6),
]

SHIPPING_DOCKS = [
    _dock_template("SHIP-1", "S1", "shipping", 26),
    _dock_template("SHIP-2", "S2", "shipping", 31),
]

TRUCK_DOCKS = RECEIVING_DOCKS + SHIPPING_DOCKS

# ---------------------------------------------------------------------------
# Charging / home cells — one dedicated spot per robot, in vertical stacks of four.
# The first three stacks serve the default fleet. Larger fleets open the other three.
# ---------------------------------------------------------------------------

DEFAULT_FLEET_SIZE = 12
MIN_FLEET_SIZE = 4
_CHARGE_STACK_COLS = (12, 15, 18, 21, 24, 10)
_CHARGE_STACK_ROWS = (26, 25, 24, 23)
ALL_CHARGE_HOME_CELLS = [{"col": col, "row": row} for col in _CHARGE_STACK_COLS for row in _CHARGE_STACK_ROWS]
MAX_FLEET_SIZE = len(ALL_CHARGE_HOME_CELLS)
CHARGE_HOME_CELLS = ALL_CHARGE_HOME_CELLS[:DEFAULT_FLEET_SIZE]

CHARGING_AREA = {
    "label": "Charging",
    "cells": deepcopy(CHARGE_HOME_CELLS),
    "serviceCells": deepcopy(CHARGE_HOME_CELLS),
    "queueCells": [],
}

# ---------------------------------------------------------------------------
# Maintenance — 2 spots to the right of the charging row, 2-column gap.
# ---------------------------------------------------------------------------

MAINTENANCE_AREA = {
    "label": "Maintenance",
    "cells": [{"col": c, "row": 26} for c in range(22, 24)],
    "serviceCells": [{"col": c, "row": 26} for c in range(22, 24)],
    "queueCells": [],
}

# ---------------------------------------------------------------------------
# Parking / robot home spots — identical to dedicated charging service cells.
# ---------------------------------------------------------------------------

PARKING_SPOTS = deepcopy(CHARGE_HOME_CELLS)

# ---------------------------------------------------------------------------
# Receiving staging — internal queue state only; no dedicated floor strip.
# ---------------------------------------------------------------------------

RECEIVING_STAGING = {
    "label": "Receiving staging",
    "cells": [],
    "serviceCells": [],
}

# ---------------------------------------------------------------------------
# One-way aisles (transfer lanes are the only one-way corridors).
# ---------------------------------------------------------------------------

ONE_WAY_AISLES = [
    {"row": 5, "colStart": 12, "colEnd": 29, "direction": "west"},
    {"row": 6, "colStart": 12, "colEnd": 29, "direction": "east"},
    {"row": 12, "colStart": 12, "colEnd": 29, "direction": "west"},
    {"row": 13, "colStart": 12, "colEnd": 29, "direction": "east"},
]

# ---------------------------------------------------------------------------
# Choke points — transfer-lane entry/exit edges.
# ---------------------------------------------------------------------------

TRANSFER_LANE_CHOKE_POINTS = [
    {"col": 12, "row": 5},
    {"col": 12, "row": 6},
    {"col": 29, "row": 5},
    {"col": 29, "row": 6},
    {"col": 12, "row": 12},
    {"col": 12, "row": 13},
    {"col": 29, "row": 12},
    {"col": 29, "row": 13},
]

OUTBOUND_HOTSPOT_CHOKE_POINTS = (
    [{"col": 34, "row": r} for r in range(0, 17)]
    + [{"col": 33, "row": r} for r in range(12, 16)]
    + [{"col": 34, "row": r} for r in range(18, 22)]
)

SUPPORT_APPROACH_CHOKE_POINTS = [
    *({"col": c, "row": 25} for c in list(range(12, 20)) + list(range(22, 24))),
    *({"col": 11, "row": row} for row in range(23, 27)),
    *({"col": 14, "row": row} for row in range(23, 27)),
    *({"col": 17, "row": row} for row in range(23, 27)),
    {"col": 21, "row": 26},
]

CHOKE_POINTS = [
    *TRANSFER_LANE_CHOKE_POINTS,
    *OUTBOUND_HOTSPOT_CHOKE_POINTS,
    *SUPPORT_APPROACH_CHOKE_POINTS,
]

# ---------------------------------------------------------------------------
# Slow zones
# ---------------------------------------------------------------------------

SLOW_ZONES = []

# ---------------------------------------------------------------------------
# Stations — queue cells face the robot side; service cells face the worker.
# ---------------------------------------------------------------------------

RECEIVING_STATION = {
    "queueCells": [{"col": c, "row": 21} for c in range(6, 10)],
    "serviceCells": [{"col": c, "row": 22} for c in range(6, 10)],
}

STOW_STATION = {
    "queueCells": [{"col": 8, "row": r} for r in range(5, 9)],
    "serviceCells": [{"col": 9, "row": r} for r in range(5, 9)],
}

PICK_STATION = {
    "queueCells": [{"col": 33, "row": r} for r in range(12, 16)],
    "serviceCells": [{"col": 32, "row": r} for r in range(12, 16)],
}

PACK_STATION = {
    "queueCells": [{"col": 34, "row": r} for r in range(18, 22)],
    "serviceCells": [{"col": 35, "row": r} for r in range(18, 22)],
}

SHIPPING_STATION = {
    "queueCells": [{"col": 34, "row": r} for r in range(19, 23)],
    "serviceCells": [{"col": 35, "row": r} for r in range(19, 23)],
}

EXCEPTION_STATION = {
    "queueCells": [{"col": 34, "row": r} for r in range(19, 23)],
    "serviceCells": [{"col": 35, "row": r} for r in range(19, 23)],
}

# ---------------------------------------------------------------------------
# Zone ownership — explicit human-only and robot-owned zones.
# ---------------------------------------------------------------------------

HUMAN_ZONES = [
    {
        "id": "HUMAN-RECV",
        "label": "Receiving dock zone",
        "cells": [{"col": c, "row": r} for r in range(22, 27) for c in range(0, 10)],
    },
    {
        "id": "HUMAN-OUTBOUND",
        "label": "Outbound dock zone",
        "cells": [{"col": c, "row": r} for r in range(22, 27) for c in range(26, 38)],
    },
]

ROBOT_ZONES = [
    {
        "id": "ROBOT-RACK",
        "label": "Rack field",
        "cells": [{"col": c, "row": r} for r in range(0, 18) for c in range(9, 27)],
    },
    {
        "id": "ROBOT-LOOP",
        "label": "Loop and bin area",
        "cells": [{"col": c, "row": r} for r in range(0, 22) for c in range(0, 7)],
    },
    {
        "id": "ROBOT-CORRIDOR",
        "label": "Robot travel corridor",
        "cells": [{"col": c, "row": r} for r in range(0, 23) for c in range(27, 35)],
    },
]

# ---------------------------------------------------------------------------
# Station interfaces — explicit boundary cells between human and robot zones.
# ---------------------------------------------------------------------------

STATION_INTERFACES = [
    {
        "id": "IF-RECV-CONV",
        "label": "Receiving \u2192 Conveyor",
        "humanSide": [{"col": c, "row": 22} for c in range(6, 10)],
        "robotSide": [{"col": c, "row": 21} for c in range(6, 10)],
    },
    {
        "id": "IF-BIN-STOW",
        "label": "Bin \u2192 Rack handoff",
        "humanSide": [{"col": 7, "row": r} for r in range(5, 9)],
        "robotSide": [{"col": 8, "row": r} for r in range(5, 9)],
    },
    {
        "id": "IF-RACK-OUT",
        "label": "Rack \u2192 Outbound conveyor",
        "humanSide": [{"col": 33, "row": r} for r in range(12, 16)],
        "robotSide": [{"col": 32, "row": r} for r in range(12, 16)],
    },
    {
        "id": "IF-OUT-DOCK",
        "label": "Outbound conveyor \u2192 Dock",
        "humanSide": [{"col": c, "row": 22} for c in range(26, 30)],
        "robotSide": [{"col": c, "row": 21} for c in range(26, 30)],
    },
]

EXCEPTION_AREA = None


# ---------------------------------------------------------------------------
# Rack / slot builder helpers
# ---------------------------------------------------------------------------


def _slot_template(
    rack_id: str,
    rack_label: str,
    row_start: int,
    col_start: int,
    item_type: str,
    location_class: str,
    index: int,
) -> dict:
    row = row_start + index
    return {
        "id": f"{rack_id}-{index + 1}",
        "rackId": rack_id,
        "label": f"{rack_label}-{index + 1}",
        "index": index,
        "itemType": item_type,
        "packageId": None,
        "reserved": False,
        "reservedPackageId": "",
        "visualCell": {"col": col_start, "row": row},
        "cell": {"col": col_start, "row": row},
        "accessCells": [{"col": col_start - 1, "row": row}, {"col": col_start + 1, "row": row}],
        "locationClass": location_class,
    }


def _rack_template(
    rack_id: str,
    label: str,
    item_type: str,
    col_start: int,
    row_start: int,
    popularity_rank: int,
    location_class: str,
    *,
    is_buffer: bool = False,
) -> dict:
    slots = [_slot_template(rack_id, label, row_start, col_start, item_type, location_class, index) for index in range(5)]
    return {
        "id": rack_id,
        "label": label,
        "itemType": item_type,
        "homeItemType": item_type,
        "positionId": label,
        "popularityRank": popularity_rank,
        "index": popularity_rank,
        "colStart": col_start,
        "rowStart": row_start,
        "colEnd": col_start,
        "rowEnd": row_start + 4,
        "distanceToTruckDock": 0,
        "isBuffer": is_buffer,
        "locationClass": location_class,
        "stockLevel": 0,
        "slots": slots,
    }


def build_primary_racks() -> list[dict]:
    return [
        _rack_template(rack_id, label, item_type, col, row, popularity_rank, location_class)
        for rack_id, label, item_type, col, row, popularity_rank, location_class in PRIMARY_LAYOUT
    ]


def build_buffer_racks() -> list[dict]:
    return []


def _choke_points_for(home_cells: list[dict]) -> list[dict]:
    """The fixed choke points, plus the lane beside each charging stack that a larger fleet opens."""
    extra_homes = home_cells[DEFAULT_FLEET_SIZE:]
    navigability = build_navigability_grid()
    choke_points = [cell for cell in CHOKE_POINTS if cell not in extra_homes]
    for home in extra_homes:
        lane_cell = {"col": home["col"] - 1, "row": home["row"]}
        if navigability[lane_cell["row"]][lane_cell["col"]] and lane_cell not in choke_points:
            choke_points.append(lane_cell)
    return deepcopy(choke_points)


def build_warehouse(fleet_size: int = DEFAULT_FLEET_SIZE) -> dict:
    """The floor for a fleet of this size. Only the charging spots and the lanes beside them differ."""
    if not MIN_FLEET_SIZE <= fleet_size <= MAX_FLEET_SIZE:
        raise ValueError(f"fleet size must be between {MIN_FLEET_SIZE} and {MAX_FLEET_SIZE}, got {fleet_size}")
    home_cells = ALL_CHARGE_HOME_CELLS[:fleet_size]
    return {
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "cellSize": CELL_SIZE,
        "canvasWidth": CANVAS_WIDTH,
        "canvasHeight": CANVAS_HEIGHT,
        "truckDocks": deepcopy(TRUCK_DOCKS),
        "receivingDocks": deepcopy(RECEIVING_DOCKS),
        "shippingDocks": deepcopy(SHIPPING_DOCKS),
        "receivingStaging": deepcopy(RECEIVING_STAGING),
        "chargingArea": {**CHARGING_AREA, "cells": deepcopy(home_cells), "serviceCells": deepcopy(home_cells), "queueCells": []},
        "maintenanceArea": deepcopy(MAINTENANCE_AREA),
        "oneWayAisles": deepcopy(ONE_WAY_AISLES),
        "chokePoints": _choke_points_for(home_cells),
        "parkingSpots": deepcopy(home_cells),
        "storageLocationClasses": [{"id": "reserve", "label": "Reserve"}],
        "slowZones": deepcopy(SLOW_ZONES),
        "conveyors": [deepcopy(STRAIGHT_INBOUND_CONVEYOR), deepcopy(LOOP_CONVEYOR), deepcopy(OUTBOUND_CONVEYOR)],
        "bins": deepcopy(BINS),
        "transferLanes": deepcopy(TRANSFER_LANES),
        "humanZones": deepcopy(HUMAN_ZONES),
        "robotZones": deepcopy(ROBOT_ZONES),
        "stationInterfaces": deepcopy(STATION_INTERFACES),
        "exceptionArea": None,
    }


def build_navigability_grid() -> list[list[bool]]:
    grid = [[True for _ in range(GRID_WIDTH)] for _ in range(GRID_HEIGHT)]

    for rack in build_primary_racks():
        for row in range(rack["rowStart"], rack["rowEnd"] + 1):
            for col in range(rack["colStart"], rack["colEnd"] + 1):
                grid[row][col] = False

    for dock in TRUCK_DOCKS:
        for row in range(dock["rowStart"], dock["rowStart"] + dock["height"]):
            for col in range(dock["colStart"], dock["colStart"] + dock["width"]):
                grid[row][col] = False
        for cell in dock["handoffCells"]:
            grid[cell["row"]][cell["col"]] = False

    for cell in RECEIVING_STAGING["cells"]:
        grid[cell["row"]][cell["col"]] = False

    for bin_def in BINS:
        for cell in bin_def.get("cells", [bin_def["cell"]]):
            grid[cell["row"]][cell["col"]] = False

    for cell in LOOP_CONVEYOR["cells"]:
        grid[cell["row"]][cell["col"]] = False

    for cell in STRAIGHT_INBOUND_CONVEYOR["cells"]:
        grid[cell["row"]][cell["col"]] = False

    for cell in OUTBOUND_CONVEYOR["cells"]:
        grid[cell["row"]][cell["col"]] = False

    return grid
