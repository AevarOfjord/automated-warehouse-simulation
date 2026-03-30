from __future__ import annotations

from copy import deepcopy

GRID_WIDTH = 46
GRID_HEIGHT = 19
CELL_SIZE = 24
CANVAS_WIDTH = GRID_WIDTH * CELL_SIZE
CANVAS_HEIGHT = GRID_HEIGHT * CELL_SIZE

PRIMARY_LAYOUT = [
    ("A1", "A-1", "A", 4, 0, 1, "reserve"),
    ("B1", "B-1", "B", 8, 0, 2, "reserve"),
    ("C1", "C-1", "C", 12, 0, 3, "reserve"),
    ("D1", "D-1", "D", 16, 0, 4, "reserve"),
    ("E1", "E-1", "E", 20, 0, 5, "reserve"),
    ("F1", "F-1", "F", 24, 0, 6, "reserve"),
    ("G1", "G-1", "G", 28, 0, 7, "reserve"),
    ("H1", "H-1", "H", 32, 0, 8, "reserve"),
    ("A2", "A-2", "I", 4, 7, 9, "fast_pick"),
    ("B2", "B-2", "J", 8, 7, 10, "fast_pick"),
    ("C2", "C-2", "A", 12, 7, 11, "fast_pick"),
    ("D2", "D-2", "B", 16, 7, 12, "fast_pick"),
    ("E2", "E-2", "D", 20, 7, 13, "fast_pick"),
    ("F2", "F-2", "E", 24, 7, 14, "fast_pick"),
    ("G2", "G-2", "F", 28, 7, 15, "fast_pick"),
    ("H2", "H-2", "G", 32, 7, 16, "fast_pick"),
]

BUFFER_LAYOUT = [
    ("BUF1", "BUF-1", 36, 0, "overflow"),
    ("BUF2", "BUF-2", 40, 0, "quarantine"),
    ("BUF3", "BUF-3", 36, 7, "overflow"),
    ("BUF4", "BUF-4", 40, 7, "exception_inventory"),
]


def _truck_dock_template(index: int, col_start: int) -> dict:
    return {
        "id": f"DOCK-{index}",
        "label": f"D{index}",
        "colStart": col_start,
        "rowStart": 16,
        "width": 4,
        "height": 3,
        "handoffCells": [{"col": col_start + offset, "row": 15} for offset in range(4)],
        "serviceCells": [{"col": col_start + offset, "row": 14} for offset in range(4)],
    }


TRUCK_DOCKS = [
    _truck_dock_template(1, 5),
    _truck_dock_template(2, 13),
    _truck_dock_template(3, 21),
    _truck_dock_template(4, 29),
    _truck_dock_template(5, 37),
]

PARKING_SPOTS = (
    [{"col": 1, "row": row} for row in range(0, 5)]
    + [{"col": 44, "row": row} for row in range(1, 6)]
)

RECEIVING_STAGING = {
    "label": "Receiving staging",
    "cells": [{"col": dock["colStart"] + offset, "row": 13} for dock in TRUCK_DOCKS for offset in range(4)],
    "serviceCells": [{"col": dock["colStart"] + offset, "row": 12} for dock in TRUCK_DOCKS for offset in range(4)],
}

CHARGING_AREA = {
    "label": "Charging",
    "cells": [{"col": 45, "row": row} for row in range(4, 14)],
    "serviceCells": [{"col": 45, "row": row} for row in range(4, 9)],
    "queueCells": [{"col": 45, "row": row} for row in range(9, 14)],
}

MAINTENANCE_AREA = {
    "label": "Maintenance",
    "cells": [{"col": 0, "row": row} for row in range(7, 12)],
    "serviceCells": [{"col": 0, "row": row} for row in range(7, 10)],
    "queueCells": [{"col": 0, "row": row} for row in range(10, 12)],
}

ONE_WAY_AISLES = [
    {"row": 5, "colStart": 4, "colEnd": 41, "direction": "east"},
    {"row": 6, "colStart": 4, "colEnd": 41, "direction": "west"},
]

CHOKE_POINTS = [
    {"col": 18, "row": 5},
    {"col": 18, "row": 6},
    {"col": 26, "row": 5},
    {"col": 26, "row": 6},
    {"col": 34, "row": 5},
    {"col": 34, "row": 6},
]

WORKER_PRIORITY_CROSSINGS = [
    {
        "id": "CROSS-1",
        "label": "West crossing",
        "cells": [{"col": 10, "row": row} for row in range(11, 15)],
        "bufferCells": [{"col": col, "row": row} for row in range(11, 15) for col in (9, 11)],
    },
    {
        "id": "CROSS-2",
        "label": "Central-west crossing",
        "cells": [{"col": 18, "row": row} for row in range(11, 15)],
        "bufferCells": [{"col": col, "row": row} for row in range(11, 15) for col in (17, 19)],
    },
    {
        "id": "CROSS-3",
        "label": "Central-east crossing",
        "cells": [{"col": 26, "row": row} for row in range(11, 15)],
        "bufferCells": [{"col": col, "row": row} for row in range(11, 15) for col in (25, 27)],
    },
    {
        "id": "CROSS-4",
        "label": "East crossing",
        "cells": [{"col": 34, "row": row} for row in range(11, 15)],
        "bufferCells": [{"col": col, "row": row} for row in range(11, 15) for col in (33, 35)],
    },
]

SLOW_ZONES = [
    {
        "id": "ZONE-STATION",
        "label": "Station apron",
        "cells": [{"col": col, "row": row} for row in range(11, 15) for col in range(4, 41)],
    },
]

SHARED_AREAS = [
    {
        "id": "AREA-STATIONS",
        "label": "Worker handoff corridor",
        "cells": [{"col": col, "row": row} for row in range(11, 15) for col in range(4, 41)],
    },
]


# Station constants — each station occupies one dock block's column range.
# Queue cells are at row 13 (staging row), service cells at row 12.
# All five stations sit in the dock approach corridor. Moving them out of this
# zone requires the grid expansion in A3 (46×19 is too tight: rows 7-11 are
# occupied by the lower rack group, leaving only this corridor with contiguous space).
RECEIVING_STATION = {
    "queueCells": [{"col": col, "row": 13} for col in range(5, 9)],
    "serviceCells": [{"col": col, "row": 12} for col in range(5, 9)],
}
STOW_STATION = {
    "queueCells": [{"col": col, "row": 13} for col in range(13, 17)],
    "serviceCells": [{"col": col, "row": 12} for col in range(13, 17)],
}
PICK_STATION = {
    "queueCells": [{"col": col, "row": 13} for col in range(21, 25)],
    "serviceCells": [{"col": col, "row": 12} for col in range(21, 25)],
}
PACK_STATION = {
    "queueCells": [{"col": col, "row": 13} for col in range(29, 33)],
    "serviceCells": [{"col": col, "row": 12} for col in range(29, 33)],
}
SHIPPING_STATION = {
    "queueCells": [{"col": col, "row": 13} for col in range(37, 41)],
    "serviceCells": [{"col": col, "row": 12} for col in range(37, 41)],
}


def _flatten_dock_cells(key: str, slot_order: list[int]) -> list[dict]:
    cells: list[dict] = []
    for index in slot_order:
        for dock in TRUCK_DOCKS:
            cells.append(dict(dock[key][index]))
    return cells


DELIVERY_HANDOFF_CELLS = _flatten_dock_cells("handoffCells", [0, 1, 2, 3])
PICKUP_HANDOFF_CELLS = _flatten_dock_cells("handoffCells", [3, 2, 1, 0])
DELIVERY_SERVICE_CELLS = _flatten_dock_cells("serviceCells", [0, 1, 2, 3])
PICKUP_SERVICE_CELLS = _flatten_dock_cells("serviceCells", [3, 2, 1, 0])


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
        "accessCells": [{"col": col_start - 1, "row": row}, {"col": col_start + 2, "row": row}],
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
        "colEnd": col_start + 1,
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
    return [
        _rack_template(rack_id, label, "", col, row, 0, location_class, is_buffer=True)
        for rack_id, label, col, row, location_class in BUFFER_LAYOUT
    ]


def build_warehouse() -> dict:
    return {
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "cellSize": CELL_SIZE,
        "canvasWidth": CANVAS_WIDTH,
        "canvasHeight": CANVAS_HEIGHT,
        "truckDocks": deepcopy(TRUCK_DOCKS),
        "receivingStaging": deepcopy(RECEIVING_STAGING),
        "chargingArea": deepcopy(CHARGING_AREA),
        "maintenanceArea": deepcopy(MAINTENANCE_AREA),
        "oneWayAisles": deepcopy(ONE_WAY_AISLES),
        "chokePoints": deepcopy(CHOKE_POINTS),
        "parkingSpots": deepcopy(PARKING_SPOTS),
        "storageLocationClasses": [
            {"id": "fast_pick", "label": "Fast pick"},
            {"id": "reserve", "label": "Reserve"},
            {"id": "overflow", "label": "Overflow"},
            {"id": "quarantine", "label": "Quarantine"},
            {"id": "exception_inventory", "label": "Exception inventory"},
        ],
        "workerPriorityCrossings": deepcopy(WORKER_PRIORITY_CROSSINGS),
        "slowZones": deepcopy(SLOW_ZONES),
        "sharedAreas": deepcopy(SHARED_AREAS),
    }


def build_navigability_grid() -> list[list[bool]]:
    grid = [[True for _ in range(GRID_WIDTH)] for _ in range(GRID_HEIGHT)]

    for rack in [*build_primary_racks(), *build_buffer_racks()]:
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

    return grid
