from __future__ import annotations

from copy import deepcopy

GRID_WIDTH = 44
GRID_HEIGHT = 19
CELL_SIZE = 24
CANVAS_WIDTH = GRID_WIDTH * CELL_SIZE
CANVAS_HEIGHT = GRID_HEIGHT * CELL_SIZE

PRIMARY_LAYOUT = [
    ("A1", "A-1", "A", 2, 0, 1),
    ("B1", "B-1", "B", 6, 0, 2),
    ("C1", "C-1", "C", 10, 0, 3),
    ("D1", "D-1", "D", 14, 0, 4),
    ("E1", "E-1", "E", 18, 0, 5),
    ("F1", "F-1", "F", 22, 0, 6),
    ("G1", "G-1", "G", 26, 0, 7),
    ("H1", "H-1", "H", 30, 0, 8),
    ("A2", "A-2", "I", 2, 7, 9),
    ("B2", "B-2", "J", 6, 7, 10),
    ("C2", "C-2", "A", 10, 7, 11),
    ("D2", "D-2", "B", 14, 7, 12),
    ("E2", "E-2", "D", 18, 7, 13),
    ("F2", "F-2", "E", 22, 7, 14),
    ("G2", "G-2", "F", 26, 7, 15),
    ("H2", "H-2", "G", 30, 7, 16),
]

BUFFER_LAYOUT = [
    ("BUF1", "BUF-1", 34, 0),
    ("BUF2", "BUF-2", 38, 0),
    ("BUF3", "BUF-3", 34, 7),
    ("BUF4", "BUF-4", 38, 7),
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
    _truck_dock_template(1, 2),
    _truck_dock_template(2, 10),
    _truck_dock_template(3, 18),
    _truck_dock_template(4, 26),
    _truck_dock_template(5, 34),
]

PARKING_SPOTS = [{"col": col, "row": row} for row in range(5) for col in (42, 43)]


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
        "distanceToTruckDock": 0,
        "isBuffer": is_buffer,
        "stockLevel": 0,
        "slots": slots,
    }


def build_primary_racks() -> list[dict]:
    return [_rack_template(rack_id, label, item_type, col, row, popularity_rank) for rack_id, label, item_type, col, row, popularity_rank in PRIMARY_LAYOUT]


def build_buffer_racks() -> list[dict]:
    return [_rack_template(rack_id, label, "", col, row, 0, is_buffer=True) for rack_id, label, col, row in BUFFER_LAYOUT]


def build_warehouse() -> dict:
    return {
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "cellSize": CELL_SIZE,
        "canvasWidth": CANVAS_WIDTH,
        "canvasHeight": CANVAS_HEIGHT,
        "truckDocks": deepcopy(TRUCK_DOCKS),
        "parkingSpots": deepcopy(PARKING_SPOTS),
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

    return grid
