# Implementation Fixes

Derived from the end-to-end architecture and layout review.
Items are ordered from quick wins through major structural changes.
Each item has a status field updated as work lands.

---

## Quick Wins

### Q1 — Fix right-side parking spots (dock-row overlap)
**Status:** [x] done
**Files:** `backend/simulation/layout.py`, `src/simulation/createSimulationStore.js`
**Problem:** `PARKING_SPOTS` places robots 5–9 at col 44, rows 14–18. Row 14 is the dock service row. Idle robots park directly in the dock approach corridor, forcing routing detours for any robot heading to dock 5.
**Fix:** Move right-side parking to col 44, rows 1–5 (symmetric with the left-side block at col 1, rows 0–4). Update the matching static warehouse in `createSimulationStore.js`.

---

### Q2 — Fix Phase 0 baseline audit grid size
**Status:** [x] done
**Files:** `Plan/12_PHASE_0_BASELINE_AUDIT.md`
**Problem:** Audit states "Warehouse is `44x19`" but `layout.py` has `GRID_WIDTH = 46`.
**Fix:** Update the audit doc to reflect 46×19.

---

### Q3 — Fix stale static warehouse in frontend placeholder
**Status:** [x] done
**Files:** `src/simulation/createSimulationStore.js`
**Problem:** `createStaticWarehouse()` defines:
- 1 worker-priority crossing with 2 cells
- `slowZones` with 2 cells
- `sharedAreas` with 2 cells

The backend defines 4 crossings × 16 cells, 148 slow zone cells, 148 shared area cells. The placeholder shown before the first `/dashboard` response arrives is structurally wrong, and any code that uses this data as a fallback will render incorrectly.
**Fix:** Sync all zone definitions in `createStaticWarehouse()` to match `layout.py` exactly.

---

### Q4 — Add O(1) task lookup indexes
**Status:** [x] done
**Files:** `backend/simulation/engine.py`
**Problem:** `_task_exists_for_package()` and `_task_exists_for_order()` scan `self.tasks` linearly. Both are called inside per-queue loops each tick. With `TASK_PRUNE_INTERVAL = 200`, the list can hold hundreds of DONE tasks between prunes.
**Fix:** Add `_active_tasks_by_package_id: dict[str, str]` and `_active_tasks_by_order_id: dict[str, str]` (package_id/order_id → task_id). Initialize in `reset()`, update in task creation and `_complete_task()`/`_release_robot_task()`. Replace the `any(...)` scans with dict lookups.

---

### Q5 — Add legal inventory state transition guard
**Status:** [x] done
**Files:** `backend/simulation/engine.py`
**Problem:** `_set_package_inventory_state()` sets state without validating the transition. A bug that moves a package from `shipped` back to `received` would be silent.
**Fix:** Define `LEGAL_INVENTORY_TRANSITIONS` mapping each state to its allowed successors. Assert validity on every transition. Add a test for an illegal transition.

---

### Q6 — Fix _station_handoff_blocked incorrectly blocking on transit robots
**Status:** [x] done
**Files:** `backend/simulation/engine.py`
**Problem:** `_station_handoff_blocked()` returns True whenever ANY robot cell overlaps the station's service or queue cells. Since all 5 stations are located at rows 12–13 in the dock corridor, any robot transiting the bottom half of the warehouse trips this check. Stations report `shared_area_blocked = True` — and accumulate `workerBottleneckTicks` — whenever a robot is simply passing through, not just when a handoff is blocked. This inflates the `workerBottleneckTicks` metric and falsely prevents station service from starting.
**Fix:** A station should only be considered blocked if a robot occupying its cells is NOT in state `PICKING` or `DROPPING` at that station's task. Transit robots (state `IDLE`, `TO_PICKUP`, `TO_DROPOFF`, `TO_CHARGE`, `PARK`) passing through the cells should not block the station's service processing. The simplest correct fix: only count a robot as blocking the station if it has been on the cell for more than 1 tick (move_timer > 0) and is not completing a task there.

---

## Medium Structural Changes

### M1 — Replace slice-derived station positions with named constants
**Status:** [x] done
**Files:** `backend/simulation/layout.py`, `backend/simulation/engine.py`
**Problem:** All 5 operation stations were derived by slicing `RECEIVING_STAGING["cells"]` into 5 blocks of 4, making positions implicit and fragile. Pick, pack, and stow traffic converges on the same 2-row band as truck flow (no warehouse-flow separation possible).
**Fix applied:** Defined `RECEIVING_STATION`, `STOW_STATION`, `PICK_STATION`, `PACK_STATION`, `SHIPPING_STATION` as named constants in `layout.py`. Updated `_build_stations()` in `engine.py` to consume these constants directly. Stations remain in rows 12–13 (dock approach corridor) because rows 7–11 are occupied by the lower rack group — physical relocation requires the A3 grid expansion first.
**Note:** True spatial separation (pick/pack/stow away from truck corridor) requires A3 (60×28 grid expansion).

---

### M2 — Add multi-line order generation
**Status:** [x] done
**Files:** `backend/simulation/engine.py`
**Problem:** All generated orders have exactly one line item. `OrderRecord.line_items` and `OrderLineRecord` exist but are never used for multi-item scenarios. Phase 1 completion notes claim "Orders have line_items" — true structurally, but operationally never exercised. Pack station is not a real consolidation point.
**Fix:**
- Add a `_create_multi_line_order()` variant that generates 2–3 line items with distinct item types.
- Use it ~20% of the time in `_create_outbound_order()`.
- Update `_generate_retrieve_tasks()` to iterate `order.line_items` and generate one RETRIEVE task per unallocated line.
- Update pack station completion to check that all lines of an order are picked before advancing order status to `packing`.

---

### M3 — Add 500-tick lifecycle integration test
**Status:** [x] done
**Files:** `backend/tests/test_backend.py`, `backend/simulation/engine.py`, `backend/orchestration/task_intake.py`
**Problem:** Current tests run 8–40 ticks, too short to exercise order lifecycle, replenishment pressure, or station queue buildup. No test verifies end-to-end flow from inbound to shipped under real routing conditions. No test verifies that no package exists in two queues simultaneously.
**Fix:**
- Added `test_full_order_lifecycle_over_sustained_run()`: runs 1000 ticks (pipeline needs ~400 ticks from wave release at ~tick 114), asserts >=2 orders shipped and `onTimeCompletionRate` metric is present and well-formed, shipped packages not in queues.
- Added `test_no_package_in_multiple_queues()`: checks mutual exclusion across all 10 queues after each tick in an 80-tick run.
- Fixed three cascading outbound bugs found while chasing the test goal:
  1. `task_intake.py`: removed `waiting_outbound` count from `outbound_forecast_gap` (demand ≠ pipeline pressure).
  2. `task_intake.py`: removed `outbound_forecast_gap * 0.08` from `outbound_pressure` (forecast demand was triggering retrieval delay).
  3. `engine.py _generate_retrieve_tasks`: expanded allowed order statuses to include `picking/packing/ready_to_ship` so multi-line orders whose first line already passed checkout can still get retrieve tasks for remaining lines; guarded the `_mark_order_status("allocated")` call to avoid downgrading orders that are already in a later stage.
  4. `engine.py _generate_retrieve_tasks`: on stockout, clear the line's worker assignment so the worker slot is freed for in-stock lines instead of being permanently blocked.
  5. `engine.py _refresh_outbound_line_targets`: sort `queued_lines` by stock availability (in-stock first) before `zip`-ing with `free_workers`, preventing out-of-stock lines from monopolising worker slots.
  6. `engine.py _assign_pending_tasks`: don't apply the retrieve-floor gate on STORE tasks when `controller_prefer_store_tasks=True`, preserving the intended priority inversion semantics.

---

### M4 — Add native planner fallback equivalence test
**Status:** [ ] todo
**Files:** `backend/tests/test_backend.py`, `backend/simulation/planner.py`
**Problem:** `RollingHorizonPlanner` silently falls back to Python if native fails. There is no test verifying that native and Python planners produce equivalent results on the same input. If they diverge, the live simulation and the test suite (which forces Python via env var) would produce different behaviors.
**Fix:**
- Add `test_native_and_python_planners_agree_on_short_run()`: if native module is available, run a 50-tick deterministic simulation with native and compare final tick, `cbsConflictsResolved`, and snapshot hash with Python fallback. Skip gracefully if native is unavailable.

---

## Major Architectural Changes

### A1 — Move dispatch logic into FleetDispatchService
**Status:** [ ] todo
**Files:** `backend/simulation/control.py`, `backend/simulation/engine.py`
**Problem:** `FleetDispatchService.dispatch()` calls `simulation._dispatch_charging_and_maintenance()` and `simulation._assign_pending_tasks()`. All robot selection logic lives in private engine methods. Swapping `FleetDispatchService` changes the `service_id` string only — no behavior changes.
**Fix:**
- Extract the priority loop and robot-selection logic from `_assign_pending_tasks()` into `FleetDispatchService.dispatch()`.
- The service receives a read-only view of simulation state (tasks, robots, queues) and returns a list of `TaskAssignment(task_id, robot_id, pickup_cell, deposit_cell)` objects.
- The engine applies the assignments.
- This makes it possible to implement an alternate dispatch policy by subclassing `FleetDispatchService` without touching engine internals.

---

### A2 — Move slotting into a SlottingPolicy interface
**Status:** [ ] todo
**Files:** `backend/simulation/control.py`, `backend/simulation/engine.py`
**Problem:** `_find_storage_slot()` and `_storage_slot_score()` are private engine methods. The policy ID string `slotting_policy_id = "slotting_adaptive_v1"` is emitted in the dashboard but never routes to different code. An alternative slotting policy (nearest-fit, random, demand-only) cannot be implemented through the policy system.
**Fix:**
- Define `SlottingPolicy` abstract class with `find_storage_slot(item_type, racks, current_tick) -> Optional[dict]`.
- Implement `AdaptiveSlottingPolicy` with current scoring logic.
- Implement `NearestSlottingPolicy` as a simpler baseline.
- Route `_find_storage_slot()` through the active policy, selected by `PolicyBundle.slotting_policy_id`.

---

### A3 — Expand warehouse grid for realistic zone isolation
**Status:** [ ] todo
**Files:** `backend/simulation/layout.py`, `src/simulation/createSimulationStore.js`, `src/constants.js`
**Problem:** The 46×19 grid (874 cells) is too tight for 10 robots plus 5 stations plus charging plus maintenance plus 20 racks plus 5 docks. The physical separation between receiving/staging, fulfillment operations, and charging/maintenance that real warehouses rely on cannot be modeled in this footprint. All zone isolation recommendations in this plan are compromises within the current geometry.
**Fix:**
- Expand to 60×28 (1680 cells): keeps current rack positions, adds 14 columns for a proper fulfillment bay (cols 44–58) with pick/pack, a wider charging strip (cols 56–58, rows 4–16), and a proper maintenance bay (cols 0–2, rows 8–16).
- This is a breaking change for the renderer, navigability grid, and all layout constants.
- Should be done after M1 (station relocation) is proven correct in the smaller grid, to validate the approach before committing to a grid rewrite.

---

## Docs Updates

### D1 — Update roadmap to accurately characterize the control layer and policy system
**Status:** [ ] todo
**Files:** `Plan/11_AMAZON_STYLE_SYSTEM_ROADMAP.md`
**Problem:** Phase 6 claims "control decisions can be swapped or benchmarked independently." Phase 8 claims "new policies can be evaluated." Both are overstated: services delegate to private engine methods, and policy IDs don't route to different algorithms.
**Fix:** Add a "Residual Limits" section to Phase 6 and Phase 8 matching the Phase 1/2/5 pattern: acknowledge that service/policy plug-in wiring is structural only, and that behavioral swappability requires A1/A2.

---

### D2 — Update Phase 0 baseline audit
**Status:** [ ] todo
**Files:** `Plan/12_PHASE_0_BASELINE_AUDIT.md`
**Problem:** Grid size is wrong (44×19 vs 46×19). Station placement is not described (all stations co-located with dock approach zone). Frontend static warehouse mismatch is not documented.
**Fix:** Correct grid size, add station placement reality note, add frontend placeholder mismatch note.
