# Arcade driving and corridor traffic

FastAPI remains the simulation authority. The browser only sends take / release / command; it never moves a robot locally.

## Corridor reservation (A)

Narrow corridors are built from the existing layout:

| Kind | Source | Capacity N |
| --- | --- | --- |
| One-way transfer aisles | `oneWayAisles` rows 5, 6, 12, 13 split into 3-cell rack-bay segments | **1 per segment** |
| Outbound right wall | choke cells on cols 33–34 | 8 (a robot waits only for higher-priority traffic within two cells, so several can drop off side by side) |
| Support / charge approach | choke cells row ≥ 23 | 4 |

`CorridorReservationManager` (`corridor_reservation_v1`) is a collaborator of `TrafficManagementService`. It does not replace the WCS.

Rules:

- At most **N=1** robot may occupy a narrow one-way **segment** (3 cells). The loser is routed to a **lay-by** (adjacent navigable cell or home), not left sitting in the spine. The full transfer lane is not a single token so following traffic can still move.
- Two robots that each hold the segment the other needs may trade places on the same tick, since neither could go first.
- A robot that is ahead of a reservation's owner does not wait for it. The owner has to drive through that robot's cell first.
- When a robot is told to wait, the robots directly behind it wait too, so two robots never share a cell.
- Idle robots in live lanes (one-way aisles or choke points), or on the goal or next few cells of a working robot, move to a lay-by while work is pending; otherwise they park home.
- Charging is staggered: at most **N=1** robot may approach each charge column at a time (12 / 15 / 18, plus 21 / 24 / 10 for more than 12 robots). Assignments still use dedicated home pads.
- Human-held (arcade) robots occupy the corridor they stand in and cannot be evicted by WCS.

### How corridors show up

`GET /frame` and `GET /dashboard` (`trafficSummary.corridors`) include:

```json
{
  "id": "one-way-r5-west-c18-20",
  "capacity": 1,
  "ownerRobotId": 3,
  "occupantRobotIds": [3],
  "waiterRobotIds": [7],
  "cells": [{"col": 12, "row": 5}],
  "layByCells": [{"col": 11, "row": 5}]
}
```

Each robot on the frame also has `corridorId`, `controlMode`, and `arcadeHeld`. The canvas tints owned corridors and labels `R{id}` on the aisle.

## Arcade take-over (B)

One robot at a time.

| Action | API |
| --- | --- |
| Take | `POST /robots/{id}/take` |
| Drive | `POST /robots/{id}/command` with `{"direction":"north"}` or `{"cell":{"col":20,"row":8}}` |
| Release | `POST /robots/{id}/release` |

Directions: `north/south/east/west` or WASD (`w/a/s/d`). The target must be an **adjacent** navigable cell. Racks cannot be ghosted. One-way aisles still apply. Occupied cells are rejected.

Release returns the robot to WCS dispatch, charging, and replanning.

### How to take over a robot in the console

1. Start with `.\run.ps1` (Windows) or `make run`.
2. Open the operator console and **click a robot** on the canvas (or use **Drive** in Robot diagnostics or in the **Why this robot** panel).
3. Drive with **WASD / arrow keys**, or **click an adjacent cell**.
4. **Esc** or click the same robot (or **Hand back**) to hand it back.

The HUD under the canvas shows which robot is held. FastAPI still ticks the rest of the warehouse.


## Live viewer smoothness

Sim ticks (`run_budgeted_ticks` / `step_raw`) run off the FastAPI event loop on a worker thread, behind a short lock. `GET /frame` returns the last consistent snapshot and does not wait for the 80ms tick budget, so the operator console stays responsive at 2×–4×.

Live frames are lean: robot paths are capped to the next few cells, rack slot trees and corridor cell dumps stay on `GET /dashboard`, and the canvas HUD/diagnostics subscribe slower than the 10Hz frame poll. The RAF renderer still paints robots every frame and drops package lerp / corridor fill if a draw exceeds 12ms.
