from __future__ import annotations

from copy import deepcopy

GRID_WIDTH = 22
GRID_HEIGHT = 19
CELL_SIZE = 24
CANVAS_WIDTH = 528
CANVAS_HEIGHT = 456

PRIMARY_LAYOUT = [
    ("A", "A", 2, 0, 8),
    ("B", "B", 6, 0, 2),
    ("C", "C", 10, 0, 7),
    ("D", "D", 14, 0, 1),
    ("E", "E", 2, 7, 4),
    ("F", "F", 6, 7, 3),
    ("G", "G", 10, 7, 5),
    ("H", "H", 14, 7, 9),
    ("I", "I", 2, 14, 10),
    ("J", "J", 6, 14, 6),
]

BUFFER_LAYOUT = [
    ("BUF1", "BUF-1", 10, 14),
    ("BUF2", "BUF-2", 14, 14),
]


def _dock_access_cells(row_start: int) -> list[dict]:
    return [{"col": 18, "row": row_start + index} for index in range(5)]

OUTBOUND_ZONE = {
    "label": "OUTBOUND",
    "colStart": 19,
    "rowStart": 0,
    "width": 3,
    "height": 5,
    "accessCell": {"col": 18, "row": 2},
    "accessCells": _dock_access_cells(0),
}

INBOUND_ZONE = {
    "label": "INBOUND",
    "colStart": 19,
    "rowStart": 14,
    "width": 3,
    "height": 5,
    "accessCell": {"col": 18, "row": 16},
    "accessCells": _dock_access_cells(14),
}

PARKING_SPOTS = [{"col": 21, "row": row} for row in range(7, 12)]


def _slot_template(rack_id: str, rack_label: str, row_start: int, col_start: int, item_type: str, index: int) -> dict:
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
    }


def _rack_template(rack_id: str, label: str, item_type: str, col_start: int, row_start: int, popularity_rank: int, *, is_buffer: bool = False) -> dict:
    slots = [_slot_template(rack_id, label, row_start, col_start, item_type, index) for index in range(5)]
    return {
        "id": rack_id,
        "label": label,
        "itemType": item_type,
        "positionId": label,
        "popularityRank": popularity_rank,
        "index": popularity_rank,
        "colStart": col_start,
        "rowStart": row_start,
        "colEnd": col_start + 1,
        "rowEnd": row_start + 4,
        "distanceToOutbound": 0,
        "isBuffer": is_buffer,
        "stockLevel": 0,
        "slots": slots,
    }


def build_primary_racks() -> list[dict]:
    return [_rack_template(rack_id, label, item_type, col, row, popularity_rank) for rack_id, item_type, col, row, popularity_rank in PRIMARY_LAYOUT for label in [rack_id]]


def build_buffer_racks() -> list[dict]:
    return [_rack_template(rack_id, label, "", col, row, 0, is_buffer=True) for rack_id, label, col, row in BUFFER_LAYOUT]


def build_warehouse() -> dict:
    return {
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "cellSize": CELL_SIZE,
        "canvasWidth": CANVAS_WIDTH,
        "canvasHeight": CANVAS_HEIGHT,
        "dockZones": {
            "outbound": deepcopy(OUTBOUND_ZONE),
            "inbound": deepcopy(INBOUND_ZONE),
        },
        "parkingSpots": deepcopy(PARKING_SPOTS),
    }


def build_navigability_grid() -> list[list[bool]]:
    grid = [[True for _ in range(GRID_WIDTH)] for _ in range(GRID_HEIGHT)]

    for rack in [*build_primary_racks(), *build_buffer_racks()]:
        for row in range(rack["rowStart"], rack["rowEnd"] + 1):
            for col in range(rack["colStart"], rack["colEnd"] + 1):
                grid[row][col] = False

    for zone in (OUTBOUND_ZONE, INBOUND_ZONE):
        for row in range(zone["rowStart"], zone["rowStart"] + zone["height"]):
            for col in range(zone["colStart"], zone["colStart"] + zone["width"]):
                grid[row][col] = False

    return grid
